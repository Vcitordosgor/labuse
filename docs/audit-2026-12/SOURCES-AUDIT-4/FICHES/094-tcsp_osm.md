# Fiche 94 — TCSP — voies bus en site propre (OSM)

**Statut** `connecte` · **slug réservoir** `tcsp_osm` · **catégorie** acces · **producteur déclaré** OpenStreetMap · **accès** Overpass/GeoJSON
URL documentation : https://wiki.openstreetmap.org/wiki/Tag:highway%3Dbusway  
URL endpoint : https://overpass-api.de/api/interpreter  
Nature registre : `propre` · tables déclarées : `spatial_layers` · couches (kind) : `tcsp_troncon`, `tcsp_station`, `tcsp_zone`

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | extraction Overpass (OSM, ODbL) — voies bus 974 | OSM Réunion — voies bus au 25/11/2026 |
| horizon de la donnée (`source_horizon_at`) | — | 2026-11-25 |
| dernière ingestion (`last_sync_at`) | 2026-09-05 15:24:17 | 2026-11-26 22:41:31 |
| mode de remplissage / cadence prévue chez nous | one_shot / — (365 j) | one_shot / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `spatial_layers kind=tcsp_troncon` created_at min/max = 2026-09-05 / 2026-09-05<br>`spatial_layers kind=tcsp_station` created_at min/max = 2026-09-05 / 2026-09-05<br>`spatial_layers kind=tcsp_zone` created_at min/max = 2026-09-05 / 2026-09-05 | `spatial_layers kind=tcsp_troncon` created_at min/max = 2026-11-26 / 2026-11-26<br>`spatial_layers kind=tcsp_station` created_at min/max = 2026-11-26 / 2026-11-26<br>`spatial_layers kind=tcsp_zone` created_at min/max = 2026-11-26 / 2026-11-26 |

**Producteur, vérifié en ligne le 2026-12-06** (NON VÉRIFIÉ) : flux continu OSM via Overpass — horodatage timestamp_osm_base non lu aujourd'hui  
Date/millésime publié : — · Cadence du producteur : continue (OSM) — non confirmée chez Overpass aujourd'hui  
Preuve : https://wiki.openstreetmap.org/wiki/Tag:highway%3Dbusway  
Lu sur la page : overpass-api.de/api/status et /api/interpreter (2 essais) et lz4.overpass-api.de sans réponse en 30 s, overpass.kumi.systems/api/status HTTP 500 — aucun timestamp_osm_base lu. Seule la page wiki du tag répond : « Status: approved », « This page was last edited on 15 October 2026, at 12:56 »

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `rappel`, actif=t) — prod : dernier passage 2026-11-10 07:00, vu « — », statut `injoignable` (TimeoutError: The read operation timed out), échecs consécutifs 16 ; local : dernier passage 2026-10-21 00:07, statut `injoignable` ; rappel manuel tous les 180 j ; la sentinelle « rappel » ne sonde rien : elle rappelle un geste manuel à échéance ; ingestion ONE-SHOT à la main (`labuse ingest-…`), aucune relance planifiée.
→ **AUCUN MÉCANISME automatique** : ni job d'ingestion, ni sonde amont (au mieux un rappel).

