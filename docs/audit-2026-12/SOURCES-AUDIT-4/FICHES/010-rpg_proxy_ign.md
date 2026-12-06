# Fiche 10 — RPG — déclarations agricoles (IGN/ASP)

**Statut** `connecte` · **slug réservoir** `rpg_proxy_ign` · **catégorie** agricole · **producteur déclaré** DAAF (propre non public) · proxy RPG/IGN · **accès** WFS
URL documentation : https://geoservices.ign.fr/services-geoplateforme-diffusion  
URL endpoint : https://data.geopf.fr/wfs/ows  
Note registre (`registre/tables.py`) : SOURCES-1 lot 2 : code_cultu servi (CSA canne 12 464/38 460) — couche carte « Cultures déclarées » + cascade zone A/canne
Nature registre : `propre` · tables déclarées : `spatial_layers` · couches (kind) : `safer`

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | proxy RPG.LATEST (IGN) — campagne 2024 (data.gouv RPG-R) | proxy RPG.LATEST (IGN) — campagne 2024 (data.gouv RPG-R) |
| horizon de la donnée (`source_horizon_at`) | 2024-12-31 | 2024-12-31 |
| dernière ingestion (`last_sync_at`) | 2026-12-05 11:08:57 | — |
| mode de remplissage / cadence prévue chez nous | en_direct / — (— j) | en_direct / — (— j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `spatial_layers kind=safer` created_at min/max = 2026-10-11 / 2026-10-11 | `spatial_layers kind=safer` created_at min/max = 2026-10-11 / 2026-10-11 |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : RPG 4.0 La Réunion campagne 2025 disponible au téléchargement (RPG_4-0__GPKG_RGR92UTM40S_R04_2025-01-01), jeu national data.gouv last_modified 2026-09-29, WFS Géoplateforme : espaces de noms RPG.2010 à RPG.2024 + RPG.LATEST  
Date/millésime publié : 2025-01-01 (campagne 2025, téléchargement), WFS énumère jusqu'à RPG.2024 (contenu de RPG.LATEST non vérifié) · Cadence du producteur : annuelle (frequency annual sur data.gouv)  
Preuve : https://data.geopf.fr/telechargement/resource/RPG?page=35 + https://www.data.gouv.fr/api/1/datasets/registre-parcellaire-graphique-rpg-contours-des-parcelles-et-ilots-culturaux-et-leur-groupe-de-cultures-majoritaire/ + https://data.geopf.fr/wfs/ows?SERVICE=WFS&REQUEST=GetCapabilities&VERSION=2.0.0  
Lu sur la page : Flux IGN page 35/35 : « RPG_4-0__GPKG_RGR92UTM40S_R04_2025-01-01 » et « RPG_4-0__GPKG_RGR92UTM40S_R04_2024-01-01 » , data.gouv RPG last_modified 2026-09-29 frequency annual, ressource « LANDUSE.AGRICULTURE2024 » et métadonnées « Edition 2025 » , GetCapabilities WFS liste RPG.2010 à RPG.2024 et RPG.LATEST , geoservices.ign.fr/services-geoplateforme-diffusion redirige vers cartes.gouv.fr (« Modifié le 4 mars 2026 », sans mention RPG)

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `api`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 2026-09-29T00:00:00+00:00 », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `ok` ; lecture en direct de l'API à la requête (pas de stock).

**Verdict fraîcheur — LOCAL : À JOUR du flux WFS lu (RPG.LATEST = campagne 2024) — EN RETARD (1 campagne : RPG 2025 publié en téléchargement 2025-01-01, le WFS Géoplateforme ne l'énumère pas)**  
**Verdict fraîcheur — PROD : idem local (même flux)**  
**Écart local ↔ prod** : last_sync : local « 2026-12-05 11:08:57.111916+04 » ≠ prod « — ».

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : aucune table ni couche déclarée (voir statut et note registre).
URL/fichier appelé : https://data.geopf.fr/wfs/ows. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `spatial_layers kind=safer` | 38897 | 38897 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=10 |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=10) : **certaines, communes_a_plu**
- `kind:safer` (clé : géométrie ∩ contour communal) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 801 | 801 | | Bras-Panon | 1475 | 1475 |
  | Entre-Deux | 249 | 249 | | L'Étang-Salé | 904 | 904 |
  | Petite-Île | 3052 | 3052 | | La Plaine-des-Palmistes | 534 | 534 |
  | Le Port *faible* | 19 | 19 | | La Possession | 191 | 191 |
  | Saint-André | 1235 | 1235 | | Saint-Benoît | 3646 | 3646 |
  | Saint-Denis | 362 | 362 | | Saint-Joseph | 3437 | 3437 |
  | Saint-Leu | 1888 | 1888 | | Saint-Louis | 2801 | 2801 |
  | Saint-Paul | 2524 | 2524 | | Saint-Pierre | 3619 | 3619 |
  | Saint-Philippe | 787 | 787 | | Sainte-Marie | 775 | 775 |
  | Sainte-Rose | 1182 | 1182 | | Sainte-Suzanne | 1780 | 1780 |
  | Salazie | 1604 | 1604 | | Le Tampon | 5617 | 5617 |
  | Les Trois-Bassins | 704 | 704 | | Cilaos | 119 | 119 |


**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/api/resume.py:46` (safer) ; `src/labuse/api/served_cascade.py:173` (safer) ; `src/labuse/api/app.py:63` (safer) … (+1) |
| fiche commune | NON | aucun lecteur trouvé |
| couches de la carte | NON | aucun lecteur trouvé |
| filtres | **OUI** | `src/labuse/filtres/sources.py:689` (safer) |
| outils (menu Outils) | NON | aucun lecteur trouvé |
| exports PDF/Excel | **OUI** | `src/labuse/api/export_commun.py:126` (safer) ; `src/labuse/api/pdf_premium.py:608` (safer) |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | **OUI** | `src/labuse/cascade/layers/phase1.py:604` (safer) |
| moteur de faisabilité | **OUI** | `src/labuse/faisabilite/db.py:56` (safer) ; `src/labuse/faisabilite/db.py:2136` (safer) |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 1 donnée(s) déclarée(s) sur ce réservoir — `rpg_couche` (Cultures déclarées — RPG (couche)) → robinets couche.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : filtre 1, couche_carte 1.

**Lue par** : 5 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « RPG — déclarations agricoles (IGN/ASP) » / « proxy RPG.LATEST (IGN) — campagne 2024 (data.gouv RPG-R) » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : PARTIEL — proxy du zonage SAFER ; le kind `safer_preemption` (fantôme F-03, famille source_id=10) est dérivé des zones A/N du PLU.

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `spatial_layers kind=safer` — identiques (géométrie+subtype+name+attrs) : local **16004** / prod **16004** ; même géométrie+subtype (attrs différents) : local 16004 / prod 16004 ; commune renseignée ≠ géométrie : local **15842** / prod **15842** ; commune NULL : local 0 / prod 0 ; data_source_id NULL : local 0 / prod 0.

## Verdict de la fiche

**À CORRIGER**

- [propreté] kind=safer : 16004 ligne(s) strictement identique(s) en local / 16004 en prod — effet client : aucun compteur client sommant ces lignes sans DISTINCT identifié — à confirmer (NON VÉRIFIÉ)
- [propreté] kind=safer : 15842 (local) / 15842 (prod) ligne(s) dont la colonne commune ne correspond pas à la géométrie — fausse les comptages par commune si cette colonne est lue ; cause vue sur échantillon (cimetières) : ingestion par bbox de commune, l'objet voisin est inséré sous la commune demandée

**À trancher par Vic** : basculer le proxy RPG sur le GPKG téléchargeable (campagne 2025) ou rester sur le WFS (2024) ?

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
