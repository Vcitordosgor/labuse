# RETOUCHES-1129 — Famille D (vérifications de données) — rapport

**Lecture seule : aucune modification de code ni de base.** API :7700 en `default_transaction_read_only`,
`psql` en SELECT seulement. Mesures du 29/11/2026 sur la base locale.

Ton installation diffère de la base locale (autres volumes : 51 062 permis contre 51 975, Radar beaucoup
plus alimenté), donc certains chiffres de tes captures ne sont pas les miens. Les **règles** vérifiées sont
les mêmes.

| N° | Point | Verdict |
|---|---|---|
| 19 | « i » et légende des 24 communes | Rien de faux, mais **3 précisions manquent** (dont 987 permis annulés comptés) |
| 23 | Marché des annonces (Radar) | Calculé en direct, mais **2 incohérences** avec l'écran Radar |
| 45 | Comparateur de parcelles | **1 triple doublon** (810 m² trois fois) + 3 points à clarifier |
| 50 | « i » de Pièges et risques | **1 doublon** + jargon interne |
| 51 | « Voir la zone sur la carte » | Montre bien la zone, mais **inutile pour la préemption** (toujours toute la parcelle) |
| 55 | Taxe d'aménagement | **Aucune erreur de calcul** ; barèmes 2026 exacts ; 1 texte faux |
| 68 | Puces de zones des Blocs | **Justes** ; les zones minoritaires d'une parcelle ne sont pas montrées |

Je n'ai rien corrigé. Pour chaque point : constat, preuve, et ce que je propose. Tout ce qui change un
chiffre servi attend ta décision.

---

## n° 19 — « Les 24 communes » : les « i » et la légende disent-ils vrai ?

Source : `blocB.tsx:221-246` (« i ») et `:375` (légende), API `comparateur-communes`,
`registre/moteurs/commune.py:40-43`.

| Colonne | Ce que dit le « i » | Ce que fait le calcul | Verdict |
|---|---|---|---|
| **Permis (5 ans)** | « permis SITADEL cumulés sur 5 ans (glissants) » | Tout `sitadel_permits` dont la date d'autorisation ≥ aujourd'hui − 5 ans : 16 097. Ce total compte **14 163 PC + 1 055 déclarations préalables + 517 permis de démolir + 362 permis d'aménager**, et **987 permis annulés** (état 4, 6 %) | Vrai mais **incomplet** : le client lit « permis de construire » |
| **Déficit SRU** | objectif − taux de logement social, communes soumises ; « exon. » pour les exemptées | `greatest(objectif − taux, 0)` : conformes = 0, exemptées = « exon. » (Trois-Bassins, Cilaos, Salazie, Saint-Philippe, Sainte-Rose) | **Juste.** Manque la date : inventaire DHUP au **01/01/2024** |
| **€/m² ancien** | médiane DVF commune entière, tous types bâti, ventes strictes, n ≥ 100 | Maisons + appartements + immeubles, ventes 100-12 000 €/m², une ligne par vente, n ≥ 100 | **Juste.** Manque la période : ventes du **01/01/2021 au 30/06/2026** |
| **€/m² VEFA** | « — » = moins de 8 ventes VEFA | seuil 8 (config), fenêtre **5 ans** | **Juste.** La fenêtre de 5 ans n'est pas dite |
| **€/m² terrain nu** | médiane terrain nu par zone U (sinon AU) ; « — » sous 10 ventes | seuil 10 (config) ; ventes **2021-2025** ; RNU → « — » avec son motif | **Juste.** Période non dite |
| **Légende** | reprend les 5 définitions + « — » = sous le seuil de fiabilité | idem | **Juste** |

**À trancher**
- **Permis annulés** : les exclure du compte changerait le chiffre servi, et il faudrait ton accord. Sinon
  le « i » dit simplement « dont N annulés, déclarations préalables et démolitions comprises ».
- **Périodes** : ajouter la période de chaque prix dans son « i » (texte seulement).

Preuves :

```bash
psql -d labuse -c "SELECT raw::jsonb->>'etat', count(*) FROM sitadel_permits WHERE date >= current_date - interval '5 years' GROUP BY 1"
```

Résultat : 2 → 6 812, 5 → 4 187, 6 → 4 111, **4 (annulé) → 987**.