**Verdict fraîcheur — LOCAL : INVÉRIFIABLE (Overpass illisible)**  
**Verdict fraîcheur — PROD : INVÉRIFIABLE (25/11/2026)**  
**Écart local ↔ prod** : millésime : local « extraction Overpass (OSM, ODbL) — voies bus 974 » ≠ prod « OSM Réunion — voies bus au 25/11/2026 »; horizon : local « — » ≠ prod « 2026-11-25 »; last_sync : local « 2026-09-05 15:24:17.525973+04 » ≠ prod « 2026-11-26 22:41:31.695845+04 »; kind `tcsp_troncon` : 142 lignes local / 151 prod; kind `tcsp_station` : 44 lignes local / 47 prod.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : couche `tcsp_troncon` → `src/labuse/ingestion/layers_ingest.py` KIND_SOURCE (source déclarée « TCSP — voies bus en site propre (OSM) »); couche `tcsp_station` → `src/labuse/ingestion/layers_ingest.py` KIND_SOURCE (source déclarée « TCSP — voies bus en site propre (OSM) »); couche `tcsp_zone` → `src/labuse/ingestion/layers_ingest.py` KIND_SOURCE (source déclarée « TCSP — voies bus en site propre (OSM) »).
URL/fichier appelé : https://overpass-api.de/api/interpreter. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `spatial_layers kind=tcsp_troncon` | 142 | 151 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=94 |
| `spatial_layers kind=tcsp_station` | 44 | 47 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=94 |
| `spatial_layers kind=tcsp_zone` | 2 | 2 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=94 |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=94) : **non déclarée au registre labuse.couverture**
- `kind:tcsp_station` (clé : géométrie ∩ contour communal) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons **0** | 0 | 0 | | Bras-Panon **0** | 0 | 0 |
  | Entre-Deux **0** | 0 | 0 | | L'Étang-Salé **0** | 0 | 0 |
  | Petite-Île **0** | 0 | 0 | | La Plaine-des-Palmistes **0** | 0 | 0 |
  | Le Port | 2 | 2 | | La Possession | 1 | 1 |
  | Saint-André **0** | 0 | 0 | | Saint-Benoît **0** | 0 | 0 |
  | Saint-Denis | 19 | 19 | | Saint-Joseph **0** | 0 | 0 |
  | Saint-Leu **0** | 0 | 0 | | Saint-Louis **0** | 0 | 0 |
  | Saint-Paul | 11 | 11 | | Saint-Pierre | 5 | 5 |
  | Saint-Philippe **0** | 0 | 0 | | Sainte-Marie | 5 | 5 |
  | Sainte-Rose **0** | 0 | 0 | | Sainte-Suzanne | 1 | 1 |
  | Salazie **0** | 0 | 0 | | Le Tampon **0** | 0 | 3 |
  | Les Trois-Bassins **0** | 0 | 0 | | Cilaos **0** | 0 | 0 |
  Communes à 0 (17) : Les Avirons, Bras-Panon, Entre-Deux, L'Étang-Salé, Petite-Île, La Plaine-des-Palmistes, Saint-André, Saint-Benoît, Saint-Joseph, Saint-Leu, Saint-Louis, Saint-Philippe, Sainte-Rose, Salazie, Le Tampon, Les Trois-Bassins, Cilaos — aucune attente par commune déclarée pour cette couche dans FAMILLES : pour information, pas un défaut retenu.

- `kind:tcsp_troncon` (clé : géométrie ∩ contour communal) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons **0** | 0 | 0 | | Bras-Panon **0** | 0 | 0 |
  | Entre-Deux **0** | 0 | 0 | | L'Étang-Salé **0** | 0 | 0 |
  | Petite-Île **0** | 0 | 0 | | La Plaine-des-Palmistes **0** | 0 | 0 |
  | Le Port | 27 | 28 | | La Possession | 3 | 3 |
  | Saint-André **0** | 0 | 0 | | Saint-Benoît **0** | 0 | 0 |
  | Saint-Denis | 42 | 46 | | Saint-Joseph **0** | 0 | 0 |
  | Saint-Leu **0** | 0 | 0 | | Saint-Louis **0** | 0 | 0 |
  | Saint-Paul | 32 | 32 | | Saint-Pierre | 19 | 19 |
  | Saint-Philippe **0** | 0 | 0 | | Sainte-Marie | 13 | 13 |
  | Sainte-Rose **0** | 0 | 0 | | Sainte-Suzanne | 8 | 8 |
  | Salazie **0** | 0 | 0 | | Le Tampon **0** | 0 | 4 |
  | Les Trois-Bassins **0** | 0 | 0 | | Cilaos **0** | 0 | 0 |
  Communes à 0 (17) : Les Avirons, Bras-Panon, Entre-Deux, L'Étang-Salé, Petite-Île, La Plaine-des-Palmistes, Saint-André, Saint-Benoît, Saint-Joseph, Saint-Leu, Saint-Louis, Saint-Philippe, Sainte-Rose, Salazie, Le Tampon, Les Trois-Bassins, Cilaos — aucune attente par commune déclarée pour cette couche dans FAMILLES : pour information, pas un défaut retenu.

