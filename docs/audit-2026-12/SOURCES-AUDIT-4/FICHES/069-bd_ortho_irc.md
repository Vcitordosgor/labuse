# Fiche 69 — BD ORTHO IRC (IGN)

**Statut** `connecte` · **slug réservoir** `bd_ortho_irc` · **catégorie** imagerie · **producteur déclaré** IGN / Géoplateforme · **accès** WMS
URL documentation : https://geoservices.ign.fr/bdortho  
URL endpoint : https://data.geopf.fr/wms-r (ORTHOIMAGERY.ORTHOPHOTOS.IRC)  
Nature registre : `propre` · tables déclarées : `ortho_detections`, `parcel_vegetation`, `vegetation_zonal_acc` · couches (kind) : aucune

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | — | BD ORTHO IRC IGN D974 2025 — service WMS de novembre 2026 |
| horizon de la donnée (`source_horizon_at`) | — | — |
| dernière ingestion (`last_sync_at`) | — | 2026-11-27 00:22:03 |
| mode de remplissage / cadence prévue chez nous | one_shot / — (365 j) | one_shot / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `ortho_detections.detected_at` max = 2026-07-11 23:30:19.444211+04<br>`parcel_vegetation.updated_at` max = 2026-08-13 02:31:46.949179+04 | `ortho_detections.detected_at` max = 2026-11-27 00:23:47.749023+04<br>`parcel_vegetation.updated_at` max = 2026-11-27 00:19:41.960131+04 |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : BDORTHO_2-0_IRC-0M20_JP2-E080_RGR92UTM40S_D974_2025-01-01 (millésime 2025)  
Date/millésime publié : 2026-07-22 · Cadence du producteur : irrégulière (millésimes IRC D974 : 2013, 2017, 2022, 2025)  
Preuve : https://data.geopf.fr/telechargement/resource/BDORTHO?zone=D974  
Lu sur la page : Flux Géoplateforme : « BDORTHO_2-0_IRC-0M20_JP2-E080_RGR92UTM40S_D974_2025-01-01 » editionDate 2025-01-01 updated 2026-07-22T14:59:00+01:00, IRC 2022 updated 2024-02-27, IRC 2017 updated 2023-10-30, IRC 0M50 2013 updated 2025-03-05, millésime local absent en base (champ vide)

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `api`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 2026-11-18T00:00:00+00:00 », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `ok` ; ingestion ONE-SHOT à la main (`labuse ingest-…`), aucune relance planifiée.

**Verdict fraîcheur — LOCAL : À JOUR (IRC 2025 = dernier millésime) — millésime local VIDE**  
**Verdict fraîcheur — PROD : À JOUR (service WMS de novembre 2026)**  
**Écart local ↔ prod** : millésime : local « — » ≠ prod « BD ORTHO IRC IGN D974 2025 — service WMS de novembre 2026 »; last_sync : local « — » ≠ prod « 2026-11-27 00:22:03.151581+04 »; `parcel_vegetation` : 431663 lignes local / 434582 prod; `vegetation_zonal_acc` : 1156556 lignes local / 1170688 prod.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : `ortho_detections` écrite par `src/labuse/ingestion/ortho_piscines.py:168` (INSERT INTO), `src/labuse/ingestion/ortho_pv.py:195` (INSERT INTO), `src/labuse/ingestion/vegetation.py:410` (INSERT INTO); `parcel_vegetation` écrite par `src/labuse/ingestion/vegetation.py:315` (INSERT INTO); `vegetation_zonal_acc` écrite par `src/labuse/ingestion/vegetation.py:233` (INSERT INTO).
URL/fichier appelé : https://data.geopf.fr/wms-r (ORTHOIMAGERY.ORTHOPHOTOS.IRC). Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `ortho_detections` | 19919 | 19919 | colonne `idu` (idu cadastral) |
| `parcel_vegetation` | 431663 | 434582 | colonne `idu` (idu cadastral) |
| `vegetation_zonal_acc` | 1156556 | 1170688 | colonne `idu` (idu cadastral) |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=69) : **non déclarée au registre labuse.couverture**
- `ortho_detections` (clé : idu) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 342 | 342 | | Bras-Panon | 285 | 285 |
  | Entre-Deux | 182 | 182 | | L'Étang-Salé | 708 | 708 |
  | Petite-Île | 301 | 301 | | La Plaine-des-Palmistes | 71 | 71 |
  | Le Port | 587 | 587 | | La Possession | 1185 | 1185 |
  | Saint-André | 996 | 996 | | Saint-Benoît | 682 | 682 |
  | Saint-Denis | 2444 | 2443 | | Saint-Joseph | 809 | 810 |
  | Saint-Leu | 1096 | 1096 | | Saint-Louis | 1091 | 1092 |
  | Saint-Paul | 3592 | 3592 | | Saint-Pierre | 2280 | 2280 |
  | Saint-Philippe | 111 | 111 | | Sainte-Marie | 808 | 806 |
  | Sainte-Rose | 123 | 124 | | Sainte-Suzanne | 518 | 518 |
  | Salazie | 83 | 83 | | Le Tampon | 1416 | 1416 |
  | Les Trois-Bassins | 153 | 153 | | Cilaos | 56 | 56 |

