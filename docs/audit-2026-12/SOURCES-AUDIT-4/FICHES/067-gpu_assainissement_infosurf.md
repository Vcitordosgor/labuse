# Fiche 67 — GPU — zonages d'assainissement (info-surf typeinf 19)

**Statut** `alias` · **slug réservoir** `gpu_assainissement_infosurf` · **catégorie** assainissement · **producteur déclaré** IGN / Géoportail de l'urbanisme · **accès** REST/GeoJSON · **alias de** 63
URL documentation : https://apicarto.ign.fr/api/doc/gpu  
URL endpoint : https://apicarto.ign.fr/api/gpu/info-surf  
Note registre (`registre/tables.py`) : DOUBLON (canal info-surf de gpu_zonage_assainissement)
Nature registre : `propre` · tables déclarées : aucune · couches (kind) : aucune

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | GPU — idurba par commune ; SIG 4/24 au 11/07/2026 | GPU — idurba par commune ; SIG 4/24 au 11/07/2026 |
| horizon de la donnée (`source_horizon_at`) | — | — |
| dernière ingestion (`last_sync_at`) | — | — |
| mode de remplissage / cadence prévue chez nous | one_shot / — (365 j) | one_shot / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | aucune table datée | aucune table datée |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : Flux continu GPU (API apicarto v2.10.6, endpoint info-surf documenté) — alias de la source 63  
Date/millésime publié : 2026-12-06 · Cadence du producteur : continue (publications quotidiennes sur le GPU, dernières le 05/12/2026)  
Preuve : https://apicarto.ign.fr/api/doc/gpu.yml et https://apicarto.ign.fr/api/gpu/municipality?insee=97411  
Lu sur la page : gpu.yml : « /api/gpu/info-surf récupère les informations surfaciques d'un document d'urbanisme qui intersectent la géométrie » sans aucune date de fraîcheur, l'API répond aujourd'hui (timeStamp 2026-12-06T05:31:47Z), aucune cadence propre au typeinf 19 publiée

**Mécanisme de mise à jour** : aucune ligne `source_veille` (pas de sonde) ; ingestion ONE-SHOT à la main (`labuse ingest-…`), aucune relance planifiée.
→ **AUCUN MÉCANISME automatique** : ni job d'ingestion, ni sonde amont (au mieux un rappel).

**Verdict fraîcheur — LOCAL : INVÉRIFIABLE (alias de 63, aucune donnée propre)**  
**Verdict fraîcheur — PROD : INVÉRIFIABLE**  
**Écart local ↔ prod** : aucun sur les colonnes `data_sources` comparées ni sur les comptes.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : aucune table ni couche déclarée (voir statut et note registre).
URL/fichier appelé : https://apicarto.ign.fr/api/gpu/info-surf. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| (aucune) | — | — | — |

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

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « GPU — zonages d'assainissement (info-surf typeinf 19) » / « GPU — idurba par commune ; SIG 4/24 au 11/07/2026 » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : OUI — alias déclaré de 63 (même couche, canal info-surf).

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- aucune table ni couche propre à compter.

## Verdict de la fiche

**SAINE**

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