- `kind:tcsp_zone` (clé : géométrie ∩ contour communal) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons **0** | 0 | 0 | | Bras-Panon **0** | 0 | 0 |
  | Entre-Deux **0** | 0 | 0 | | L'Étang-Salé **0** | 0 | 0 |
  | Petite-Île **0** | 0 | 0 | | La Plaine-des-Palmistes **0** | 0 | 0 |
  | Le Port | 2 | 2 | | La Possession | 2 | 2 |
  | Saint-André | 2 | 2 | | Saint-Benoît **0** | 0 | 0 |
  | Saint-Denis | 2 | 2 | | Saint-Joseph **0** | 0 | 0 |
  | Saint-Leu **0** | 0 | 0 | | Saint-Louis **0** | 0 | 0 |
  | Saint-Paul | 2 | 2 | | Saint-Pierre | 2 | 2 |
  | Saint-Philippe **0** | 0 | 0 | | Sainte-Marie | 2 | 2 |
  | Sainte-Rose **0** | 0 | 0 | | Sainte-Suzanne | 2 | 2 |
  | Salazie **0** | 0 | 0 | | Le Tampon **0** | 0 | 2 |
  | Les Trois-Bassins **0** | 0 | 0 | | Cilaos **0** | 0 | 0 |
  Communes à 0 (16) : Les Avirons, Bras-Panon, Entre-Deux, L'Étang-Salé, Petite-Île, La Plaine-des-Palmistes, Saint-Benoît, Saint-Joseph, Saint-Leu, Saint-Louis, Saint-Philippe, Sainte-Rose, Salazie, Le Tampon, Les Trois-Bassins, Cilaos — aucune attente par commune déclarée pour cette couche dans FAMILLES : pour information, pas un défaut retenu.


**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/api/app.py:6776` (tcsp_station) |
| fiche commune | NON | aucun lecteur trouvé |
| couches de la carte | **OUI** | `src/labuse/api/couches_tuyau.py:66` (tcsp_troncon) ; `src/labuse/api/couches_tuyau.py:66` (tcsp_station) ; `src/labuse/api/couches_tuyau.py:66` (tcsp_zone) |
| filtres | **OUI** | `src/labuse/filtres/sources.py:337` (tcsp_troncon) ; `src/labuse/filtres/sources.py:337` (tcsp_station) ; `src/labuse/filtres/sources.py:337` (tcsp_zone) |
| outils (menu Outils) | NON | aucun lecteur trouvé |
| exports PDF/Excel | NON | aucun lecteur trouvé |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | NON | aucun lecteur trouvé |
| moteur de faisabilité | **OUI** | `src/labuse/implantation/moteur.py:1222` (tcsp_station) |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 1 donnée(s) déclarée(s) sur ce réservoir — `tcsp_couche` (Stationnement allégé — TCSP (couche)) → robinets couche.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : couche_carte 1, export 1.

**Lue par** : 4 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « TCSP — voies bus en site propre (OSM) » / « OSM Réunion — voies bus au 25/11/2026 » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : PARTIEL — OSM (fiche 19).

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `spatial_layers kind=tcsp_troncon` — identiques (géométrie+subtype+name+attrs) : local **0** / prod **0** ; même géométrie+subtype (attrs différents) : local 0 / prod 0 ; commune renseignée ≠ géométrie : local **0** / prod **0** ; commune NULL : local 142 / prod 151 ; data_source_id NULL : local 0 / prod 0.
- `spatial_layers kind=tcsp_station` — identiques (géométrie+subtype+name+attrs) : local **0** / prod **0** ; même géométrie+subtype (attrs différents) : local 0 / prod 0 ; commune renseignée ≠ géométrie : local **0** / prod **0** ; commune NULL : local 44 / prod 47 ; data_source_id NULL : local 0 / prod 0.
- `spatial_layers kind=tcsp_zone` — identiques (géométrie+subtype+name+attrs) : local **0** / prod **0** ; même géométrie+subtype (attrs différents) : local 0 / prod 0 ; commune renseignée ≠ géométrie : local **0** / prod **0** ; commune NULL : local 2 / prod 2 ; data_source_id NULL : local 0 / prod 0.

## Verdict de la fiche

**À CORRIGER**

- [propreté] sentinelle prod `injoignable` 16 passages consécutifs

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
