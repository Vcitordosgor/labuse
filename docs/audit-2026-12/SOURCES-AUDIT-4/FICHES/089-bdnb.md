# Fiche 89 — BDNB

**Statut** `retiree` · **slug réservoir** `bdnb` · **catégorie** proprietaire · **producteur déclaré** CSTB · **accès** import · **retirée le** 2026-09-07 (ne couvre pas le 974 au millésime courant (2026-02-a métropole seule — 0 ligne 974 sur 22,3 M vérifiées, SCORING-3 L3) ; veille sentinelle + CRON re-sonde CONSERVÉS pour le prochain millésime)
URL documentation : https://www.data.gouv.fr/datasets/base-de-donnees-nationale-des-batiments  
URL endpoint : https://www.data.gouv.fr/api/1/datasets/base-de-donnees-nationale-des-batiments/  
Note registre (`registre/tables.py`) : amont métropole seule — 974 absent (constat mesuré)
Nature registre : `propre` · tables déclarées : aucune · couches (kind) : aucune

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | 2026-02-a (métropole seule — 974 absent) | 2026-02-a (métropole seule — 974 absent) |
| horizon de la donnée (`source_horizon_at`) | — | — |
| dernière ingestion (`last_sync_at`) | — | — |
| mode de remplissage / cadence prévue chez nous | absente / trimestrielle (100 j) | absente / trimestrielle (100 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | — | — |
| date réelle des données (max des colonnes date des tables alimentées) | aucune table datée | aucune table datée |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : BDNB millésime 2026-02.b (format v0.7.12)  
Date/millésime publié : 2026-10-07 · Cadence du producteur : semestrielle (frequency semiannual)  
Preuve : https://www.data.gouv.fr/api/1/datasets/base-de-donnees-nationale-des-batiments/  
Lu sur la page : Description « millesime 2026-02.b (format v0.7.12) » daté 07 octobre 2026 (précédent « 2026-02.a (format v0.7.11) » du 25 mai 2026), exports france csv/gpkg/pgdump last_modified 2026-10-05, spatial country-subset:fr:metro, aucune mention 974/DROM — base locale 2026-02-a en retard d'une sous-version

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `api`, actif=f) — prod : dernier passage 2026-11-02 07:00, vu « 2026-10-05T11:03:24+00:00 », statut `ok` (amont 2026-10-05T11:03:24+00:00 postérieur au servi 2026-02-a (métropole seule — 974 absent)) ; local : dernier passage 2026-10-21 00:07, statut `nouvelle_version` ; aucune donnée (chantier / hub / retirée).

**Verdict fraîcheur — LOCAL : SANS OBJET (aucune donnée stockée) (retirée 07/09/2026 : 974 absent du 2026-02-a)**  
**Verdict fraîcheur — PROD : SANS OBJET (aucune donnée stockée)**  
**Écart local ↔ prod** : aucun sur les colonnes `data_sources` comparées ni sur les comptes.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : aucune table ni couche déclarée (voir statut et note registre).
URL/fichier appelé : https://www.data.gouv.fr/api/1/datasets/base-de-donnees-nationale-des-batiments/. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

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

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « BDNB » / « 2026-02-a (métropole seule — 974 absent) » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : aucune autre ligne `data_sources` avec le même producteur, la même URL ou le même jeu (vérifié sur les 130 lignes : URL endpoint/documentation, `alias_de`, nom du jeu).

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- aucune table ni couche propre à compter.

## Verdict de la fiche

**SAINE**

**À trancher par Vic** : BDNB 2026-02.b (07/10/2026) signalé par la sentinelle : le 974 y est-il couvert ? (non vérifié : export France 39 Go)

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
