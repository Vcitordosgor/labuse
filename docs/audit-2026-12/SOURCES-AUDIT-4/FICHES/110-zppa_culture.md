# Fiche 110 — ZPPA — zones de présomption de prescription archéologique (Atlas des patrimoines)

**Statut** `partenariat_requis` · **slug réservoir** `zppa_culture` · **catégorie** patrimoine · **producteur déclaré** Ministère de la Culture / DAC de La Réunion · **accès** WFS/shp
URL documentation : https://www.culture.gouv.fr/regions/dac-de-la-reunion/la-direction-des-affaires-culturelles-de-la-reunion/patrimoine-architecture-environnement/archeologie/Zones-de-presomption-de-prescription-archeologique-ZPPA  
URL endpoint : https://atlas.patrimoines.culture.fr/  
Note registre (`registre/tables.py`) : aucune donnée — Atlas des patrimoines injoignable au 06/09/2026, rappel sentinelle 180 j (SOURCES-1 lot 1)
Nature registre : `propre` · tables déclarées : aucune · couches (kind) : aucune

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | aucune donnée — Atlas injoignable (06/09/2026) | aucune donnée — Atlas injoignable (06/09/2026) |
| horizon de la donnée (`source_horizon_at`) | — | — |
| dernière ingestion (`last_sync_at`) | — | — |
| mode de remplissage / cadence prévue chez nous | absente / — (— j) | absente / — (— j) |
| statut fraîcheur calculé (`fraicheur_statut`) | — | — |
| date réelle des données (max des colonnes date des tables alimentées) | aucune table datée | aucune table datée |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : page DAC Réunion « Publié le 5 mai 2022 », 2 archives ZIP « ZPPA StPaul » et « ZPPA StPierre », aucune date de mise à jour , Atlas des patrimoines injoignable (erreur SSL WRONG_VERSION_NUMBER)  
Date/millésime publié : 2022-05-05 · Cadence du producteur : NON VÉRIFIÉ (page sans date de mise à jour, Atlas injoignable)  
Preuve : https://www.culture.gouv.fr/regions/dac-de-la-reunion/la-direction-des-affaires-culturelles-de-la-reunion/patrimoine-architecture-environnement/archeologie/Zones-de-presomption-de-prescription-archeologique-ZPPA  
Lu sur la page : Page DAC : « Publié le 5 mai 2022 », seules données = 2 ZIP (StPaul, StPierre), aucune liste de communes ni dates d'arrêtés , https://atlas.patrimoines.culture.fr/ : erreur SSL aujourd'hui , aucun jeu ZPPA Réunion ou national sur data.gouv (recherche API : Clermont-Ferrand et Nouvelle-Aquitaine seulement)

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `rappel`, actif=t) — prod : dernier passage —, vu « — », statut `—` ; local : dernier passage —, statut `—` ; rappel manuel tous les 180 j ; la sentinelle « rappel » ne sonde rien : elle rappelle un geste manuel à échéance ; aucune donnée (chantier / hub / retirée).
→ **AUCUN MÉCANISME automatique** : ni job d'ingestion, ni sonde amont (au mieux un rappel).

**Verdict fraîcheur — LOCAL : SANS OBJET (aucune donnée stockée) (Atlas injoignable)**  
**Verdict fraîcheur — PROD : SANS OBJET (aucune donnée stockée)**  
**Écart local ↔ prod** : aucun sur les colonnes `data_sources` comparées ni sur les comptes.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : aucune table ni couche déclarée (voir statut et note registre).
URL/fichier appelé : https://atlas.patrimoines.culture.fr/. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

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

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « ZPPA — zones de présomption de prescription archéologique (Atlas des patrimoines) » / « aucune donnée — Atlas injoignable (06/09/2026) » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : aucune autre ligne `data_sources` avec le même producteur, la même URL ou le même jeu (vérifié sur les 130 lignes : URL endpoint/documentation, `alias_de`, nom du jeu).

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- aucune table ni couche propre à compter.

## Verdict de la fiche

**SAINE**

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
