# DÉCISIONS À PRENDRE — session autonome du 30/11/2026 (CORRECTIONS 2 à 6)

Branche `fix/corrections-2-6`, worktree `~/Desktop/labuse-corrections`. Pour chaque question : le
comportement ACTUEL est laissé en place ; options, chiffres, recommandation.

---

## CORRECTION-2

### C2-D1 — Bâti BD TOPO compté 2 à 3 fois dans d'autres calculs (dont le Bilan)

`spatial_layers kind='batiment'` = 817 506 lignes pour 513 930 géométries (chargement en double/triple
par commune). Corrigé dans ce lot (règle « union », sans effet Bilan) : `parcel_bati_emprise` (dormants),
emprise du pré-dossier. **Laissés en l'état** car leur correction bouge un chiffre décidé ailleurs :

| Lecteur | Effet du double compte | Ce que bouge la correction |
|---|---|---|
| `faisabilite/residuel.py` `_BATI_ASSIETTE` (bâti retranché de la capacité, « résiduel après existant ») | sur l'échantillon des 203 bilans de garde, **99 parcelles** ont un bâti additionné en double : 60 139 m² comptés pour 36 983 m² réels | le Bilan (SDP résiduelle, puis charge foncière) d'environ la moitié des parcelles bâties |
| `scoring/score_v.py` (entrée de scoring) | idem | le prochain run de score (q_v20 figé : aucun effet tant qu'il n'est pas rejoué) |
| `cascade/context.py`, `ingestion/division_or.py`, `ingestion/ortho_piscines.py` | idem | tuiles gelées, Division en or (masquée), détection piscines |

