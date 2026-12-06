# SOURCES-FIX-4 — PAUSE 1 (lot A) · 06/12/2026

Rien n'a été écrit en base, ni en local ni en prod. La mesure a tourné dans une transaction locale annulée
(`scripts/sources_fix4_mesure_lot_a.py`, sortie `lot-a-mesure/MESURE.md` et `mesure.json`).

## 1. Mesure sur 20 parcelles témoins

Témoins : les 12 de cohérence (DR0042 n'est pas servie : 404, comme d'habitude), 97408000AP0762, et
7 parcelles en limite de commune qui touchent un bâtiment présent deux fois (Entre-Deux AH0244,
La Possession AB0327, Le Tampon AD1249, Les Avirons AD0875, Saint-Denis AV0466, Sainte-Rose AD0229,
Salazie AB0368).

Correction simulée dans un rayon de 3 km autour de chaque témoin : 71 462 doublons supprimés
(bâtiments 54 109, voirie 7 029, trait de côte 3 013, SAFER 1 595…) et 52 817 communes recalculées.
La fiche complète (`_q_v2_fiche`, 1 600 à 3 300 valeurs par parcelle) a été calculée deux fois avant
la correction, pour écarter le bruit (aucun), puis une fois après.

| parcelle | chiffre servi | avant | après |
|---|---|---:|---:|
| 97408000AB0327 (La Possession) | emprise bâtie existante (potentiel de transformation) | 207 m² | 104 m² |
| 97408000AB0327 (La Possession) | SDP existante | 197 m² | 98 m² |
| 97411000AV0466 (Saint-Denis) | emprise bâtie existante (potentiel de transformation) | 160 m² | 80 m² |
| 97411000AV0466 (Saint-Denis) | SDP existante | 152 m² | 76 m² |

**Les 12 témoins de cohérence et AP0762 ne changent pas.**

Cause : `faisabilite/residuel.py` `_BATI_ASSIETTE` (parcelle à cheval sur une zone U/AU et A/N)
additionne les surfaces des bâtiments sans les fusionner. Chaque bâtiment en double compte deux fois :
le client lit aujourd'hui une emprise et une SDP existantes **doublées**. La valeur après correction
est la vraie (vérifiée : même bâtiment, même géométrie, deux lignes).

Correctif code déjà fait sur la branche : `ST_Union` avant `ST_Area` dans `_BATI_ASSIETTE` et dans le
ratio « terrain nu » de `scoring/score_v.py`, même règle que `bati.emprise_bati_bdtopo_m2`. Ce
correctif seul donne les mêmes valeurs « après », même sans toucher aux données.

Ce qui change aussi, et que la fiche ne montre pas aujourd'hui :
- le score V (« terrain nu » si le ratio bâti est sous 5 %) : des parcelles à bâtiment doublé
  peuvent redevenir « terrain nu » au prochain calcul ;
- les comptes par commune lus sur la colonne `commune` (couverture 24, `rnu.py`, page commune) :
  Entre-Deux porte aujourd'hui 46 493 bâtiments, dont la plupart sont ceux de Saint-Pierre et du Tampon.

## 2. Ce que j'ai prêt, sans l'avoir lancé

