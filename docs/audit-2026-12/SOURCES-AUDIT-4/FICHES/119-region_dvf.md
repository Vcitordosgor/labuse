# Fiche 119 — DVF Réunion (Région, data.regionreunion.com)

**Statut** `alias` · **slug réservoir** `region_dvf` · **catégorie** marche · **producteur déclaré** Région Réunion (Opendatasoft) — DV3F public · **accès** REST/JSON (ODS v2.1) · **alias de** 5
URL documentation : https://data.regionreunion.com/explore/dataset/demande-de-valeurs-foncierespublic/  
URL endpoint : https://data.regionreunion.com/api/explore/v2.1/catalog/datasets/demande-de-valeurs-foncierespublic/records  
Note registre (`registre/tables.py`) : aucune donnée servie — échantillon producteur du filtre DVF (filtres/echantillons/dvf.json, fenêtres 2019-2020 ; jeu Région figé à mi-2021, SOURCES-1 lot 4)
Nature registre : `propre` · tables déclarées : aucune · couches (kind) : aucune

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | jeu figé 2014→mi-2021 (54 449 mutations) — contrôle producteur | jeu figé 2014→mi-2021 (54 449 mutations) — contrôle producteur |
| horizon de la donnée (`source_horizon_at`) | — | — |
| dernière ingestion (`last_sync_at`) | — | — |
| mode de remplissage / cadence prévue chez nous | en_direct / — (— j) | en_direct / — (— j) |
| statut fraîcheur calculé (`fraicheur_statut`) | — | — |
| date réelle des données (max des colonnes date des tables alimentées) | aucune table datée | aucune table datée |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : jeu figé : « Demande de valeurs foncières à La Réunion » (publisher Cerema) modified 2021-06-01, data_processed 2026-10-06, records_count 93182, update_frequency null  
Date/millésime publié : 2021-06-01 · Cadence du producteur : figée (dernière modification des données 2021-06-01, update_frequency non renseignée)  
Preuve : https://data.regionreunion.com/api/explore/v2.1/catalog/datasets/demande-de-valeurs-foncierespublic  
Lu sur la page : API Opendatasoft : modified « 2021-06-01T10:54:16+00:00 », data_processed « 2026-10-06T02:00:48+00:00 », metadata_processed 2026-12-06, records_count 93182 (le local compte 54 449 mutations : écart à vérifier, un enregistrement ≠ une mutation), description « transactions immobilières sur La Réunion des cinq dernières années », publisher Cerema

**Mécanisme de mise à jour** : aucune ligne `source_veille` (pas de sonde) ; lecture en direct de l'API à la requête (pas de stock).

**Verdict fraîcheur — LOCAL : À JOUR (jeu figé 2021, alias de 5, 0 donnée servie)**  
**Verdict fraîcheur — PROD : À JOUR**  
**Écart local ↔ prod** : aucun sur les colonnes `data_sources` comparées ni sur les comptes.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : aucune table ni couche déclarée (voir statut et note registre).
URL/fichier appelé : https://data.regionreunion.com/api/explore/v2.1/catalog/datasets/demande-de-valeurs-foncierespublic/records. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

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

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « DVF Réunion (Région, data.regionreunion.com) » / « jeu figé 2014→mi-2021 (54 449 mutations) — contrôle producteur » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : OUI — alias déclaré de 5.

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- aucune table ni couche propre à compter.

## Verdict de la fiche

**SAINE**

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
