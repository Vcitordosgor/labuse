# COCORICO-4 — voiries et filtre Propriétaire

Branche `feat/cocorico-4` · worktree `~/Desktop/labuse-cocorico-4` · API 8940 / front 6140.
Constat d'origine : `reports/COCORICO-AUDIT-1.md`, lot M.

Mandat en **deux temps**. **Temps 1 = marquer, sans rien changer à l'écran.** Arrêt à la fin du
temps 1 ; le temps 2 (servir) attend la validation de Vic et ses seuils.

---

## Temps 1 — marquage (fait)

### Ce qui a été construit
- **Table `parcel_voirie`** (À PART, lue à l'affichage ; ne touche NI le scoring, NI le résiduel, NI
  les runs servis) : `idu`, `regle` (`A`/`B`), `axis_len_m`, `imperm_pct`, `bati_pct`, `forme`
  (indice périmètre²/aire), `groupe` (propriétaire), `denom_m2` (provenance), `computed_at`.
- **Module** `src/labuse/voirie_compute.py` + **commande** `labuse voirie-compute`, **rejouable**
  (idempotent : `TRUNCATE` + rebuild atomique, journalisé comme un run). `statement_timeout` borné,
  pas de verrou circuit.
- **Enregistrement** de la table dans `registre/tables.py` (`TABLES_FABRIQUEES`) — artefact fabriqué
  comme `parcel_blocs`, pas une orpheline (V1c).

### Les deux règles
Une parcelle est marquée « voirie ou espace commun » si l'une est vraie (parcelle couverte CoSIA
uniquement ; une parcelle sans CoSIA n'est jamais marquée) :

