# COCORICO-1 — recette de retouches

Branche `fix/cocorico-1` (depuis `origin/main`), worktree `~/Desktop/labuse-cocorico`.
API sur `:8900`, front sur `:6100`. Un commit par point. Captures dans
`reports/COCORICO-1/captures/`.

## Étape 0 — vérification d'`origin/main`

Les quatre fonctionnalités attendues sont présentes :
- **Page « Études »** : entrée de rail « Études » + page catalogue (vedettes + « Toutes les études »). ✓
- **Menu Outils, 3 familles, « 14 outils »** : panneau Outils « 14 outils pour chercher, comparer et regarder », familles *Le secteur / Sur une parcelle / Prospecter*. ✓
- **Fiche parcelle v9** : fiche overlay à droite, sections repliables. ✓
- **Page acquéreur** : outil `page-acquereur` (clé `hidden` du registre, carte Études + route). ✓

Aucun manquant → poursuite.

## Tableau des 12 points

| # | Point | Fait | Avant | Après | Commit |
|---|-------|------|-------|-------|--------|
| 1 | Menu Outils — hauteur des cartes uniforme (desc. 2 lignes) | ✅ | `p01-outils-avant.png` | `p01-outils-apres-full.png`, `p01-outils-apres-bas.png` | `ff1458b9d` |
| 2 | Annuaire PLU — titre sur 1 ligne + 16 px | ✅ | `p02-04-annuaire-liste-avant.png` | `p02-04-annuaire-liste-apres.png` | `afb504e61` |
| 3 | Annuaire PLU — retrait « Lien vérifié à l'instant. » | ✅ | `p03-pack-integral-avant.png` | `p03-pack-integral-apres.png` | `ea3e99407` |
| 4 | Annuaire PLU — alignement « i » et badges | ✅ | `p02-04-annuaire-liste-avant.png` | `p02-04-annuaire-liste-apres.png` | `c77adb824` |
| 5 | Page Études — dessin d'icône visible au survol | ✅ | `p05-etudes-hover-avant.png` | `p05-etudes-hover-apres.png`, `p05-etudes-hover-standard-apres.png` | `ccecc656f` |
| 6 | Page Projets — tri par date de création (récent en haut) | ✅ | `p06-projets-ordre-avant.png` | `p06-projets-ordre-apres.png` | `dba295e5b` |
| 7 | Page Projets — l'œil ouvre la fiche par-dessus le projet | ✅ | `p07-kanban-avant.png`, `p07-oeil-avant-carte.png` | `p07-oeil-apres-fiche-overlay.png` | `2d5b1bb2f` |
| 8 | Fiche — pied à 4 boutons (384 px) | ✅ | `p08-pied-avant.png` | `p08-pied-apres.png` | `e7e0303b8` |
| 9 | Fiche — 5 liens externes de l'en-tête (test 3 parcelles) | ✅ (aucune correction nécessaire) | `p09-liens-entete-cm0169.png` | idem (aucun changement) | — |
| 10 | Export Excel (.xlsx) aux 3 endroits | ✅ | `p10-liste-brute-avant.png`, `p10-analyse-avant.png` | `p10-liste-brute-export-apres.png`, `p10-analyse-export-apres.png`, `p10-retenues-export-apres.png` | `82d018974` |
| 11 | Outil Communes → Scan patrimoine (porte déménagée) | ✅ | `p11-communes-avant.png`, `p11-scanpatrimoine-avant.png` | `p11-communes-apres.png`, `p11-scanpatrimoine-3portes-apres.png`, `p11-scanpatrimoine-acquisitions-apres.png` | `f2516eea3` |
| 12 | Dates/textes — Pièges et risques + Taxe | ✅ | `p12-procedure-avant.png`, `p12-alea-toute-parcelle-avant.png`, `p12-taxe-prov-communal-avant.png`, `p12-taxe-prov-departemental-avant.png` | `p12-procedure-apres.png`, `p12-alea-toute-parcelle-apres.png`, `p12-taxe-prov-communal-apres.png`, `p12-taxe-prov-departemental-apres.png` | `1057d9c47` |

## Détail par point

### 1 — Menu Outils
Hauteur de carte identique : la description est calée sur **exactement deux lignes**
(`line-clamp-2` + `min-height` de deux interlignes dans `Rail.tsx`). Mesure navigateur :
les 14 cartes à `cardH=82`, `descLines=2`.
**Textes réécrits (8, trop courts, tenaient sur une ligne)** : Communes, Pièges et risques,
Remonter le temps, Comparer des parcelles, Assemblage, Taxe d'aménagement, Courrier
propriétaire, Scan patrimoine. Les 6 autres étaient déjà sur deux lignes et sont inchangés.