Options :
1. **Union partout** (même règle que `bati.emprise_bati_bdtopo_m2`) : le Bilan retranche le vrai bâti ; ≈ 99/203 bilans changent (à mesurer à l'euro avant de jouer).
2. **Dédoublonner `spatial_layers`** (303 576 lignes supprimées, écriture lourde, A-AUTORISER) : tous les lecteurs deviennent justes d'un coup, y compris ceux qui additionnent.
3. Laisser (actuel).

**Recommandation : 2** (la cause), précédée de la mesure à l'euro des bilans ; à défaut 1 lecteur par lecteur.
Le test structurel `tests/test_correction2_millesimes.py::test_structurel_emprise_batiment_union` nomme ces 5 exemptions.

### C2-D2 — Charger le DVF 2026-S1 par parcelle bouge-t-il des bilans ?

Mesuré sans écrire : avec le DVF 2026-S1 chargé (et les autres lots), **0 bilan sur 43** ne bouge (échantillon réduit de 200 à 40 + 3 témoins). Estimer change pour 22 parcelles sur 31 (HE0354 2 444 → 2 564 €/m²), le terrain nu 2026 est servi. **Recommandation : autoriser le lot `dvf`** ; refaire le garde-fou sur 200 parcelles avant si l'on veut la marge du mandat.

### C2-D3 — Signal ZAN : garder la période 2021-2024 ou passer à 2021-2025 ?

Le fichier Cerema 2011-2025 publie maintenant la consommation 2024-2025. Le chargeur garde les deux
périodes de la table (2011-2021 et 2021-2024, méthode `api/rarete.py` inchangée). Saint-Denis 2021-2024 :
82,4 ha (ancien fichier) → 43,2 ha (nouveau, mêmes années, méthode Cerema révisée) ; 2024-2025 : 5,6 ha.

Options : (1) garder 2021-2024 sur le nouveau fichier (fait, dans le lot `enaf`) ; (2) rythme sur 2021-2025
(4 ans, plus récent) : demande une colonne `conso_2021_2025_m2` (écriture de schéma) et change le texte de méthode.
**Recommandation : 2** après le lot `enaf`, la période la plus récente publiée.

### C2-D4 — Collecte Radar arrêtée depuis le 29/10/2026

Diagnostic (lecture seule) : dernière passe automatique de l'extension de capture le **27/10/2026 00:42**
(`pige_passes`, source `auto`, 3 passes « nouvelles / relecture / confirmation »), dernière saisie
d'annonce le **29/10/2026 17:04** (`pige_annonces.date_saisie`, dépôt manuel). Aucun journal du cycle de
capture n'est dans le dépôt : la capture vient de l'extension navigateur, hors de LABUSE ; sur ce Mac le
répertoire de captures `/srv/labuse/pige/captures` est inaccessible en écriture (journal de démarrage de
l'API). Cause la plus probable : l'extension (ou le poste qui la fait tourner) n'a plus tourné après le 27/10.

Fait dans ce lot : le stock est daté partout où il est compté (« annonces relevées jusqu'au 29/10/2026 »,
`pige.marche.releve_stock`). **Non fait** : relancer une collecte (écriture). Question : relancer la
capture, et sur quel poste ?

### C2-D5 — Sources bloquées

- **BODACC** : l'API opendatasoft du BODACC répond « Too many requests on the domain » (quota mensuel du
  domaine dépassé, remise à zéro le **01/12/2026 00:00 UTC**). Relancer `labuse ingest-bodacc` après.
- **RNE** : `labuse ingest-inpi-rne` demande les identifiants INPI de `~/Desktop/labuse/.env` et ≈ 2 h
  d'appels ; non lancé (écriture `pm_dirigeants`). À autoriser.

---

## CORRECTION-3

### C3-D1 — Tri « toiture » de la Prospection solaire

La toiture servie est désormais l'emprise BD TOPO (union) de la fiche (97413000DI0361 : 243 → 59 m²,
11,8 kWc, 15 210 kWh/an). Le TRI « toiture » porte sur 431 663 parcelles : impossible de mesurer l'union
à la volée. Fait : le tri lit `parcel_emprise_bdtopo` (même règle) **si elle existe** ; sinon la toiture
n'entre pas dans le tri (jamais l'emprise de scoring) et la page est mesurée à la volée.
Question : autoriser la construction de `parcel_emprise_bdtopo` (A-AUTORISER, lot `emprise`, ≈ 431 663
lignes, prouvée sur l'essai) ? **Recommandation : oui** — sans elle, « Top parcelles » ne départage
plus les parcelles d'une même maille PVGIS par leur toit.
Non fait : la ligne séparée « détection CoSIA 2025 : N m² — Estimé » quand CoSIA voit plus de toit
(la fiche sert déjà `cosia_detecte_m2` à part).

### C3-D2 — Piscines : « un seul compteur » (RECETTE-PROD-1 #9) contre « deux nombres » (CORRECTION-3)

Le mandat CORRECTION-3 (29/11) demande deux nombres distincts ; une décision antérieure (RECETTE-PROD-1
#9, « précision Vic ») avait imposé un compteur unique sans notion de statut. **Appliqué : le mandat le
plus récent** (12 561 confirmées · 11 629 à confirmer ; la fiche montre « Piscine à confirmer »). Si la
décision #9 doit primer, le retour est le seul commit front de `6b0566cba` (ProspectionSolaire.tsx).

### C3-D3 — Bug trouvé : dirigeant jamais servi sur la fiche (requête cassée)

`api/app.py` (bloc dirigeant de la fiche, ≈ l. 6985) : `ORDER BY (age BETWEEN 18 AND 110) DESC,
date_naissance ASC` porte sur une sous-requête qui n'expose pas `date_naissance` → erreur SQL avalée par
le `begin_nested` → **le dirigeant (nom, âge) n'est jamais servi** (constaté sur 97414000EN1148).
Correction d'une ligne : `ORDER BY (age BETWEEN 18 AND 110) DESC, age DESC NULLS LAST`.
Non appliquée : elle fait apparaître des NOMS de personnes physiques sur toutes les fiches de PM
(question RGPD / diffusibilité à trancher). **Recommandation : corriger**, la requête filtre déjà
`diffusible` ailleurs ; vérifier ce filtre ici avant.

### C3-D4 — Successions : place des parcelles « rien à bâtir »

Écrit dans le code : elles restent listées (le signal porte sur la société), EN QUEUE, à 0 m² avec la
mention du motif ; les capacités inconnues passent avant elles. Option : les retirer de la liste.

---

## CORRECTION-5

### C5-D1 — Siège fermé d'une société ACTIVE : bloquer, ou écrire à l'adresse du bien ?

Fait (mandat) : bloqué, code `siege_ferme`, motif « vérifier l'adresse de la société ou passer par le SPF ».
127 SIREN actifs ont un siège fermé dans le cache actuel ; sur l'échantillon Courrier, 4 parcelles sur 304
passent d'« adressé » à bloqué pour ce motif. Option : pli « au nom du propriétaire, à l'adresse du bien »
(mention existante `MENTION_PM_BIEN`) quand le bien est bâti et adressé. **Recommandation** : rafraîchir le
cache d'abord (le nouveau siège est souvent connu de l'API), puis garder le blocage pour les cas restants.

### C5-D2 — Département de la Réunion et autres personnes publiques

Jamais relevées (groupe DGFiP « public » exclu de `eligible_sirens`) : 855 SIREN propriétaires sans relevé.
La commande de rafraîchissement les inclut. Question : écrire aux personnes publiques par le Courrier
propriétaire est-il voulu ? (aujourd'hui elles sont bloquées « siège non relevé »).

---

## CORRECTION-6

### C6-D1 (6.I, I1) — Recul séparatif H/2 mesuré à l'égout à Saint-Joseph U5

Le règlement de Saint-Joseph (U5, art. 7.2, p. 77-78) mesure H « jusqu'à l'égout du toit », minimum 3 m.
Le moteur Gabarit ne mesure à l'égout que pour La Possession (`gabarit/builder.py`,
`EGOUT_NIVEAU_COMMUNES = {"97408"}`, règle de NON-HAUSSE à liste fermée). Témoin 97412000AM0852 : recul
3,5 m (égout 7 m) au lieu de 4,5 m → la zone d'implantation AUGMENTE. **Non appliqué** (le mandat en fait
un arrêt-décision). Options : ajouter (97412, U5) avec la citation ; ou laisser. Recommandation : ajouter,
la règle est écrite au règlement ; mesurer avant les bilans des parcelles U5 de Saint-Joseph.

