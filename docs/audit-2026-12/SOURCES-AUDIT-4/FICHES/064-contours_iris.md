# Fiche 64 — Contours IRIS (IGN/INSEE)

**Statut** `connecte` · **slug réservoir** `contours_iris` · **catégorie** attractivite · **producteur déclaré** IGN / INSEE · **accès** WFS/GeoJSON
URL documentation : https://geoservices.ign.fr/contoursiris  
URL endpoint : https://data.geopf.fr/wfs/ows  
Nature registre : `propre` · tables déclarées : `spatial_layers` · couches (kind) : `iris_insee`

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | Contours IRIS — géographie 2024 (IGN/INSEE) | Contours IRIS — géographie 2024 (IGN/INSEE) |
| horizon de la donnée (`source_horizon_at`) | 2024-12-31 | 2024-12-31 |
| dernière ingestion (`last_sync_at`) | — | — |
| mode de remplissage / cadence prévue chez nous | one_shot / — (365 j) | one_shot / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `spatial_layers kind=iris_insee` created_at min/max = 2026-07-11 / 2026-07-11 | `spatial_layers kind=iris_insee` created_at min/max = 2026-07-11 / 2026-07-11 |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : CONTOURS-IRIS_3-0 édition 2026-01-01 (GPKG WGS84G FRA, updated 2026-07-03), dernière édition propre à la Réunion dans le flux : CONTOURS-IRIS_3-0__SHP_RGR92UTM40S_REU_2024-01-01 (updated 2025-01-17)  
Date/millésime publié : 2026-07-03 · Cadence du producteur : annuelle (éditions 2023, 2024, 2025, 2026 présentes dans le flux)  
Preuve : https://data.geopf.fr/telechargement/resource/CONTOURS-IRIS?page=5 et ?page=6  
Lu sur la page : Flux Géoplateforme (53 entrées) : « CONTOURS-IRIS_3-0__GPKG_WGS84G_FRA_2026-01-01 » editionDate 2026-01-01 updated 2026-07-03T14:59:00+01:00 (France entière, Réunion incluse), dernier paquet SHP dédié REU = 2024-01-01, fiche geoservices.ign.fr/contoursiris redirige vers cartes.gouv.fr (SPA, non lisible)

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `api`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 2026-11-10T00:00:00+00:00 », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `ok` ; ingestion ONE-SHOT à la main (`labuse ingest-…`), aucune relance planifiée.

**Verdict fraîcheur — LOCAL : EN RETARD (2 éditions : base géographie 2024, flux IGN à 2026-01-01 (publié 03/07/2026))**  
**Verdict fraîcheur — PROD : EN RETARD (2 éditions (idem))**  
**Écart local ↔ prod** : aucun sur les colonnes `data_sources` comparées ni sur les comptes.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : couche `iris_insee` → `src/labuse/ingestion/layers_ingest.py` KIND_SOURCE (source déclarée « Contours IRIS (IGN/INSEE) »).
URL/fichier appelé : https://data.geopf.fr/wfs/ows. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `spatial_layers kind=iris_insee` | 344 | 344 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=64 |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=64) : **non déclarée au registre labuse.couverture**
- `kind:iris_insee` (clé : géométrie ∩ contour communal) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 12 | 12 | | Bras-Panon | 15 | 15 |
  | Entre-Deux | 15 | 15 | | L'Étang-Salé | 13 | 13 |
  | Petite-Île | 13 | 13 | | La Plaine-des-Palmistes | 6 | 6 |
  | Le Port | 20 | 20 | | La Possession | 29 | 29 |
  | Saint-André | 24 | 24 | | Saint-Benoît | 24 | 24 |
  | Saint-Denis | 71 | 71 | | Saint-Joseph | 24 | 24 |
  | Saint-Leu | 19 | 19 | | Saint-Louis | 29 | 29 |
  | Saint-Paul | 54 | 54 | | Saint-Pierre | 51 | 51 |
  | Saint-Philippe | 9 | 9 | | Sainte-Marie | 24 | 24 |
  | Sainte-Rose | 16 | 16 | | Sainte-Suzanne | 19 | 19 |
  | Salazie | 19 | 19 | | Le Tampon | 37 | 37 |
  | Les Trois-Bassins | 13 | 13 | | Cilaos | 15 | 15 |


**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | NON | aucun lecteur trouvé |
| fiche commune | NON | aucun lecteur trouvé |
| couches de la carte | NON | aucun lecteur trouvé |
| filtres | **OUI** | `src/labuse/filtres/sources.py:1073` (iris_insee) |
| outils (menu Outils) | **OUI** (1 outil(s)) | ANC (service) — `src/labuse/anc_service.py:58` |
| exports PDF/Excel | NON | aucun lecteur trouvé |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | NON | aucun lecteur trouvé |
| moteur de faisabilité | NON | aucun lecteur trouvé |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 1 donnée(s) déclarée(s) sur ce réservoir — `iris_quartier` (Quartier INSEE (IRIS)) → robinets fiche, outil.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : fiche_parcelle 1, fiche_commune 1, outil 1, export 1.

**Lue par** : 2 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « Contours IRIS (IGN/INSEE) » / « Contours IRIS — géographie 2024 (IGN/INSEE) » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : aucune autre ligne `data_sources` avec le même producteur, la même URL ou le même jeu (vérifié sur les 130 lignes : URL endpoint/documentation, `alias_de`, nom du jeu).

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `spatial_layers kind=iris_insee` — identiques (géométrie+subtype+name+attrs) : local **0** / prod **0** ; même géométrie+subtype (attrs différents) : local 0 / prod 0 ; commune renseignée ≠ géométrie : local **0** / prod **0** ; commune NULL : local 0 / prod 0 ; data_source_id NULL : local 0 / prod 0.

## Verdict de la fiche

**À CORRIGER**

- [retard] Contours IRIS 2024 alors que 2025 et 2026 sont publiés ; les bases IRIS RP2023 (fiche 133, prod) sont en géographie 2025 → risque de non-appariement IRIS

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
