# SOURCES-FIX-4 — PAUSE PROD FINALE (une seule, groupée)

Rien n'a été écrit en prod. Tout ce qui suit attend ton go, ligne par ligne si tu veux.
Règles appliquées à chaque étape : sauvegarde de la table avant tout remplacement
(`CREATE TABLE <table>_bak_sourcesfix4_prod__AAAAMMJJ_HHMMSS AS …`), copies Mac → prod en
`pg_dump --no-owner --no-acl`, `statement_timeout` sur chaque requête, jamais `deploy.sh`.
**Hors périmètre, non touché :** Sitadel (`sitadel_permits`, source 16) et les kinds
`cdl_intervention`, `zad`, `ens_preemption`, `safer_preemption` (session PROD-URGENT-1206).

Comptes prod relevés en lecture seule le 06/12/2026 vers 22:40 (`SET TRANSACTION READ ONLY`).

## E0. Préalable — le code

Les étapes E1–E2 posent du schéma (fonction, trigger, colonnes) que le code de la branche
`fix/sources-fix-4` sait poser seul au démarrage (`ensure_schema` → `ensure_rattachement_commune`,
`ensure_commune_geometrie`). Deux façons :
- **(a)** le jour où la branche est fusionnée et déployée (par toi), le schéma se pose au boot ;
  E1–E2 se réduisent alors au remplissage ;
- **(b)** sans déploiement : je pose le schéma à la main par SQL (DDL extrait du module, contours
  copiés depuis le Mac en `pg_dump --no-owner --no-acl -t communes_contours -t communes_rattachement`).
  Le code de prod actuel (main) ne lit pas `commune_geometrie` : sans effet sur le service.

## E1. Rattachement communal par la géométrie (lot A)

| Table / objet | Prod aujourd'hui | Commande |
|---|---|---|
| `communes_contours`, `communes_rattachement` | absentes | copie Mac → prod (`pg_dump --no-owner --no-acl -t …` puis `psql`) |
| fonction `labuse_commune_geo`, trigger `trg_layers_rattachement` v4.5 | absents | `rattachement_commune.poser()` (a) ou DDL `FONCTION_COMMUNE` + `FONCTION_TRIGGER` + `TRIGGER` (b) |
| colonne `spatial_layers.commune_geometrie` | absente | `ALTER TABLE spatial_layers ADD COLUMN IF NOT EXISTS commune_geometrie text` puis remplissage par kind producteur (17 kinds, `statement_timeout` 1800 s par kind, comme sur le Mac) |

## E2. `commune_geometrie` sur les tables de points (décision §3.3)

`adresses`, `sirene_etablissements`, `dvf_mutations`, `arcep_immeubles` : colonne + trigger
`trg_commune_geometrie` + `commune_geometrie.remplir()` par lots. **`sitadel_permits` exclue** tant
que PROD-URGENT-1206 tient Sitadel (à ajouter après son accord). Sur le Mac : 301 / 13 / 10 / 383 écarts.

## E3. `spatial_layers` — doublons stricts et communes (lot A, prod)

Sauvegarde par kind, puis `scripts/sources_fix4_lot_a_nettoyer.py` (même script que le Mac, trigger
posé, garde de couverture active, preuves de couverture écrites). Doublons stricts comptés en prod
(clé : géométrie binaire + sous-type + nom + attributs) — `prod/doublons-stricts-prod-20261206.csv` :

| kind | lignes prod | doublons stricts |
|---|---:|---:|
| batiment | 857 756 | 318 278 |
| voirie | 242 592 | 92 868 |
| safer | 38 897 | 16 004 |
| ravine | 12 783 | 6 375 |
| amenite | 16 747 | 5 994 |
| zone_activite | 9 140 | 3 404 |
| water | 6 169 | 2 875 |
| construction_lineaire | 6 783 | 2 622 |
| amenite_bpe | 35 550 | 2 179 |
| osm_faux_positif | 6 858 | 2 065 |
| bassin_versant / construction_surfacique / cimetiere | 136 / 305 / 164 | 112 / 80 / 56 |
| ens / plu_gpu_prescription / trait_de_cote / zone_humide | 411 / 10 502 / 4 464 / 3 122 | 39 / 6 / 3 / 3 |
| **sup** | 417 | 288 — **NON touché** (décision PAUSE-2 B : réglementaire, conservé) |
| **total hors sup** | | **452 963** |

Les communes recalculées par la géométrie ne sont comptables qu'une fois E1 posé (le référentiel
manque en prod) : je ferai `--compter` en prod juste avant, et je te donne le chiffre.
**Effet attendu** : le même que sur le Mac — 0 valeur changée sur les 20 témoins (~47 000 valeurs),
AP0762 1 411, AK0024 5 895, BL0314 176 (déjà servis en prod, vérifié le 06/12).

## E4. Petites tables

| Table | Prod | Commande |
|---|---|---|
| `trafic_rn` | 39 doublons stricts (route, année, TMJA, PL, géométrie) | sauvegarde + `DELETE` des doublons (garde le plus petit id) ; l'écrivain corrigé ne les recrée plus |
| `pige_prix_historique` | 593 lignes, **217** doublons (bien, date, ancien prix, nouveau prix) — dernier ajout 06/12 22:30, ça continue chaque jour tant que l'écrivain corrigé (b23213450) n'est pas en prod | sauvegarde + `DELETE` des doublons (garde la plus ancienne `created_at`) |
| `lieux_dits` | 4 « Enclos » rattachés hors Saint-Philippe sur le Mac avant correction | même `UPDATE` que le Mac (commune par la géométrie) après contrôle du compte prod |

