# Fiche 48 — PVGIS (Commission européenne)

**Statut** `connecte` · **slug réservoir** `pvgis` · **catégorie** energie · **producteur déclaré** CE / JRC · **accès** REST/JSON
URL documentation : https://joint-research-centre.ec.europa.eu/photovoltaic-geographical-information-system-pvgis_en  
URL endpoint : https://re.jrc.ec.europa.eu/api/v5_3/PVcalc  
Nature registre : `propre` · tables déclarées : `solar_grid`, `parcel_solar` · couches (kind) : aucune

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | PVGIS v5.3 · modèle SARAH3 (relevé au run du builder solaire) | PVGIS v5.3 · modèle SARAH3 (relevé au run du builder solaire) |
| horizon de la donnée (`source_horizon_at`) | — | — |
| dernière ingestion (`last_sync_at`) | 2026-08-23 16:56:49 | 2026-08-23 16:56:49 |
| mode de remplissage / cadence prévue chez nous | one_shot / — (365 j) | one_shot / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `solar_grid.fetched_at` max = 2026-08-23 16:49:19.431248+04<br>`parcel_solar.updated_at` max = 2026-08-23 16:53:14.976142+04 | `solar_grid.fetched_at` max = 2026-08-23 16:49:19.431248+04<br>`parcel_solar.updated_at` max = 2026-11-27 00:22:03.151581+04 |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : PVGIS 5.3 version de production depuis septembre 2024 (SARAH-3 2005-2023), PVGIS 6 bêta juin 2026 (données 2014-2025), version complète attendue 2027  
Date/millésime publié : 2024-09 · Cadence du producteur : irrégulière (releases 09/2017, 12/2019, 03/2022, 09/2024, bêta 06/2026)  
Preuve : https://joint-research-centre.ec.europa.eu/photovoltaic-geographical-information-system-pvgis/pvgis-releases/pvgis-53_en  
Lu sur la page : Page PVGIS 5.3 : Version 5.3 is the production version for the web user interface and for API calls since September 2024, CMSAF SARAH-3 time frame 2005-2023, page future-release-planning : PVGIS 6 released in beta version in June 2026 et full version expected for 2027, outil pvg_tools Last update: 10/10/2025

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `rappel`, actif=t) — prod : dernier passage 2026-10-09 20:36, vu « PVGIS v5.3 · modèle SARAH-3 », statut `ok` ; local : dernier passage 2026-09-24 00:17, statut `ok` ; rappel manuel tous les 365 j ; la sentinelle « rappel » ne sonde rien : elle rappelle un geste manuel à échéance ; ingestion ONE-SHOT à la main (`labuse ingest-…`), aucune relance planifiée.
→ **AUCUN MÉCANISME automatique** : ni job d'ingestion, ni sonde amont (au mieux un rappel).

**Verdict fraîcheur — LOCAL : À JOUR (PVGIS 5.3 = version de production ; v6 bêta non retenue)**  
**Verdict fraîcheur — PROD : À JOUR**  
**Écart local ↔ prod** : aucun sur les colonnes `data_sources` comparées ni sur les comptes.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : `solar_grid` : aucun INSERT/COPY trouvé dans `src/labuse` ni `scripts` (table remplie hors code, ou par ORM/`CREATE TABLE AS`); `parcel_solar` écrite par `src/labuse/ingestion/solaire.py:206` (INSERT INTO).
URL/fichier appelé : https://re.jrc.ec.europa.eu/api/v5_3/PVcalc. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `solar_grid` | 15680 | 15680 | géométrie `geom` (intersection avec parcels à la lecture) |
| `parcel_solar` | 431663 | 431663 | colonne `idu` (idu cadastral) |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=48) : **non déclarée au registre labuse.couverture**
- `parcel_solar` (clé : idu) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 8611 | 8611 | | Bras-Panon | 6041 | 6041 |
  | Entre-Deux | 6312 | 6312 | | L'Étang-Salé | 9070 | 9070 |
  | Petite-Île | 13137 | 13137 | | La Plaine-des-Palmistes | 6450 | 6450 |
  | Le Port | 10195 | 10195 | | La Possession | 13338 | 13338 |
  | Saint-André | 22600 | 22600 | | Saint-Benoît | 21671 | 21671 |
  | Saint-Denis | 38138 | 38138 | | Saint-Joseph | 28959 | 28959 |
  | Saint-Leu | 22959 | 22959 | | Saint-Louis | 29241 | 29241 |
  | Saint-Paul | 51129 | 51129 | | Saint-Pierre | 42425 | 42425 |
  | Saint-Philippe | 4162 | 4162 | | Sainte-Marie | 16746 | 16746 |
  | Sainte-Rose | 6287 | 6287 | | Sainte-Suzanne | 12527 | 12527 |
  | Salazie | 7035 | 7035 | | Le Tampon | 42756 | 42756 |
  | Les Trois-Bassins | 5314 | 5314 | | Cilaos | 6560 | 6560 |

- `solar_grid` : (aucune colonne commune) — couverture par commune NON VÉRIFIABLE (pas de rattachement communal direct).

**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/bati.py:167` (parcel_solar) |
| fiche commune | NON | aucun lecteur trouvé |
| couches de la carte | NON | aucun lecteur trouvé |
| filtres | NON | aucun lecteur trouvé |
| outils (menu Outils) | **OUI** (3 outil(s)) | api/modules.py (outils serveur) — `src/labuse/api/modules.py:1121` ; Prospection solaire — `frontend/src/components/outils/ProspectionSolaire.tsx:2` ; registry — `frontend/src/components/outils/registry.ts:142` |
| exports PDF/Excel | **OUI** | `src/labuse/flash/data.py:104` (parcel_solar) ; `src/labuse/flash/data.py:751` (parcel_solar) |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | NON | aucun lecteur trouvé |
| moteur de faisabilité | **OUI** | `src/labuse/faisabilite/viabilisation_build.py:249` (parcel_solar) |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 1 donnée(s) déclarée(s) sur ce réservoir — `prod_spec_kwh_kwc` (Productible) → robinets fiche, outil.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : fiche_parcelle 1, fiche_commune 1, outil 2, export 1.

**Lue par** : 4 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « PVGIS (Commission européenne) » / « PVGIS v5.3 · modèle SARAH3 (relevé au run du builder solaire) » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : aucune autre ligne `data_sources` avec le même producteur, la même URL ou le même jeu (vérifié sur les 130 lignes : URL endpoint/documentation, `alias_de`, nom du jeu).

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `solar_grid` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.
- `parcel_solar` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.

## Verdict de la fiche

**SAINE**

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