- `src/labuse/ingestion/rattachement_commune.py` : la fonction `labuse_commune_geo` (commune qui porte la plus
  grande part de l'objet, sur les contours officiels `communes_contours`) et le trigger
  `trg_layers_rattachement`. Chaque écriture dans `spatial_layers` reçoit la commune de sa géométrie,
  et une ligne strictement identique à une ligne existante n'est pas insérée. Une seule pose couvre la
  vingtaine d'ingestions par rectangle. Le trigger est posé par `ensure_schema`, sans verrou quand il est déjà en place.
  Tests : `tests/verrous/test_sources_fix4_rattachement.py`, 4/4 verts sur la base réelle (transaction annulée).
- `scripts/sources_fix4_lot_a_nettoyer.py` : le nettoyage unique, kind par kind, avec sauvegarde
  `spatial_layers_bak_sourcesfix4__<horodatage>` et `--restaurer`. Durée estimée sur le Mac :
  environ 25 min pour tout (0,6 ms par objet). À lancer la nuit.

## 3. Décisions à prendre avant d'écrire

1. **Go pour le lot A sur le Mac** : pose du trigger, nettoyage de `spatial_layers`, correctif
   `_BATI_ASSIETTE`. Effet sur les chiffres : le tableau ci-dessus (emprise et SDP existantes divisées
   par deux là où le bâtiment était en double).
2. **BD TOPO : le Mac est plus vieux que la prod.** En local, les bâtiments mélangent les ingestions
   du 28/06 et du 05/12. La prod a l'édition du 15/09/2026 (13 thèmes, chargée le 26/11 par un code
   absent de main). Si je nettoie le Mac puis l'envoie en prod (lot E), la prod recule d'une édition.
   Je propose : réingérer BD TOPO 15/09/2026 sur le Mac **cette nuit**, avec le trigger posé (les
   doublons ne se recréent pas, les communes sont justes à l'entrée), puis nettoyer le reste.
3. **Tables de points dont la commune est un attribut officiel du producteur** : BAN (`adresses`, 120),
   SIRENE (98), DVF (`dvf_mutations`, 13), Sitadel (20), Arcep (145). Le point géocodé tombe de
   l'autre côté de la limite, mais la commune publiée par le producteur fait foi en droit (code INSEE
   de l'adresse, de la mutation, du permis). Les recalculer par la géométrie les rendrait fausses.
   Je propose : garder l'attribut officiel, et porter l'écart dans une colonne
   `commune_geometrie` (la règle de l'audit compare les deux colonnes). Sinon j'applique la géométrie
   comme écrit dans le mandat. → ton choix.
4. **DVF : les « doublons » n'en sont pas.** Les 24 289 (`dvf_mutations_parcelle`) et 22 715
   (`dvf_mutations_histo`) lignes identiques sont des lots distincts d'une même mutation (exemple :
   2024-1188637, CT2791, 170 dépendances, un parking par ligne). Ces tables ne gardent pas le
   numéro de lot, donc les lignes se ressemblent. Les supprimer ferait perdre des lots réels. Je propose de
   les regrouper en une ligne avec un compteur `nb_lots`, en vérifiant chaque lecteur
   (comptage par mutation distincte). → ton choix.
5. **Pige : un vrai bug d'écriture**, au-delà du doublon. `pige_prix_historique` biens 299 et 300 :
   16 à 17 lignes identiques le 06/10/2026, et le prix alterne 450 000 ↔ 246 000 entre les deux biens
   (deux annonces collées sur le même bien). Je corrige l'écrivain et je dédoublonne. C'est la prod
   qui fait foi pour ce flux quotidien, donc l'écriture se fera en prod, après ton go.
6. **Cadences resserrées et jobs** (lots B et F) : BAN est quotidien, RNB et ABF hebdomadaires. Une
   cadence déclarée de 1 à 7 jours n'est honnête que si une ingestion tourne à ce rythme. Ces
   sources de fond font foi sur le Mac, mais les jobs tournent en prod. Faut-il des jobs prod pour
   BAN, RNB, ABF, CatNat et RNIC, ou des ingestions Mac planifiées puis un envoi vers la prod ?

## 4. Avancement du registre (DEFAUTS.csv)

155 lignes créées. Pour l'instant, aucune n'est passée en CORRIGÉ : une ligne n'y passe qu'avec sa
preuve avant/après en base. Le code est prêt sur la branche pour les lignes suivantes, en attente des
écritures :
- les 3 fantômes F-01, F-02 et F-03 ont leur ligne catalogue (id fixes 158, 159, 160, identiques
  local et prod), leur réservoir, leur slug et leur famille de couverture, et leurs écrivains les
  utilisent ;
- F-04 (`ppr_etat`) et F-05 (`pylone`, `poste_transformation`) sont déclarés à leur réservoir ;
- F-08 et F-09 : 15 tables déclarées au registre avec leur écrivain ;
- libellés périmés 141 (LOVAC 2026) et 142 (DV3F 2026-1).
