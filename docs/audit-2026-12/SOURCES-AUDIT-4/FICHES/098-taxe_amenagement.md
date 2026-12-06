# Fiche 98 — Taxe d'aménagement — taux communaux (délibérations)

**Statut** `connecte` · **slug réservoir** `taxe_amenagement` · **catégorie** fiscalite · **producteur déclaré** DGFiP (application DELTA) · **accès** REST/JSON (Opendatasoft)
URL documentation : https://data.economie.gouv.fr/explore/dataset/delta_deliberation_tam_17_01_23/  
URL endpoint : https://data.economie.gouv.fr/api/explore/v2.1/catalog/datasets/delta_deliberation_tam_17_01_23/records  
Note registre (`registre/tables.py`) : SOURCES-CORRECTION-1 lot 3 : note « a_faire — taux à saisir » PÉRIMÉE — la table taxe_amenagement_taux est remplie (24/24, jeu ouvert delta_deliberation_tam, `labuse ingest-taxe-amenagement`).
Nature registre : `propre` · tables déclarées : `taxe_amenagement_taux`, `taxe_amenagement_secteur` · couches (kind) : aucune

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | DGFiP DELTA — publication du 03/03/2026 | DGFiP DELTA — 24/24 communes en vigueur (08/09/2026) |
| horizon de la donnée (`source_horizon_at`) | 2026-03-03 | — |
| dernière ingestion (`last_sync_at`) | 2026-12-05 10:07:29 | — |
| mode de remplissage / cadence prévue chez nous | job_sur_clic / — (200 j) | job_sur_clic / — (200 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `taxe_amenagement_taux.delib_date` max = 2025-01-01<br>`taxe_amenagement_taux.maj_at` max = 2026-12-05 10:07:29.148193+04<br>`taxe_amenagement_secteur.delib_date` max = 2025-01-01<br>`taxe_amenagement_secteur.maj_at` max = 2026-12-05 10:07:29.148193+04 | `taxe_amenagement_taux.delib_date` max = 2025-01-01<br>`taxe_amenagement_taux.maj_at` max = 2026-09-25 00:57:25.261771+04<br>`taxe_amenagement_secteur.delib_date` max = 2025-01-01<br>`taxe_amenagement_secteur.maj_at` max = 2026-09-25 00:57:25.261771+04 |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : DELTA taxe d'aménagement — publication du 03/03/2026 (metas modified), traitement 09/03/2026  
Date/millésime publié : 2026-03-03 · Cadence du producteur : semestrielle selon la description (fin janvier et seconde quinzaine d'octobre), DCAT accrualPeriodicity « Annuelle », update_frequency null  
Preuve : https://data.economie.gouv.fr/api/explore/v2.1/catalog/datasets/delta_deliberation_tam_17_01_23  
Lu sur la page : Titre « Taxe d'aménagement-Elements de taxation votés par les collectivités à partir de 2022 », modified 2026-03-03T08:06, data_processed 2026-03-09T11:22, 1152960 enregistrements, publisher DGFIP, description : données publiées deux fois par an (fin janvier, 2e quinzaine d'octobre) — contradiction avec DCAT « Annuelle », aucune modification postérieure au 03/03/2026 visible (base locale identique)

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `temoin`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 1152960 », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `ok` ; injection « sur clic » (classe B : geste admin à la demande), aucune relance planifiée.

**Verdict fraîcheur — LOCAL : À JOUR (DELTA 03/03/2026 = dernière publication)**  
**Verdict fraîcheur — PROD : À JOUR (même publication, vérifiée 08/09/2026)**  
**Écart local ↔ prod** : millésime : local « DGFiP DELTA — publication du 03/03/2026 » ≠ prod « DGFiP DELTA — 24/24 communes en vigueur (08/09/2026) »; horizon : local « 2026-03-03 » ≠ prod « — »; last_sync : local « 2026-12-05 10:07:29.148193+04 » ≠ prod « — »; `taxe_amenagement_secteur` : 11636 lignes local / 10465 prod.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : `taxe_amenagement_taux` : aucun INSERT/COPY trouvé dans `src/labuse` ni `scripts` (table remplie hors code, ou par ORM/`CREATE TABLE AS`); `taxe_amenagement_secteur` : aucun INSERT/COPY trouvé dans `src/labuse` ni `scripts` (table remplie hors code, ou par ORM/`CREATE TABLE AS`).
URL/fichier appelé : https://data.economie.gouv.fr/api/explore/v2.1/catalog/datasets/delta_deliberation_tam_17_01_23/records. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `taxe_amenagement_taux` | 24 | 24 | maille commune (`insee`), pas de rattachement parcelle |
| `taxe_amenagement_secteur` | 11636 | 10465 | colonne `idu` (idu cadastral) |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=98) : **non déclarée au registre labuse.couverture**
- `taxe_amenagement_secteur` (clé : insee) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 189 | 183 | | Bras-Panon **0** | 0 | 0 |
  | Entre-Deux | 121 | 108 | | L'Étang-Salé **0** | 0 | 0 |
  | Petite-Île **0** | 0 | 0 | | La Plaine-des-Palmistes **0** | 0 | 0 |
  | Le Port | 1011 | 914 | | La Possession **0** | 0 | 0 |
  | Saint-André **0** | 0 | 0 | | Saint-Benoît **0** | 0 | 0 |
  | Saint-Denis **0** | 0 | 0 | | Saint-Joseph **0** | 0 | 0 |
  | Saint-Leu | 9398 | 8343 | | Saint-Louis **0** | 0 | 0 |
  | Saint-Paul | 649 | 649 | | Saint-Pierre **0** | 0 | 0 |
  | Saint-Philippe **0** | 0 | 0 | | Sainte-Marie **0** | 0 | 0 |
  | Sainte-Rose **0** | 0 | 0 | | Sainte-Suzanne **0** | 0 | 0 |
  | Salazie **0** | 0 | 0 | | Le Tampon **0** | 0 | 0 |
  | Les Trois-Bassins | 268 | 268 | | Cilaos **0** | 0 | 0 |
  Communes à 0 (18) : Bras-Panon, L'Étang-Salé, Petite-Île, La Plaine-des-Palmistes, La Possession, Saint-André, Saint-Benoît, Saint-Denis, Saint-Joseph, Saint-Louis, Saint-Pierre, Saint-Philippe, Sainte-Marie, Sainte-Rose, Sainte-Suzanne, Salazie, Le Tampon, Cilaos — aucune attente par commune déclarée pour cette couche dans FAMILLES : pour information, pas un défaut retenu.

