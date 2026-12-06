# Fiche 87 — MOBPRO (mobilités domicile-travail, INSEE)

**Statut** `retiree` · **slug réservoir** `mobpro` · **catégorie** economie · **producteur déclaré** INSEE (RP) · **accès** import CSV · **retirée le** 2026-09-06 (abandonnée par ZONE-DONNÉES (emplois de zone = tranches d'effectif SIRENE) ; lecteur zone.emplois_communes sans appelant (code mort) — table conservée, plus rien de servi)
URL documentation : https://www.insee.fr/fr/statistiques/7630376  
URL endpoint : —  
Note registre (`registre/tables.py`) : RETIRÉ 06/09/2026 (CIRCUIT-5b) — abandonné par ZONE-DONNÉES ; lecteur zone.emplois_communes sans appelant (code mort). Table conservée, plus lue.
Nature registre : `propre` · tables déclarées : `mobpro_commune` · couches (kind) : aucune

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | MOBPRO INSEE — fichier détail (millésime RP) | MOBPRO INSEE — fichier détail (millésime RP) |
| horizon de la donnée (`source_horizon_at`) | — | — |
| dernière ingestion (`last_sync_at`) | — | — |
| mode de remplissage / cadence prévue chez nous | one_shot / — (365 j) | one_shot / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `mobpro_commune.millesime` max = <br>`mobpro_commune.ingested_at` max =  | `mobpro_commune.millesime` max = <br>`mobpro_commune.ingested_at` max =  |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : MOBPRO fichier détail RP2022 (RP2022_mobpro) paru le 26/06/2025 — la page locale 7630376 est le millésime RP2020 paru le 27/06/2023  
Date/millésime publié : 2025-06-26 · Cadence du producteur : non énoncée sur les pages (millésimes RP2020 puis RP2022 observés)  
Preuve : https://www.insee.fr/fr/statistiques/8589904  
Lu sur la page : Page 7630376 « Mobilités professionnelles en 2020 » Paru le 27/06/2023, sans lien vers une édition plus récente, périodicité non indiquée. Page 8589904 « Mobilités professionnelles des individus : déplacements commune de résidence / commune de travail en 2022 » Paru le 26/06/2025, parquet 66 Mo / csv 83 Mo — un millésime plus récent (RP2022) existe

**Mécanisme de mise à jour** : aucune ligne `source_veille` (pas de sonde) ; ingestion ONE-SHOT à la main (`labuse ingest-…`), aucune relance planifiée.
→ **AUCUN MÉCANISME automatique** : ni job d'ingestion, ni sonde amont (au mieux un rappel).

**Verdict fraîcheur — LOCAL : SANS OBJET (aucune donnée stockée) (retirée 06/09/2026 ; table `mobpro_commune` conservée)**  
**Verdict fraîcheur — PROD : SANS OBJET (aucune donnée stockée)**  
**Écart local ↔ prod** : aucun sur les colonnes `data_sources` comparées ni sur les comptes.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : `mobpro_commune` : aucun INSERT/COPY trouvé dans `src/labuse` ni `scripts` (table remplie hors code, ou par ORM/`CREATE TABLE AS`).
URL/fichier appelé : —. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `mobpro_commune` | 0 | 0 | maille commune (`insee`), pas de rattachement parcelle |

**Couverture par commune (24)**

Aucune table ni couche à compter pour cette source (voir B2).

**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | NON | aucun lecteur trouvé |
| fiche commune | NON | aucun lecteur trouvé |
| couches de la carte | NON | aucun lecteur trouvé |
| filtres | NON | aucun lecteur trouvé |
| outils (menu Outils) | NON | aucun lecteur trouvé |
| exports PDF/Excel | NON | aucun lecteur trouvé |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | NON | aucun lecteur trouvé |
| moteur de faisabilité | NON | aucun lecteur trouvé |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : **aucune donnée déclarée sur ce réservoir** (`registre/donnees.py`).

**Lue par PERSONNE** : aucun consommateur client ne lit ses tables/couches (hors ingestion, registre et tests).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « MOBPRO (mobilités domicile-travail, INSEE) » / « MOBPRO INSEE — fichier détail (millésime RP) » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : aucune autre ligne `data_sources` avec le même producteur, la même URL ou le même jeu (vérifié sur les 130 lignes : URL endpoint/documentation, `alias_de`, nom du jeu).

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `mobpro_commune` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.

## Verdict de la fiche

**SAINE**

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
