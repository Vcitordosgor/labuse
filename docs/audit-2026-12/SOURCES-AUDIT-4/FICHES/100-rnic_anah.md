# Fiche 100 — RNIC — registre national des copropriétés (Anah)

**Statut** `connecte` · **slug réservoir** `rnic_anah` · **catégorie** logement · **producteur déclaré** Anah (registre national d'immatriculation des copropriétés) · **accès** téléchargement/CSV
URL documentation : https://www.data.gouv.fr/fr/datasets/registre-national-dimmatriculation-des-coproprietes/  
URL endpoint : —  
Nature registre : `propre` · tables déclarées : `rnic_coproprietes` · couches (kind) : aucune

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | RNIC (ANAH) — registre des copropriétés (extraction annuelle) | Extraction Anah du 26/11/2026 · 2 358 copropriétés |
| horizon de la donnée (`source_horizon_at`) | — | 2026-11-26 |
| dernière ingestion (`last_sync_at`) | 2026-10-11 00:34:29 | 2026-11-26 22:30:41 |
| mode de remplissage / cadence prévue chez nous | one_shot / — (365 j) | one_shot / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `rnic_coproprietes.ingested_at` max = 2026-10-11 00:33:06.947973+04 | `rnic_coproprietes.ingested_at` max = 2026-11-26 22:30:41.428168+04 |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : RNIC — « RNIC - Actualisation quotidienne » last_modified 2026-12-05, dernier fichier trimestriel figé « Fichier T3 2025.csv » (05/01/2026)  
Date/millésime publié : 2026-12-05 · Cadence du producteur : quotidienne depuis avril 2026 (frequency daily), auparavant trimestrielle (fichiers T1-T4)  
Preuve : https://www.data.gouv.fr/api/1/datasets/registre-national-dimmatriculation-des-coproprietes/  
Lu sur la page : frequency daily, description « Depuis avril 2026, les données sont désormais mises à jour automatiquement chaque jour », ressource « RNIC - Actualisation quotidienne » last_modified 2026-12-05T07:06, « Fichier T3 2025.csv » 2026-01-05, temporal_coverage 2022-07-22→2028-07-21 — la mention locale « extraction annuelle » ne correspond plus à la cadence producteur

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `api`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 2026-12-05T07:06:06.874000+00:00 », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `ok` ; ingestion ONE-SHOT à la main (`labuse ingest-…`), aucune relance planifiée.

**Verdict fraîcheur — LOCAL : À JOUR (cadence prévue 365 j) — extraction du 11/10/2026, producteur devenu QUOTIDIEN (avril 2026)**  
**Verdict fraîcheur — PROD : À JOUR (cadence prévue) — extraction 26/11/2026**  
**Écart local ↔ prod** : millésime : local « RNIC (ANAH) — registre des copropriétés (extraction annuelle » ≠ prod « Extraction Anah du 26/11/2026 · 2 358 copropriétés »; horizon : local « — » ≠ prod « 2026-11-26 »; last_sync : local « 2026-10-11 00:34:29.91152+04 » ≠ prod « 2026-11-26 22:30:41.428168+04 »; `rnic_coproprietes` : 2220 lignes local / 2358 prod.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : `rnic_coproprietes` : aucun INSERT/COPY trouvé dans `src/labuse` ni `scripts` (table remplie hors code, ou par ORM/`CREATE TABLE AS`).
URL/fichier appelé : —. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `rnic_coproprietes` | 2220 | 2358 | colonne `parcelle_idu` (idu cadastral) |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=100) : **non déclarée au registre labuse.couverture**
- `rnic_coproprietes` (clé : commune) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 36 | 42 | | Bras-Panon | 14 | 14 |
  | Entre-Deux | 6 | 6 | | L'Étang-Salé | 33 | 38 |
  | Petite-Île | 9 | 13 | | La Plaine-des-Palmistes *faible* | 3 | 3 |
  | Le Port | 54 | 58 | | La Possession | 114 | 119 |
  | Saint-André | 39 | 41 | | Saint-Benoît | 20 | 22 |
  | Saint-Denis | 849 | 878 | | Saint-Joseph | 28 | 30 |
  | Saint-Leu | 110 | 118 | | Saint-Louis | 42 | 47 |
  | Saint-Paul | 312 | 324 | | Saint-Pierre | 227 | 250 |
  | Saint-Philippe *faible* | 2 | 3 | | Sainte-Marie | 57 | 59 |
  | Sainte-Rose **0** | 0 | 0 | | Sainte-Suzanne | 13 | 14 |
  | Salazie *faible* | 1 | 1 | | Le Tampon | 121 | 134 |
  | Les Trois-Bassins | 9 | 9 | | Cilaos **0** | 0 | 0 |
  Lignes hors des 24 communes (clé vide ou non reconnue) : local 121 / prod 135.
  Communes à 0 (2) : Sainte-Rose, Cilaos — aucune attente par commune déclarée pour cette couche dans FAMILLES : pour information, pas un défaut retenu.


**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/api/servitudes.py:155` (rnic_coproprietes) ; `src/labuse/api/app.py:5628` (rnic_coproprietes) |
| fiche commune | NON | aucun lecteur trouvé |
| couches de la carte | NON | aucun lecteur trouvé |
| filtres | NON | aucun lecteur trouvé |
| outils (menu Outils) | **OUI** (1 outil(s)) | Marché (service DVF) — `src/labuse/marche_service.py:159` |
| exports PDF/Excel | NON | aucun lecteur trouvé |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | **OUI** | `src/labuse/pige/estimer3.py:334` (rnic_coproprietes) |
| scoring | **OUI** | `src/labuse/scoring/p_model/ext_sql.py:35` (rnic_coproprietes) ; `src/labuse/scoring/p_model/ext_sql.py:38` (rnic_coproprietes) ; `src/labuse/scoring/p_model/ext_sql.py:40` (rnic_coproprietes) |
| moteur de faisabilité | NON | aucun lecteur trouvé |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 1 donnée(s) déclarée(s) sur ce réservoir — `coproprietes_liste` (Copropriétés (RNIC)) → robinets fiche.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : fiche_parcelle 1, copilote 1.

**Lue par** : 4 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « RNIC — registre national des copropriétés (Anah) » / « Extraction Anah du 26/11/2026 · 2 358 copropriétés » (prod) — « extraction annuelle » (local) : le producteur publie désormais chaque jour — libellé périmé.

## C. Doublons

**C1. Doublon de source** : aucune autre ligne `data_sources` avec le même producteur, la même URL ou le même jeu (vérifié sur les 130 lignes : URL endpoint/documentation, `alias_de`, nom du jeu).

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `rnic_coproprietes` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0** ; rattachement communal incohérent avec la géométrie (commune/geom) : local **0** / prod **0**.

## Verdict de la fiche

**SAINE**

**À trancher par Vic** : RNIC quotidien depuis avril 2026 : garder une cadence annuelle (365 j) ?

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