### 2 — Annuaire PLU, titre
« 23 PLU en vigueur (24 communes, 1 au RNU) » + son « i » tiennent sur une seule ligne
(`whitespace-nowrap`, interlettrage ramené de `.14em` à `.04em`, sans débordement — mesure :
hauteur 27 px → 14 px, largeur 287 px = scrollWidth). Marge de **16 px** (`mb-4`) sous le titre.

### 3 — Annuaire PLU, texte
Mention « Lien vérifié à l'instant. » retirée de la carte « Télécharger le PLU intégral (.zip) ».
L'état « Vérification du lien… » pendant le chargement reste.

### 4 — Annuaire PLU, alignement
Deux colonnes de largeur fixe par ligne (emplacement « i » `w-4`, emplacement badge `w-20`
aligné à droite, réservés même vides). Mesure : **tous les « i » à x=263**, **tous les badges
à droite=362**, y compris sur la ligne survolée (vérifié sur Saint-Pierre « modification »,
Saint-Philippe « RNU », Cilaos « évolution »).

### 5 — Page Études, survol
Au survol vert (`.hover-fill`), le badge d'icône gardait son fond sombre (`bg-surface-1`) et le
glyphe, forcé en encre sombre, disparaissait (carré noir). Remède identique à `.lc-ic` (fiche
commune) : le badge s'éclaircit au survol (classe `etude-doc-ic` + règle CSS). Glyphe visible au
survol sur **vedette et cartes standard**.

### 6 — Page Projets, ordre
Tri de la liste par **date de création décroissante** (`created_at`, repli `proposee_at`) au lieu
du « travail restant d'abord ». Vérifié : « Projet — toute l'île » (01/11) en tête, puis JC et
STEPH (04/09), hhhh (31/08)…

### 7 — Page Projets, l'œil
L'œil basculait sur la Carte (`focusParcelle {ortho:true}`). Il ouvre désormais la fiche en
**surimpression** via `select` (pose `selectedIdu` sans changer de vue) : la vue reste `projets`,
`openProjet` intact, le kanban ne se démonte pas. Vérifié : clic → fiche overlay à droite,
kanban présent, pas de carte ; **défilement préservé** (scroll 200 avant → 200 après ouverture) ;
la croix revient au projet dans l'état exact.

### 8 — Fiche, pied
Sous « + CRM » / « + Projet », rangée de **quatre boutons sur une ligne, grille 384 px** :
Dossier (le PDF actuel, logique de quota inchangée) · Gabarit · Acquéreur · Estimer. Mesure :
grille = 384 px, 4 tuiles sur la même ligne. Chaque bouton ouvre le bon outil **sur la parcelle**
(vérifié 97415000CM0169 : Gabarit → « CM 0169 · U6b », Acquéreur → Page acquéreur Saint-Paul,
Estimer → Estimer un bien pré-rempli). Les portes des sections (Gabarit → Potentiel, Estimer →
Marché…) restent inchangées, ces quatre viennent **en plus**.

### 9 — Fiche, liens externes de l'en-tête
Les cinq liens sont des fonctions pures testées (`liensExternes.ts`). Test sur les 3 parcelles :

| Icône | 97407000AL1617 (adresse) | 97407000AS1279 (sans adresse) | 97415000CM0169 | Verdict |
|-------|--------------------------|-------------------------------|----------------|---------|
| Cadastre Géoportail | centroïde `c=55.292766,-20.945674` | centroïde `c=55.300427,-20.935388` | centroïde `c=55.301367,-21.041783` | **bon** (toujours le centre de la parcelle) |
| Pages Jaunes | adresse exacte `2 Avenue Pasteur, 97420 Le Port` | repli commune `Le Port` (annoncé) | adresse `62 Chemin de la Cure, 97423 Saint-Paul` | **bon** |
| Google Maps | `query=-20.945674,55.292766` (lat,lon) | `query=-20.935388,55.300427` | `query=-21.041783,55.301367` | **bon** (centroïde) |
| Errial (Géorisques) | adresse exacte | repli commune `Le Port` (annoncé) | adresse exacte | **bon** |
| Google Earth | `@-20.945674,55.292766` | `@-20.935388,55.300427` | `@-21.041783,55.301367` | **bon** (centroïde) |

