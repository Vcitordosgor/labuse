# Fiche 101 — RPLS — répertoire des logements locatifs sociaux (SDES)

**Statut** `connecte` · **slug réservoir** `rpls_sdes` · **catégorie** logement · **producteur déclaré** SDES (répertoire des logements locatifs des bailleurs sociaux) · **accès** téléchargement/CSV
URL documentation : https://www.data.gouv.fr/datasets/repertoire-des-logements-locatifs-des-bailleurs-sociaux/  
URL endpoint : —  
Nature registre : `propre` · tables déclarées : `rpls_commune` · couches (kind) : aucune

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | RPLS — millésime 01/01/2025 (SDES) | RPLS — millésime 01/01/2025 (SDES) |
| horizon de la donnée (`source_horizon_at`) | — | — |
| dernière ingestion (`last_sync_at`) | — | — |
| mode de remplissage / cadence prévue chez nous | one_shot / — (365 j) | one_shot / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `rpls_commune.millesime` max = 2025-01<br>`rpls_commune.computed_at` max = 2026-09-14 00:43:28.340085+04 | `rpls_commune.millesime` max = 2025-01<br>`rpls_commune.computed_at` max = 2026-07-10 18:50:59.644799+04 |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : RPLS — jeu de remplacement SDES « Données détaillées au logement... (RPLS) » millésimes 01/01/2022 à 01/01/2025 (csv 20/01/2026), ancien jeu « n'est plus mis à jour »  
Date/millésime publié : 2026-01-20 · Cadence du producteur : annuelle (frequency annual, état du parc « au 1er janvier d'une année »)  
Preuve : https://www.data.gouv.fr/api/1/datasets/donnees-detaillees-au-logement-du-repertoire-des-logements-locatifs-des-bailleurs-sociaux-rpls/  
Lu sur la page : Ancien jeu (url_documentation) : « Ce jeu de données n'est plus mis à jour », « remplacé par ce jeu de données : Données détaillées au logement du répertoire des logements locatifs des bailleurs sociaux (RPLS) ». Nouveau jeu : temporal_coverage 2022-01-01→2025-01-01, csv « RPLS - Données détaillées aux 1ers janvier 2022, 2023, 2024 et 2025 » last_modified 2026-01-20T14:00, last_update 2026-11-27 (page html), frequency annual — millésime 01/01/2025 = base locale, aucun 01/01/2026 publié

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `api`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 2025-08-24T03:12:38+00:00 », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `ok` ; ingestion ONE-SHOT à la main (`labuse ingest-…`), aucune relance planifiée.

**Verdict fraîcheur — LOCAL : À JOUR (millésime 01/01/2025 = dernier RPLS publié, 20/01/2026)**  
**Verdict fraîcheur — PROD : À JOUR**  
**Écart local ↔ prod** : aucun sur les colonnes `data_sources` comparées ni sur les comptes.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : `rpls_commune` écrite par `scripts/ingest_rpls.py:90` (INSERT INTO).
URL/fichier appelé : —. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `rpls_commune` | 24 | 24 | maille commune (`insee`), pas de rattachement parcelle |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=101) : **non déclarée au registre labuse.couverture**
- `rpls_commune` (clé : commune) — lignes par commune, local / prod :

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
| fiche parcelle | **OUI** | `src/labuse/api/app.py:5649` (rpls_commune) ; `src/labuse/api/app.py:5660` (rpls_commune) ; `src/labuse/api/app.py:5674` (rpls_commune) … (+1) |
| fiche commune | **OUI** | `src/labuse/api/fiche_commune.py:605` (rpls_commune) ; `src/labuse/api/fiche_commune.py:612` (rpls_commune) ; `src/labuse/api/fiche_commune.py:616` (rpls_commune) |
| couches de la carte | NON | aucun lecteur trouvé |
| filtres | NON | aucun lecteur trouvé |
| outils (menu Outils) | NON | aucun lecteur trouvé |
| exports PDF/Excel | **OUI** | `src/labuse/flash/data.py:99` (rpls_commune) ; `src/labuse/api/pdf_premium.py:934` (rpls_commune) |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | NON | aucun lecteur trouvé |
| moteur de faisabilité | NON | aucun lecteur trouvé |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 1 donnée(s) déclarée(s) sur ce réservoir — `parc_social_rpls_logements` (Parc social (logements RPLS)) → robinets fiche.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : fiche_parcelle 1, fiche_commune 1, outil 1.

**Lue par** : 3 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « RPLS — répertoire des logements locatifs sociaux (SDES) » / « RPLS — millésime 01/01/2025 (SDES) » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : aucune autre ligne `data_sources` avec le même producteur, la même URL ou le même jeu (vérifié sur les 130 lignes : URL endpoint/documentation, `alias_de`, nom du jeu).

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `rpls_commune` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.

## Verdict de la fiche

**SAINE**

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
