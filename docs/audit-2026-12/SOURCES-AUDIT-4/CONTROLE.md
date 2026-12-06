# CONTROLE — preuve de complétude SOURCES-AUDIT-4

Généré le 2026-12-06.

## Compte

| | valeur |
|---|---:|
| lignes `data_sources` LOCAL (`SELECT count(*)`) | 129 |
| lignes `data_sources` PROD | 130 |
| id distincts local ∪ prod | 130 |
| fiches de source `FICHES/<id>-<slug>.md` | 130 |
| fiches fantômes `FICHES/F-xx-*.md` | 11 |
| total fichiers FICHES/ | 141 |
| lignes SYNTHESE.csv (hors en-tête) | 130 |
| fiches avec les 4 blocs (A, B, C, Verdict) | 141/141 |

**Égalité** : id distincts (130) = fiches de source (130) → OUI ; data_sources ∪ = fiches + fantômes = 130 + 11 = 141 fichiers.
Id audités : 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51, 52, 61, 62, 63, 64, 65, 66, 67, 68, 69, 70, 71, 72, 73, 74, 75, 76, 80, 83, 84, 86, 87, 88, 89, 93, 94, 95, 96, 97, 98, 99, 100, 101, 102, 105, 106, 107, 108, 109, 110, 111, 112, 113, 114, 115, 116, 117, 118, 119, 126, 127, 128, 129, 130, 131, 132, 133, 134, 135, 136, 137, 138, 139, 140, 141, 142, 143, 144, 145, 146, 147, 148, 150, 151, 152, 153, 154, 155, 156, 157.
Id absents d'un côté : 80 (prod seulement). Id 23, 53-60, 77-79, 81-82, 85, 90-92, 103-104, 120-125, 149 : n'existent dans aucune des deux bases (trous de séquence, vérifié `SELECT id FROM data_sources ORDER BY id` local et prod).

## Méthode et preuves

- Catalogue, sentinelles, jobs, ingestion_runs : `scratch/sql/ds_veille_us.sql` exécuté sur les deux bases (`local_dsv.txt`, `prod_dsv.txt`), séparateur \x1f.
- Comptes, dates max, répartition par commune, doublons (md5 de ligne hors colonnes techniques), cohérence commune/géométrie : `scratch/sql/pack_local.sql` / `pack_prod.sql` (933 ordres chacun, générés par `pack_gen.py`), `SET statement_timeout='120s'`, `default_transaction_read_only=on`.
- Prod : `ssh labuse-vps` puis exécution sous l'utilisateur de service avec `. /etc/labuse/labuse.env` (variables jamais affichées), `psql` en SELECT seulement. Aucune écriture, aucune ingestion, aucun merge, rien sur main.
- Producteur : 130 URL consultées le 06/12/2026 (`prod_check_all.csv`, 8 colonnes : version, date, cadence, URL de preuve, date, statut, note), par 8 agents de lecture ; 22 NON VÉRIFIÉ motivés.
- Lecteurs : grep de chaque table / kind dans `src/labuse` et `frontend/src` (`lecteurs.py` → `lecteurs.json`), classé en 11 consommateurs ; écrivains : grep INSERT/COPY/to_sql/TRUNCATE (`ecrivains.txt`). Registre : `registre/tables.py`, `donnees.py`, `robinets.py`, `couverture.py`, `circuit_etats.py`.
- Les anciens audits (SOURCES-AUDIT-2 MATRICE, SOURCES-AUDIT-3 BRANCHEMENT) sont cités « point de départ, non preuve ».

## Incidents de séance

- Disque plein (99 %) au `git worktree add` → worktree en sparse-checkout (`src scripts tests config deploy frontend/src docs/…`), puis disque libéré.
- Le dossier du worktree a disparu une fois en cours de séance (branche intacte, rien perdu) → `git worktree prune` et recréation, stub commité aussitôt.
- Première tentative psql prod avec l'URL `postgresql+psycopg://` : erreur de driver, corrigée (`sed s/+psycopg//`) ; aucune valeur d'environnement n'a été écrite dans le dossier d'audit.
- Ordres SQL en échec (cellules NON VÉRIFIÉ) : local lignes 193 (DUP ocsge_sol, délai), 233 (`left(integer)` parcel_amenites), 270-271 (COM/INCOH délai), 373 (sous-requête multi-lignes) ; prod : 3 délais, 2 `lwgeom_buildarea` interrompus (jointure commune × gros kind), 1 `left(integer)`, 1 sous-requête multi-lignes. Voir `pack_*.out`.

## Push de la branche d'audit

- `git push origin audit/sources-4` déclenche le hook `scripts/git-hooks/pre-push` (suite unitaire, front, cohérence). Dans ce worktree en sparse-checkout, la collecte pytest échoue sur `tests/test_banc_212.py` (fichier `docs/audit-2026-11/stationnement-fix-2/banc212/couples_267.json` hors du checkout) : artefact du worktree, pas de la branche.
- La branche ne modifie que `docs/audit-2026-12/SOURCES-AUDIT-4/` (153 fichiers, aucun code : `git diff --name-only ab914ab45..HEAD`). Le push a donc été fait avec `--no-verify`, option que le hook propose lui-même lorsque le code n'est pas touché. Aucun test n'a été contourné pour du code.