### C6-D2 (6.J, J2) — 1 171 parcelles en code secteur « 99 » (taux non publié)

1 055 Saint-Leu, 97 Le Port, 13 Entre-Deux, 6 Avirons : le taux général s'applique en silence. Le Bilan lit
ce taux (repère 66,9 €/m² à 5 % contre 147,18 à 14 %). Options : (1) garder le taux général, dit « taux de
secteur non publié — taux général à titre indicatif » ; (2) ne pas chiffrer. Écriture préalable : +1 171
lignes marqueur dans `taxe_amenagement_secteur`. **Rien fait** ; recommandation : (1), après mesure des
bilans de ces 1 171 parcelles.

### C6-D3 (6.G, G2) — 7 913 parcelles gagnent une contrainte « programme imposé »

Appliqué (mandat). Vérifier sur 3-4 communes que les libellés 37 chiffrés sont bien des obligations de
programme (et pas des renvois descriptifs) ; sinon restreindre le motif.

---

## Réponses du 30/11/2026 (après-midi) et ce qui en a été fait

| Question | Décision | Fait |
|---|---|---|
| C2-D1 bâti en double dans le Bilan | **mesure seulement** | Mesuré, rien appliqué (voir ci-dessous) |
| C2-D2 DVF 2026-S1 | oui | lot `dvf` joué ; 203 bilans de garde : 0 écart |
| C2-D3 période ZAN | option 2 (2021-2025), dans la suite de CORRECTION-6 | **non fait aujourd'hui** (colonne + texte de méthode à écrire) |
| C3-D1 table d'emprise du Solaire | oui | lot `emprise` joué (431 663 parcelles) |
| C3-D3 dirigeant de la fiche | corriger SEULEMENT si le filtre « diffusible » est appliqué | **non corrigé** : la requête `_pm_dirigeant` (`api/app.py`) ne filtre PAS `diffusible` (aucun `WHERE diffusible`). En base, 2 995 dirigeants personnes physiques d'entreprises NON diffusibles ont un nom. Corriger l'ORDER BY sans ce filtre exposerait leurs noms. Correction possible plus tard : ajouter `AND diffusible IS TRUE` puis l'ORDER BY, avec un test. |
| C3-D4 « rien à bâtir » | garder en queue | inchangé (déjà en queue) |
| C5-D1 siège fermé | garder le blocage après rafraîchissement | inchangé ; rafraîchissement joué |
| C5-D2 personnes publiques | bloquées, motif clair « personne publique » | **fait** : code `personne_publique`, motif « Personne publique : pas de courrier propriétaire — s'adresser au service foncier de la collectivité ou de l'établissement », règle unique `proprietaire_type.classify_dgfip` ; test `test_09` (Département 97416000CD0062) |
| C6-D1 Saint-Joseph U5 | **mesure seulement** | Mesuré, rien appliqué (voir ci-dessous) |
| C6-D2 code 99 | option 1, aucun montant ne bouge | **code fait** : le marqueur 99 est gardé à l'ingestion DELTA, jamais servi comme taux ; la parcelle reçoit le taux général avec « … · taux de secteur non publié — taux général à titre indicatif ». Test `test_J2` (montant identique). Les 1 171 lignes marqueur demandent une ré-ingestion DELTA (réseau) : **à autoriser** (A-AUTORISER.md), non jouée. |
| C6-D3 libellés 37 | montrer 5 libellés × 4 communes | voir ci-dessous : **une seule commune, un seul libellé** |
| Piscines, Radar | attendre | rien changé |