## E5. Catalogue `data_sources`

Diff prod ↔ catalogue (après lot B sur le Mac) : `prod/data_sources-prod-vs-catalogue.json` —
119 écarts (54 millésimes, 34 horizons, 11 modes, 9 cadences, 6 statuts de cadence, 1 endpoint, 4 lignes).
- `seed()` de la branche : d'abord un **essai annulé** en prod (`scripts/sources_fix4_lot_b_appliquer.py
  --essai`, transaction ROLLBACK) dont je te donne le diff, puis `--appliquer` (sauvegarde
  `data_sources_bak_…` incluse). Une source rechargée en prod après le 07/12 garde l'étiquette de son ingesteur.
- crée les lignes **158, 159, 160** (absentes en prod) et la ligne **« Fonds de carte IGN en direct »** (F-10 ;
  l'id sera celui de la séquence prod — 162 sur le Mac) ; puis `sentinelle.ensemencer` (sonde `ortho` de cette ligne) ;
- **dates des lignes 158-160** (G5 : sinon « aucune date ni mention jamais » en vitrine) : même `UPDATE` que le Mac,
  `last_sync_at = max(created_at)` de leurs couches (`cdl_intervention` ; `zad`+`ens_preemption` ; `safer_preemption`)
  — **ces kinds sont tenus par PROD-URGENT-1206 en prod : à faire seulement avec son accord** ; leurs écrivains les datent désormais ;
- **ligne 80** « ZNIEFF (INPN / Région) », présente en prod seulement, statut `retiree` : ancien nom
  purgé côté Mac par `znieff-build` → `DELETE` après contrôle qu'aucune FK ne la référence ;
- **millésime vide en prod** de la source 15 (Région ODS — potentiel foncier) : posé par le seed ;
  la source 16 (Sitadel) reste à PROD-URGENT.
- **sentinelle 61 (illisible ×15) — cause trouvée et corrigée dans le code** : `_http` lisait au plus 1 Mo, le
  GetCapabilities IGN fait 3,1 Mo et les couches Express sont après 2,1 Mo → « aucune couche ». Rien à écrire en
  base : se répare au déploiement (sonde live sur le Mac 07/12 00:44 : `ok`, « 2026 publiée mais hors Réunion »).
- **sentinelles** `source_veille` des sources 51 (injoignable ×18),
  75 et 94 (injoignables ×16) : je relève l'URL et la réponse de chacune en lecture, et je te propose
  pour chacune la correction (URL ou méthode) avant d'écrire.

- **source 128** (ACV / PVD / ORT) : `last_sync_at` vide en prod comme sur le Mac (défaut 133) →
  `UPDATE data_sources SET last_sync_at = (SELECT max(maj_at) FROM commune_ort) WHERE id = 128 AND last_sync_at IS NULL`
  (= 07/09/2026 10:57, date réelle du chargement, identique Mac et prod) ; l'ingesteur corrigé la pose désormais.

## E6. Jobs hebdomadaires (décision §3.6)

`ingest-catnat`, `ingest-abf`, `ingest-rnb`, `ingest-rnic` sont au registre de la branche (jobs.py) ;
ils n'existent en prod qu'après fusion + déploiement (ton geste). Rien à écrire en base.
**DPE** : le job reste mensuel (arbitrage CRON-1) — la cadence déclarée 9 j est une décision à part.

## E7. Lot C — rien à pousser

INEC 2026, EGOUL RP2023, IRIS RP2023, ENAF 01/01/2025 et Arcep 2026_T2 sont **déjà** en prod (la prod
était en avance sur le Mac) ; seules les étiquettes Arcep / IRIS / ENAF sont corrigées par E5.

## E8. Tables orphelines de prod (F-08 / F-09) — geste de Vic

Le registre de la branche les classe (`registre/tables.py`, `ACTIONS_PROPOSEES`) ; la purge est **ton geste**
(`labuse tables purger --apply`, déplacement vers le schéma poubelle, jamais un `DROP`) :
`agent_runs`, `agent_events`, `agent_run_parcels` (Copilote v1 retiré), `mvt_overlays` (6 009 lignes, overlay MVT
v1 retiré, plus aucun lecteur) → purger ; `conso_baseline_commune` (24 lignes, sans écrivain ni lecteur) → archiver.
`plu_layer_archive` appartient en prod à un autre rôle que le service (`count` refusé au rôle `labuse`) :
à réattribuer (`ALTER TABLE … OWNER TO labuse`) seulement si tu le veux — rien de servi n'en dépend.

## Hors PAUSE — décisions (aucune écriture prod)

- **DPF / 50 pas** (`mesure-dpf-50pas/MESURE.md`) : DPF à appliquer (30 fiches / 11 assemblages sur 1 500,
  1 312 m² et 509 m²) ; 50 pas à NE PAS soustraire tel quel (7 816 fiches perdent 4,2 M m², 6 498 en « à vérifier »).
  Changement de code → nouvelles fiches : ton accord avant tout.
