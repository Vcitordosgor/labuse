# Fiche 22 — IGN BD CARTO V5 — occupation du sol

**Statut** `connecte` · **slug réservoir** `bd_carto_ocs` · **catégorie** occupation_sol · **producteur déclaré** IGN / Géoplateforme · **accès** WFS
URL documentation : https://geoservices.ign.fr/ocsge  
URL endpoint : https://data.geopf.fr/wfs/ows  
Nature registre : `propre` · tables déclarées : `spatial_layers` · couches (kind) : `ocs_ge`

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | BD CARTO V5 — édition non datée ; Saint-Paul | BD CARTO® V5 — occupation du sol (IGN, proxy) |
| horizon de la donnée (`source_horizon_at`) | — | — |
| dernière ingestion (`last_sync_at`) | 2026-12-05 11:30:10 | — |
| mode de remplissage / cadence prévue chez nous | one_shot / — (365 j) | one_shot / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `spatial_layers kind=ocs_ge` created_at min/max = 2026-06-28 / 2026-12-05 | `spatial_layers kind=ocs_ge` created_at min/max = 2026-06-28 / 2026-06-29 |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : BDCARTO_5-1_TOUSTHEMES_SHP et GPKG_RGR92UTM40S_D974_2026-03-15  
Date/millésime publié : 2026-03-15 · Cadence du producteur : fréquence non énoncée - éditions D974 listées : 2022-03-15, 2023-03-15, 2024-03-15, 2024-09-15, 2025-03-15, 2025-09-15, 2026-03-15  
Preuve : https://data.geopf.fr/telechargement/resource/BDCARTO?zone=D974  
Lu sur la page : Flux de téléchargement Géoplateforme : 14 entrées D974, dernière édition BD CARTO v5-1 du 2026-03-15 (plage globale 2021-05-10 à 2026-03-15), geoservices.ign.fr/bdcarto et /ocsge redirigent vers cartes.gouv.fr (page JS vide), OCS GE D974 : 2017-01-01, 2022-01-01 et DIFF 2017-2022 édition 2025-04-10

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `api`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 2026-11-06T00:00:00+00:00 », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `ok` ; ingestion ONE-SHOT à la main (`labuse ingest-…`), aucune relance planifiée.

**Verdict fraîcheur — LOCAL : INVÉRIFIABLE — édition non enregistrée (« non datée ; Saint-Paul »), dernière édition BD CARTO D974 2026-03-15**  
**Verdict fraîcheur — PROD : INVÉRIFIABLE — édition non enregistrée**  
**Écart local ↔ prod** : millésime : local « BD CARTO V5 — édition non datée ; Saint-Paul » ≠ prod « BD CARTO® V5 — occupation du sol (IGN, proxy) »; last_sync : local « 2026-12-05 11:30:10.950424+04 » ≠ prod « — »; kind `ocs_ge` : 1647 lignes local / 1643 prod.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : couche `ocs_ge` → `src/labuse/ingestion/layers_ingest.py` KIND_SOURCE (source déclarée « IGN BD CARTO V5 — occupation du sol »).
URL/fichier appelé : https://data.geopf.fr/wfs/ows. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `spatial_layers kind=ocs_ge` | 1647 | 1643 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=22 |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=22) : **non déclarée au registre labuse.couverture**
- `kind:ocs_ge` (clé : géométrie ∩ contour communal) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 37 | 35 | | Bras-Panon | 44 | 43 |
  | Entre-Deux | 40 | 40 | | L'Étang-Salé | 55 | 54 |
  | Petite-Île | 63 | 63 | | La Plaine-des-Palmistes | 37 | 37 |
  | Le Port | 19 | 19 | | La Possession | 79 | 77 |
  | Saint-André | 61 | 60 | | Saint-Benoît | 129 | 129 |
  | Saint-Denis | 102 | 101 | | Saint-Joseph | 150 | 150 |
  | Saint-Leu | 93 | 90 | | Saint-Louis | 100 | 98 |
  | Saint-Paul | 218 | 214 | | Saint-Pierre | 139 | 139 |
  | Saint-Philippe | 36 | 36 | | Sainte-Marie | 68 | 67 |
  | Sainte-Rose | 82 | 82 | | Sainte-Suzanne | 73 | 73 |
  | Salazie | 54 | 52 | | Le Tampon | 151 | 151 |
  | Les Trois-Bassins | 36 | 33 | | Cilaos | 74 | 71 |


**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/api/served_cascade.py:174` (ocs_ge) ; `frontend/src/components/fiche/Fiche.tsx:1983` (ocs_ge) |
| fiche commune | NON | aucun lecteur trouvé |
| couches de la carte | NON | aucun lecteur trouvé |
| filtres | NON | aucun lecteur trouvé |
| outils (menu Outils) | **OUI** (1 outil(s)) | api/moteurs.py (Assemblage / Communes) — `src/labuse/api/moteurs.py:912` |
| exports PDF/Excel | **OUI** | `src/labuse/api/export_commun.py:126` (ocs_ge) ; `src/labuse/api/pdf_premium.py:618` (ocs_ge) |
| Copilote | **OUI** | `src/labuse/api/fiche_ask.py:154` (ocs_ge) |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | **OUI** | `src/labuse/cascade/layers/phase1.py:1053` (ocs_ge) |
| moteur de faisabilité | NON | aucun lecteur trouvé |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : **aucune donnée déclarée sur ce réservoir** (`registre/donnees.py`).

**Lue par** : 5 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « IGN BD CARTO V5 — occupation du sol » / « BD CARTO® V5 — occupation du sol (IGN, proxy) » (prod) — le millésime LOCAL dit « Saint-Paul » alors que la couche couvre l'île (comptes par commune ci-dessus) — étiquette fausse en local ; prod correcte.

## C. Doublons

**C1. Doublon de source** : OUI — proxy ajouté faute d'OCS GE ; OCS GE 2.0 D974 est désormais ingéré (fiche 144) : deux occupations du sol au catalogue.

**C2. Doublon de branchement** : OUI — occupation du sol lue via kind `ocs_ge` (BD CARTO, 22) et via `ocsge_sol` (OCS GE 2.0, 144) : classes et millésimes différents (2026-03 vs 2022).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `spatial_layers kind=ocs_ge` — identiques (géométrie+subtype+name+attrs) : local **0** / prod **0** ; même géométrie+subtype (attrs différents) : local 4 / prod 0 ; commune renseignée ≠ géométrie : local **594** / prod **594** ; commune NULL : local 0 / prod 0 ; data_source_id NULL : local 0 / prod 0.

## Verdict de la fiche

**À CORRIGER**

- [propreté] édition non enregistrée local et prod ; « Saint-Paul » en local
- [propreté] kind=ocs_ge : 594 (local) / 594 (prod) ligne(s) dont la colonne commune ne correspond pas à la géométrie — fausse les comptages par commune si cette colonne est lue ; cause vue sur échantillon (cimetières) : ingestion par bbox de commune, l'objet voisin est inséré sous la commune demandée

**À trancher par Vic** : OCS GE 2.0 D974 est désormais ingéré (fiche 144) : le PROXY BD CARTO (ajouté faute d'OCS GE) a-t-il encore une raison d'être ?

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
