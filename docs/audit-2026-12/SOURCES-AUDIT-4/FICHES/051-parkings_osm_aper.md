# Fiche 51 — Parkings OSM (loi APER)

**Statut** `connecte` · **slug réservoir** `parkings_osm_aper` · **catégorie** energie · **producteur déclaré** OpenStreetMap · **accès** Overpass/GeoJSON
URL documentation : https://wiki.openstreetmap.org/wiki/Tag:amenity%3Dparking  
URL endpoint : https://overpass-api.de/api/interpreter  
Nature registre : `propre` · tables déclarées : `parkings_aper` · couches (kind) : aucune

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | — | OSM Réunion — parkings au 25/11/2026 |
| horizon de la donnée (`source_horizon_at`) | — | 2026-11-25 |
| dernière ingestion (`last_sync_at`) | 2026-07-11 11:35:17 | 2026-11-26 22:43:16 |
| mode de remplissage / cadence prévue chez nous | one_shot / — (365 j) | one_shot / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `parkings_aper.echeance` max = 2028-07-01<br>`parkings_aper.updated_at` max = 2026-07-11 15:57:37.399702+04 | `parkings_aper.echeance` max = 2028-07-01<br>`parkings_aper.updated_at` max = 2026-11-26 22:44:48.563424+04 |

**Producteur, vérifié en ligne le 2026-12-06** (NON VÉRIFIÉ) : NON VÉRIFIÉ  
Date/millésime publié : NON VÉRIFIÉ · Cadence du producteur : NON VÉRIFIÉ  
Preuve : https://overpass-api.de/api/status  
Lu sur la page : overpass-api.de HTTP 429 puis connexion refusée (status et interpreter, 2 tentatives), miroir overpass.kumi.systems en erreur runtime osm3s_osm_base, aucun timestamp_osm_base lu, seule la page wiki Tag:amenity=parking répond (last edited 19 November 2026)

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `rappel`, actif=t) — prod : dernier passage 2026-11-10 07:00, vu « — », statut `injoignable` (TimeoutError: The read operation timed out), échecs consécutifs 18 ; local : dernier passage 2026-10-21 00:07, statut `injoignable` ; rappel manuel tous les 180 j ; la sentinelle « rappel » ne sonde rien : elle rappelle un geste manuel à échéance ; ingestion ONE-SHOT à la main (`labuse ingest-…`), aucune relance planifiée.
→ **AUCUN MÉCANISME automatique** : ni job d'ingestion, ni sonde amont (au mieux un rappel).

**Verdict fraîcheur — LOCAL : INVÉRIFIABLE (Overpass illisible aujourd'hui) — millésime local vide, sync 11/07/2026**  
**Verdict fraîcheur — PROD : INVÉRIFIABLE — extrait 25/11/2026**  
**Écart local ↔ prod** : millésime : local « — » ≠ prod « OSM Réunion — parkings au 25/11/2026 »; horizon : local « — » ≠ prod « 2026-11-25 »; last_sync : local « 2026-07-11 11:35:17.58753+04 » ≠ prod « 2026-11-26 22:43:16.605781+04 »; `parkings_aper` : 901 lignes local / 984 prod.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : `parkings_aper` : aucun INSERT/COPY trouvé dans `src/labuse` ni `scripts` (table remplie hors code, ou par ORM/`CREATE TABLE AS`).
URL/fichier appelé : https://overpass-api.de/api/interpreter. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `parkings_aper` | 901 | 984 | géométrie `geom` (intersection avec parcels à la lecture) |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=51) : **non déclarée au registre labuse.couverture**
- `parkings_aper` : (aucune colonne commune) — couverture par commune NON VÉRIFIABLE (pas de rattachement communal direct).

**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | NON | aucun lecteur trouvé |
| fiche commune | NON | aucun lecteur trouvé |
| couches de la carte | NON | aucun lecteur trouvé |
| filtres | NON | aucun lecteur trouvé |
| outils (menu Outils) | NON | aucun lecteur trouvé |
| exports PDF/Excel | **OUI** | `src/labuse/flash/data.py:108` (parkings_aper) ; `src/labuse/flash/data.py:779` (parkings_aper) |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | NON | aucun lecteur trouvé |
| moteur de faisabilité | **OUI** | `src/labuse/faisabilite/viabilisation_build.py:274` (parkings_aper) ; `src/labuse/faisabilite/viabilisation_build.py:279` (parkings_aper) ; `src/labuse/faisabilite/viabilisation_build.py:283` (parkings_aper) |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 1 donnée(s) déclarée(s) sur ce réservoir — `viabilisation_verdict` (Viabilisation (faisceau)) → robinets fiche.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : fiche_parcelle 2.

**Lue par** : 2 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « Parkings OSM (loi APER) » / « OSM Réunion — parkings au 25/11/2026 » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : PARTIEL — OSM (fiche 19).

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `parkings_aper` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.

## Verdict de la fiche

**À CORRIGER**

- [propreté] sentinelle prod `injoignable` depuis 18 passages consécutifs : la surveillance de cette source est morte sans alerte visible
- [propreté] millésime vide en local

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
