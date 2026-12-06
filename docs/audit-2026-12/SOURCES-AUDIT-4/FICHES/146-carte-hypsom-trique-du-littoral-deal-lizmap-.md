# Fiche 146 — Carte hypsométrique du littoral (DEAL Lizmap)

**Statut** `partenariat_requis` · **slug réservoir** `AUCUN (absent de circuit_etats.NOM_VERS_SLUG)` · **catégorie** risques · **producteur déclaré** DEAL Réunion (Lizmap — deal974.lizmap.com) · **accès** WMS (image seule)
URL documentation : https://deal974.lizmap.com/cartes/index.php/view/map?repository=02sprinr&project=04tsunami  
URL endpoint : https://deal974.lizmap.com/cartes/index.php/lizmap/service?repository=02sprinr&project=04tsunami  

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | — | — |
| horizon de la donnée (`source_horizon_at`) | — | — |
| dernière ingestion (`last_sync_at`) | — | — |
| mode de remplissage / cadence prévue chez nous | one_shot / — (— j) | one_shot / — (— j) |
| statut fraîcheur calculé (`fraicheur_statut`) | — | — |
| date réelle des données (max des colonnes date des tables alimentées) | aucune table datée | aucune table datée |

**Producteur, vérifié en ligne le 2026-12-06** (NON VÉRIFIÉ) : NON VÉRIFIÉ (service en ligne, aucune date publiée)  
Date/millésime publié : — · Cadence du producteur : —  
Preuve : https://deal974.lizmap.com/cartes/index.php/lizmap/service?repository=02sprinr&project=04tsunami&SERVICE=WMS&REQUEST=GetCapabilities  
Lu sur la page : Carte « Carte hypsométrique du littoral de La Réunion » accessible, WMS GetCapabilities répond (couches Bâtiment avec une hauteur supérieure à 3m, Courbes de niveau hypsométrique), aucune date ni résumé dans le projet, WFS renvoie des attributs BD TOPO (date_modification 2024-09-24 ou 2019-09-24 par objet, origine « Imagerie aérienne ») mais aucune date de publication du jeu

**Mécanisme de mise à jour** : aucune ligne `source_veille` (pas de sonde) ; ingestion ONE-SHOT à la main (`labuse ingest-…`), aucune relance planifiée.
→ **AUCUN MÉCANISME automatique** : ni job d'ingestion, ni sonde amont (au mieux un rappel).

**Verdict fraîcheur — LOCAL : SANS OBJET (aucune donnée stockée) (partenariat requis)**  
**Verdict fraîcheur — PROD : SANS OBJET (aucune donnée stockée)**  
**Écart local ↔ prod** : aucun sur les colonnes `data_sources` comparées ni sur les comptes.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : aucune table ni couche déclarée (voir statut et note registre).
URL/fichier appelé : https://deal974.lizmap.com/cartes/index.php/lizmap/service?repository=02sprinr&project=04tsunami. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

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

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « Carte hypsométrique du littoral (DEAL Lizmap) » / « — » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : aucune autre ligne `data_sources` avec le même producteur, la même URL ou le même jeu (vérifié sur les 130 lignes : URL endpoint/documentation, `alias_de`, nom du jeu).

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- aucune table ni couche propre à compter.

## Verdict de la fiche

**À CORRIGER**

- [propreté] nom absent de `circuit_etats.NOM_VERS_SLUG` : aucun slug réservoir, la source est invisible du registre (tables.py) et de la couverture

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