**15/15 corrects, aucune correction nécessaire.** Les liens à coordonnées (cadastre, Maps, Earth)
pointent toujours le centroïde de la parcelle — y compris sans adresse (= « le centre de la
parcelle »). Les liens à adresse (Pages Jaunes, Errial) utilisent l'adresse exacte quand elle
existe, sinon la commune, repli annoncé (badge `commune_seule`) — ces services ne prennent pas de
coordonnée, la commune est le meilleur repli. Aucun commit (aucun changement de code).

### 10 — Export Excel (.xlsx)
Bouton « Exporter en Excel » à trois endroits : **Liste brute** (en-tête du panneau), **Analyse
LABUSE** (en-tête de l'écran Analyse), **Retenues** d'un projet (pied de colonne). Backend :
classeur partagé `exports/listes_xlsx.py` (openpyxl) + deux routes qui **réutilisent la requête de
liste déjà servie, sans recalcul** :
- `GET /export/liste.xlsx` → `_q_v2_list` (mêmes critères, même run servi `q_v20`) ; colonnes IDU,
  Adresse, Commune, Surface cadastrale, Zone PLU, Bâti ou nu, SDP restante, Pièges et risques,
  Propriétaire (personne morale), + **Score LABUSE** (bande) et **Signal** pour l'analyse.
- `GET /projets/{pid}/retenues.xlsx` → `projet_parcelles` (retenues servies en entier, non paginées).

Nom du fichier (serveur) : `LABUSE - <liste ou projet> - JJ-MM-AAAA.xlsx` (vérifié :
`LABUSE - JC - 13-12-2026.xlsx`). Proxy dev : `/export` ajouté (`test_proxy_dev_couvre_routes_api`
= 3 passed).

**Vérifié avec données réelles** : export des retenues du projet JC → 45 lignes, en-têtes exacts,
valeurs servies (IDU, adresse, commune, surface arrondie, bâti/nu). Les deux routes liste
répondent 200 avec les bons en-têtes et les bonnes colonnes (brute 9 colonnes, analyse 11).

**Plafond posé** : `_EXPORT_LISTE_CAP = 3000 lignes` pour la liste brute/analyse — protège la base
partagée (pas de requête géante pendant l'audit en parallèle) et tient sous 30 s. Au-delà, l'écran
feuillette déjà. Les retenues (décidées) sont petites et servies en entier (pas de plafond utile).

**Colonnes volontairement vides (valeurs non servies à l'écran, aucun recalcul)** :
- « Nombre de pièges et risques » : **non servi au niveau liste** sur AUCUNE des trois listes ; son
  calcul par parcelle serait géométrique lourd (interdit ici). Colonne présente, vide.
- Pour l'export **Retenues** : Zone PLU, SDP restante, Propriétaire (personne morale) ne sont pas
  servis dans la ligne du kanban → colonnes vides (Score/Signal absents car l'export retenues n'est
  pas l'analyse).

**Limite de recette** : dans cette instance de dev, `/filtre` renvoie 0 pour `q_v20` (les stats de
scoring de ce run ne sont pas matérialisées localement, et la base partagée est sous charge
d'audit). Les exports **Liste brute** et **Analyse LABUSE** produisent donc, ici, un classeur à
en-têtes mais 0 ligne de données ; le chemin de code (colonnes + mapping + téléchargement) est
validé structurellement et **le chemin complet avec lignes réelles est prouvé par l'export des
Retenues** (même infrastructure). En prod, où `/filtre` sert la liste à l'écran, l'export porte les
mêmes lignes.

### 11 — Outil Communes → Scan patrimoine
L'entrée « Nouveaux propriétaires (sociétés) » (changements de millésime DGFiP par commune) **quitte
l'outil Communes** (qui garde ses 3 portes : Comparaison, Évolution, Marché Radar) **pour devenir la
3ᵉ porte de Scan patrimoine**. Le composant `AcquisitionsRecentes` et sa donnée sont inchangés
(exporté de Communes, monté dans Scan patrimoine). **Pas de doublon** : la porte « Toutes les
opérations de l'île » (VeillePromoteurs) montre les opérations de *construction*, pas les
changements de *propriétaire* — donnée différente. Vérifié : Scan patrimoine à 3 portes, la porte
charge bien la liste (Saint-Denis : COMMUNE DE SAINT DENIS, UDAF RÉUNION… avec SIREN) ; Communes à
3 portes.

### 12 — Dates et textes
Décision du 02/12 : les dates de mise à jour ne s'affichent pas, seules les dates de documents
officiels restent.

**Pièges et risques** (outil, `blocB.tsx`) :
- Date de la procédure PLU au format FR : **16/12/2021** (était `2021-12-16`).
- Retrait de « dernière pièce connue de LABUSE au … » du couple source·date (vérifié : la source de
  la procédure de 97415000CM0169 passe de « …non certifié) — dernière pièce connue de LABUSE au
  17/12/2025 · 2021-12-16 » à « …non certifié) · 16/12/2021 »). Les dates de documents officiels
  (« porter à connaissance du 17/02/2014 ») restent.
- Plus de ligne « Toute la parcelle » quand l'effet dit déjà « sur 100 % de la parcelle » (doublon) :
  vérifié, l'aléa qui dit « sur 100 % » n'affiche plus « Toute la parcelle » (4 → 3 ; les 3 restants
  portent une autre formulation).
- *Note* : « état et aléas DEAL au … » n'a **pas** été rencontré rendu sur les parcelles testées
  (il ne figure ni dans le code ni dans les données servies des parcelles contrôlées) ; un retrait
  **défensif** de cette chaîne exacte est néanmoins en place (helper `sansDatesMaj`), sans effet sur
  les dates de document.

**Taxe d'aménagement** (`TaxeAmenagement.tsx`) : retrait de « relevé du … », « relevé le … »,
« vérifié le … ». La **date d'effet** de la délibération (« effet le 01/01/2022 ») et
« **Barème officiel 2026** » / « barème 2026 » restent. Vérifié avant/après sur 97415000CM0169.

## Hors périmètre (non touché)
Visuel des écrans Permis, résultats de l'Annuaire PLU, Projets et Études ; tout calcul ; les autres
outils.

## Tests

- **Front — `tsc -b`** : vert pour les points 1–9, 11, 12 (lancé et propre pendant la session).
  Le point 10 a été compilé **en direct par Vite** (les trois boutons se rendent sans erreur de
  transform, log Vite propre). *Un re-run `tsc -b` final n'a pas pu être relancé : le shell de la
  session a perdu `node`/`npx`/`npm` du PATH en fin de mandat (exit 127). Aucune erreur de type
  attendue — les ajouts réutilisent des types/fonctions existants.*
- **Back — pytest** : `tests/test_proxy_dev_couvre_routes_api.py` = **3 passed** (couvre la nouvelle
  route `/export`). Contrôle de syntaxe Python des trois modules back touchés = OK. L'API redémarre
  proprement et sert les requêtes (dont `/export/liste.xlsx` et `/projets/{id}/retenues.xlsx` en
  200). *La suite complète n'a pas été lancée pour ne pas charger la base partagée (audit en
  parallèle, consigne).*

## Ce qui n'a pas pu être fait / réserves
- **Point 10 (brute/analyse)** : non exercé avec lignes réelles dans cette instance (voir la limite
  de recette ci-dessus) ; prouvé structurellement + chemin complet via les Retenues.
- **Point 9** : aucune correction (les 15 liens sont corrects) — pas de commit.
- **Point 12** : « état et aléas DEAL au … » non reproductible sur les parcelles testées (retrait
  défensif posé).
- **`tsc -b` final** non relançable (perte de `node`/`npx` du PATH de session) ; tsc était vert plus
  tôt dans la session pour tous les points sauf 10, et le point 10 compile sous Vite.

---

## Reprise COCORICO-1 (avant fusion) — 5 points

Même branche `fix/cocorico-1`, avant toute fusion. Captures dans `reports/COCORICO-1/captures/`,
fichiers d'export de preuve dans `reports/COCORICO-1/exports/` (local, hors git).

| # | Point | Fait | Preuve | Commit |
|---|-------|------|--------|--------|
| 1 | Exports Excel — retrait de la colonne « Pièges et risques » | ✅ | fichiers ouverts : brute 8 col., analyse 10 col., aucune colonne « Pièges et risques » | `Exports Excel : retrait de la colonne « Pièges et risques »` |
| 2 | Plafond 3 000 jamais silencieux | ✅ | `p02-plafond-bouton-message.png` | `Exports Excel : plafond 3 000 jamais silencieux` |
| 3 | Preuve export Liste brute + Analyse | ✅ | `p03-brute-*`, `p03-analyse-apres.png` + fichiers `exports/*.xlsx` | `Export Excel Analyse : coïncide avec « N parcelles analysées »` |
| 4 | « état et aléas DEAL au … » sur CM0169 | ✅ constat + filtre élargi | `p12-procedure-avant.png` → `p04-procedure-cm0169-apres.png` | `Pièges et risques : filtre de màj élargi à « état … DEAL … au »` |
| 5 | `tsc -b` + vitest au rapport | ✅ | ci-dessous | (ce rapport) |

### 1 — Colonne « Pièges et risques » retirée
Retirée centralement du classeur (`exports/listes_xlsx.py` : en-tête, cellule, largeur) → absente des
**trois** exports. Un fichier client ne porte plus de colonne vide (cette donnée n'est pas servie au
niveau liste ; son calcul serait géométrique lourd). Vérifié en ouvrant les fichiers générés :
Liste brute = 8 colonnes, Analyse = 10 colonnes (dont Score LABUSE + Signal), aucune « Pièges et risques ».

### 2 — Plafond 3 000 jamais silencieux
Composant partagé `ExportExcelButton` + constante `EXPORT_CAP = 3000` (alignée sur `_EXPORT_LISTE_CAP`
du back). Au-delà de 3 000 : bouton « **Exporter les 3 000 premières** » + ligne « **La liste dépasse
3 000 parcelles : affinez les filtres pour tout exporter.** ». Sous 3 000 : « Exporter en Excel »,
inchangé. Le total qui décide = la **taille réelle de la liste exportée** (idus pour la brute,
n_selection pour l'analyse), pas un compteur divergent. Vérifié : commune entière d'Entre-Deux
(6 336 > 3 000) → bouton + message (`p02-plafond-bouton-message.png`) ; Entre-Deux surface ≥ 1000
(2 789 < 3 000) → « Exporter en Excel » sans message.

### 3 — Preuve Liste brute + Analyse (lignes = nombre affiché)
Découverte corrigée : l'export **Analyse** (via `_q_v2_list`) ne coïncidait pas avec l'écran Analyse
(scénarios persistés, étage 0 inclus, foncier public sans équipement exclu par défaut). Réécrit pour
réutiliser la **sélection EXACTE des scénarios** → le nombre de lignes égale « N parcelles analysées ».
Preuve (fichier généré, ouvert, compté) :
- **Liste brute** (Entre-Deux, surface ≥ 1000) : compteur écran **2 789** = fichier **2 789** lignes.
  `p03-brute-entete-apres.png`, `p03-brute-compteur-apres.png`, `exports/brute-entre-deux.xlsx`.
- **Analyse LABUSE** (Entre-Deux, surface ≥ 2000) : écran « **1 770** parcelles analysées » = fichier
  **1 770** lignes. `p03-analyse-apres.png`, `exports/analyse-entre-deux.xlsx`.
(La liste brute reste sur `_q_v2_list` = `/filtre`, mêmes lignes que l'écran, avec le même jeu de
`tiers` que le bouton envoie.)

### 4 — « état et aléas DEAL au … » sur 97415000CM0169
Constat (données de cette instance) : la donnée `/servitudes-invisibles` de CM0169 **ne contient pas**
« état et aléas DEAL au … » — son aléa cite « porter à connaissance du 17/02/2014 » (date de **document**,
conservée). La mention de mise à jour qui y figure, « dernière pièce connue de LABUSE au 17/12/2025 »,
est bien **retirée** (procédure = « … non certifié) · 16/12/2021 » ; avant `p12-procedure-avant.png` →
après `p04-procedure-cm0169-apres.png`). Le filtre `sansDatesMaj` a été **élargi** pour attraper la
famille « état … DEAL … au <date> » sans toucher aux dates de documents — vérifié par cas unitaires
(« état et aléas DEAL au … », « état des aléas DEAL au … » retirés ; « porter à connaissance du … »,
« approuvé le … » conservés). **Réserve** : la chaîne exacte n'étant pas reproductible dans cette
instance (le run q_v20 configuré y sert « porter à connaissance »), l'avant/après *spécifique* à
« état et aléas DEAL au » n'a pas pu être capturé sur CM0169 ; le filtre le retire défensivement.

### 5 — Tests
- **`tsc -b`** (tout le front) : **vert** (exit 0, aucune erreur de type).
- **vitest** : **498 passed / 498 (111 fichiers)** — suite verte. *Nota : `node_modules` de ce worktree
  est un lien vers `labuse-main` ; par défaut, vite refuse le worker maplibre hors racine (`Denied ID …
  maplibre-gl-worker.mjs`), ce qui fait échouer la **collection** (pas une assertion) des fichiers de
  test qui importent la carte, de façon non déterministe sous charge. En autorisant ce chemin
  (`server.fs.allow`, réglage TEMP non commité), les 111 fichiers / 498 tests passent. Aucun échec
  d'assertion, aucun lié aux changements de la reprise.*
- **Back** : les modules touchés (`exports/listes_xlsx.py`, `api/app.py`, `api/projets.py`) importent
  et servent correctement (API redémarrée, exports `/export/liste.xlsx` et `/projets/{id}/retenues.xlsx`
  en 200 avec les bons en-têtes et comptes).