```bash
psql -d labuse -c "SELECT type, count(*) FROM sitadel_permits WHERE date >= current_date - interval '5 years' GROUP BY 1"
```

```bash
psql -d labuse -c "SELECT millesime FROM commune_contexte_sru LIMIT 1"
```

---

## n° 23 — « Marché des annonces (Radar) » : à jour avec les vraies données du Radar ?

Source : `pige/marche.py:29-67`, route `/radar/marche`.

**Fraîcheur : oui.** Le tableau est recalculé à chaque ouverture, en direct sur ce que le Radar a collecté
(aucun précalcul). Il est donc exactement aussi frais que la dernière collecte de l'extension. Base locale :
dernière capture le **27/10/2026**, d'où « Nouv. 30 j » et « Retir. 30 j » à 0 ici. Sur ton installation,
alimentée, ils bougent.

**Deux incohérences avec le reste du Radar**

1. **« Actives » ne compte pas les « en vente longue »**. Le tableau compte `statut = 'active'` : **164**.
   Les chiffres du Radar et de la fiche (`radar_stats`) comptent aussi les « en vente longue » : **200**.
   Même mot, deux nombres.
2. **Les €/m² mélangent annonces en vente et annonces retirées.** La médiane €/m² bâti du tableau porte sur
   **444 annonces** : 157 actives + 36 en vente longue + **251 retirées**. Elle donne **3 144 €/m²**. Le
   « prix demandé » du Radar ne prend que celles en vente : **3 247 €/m²** sur 198. Ta capture le montre
   aussi : n = 1 406 en €/m² bâti pour 1 181 actives.

**Le reste**
- Total île = somme des communes (164 = 164).
- Les annonces « à qualifier » sont exclues.
- Seuil d'affichage à 5 biens respecté.
- L'en-tête « PART. » (part de particuliers) est cryptique.

**À trancher** : aligner le tableau sur la définition du Radar (actives = en vente + en vente longue ; €/m²
sur les annonces en vente). Ces chiffres servis changeraient, donc il me faut ton accord (ce serait du C).
Le retrait de « — jamais de fausse précision » est traité en famille F.

Preuve :

```bash
curl -s http://127.0.0.1:7700/radar/marche
```

```bash
curl -s http://127.0.0.1:7700/radar/stats
```

Requête de composition : `statut` des 444 annonces du €/m² bâti, soit active 157, retiree 251,
en_vente_longue 36.

---

## n° 45 — Comparateur : infos utiles, doublons, simplifications ?

Source : `ComparePanel.tsx:62-127`, route `/compare`. Témoins : tes parcelles 97415000CP0755 et CP2072.
CF1357 n'existe pas dans le cadastre local.

**Doublons**
1. **La même surface affichée trois fois.** Pour CP0755, **810 m²** apparaît trois fois :
   - « Capacité du projet » : « 810 m² de plancher retenus en reconstruction… Bâti conservé : 604 m² » ;
   - « Plancher possible · reconstruction » : 810 m² ;
   - « Surface à retenir » : « Terrain libéré (démolition) : 810 m² ».

   Tant qu'aucune Étude n'est dessinée, « Surface à retenir » est **toujours** égale à la reconstruction
   (`surface_retenue.py:102`). Et « Capacité du projet » répète en phrase les deux lignes de plancher.
2. **« Terrain libéré (démolition) : 810 m² » se lit comme une surface de terrain.** C'est une surface de
   **plancher** (le terrain fait 1 000 m²).

**À clarifier**
3. **La ligne « Charge foncière » cite « programme chiffré ~598 m² ».** Ce n'est pas le 810 m² juste
   au-dessus : c'est le programme de logements du bilan, après déductions, qui sert au seuil de mixité.
   Deux surfaces différentes à trois lignes d'écart, sans explication.
4. **« Hauteur autorisée »** : la phrase du règlement est recopiée en entier, identique sur les colonnes de
   même zone (« la hauteur maximale hf est fixée à 12m… he 9 m »). Ça pourrait être « 12 m (faîtage) ·
   9 m (égout) — art. 10.2 p. 114 ».
5. **« Propriétaire : non déterminé »** sur toutes tes colonnes : la ligne n'aide à rien dans ce cas.

