# Fiche 93 — EDF Réunion — lignes moyenne tension HTA (open data)

**Statut** `connecte` · **slug réservoir** `edf_hta` · **catégorie** acces · **producteur déclaré** EDF SEI — open data La Réunion (portail Koumoul) · **accès** CSV data-fair (GeoJSON)
URL documentation : https://opendata-reunion.edf.fr/datasets/lignes-haute-tension-hta-aerien-run  
URL endpoint : https://opendata-reunion.edf.fr/datasets/lignes-haute-tension-hta-aerien-run  
Nature registre : `propre` · tables déclarées : `spatial_layers` · couches (kind) : `ligne_mt`

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | EDF géométrie ~02/2020 · publié 16/10/2025 | EDF géométrie ~02/2020 · publié 16/10/2025 |
| horizon de la donnée (`source_horizon_at`) | 2020-02-01 | 2020-02-01 |
| dernière ingestion (`last_sync_at`) | 2026-09-14 22:09:54 | 2026-09-14 22:09:54 |
| mode de remplissage / cadence prévue chez nous | one_shot / — (365 j) | one_shot / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `spatial_layers kind=ligne_mt` created_at min/max = 2026-09-14 / 2026-09-14 | `spatial_layers kind=ligne_mt` created_at min/max = 2026-09-14 / 2026-09-14 |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : Lignes HTA aérien La Réunion — données « Mis a jour en Fevrier 2020 », publiées le 16/10/2025 (dataUpdatedAt), fiche updatedAt 24/12/2025  
Date/millésime publié : 2025-10-16 · Cadence du producteur : annuelle (frequency annual, « Tous les ans »)  
Preuve : https://opendata-reunion.edf.fr/data-fair/api/v1/datasets/lignes-haute-tension-hta-aerien-run  
Lu sur la page : API data-fair : createdAt 2025-10-16T07:45, dataUpdatedAt 2025-10-16T08:21, finalizedAt 2025-11-27, updatedAt 2025-12-24 (métadonnées), frequency annual, description « Mis a jour en Fevrier 2020 » et « Des mises à jour seront publiées régulièrement » — identique à la base locale (géométrie 02/2020, publié 16/10/2025)

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `entete`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « Thu, 29 Jan 2026 20:56:59 GMT », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `ok` ; ingestion ONE-SHOT à la main (`labuse ingest-…`), aucune relance planifiée.

**Verdict fraîcheur — LOCAL : À JOUR (publication EDF 16/10/2025 = base)**  
**Verdict fraîcheur — PROD : À JOUR**  
**Écart local ↔ prod** : aucun sur les colonnes `data_sources` comparées ni sur les comptes.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : couche `ligne_mt` → `src/labuse/ingestion/layers_ingest.py` KIND_SOURCE (source déclarée « EDF Réunion — lignes moyenne tension HTA (open data) »).
URL/fichier appelé : https://opendata-reunion.edf.fr/datasets/lignes-haute-tension-hta-aerien-run. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `spatial_layers kind=ligne_mt` | 19480 | 19480 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=93 |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=93) : **non déclarée au registre labuse.couverture**
- `kind:ligne_mt` (clé : géométrie ∩ contour communal) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 246 | 246 | | Bras-Panon | 294 | 294 |
  | Entre-Deux | 172 | 172 | | L'Étang-Salé | 445 | 445 |
  | Petite-Île | 361 | 361 | | La Plaine-des-Palmistes | 208 | 208 |
  | Le Port | 1067 | 1067 | | La Possession | 625 | 625 |
  | Saint-André | 861 | 861 | | Saint-Benoît | 974 | 974 |
  | Saint-Denis | 2542 | 2542 | | Saint-Joseph | 896 | 896 |
  | Saint-Leu | 995 | 995 | | Saint-Louis | 1034 | 1034 |
  | Saint-Paul | 2477 | 2477 | | Saint-Pierre | 2236 | 2236 |
  | Saint-Philippe | 124 | 124 | | Sainte-Marie | 996 | 996 |
  | Sainte-Rose | 248 | 248 | | Sainte-Suzanne | 644 | 644 |
  | Salazie | 269 | 269 | | Le Tampon | 1490 | 1490 |
  | Les Trois-Bassins | 298 | 298 | | Cilaos | 158 | 158 |


**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/api/app.py:6680` (ligne_mt) ; `src/labuse/api/app.py:6709` (ligne_mt) ; `src/labuse/api/app.py:6764` (ligne_mt) … (+2) |
| fiche commune | NON | aucun lecteur trouvé |
| couches de la carte | NON | aucun lecteur trouvé |
| filtres | **OUI** | `src/labuse/filtres/sources.py:318` (ligne_mt) |
| outils (menu Outils) | NON | aucun lecteur trouvé |
| exports PDF/Excel | NON | aucun lecteur trouvé |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | NON | aucun lecteur trouvé |
| moteur de faisabilité | **OUI** | `src/labuse/implantation/lotissement.py:258` (ligne_mt) |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : **aucune donnée déclarée sur ce réservoir** (`registre/donnees.py`).
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : fiche_parcelle 1, filtre 1, couche_carte 1.

**Lue par** : 3 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « EDF Réunion — lignes moyenne tension HTA (open data) » / « EDF géométrie ~02/2020 · publié 16/10/2025 » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : aucune autre ligne `data_sources` avec le même producteur, la même URL ou le même jeu (vérifié sur les 130 lignes : URL endpoint/documentation, `alias_de`, nom du jeu).

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `spatial_layers kind=ligne_mt` — identiques (géométrie+subtype+name+attrs) : local **0** / prod **0** ; même géométrie+subtype (attrs différents) : local 0 / prod 0 ; commune renseignée ≠ géométrie : local **0** / prod **0** ; commune NULL : local 19480 / prod 19480 ; data_source_id NULL : local 0 / prod 0.

## Verdict de la fiche

**SAINE**

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
