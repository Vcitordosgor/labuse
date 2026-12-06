# Fiche 75 — OSM — transport (pôles d'échange & téléphérique)

**Statut** `connecte` · **slug réservoir** `osm_transport` · **catégorie** acces · **producteur déclaré** OpenStreetMap · **accès** Overpass/GeoJSON
URL documentation : https://wiki.openstreetmap.org/wiki/Key:public_transport  
URL endpoint : https://overpass-api.de/api/interpreter  
Nature registre : `propre` · tables déclarées : `spatial_layers` · couches (kind) : `telepherique`, `pole_echange`

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | extraction Overpass (base OSM vivante, ODbL) | OSM Réunion — extrait Geofabrik du 25/11/2026 |
| horizon de la donnée (`source_horizon_at`) | — | 2026-11-25 |
| dernière ingestion (`last_sync_at`) | — | 2026-11-26 22:41:31 |
| mode de remplissage / cadence prévue chez nous | one_shot / — (365 j) | one_shot / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `spatial_layers kind=telepherique` created_at min/max = 2026-10-11 / 2026-10-11<br>`spatial_layers kind=pole_echange` created_at min/max = 2026-10-11 / 2026-10-11 | `spatial_layers kind=telepherique` created_at min/max = 2026-11-26 / 2026-11-26<br>`spatial_layers kind=pole_echange` created_at min/max = 2026-11-26 / 2026-11-26 |

**Producteur, vérifié en ligne le 2026-12-06** (NON VÉRIFIÉ) : NON VÉRIFIÉ  
Date/millésime publié : — · Cadence du producteur : continue (base OSM vivante) — cadence non relue aujourd'hui chez le producteur  
Preuve : https://overpass-api.de/api/status (429 Too Many Requests) et https://overpass-api.de/api/timestamp (ECONNREFUSED), https://wiki.openstreetmap.org/wiki/Key:public_transport (accessible)  
Lu sur la page : Impossible de lire l'horodatage de la base Overpass : overpass-api.de répond 429 puis refuse la connexion, lz4/z.overpass-api.de injoignables, overpass.kumi.systems HTTP 500, seule la page de documentation wiki est accessible (« This page was last edited on 17 November 2026, at 19:44 »)

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `rappel`, actif=t) — prod : dernier passage 2026-11-10 07:00, vu « — », statut `injoignable` (TimeoutError: The read operation timed out), échecs consécutifs 16 ; local : dernier passage 2026-10-21 00:07, statut `injoignable` ; rappel manuel tous les 180 j ; la sentinelle « rappel » ne sonde rien : elle rappelle un geste manuel à échéance ; ingestion ONE-SHOT à la main (`labuse ingest-…`), aucune relance planifiée.
→ **AUCUN MÉCANISME automatique** : ni job d'ingestion, ni sonde amont (au mieux un rappel).

**Verdict fraîcheur — LOCAL : INVÉRIFIABLE (Overpass illisible)**  
**Verdict fraîcheur — PROD : INVÉRIFIABLE (Geofabrik 25/11/2026)**  
**Écart local ↔ prod** : millésime : local « extraction Overpass (base OSM vivante, ODbL) » ≠ prod « OSM Réunion — extrait Geofabrik du 25/11/2026 »; horizon : local « — » ≠ prod « 2026-11-25 »; last_sync : local « — » ≠ prod « 2026-11-26 22:41:31.695845+04 ».

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : couche `telepherique` → `src/labuse/ingestion/layers_ingest.py` KIND_SOURCE (source déclarée « OSM — transport (pôles d'échange & téléphérique) »); couche `pole_echange` → `src/labuse/ingestion/layers_ingest.py` KIND_SOURCE (source déclarée « OSM — transport (pôles d'échange & téléphérique) »).
URL/fichier appelé : https://overpass-api.de/api/interpreter. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `spatial_layers kind=telepherique` | 7 | 7 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=75 |
| `spatial_layers kind=pole_echange` | 61 | 61 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=74,75 |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=75) : **non déclarée au registre labuse.couverture**
- `kind:pole_echange` (clé : géométrie ∩ contour communal) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 1 | 1 | | Bras-Panon **0** | 0 | 0 |
  | Entre-Deux | 1 | 1 | | L'Étang-Salé **0** | 0 | 0 |
  | Petite-Île **0** | 0 | 0 | | La Plaine-des-Palmistes **0** | 0 | 0 |
  | Le Port | 5 | 5 | | La Possession | 3 | 3 |
  | Saint-André | 2 | 2 | | Saint-Benoît | 4 | 4 |
  | Saint-Denis | 14 | 14 | | Saint-Joseph | 2 | 2 |
  | Saint-Leu | 1 | 1 | | Saint-Louis | 5 | 5 |
  | Saint-Paul | 3 | 3 | | Saint-Pierre | 8 | 8 |
  | Saint-Philippe | 1 | 1 | | Sainte-Marie | 1 | 1 |
  | Sainte-Rose **0** | 0 | 0 | | Sainte-Suzanne | 1 | 1 |
  | Salazie | 1 | 1 | | Le Tampon | 8 | 8 |
  | Les Trois-Bassins **0** | 0 | 0 | | Cilaos **0** | 0 | 0 |
  Communes à 0 (7) : Bras-Panon, L'Étang-Salé, Petite-Île, La Plaine-des-Palmistes, Sainte-Rose, Les Trois-Bassins, Cilaos — aucune attente par commune déclarée pour cette couche dans FAMILLES : pour information, pas un défaut retenu.

