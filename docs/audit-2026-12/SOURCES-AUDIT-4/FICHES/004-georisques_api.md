# Fiche 4 — Géorisques

**Statut** `connecte` · **slug réservoir** `georisques_api` · **catégorie** risques · **producteur déclaré** BRGM / MTE · **accès** REST
URL documentation : https://www.georisques.gouv.fr/doc-api  
URL endpoint : https://www.georisques.gouv.fr/api/v1  
Note registre (`registre/tables.py`) : hub parent Géorisques (source 4, catch-all) — aucune couche servie ne lui est propre : l'aléa zoné vient de DEAL (deal_ppr), les cavités/ICPE/SIS/CASIAS/MVT de leurs réservoirs Géorisques dédiés.
Nature registre : `hub` · tables déclarées : `spatial_layers` · couches (kind) : aucune

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | — | — |
| horizon de la donnée (`source_horizon_at`) | — | — |
| dernière ingestion (`last_sync_at`) | 2026-12-05 09:58:49 | 2026-11-07 22:23:44 |
| mode de remplissage / cadence prévue chez nous | one_shot / — (365 j) | one_shot / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | aucune table datée | aucune table datée |

**Producteur, vérifié en ligne le 2026-12-06** (NON VÉRIFIÉ) : NON VÉRIFIÉ (doc-api injoignable), API v1 répond (gaspar/azi 97415 response_code 200) mais sans version ni date publiée, fiche data.gouv du dataservice metadata_modified_at 2025-06-19  
Date/millésime publié : NON VÉRIFIÉ · Cadence du producteur : NON VÉRIFIÉ (aucune fréquence publiée lisible aujourd'hui)  
Preuve : https://www.georisques.gouv.fr/doc-api (ECONNRESET x3, 406) + https://www.georisques.gouv.fr/api/v1/gaspar/azi?code_insee=97415 + https://www.data.gouv.fr/api/1/dataservices/api-georisques/  
Lu sur la page : Page doc-api injoignable aujourd'hui (read ECONNRESET à 4 reprises, HTTP 406 avec slash final), /api/v1 renvoie 404, l'endpoint gaspar/azi répond 200 avec 1 résultat (AZI Planèzes Ouest 23/03/2004) mais ne porte aucune date de version des données , data.gouv : base_api_url https://georisques.gouv.fr/api/v1/ metadata_modified_at 2025-06-19

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `api`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 2026-11-02T08:26:44+00:00 », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `ok` ; ingestion ONE-SHOT à la main (`labuse ingest-…`), aucune relance planifiée.

**Verdict fraîcheur — LOCAL : INVÉRIFIABLE (le producteur ne publie ni version ni date ; API répond)**  
**Verdict fraîcheur — PROD : INVÉRIFIABLE**  
**Écart local ↔ prod** : last_sync : local « 2026-12-05 09:58:49.455429+04 » ≠ prod « 2026-11-07 22:23:44.803645+04 ».

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : aucune table ni couche déclarée (voir statut et note registre).
URL/fichier appelé : https://www.georisques.gouv.fr/api/v1. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|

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

Registre des données : 1 donnée(s) déclarée(s) sur ce réservoir — `catnat_arretes` (Arrêtés CatNat (commune)) → robinets fiche.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : fiche_parcelle 1, filtre 1, couche_carte 2, copilote 1.

**Lue par** : 0 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « Géorisques » / « — » (prod) — millésime VIDE sur la page Sources & fraîcheur : le client ne voit aucune date (propreté).

## C. Doublons

**C1. Doublon de source** : PARTIEL — fiches 33, 34, 36, 97, 114 lisent la même API Géorisques v1 (cavités, ICPE, mvt, CatNat, AZI/TRI) ; 32/115/116 le canal /ssp.

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- aucune table ni couche propre à compter.

## Verdict de la fiche

**À CORRIGER**

- [propreté] millésime vide local et prod ; horizon vide

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