**Ce que je propose** (refonte, donc maquette E d'abord)
- Garder « Plancher possible » (conservé / reconstruction).
- Retirer « Capacité du projet » et « Surface à retenir » quand aucune Étude n'existe.
- Renommer « Terrain libéré » en « Plancher retenu (démolition) ».
- Mettre la note de mixité dans le « i » de Charge foncière.

Les cases colorées sont déjà faites (A, n° 47) ; le texte « sourcé : donnée publique · estimé… » sera traité en F (n° 46).

Preuve :

```bash
curl -s "http://127.0.0.1:7700/compare?idus=97415000CP0755,97415000CP2072"
```

Regarder `lecture_capacite`, `sdp_max_m2`, `surface_a_retenir` et `mixite.detail`.

---

## n° 50 — Le « i » de Pièges et risques

Source : `blocB.tsx:183-198` (« i » « Couverture des contrôles »), `servitudes.py`.

Contenu pour CP0755, en trois parties :
- (a) « Couches présentes dans la commune, sans intersection détectée : Servitude d'Utilité Publique ·
  Bruit routier · Recul du trait de côte · ANC · Espace naturel protégé · Zonage PPR · CASIAS · SIS ·
  Sites pollués en instruction · Procédure PLU » ;
- (b) « Non couvert : oléoducs (Le Port, Sainte-Marie) et servitudes non publiées au Géoportail. Le
  certificat d'urbanisme fait foi. » ;
- (c) la liste servie par l'API.

**Constats**
1. **Doublon** : (b) est écrit en dur dans l'écran, et (c) redit la même chose. « Canalisations de
   transport de matières dangereuses — couche non ingérée » est le même point que les oléoducs, et « SUP
   hors GPU » le même que les servitudes non publiées.
2. **Jargon interne** dans (c) : « 417 SUP ingérées (8 familles présentes, toutes décodées) », « couche non
   ingérée ».
3. **Contradiction apparente** : « Zonage PPR » est listé « sans intersection » alors qu'une carte
   « Risque naturel (PPR / aléa) » est affichée juste au-dessus. C'est juste au fond : la carte est un
   **aléa** (mouvement de terrain faible), pas une zone réglementaire du PPR. Mais rien ne le dit.
4. **Les 5 familles toujours en « Couverture inconnue »** (voir B n° 48) devraient figurer en (a), pas en
   puces ambre.
5. Le texte interne « FIX-13 LOT 2 » de la procédure PLU (ta capture) est **déjà retiré** (O1, famille A).

**Ce que je propose** : un seul « Non couvert » (celui de l'API, réécrit sans jargon), et « Zonage PPR
réglementaire » au lieu de « Zonage PPR ». C'est du texte, donc à faire en F avec deux versions.

---

## n° 51 — « Voir la zone sur la carte » : utile ? la bonne zone ?

Source : `blocB.tsx:61-72`, géométrie `servitudes.py:407/537/654`.

**Ce qui est colorié** : la contrainte **coupée à la parcelle** (`ST_Intersection(contrainte, parcelle)`),
pas la zone entière. Donc quand la contrainte couvre toute la parcelle, c'est toute la parcelle qui
s'allume, comme sur ta capture : pour CP0755 les trois cartes rendent **la même géométrie que la parcelle,
au point près**.

**Mesure sur 40 parcelles** (5 communes, 146 cartes avec un bouton « Voir la zone ») :

| Contrainte | Cartes | Zone plus petite que la parcelle (< 95 %) |
|---|---|---|
| Droit de préemption (DPU) | 19 | **1** |
| Prescription du PLU | 25 | 13 |
| Risque naturel (PPR / aléa) | 86 | **53** |
| Classement sonore des voies | 10 | 3 |
| Assainissement non collectif | 6 | 0 |
| **Total** | **146** | **70 (48 %)** |

**Verdict**
- **Utile pour les aléas et prescriptions**, qui couvrent souvent une partie seulement : c'est là qu'on
  voit quel morceau est touché.
- **Inutile pour la préemption** (18 fois sur 19 : toute la parcelle, par nature d'un périmètre communal).

**Ce que je propose**
- N'afficher « Voir la zone » que si la zone couvre moins de ~95 % de la parcelle ; sinon écrire « toute
  la parcelle ».
- Ou bien montrer la zone **entière** autour de la parcelle (plus parlant pour un aléa), mais ça demande
  une requête plus lourde.

C'est à toi de choisir. Pas de chiffre touché.

---

## n° 55 — Taxe d'aménagement : erreurs, doublons ?

Source : `TaxeAmenagement.tsx`, `config/taxe_amenagement.yaml`, `regles/taxe_amenagement_eur.py`.

**Barèmes 2026 : exacts.** Je les ai vérifiés sur des sources officielles le 29/11/2026 :
- valeur forfaitaire **892 €/m²** hors Île-de-France (930 € en 2025) ;
- piscine **251 €/m²** ;
- stationnement extérieur **2 928 €/place** (jusqu'à 5 857 € sur délibération) ;
- abattement 50 % sur les 100 premiers m² de résidence principale (CGI 1635 quater I) ;
- part départementale 974 : 2,5 % ;
- archéologie préventive : 0,4 %.

**Calcul : aucune erreur.** Trois cas refaits à la main à Saint-Paul (taux communal 5 %) :

| Cas | Attendu à la main | Servi |
|---|---|---|
| Maison 120 m², résidence principale | 100 × 446 + 20 × 892 = 62 440 € d'assiette × 7,5 % = **4 683 €** ; archéologie 249,76 € | 4 683 € · 249,76 € |
| 120 m² + piscine 32 m² + 2 places | 107 040 + 8 032 + 5 856 = 120 928 € × 7,5 % = **9 069,60 €** | 9 069,60 € |
| 120 m², logement social aidé | 120 × 446 = 53 520 € × 7,5 % = **4 014 €** (les abattements ne se cumulent pas) | 4 014 € |

**Textes**
1. **Faux** : « Aucune exonération facultative communale renseignée par **DELTA** pour **cette
   parcelle** » (`TaxeAmenagement.tsx:202`). Les exonérations sont votées **par la commune**, pas par
   parcelle, et « DELTA » est le nom interne du jeu de données DGFiP. Proposition : « Saint-Paul n'a voté
   aucune exonération facultative (délibérations publiées par la DGFiP). »
2. **Doublons apparents, voulus** :
   - « Logement social aidé » (abattement 50 %) et « Logements PLAI / très sociaux » (exonération totale,
     dans les options) sont deux régimes **différents** ;
   - « Résidence principale » existe en case à cocher **et** dans le mode programme : deux modes de saisie
     exclusifs.

   Ce n'est pas faux, mais une ligne d'aide éviterait la confusion (« PLAI : exonéré, voir Options »).
3. Seule la commune d'Entre-Deux a voté des exonérations (sociaux 100 %, PTZ 20 %, monuments 100 %). Pour
   les 23 autres, « aucune » est vrai.

Preuve, calcul servi :

```bash
curl -s "http://127.0.0.1:7700/outils/taxe-amenagement?surface_taxable_m2=120&residence_principale=true&insee=97415"
```

Sources des barèmes :
- [service-public.gouv.fr A15416](https://www.service-public.gouv.fr/particuliers/actualites/A15416)
- [economie.gouv.fr — taxe d'aménagement](https://www.economie.gouv.fr/particuliers/taxe-amenagement)
- [BOFiP](https://bofip.impots.gouv.fr/bofip/14044-PGP.html)

---

## n° 68 — Les puces de zones des Blocs (Acu, Ncu, U4b) disent-elles vrai ?

Source : `blocs.py:104-125` (une zone par parcelle, lue dans `parcel_zone_plu`), `Blocs.tsx:171-180`.

**Oui.** Recalcul des **11 181 blocs** contre les zones actuelles des parcelles : **0 écart**. Ton exemple
est le bloc CBO TERRITORIA (Saint-Paul, 28 parcelles). Je l'ai contrôlé contre le zonage géométrique du
Géoportail :

- 24 parcelles en **Acu**, 2 en **Ncu**, 2 en **U4b** (zone majoritaire de chacune) → puces « Acu · Ncu ·
  U4b » exactes.

**Limites, à dire plutôt qu'à corriger**
1. **Une puce = la zone majoritaire de chaque parcelle.** Les morceaux minoritaires n'apparaissent pas :
   BE0002 est à **11 % en zone N**, AX0761 à 32 % en Acu, BE0001 à 2 % en N. La zone **N** ne figure
   donc pas sur le bloc.
2. **Les puces sont par ordre alphabétique**, sans poids : Acu (24 parcelles) pèse autant que U4b (2) à
   l'œil.
3. **97 blocs** ont au moins une parcelle sans zone connue (RNU notamment) ; elle est omise sans le dire.
4. **Pas de « i »** pour dire ce qu'est « Acu » (zone agricole, sous-secteur).

**Ce que je propose** : un « i » sur les puces (« zone majoritaire de chaque parcelle · N parcelles par
zone »), et le nombre de parcelles dans la puce (« Acu ·24 »). C'est une retouche A ; aucun chiffre ne
change.

Preuve :

```sql
-- recalcul des puces des 11 181 blocs : 0 écart
WITH r AS (SELECT b.id, b.zonages,
  (SELECT array_agg(DISTINCT coalesce(z.zone_lib, z.zone_fam)::text ORDER BY coalesce(z.zone_lib, z.zone_fam)::text)
     FROM parcel_bloc_membres m JOIN parcel_zone_plu z ON z.idu = m.idu WHERE m.bloc_id = b.id) recalc
  FROM parcel_blocs b)
SELECT count(*) FILTER (WHERE coalesce(zonages, '{}'::text[]) IS DISTINCT FROM coalesce(recalc, '{}'::text[])) FROM r;
```

Le contrôle géométrique du bloc 45376 utilise `spatial_layers` (`plu_gpu_zone`) intersecté avec les
parcelles.

---

## Appliqué le 30/11/2026 (ordre : « toutes les familles jusqu'à la fin »)

Un commit par écran, captures `captures/retouches-1129/D<n°>-…__avant.png / __apres.png / __compare.png`.

| N° | Ce qui est fait | Chiffre servi | Commit | Capture |
|---|---|---|---|---|
| 55 | « Aucune exonération … renseignée par DELTA pour cette parcelle » → « Saint-Paul n'a voté aucune exonération facultative (délibérations publiées par la DGFiP) ». Aide « PLAI : exonéré, voir Options » sous « Logement social aidé ». | aucun | `be54c1967` | D55-taxe-exonerations |
| 50 | Un seul « Non couvert » : la liste servie, réécrite sans jargon (« 417 SUP ingérées », « couche non ingérée », « hors GPU » retirés) ; le doublon écrit en dur dans l'écran est supprimé. « Zonage PPR » devient « Zonage PPR réglementaire ». | aucun | `5b2d89d9a` | D50-pieges-i-couverture |
| 51 | Part de la parcelle couverte mesurée par carte. À 95 % et plus, « Toute la parcelle » remplace le bouton « Voir la zone » (il ne rallumait que la parcelle). Sinon le bouton reste. CP0755 : 3 cartes à 100 % ; AB0006 : parts de 0 à 100 %. | aucun (nouvelle mesure, non affichée en chiffre) | `5b2d89d9a` | D51-pieges-toute-parcelle, D51-pieges-zone-partielle |
| 68 | Puces de zones des Blocs triées par poids, avec le nombre de parcelles (« Acu ·48 ») ; un « i » dit que c'est la zone majoritaire de chaque parcelle et compte les parcelles sans zone connue. Recalcul : 0 écart sur 50 blocs. | aucun | `24ccbe302` | D68-blocs-puces, D68-blocs-puces-i |
| 19 | Le « i » et la légende de « Permis (5 ans) » disent ce que la colonne compte : PC, PA, démolitions, déclarations préalables, annulées comprises. SRU : inventaire au 01/01/2024. VEFA : 5 ans avant la dernière vente connue. | **inchangé** (voir ci-dessous) | `0566d6712` | D19-communes-permis-i |
| 23 | Le tableau Radar suit la règle du reste du Radar (RADAR-FIX-3) : « Actives » = en vente + en vente longue ; €/m² sur les seules annonces en vente. | **changé** (voir ci-dessous) | `6f7056377` | D23-radar-marche |

**n° 19 — pourquoi le chiffre n'a pas bougé.** « Permis (5 ans) » pèse 15 % dans le classement composite
des communes (`registre/moteurs/commune.py`). Retirer les 985 annulés déplacerait des rangs. Le texte
dit donc maintenant exactement ce qui est compté ; le calcul reste à ta décision.

**n° 23 — mesure avant/après (base locale).** Test rouge puis vert : `tests/test_retouches_1129_radar_marche.py`.

| | Avant | Après |
|---|---|---|
| Actives (île) | 164 | **200** (= Radar) |
| €/m² bâti (île) | 3 144 (n 444, dont 251 retirées) | **3 303** (n 193) |
| €/m² terrain (île) | 275 (n 22) | 241 (n 5) |
| Lignes qui bougent | | 24 sur 25 |
| Médiane bâti sous le seuil de 5 | | 9 communes de plus (Étang-Salé, Trois-Bassins, Petite-Île, Saint-Benoît, Saint-Joseph, Sainte-Marie…) |

L'écart demandé/acté de la fiche commune lit la même ligne : il suit. Délai médian et taux d'échec
(annonces clôturées, par définition) ne bougent pas. Tests Radar existants : 28 verts.

**n° 45** est traité en famille E (refonte du Comparateur).

## n° 19 — mesure seule : sans les permis annulés (30/11/2026, rien changé)

Rang = classement composite des communes (5 axes, poids par défaut), servi par `/comparateur-communes`. Aucun écran ne lit `score_composite` ; la colonne affichée est le compte lui-même. Base locale, lecture seule ; script `mesure19.py`.

| Commune | Permis (5 ans) avec annulés | sans annulés | annulés | rang avant | rang après |
|---|---|---|---|---|---|
| Saint-Denis | 1 261 | 1 191 | 70 | 1 | 1 |
| Saint-Pierre | 1 826 | 1 715 | 111 | 2 | 2 |
| Saint-Paul | 1 970 | 1 882 | 88 | 3 | 3 |
| Les Trois-Bassins | 279 | 246 | 33 | 4 | 4 |
| Petite-Île | 460 | 417 | 43 | 5 | 5 |
| Saint-Leu | 722 | 665 | 57 | 6 | 6 |
| Le Tampon | 1 286 | 1 204 | 82 | 7 | 8 ▼ |
| Cilaos | 145 | 143 | 2 | 8 | 7 ▲ |
| Les Avirons | 317 | 281 | 36 | 9 | 9 |
| Saint-Joseph | 980 | 964 | 16 | 10 | 10 |
| Saint-Louis | 1 177 | 1 079 | 98 | 11 | 12 ▼ |
| Entre-Deux | 249 | 233 | 16 | 12 | 11 ▲ |
| Salazie | 169 | 163 | 6 | 13 | 13 |
| Saint-Benoît | 913 | 846 | 67 | 14 | 14 |
| L'Étang-Salé | 468 | 430 | 38 | 15 | 15 |
| La Possession | 564 | 533 | 31 | 16 | 16 |
| Saint-Philippe | 160 | 150 | 10 | 17 | 17 |
| Saint-André | 826 | 781 | 45 | 18 | 18 |
| Le Port | 418 | 400 | 18 | 19 | 19 |
| La Plaine-des-Palmistes | 335 | 315 | 20 | 20 | 20 |
| Sainte-Marie | 640 | 596 | 44 | 21 | 21 |
| Sainte-Rose | 168 | 167 | 1 | 22 | 22 |
| Sainte-Suzanne | 475 | 441 | 34 | 23 | 23 |
| Bras-Panon | 265 | 246 | 19 | 24 | 24 |

4 rangs sur 24 bougent (Le Tampon 7→8, Cilaos 8→7, Saint-Louis 11→12, Entre-Deux 12→11) ; 985 annulés sur 16 073 (6,1 %). Décision Vic attendue.

**Décision Vic (30/11) : annulés retirés — fait.** CTE `permis` de `registre/moteurs/commune.py` filtrée par
`NOT COALESCE((permis_classe.annule_sql()), false)` : la règle de l'outil Permis, aucune nouvelle. Les 24
valeurs servies par `/comparateur-communes` sont exactement le tableau « Sans annulés » ci-dessus (vérifié
sur la route). Le « i » et la légende disent « annulées non comptées ». Test : `tests/test_retouches_1129_permis_5ans.py`
(3, rouge puis vert). **Réserve** : l'écran de l'outil Permis n'a pas de fenêtre « 5 ans » (12/24/48/72 mois/Tout),
la termine à la dernière date Sitadel (30/09/2026) au lieu d'aujourd'hui et compte les annulés (Saint-Denis
1 323 sur 60 mois) ; le test compare donc la colonne à la RÈGLE de l'outil Permis sur la même fenêtre
(Saint-Denis 1 191, Saint-Pierre 1 715), pas à son écran. Au passage : `tests/test_barometre.py` attendait
encore « île entière » (libellé devenu « Toute l'île » en famille A, n° 71) — test aligné.
