# Fiche 128 — ACV / PVD / ORT (DGALN — liste des communes)

**Statut** `connecte` · **slug réservoir** `anct_ort` · **catégorie** dispositifs · **producteur déclaré** DGALN / ANCT (table grist data.gouv) · **accès** téléchargement/CSV
URL documentation : https://www.data.gouv.fr/datasets/liste-des-communes-couvertes-par-des-operations-de-revitalisation-de-territoire  
URL endpoint : https://grist.numerique.gouv.fr/o/dgaln/api/docs/j4i9oKD3jzFtgEUuM9sXnL/download/csv?tableId=BDD  
Nature registre : `propre` · tables déclarées : `commune_ort` · couches (kind) : aucune

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | table DGALN vivante — 19 communes 974, 13 ORT signées | table DGALN vivante — 19 communes 974, 13 ORT signées |
| horizon de la donnée (`source_horizon_at`) | — | — |
| dernière ingestion (`last_sync_at`) | — | — |
| mode de remplissage / cadence prévue chez nous | job_sur_clic / — (365 j) | job_sur_clic / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `commune_ort.date_signature` max = 2022-04-25<br>`commune_ort.millesime` max = table DGALN vivante (grist) — lecture 07/09/2026<br>`commune_ort.maj_at` max = 2026-09-07 10:57:21.240717+04 | `commune_ort.date_signature` max = 2022-04-25<br>`commune_ort.millesime` max = table DGALN vivante (grist) — lecture 07/09/2026<br>`commune_ort.maj_at` max = 2026-09-07 10:57:21.240717+04 |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : table Grist DGALN vivante : data.gouv frequency « continuous », last_update 2026-12-05T23:28:39Z (ressource XLSX Grist), CSV Grist « Dernière actualisation » la plus récente 04-12-2026 11:38  
Date/millésime publié : 2026-12-05 · Cadence du producteur : continue (frequency « continuous », actualisations quotidiennes par les DDT)  
Preuve : https://www.data.gouv.fr/api/1/datasets/liste-des-communes-couvertes-par-des-operations-de-revitalisation-de-territoire/ + https://grist.numerique.gouv.fr/o/dgaln/api/docs/j4i9oKD3jzFtgEUuM9sXnL/download/csv?tableId=BDD  
Lu sur la page : data.gouv : frequency continuous, last_update 2026-12-05T23:28:39Z, ressource CSV Grist last_modified 2026-10-28 , CSV Grist (26 colonnes) lu partiellement : « Dernière actualisation » 04-12-2026 11:38 (Grand Chambéry), date de signature la plus récente 2026-03-10 , lignes 974 hors de la portion lue (fichier 749 k caractères)

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `api`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 2026-12-05T23:28:39.423000+00:00 », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `ok` ; injection « sur clic » (classe B : geste admin à la demande), aucune relance planifiée.

**Verdict fraîcheur — LOCAL : INVÉRIFIABLE — table DGALN « vivante » (continuous), last_sync vide : la date de notre chargement n'est pas enregistrée**  
**Verdict fraîcheur — PROD : INVÉRIFIABLE**  
**Écart local ↔ prod** : aucun sur les colonnes `data_sources` comparées ni sur les comptes.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : `commune_ort` : aucun INSERT/COPY trouvé dans `src/labuse` ni `scripts` (table remplie hors code, ou par ORM/`CREATE TABLE AS`).
URL/fichier appelé : https://grist.numerique.gouv.fr/o/dgaln/api/docs/j4i9oKD3jzFtgEUuM9sXnL/download/csv?tableId=BDD. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `commune_ort` | 19 | 19 | maille commune (`insee`), pas de rattachement parcelle |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=128) : **non déclarée au registre labuse.couverture**
- `commune_ort` (clé : commune) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 1 | 1 | | Bras-Panon | 1 | 1 |
  | Entre-Deux | 1 | 1 | | L'Étang-Salé | 1 | 1 |
  | Petite-Île | 1 | 1 | | La Plaine-des-Palmistes | 1 | 1 |
  | Le Port | 1 | 1 | | La Possession | 1 | 1 |
  | Saint-André | 1 | 1 | | Saint-Benoît | 1 | 1 |
  | Saint-Denis **0** | 0 | 0 | | Saint-Joseph | 1 | 1 |
  | Saint-Leu | 1 | 1 | | Saint-Louis **0** | 0 | 0 |
  | Saint-Paul | 1 | 1 | | Saint-Pierre | 1 | 1 |
  | Saint-Philippe | 1 | 1 | | Sainte-Marie **0** | 0 | 0 |
  | Sainte-Rose | 1 | 1 | | Sainte-Suzanne **0** | 0 | 0 |
  | Salazie | 1 | 1 | | Le Tampon **0** | 0 | 0 |
  | Les Trois-Bassins | 1 | 1 | | Cilaos | 1 | 1 |
  Communes à 0 (5) : Saint-Denis, Saint-Louis, Sainte-Marie, Sainte-Suzanne, Le Tampon — aucune attente par commune déclarée pour cette couche dans FAMILLES : pour information, pas un défaut retenu.


**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/api/app.py:6482` (commune_ort) ; `src/labuse/api/app.py:6491` (commune_ort) |
| fiche commune | NON | aucun lecteur trouvé |
| couches de la carte | NON | aucun lecteur trouvé |
| filtres | **OUI** | `src/labuse/filtres/sources.py:847` (commune_ort) ; `src/labuse/filtres/sources.py:987` (commune_ort) |
| outils (menu Outils) | NON | aucun lecteur trouvé |
| exports PDF/Excel | NON | aucun lecteur trouvé |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | NON | aucun lecteur trouvé |
| moteur de faisabilité | NON | aucun lecteur trouvé |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 1 donnée(s) déclarée(s) sur ce réservoir — `ort_statut` (ACV / PVD / ORT) → robinets fiche.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : fiche_parcelle 1, fiche_commune 1, outil 1, filtre 1, export 1.

**Lue par** : 2 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « ACV / PVD / ORT (DGALN — liste des communes) » / « table DGALN vivante — 19 communes 974, 13 ORT signées » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : PARTIEL — fiche 138 (périmètres ORT infra-communaux, chantier) : même table DGALN à la commune.

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `commune_ort` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.

## Verdict de la fiche

**À CORRIGER**

- [propreté] last_sync_at vide : impossible de dater le chargement

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
