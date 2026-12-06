# Fiche 132 — DFI — documents de filiation informatisés (DGFiP)

**Statut** `connecte` · **slug réservoir** `dgfip_dfi` · **catégorie** cadastre · **producteur déclaré** DGFiP (open data — agrégation des fichiers DFI) · **accès** téléchargement/parquet
URL documentation : https://www.data.gouv.fr/datasets/agregation-des-fichiers-de-documents-de-filiation-informatises-dfi-des-parcelles  
URL endpoint : https://dataeng-open.s3.rbx.io.cloud.ovh.net/dfi/dfi.parquet  
Nature registre : `propre` · tables déclarées : `dfi_filiation` · couches (kind) : aucune

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | Situation octobre 2026 — publication du 09/11/2026 | Situation au 01/10/2026 · 414 304 liens à La Réunion |
| horizon de la donnée (`source_horizon_at`) | 2026-11-09 | 2026-10-01 |
| dernière ingestion (`last_sync_at`) | 2026-12-05 10:59:00 | 2026-11-26 22:27:19 |
| mode de remplissage / cadence prévue chez nous | job_sur_clic / — (100 j) | job_sur_clic / — (100 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `dfi_filiation.date_validation` max = 2026-10-01 | `dfi_filiation.date_validation` max = 2026-10-01 |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : DFI situation octobre 2026 (csv + parquet)  
Date/millésime publié : 2026-11-09 · Cadence du producteur : trimestrielle (metas frequency=quarterly)  
Preuve : https://www.data.gouv.fr/api/1/datasets/agregation-des-fichiers-de-documents-de-filiation-informatises-dfi-des-parcelles/  
Lu sur la page : last_update 2026-11-09T11:08:27 couverture temporelle 1985-07-26 à 2026-10-01, ressources « DFI des parcelles, situation octobre 2026 » (csv et parquet du 09/11/2026), URL du parquet désormais data-pipeline-open.s3.sbg.io.cloud.ovh.net/dfi/dfi.parquet (l'endpoint dataeng-open.s3.rbx n'est plus celui listé) = identique à la base locale

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `api`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 2026-11-09T11:08:27+00:00 », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `ok` ; injection « sur clic » (classe B : geste admin à la demande), aucune relance planifiée.

**Verdict fraîcheur — LOCAL : À JOUR (situation octobre 2026, publication 09/11/2026)**  
**Verdict fraîcheur — PROD : À JOUR**  
**Écart local ↔ prod** : millésime : local « Situation octobre 2026 — publication du 09/11/2026 » ≠ prod « Situation au 01/10/2026 · 414 304 liens à La Réunion »; horizon : local « 2026-11-09 » ≠ prod « 2026-10-01 »; last_sync : local « 2026-12-05 10:59:00.349363+04 » ≠ prod « 2026-11-26 22:27:19.149259+04 ».

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : `dfi_filiation` : aucun INSERT/COPY trouvé dans `src/labuse` ni `scripts` (table remplie hors code, ou par ORM/`CREATE TABLE AS`).
URL/fichier appelé : https://dataeng-open.s3.rbx.io.cloud.ovh.net/dfi/dfi.parquet. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `dfi_filiation` | 414304 | 414304 | maille commune (`insee`), pas de rattachement parcelle |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=132) : **non déclarée au registre labuse.couverture**
- `dfi_filiation` (clé : insee) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 6872 | 6872 | | Bras-Panon | 5016 | 5016 |
  | Entre-Deux | 4028 | 4028 | | L'Étang-Salé | 10554 | 10554 |
  | Petite-Île | 9860 | 9860 | | La Plaine-des-Palmistes | 5417 | 5417 |
  | Le Port | 14781 | 14781 | | La Possession | 15051 | 15051 |
  | Saint-André | 20417 | 20417 | | Saint-Benoît | 18529 | 18529 |
  | Saint-Denis | 42699 | 42699 | | Saint-Joseph | 21180 | 21180 |
  | Saint-Leu | 22367 | 22367 | | Saint-Louis | 28932 | 28932 |
  | Saint-Paul | 49444 | 49444 | | Saint-Pierre | 47072 | 47072 |
  | Saint-Philippe | 5016 | 5016 | | Sainte-Marie | 16920 | 16920 |
  | Sainte-Rose | 4952 | 4952 | | Sainte-Suzanne | 11374 | 11374 |
  | Salazie | 4237 | 4237 | | Le Tampon | 40964 | 40964 |
  | Les Trois-Bassins | 4800 | 4800 | | Cilaos | 3822 | 3822 |


**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/api/app.py:5925` (dfi_filiation) |
| fiche commune | NON | aucun lecteur trouvé |
| couches de la carte | NON | aucun lecteur trouvé |
| filtres | **OUI** | `src/labuse/filtres/sources.py:1032` (dfi_filiation) |
| outils (menu Outils) | **OUI** (1 outil(s)) | api/moteurs.py (Assemblage / Communes) — `src/labuse/api/moteurs.py:628` |
| exports PDF/Excel | NON | aucun lecteur trouvé |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | NON | aucun lecteur trouvé |
| moteur de faisabilité | NON | aucun lecteur trouvé |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 1 donnée(s) déclarée(s) sur ce réservoir — `filiation_parcelle` (Historique cadastral (filiation DFI)) → robinets fiche.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : fiche_parcelle 1, outil 1, filtre 1.

**Lue par** : 3 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « DFI — documents de filiation informatisés (DGFiP) » / « Situation au 01/10/2026 · 414 304 liens à La Réunion » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : aucune autre ligne `data_sources` avec le même producteur, la même URL ou le même jeu (vérifié sur les 130 lignes : URL endpoint/documentation, `alias_de`, nom du jeu).

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `dfi_filiation` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.

## Verdict de la fiche

**SAINE**

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
