# Fiche 134 — Zonages d'assainissement SIG complets (EPCI / régies)

**Statut** `partenariat_requis` · **slug réservoir** `assainissement_sig_epci` · **catégorie** reseaux · **producteur déclaré** CINOR / TCO / CIVIS / CASUD / CIREST (et régies) · **accès** SIG/vecteur
URL documentation : https://www.civis.re/index.php/telechargements-dac  
URL endpoint : —  
Note registre (`registre/tables.py`) : CHANTIER — zonages SIG des 20 communes hors GPU, demande aux 5 EPCI/régies (DEMANDE-REGION-EPCI.md)
Nature registre : `propre` · tables déclarées : aucune · couches (kind) : aucune

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | en attente de la demande aux EPCI (GPU : 4/24) | en attente de la demande aux EPCI (GPU : 4/24) |
| horizon de la donnée (`source_horizon_at`) | — | — |
| dernière ingestion (`last_sync_at`) | — | — |
| mode de remplissage / cadence prévue chez nous | absente / — (— j) | absente / — (— j) |
| statut fraîcheur calculé (`fraicheur_statut`) | — | — |
| date réelle des données (max des colonnes date des tables alimentées) | aucune table datée | aucune table datée |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : Aucune donnée SIG de zonage publiée sur la page CIVIS, seul document : rapport d'enquête publique zonage d'assainissement Petite-Île (version 2022, fichier 2022_11_10), listing « mis à jour 10.03.26 »  
Date/millésime publié : 2022-11-10 · Cadence du producteur : non publiée (page de téléchargement de documents, pas de flux)  
Preuve : https://www.civis.re/index.php/telechargements-dac  
Lu sur la page : Page « téléchargements DAC » accessible, entrée « Rapport de l'enquête publique : zonage d'assainissement Petite-Île » décrite « Projet de zonage d'assainissement Eaux Usées de la commune de PETITE-ILE », chaque entrée porte « mis à jour 10.03.26 », règlement d'assainissement version 7 novembre 2024, source partenariat_requis sans jeu SIG ouvert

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

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « Zonages d'assainissement SIG complets (EPCI / régies) » / « en attente de la demande aux EPCI (GPU : 4/24) » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : PARTIEL — vise à compléter 63/67 (assainissement GPU 4/24).

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- aucune table ni couche propre à compter.

## Verdict de la fiche

**SAINE**

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