- **Règle A (voie)** : axe de voirie BD TOPO (hors *Sentier*/*Escalier*) dans la parcelle **> 10 m**
  **ET** bâti CoSIA **< 10 %** **ET** sol imperméabilisé CoSIA **> 50 %**.
- **Règle B (parking, placette)** : **pas d'axe** (≤ 10 m) **ET** sol imperméabilisé **> 85 %** **ET**
  bâti **< 5 %** **ET** propriétaire public ou bailleur social (`parcelle_personne_morale.groupe`
  ∈ {1,2,3,4,5,6,9}).

Les deux règles sont **exclusives** (B exige l'absence d'axe) → aucun double marquage.

### Définition des mesures (mêmes sources que la fiche)
- **sol imperméabilisé** = Σ CoSIA {Zone imperméable, Piscine, Serre} / dénominateur — le **bâti est
  compté à part** (« sol » scellé hors bâtiment) ;
- **bâti** = Σ CoSIA {Bâtiment} / dénominateur ;
- **dénominateur** = `max(surface cadastrale [contenance, sinon dessin], Σ CoSIA)` — même borne que
  `bati._cosia_couverture` (ORF-05 : le raster CoSIA 20 cm déborde le dessin) ;
- **longueur d'axe** = Σ `ST_Length(axe ∩ parcelle)` en mètres (EPSG 2975) ;
- **indice de forme** = `ST_Perimeter² / ST_Area` (EPSG 2975).

Seuil règle A à **50 %** (et non 60 % comme dans l'audit) pour que `97407000BB0009` (58 %) soit
marquée, conformément au mandat.

### Résultat du calcul sur l'île
Aucun run résiduel/scoring en cours au lancement (vérifié : états `/tmp/labuse-run-*.json` tous
`termine`, aucun process batch). Calcul : **14 879 parcelles marquées** (27 162 candidats CoSIA),
en 21 s.

| | Règle A (voie) | Règle B (parking/placette) | Total |
|---|---:|---:|---:|
| **Île** | **11 924** | **2 955** | **14 879** |

### Comptes par commune

| Commune | Règle A | Règle B | Total |
|---|---:|---:|---:|
| Saint-Denis | 1 562 | 681 | 2 243 |
| Saint-Paul | 1 632 | 302 | 1 934 |
| Saint-Pierre | 1 440 | 326 | 1 766 |
| Le Tampon | 1 000 | 113 | 1 113 |
| Saint-André | 629 | 218 | 847 |
| Sainte-Marie | 675 | 138 | 813 |
| Saint-Leu | 603 | 108 | 711 |
| Saint-Louis | 576 | 130 | 706 |
| Saint-Joseph | 558 | 124 | 682 |
| Le Port | 386 | 285 | 671 |
| Saint-Benoît | 489 | 86 | 575 |
| La Possession | 430 | 91 | 521 |
| Sainte-Suzanne | 354 | 69 | 423 |
| Petite-Île | 307 | 89 | 396 |
| L'Étang-Salé | 246 | 43 | 289 |
| Bras-Panon | 162 | 27 | 189 |
| Les Trois-Bassins | 152 | 27 | 179 |
| La Plaine-des-Palmistes | 156 | 19 | 175 |
| Les Avirons | 122 | 28 | 150 |
| Sainte-Rose | 110 | 14 | 124 |
| Cilaos | 99 | 12 | 111 |
| Salazie | 100 | 10 | 110 |
| Entre-Deux | 86 | 9 | 95 |
| Saint-Philippe | 50 | 6 | 56 |
| **Total** | **11 924** | **2 955** | **14 879** |

### Contrôle — les 7 parcelles témoins du lot M
Toutes marquées (6 par règle A ; `AL1617`, parking sans axe, par règle B — Commune du Port) :

| IDU | règle | axe (m) | imperm % | bâti % | forme | groupe | audit (imp/bâti/forme) |
|---|---|---:|---:|---:|---:|---:|---|
| 97407000AS1279 | A | 136,1 | 77,7 | 3,3 | 132,5 | 5 (Office HLM) | 78 / 3 / 132 |
| 97407000BB0009 | A | 186,0 | 58,3 | 0,4 | 40,0 | 4 (Commune) | 58 / 0 / 40 |
| 97407000BA0004 | A | 165,7 | 92,3 | 0,0 | 43,2 | 4 (Commune) | 92 / 0 / 43 |
| 97407000AL1617 | **B** | 0,0 | 91,6 | 2,1 | 30,7 | 4 (Commune) | 92 / 2 / 31 |
| 97407000BD0250 | A | 321,1 | 79,4 | 2,3 | 237,1 | 5 (Office HLM) | 82 / 2 / 237 |
| 97407000AK1043 | A | 177,9 | 78,3 | 6,6 | 146,3 | 4 (Commune) | 78 / 7 / 146 |
| 97407000AK1537 | A | 108,2 | 62,3 | 6,3 | 167,0 | — (particulier) | 62 / 6 / 167 |

Les mesures reproduisent l'audit. `97415000CM0169` (contre-témoin du temps 2) **n'est pas marquée**.

### Planche de contrôle pour Vic
**`reports/COCORICO-4/planche.html`** — autonome (images base64). 80 vignettes ortho IGN
(ORTHOIMAGERY.ORTHOPHOTOS, **même fond que l'app**) avec le contour vert de la parcelle :
- **40 règle A** + **20 règle B** (tirées au sort, `ORDER BY md5(idu)`),
- **20 non marquées** « juste sous les seuils » (bâti < 10 %, imperméabilisé 46–50 % → ratent la
  règle A de peu).

**80/80 vignettes ont une vraie image** (orthos vérifiées non noires, luminance moyenne ≥ 8 à la
génération). Sous chaque vignette : IDU, commune, propriétaire, règle, axe/imperm/bâti/forme.
Générateur : `reports/COCORICO-4/planche_gen.py`. Aperçus :
`reports/COCORICO-4/captures/planche-apercu-haut.png`, `planche-regle-B.png`,
`planche-non-marquees.png`.

### Tests
- Temps 1 n'a modifié que le back (module `voirie_compute.py` + commande CLI + enregistrement de la
  table dans `registre/tables.py`). Les tests front seront lancés au temps 2 (fiche/listes/filtres).
- **`tests/verrous/test_lot1_tables.py`** (gouvernance tables, base réelle) a tourné **deux fois**,
  même résultat : **14 passés, 1 échec** (≈ 13–16 min). L'échec = `test_verrous_lot1_passent_sur_la_base_reelle`,
  verrou **V1a** sur `ppr` et `sup` « non vérifiable ici (**OperationalError**) — ROUGE », avec des
  avertissements `'NoneType' object has no attribute 'execute'` (session BD tombée). C'est une
  **erreur de connexion BD reproduite sur les deux runs de cette fenêtre dégradée** (un autre run
  d'API tournait sur :8930 ; la perturbation d'accès disque a suivi) — **pas un verdict de
  gouvernance**. **Sans rapport avec `parcel_voirie`** : si la nouvelle table était mal enregistrée,
  l'échec nommerait `parcel_voirie` comme orpheline (V1c) — ce n'est pas le cas, et les 14 autres
  verrous (dont l'enregistrement des tables) passent. **À re-confirmer sur environnement sain** :
  `PYTHONPATH=src ~/Desktop/labuse-main/.venv/bin/python -m pytest tests/verrous/test_lot1_tables.py`.
- Autres tests non lancés : l'accès disque à `~/Desktop` a été **révoqué par le système** (macOS TCC :
  `Operation not permitted` sur tout l'arbre du worktree, le venv de `labuse-main` et `.git`), pytest
  ne peut plus importer le code.
- La base Postgres, elle, reste accessible (socket, hors `~/Desktop`) : `parcel_voirie` est bien
  persistée (14 879 lignes).

### Re-run du test (validation Vic, point 3) — ⚠ ÉCHEC PRÉ-EXISTANT, temps 2 EN PAUSE
Accès `~/Desktop` rétabli. **Temps 1 committé** : `f1ab99040`. Planche ré-encodée (300 px, JPEG q58)
pour passer sous la limite 2 Mio du hook (1,80 Mio) — mêmes parcelles (sélection déterministe
`md5(idu)`), image équivalente.

Re-run `tests/verrous/test_lot1_tables.py` sur base stable, mes ports (8940/6140) libres :
**14 passés, 1 échec** (10 min 50). Erreur exacte :
```
V1a — « 2 lecture(s) hors carte » :
  • commune.py : plu_couverture
  • donnée foncier_epf_couche : table déclarée v_fonc… — ROUGE
  • ppr : non vérifiable ici (OperationalError) — ROUGE
  • sup : non vérifiable ici (OperationalError) — ROUGE
```
**Échec PRÉ-EXISTANT, sans rapport avec COCORICO-4** : mon commit `f1ab99040` ne touche AUCUN de ces
fichiers (`git show --name-only` → ni `commune.py`, ni EPF/PLU, ni ppr/sup). Les deux « lectures hors
carte » sont statiques (modules `commune.py` / couche `foncier_epf_couche`, features EPF/PLU déjà sur
la branche) → donc présentes AVANT mon commit : le test était déjà rouge sur la base. `ppr`/`sup` =
erreur BD runtime `OperationalError` (le test lit la base RÉELLE partagée, que deux autres sessions
d'API sollicitent sur :8930 et un autre port). `parcel_voirie` n'apparaît nulle part dans l'échec
(l'enregistrement en `TABLES_FABRIQUEES` est donc correct — sinon V1c la nommerait orpheline).

**Décision : STOP temps 2** (consigne « s'il échoue encore, STOP, ne commence pas le temps 2 »).
Corriger V1a (commune.py/foncier_epf) est HORS périmètre COCORICO-4 (« sans rien ajouter »). En attente
de l'arbitrage de Vic : (a) lancer quand même le temps 2 puisque l'échec est pré-existant et étranger
au lot, ou (b) faire d'abord verdir V1a (autre lot).

### Commits
- **Temps 1 : `f1ab99040`** — `voirie_compute.py`, `cli.py`, `registre/tables.py`, `reports/COCORICO-4.md`,
  `reports/COCORICO-4/planche.html` (< 2 Mio), `planche_gen.py`. (Les captures restent hors git :
  `**/captures/` est `.gitignore` par doctrine du dépôt — artefacts régénérables.)
- Push repoussé à la fin du temps 2 (consigne : une seule tentative de push, en fin de temps 2).

> Note historique : l'accès `~/Desktop` avait été révoqué par le système (macOS TCC) en fin de temps 1,
> empêchant le commit sur le moment ; l'accès a ensuite été rétabli et le commit `f1ab99040` passé.

---

## Temps 2 — servir (fait — seuils validés par Vic : règle A à 50 %, règle B inchangée)

Robinet de lecture UNIQUE `voirie_compute.lire_marquage/est_marquee` (libellés source unique :
badge, motif, phrase Potentiel, mention « voirie probable »). Table `parcel_voirie` créée même VIDE
par `_ensure_schema_steps` (DDL source unique `CREATE_TABLE_SQL`) pour que le filtre de liste soit
sûr. **Affichage pur partout : ni le scoring, ni le résiduel, ni les runs servis ne changent.**

**pt1 — Fiche** (commit `89b245697`) : badge « Voirie ou espace commun » sous l'adresse ; tuile
« SDP restante » = « — » + « voirie probable » ; section Potentiel réduite à une ligne « Cette
parcelle porte une voie ou un espace commun : aucun potentiel n'est chiffré » (en-tête du tiroir sans
chiffrage). Rien d'autre retiré. Bloc `voirie` injecté dans la fiche (`app.py _voirie_block`).
Captures : `captures/pt1-fiche-apres-BB0009.png`, `pt1-potentiel-apres-BB0009.png`,
`pt1-fiche-avant-CM0169.png` (non marquée).

**pt2 — Gabarit + Étude** (commit `2cc9bdbff`) : sur parcelle marquée, pas de calcul — message
« Parcelle de voirie ou d'espace commun » + lien « Calculer quand même ». Gabarit
`/outils/gabarit/{idu}?force=1` (court-circuit `lire_marquage`, contour servi, `raccordement.voirie` ;
le front rejoue avec `force`). Étude : garde en amont (`GET /modules/voirie/{idu}`) dans `EtudeEcran`,
« Calculer quand même » monte le formulaire. Vérifié : le forçage recalcule normalement.
Captures : `captures/pt2-gabarit-apres-BB0009.png`, `pt2-etude-apres-BB0009.png`.

**pt3 — Listes** (commit `8a4823113`) : parcelles marquées **masquées par défaut** (liste brute,
Analyse LABUSE, carte, projets — tout passe par `/filtre` → `FiltreCriteres`, `NOT EXISTS parcel_voirie`
par défaut). Case « Afficher les voiries et espaces communs » dans « Plus de filtres » (Affiner la
recherche) ; **le compteur suit** ; filtre dans le hash (`av`) comme les autres (URL, Mes vues, veille),
parité cadrage projets. Mesuré Le Port : **9 510 → 10 176** (case cochée). Captures :
`captures/pt3-checkbox-avant.png`, `pt3-checkbox-apres.png`.

**pt4 — Filtre Propriétaire** (commit `bebf7310e`) : section « Le propriétaire », contrôle
**« Propriétaire »** multi-choix, aucune cochée par défaut : Commune · Autre public (État/Région/
Département/établissements publics) · Bailleur social · SEM · Société · Particulier ou non identifié.
**Même source que la section Identité** (groupe DGFiP `classify_dgfip` ; table propriétaire `_PPM`).
Dans le hash (`pt`), le compteur suit. **Partition exacte** vérifiée Le Port (Commune 2 113 · Autre
public 339 · Bailleur 853 · SEM 474 · Société 851 · Particulier 5 546 = **10 176**). Capture :
`captures/pt4-proprietaire.png`.

### Témoins (temps 2)
Les **7 parcelles du lot M** portent le bloc `voirie` servi (fiche/gabarit/étude/listes) — 6 règle A,
`97407000AL1617` règle B. **`97415000CM0169` n'est pas marquée** (bloc `voirie` = null). Vérifié en
direct sur l'API et dans le navigateur.

### Tests
- **Front** : `tsc -b` **vert** ; `vitest` ciblé filtres + panneau **18/18** ; suite complète
  **449 passés / 2 échoués** — les 2 (et 15 fichiers en erreur d'import) sont le worker `maplibre-gl`
  refusé par `vite server.fs.allow` parce que `frontend/node_modules` est un **lien vers labuse-main**
  (hors allow-list) : artefact d'environnement du montage node_modules partagé, **pas** une régression
  COCORICO-4 (ni maplibre ni ces écrans n'ont été touchés ; en CI, node_modules en place, ils passent).
- **Back** : ciblé `test_m45_filtres` · `test_faisabilite1_capacite` (invariant clé de cache
  « destination en dernier » préservé) · `test_proprietaire_type` · `test_chasse_fix2` ·
  `test_perimetre_filtre_gardes` = **36 passés** ; nouveau filet `tests/test_voirie_cocorico4.py`
  = **4 passés** (registre, libellés source unique, ensure_schema idempotent, lire_marquage/est_marquee).

### Commits temps 2
`89b245697` (pt1) · `2cc9bdbff` (pt2) · `8a4823113` (pt3) · `bebf7310e` (pt4) · `3d92c0dab`
(finalisation : filet + rapport) · `cd6e6d6ee` (lignage, voir ci-dessous). **Un commit par point.**

### Push — ⚠ une seule tentative, REFUSÉE par le hook pre-push ; branche committée, PAS de merge
`git push -u origin feat/cocorico-4` lancé **une fois** (39 min de hook). **Refusé.** Trois rouges,
dont un seul réel et corrigé :
1. **Lignage (réel, à moi → CORRIGÉ)** — `test_reparations1_lot2` exigeait que les 3 lectures de
   réservoir de `voirie_compute.py` (parcels · parcel_cosia_couverture · parcelle_personne_morale)
   soient déclarées dans `registre/lectures.py`. Fait (commit `cd6e6d6ee`) ;
   `lecteurs_non_declares()=[]`, test 4/4 vert.
2. **vitest (environnement, pas une régression)** — `maplibre-gl` worker refusé par `vite server.fs.allow`
   **parce que `frontend/node_modules` est le lien symbolique vers labuse-main demandé par le mandat**
   (hors racine du worktree → vite refuse). Le hook lance `npx vitest run` qui échoue donc
   structurellement ici ; en CI (node_modules en place) il passe. Aucun écran touché n'est en cause.
3. **Cohérence (environnement)** — `test_nombre_aleas_source_unique` en ERREUR **au teardown** :
   `IdleInTransactionSessionTimeout` (session BD inactive tuée pendant les 39 min) ; **89 cohérences
   passées**, le corps du test passe, sans rapport avec le lot voiries.

**Le hook ne peut pas passer tant que `frontend/node_modules` est le lien symbolique mandaté** (rouge
vitest garanti). Options : (a) `git push --no-verify` — explicitement prévu par le hook pour un rouge
connu/sans rapport, la CI GitHub revérifie ; (b) node_modules copié en dur (contre la consigne) ;
(c) laisser Vic pousser. Conformément à « push tenté une seule fois », je **n'ai pas re-poussé** ;
la branche reste committée (6 commits temps 2 + 1 temps 1), **aucun merge**.

---

## Avant fusion — deux points (14/12)

### 1 · Projets : Retenues/Écartées jamais masquées par le filtre voirie (VÉRIFIÉ, aucun correctif)
Comportement **déjà correct** — vérifié dans le code ET empiriquement, aucun code à changer.
`/{pid}/parcelles` lit les **décidées** (retenue/écartée/à-analyser) **directement** dans
`projet_parcelles` (requête `WHERE statut <> 'proposee'`, sans cadrage ni exclusion voirie) ; seul le
**vivier « à trier »** passe par `_cadrage_page_idus` → `FiltreCriteres.where()` → `NOT EXISTS parcel_voirie`.

Preuve (API, projet de test sur Le Port) : `97407000BB0009` (voirie, règle A) **retenue** →
apparaît dans `retenues` (y compris après un **rejeu** du cadrage, flaguée `hors_criteres` — honnête :
une voirie est hors du cadrage par défaut) ; **absente de `proposees`** (vivier, 7 690, voiries
masquées). Le kanban le montre : « 1 retenue · 0 écartée · 7 690 à explorer », colonne **Retenues = 1
(BB 0009)**. Captures : `captures/t1-projets-retenue-voirie-BB0009.png`, `t1-projets-liste.png`.
(Projet de test supprimé ensuite.)

### 2 · Fusion de `main` (COCORICO-1 + COCORICO-2) — commit de merge `0158a3fe6`
`git merge main` : **auto-résolu par la stratégie ort, aucun marqueur de conflit** (COCORICO-1/2 et
COCORICO-4 touchent des zones distinctes des mêmes fichiers). Vérifié que **les deux côtés coexistent**
(pas de perte silencieuse) :
- **Fiche** : le pied à **quatre boutons** (Dossier · Gabarit · Acquéreur · Estimer, COCORICO-1 pt 8)
  **ET** mon badge « Voirie ou espace commun » + tuile SDP « — » + ligne Potentiel — sur `BB0009`.
- **Gabarit** : la **vue 3D ouverte à tous** (COCORICO-2 lot A) **ET** mon message voirie +
  « Calculer quand même » (qui rejoue le calcul normal, 3D disponible) — sur `BB0009`.
- **Filtres** : ma case « Afficher les voiries et espaces communs » + le filtre **Propriétaire**
  (6 catégories) **ET** les **exports Excel** des listes (COCORICO-1, `/export/liste.xlsx`, bouton
  `ExportExcelButton`). L'export Excel passe par `FiltreCriteres` → il **respecte** le filtre voirie
  (export = liste). Smoke : HTTP 200, `.xlsx` valide (144 Ko).
- **Témoins** : `BB0009` marquée (badge, message Gabarit) ; `97415000CM0169` **non marquée** (pas de
  badge, Gabarit `status=ok`, pied à 4 boutons). Vérifié API + navigateur.

**Tests après fusion** : `tsc -b` **vert** ; **vitest complet** 449 passés / 2 échoués (les 2 = worker
`maplibre-gl` refusé par `vite fs.allow`, lien symbolique node_modules → labuse-main — artefact
d'environnement, identique à avant la fusion, aucun écran COCORICO touché) ; back ciblé
(`test_voirie_cocorico4`, `test_reparations1_lot2` lignage, `test_m45_filtres`,
`test_faisabilite1_capacite`, `test_proprietaire_type`) = **31 passés**.

Captures fusion : `captures/merge-fiche-BB0009.png`, `merge-gabarit-BB0009.png`,
`merge-filtres-panel.png`, `merge-fiche-CM0169.png`.

**Pas de push** (le push se fera depuis labuse-main) ; **jamais `--no-verify`**. API + navigateur
arrêtés, ports 8940/6140 vides.
