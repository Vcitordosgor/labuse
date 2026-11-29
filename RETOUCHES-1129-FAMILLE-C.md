# RETOUCHES-1129 — Famille C (bugs) — rapport

Branche `fix/retouches-1129`, commits locaux (rien poussé, rien fusionné). Base `labuse` en lecture seule.
Captures : `captures/retouches-1129/C<n°>-…__avant.png / __apres.png / __compare.png`.

## Couverture par les mandats CORRECTION-1 à 6

| N° | Bug | Couvert ? |
|---|---|---|
| 3 | Badge « révision » faux (Le Tampon, Saint-Benoît) | **Couvert par CORRECTION-6 A2** — non corrigé ici |
| 11, 15, 22, 37, 41, 53, 66, 77 | — | Non couverts (CORRECTION-2 parle des dormants, mais d'un écart 862/893, pas du « 0 ») |

## Résultat

| N° | Bug | Cause | Test qui échouait | Correction | Commit | Preuve écran |
|---|---|---|---|---|---|---|
| 11 | Recherche PLU « cloture » → « Erreur de recherche. » | **Non reproductible** : branche, et ton instance :8000/:5173 → 200, 10 extraits ; 24 communes × 6 requêtes → 0 erreur. Seule cause possible : un refus passager du serveur (503 « service chargé », serveur injoignable) que l'écran masquait | `PluRechercheErreur.test.tsx` (2) | Le message reprend le motif du serveur ; « Réessayer » relance la même recherche | `7d8524fe5` | C11-plu-recherche-refusee |
| 15 | Permis dormants : 0 | La preuve « aucun bâtiment détecté » lit `parcel_bati_emprise`. Là où cette couche n'existe pas (ou est vide), le code comptait 0 dormant **sans le dire**. L'installation de ta capture ne l'avait pas ; la base locale l'a (862) | `test_retouches_1129_dormants.py` (2), `PermisDormantIndispo.test.tsx` | Dormant = inconnu (`null` + motif), jamais 0 : « — » à l'écran, motif dans le « i » et au pied de liste. Définition et chiffres inchangés quand la couche est là | `2959feffe` | C15-…-sans-mesure, C15-…-base-reelle (862) |
| 22 | 8 ou 9 trimestres | Fenêtre voulue : 8 trimestres de ventes DVF + permis jusqu'à leur propre horizon (Sitadel publie avant DVF) = 9 lignes. Seule la phrase « sur 8 trimestres » écrite en dur était fausse | `EvolutionTrimestres.test.tsx` (rouge sur l'ancien code) | Déjà corrigée par le n° 21 (le nombre réel est affiché) ; verrou ajouté | `99cd831b2` (+ `af6822ec9`) | A21-evolution-marche-entete |
| 37 | Veille : « depuis 12/10/2020 » → 0 | **Non reproduit** : branche et :8000 → 1 471 (Saint-Denis + promoteur : 149). Seul chemin vers 0 : le filtre écarte **en silence** les permis sans date de dépôt exploitable (ni jour, ni année `an_depot`) ; si une installation n'a pas l'année de dépôt, tout disparaît | `test_retouches_1129_veille_depuis.py` (3), `VeilleDepuisInconnu.test.tsx` | L'API compte ces permis impossibles à dater, l'écran le dit en ambre. Sélection inchangée | `a305d4cd3` | C37-…-sans-date (simulé), C37-…-base-reelle (139 signalés) |
| 41 | Scan : les exemples disparaissent au retour | Le « ← Retour » remettait les portes sans oublier la dernière recherche | `ScanExemplesRetour.test.tsx` | Le retour vide aussi la recherche | `621a3eaca` | C41-scan-exemples-apres-retour |
| 53 | Structure d'âge 20 % puis 0 % | **ARRÊT (touche un calcul)** — voir ci-dessous | — | Non codé | — | — |
| 66 | Blocs : parcelles non cochables | Les cases n'existaient que pour un bloc de plus de 8 parcelles | `BlocsCochables.test.tsx` | Une case par parcelle partout ; petit bloc tout coché d'office | `46f04c2ff` | C66-blocs-petit-bloc-cases |
| 77 | Analyse : « 0 parcelles analysées », long | Pendant le calcul (4,3 s île / 2,6 s commune à froid, puis cache 30 s), l'écran montrait `?? 0` : un compte inconnu affiché comme nul | `AnalyseChargement.test.tsx` | « Analyse en cours… » + oiseau ; « … » pour le foncier public. Requête inchangée | `81e060388` | C77-analyse-pendant-calcul (avant = ta capture p. 39) |

## ARRÊT — n° 53 (structure d'âge)

- **Ici, pas de 0 %** : `iris_rp` a les 6 tranches remplies pour ses 344 IRIS. Sur trois zones réelles, `zone.age_structure_zone` sert par exemple 22 / 17 / 22 / 21 / 13 / 5 % (Saint-Paul). L'écran est juste.
- **Cause probable sur l'installation de la capture** : les colonnes `pop_1529` à `pop_75p` y sont vides (ingestion RP partielle) et le calcul convertit une tranche **manquante** en 0 (`int(v or 0)`, `src/labuse/zone.py:659`). Les pourcentages servis sont alors faux, sans avertissement.
- **Correction proposée (à valider, elle modifie un chiffre servi)** : une tranche sans donnée est servie « non renseignée » (`null`, « — » à l'écran) et la structure est dite incomplète, au lieu de 0 %. Pour vérifier l'installation (lecture seule) :
  `SELECT count(*), count(pop_1529), count(pop_75p) FROM iris_rp;`

## Vérifications

- `tsc` vert ; tests front ciblés 19 fichiers / 52 tests verts ; tests Python ciblés 26 verts.
- Échecs préexistants (identiques sur main) : `test_veille_promoteurs.py` ×3, et ceux déjà notés en famille A (`test_exigu_fix_1` ×5, `test_simulplu` ×3).
- Aucune écriture en base. Pour retrouver les dormants sur l'installation concernée, il faudrait construire `parcel_bati_emprise` (écriture, à autoriser).
