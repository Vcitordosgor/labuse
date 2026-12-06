# Fiche 65 — RGE ALTI 5 m (IGN)

**Statut** `alias` · **slug réservoir** `rge_alti_5m` · **catégorie** terrain · **producteur déclaré** IGN / Géoplateforme · **accès** import raster · **alias de** 6
URL documentation : https://geoservices.ign.fr/rgealti  
URL endpoint : —  
Note registre (`registre/tables.py`) : DOUBLON (même réservoir que rge_alti)
Nature registre : `propre` · tables déclarées : `rgealti_pente_5m` · couches (kind) : aucune

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | RGE ALTI® 5 m (IGN) — édition non enregistrée | RGE ALTI® 5 m (IGN) — édition non enregistrée |
| horizon de la donnée (`source_horizon_at`) | — | — |
| dernière ingestion (`last_sync_at`) | — | — |
| mode de remplissage / cadence prévue chez nous | one_shot / — (365 j) | one_shot / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | aucune table datée | aucune table datée |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : RGEALTI_2-0_5M_ASC_RGR92UTM40S-REUN89_D974_2023-09-05 (édition 2023-09-05), le 1M TIF a été re-publié le 2026-09-28  
Date/millésime publié : 2023-09-05 · Cadence du producteur : irrégulière (une seule édition D974 publiée dans le flux, 2023-09-05) — aucune cadence publiée  
Preuve : https://data.geopf.fr/telechargement/resource/RGEALTI?zone=D974  
Lu sur la page : Flux Géoplateforme : 3 entrées D974, toutes editionDate 2023-09-05, 5M ASC updated 2024-10-02, 1M ASC updated 2024-10-02, 1M TIF updated 2026-09-28T14:59:00+01:00, la fiche geoservices.ign.fr/rgealti redirige vers cartes.gouv.fr (SPA, non lisible)

**Mécanisme de mise à jour** : aucune ligne `source_veille` (pas de sonde) ; ingestion ONE-SHOT à la main (`labuse ingest-…`), aucune relance planifiée.
→ **AUCUN MÉCANISME automatique** : ni job d'ingestion, ni sonde amont (au mieux un rappel).

**Verdict fraîcheur — LOCAL : À JOUR de fait (unique édition 2023-09-05, alias de 6)**  
**Verdict fraîcheur — PROD : À JOUR**  
**Écart local ↔ prod** : aucun sur les colonnes `data_sources` comparées ni sur les comptes.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : `rgealti_pente_5m` : aucun INSERT/COPY trouvé dans `src/labuse` ni `scripts` (table remplie hors code, ou par ORM/`CREATE TABLE AS`).
URL/fichier appelé : —. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `rgealti_pente_5m` | 2793 | 2793 | aucune clé parcelle/commune directe (colonnes : rid, rast) |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=65) : **non déclarée au registre labuse.couverture**
- `rgealti_pente_5m` : (aucune colonne commune) — couverture par commune NON VÉRIFIABLE (pas de rattachement communal direct).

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
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : fiche_parcelle 1.

**Lue par PERSONNE** : aucun consommateur client ne lit ses tables/couches (hors ingestion, registre et tests).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « RGE ALTI 5 m (IGN) » / « RGE ALTI® 5 m (IGN) — édition non enregistrée » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : OUI — alias déclaré de 6.

**C2. Doublon de branchement** : PARTIEL — voir 6.

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `rgealti_pente_5m` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.

## Verdict de la fiche

**SAINE**

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
