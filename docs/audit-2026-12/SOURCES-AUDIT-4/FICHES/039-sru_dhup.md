# Fiche 39 — Inventaire SRU (DHUP)

**Statut** `connecte` · **slug réservoir** `sru_dhup` · **catégorie** logement · **producteur déclaré** Ministère Transition écologique — DHUP · **accès** fichier
URL documentation : https://www.data.gouv.fr/datasets/communes-et-inventaire-sru  
URL endpoint : https://static.data.gouv.fr/resources/communes-et-inventaire-sru/20251219-143258/donnees-sru-data-gouv-2025-v2.csv  
Nature registre : `propre` · tables déclarées : `commune_contexte_sru` · couches (kind) : aucune

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | — | DHUP 2026 — inventaire LLS 01/01/2025 ; périmètre 01/01/2026 |
| horizon de la donnée (`source_horizon_at`) | — | 2025-01-01 |
| dernière ingestion (`last_sync_at`) | 2026-07-08 01:36:06 | 2026-11-26 22:47:42 |
| mode de remplissage / cadence prévue chez nous | one_shot / — (365 j) | one_shot / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `commune_contexte_sru.millesime` max = inventaire LLS 01/01/2025 · périmètre 01/01/2026 · cibles 2026-2028 · prélèvement 2026<br>`commune_contexte_sru.importe_le` max = 2026-11-30 13:54:12.626157+04 | `commune_contexte_sru.millesime` max = inventaire LLS 01/01/2025 · périmètre 01/01/2026 · prélèvement 2026<br>`commune_contexte_sru.importe_le` max = 2026-11-26 22:26:30.608717+04 |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : donnees-sru-data-gouv-2026.csv (ressource 20260811), remplace 2025-v2 présent en base locale  
Date/millésime publié : 2026-08-11 · Cadence du producteur : annuelle (frequency=annual)  
Preuve : https://www.data.gouv.fr/api/1/datasets/communes-et-inventaire-sru/  
Lu sur la page : Dataset last_modified 2026-08-11T12:37:53Z avec fichiers donnees-sru-data-gouv-2026 (csv/xlsx/ods) et descriptif 2026, le fichier 2025-v2 (2025-12-19) utilisé localement est désormais l'avant-dernier millésime

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `api`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 2026-08-11T12:37:53.751000+00:00 », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `ok` ; ingestion ONE-SHOT à la main (`labuse ingest-…`), aucune relance planifiée.

**Verdict fraîcheur — LOCAL : EN RETARD (1 millésime : local = CSV 2025-v2 du 18/12/2025 (sync 08/07/2026), la DHUP a publié le 2026 le 11/08/2026)**  
**Verdict fraîcheur — PROD : À JOUR (DHUP 2026, sync 26/11/2026)**  
**Écart local ↔ prod** : millésime : local « — » ≠ prod « DHUP 2026 — inventaire LLS 01/01/2025 ; périmètre 01/01/2026 »; horizon : local « — » ≠ prod « 2025-01-01 »; last_sync : local « 2026-07-08 01:36:06.717909+04 » ≠ prod « 2026-11-26 22:47:42.062228+04 ».

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : `commune_contexte_sru` écrite par `scripts/correction2_ecritures.py:89` (INSERT INTO), `scripts/ingest_sru.py:146` (INSERT INTO).
URL/fichier appelé : https://static.data.gouv.fr/resources/communes-et-inventaire-sru/20251219-143258/donnees-sru-data-gouv-2025-v2.csv. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `commune_contexte_sru` | 24 | 24 | maille commune (`insee`), pas de rattachement parcelle |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=39) : **non déclarée au registre labuse.couverture**
- `commune_contexte_sru` (clé : commune) — lignes par commune, local / prod :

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
| fiche parcelle | **OUI** | `src/labuse/api/app.py:2915` (commune_contexte_sru) ; `src/labuse/api/app.py:2958` (commune_contexte_sru) ; `src/labuse/api/app.py:2993` (commune_contexte_sru) … (+1) |
| fiche commune | NON | aucun lecteur trouvé |
| couches de la carte | NON | aucun lecteur trouvé |
| filtres | NON | aucun lecteur trouvé |
| outils (menu Outils) | **OUI** (3 outil(s)) | Projets — `src/labuse/api/projets.py:184` ; api/moteurs.py (Assemblage / Communes) — `src/labuse/api/moteurs.py:920` ; api/modules.py (outils serveur) — `src/labuse/api/modules.py:1993` |
| exports PDF/Excel | **OUI** | `src/labuse/flash/data.py:104` (commune_contexte_sru) ; `src/labuse/flash/data.py:842` (commune_contexte_sru) ; `src/labuse/flash/data.py:845` (commune_contexte_sru) |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | NON | aucun lecteur trouvé |
| moteur de faisabilité | NON | aucun lecteur trouvé |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 3 donnée(s) déclarée(s) sur ce réservoir — `deficit_sru_pts` (Déficit SRU (objectif − taux LLS, points)) → robinets fiche, outil ; `taux_lls_pct` (Taux LLS) → robinets copilote, fiche ; `lls_inventaire_n` (Logements sociaux (inventaire SRU)) → robinets fiche.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : fiche_commune 2, outil 2, copilote 1.

**Lue par** : 3 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « Inventaire SRU (DHUP) » / « DHUP 2026 — inventaire LLS 01/01/2025 ; périmètre 01/01/2026 » (prod) — local : millésime vide ; prod conforme.

## C. Doublons

**C1. Doublon de source** : aucune autre ligne `data_sources` avec le même producteur, la même URL ou le même jeu (vérifié sur les 130 lignes : URL endpoint/documentation, `alias_de`, nom du jeu).

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `commune_contexte_sru` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.

## Verdict de la fiche

**À CORRIGER**

- [propreté] millésime vide en local

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
