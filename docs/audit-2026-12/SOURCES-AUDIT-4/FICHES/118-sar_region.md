# Fiche 118 — SAR — schéma d'aménagement régional (Région/DEAL)

**Statut** `partenariat_requis` · **slug réservoir** `sar_region` · **catégorie** urbanisme · **producteur déclaré** Région Réunion (élaboration) / État (décret 22/11/2011) · **accès** WMS (image seule)
URL documentation : https://www.reunion.developpement-durable.gouv.fr/schema-d-amenagement-regional-sar-r76.html  
URL endpoint : https://sextant.ifremer.fr/services/wms/polmar_reunion  
Note registre (`registre/tables.py`) : réservoir LOGIQUE sur le proxy kind sar (doctrine D2 : zéro effet, divergence en warning) — couche SIG officielle demandée à la Région (lot 7), rappel sentinelle 180 j (SOURCES-1 lot 4)
Nature registre : `logique` · tables déclarées : `spatial_layers` · couches (kind) : `sar`

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | couche SIG officielle NON diffusée (recherche 07/09/2026) | couche SIG officielle NON diffusée (recherche 07/09/2026) |
| horizon de la donnée (`source_horizon_at`) | — | — |
| dernière ingestion (`last_sync_at`) | — | — |
| mode de remplissage / cadence prévue chez nous | absente / — (— j) | absente / — (— j) |
| statut fraîcheur calculé (`fraicheur_statut`) | — | — |
| date réelle des données (max des colonnes date des tables alimentées) | `spatial_layers kind=sar` created_at min/max = 2026-06-28 / 2026-06-29 | `spatial_layers kind=sar` created_at min/max = 2026-06-28 / 2026-06-29 |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : hub sans donnée SIG : sar.regionreunion.com indique « le SAR a été arrêté par la Présidente de Région », documents « soumis à avis des Personnes Publiques Associées (PPA) », « En 2027, à la suite de cette consultation PPA, une enquête publique sera mise en place » , aucun téléchargement SIG , data.regionreunion.com : 0 jeu SAR sur 285 , Sextant polmar_reunion : seule couche « Espaces remarquables du littoral (SAR) » DCE_POLMAR_RUN_ERLAP_SAR2010_P, DateOfLastRevision 2017-01-01  
Date/millésime publié : NON VÉRIFIÉ (aucune date d'arrêt du projet affichée) · Cadence du producteur : figée côté SIG (couche ERLAP SAR2010 révisée 2017-01-01) , révision du SAR en cours (enquête publique annoncée 2027)  
Preuve : https://sar.regionreunion.com/ + https://sextant.ifremer.fr/services/wms/polmar_reunion?SERVICE=WMS&REQUEST=GetCapabilities + https://data.regionreunion.com/api/explore/v2.1/catalog/datasets?search=aménagement régional&limit=10  
Lu sur la page : sar.regionreunion.com : « En 2027, à la suite de cette consultation PPA, une enquête publique sera mise en place », pas de date d'arrêt ni de carte téléchargeable , Sextant WMS « Polmar La Réunion » MetadataDate/DateOfLastRevision 2017-01-01, couche SAR2010 (millésime déduit du nom seulement) , page DEAL SAR HTTP 403 , planning-de-revision 404

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `rappel`, actif=t) — prod : dernier passage —, vu « — », statut `—` ; local : dernier passage —, statut `—` ; rappel manuel tous les 180 j ; la sentinelle « rappel » ne sonde rien : elle rappelle un geste manuel à échéance ; aucune donnée (chantier / hub / retirée).
→ **AUCUN MÉCANISME automatique** : ni job d'ingestion, ni sonde amont (au mieux un rappel).

**Verdict fraîcheur — LOCAL : SANS OBJET (aucune donnée stockée) (couche SIG non diffusée ; proxy = fiche 15)**  
**Verdict fraîcheur — PROD : SANS OBJET (aucune donnée stockée)**  
**Écart local ↔ prod** : aucun sur les colonnes `data_sources` comparées ni sur les comptes.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : couche `sar` → `src/labuse/ingestion/layers_ingest.py` KIND_SOURCE (source déclarée « data.regionreunion.com — Potentiel foncier »).
URL/fichier appelé : https://sextant.ifremer.fr/services/wms/polmar_reunion. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `spatial_layers kind=sar` | 2453 | 2453 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=15 |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=118) : **non déclarée au registre labuse.couverture**
- `kind:sar` (clé : géométrie ∩ contour communal) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 38 | 38 | | Bras-Panon | 54 | 54 |
  | Entre-Deux | 18 | 18 | | L'Étang-Salé | 35 | 35 |
  | Petite-Île | 70 | 70 | | La Plaine-des-Palmistes | 133 | 133 |
  | Le Port | 55 | 55 | | La Possession | 59 | 59 |
  | Saint-André | 121 | 121 | | Saint-Benoît | 118 | 118 |
  | Saint-Denis | 263 | 263 | | Saint-Joseph | 156 | 156 |
  | Saint-Leu | 128 | 128 | | Saint-Louis | 82 | 82 |
  | Saint-Paul | 303 | 303 | | Saint-Pierre | 175 | 175 |
  | Saint-Philippe | 56 | 56 | | Sainte-Marie | 122 | 122 |
  | Sainte-Rose | 49 | 49 | | Sainte-Suzanne | 55 | 55 |
  | Salazie | 57 | 57 | | Le Tampon | 235 | 235 |
  | Les Trois-Bassins | 51 | 51 | | Cilaos | 31 | 31 |


**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/api/resume.py:65` (sar) ; `src/labuse/api/resume.py:108` (sar) ; `src/labuse/api/served_cascade.py:173` (sar) … (+2) |
| fiche commune | NON | aucun lecteur trouvé |
| couches de la carte | NON | aucun lecteur trouvé |
| filtres | NON | aucun lecteur trouvé |
| outils (menu Outils) | NON | aucun lecteur trouvé |
| exports PDF/Excel | **OUI** | `src/labuse/exports/robinet_fiche.py:359` (sar) ; `src/labuse/api/export_commun.py:126` (sar) ; `src/labuse/api/export_commun.py:153` (sar) … (+1) |
| Copilote | **OUI** | `src/labuse/ai/agent.py:100` (sar) |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | **OUI** | `src/labuse/cascade/layers/phase1.py:164` (sar) |
| moteur de faisabilité | NON | aucun lecteur trouvé |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 1 donnée(s) déclarée(s) sur ce réservoir — `sar_divergence` (Divergence SAR (indication)) → robinets fiche.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : couche_carte 1.

**Lue par** : 4 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « SAR — schéma d'aménagement régional (Région/DEAL) » / « couche SIG officielle NON diffusée (recherche 07/09/2026) » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : PARTIEL — le kind `sar` est rempli par le proxy Potentiel foncier (fiche 15/9), la source SAR officielle n'a aucune donnée.

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `spatial_layers kind=sar` — identiques (géométrie+subtype+name+attrs) : local **0** / prod **0** ; même géométrie+subtype (attrs différents) : local 0 / prod 0 ; commune renseignée ≠ géométrie : local **34** / prod **34** ; commune NULL : local 0 / prod 0 ; data_source_id NULL : local 0 / prod 0.

## Verdict de la fiche

**À CORRIGER**

- [propreté] kind=sar : 34 (local) / 34 (prod) ligne(s) dont la colonne commune ne correspond pas à la géométrie — fausse les comptages par commune si cette colonne est lue ; cause vue sur échantillon (cimetières) : ingestion par bbox de commune, l'objet voisin est inséré sous la commune demandée

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
