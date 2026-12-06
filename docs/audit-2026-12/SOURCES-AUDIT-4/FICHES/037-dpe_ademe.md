# Fiche 37 — DPE ADEME (logements existants)

**Statut** `connecte` · **slug réservoir** `dpe_ademe` · **catégorie** energie · **producteur déclaré** ADEME · **accès** REST
URL documentation : https://data.ademe.fr/datasets/dpe03existant  
URL endpoint : https://data.ademe.fr/data-fair/api/v1/datasets/dpe03existant/lines  
Nature registre : `propre` · tables déclarées : `dpe_records` · couches (kind) : aucune

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | — | DPE existants ADEME · dernier diagnostic au 17/11/2026 |
| horizon de la donnée (`source_horizon_at`) | 2026-07-03 | 2026-11-17 |
| dernière ingestion (`last_sync_at`) | 2026-10-14 23:14:59 | 2026-11-26 22:25:35 |
| mode de remplissage / cadence prévue chez nous | cron_mensuel / hebdomadaire (9 j) | cron_mensuel / hebdomadaire (9 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | a_jour | a_jour |
| date réelle des données (max des colonnes date des tables alimentées) | `dpe_records.date_etablissement` max = 2026-09-02<br>`dpe_records.ingested_at` max = 2026-09-19 02:48:47.875458+04 | `dpe_records.date_etablissement` max = 2026-11-17<br>`dpe_records.ingested_at` max = 2026-11-26 22:21:26.912006+04 |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : DPE Logements existants (depuis juillet 2021), 16 140 637 lignes, dataUpdatedAt 2026-12-02  
Date/millésime publié : 2026-12-02 · Cadence du producteur : hebdomadaire (frequency=weekly)  
Preuve : https://data.ademe.fr/data-fair/api/v1/datasets/dpe03existant  
Lu sur la page : Métadonnées data-fair : dataUpdatedAt 2026-12-02T20:12:16Z, finalizedAt 2026-12-02T20:20:09Z, updatedAt 2026-10-29, frequency weekly, base complète PostgreSQL mise à jour chaque semaine

**Mécanisme de mise à jour** : job du registre `ingest-dpe` (`src/labuse/jobs.py`) — prod : dernier succès 2026-11-12 04:04, dernier échec — (2 ok / 0 échecs dans `job_runs`) ; local : jamais exécuté (`job_runs` vide pour ce job) ; sentinelle `source_veille` (méthode `api`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 2026-12-02T20:12:16.541Z », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `ok`.

**Verdict fraîcheur — LOCAL : EN RETARD (5 mois : horizon 03/07/2026, last_sync 14/10/2026 ; cadence déclarée hebdomadaire/9 j)**  
**Verdict fraîcheur — PROD : EN RETARD (2 semaines : dernier diagnostic 17/11/2026, last_sync 26/11/2026 (10 j > 9 j déclarés) ; ADEME republié le 02/12/2026 ; le job `ingest-dpe` est mensuel (le 12) alors que la cadence déclarée est hebdomadaire)**  
**Écart local ↔ prod** : millésime : local « — » ≠ prod « DPE existants ADEME · dernier diagnostic au 17/11/2026 »; horizon : local « 2026-07-03 » ≠ prod « 2026-11-17 »; last_sync : local « 2026-10-14 23:14:59.584+04 » ≠ prod « 2026-11-26 22:25:35.832741+04 »; `dpe_records` : 1123 lignes local / 1126 prod.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : `dpe_records` écrite par `src/labuse/ingestion/dpe.py:140` (INSERT INTO).
URL/fichier appelé : https://data.ademe.fr/data-fair/api/v1/datasets/dpe03existant/lines. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `dpe_records` | 1123 | 1126 | colonne `parcelle_idu` (idu cadastral) |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=37) : **non déclarée au registre labuse.couverture**
- `dpe_records` (clé : code_insee) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons *faible* | 2 | 2 | | Bras-Panon **0** | 0 | 0 |
  | Entre-Deux **0** | 0 | 0 | | L'Étang-Salé *faible* | 2 | 2 |
  | Petite-Île | 9 | 9 | | La Plaine-des-Palmistes | 2 | 2 |
  | Le Port | 50 | 51 | | La Possession | 31 | 31 |
  | Saint-André | 312 | 312 | | Saint-Benoît | 18 | 18 |
  | Saint-Denis | 60 | 62 | | Saint-Joseph | 19 | 19 |
  | Saint-Leu | 20 | 20 | | Saint-Louis | 88 | 88 |
  | Saint-Paul | 219 | 218 | | Saint-Pierre | 110 | 111 |
  | Saint-Philippe | 7 | 7 | | Sainte-Marie | 13 | 13 |
  | Sainte-Rose *faible* | 1 | 1 | | Sainte-Suzanne | 58 | 58 |
  | Salazie **0** | 0 | 0 | | Le Tampon | 54 | 54 |
  | Les Trois-Bassins | 48 | 48 | | Cilaos **0** | 0 | 0 |
  Communes à 0 (4) : Bras-Panon, Entre-Deux, Salazie, Cilaos — aucune attente par commune déclarée pour cette couche dans FAMILLES : pour information, pas un défaut retenu.


**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/api/app.py:6456` (dpe_records) ; `src/labuse/api/app.py:6465` (dpe_records) ; `src/labuse/api/app.py:9887` (dpe_records) |
| fiche commune | NON | aucun lecteur trouvé |
| couches de la carte | NON | aucun lecteur trouvé |
| filtres | **OUI** | `src/labuse/filtres/sources.py:180` (dpe_records) ; `src/labuse/filtres/echantillons/dpe.json:4` (dpe_records) |
| outils (menu Outils) | NON | aucun lecteur trouvé |
| exports PDF/Excel | NON | aucun lecteur trouvé |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | **OUI** | `src/labuse/cascade/layers/etage2.py:96` (dpe_records) ; `src/labuse/scoring/score_v.py:190` (dpe_records) |
| moteur de faisabilité | **OUI** | `src/labuse/faisabilite/filtre_bati.py:81` (dpe_records) ; `src/labuse/faisabilite/marche_commune.py:311` (dpe_records) |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 1 donnée(s) déclarée(s) sur ce réservoir — `dpe_connu` (DPE connu (étiquette, année)) → robinets fiche.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : fiche_parcelle 1, filtre 1.

**Lue par** : 4 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « DPE ADEME (logements existants) » / « DPE existants ADEME · dernier diagnostic au 17/11/2026 » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : aucune autre ligne `data_sources` avec le même producteur, la même URL ou le même jeu (vérifié sur les 130 lignes : URL endpoint/documentation, `alias_de`, nom du jeu).

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `dpe_records` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.

## Verdict de la fiche

**À CORRIGER**

- [retard] incohérence cadence déclarée (hebdo, 9 j) vs job mensuel (le 12) : la prod est structurellement en retard de 2 à 4 semaines sur l'ADEME

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
