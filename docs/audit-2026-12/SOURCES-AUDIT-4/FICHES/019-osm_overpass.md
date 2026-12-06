# Fiche 19 — OpenStreetMap / Overpass

**Statut** `connecte` · **slug réservoir** `osm_overpass` · **catégorie** signal · **producteur déclaré** OSM · **accès** REST
URL documentation : https://wiki.openstreetmap.org/wiki/Overpass_API  
URL endpoint : https://overpass-api.de/api/interpreter  
Nature registre : `propre` · tables déclarées : `parcel_amenites`, `spatial_layers` · couches (kind) : `amenite`, `osm_faux_positif`

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | — | OSM Geofabrik Réunion 25/11/2026 — équipements et emprises |
| horizon de la donnée (`source_horizon_at`) | — | 2026-11-25 |
| dernière ingestion (`last_sync_at`) | 2026-12-05 10:00:07 | 2026-11-26 23:36:28 |
| mode de remplissage / cadence prévue chez nous | sans_millesime / — (— j) | sans_millesime / — (— j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `parcel_amenites.computed_at` max = 2026-12-05 10:00:07.505368+04<br>`spatial_layers kind=amenite` created_at min/max = 2026-07-05 / 2026-12-05<br>`spatial_layers kind=osm_faux_positif` created_at min/max = 2026-06-28 / 2026-06-29 | `parcel_amenites.computed_at` max = 2026-11-26 23:36:28.997644+04<br>`spatial_layers kind=amenite` created_at min/max = 2026-07-05 / 2026-11-26<br>`spatial_layers kind=osm_faux_positif` created_at min/max = 2026-06-28 / 2026-11-26 |

**Producteur, vérifié en ligne le 2026-12-06** (NON VÉRIFIÉ) : timestamp osm_base non lu  
Date/millésime publié : NON VÉRIFIÉ · Cadence du producteur : continue (wiki : les modifications apparaissent après « a couple of minutes », fréquence de l'instance overpass-api.de non précisée)  
Preuve : https://wiki.openstreetmap.org/wiki/Overpass_API  
Lu sur la page : overpass-api.de/api/status et /api/timestamp HTTP 429 puis ECONNREFUSED, requête interpreter timeout 30 s, miroirs lz4/kumi.systems/private.coffee timeout ou HTTP 500 - seul le wiki (édité 03/12/2026 15:13) a été lu, aucun horodatage de base lu aujourd'hui

**Mécanisme de mise à jour** : aucune ligne `source_veille` (pas de sonde) ; sans millésime par nature.
→ **AUCUN MÉCANISME automatique** : ni job d'ingestion, ni sonde amont (au mieux un rappel).

**Verdict fraîcheur — LOCAL : INVÉRIFIABLE — Overpass illisible aujourd'hui, millésime local vide**  
**Verdict fraîcheur — PROD : INVÉRIFIABLE — extrait Geofabrik 25/11/2026 (daté), amont non relu**  
**Écart local ↔ prod** : millésime : local « — » ≠ prod « OSM Geofabrik Réunion 25/11/2026 — équipements et emprises »; horizon : local « — » ≠ prod « 2026-11-25 »; last_sync : local « 2026-12-05 10:00:07.505368+04 » ≠ prod « 2026-11-26 23:36:28.997644+04 »; `parcel_amenites` : 432131 lignes local / 434582 prod; kind `amenite` : 15252 lignes local / 16747 prod; kind `osm_faux_positif` : 6347 lignes local / 6858 prod.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : couche `osm_faux_positif` → `src/labuse/ingestion/layers_ingest.py` KIND_SOURCE (source déclarée « OpenStreetMap / Overpass »); `parcel_amenites` écrite par `src/labuse/ingestion/amenites.py:126` (INSERT INTO).
URL/fichier appelé : https://overpass-api.de/api/interpreter. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `parcel_amenites` | 432131 | 434582 | colonne `parcel_id` (idu cadastral) |
| `spatial_layers kind=amenite` | 15252 | 16747 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=19 |
| `spatial_layers kind=osm_faux_positif` | 6347 | 6858 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=19 |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=19) : **ile**
- `kind:amenite` (clé : géométrie ∩ contour communal) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 742 | 742 | | Bras-Panon | 296 | 298 |
  | Entre-Deux | 129 | 133 | | L'Étang-Salé | 741 | 745 |
  | Petite-Île | 779 | 779 | | La Plaine-des-Palmistes | 296 | 380 |
  | Le Port | 333 | 337 | | La Possession | 785 | 798 |
  | Saint-André | 453 | 464 | | Saint-Benoît | 657 | 666 |
  | Saint-Denis | 2463 | 2917 | | Saint-Joseph | 378 | 379 |
  | Saint-Leu | 193 | 215 | | Saint-Louis | 821 | 815 |
  | Saint-Paul | 1442 | 1457 | | Saint-Pierre | 1480 | 1548 |
  | Saint-Philippe | 156 | 158 | | Sainte-Marie | 460 | 825 |
  | Sainte-Rose | 138 | 141 | | Sainte-Suzanne | 395 | 678 |
  | Salazie | 371 | 477 | | Le Tampon | 1195 | 1241 |
  | Les Trois-Bassins | 91 | 96 | | Cilaos | 451 | 451 |

- `kind:osm_faux_positif` (clé : géométrie ∩ contour communal) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 70 | 70 | | Bras-Panon | 182 | 219 |
  | Entre-Deux | 31 | 31 | | L'Étang-Salé | 148 | 150 |
  | Petite-Île | 59 | 62 | | La Plaine-des-Palmistes | 219 | 225 |
  | Le Port | 464 | 476 | | La Possession | 397 | 437 |
  | Saint-André | 63 | 77 | | Saint-Benoît | 211 | 229 |
  | Saint-Denis | 1046 | 1155 | | Saint-Joseph | 219 | 219 |
  | Saint-Leu | 157 | 169 | | Saint-Louis | 255 | 260 |
  | Saint-Paul | 786 | 811 | | Saint-Pierre | 582 | 624 |
  | Saint-Philippe | 32 | 32 | | Sainte-Marie | 282 | 307 |
  | Sainte-Rose | 39 | 47 | | Sainte-Suzanne | 182 | 202 |
  | Salazie | 133 | 151 | | Le Tampon | 621 | 725 |
  | Les Trois-Bassins | 44 | 52 | | Cilaos | 151 | 154 |


**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `frontend/src/components/fiche/primitives.tsx:279` (parcel_amenites) ; `src/labuse/api/app.py:8973` (amenite) |
| fiche commune | NON | aucun lecteur trouvé |
| couches de la carte | **OUI** | `src/labuse/api/couches_tuyau.py:77` (amenite) |
| filtres | **OUI** | `src/labuse/filtres/sources.py:332` (amenite) |
| outils (menu Outils) | NON | aucun lecteur trouvé |
| exports PDF/Excel | **OUI** | `src/labuse/api/pdf_premium.py:623` (osm_faux_positif) |
| Copilote | **OUI** | `src/labuse/api/fiche_ask.py:99` (parcel_amenites) ; `src/labuse/api/fiche_ask.py:105` (parcel_amenites) |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | **OUI** | `src/labuse/cascade/layers/etage1.py:330` (parcel_amenites) ; `src/labuse/cascade/context.py:56` (parcel_amenites) ; `src/labuse/cascade/context.py:281` (parcel_amenites) … (+10) |
| moteur de faisabilité | NON | aucun lecteur trouvé |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 2 donnée(s) déclarée(s) sur ce réservoir — `equip_osm_couche` (Équipements OSM (couche)) → robinets couche ; `equipements_proximite_liste` (À proximité (équipements)) → robinets fiche.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : fiche_parcelle 1, fiche_commune 1, filtre 1, couche_carte 1, export 1, copilote 1.

**Lue par** : 6 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « OpenStreetMap / Overpass » / « OSM Geofabrik Réunion 25/11/2026 — équipements et emprises » (prod) — local : millésime vide ; prod daté (Geofabrik 25/11/2026).

## C. Doublons

**C1. Doublon de source** : OUI — 51, 75, 94 lisent la même base OSM (Overpass / Geofabrik).

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `parcel_amenites` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.
- `spatial_layers kind=amenite` — identiques (géométrie+subtype+name+attrs) : local **5200** / prod **5994** ; même géométrie+subtype (attrs différents) : local 5393 / prod 6016 ; commune renseignée ≠ géométrie : local **5398** / prod **6001** ; commune NULL : local 0 / prod 0 ; data_source_id NULL : local 0 / prod 0.
- `spatial_layers kind=osm_faux_positif` — identiques (géométrie+subtype+name+attrs) : local **1893** / prod **2065** ; même géométrie+subtype (attrs différents) : local 1894 / prod 2066 ; commune renseignée ≠ géométrie : local **1883** / prod **2055** ; commune NULL : local 0 / prod 0 ; data_source_id NULL : local 0 / prod 0.

## Verdict de la fiche

**À CORRIGER**

- [propreté] millésime vide en local
- [propreté] kind=amenite : 5200 ligne(s) strictement identique(s) en local / 5994 en prod — effet client : aucun compteur client sommant ces lignes sans DISTINCT identifié — à confirmer (NON VÉRIFIÉ)
- [propreté] kind=amenite : 5398 (local) / 6001 (prod) ligne(s) dont la colonne commune ne correspond pas à la géométrie — fausse les comptages par commune si cette colonne est lue ; cause vue sur échantillon (cimetières) : ingestion par bbox de commune, l'objet voisin est inséré sous la commune demandée
- [propreté] kind=osm_faux_positif : 1893 ligne(s) strictement identique(s) en local / 2065 en prod — effet client : aucun compteur client sommant ces lignes sans DISTINCT identifié — à confirmer (NON VÉRIFIÉ)
- [propreté] kind=osm_faux_positif : 1883 (local) / 2055 (prod) ligne(s) dont la colonne commune ne correspond pas à la géométrie — fausse les comptages par commune si cette colonne est lue ; cause vue sur échantillon (cimetières) : ingestion par bbox de commune, l'objet voisin est inséré sous la commune demandée

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