- `parcel_vegetation` (clé : idu) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 8611 | 8655 | | Bras-Panon | 6041 | 6066 |
  | Entre-Deux | 6312 | 6361 | | L'Étang-Salé | 9070 | 9167 |
  | Petite-Île | 13137 | 13246 | | La Plaine-des-Palmistes | 6450 | 6475 |
  | Le Port | 10195 | 10277 | | La Possession | 13338 | 13450 |
  | Saint-André | 22600 | 22759 | | Saint-Benoît | 21671 | 21804 |
  | Saint-Denis | 38138 | 38557 | | Saint-Joseph | 28959 | 29081 |
  | Saint-Leu | 22959 | 23114 | | Saint-Louis | 29241 | 29342 |
  | Saint-Paul | 51129 | 51597 | | Saint-Pierre | 42425 | 42654 |
  | Saint-Philippe | 4162 | 4180 | | Sainte-Marie | 16746 | 16832 |
  | Sainte-Rose | 6287 | 6302 | | Sainte-Suzanne | 12527 | 12677 |
  | Salazie | 7035 | 7063 | | Le Tampon | 42756 | 42974 |
  | Les Trois-Bassins | 5314 | 5358 | | Cilaos | 6560 | 6591 |

- `vegetation_zonal_acc` (clé : idu) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 21602 | 21794 | | Bras-Panon | 16386 | 16526 |
  | Entre-Deux | 15895 | 16146 | | L'Étang-Salé | 24379 | 24726 |
  | Petite-Île | 33461 | 33850 | | La Plaine-des-Palmistes | 16842 | 17012 |
  | Le Port | 28459 | 28876 | | La Possession | 36288 | 36812 |
  | Saint-André | 63731 | 64494 | | Saint-Benoît | 56578 | 57236 |
  | Saint-Denis | 105541 | 106970 | | Saint-Joseph | 75750 | 76515 |
  | Saint-Leu | 60344 | 61257 | | Saint-Louis | 79668 | 80272 |
  | Saint-Paul | 136166 | 138486 | | Saint-Pierre | 116896 | 117977 |
  | Saint-Philippe | 10577 | 10668 | | Sainte-Marie | 44772 | 45203 |
  | Sainte-Rose | 14795 | 14890 | | Sainte-Suzanne | 33629 | 34294 |
  | Salazie | 17789 | 17916 | | Le Tampon | 116715 | 118057 |
  | Les Trois-Bassins | 13654 | 13932 | | Cilaos | 16639 | 16779 |


**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/api/app.py:9728` (ortho_detections) |
| fiche commune | NON | aucun lecteur trouvé |
| couches de la carte | **OUI** | `src/labuse/api/ortho.py:8` (ortho_detections) ; `src/labuse/api/ortho_proxy.py:49` (ortho_detections) ; `src/labuse/api/couches_tuyau.py:408` (ortho_detections) |
| filtres | **OUI** | `src/labuse/filtres/sources.py:288` (ortho_detections) ; `src/labuse/filtres/sources.py:303` (ortho_detections) ; `src/labuse/filtres/echantillons/lidar_hd.json:4` (ortho_detections) … (+1) |
| outils (menu Outils) | NON | aucun lecteur trouvé |
| exports PDF/Excel | **OUI** | `src/labuse/flash/data.py:106` (parcel_vegetation) ; `src/labuse/flash/data.py:738` (parcel_vegetation) ; `src/labuse/flash/data.py:739` (parcel_vegetation) … (+1) |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | **OUI** | `src/labuse/ml/probe.py:44` (ortho_detections) ; `src/labuse/ml/probe.py:144` (ortho_detections) ; `src/labuse/ml/juge_vlm.py:5` (ortho_detections) … (+23) |
| moteur de faisabilité | NON | aucun lecteur trouvé |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 1 donnée(s) déclarée(s) sur ce réservoir — `prod_spec_kwh_kwc` (Productible) → robinets fiche, outil.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : fiche_parcelle 1, outil 1, export 1.

**Lue par** : 5 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « BD ORTHO IRC (IGN) » / « BD ORTHO IRC IGN D974 2025 — service WMS de novembre 2026 » (prod) — local : millésime vide.

## C. Doublons

**C1. Doublon de source** : PARTIEL — même prise de vue que 61.

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `ortho_detections` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0** ; rattachement communal incohérent avec la géométrie (idu/geom) : local **33** / prod **33**.
- `parcel_vegetation` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.
- `vegetation_zonal_acc` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.

## Verdict de la fiche

**À CORRIGER**

- [propreté] millésime vide en local
- [propreté] ortho_detections : 33 (local) / 33 (prod) ligne(s) dont la colonne commune ne correspond pas à la géométrie — fausse les comptages par commune si cette colonne est lue

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