- `taxe_amenagement_taux` (clé : insee) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 1 | 1 | | Bras-Panon | 1 | 1 |
  | Entre-Deux | 1 | 1 | | L'Étang-Salé | 1 | 1 |
  | Petite-Île | 1 | 1 | | La Plaine-des-Palmistes | 1 | 1 |
  | Le Port | 1 | 1 | | La Possession | 1 | 1 |
  | Saint-André | 1 | 1 | | Saint-Benoît | 1 | 1 |
  | Saint-Denis | 1 | 1 | | Saint-Joseph | 1 | 1 |
  | Saint-Leu | 1 | 1 | | Saint-Louis | 1 | 1 |
  | Saint-Paul | 1 | 1 | | Saint-Pierre | 1 | 1 |
  | Saint-Philippe | 1 | 1 | | Sainte-Marie | 1 | 1 |
  | Sainte-Rose | 1 | 1 | | Sainte-Suzanne | 1 | 1 |
  | Salazie | 1 | 1 | | Le Tampon | 1 | 1 |
  | Les Trois-Bassins | 1 | 1 | | Cilaos | 1 | 1 |


**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/api/app.py:6307` (taxe_amenagement_taux) |
| fiche commune | **OUI** | `src/labuse/api/fiche_commune.py:653` (taxe_amenagement_taux) |
| couches de la carte | NON | aucun lecteur trouvé |
| filtres | **OUI** | `src/labuse/filtres/sources.py:431` (taxe_amenagement_taux) ; `src/labuse/filtres/sources.py:432` (taxe_amenagement_taux) ; `src/labuse/filtres/sources.py:433` (taxe_amenagement_taux) |
| outils (menu Outils) | **OUI** (2 outil(s)) | api/modules.py (outils serveur) — `src/labuse/api/modules.py:2320` ; Taxe d'aménagement — `src/labuse/taxe_amenagement.py:51` |
| exports PDF/Excel | NON | aucun lecteur trouvé |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | NON | aucun lecteur trouvé |
| moteur de faisabilité | NON | aucun lecteur trouvé |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 3 donnée(s) déclarée(s) sur ce réservoir — `taxe_amenagement_eur` (Taxe d'aménagement) → robinets outil ; `taxe_amenagement_estimee_eur` (Taxe d'aménagement — taux communal (référence)) → robinets fiche ; `taxe_amenagement_communale_pct` (Taxe d'aménagement (part communale)) → robinets fiche.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : fiche_parcelle 1, fiche_commune 1, outil 5, filtre 1, copilote 2.

**Lue par** : 4 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « Taxe d'aménagement — taux communaux (délibérations) » / « DGFiP DELTA — 24/24 communes en vigueur (08/09/2026) » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : NON — vérifié : la TA (DELTA) n'est pas dans le REI (fiche 127).

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `taxe_amenagement_taux` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.
- `taxe_amenagement_secteur` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.

## Verdict de la fiche

**SAINE**

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