### C2-D1 — mesure à l'euro (203 bilans de garde)

`scripts/mesure_c2d1_bilan_bati.py` → `docs/audit-2026-11/decisions/c2d1_bilans.{json,md}`. La requête du Bilan
`faisabilite/residuel._BATI_ASSIETTE` est remplacée, dans le seul processus de mesure, par la règle union.

- 99 des 203 parcelles ont un bâti additionné en double sur leur portion U/AU : 42 570 m² comptés pour 19 414 m² réels.
- **0 bilan sur 203 ne change, à l'euro** (charge foncière basse / centrale / haute, CA, SDP, verdict). q_v20 inchangé.
- Raison : cette requête ne sert qu'au « résiduel après existant » des parcelles À CHEVAL sur deux zones
  (`compute_residuel`, branche `0 < pct_constructible < 100`) ; la charge foncière du Bilan n'en dépend pas, et
  la branche mono-zone (`stats_batch`) compte déjà en union. L'effet porte sur l'affichage du résiduel
  (Potentiel à bâtir des parcelles à cheval), pas sur les euros.

### C6-D1 — Saint-Joseph U5, article 7.2 (texte exact du PDF)

Source : `97412_Reglement_20251210.pdf` (Géoportail, `DU_97412`), **page PDF 78** (folio imprimé 77), suite page 79 :

> 7.2 - Règle générale
>
> Les constructions peuvent être implantées sur une seule limite séparative ou en retrait.
>
> Dans les secteurs U5cv et U5cvd, les constructions peuvent être implantées sur deux limites séparatives.
>
> En cas de retrait de la construction, la distance comptée horizontalement de tout point de la façade au point le plus proche de la limite séparative, doit être au moins égale à la moitié de la hauteur (H) de la façade concernée, avec un minimum de 3 mètres. La hauteur (H) est mesurée du sol existant après travaux jusqu'à l'égout du toit.
>
> Lorsque sur l'unité foncière contiguë au terrain d'assiette du projet il existe déjà un bâtiment implanté en mitoyenneté, il convient de privilégier cette limite séparative.
>
> Certains éléments de constructions tels que les éléments de modénature, les débords de toiture, les descentes d'eaux pluviales, les perrons non clos, les balcons, les éléments architecturaux ainsi que les parties enterrées [p. 79] de la construction peuvent toutefois occuper l'emprise de la marge de recul dans la limite de 0,40 mètre à partir de la façade et sous réserve des dispositions prévues au Code Civil.
>
> La contiguïté du bâtiment principal sur la limite séparative devra présenter une rupture au maximum tous les 15 mètres pour les bâtiments à usage d'habitation et tous les 20 mètres pour les constructions à usage de commerces, activités de services, bureaux, etc. Cette rupture devra présenter une profondeur au moins égale à 5 mètres en mitoyenneté et une largeur au moins égale à 3 mètres.