- `kind:telepherique` (clé : géométrie ∩ contour communal) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons **0** | 0 | 0 | | Bras-Panon **0** | 0 | 0 |
  | Entre-Deux **0** | 0 | 0 | | L'Étang-Salé **0** | 0 | 0 |
  | Petite-Île **0** | 0 | 0 | | La Plaine-des-Palmistes **0** | 0 | 0 |
  | Le Port **0** | 0 | 0 | | La Possession **0** | 0 | 0 |
  | Saint-André **0** | 0 | 0 | | Saint-Benoît **0** | 0 | 0 |
  | Saint-Denis | 7 | 7 | | Saint-Joseph **0** | 0 | 0 |
  | Saint-Leu **0** | 0 | 0 | | Saint-Louis **0** | 0 | 0 |
  | Saint-Paul **0** | 0 | 0 | | Saint-Pierre **0** | 0 | 0 |
  | Saint-Philippe **0** | 0 | 0 | | Sainte-Marie **0** | 0 | 0 |
  | Sainte-Rose **0** | 0 | 0 | | Sainte-Suzanne **0** | 0 | 0 |
  | Salazie **0** | 0 | 0 | | Le Tampon **0** | 0 | 0 |
  | Les Trois-Bassins **0** | 0 | 0 | | Cilaos **0** | 0 | 0 |
  Communes à 0 (23) : Les Avirons, Bras-Panon, Entre-Deux, L'Étang-Salé, Petite-Île, La Plaine-des-Palmistes, Le Port, La Possession, Saint-André, Saint-Benoît, Saint-Joseph, Saint-Leu, Saint-Louis, Saint-Paul, Saint-Pierre, Saint-Philippe, Sainte-Marie, Sainte-Rose, Sainte-Suzanne, Salazie, Le Tampon, Les Trois-Bassins, Cilaos — aucune attente par commune déclarée pour cette couche dans FAMILLES : pour information, pas un défaut retenu.


**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/api/app.py:6676` (telepherique) ; `src/labuse/api/app.py:6707` (telepherique) ; `src/labuse/api/app.py:6760` (telepherique) … (+4) |
| fiche commune | NON | aucun lecteur trouvé |
| couches de la carte | **OUI** | `src/labuse/api/couches_tuyau.py:214` (telepherique) ; `src/labuse/api/couches_tuyau.py:215` (telepherique) ; `src/labuse/api/couches_tuyau.py:529` (telepherique) … (+2) |
| filtres | **OUI** | `src/labuse/filtres/sources.py:337` (telepherique) ; `src/labuse/filtres/sources.py:337` (pole_echange) |
| outils (menu Outils) | NON | aucun lecteur trouvé |
| exports PDF/Excel | **OUI** | `src/labuse/api/pdf_premium.py:861` (telepherique) |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | NON | aucun lecteur trouvé |
| moteur de faisabilité | NON | aucun lecteur trouvé |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 5 donnée(s) déclarée(s) sur ce réservoir — `distance_arret_m` (Transport public — au plus proche) → robinets fiche ; `tcsp_stationnement_allege` (Stationnement allégé (TCSP, L151-36)) → robinets fiche ; `transport_couche` (Transport public (couche)) → robinets couche ; `axes_couche` (Axes structurants (couche)) → robinets couche ; `ligne_bus_contact` (Ligne de bus au contact) → robinets fiche.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : fiche_parcelle 1, outil 1, filtre 1, couche_carte 2, export 1.

**Lue par** : 4 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « OSM — transport (pôles d'échange & téléphérique) » / « OSM Réunion — extrait Geofabrik du 25/11/2026 » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : PARTIEL — OSM (fiche 19).

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `spatial_layers kind=telepherique` — identiques (géométrie+subtype+name+attrs) : local **0** / prod **0** ; même géométrie+subtype (attrs différents) : local 0 / prod 0 ; commune renseignée ≠ géométrie : local **0** / prod **0** ; commune NULL : local 7 / prod 7 ; data_source_id NULL : local 0 / prod 0.
- `spatial_layers kind=pole_echange` — identiques (géométrie+subtype+name+attrs) : local **0** / prod **0** ; même géométrie+subtype (attrs différents) : local 0 / prod 0 ; commune renseignée ≠ géométrie : local **0** / prod **0** ; commune NULL : local 61 / prod 61 ; data_source_id NULL : local 0 / prod 0.

## Verdict de la fiche

**À CORRIGER**

- [propreté] sentinelle prod `injoignable` 16 passages consécutifs

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
