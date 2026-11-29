# RETOUCHES-1129 — Famille C (bugs) — rapport

Branche `fix/retouches-1129`, commits locaux (rien poussé, rien fusionné). Base `labuse` en lecture seule.
Captures : `captures/retouches-1129/C<n°>-…__avant.png / __apres.png / __compare.png`.

## Couverture par les mandats CORRECTION-1 à 6

| N° | Bug | Couvert ? |
|---|---|---|
| 3 | Badge « révision » faux (Le Tampon, Saint-Benoît) | **Couvert par CORRECTION-6 A2** — non corrigé ici |
| 11, 15, 22, 37, 41, 48, 53, 66, 77 | — | Non couverts (CORRECTION-2 parle des dormants, mais d'un écart 862/893, pas du « 0 ») |

## Résultat

| N° | Bug | Cause | Test qui échouait | Correction | Commit | Preuve écran |
|---|---|---|---|---|---|---|
| 11 | Recherche PLU « cloture » → « Erreur de recherche. » | **Non reproductible** : branche, et ton instance :8000/:5173 → 200, 10 extraits ; 24 communes × 6 requêtes → 0 erreur. Seule cause possible : un refus passager du serveur (503 « service chargé », serveur injoignable) que l'écran masquait | `PluRechercheErreur.test.tsx` (2) | Le message reprend le motif du serveur ; « Réessayer » relance la même recherche | `7d8524fe5` | C11-plu-recherche-refusee |
| 15 | Permis dormants : 0 | La preuve « aucun bâtiment détecté » lit `parcel_bati_emprise`. Là où cette couche n'existe pas (ou est vide), le code comptait 0 dormant **sans le dire**. L'installation de ta capture ne l'avait pas ; la base locale l'a (862) | `test_retouches_1129_dormants.py` (2), `PermisDormantIndispo.test.tsx` | Dormant = inconnu (`null` + motif), jamais 0 : « — » à l'écran, motif dans le « i » et au pied de liste. Définition et chiffres inchangés quand la couche est là | `2959feffe` | C15-…-sans-mesure, C15-…-base-reelle (862) |
| 22 | 8 ou 9 trimestres | Fenêtre voulue : 8 trimestres de ventes DVF + permis jusqu'à leur propre horizon (Sitadel publie avant DVF) = 9 lignes. Seule la phrase « sur 8 trimestres » écrite en dur était fausse | `EvolutionTrimestres.test.tsx` (rouge sur l'ancien code) | Déjà corrigée par le n° 21 (le nombre réel est affiché) ; verrou ajouté | `99cd831b2` (+ `af6822ec9`) | A21-evolution-marche-entete |
| 37 | Veille : « depuis 12/10/2020 » → 0 | **Non reproduit** : branche et :8000 → 1 471 (Saint-Denis + promoteur : 149). Seul chemin vers 0 : le filtre écarte **en silence** les permis sans date de dépôt exploitable (ni jour, ni année `an_depot`) ; si une installation n'a pas l'année de dépôt, tout disparaît | `test_retouches_1129_veille_depuis.py` (3), `VeilleDepuisInconnu.test.tsx` | L'API compte ces permis impossibles à dater, l'écran le dit en ambre. Sélection inchangée | `a305d4cd3` | C37-…-sans-date (simulé), C37-…-base-reelle (139 signalés) |
| 41 | Scan : les exemples disparaissent au retour | Le « ← Retour » remettait les portes sans oublier la dernière recherche | `ScanExemplesRetour.test.tsx` | Le retour vide aussi la recherche | `621a3eaca` | C41-scan-exemples-apres-retour |
| 48 | Pièges et risques : « Couverture inconnue » sur 5 familles, partout | La couverture n'est « démontrée » que si la couche est enregistrée pour la commune. Or 50 pas géométriques, ZNIEFF, ravines (DPF), zones humides et mesures compensatoires sont chargées pour **toute l'île**, sans commune : elles tombaient en « inconnu » sur 100 % des parcelles alors qu'elles sont contrôlées | `test_retouches_1129_couverture_ile.py` (6 rouges sur 7 avant) | Liste NOMMÉE `COUCHES_ILE_ENTIERE` dans `servitudes.py` (chaque couche vérifiée dans son module d'ingestion) : présente en base → couvre les 24 communes. Pas de règle « commune vide = île » (le PEB de Roland Garros est sans commune mais vient du seul PLU de Sainte-Marie). **40 parcelles : mêmes 146 contraintes ; les 5 familles quittent « inconnu » ; vrais inconnus inchangés** (bruit aéroportuaire 29, ANC 20, préemption 13, SIS 16, prescription 2) | voir journal | C48-pieges-couverture, C48-pieges-couverture-i (le « i ») |
| 53 | Structure d'âge 20 % puis 0 % | Le calcul changeait une tranche **manquante** en 0 (`int(v or 0)`, `zone.py`) ; l'installation de la capture a des tranches vides (ici complètes) | `test_retouches_1129_structure_age.py` (4), `StructureAge.test.tsx` | Tranche absente → « — » (null) ; partielle → rapportée aux IRIS renseignés, « * » ; note « incomplète ». **80 zones réelles : 0 écart** | `687f6a68d` (accord Vic après ARRÊT) | C53-age-recensement-incomplet (simulé), C53-age-base-reelle |
| 66 | Blocs : parcelles non cochables | Les cases n'existaient que pour un bloc de plus de 8 parcelles | `BlocsCochables.test.tsx` | Une case par parcelle partout ; petit bloc tout coché d'office | `46f04c2ff` | C66-blocs-petit-bloc-cases |
| 77 | Analyse : « 0 parcelles analysées », long | Pendant le calcul (4,3 s île / 2,6 s commune à froid, puis cache 30 s), l'écran montrait `?? 0` : un compte inconnu affiché comme nul | `AnalyseChargement.test.tsx` | « Analyse en cours… » + oiseau ; « … » pour le foncier public. Requête inchangée | `81e060388` | C77-analyse-pendant-calcul (avant = ta capture p. 39) |

## n° 53 — d'abord en ARRÊT, corrigé après ton accord

- L'ARRÊT : la cause était dans un calcul (`int(v or 0)`). Correction validée par toi, puis faite.
- Pour vérifier l'installation de la capture (lecture seule) : `SELECT count(*), count(pop_1529), count(pop_75p) FROM iris_rp;`

## Vérifications

- `tsc` vert ; tests front ciblés 19 fichiers / 52 tests verts ; tests Python ciblés 26 verts.
- Échecs préexistants (identiques sur main) : `test_veille_promoteurs.py` ×3, `test_chasse_invariants_fix1.py` ×2, `test_nu5_fix_1.py` ×1, et ceux déjà notés en famille A (`test_exigu_fix_1` ×5, `test_simulplu` ×3).
- Aucune écriture en base. Pour retrouver les dormants sur l'installation concernée, il faudrait construire `parcel_bati_emprise` (écriture, à autoriser).
