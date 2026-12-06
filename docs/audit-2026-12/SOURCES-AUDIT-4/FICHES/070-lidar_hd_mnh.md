# Fiche 70 — LiDAR HD — MNH 50 cm (IGN)

**Statut** `connecte` · **slug réservoir** `lidar_hd_mnh` · **catégorie** terrain · **producteur déclaré** IGN / Géoplateforme · **accès** WMS GeoTIFF
URL documentation : https://diffusion-lidarhd.ign.fr/mnx/  
URL endpoint : https://data.geopf.fr/wms-r (IGNF_LIDAR-HD_MNH_ELEVATION.ELEVATIONGRIDCOVERAGE.RGR92UTM40S)  
Nature registre : `propre` · tables déclarées : `toiture_lidar`, `batiment_hauteur_lidar`, `lidar_dalle_grille` · couches (kind) : aucune

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | Survol 11/08–11/10/2023 | Survol 11/08–11/10/2023 |
| horizon de la donnée (`source_horizon_at`) | — | — |
| dernière ingestion (`last_sync_at`) | — | — |
| mode de remplissage / cadence prévue chez nous | one_shot / — (365 j) | one_shot / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `toiture_lidar.computed_at` max = 2026-12-05 11:34:49.76105+04<br>`batiment_hauteur_lidar.mesure_le` max = 2026-09-10 21:15:19.591287+04<br>`batiment_hauteur_lidar.date_debut_survol` max = 2023-09-20<br>`batiment_hauteur_lidar.date_fin_survol` max = 2023-10-11<br>`lidar_dalle_grille.date_debut` max = 2023-09-20<br>`lidar_dalle_grille.date_fin` max = 2023-10-11<br>`lidar_dalle_grille.fait_le` max = 2026-09-10 21:15:19.591287+04 | `toiture_lidar.computed_at` max = 2026-12-03 08:41:12.5787+04<br>`batiment_hauteur_lidar.mesure_le` max = 2026-09-10 21:15:19.591287+04<br>`batiment_hauteur_lidar.date_debut_survol` max = 2023-09-20<br>`batiment_hauteur_lidar.date_fin_survol` max = 2023-10-11<br>`lidar_dalle_grille.date_debut` max = 2023-09-20<br>`lidar_dalle_grille.date_fin` max = 2023-10-11<br>`lidar_dalle_grille.fait_le` max = 2026-09-10 21:15:19.591287+04 |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : MNH LiDAR HD (data.gouv) dernière modification 2026-09-30, couverture temporelle 2021-01-01 → 2026-01-01, aucune date de survol 974 publiée sur les pages lues  
Date/millésime publié : 2026-09-30 · Cadence du producteur : irrégulière (frequency « irregular » déclarée)  
Preuve : https://www.data.gouv.fr/api/1/datasets/mnh-lidar-hd/  
Lu sur la page : API data.gouv : title « MNH LiDAR HD », last_modified 2026-09-30, frequency irregular, « Ce produit doit couvrir toute la France métropolitaine et les DROM (sauf la Guyane) d'ici 2026 », ressource WMS IGNF_LIDAR-HD_MNH last_modified 2026-12-06, la page https://diffusion-lidarhd.ign.fr/mnx/ ne renvoie que son titre (SPA) et aucune date de survol 11/08–11/10/2023 pour la Réunion n'a pu être relue aujourd'hui

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `temoin`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 2025-03-13Z », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `ok` ; ingestion ONE-SHOT à la main (`labuse ingest-…`), aucune relance planifiée.

**Verdict fraîcheur — LOCAL : À JOUR (survol 2023, aucun nouveau survol 974)**  
**Verdict fraîcheur — PROD : À JOUR**  
**Écart local ↔ prod** : `toiture_lidar` : 84 lignes local / 52 prod.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : `toiture_lidar` écrite par `src/labuse/solaire_toiture.py:195` (INSERT INTO); `batiment_hauteur_lidar` écrite par `src/labuse/faisabilite/hauteur_lidar.py:139` (INSERT INTO), `src/labuse/faisabilite/hauteur_lidar_dalles.py:271` (INSERT INTO); `lidar_dalle_grille` écrite par `src/labuse/faisabilite/hauteur_lidar_dalles.py:139` (INSERT INTO).
URL/fichier appelé : https://data.geopf.fr/wms-r (IGNF_LIDAR-HD_MNH_ELEVATION.ELEVATIONGRIDCOVERAGE.RGR92UTM40S). Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `toiture_lidar` | 84 | 52 | colonne `idu` (idu cadastral) |
| `batiment_hauteur_lidar` | 303452 | 303452 | colonne `idu` (idu cadastral) |
| `lidar_dalle_grille` | 2665 | 2665 | aucune clé parcelle/commune directe (colonnes : cle, x0, y0, x1, y1, code_mission, date_debut, date_fin) |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=70) : **non déclarée au registre labuse.couverture**
- `batiment_hauteur_lidar` (clé : idu) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 5244 | 5244 | | Bras-Panon | 4604 | 4604 |
  | Entre-Deux | 3523 | 3523 | | L'Étang-Salé | 6413 | 6413 |
  | Petite-Île | 7292 | 7292 | | La Plaine-des-Palmistes | 4141 | 4141 |
  | Le Port | 7661 | 7661 | | La Possession | 10040 | 10040 |
  | Saint-André | 18545 | 18545 | | Saint-Benoît | 14544 | 14544 |
  | Saint-Denis | 29852 | 29852 | | Saint-Joseph | 18360 | 18360 |
  | Saint-Leu | 14921 | 14921 | | Saint-Louis | 21576 | 21576 |
  | Saint-Paul | 35052 | 35052 | | Saint-Pierre | 32359 | 32359 |
  | Saint-Philippe | 2618 | 2618 | | Sainte-Marie | 11906 | 11906 |
  | Sainte-Rose | 3416 | 3416 | | Sainte-Suzanne | 8804 | 8804 |
  | Salazie | 3999 | 3999 | | Le Tampon | 31478 | 31478 |
  | Les Trois-Bassins | 3162 | 3162 | | Cilaos | 3942 | 3942 |

