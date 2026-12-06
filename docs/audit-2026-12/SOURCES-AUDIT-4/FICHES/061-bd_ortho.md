# Fiche 61 — BD ORTHO 20 cm (IGN)

**Statut** `connecte` · **slug réservoir** `bd_ortho` · **catégorie** imagerie · **producteur déclaré** IGN / Géoplateforme · **accès** WMS
URL documentation : https://geoservices.ign.fr/bdortho  
URL endpoint : https://data.geopf.fr/wms-r (ORTHOIMAGERY.ORTHOPHOTOS)  
Nature registre : `propre` · tables déclarées : `ortho_tiles`, `ortho_detections`, `parcel_equipements` · couches (kind) : aucune

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | BD ORTHO IGN 974 — millésime 2025 (piscine, 90,7 %) | BD ORTHO IGN 974 — millésime 2025 (piscine, 90,7 %) |
| horizon de la donnée (`source_horizon_at`) | 2025-01-01 | 2025-01-01 |
| dernière ingestion (`last_sync_at`) | — | — |
| mode de remplissage / cadence prévue chez nous | one_shot / — (365 j) | one_shot / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `ortho_tiles.millesime` max = 2025<br>`ortho_tiles.acquise_at` max = 2026-07-11 14:15:26.753113+04<br>`ortho_tiles.traite_at` max = 2026-07-11 14:26:15.163241+04<br>`ortho_tiles.pv_traite_at` max = 2026-07-11 15:57:35.275592+04<br>`ortho_tiles.irc_acquise_at` max = 2026-07-11 21:57:32.743525+04<br>`ortho_tiles.veg_traite_at` max = 2026-07-11 23:26:56.587301+04<br>`ortho_detections.detected_at` max = 2026-07-11 23:30:19.444211+04<br>`parcel_equipements.updated_at` max = 2026-07-11 18:13:11.349693+04 | `ortho_tiles.millesime` max = 2025<br>`ortho_tiles.acquise_at` max = 2026-07-11 14:15:26.753113+04<br>`ortho_tiles.traite_at` max = 2026-07-11 14:26:15.163241+04<br>`ortho_tiles.pv_traite_at` max = 2026-07-11 15:57:35.275592+04<br>`ortho_tiles.irc_acquise_at` max = 2026-11-27 00:17:27.783191+04<br>`ortho_tiles.veg_traite_at` max = 2026-11-27 00:17:41.495514+04<br>`ortho_detections.detected_at` max = 2026-11-27 00:23:47.749023+04<br>`parcel_equipements.updated_at` max = 2026-07-11 18:13:11.349693+04 |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : BDORTHO_2-0_RVB-0M20_JP2-E080_RGR92UTM40S_D974_2025-01-01 (millésime 2025)  
Date/millésime publié : 2026-07-22 · Cadence du producteur : irrégulière (millésimes D974 publiés : 2013, 2017, 2022, 2025, soit ~tous les 3-5 ans)  
Preuve : https://data.geopf.fr/telechargement/resource/BDORTHO?zone=D974 (pages 1 et 2)  
Lu sur la page : Flux de téléchargement Géoplateforme : 12 entrées D974, la plus récente RVB 0M20 2025-01-01 updated 2026-07-22T14:59:00+01:00 (page 2), précédents RVB 2022 (updated 2024-03-07) et 2017, la fiche geoservices.ign.fr/bdortho redirige vers cartes.gouv.fr (SPA, texte non lisible) et aucune cadence n'y est publiée

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `ortho`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « — », statut `illisible` (aucune couche ORTHO-EXPRESS/RVB-EXPRESS au GetCapabilities), échecs consécutifs 15 ; local : dernier passage 2026-10-21 00:07, statut `ok` ; ingestion ONE-SHOT à la main (`labuse ingest-…`), aucune relance planifiée.

**Verdict fraîcheur — LOCAL : À JOUR (2025 = dernier millésime BD ORTHO D974)**  
**Verdict fraîcheur — PROD : À JOUR**  
**Écart local ↔ prod** : aucun sur les colonnes `data_sources` comparées ni sur les comptes.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : `ortho_tiles` écrite par `src/labuse/ingestion/ortho_tiles.py:115` (INSERT INTO); `ortho_detections` écrite par `src/labuse/ingestion/ortho_piscines.py:168` (INSERT INTO), `src/labuse/ingestion/ortho_pv.py:195` (INSERT INTO), `src/labuse/ingestion/vegetation.py:410` (INSERT INTO); `parcel_equipements` écrite par `src/labuse/ingestion/ortho_equipements.py:85` (INSERT INTO).
URL/fichier appelé : https://data.geopf.fr/wms-r (ORTHOIMAGERY.ORTHOPHOTOS). Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `ortho_tiles` | 5041 | 5041 | géométrie `geom` (intersection avec parcels à la lecture) |
| `ortho_detections` | 19919 | 19919 | colonne `idu` (idu cadastral) |
| `parcel_equipements` | 11558 | 11558 | colonne `idu` (idu cadastral) |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=61) : **non déclarée au registre labuse.couverture**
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

