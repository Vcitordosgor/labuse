# Preuves rejouables — SOURCES-AUDIT-4

- `sql/ds_veille_us.sql` : catalogue `data_sources` (31 colonnes), sentinelles `source_veille`, bilan `job_runs` par job, `ingestion_runs` par libellé — à exécuter sur chaque base en lecture seule (`SET statement_timeout='120s'`).
- `sql/pack_local.sql`, `sql/pack_prod.sql` : comptes, dates max, répartition par commune, doublons de lignes (md5 hors colonnes techniques), cohérence commune/géométrie, pour chaque table de `RESERVOIR_TABLES` et chaque kind de `spatial_layers`. Générés par `pack_gen.py`.
- `sql/kinds_fantomes.sql` : comptes des kinds non déclarés au registre.
- `lecteurs.py` : grep des lecteurs (table / kind → consommateur → fichier:ligne) dans `src/labuse` et `frontend/src`.
- `prod_check_all.csv` : vérification producteur en ligne du 06/12/2026 (id;version;date;cadence;URL preuve;date consultation;statut;note).

Aucun fichier de ce dossier ne contient d'identifiant ni de mot de passe.
