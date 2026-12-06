# Fiche 21 — SIRENE

**Statut** `alias` · **slug réservoir** `sirene_recherche_entreprises` · **catégorie** economie · **producteur déclaré** INSEE / annuaire-entreprises · **accès** REST · **alias de** 86
URL documentation : https://recherche-entreprises.api.gouv.fr/docs  
URL endpoint : https://recherche-entreprises.api.gouv.fr/search  
Note registre (`registre/tables.py`) : API INSEE interrogée à la requête (aucune table)
Nature registre : `flux` · tables déclarées : aucune · couches (kind) : aucune

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | Sirene INSEE — état courant (non versionné) | Sirene INSEE — état courant (non versionné) |
| horizon de la donnée (`source_horizon_at`) | — | — |
| dernière ingestion (`last_sync_at`) | — | — |
| mode de remplissage / cadence prévue chez nous | en_direct / — (— j) | en_direct / — (— j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | aucune table datée | aucune table datée |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : Base Sirene « Mise à jour le 06/12/2026 » (annuaire-entreprises) - fichiers stock data.gouv du 01 décembre 2026  
Date/millésime publié : 2026-12-06 · Cadence du producteur : fréquence API non énoncée (màj affichée au jour) - fichiers stock data.gouv frequency = monthly  
Preuve : https://annuaire-entreprises.data.gouv.fr/donnees/sources  
Lu sur la page : Page sources : « Base Sirene des Entreprises - Mise à jour le 06/12/2026 - Source : INSEE », recherche-entreprises.api.gouv.fr/docs = ReDoc sans date lisible, data.gouv base-sirene : StockUniteLegale/StockEtablissement 01 décembre 2026, frequency monthly, last_update 2026-12-02

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `api`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 2026-12-02T14:43:58.449000+00:00 », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `ok` ; lecture en direct de l'API à la requête (pas de stock).

**Verdict fraîcheur — LOCAL : À JOUR (lecture en direct, alias de 86)**  
**Verdict fraîcheur — PROD : À JOUR**  
**Écart local ↔ prod** : aucun sur les colonnes `data_sources` comparées ni sur les comptes.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : aucune table ni couche déclarée (voir statut et note registre).
URL/fichier appelé : https://recherche-entreprises.api.gouv.fr/search. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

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

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « SIRENE » / « Sirene INSEE — état courant (non versionné) » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : OUI — alias déclaré de 86 ; fiche 45 (DINUM) sert aussi Sirene + RNE : 3 canaux pour la même personne morale (21 live, 86 stock, 45 live).

**C2. Doublon de branchement** : OUI — la personne morale propriétaire est confirmée par 21 (live), 86 (stock mensuel) et 45 (DINUM) : trois lecteurs, dénominations/états pouvant différer selon la date.

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- aucune table ni couche propre à compter.

## Verdict de la fiche

**SAINE**

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
