# Fiche 141 — LOVAC (logements vacants)

**Statut** `partenariat_requis` · **slug réservoir** `lovac` · **catégorie** logement · **producteur déclaré** Cerema / DGFiP (LOVAC) · **accès** convention
URL documentation : https://datafoncier.cerema.fr/actualites/millesime-2025-lovac-disponible  
URL endpoint : —  
Note registre (`registre/tables.py`) : SOUS CONVENTION (SOURCES-1 lot 7) — LOVAC détail RÉSERVÉ aux collectivités et à leurs prestataires (fiche 19) ; en attendant, vacance INSEE RP par IRIS (lot 6)
Nature registre : `propre` · tables déclarées : aucune · couches (kind) : aucune

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | convention non instruite (millésime 2025 publié) | convention non instruite (millésime 2025 publié) |
| horizon de la donnée (`source_horizon_at`) | — | — |
| dernière ingestion (`last_sync_at`) | — | — |
| mode de remplissage / cadence prévue chez nous | absente / — (— j) | absente / — (— j) |
| statut fraîcheur calculé (`fraicheur_statut`) | — | — |
| date réelle des données (max des colonnes date des tables alimentées) | aucune table datée | aucune table datée |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : LOVAC millésime 2026 (fichier 1767BISCOM 2026, vacance déclarée au 1er janvier 2025) - plus récent que le 2025 noté en base  
Date/millésime publié : 2026-05-18 · Cadence du producteur : annuelle (data.gouv LOVAC open data frequency=annual, millésimes 2020 à 2026)  
Preuve : https://datafoncier.cerema.fr/actualites/millesime-2026-lovac-disponible  
Lu sur la page : Actualité du 18/05/2026 : « LOVAC 2026, la base de données sur les locaux résidentiels vacants, est disponible », couverture RNB 69 % en 2026, l'actualité LOVAC 2025 datait du 23/05/2025, jeu open data data.gouv 61816c6e23197bb34835228e last_update 2026-06-25 (communes/départements/régions 2020-2026)

**Mécanisme de mise à jour** : aucune ligne `source_veille` (pas de sonde) ; aucune donnée (chantier / hub / retirée).
→ **AUCUN MÉCANISME automatique** : ni job d'ingestion, ni sonde amont (au mieux un rappel).

**Verdict fraîcheur — LOCAL : SANS OBJET (aucune donnée stockée)**  
**Verdict fraîcheur — PROD : SANS OBJET (aucune donnée stockée)**  
**Écart local ↔ prod** : aucun sur les colonnes `data_sources` comparées ni sur les comptes.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : aucune table ni couche déclarée (voir statut et note registre).
URL/fichier appelé : —. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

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

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « LOVAC (logements vacants) » / « convention non instruite (millésime 2025 publié) » (prod) — texte « millésime 2025 publié » PÉRIMÉ : LOVAC 2026 disponible depuis le 18/05/2026.

## C. Doublons

**C1. Doublon de source** : PARTIEL — même convention que 27/142.

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- aucune table ni couche propre à compter.

## Verdict de la fiche

**À CORRIGER**

- [propreté] libellé millésime périmé (2025 → 2026)

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
