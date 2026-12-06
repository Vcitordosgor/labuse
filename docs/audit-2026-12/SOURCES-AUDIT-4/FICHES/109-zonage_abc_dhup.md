# Fiche 109 — Zonage ABC des communes (DHUP)

**Statut** `connecte` · **slug réservoir** `zonage_abc_dhup` · **catégorie** logement · **producteur déclaré** DHUP / Ministère de la Transition écologique (arrêté national) · **accès** téléchargement/CSV
URL documentation : https://www.data.gouv.fr/datasets/liste-des-communes-selon-le-zonage-abc  
URL endpoint : https://static.data.gouv.fr/resources/liste-des-communes-selon-le-zonage-abc/20260703-091314/liste-ensemble-des-communes-zonage-abc-en-vigueur-26-juin-2026.csv  
Nature registre : `propre` · tables déclarées : `commune_zonage_abc` · couches (kind) : aucune

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | arrêté 23/06/2026 en vigueur 26/06 — 24/24 (4 A, 20 B1) | arrêté 23/06/2026 en vigueur 26/06 — 24/24 (4 A, 20 B1) |
| horizon de la donnée (`source_horizon_at`) | — | — |
| dernière ingestion (`last_sync_at`) | — | — |
| mode de remplissage / cadence prévue chez nous | job_sur_clic / — (365 j) | job_sur_clic / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `commune_zonage_abc.millesime` max = arrêté du 1er août 2014 consolidé — reclassement Réunion : arrêté du 02/10/2023<br>`commune_zonage_abc.maj_at` max = 2026-09-07 02:12:35.510541+04 | `commune_zonage_abc.millesime` max = arrêté du 23/06/2026 — en vigueur 26/06/2026<br>`commune_zonage_abc.maj_at` max = 2026-09-07 02:12:35.510541+04 |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : « Liste ensemble des communes - Zonage ABC en vigueur 26 juin 2026 » (arrêté du 23 juin 2026), ressource CSV modifiée 2026-07-03  
Date/millésime publié : 2026-07-03 · Cadence du producteur : irrégulière (frequency « punctual », arrêtés 05/07/2024, 05/09/2025, 23/06/2026)  
Preuve : https://www.data.gouv.fr/api/1/datasets/liste-des-communes-selon-le-zonage-abc/  
Lu sur la page : API data.gouv : last_modified 2026-07-03T09:13:28Z, frequency punctual, ressource « Liste ensemble des communes - Zonage ABC en vigueur 26 juin 2026.csv » last_modified 2026-07-03T09:13:15Z, arrêté du 23 juin 2026 ajouté le 2026-06-26 — identique au millésime local

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `api`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 2026-07-03T09:13:28.285000+00:00 », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `ok` ; injection « sur clic » (classe B : geste admin à la demande), aucune relance planifiée.

**Verdict fraîcheur — LOCAL : À JOUR (arrêté 23/06/2026)**  
**Verdict fraîcheur — PROD : À JOUR**  
**Écart local ↔ prod** : aucun sur les colonnes `data_sources` comparées ni sur les comptes.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : `commune_zonage_abc` écrite par `src/labuse/ingestion/zonage_abc.py:83` (INSERT INTO).
URL/fichier appelé : https://static.data.gouv.fr/resources/liste-des-communes-selon-le-zonage-abc/20260703-091314/liste-ensemble-des-communes-zonage-abc-en-vigueur-26-juin-2026.csv. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `commune_zonage_abc` | 24 | 24 | maille commune (`insee`), pas de rattachement parcelle |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=109) : **non déclarée au registre labuse.couverture**
- `commune_zonage_abc` (clé : commune) — lignes par commune, local / prod :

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
| fiche parcelle | NON | aucun lecteur trouvé |
| fiche commune | NON | aucun lecteur trouvé |
| couches de la carte | NON | aucun lecteur trouvé |
| filtres | **OUI** | `src/labuse/filtres/sources.py:590` (commune_zonage_abc) |
| outils (menu Outils) | NON | aucun lecteur trouvé |
| exports PDF/Excel | NON | aucun lecteur trouvé |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | NON | aucun lecteur trouvé |
| moteur de faisabilité | NON | aucun lecteur trouvé |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 1 donnée(s) déclarée(s) sur ce réservoir — `zonage_abc_logement` (Zonage A/B/C (logement)) → robinets fiche.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : fiche_parcelle 1, fiche_commune 1, filtre 1.

**Lue par** : 1 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « Zonage ABC des communes (DHUP) » / « arrêté 23/06/2026 en vigueur 26/06 — 24/24 (4 A, 20 B1) » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : aucune autre ligne `data_sources` avec le même producteur, la même URL ou le même jeu (vérifié sur les 130 lignes : URL endpoint/documentation, `alias_de`, nom du jeu).

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `commune_zonage_abc` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.

## Verdict de la fiche

**SAINE**

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