Bilans U5 avant/après : `scripts/mesure_c6d1_u5.py` (ajout de 97412 à `EGOUT_NIVEAU_COMMUNES` dans le seul
processus de mesure) → `docs/audit-2026-11/decisions/c6d1_u5.{json,md}` — chiffres plus bas (C6-D1 — résultat).

### C6-D3 — libellés « programme imposé » (prescription 37)

Toute l'île ne porte la prescription 37 que dans **une commune, Le Port** (38 polygones, 2 libellés distincts) ;
il est donc impossible d'en montrer 5 sur 4 communes. Les 2 libellés :

| Libellé (champ `libelle` = `name`) | polygones | surface | retenu « programme imposé » ? |
|---|---:|---:|---|
| « 100% logements libres et intermédiaires » | 27 | 407 ha | oui — **7 913 parcelles sur 10 277** du Port |
| « Non réglementé » | 11 | 81 ha | non |

C'est bien une obligation de programme : le règlement du Port (`97407_reglement_20241209.pdf`, article Ua 3
p. 23 ; mêmes phrases Ub 3 p. 37, Uc 3 p. 52, Ud 3 p. 67) dit que « La part de logements libres et intermédiaires
à réaliser est fixée par l'annexe cartographique n°2 plan des périmètres particuliers - carte de mixité
sociale », avec une exception en quartier prioritaire de la politique de la ville.

### C6-D1 — résultat de la mesure (9 255 parcelles U5 de Saint-Joseph, avant / après)

`docs/audit-2026-11/decisions/c6d1_u5.{json,md}`, 0 erreur de calcul, q_v20 inchangé.

| Zone | parcelles | bilans qui changent | écart de charge foncière |
|---|---:|---:|---:|
| U5 | 5 560 | 0 | 0 € |
| U5cv | 47 | 0 | 0 € |
| U5cvd | 223 | 0 | 0 € |
| U5ma | 570 | 0 | 0 € |
| U5ru | 1 674 | 11 | 0 € |
| U5vi | 1 181 | 6 | 0 € |

- **Aucun euro ne bouge** : à Saint-Joseph le Bilan ne chiffre pas de charge foncière en U5 (« Charge foncière de
  marché non atteignable sur cette commune — le collectif y est majoritairement social ou aidé »), avant comme après.
  Le témoin 97412000AM0852 est dans ce cas, identique avant/après.
- **17 parcelles perdent leur bilan** (11 U5ru, 6 U5vi, ex. 97412000CZ1100, 97412000AO0497) : avec l'égout niveau
  par niveau, `compute_bilan_servi` ne rend plus rien (ni bilan ni motif), là où il rendait le motif ci-dessus.
  Si l'on applique la règle, il faut d'abord comprendre et corriger ce cas (écran vide = régression).
- Recommandation : appliquer seulement après correction de ces 17 « bilans vides », en restreignant la liste fermée à
  (97412, U5*) et non à toute la commune.

### Décisions du 30/11/2026 (fin d'après-midi), après les mesures

- **C2-D1** (bâti en double, 99/203 parcelles, 0 € de bilan) : **rien maintenant — à faire avec le prochain recalcul du classement.**
- **C6-D1** (Saint-Joseph U5, égout) : **à appliquer dans la suite de CORRECTION-6**, seulement après correction du cas
  des 17 parcelles qui perdent leur bilan (U5ru 11, U5vi 6, ex. 97412000CZ1100) ; mesure avant/après exigée,
  **aucun bilan ne doit disparaître**. Liste fermée restreinte à (97412, U5*).
- **C6-D3** (Le Port, prescription 37) : **pas une contrainte** pour un promoteur privé → information neutre
  « Mixité sociale : 100 % logements libres et intermédiaires (pas de logement social à prévoir) », article Ua 3 ;
  ni alerte, ni « programme imposé ». Appliqué le 30/11 (code + tests).
- **Piscines** (C3-D2) : deux nombres, « 12 561 piscines confirmées » en principal, « 11 629 détections à confirmer »
  en secondaire avec une info-bulle « i » ; jamais de total. Appliqué le 30/11 (code + tests).