- `lidar_dalle_grille` : (aucune colonne commune) — couverture par commune NON VÉRIFIABLE (pas de rattachement communal direct).
- `toiture_lidar` (clé : idu) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 8 | 1 | | Bras-Panon **0** | 0 | 0 |
  | Entre-Deux **0** | 0 | 0 | | L'Étang-Salé | 2 | 1 |
  | Petite-Île **0** | 0 | 0 | | La Plaine-des-Palmistes | 1 | 0 |
  | Le Port | 1 | 1 | | La Possession | 2 | 0 |
  | Saint-André | 3 | 1 | | Saint-Benoît | 3 | 2 |
  | Saint-Denis | 30 | 26 | | Saint-Joseph | 3 | 2 |
  | Saint-Leu | 2 | 0 | | Saint-Louis | 2 | 1 |
  | Saint-Paul | 12 | 10 | | Saint-Pierre | 3 | 0 |
  | Saint-Philippe **0** | 0 | 0 | | Sainte-Marie | 1 | 2 |
  | Sainte-Rose | 1 | 0 | | Sainte-Suzanne | 2 | 1 |
  | Salazie | 1 | 0 | | Le Tampon | 6 | 3 |
  | Les Trois-Bassins **0** | 0 | 0 | | Cilaos | 1 | 1 |
  Communes à 0 (5) : Bras-Panon, Entre-Deux, Petite-Île, Saint-Philippe, Les Trois-Bassins — aucune attente par commune déclarée pour cette couche dans FAMILLES : pour information, pas un défaut retenu.


**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/api/app.py:2416` (batiment_hauteur_lidar) ; `src/labuse/api/app.py:2423` (batiment_hauteur_lidar) ; `src/labuse/api/app.py:2427` (batiment_hauteur_lidar) … (+3) |
| fiche commune | NON | aucun lecteur trouvé |
| couches de la carte | NON | aucun lecteur trouvé |
| filtres | NON | aucun lecteur trouvé |
| outils (menu Outils) | **OUI** (3 outil(s)) | Prospection solaire — `src/labuse/solaire_toiture.py:22` ; gabarit.py — `src/labuse/api/gabarit.py:35` ; Gabarit réglementaire — `src/labuse/gabarit/sol.py:168` |
| exports PDF/Excel | NON | aucun lecteur trouvé |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | **OUI** | `src/labuse/pige/api.py:1740` (batiment_hauteur_lidar) ; `src/labuse/pige/api.py:1745` (batiment_hauteur_lidar) ; `src/labuse/pige/banc_estimer.py:142` (batiment_hauteur_lidar) … (+1) |
| scoring | **OUI** | `src/labuse/scoring/score_labuse.py:336` (batiment_hauteur_lidar) |
| moteur de faisabilité | **OUI** | `src/labuse/faisabilite/residuel.py:45` (batiment_hauteur_lidar) ; `src/labuse/faisabilite/residuel.py:51` (batiment_hauteur_lidar) ; `src/labuse/faisabilite/hauteur_lidar_dalles.py:22` (batiment_hauteur_lidar) … (+17) |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 8 donnée(s) déclarée(s) sur ce réservoir — `prod_spec_kwh_kwc` (Productible) → robinets fiche, outil ; `marge_surelevation_m` (Marge de surélévation sous la règle de hauteur) → robinets fiche ; `hauteur_bati_m` (Hauteur du bâti) → robinets couche, fiche ; `nature_toit` (Nature du toit) → robinets fiche ; `pente_toit_deg` (Pente du toit) → robinets fiche ; `batiments_3d_couche` (Bâti 3D — extrusion (couche)) → robinets couche ; `hauteur_egout_mesuree_m` (Hauteur à l'égout (mesurée)) → robinets fiche ; `densite_saturation` (Saturation de la densité) → robinets fiche.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : fiche_parcelle 6, outil 5, filtre 1, couche_carte 1, export 4, copilote 1.

**Lue par** : 5 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « LiDAR HD — MNH 50 cm (IGN) » / « Survol 11/08–11/10/2023 » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : aucune autre ligne `data_sources` avec le même producteur, la même URL ou le même jeu (vérifié sur les 130 lignes : URL endpoint/documentation, `alias_de`, nom du jeu).

**C2. Doublon de branchement** : PARTIEL — voir 6.

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `toiture_lidar` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.
- `batiment_hauteur_lidar` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.
- `lidar_dalle_grille` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.

## Verdict de la fiche

**SAINE**

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
