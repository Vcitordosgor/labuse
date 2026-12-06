# Fiche 7 — Parc National de La Réunion (INPN)

**Statut** `connecte` · **slug réservoir** `parc_national_inpn` · **catégorie** environnement · **producteur déclaré** INPN/MNHN · API Carto · Région ODS · **accès** REST/GeoJSON
URL documentation : https://data.regionreunion.com/explore/dataset/pnrun_2021/  
URL endpoint : https://data.regionreunion.com/api/explore/v2.1/catalog/datasets/pnrun_2021/records  
Nature registre : `propre` · tables déclarées : `spatial_layers` · couches (kind) : `parc_national`

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | millésime 2021 | millésime 2021 |
| horizon de la donnée (`source_horizon_at`) | 2021-01-01 | 2021-01-01 |
| dernière ingestion (`last_sync_at`) | — | — |
| mode de remplissage / cadence prévue chez nous | one_shot / — (365 j) | one_shot / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `spatial_layers kind=parc_national` created_at min/max = 2026-09-14 / 2026-09-14 | `spatial_layers kind=parc_national` created_at min/max = 2026-09-14 / 2026-09-14 |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : Périmètres du Parc national de la Réunion (pnrun_2021) : modified 2025-01-06T06:26:29+00:00, data_processed 2025-01-06T07:31:39, 3 enregistrements  
Date/millésime publié : 2025-01-06 · Cadence du producteur : figée / non renseignée (update_frequency null, modified_updates_on_data_change false)  
Preuve : https://data.regionreunion.com/api/explore/v2.1/catalog/datasets/pnrun_2021  
Lu sur la page : Métadonnées ODS : title « Périmètres du Parc national de la Réunion », modified 2025-01-06T06:26:29+00:00, data_processed 2025-01-06T07:31:39+00:00, metadata_processed 2025-01-24, records_count 3, update_frequency null , la page HTML /information/ n'affiche aucune date en rendu statique

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `api`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 2025-01-06T06:26:29+00:00 », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `ok` ; ingestion ONE-SHOT à la main (`labuse ingest-…`), aucune relance planifiée.

**Verdict fraîcheur — LOCAL : À JOUR (pnrun_2021, figé au 2025-01-06)**  
**Verdict fraîcheur — PROD : À JOUR**  
**Écart local ↔ prod** : aucun sur les colonnes `data_sources` comparées ni sur les comptes.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : couche `parc_national` → `src/labuse/ingestion/layers_ingest.py` KIND_SOURCE (source déclarée « Parc National de La Réunion (INPN) »).
URL/fichier appelé : https://data.regionreunion.com/api/explore/v2.1/catalog/datasets/pnrun_2021/records. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `spatial_layers kind=parc_national` | 3 | 3 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=7 |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=7) : **certaines**
- `kind:parc_national` (clé : géométrie ∩ contour communal) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 3 | 3 | | Bras-Panon | 2 | 2 |
  | Entre-Deux | 3 | 3 | | L'Étang-Salé | 2 | 2 |
  | Petite-Île | 3 | 3 | | La Plaine-des-Palmistes | 2 | 2 |
  | Le Port | 1 | 1 | | La Possession | 2 | 2 |
  | Saint-André | 2 | 2 | | Saint-Benoît | 2 | 2 |
  | Saint-Denis | 2 | 2 | | Saint-Joseph | 3 | 3 |
  | Saint-Leu | 3 | 3 | | Saint-Louis | 3 | 3 |
  | Saint-Paul | 2 | 2 | | Saint-Pierre | 3 | 3 |
  | Saint-Philippe | 2 | 2 | | Sainte-Marie | 2 | 2 |
  | Sainte-Rose | 2 | 2 | | Sainte-Suzanne | 2 | 2 |
  | Salazie | 2 | 2 | | Le Tampon | 3 | 3 |
  | Les Trois-Bassins | 3 | 3 | | Cilaos | 2 | 2 |


**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/api/resume.py:47` (parc_national) ; `src/labuse/api/served_cascade.py:173` (parc_national) ; `src/labuse/api/app.py:8974` (parc_national) |
| fiche commune | **OUI** | `src/labuse/api/fiche_commune.py:145` (parc_national) ; `src/labuse/api/fiche_commune.py:233` (parc_national) ; `src/labuse/api/fiche_commune.py:766` (parc_national) … (+1) |
| couches de la carte | NON | aucun lecteur trouvé |
| filtres | NON | aucun lecteur trouvé |
| outils (menu Outils) | NON | aucun lecteur trouvé |
| exports PDF/Excel | **OUI** | `src/labuse/exports/blocs/annonce.py:611` (parc_national) ; `src/labuse/flash/data.py:73` (parc_national) ; `src/labuse/flash/data.py:489` (parc_national) … (+1) |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | **OUI** | `src/labuse/pige/api.py:1380` (parc_national) ; `src/labuse/pige/api.py:1384` (parc_national) |
| scoring | **OUI** | `src/labuse/cascade/layers/phase1.py:104` (parc_national) ; `src/labuse/scoring/cascade_v2.py:86` (parc_national) ; `src/labuse/scoring/dryrun.py:306` (parc_national) |
| moteur de faisabilité | NON | aucun lecteur trouvé |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 1 donnée(s) déclarée(s) sur ce réservoir — `parc_national_couche` (Parc national (couche)) → robinets couche.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : fiche_commune 1, outil 1, couche_carte 1.

**Lue par** : 5 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « Parc National de La Réunion (INPN) » / « millésime 2021 » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : PARTIEL — le Parc national figure aussi dans les espaces protégés INPN (fiche 25).

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `spatial_layers kind=parc_national` — identiques (géométrie+subtype+name+attrs) : local **0** / prod **0** ; même géométrie+subtype (attrs différents) : local 0 / prod 0 ; commune renseignée ≠ géométrie : local **0** / prod **0** ; commune NULL : local 3 / prod 3 ; data_source_id NULL : local 0 / prod 0.

## Verdict de la fiche

**SAINE**

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
