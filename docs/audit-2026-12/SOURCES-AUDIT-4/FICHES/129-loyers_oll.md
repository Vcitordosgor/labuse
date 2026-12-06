# Fiche 129 — Loyers OLL — ADIL Réunion / AGORAH (réseau des observatoires)

**Statut** `connecte` · **slug réservoir** `loyers_oll` · **catégorie** marche · **producteur déclaré** ADIL 974 / AGORAH — réseau OLL (Anil) · **accès** téléchargement/CSV
URL documentation : https://www.data.gouv.fr/datasets/resultats-des-observatoires-locaux-des-loyers-par-agglomeration  
URL endpoint : https://www.observatoires-des-loyers.org/datagouv/2024/Base_OP_2024_L9740.zip  
Nature registre : `propre` · tables déclarées : `oll_loyers`, `oll_zonage` · couches (kind) : aucune

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | OLL 2024 — Île de La Réunion (L9740, 6 zones + agglo) | OLL 2024 — Île de La Réunion (L9740, 6 zones + agglo) |
| horizon de la donnée (`source_horizon_at`) | — | — |
| dernière ingestion (`last_sync_at`) | — | — |
| mode de remplissage / cadence prévue chez nous | job_sur_clic / — (365 j) | job_sur_clic / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `oll_loyers.annee` max = 2024<br>`oll_zonage.annee` max = 2024 | `oll_loyers.annee` max = 2024<br>`oll_zonage.annee` max = 2024 |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : OLL 2025 : « Niveau des loyers en 2025 pour l'Île de La Réunion » Base_OP_2025_L9740.zip publié 2026-12-04 (zip 2.5 Mo contenant Base_OP_2025_L9740.csv, descriptif_2025_L9740.xlsx, L9740_agglo_2025.kml) , le 2024 reste en ligne (last_modified 2025-06-30)  
Date/millésime publié : 2026-12-04 · Cadence du producteur : annuelle (frequency « annual », livraisons 2024 puis 2025)  
Preuve : https://www.data.gouv.fr/api/1/datasets/resultats-des-observatoires-locaux-des-loyers-par-agglomeration/ + https://www.observatoires-des-loyers.org/datagouv/2025/Base_OP_2025_L9740.zip  
Lu sur la page : data.gouv : last_update 2026-12-04T14:27:59Z, frequency annual, ressource « Niveau des loyers en 2025 pour l'Île de La Réunion » last_modified 2026-12-04T14:27:59Z , le zip 2025 L9740 se télécharge (application/zip, 2.5 Mo) , le local est en OLL 2024 : un millésime de retard , répertoire https://www.observatoires-des-loyers.org/datagouv/ HTTP 403

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `api`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 2026-12-04T14:27:59+00:00 », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `ok` ; injection « sur clic » (classe B : geste admin à la demande), aucune relance planifiée.

**Verdict fraîcheur — LOCAL : EN RETARD (1 millésime : OLL 2025 publié le 04/12/2026 (il y a 2 jours), base OLL 2024)**  
**Verdict fraîcheur — PROD : EN RETARD (1 millésime (idem))**  
**Écart local ↔ prod** : aucun sur les colonnes `data_sources` comparées ni sur les comptes.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : `oll_loyers` écrite par `src/labuse/ingestion/oll_loyers.py:141` (INSERT INTO); `oll_zonage` écrite par `src/labuse/ingestion/oll_loyers.py:121` (INSERT INTO).
URL/fichier appelé : https://www.observatoires-des-loyers.org/datagouv/2024/Base_OP_2024_L9740.zip. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `oll_loyers` | 133 | 133 | aucune clé parcelle/commune directe (colonnes : annee, zone, type_habitat, pieces, loyer_median, loyer_q1, loyer_q3, surface_moyenne) |
| `oll_zonage` | 193 | 193 | maille commune (`insee`), pas de rattachement parcelle |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=129) : **non déclarée au registre labuse.couverture**
- `oll_loyers` : (aucune colonne commune) — couverture par commune NON VÉRIFIABLE (pas de rattachement communal direct).
- `oll_zonage` (clé : insee) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 1 | 1 | | Bras-Panon | 1 | 1 |
  | Entre-Deux | 1 | 1 | | L'Étang-Salé | 1 | 1 |
  | Petite-Île | 1 | 1 | | La Plaine-des-Palmistes | 1 | 1 |
  | Le Port | 1 | 1 | | La Possession | 9 | 9 |
  | Saint-André *faible* | 1 | 1 | | Saint-Benoît | 1 | 1 |
  | Saint-Denis | 55 | 55 | | Saint-Joseph *faible* | 1 | 1 |
  | Saint-Leu | 10 | 10 | | Saint-Louis *faible* | 1 | 1 |
  | Saint-Paul | 35 | 35 | | Saint-Pierre | 27 | 27 |
  | Saint-Philippe | 1 | 1 | | Sainte-Marie | 10 | 10 |
  | Sainte-Rose | 1 | 1 | | Sainte-Suzanne | 8 | 8 |
  | Salazie | 1 | 1 | | Le Tampon | 23 | 23 |
  | Les Trois-Bassins | 1 | 1 | | Cilaos | 1 | 1 |


**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/api/fiche_blocs3.py:70` (oll_loyers) ; `src/labuse/api/fiche_blocs3.py:71` (oll_loyers) ; `src/labuse/api/fiche_blocs3.py:75` (oll_loyers) … (+2) |
| fiche commune | NON | aucun lecteur trouvé |
| couches de la carte | NON | aucun lecteur trouvé |
| filtres | **OUI** | `src/labuse/filtres/sources.py:862` (oll_loyers) ; `src/labuse/filtres/sources.py:997` (oll_loyers) ; `src/labuse/filtres/sources.py:874` (oll_zonage) … (+1) |
| outils (menu Outils) | NON | aucun lecteur trouvé |
| exports PDF/Excel | NON | aucun lecteur trouvé |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | NON | aucun lecteur trouvé |
| moteur de faisabilité | **OUI** | `src/labuse/faisabilite/marche_commune.py:346` (oll_loyers) |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 2 donnée(s) déclarée(s) sur ce réservoir — `loyer_median_eur_m2` (Loyer médian) → robinets fiche ; `loyer_oll_eur_m2` (Loyer de marché (OLL)) → robinets fiche.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : fiche_parcelle 1, fiche_commune 1, outil 2, filtre 1.

**Lue par** : 3 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « Loyers OLL — ADIL Réunion / AGORAH (réseau des observatoires) » / « OLL 2024 — Île de La Réunion (L9740, 6 zones + agglo) » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : PARTIEL — fiche 140 (micro-données OLL, chantier) ; fiche 130 (loyers d'ANNONCES DHUP) = autre nature, même thème.

**C2. Doublon de branchement** : OUI — « loyer » : OLL observés (129) et DHUP annonces (130) servis au même client ; divergence structurelle (observé < annonce).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `oll_loyers` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.
- `oll_zonage` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.

## Verdict de la fiche

**SAINE**

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