- `ortho_tiles` : (aucune colonne commune) — couverture par commune NON VÉRIFIABLE (pas de rattachement communal direct).
- `parcel_equipements` (clé : idu) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 247 | 247 | | Bras-Panon | 159 | 159 |
  | Entre-Deux | 90 | 90 | | L'Étang-Salé | 497 | 497 |
  | Petite-Île | 190 | 190 | | La Plaine-des-Palmistes | 26 | 26 |
  | Le Port | 119 | 119 | | La Possession | 782 | 782 |
  | Saint-André | 480 | 480 | | Saint-Benoît | 362 | 362 |
  | Saint-Denis | 1666 | 1666 | | Saint-Joseph | 468 | 468 |
  | Saint-Leu | 608 | 608 | | Saint-Louis | 604 | 604 |
  | Saint-Paul | 2181 | 2181 | | Saint-Pierre | 1364 | 1364 |
  | Saint-Philippe | 53 | 53 | | Sainte-Marie | 516 | 516 |
  | Sainte-Rose | 71 | 71 | | Sainte-Suzanne | 269 | 269 |
  | Salazie | 28 | 28 | | Le Tampon | 700 | 700 |
  | Les Trois-Bassins | 53 | 53 | | Cilaos | 25 | 25 |


**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/api/app.py:9728` (ortho_detections) ; `src/labuse/api/app.py:9727` (parcel_equipements) |
| fiche commune | **OUI** | `src/labuse/api/fiche_commune.py:730` (parcel_equipements) |
| couches de la carte | **OUI** | `src/labuse/api/ortho.py:17` (ortho_tiles) ; `src/labuse/api/ortho.py:8` (ortho_detections) ; `src/labuse/api/ortho_proxy.py:49` (ortho_detections) … (+2) |
| filtres | **OUI** | `src/labuse/filtres/sources.py:288` (ortho_detections) ; `src/labuse/filtres/sources.py:303` (ortho_detections) ; `src/labuse/filtres/echantillons/lidar_hd.json:4` (ortho_detections) … (+1) |
| outils (menu Outils) | **OUI** (2 outil(s)) | api/modules.py (outils serveur) — `src/labuse/api/modules.py:1124` ; Prospection solaire — `frontend/src/components/outils/ProspectionSolaire.tsx:2` |
| exports PDF/Excel | NON | aucun lecteur trouvé |
| Copilote | **OUI** | `src/labuse/copilote_v2/outils.py:665` (parcel_equipements) |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | **OUI** | `src/labuse/ml/probe.py:26` (ortho_tiles) ; `src/labuse/ml/juge_vlm.py:25` (ortho_tiles) ; `src/labuse/ml/juge_flair.py:24` (ortho_tiles) … (+21) |
| moteur de faisabilité | **OUI** | `src/labuse/faisabilite/piscine_signal.py:13` (parcel_equipements) |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 3 donnée(s) déclarée(s) sur ce réservoir — `n_piscines` (Piscines détectées) → robinets copilote, outil ; `piscine_m2` (Piscine ~m²) → robinets fiche ; `annee_ortho` (Année de la photographie aérienne) → robinets outil.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : fiche_parcelle 1, outil 8, couche_carte 1, fond 1, export 5, copilote 1.

**Lue par** : 8 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « BD ORTHO 20 cm (IGN) » / « BD ORTHO IGN 974 — millésime 2025 (piscine, 90,7 %) » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : PARTIEL — fiche 69 (BD ORTHO IRC) : même prise de vue 2025, autre rendu ; fiche 83 (CoSIA) dérivée de ces orthos ; fonds WMTS « Ortho Express 2025 » (fantôme F-10) = même imagerie servie sans ligne catalogue.

**C2. Doublon de branchement** : OUI — l'ortho 2025 est servie par la couche `piscine_cosia`/détections (61) ET par le fond WMTS « Ortho Express 2025 » (fantôme F-10) sans ligne catalogue : deux dates d'image potentiellement différentes.

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `ortho_tiles` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.
- `ortho_detections` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0** ; rattachement communal incohérent avec la géométrie (idu/geom) : local **33** / prod **33**.
- `parcel_equipements` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.

## Verdict de la fiche

**À CORRIGER**

- [propreté] sentinelle prod `illisible` 15 passages consécutifs (méthode `ortho`) : la veille ne lit plus le flux
- [propreté] ortho_detections : 33 (local) / 33 (prod) ligne(s) dont la colonne commune ne correspond pas à la géométrie — fausse les comptages par commune si cette colonne est lue

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
