# Fiche 13 — DEAL Réunion (WMS/WFS)

**Statut** `hub` · **slug réservoir** `deal_wms_wfs` · **catégorie** hub · **producteur déclaré** DEAL Réunion · **accès** WMS/WFS
URL documentation : https://www.reunion.developpement-durable.gouv.fr  
URL endpoint : —  
Note registre (`registre/tables.py`) : canal servi par proxys — les tables sont portées par qpv_2024/npnru
Nature registre : `propre` · tables déclarées : aucune · couches (kind) : aucune

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | NPNRU — QP génération 2024 (DEAL/ANCT) | NPNRU — QP génération 2024 (DEAL/ANCT) |
| horizon de la donnée (`source_horizon_at`) | — | — |
| dernière ingestion (`last_sync_at`) | — | — |
| mode de remplissage / cadence prévue chez nous | one_shot / — (365 j) | one_shot / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | aucune table datée | aucune table datée |

**Producteur, vérifié en ligne le 2026-12-06** (NON VÉRIFIÉ) : NON VÉRIFIÉ : site DEAL Réunion renvoie HTTP 403 à l'outil (page d'accueil et spip.php?page=sommaire), aucune URL WMS/WFS ni date lisible  
Date/millésime publié : NON VÉRIFIÉ · Cadence du producteur : NON VÉRIFIÉ  
Preuve : https://www.reunion.developpement-durable.gouv.fr (403) + https://www.reunion.developpement-durable.gouv.fr/spip.php?page=sommaire (403)  
Lu sur la page : HTTP 403 Forbidden sur les deux URL aujourd'hui , aucune url_endpoint fournie , la recherche web ne retourne que des rapports d'activité PDF (« 1 500 jeux de données géographiques administrés », outil CARMEN) sans page datée de service WMS/WFS , le millésime QP 2024 (DEAL/ANCT) n'a pas pu être vérifié chez le producteur (recherche data.gouv ANCT sans résultat national)

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `api`, actif=t) — prod : dernier passage —, vu « — », statut `—` ; local : dernier passage 2026-10-21 00:07, statut `injoignable` ; ingestion ONE-SHOT à la main (`labuse ingest-…`), aucune relance planifiée.

**Verdict fraîcheur — LOCAL : SANS OBJET (aucune donnée stockée) — hub ; pourtant porte un millésime « NPNRU — QP génération 2024 » qui appartient à la source 40**  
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

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « DEAL Réunion (WMS/WFS) » / « NPNRU — QP génération 2024 (DEAL/ANCT) » (prod) — FAUSSE : un hub (aucune donnée propre) affiche le millésime d'une autre source (NPNRU).

## C. Doublons

**C1. Doublon de source** : PARTIEL — hub DEAL : 30, 111, 112, 113, 117, 145, 146 lisent le même serveur Lizmap/Carmen DEAL.

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- aucune table ni couche propre à compter.

## Verdict de la fiche

**À CORRIGER**

- [propreté] millésime NPNRU posé sur le hub DEAL (statut hub, mode one_shot) : étiquette incohérente, local et prod

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
