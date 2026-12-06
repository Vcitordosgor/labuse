# Fiche 111 — Ravines — domaine public fluvial (DEAL Carmen)

**Statut** `connecte` · **slug réservoir** `deal_dpf_dpe` · **catégorie** risques · **producteur déclaré** DEAL Réunion (Lizmap — deal974.lizmap.com) · **accès** WFS/GeoJSON
URL documentation : https://www.reunion.developpement-durable.gouv.fr/domaine-public-fluvial-dpf-et-domaine-prive-de-l-a285.html  
URL endpoint : https://deal974.lizmap.com/cartes/index.php/lizmap/service?repository=00cartogenerale&project=deal_reunion  
Note registre (`registre/tables.py`) : le DPE (domaine privé de l'État) n'est pas diffusé — demande DEAL (lot 7)
Nature registre : `propre` · tables déclarées : `spatial_layers` · couches (kind) : `dpf`

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | DPF arrêté 06-3077 du 21/08/2006 — 275 tronçons + 6 plans | DPF arrêté 06-3077 du 21/08/2006 — 275 tronçons + 6 plans |
| horizon de la donnée (`source_horizon_at`) | 2006-08-21 | 2006-08-21 |
| dernière ingestion (`last_sync_at`) | — | — |
| mode de remplissage / cadence prévue chez nous | job_sur_clic / — (365 j) | job_sur_clic / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `spatial_layers kind=dpf` created_at min/max = 2026-10-27 / 2026-10-27 | `spatial_layers kind=dpf` created_at min/max = 2026-10-27 / 2026-10-27 |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : service Lizmap DEAL « Couches SIG mises à disposition par la DEAL Réunion » : couches Cours_d_eau_DPF et Plan_d_eau_DPF, abstract cite l'arrêté n°06-4709/SG/DRCTCV du 26 décembre 2006 , aucune date de mise à jour de couche publiée  
Date/millésime publié : 2006-12-26 (date de l'arrêté cité, pas de date de publication) · Cadence du producteur : NON VÉRIFIÉ (GetCapabilities sans date de màj, page DEAL 403)  
Preuve : https://deal974.lizmap.com/cartes/index.php/lizmap/service?repository=00cartogenerale&project=deal_reunion&SERVICE=WMS&REQUEST=GetCapabilities  
Lu sur la page : GetCapabilities WMS 1.3.0 : « Cours d'eau et Plans d'eau identifiés en tant que Domaine public fluvial de l'Etat à la Réunion » arrêté du 26 décembre 2006 (le local cite 06-3077 du 21/08/2006 : écart à vérifier) , aucune couche « ravine » , page doc DEAL www.reunion.developpement-durable.gouv.fr HTTP 403 , instance Lizmap 3.9.13 (metadata date 2026-11-23)

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `entete`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 52-8ab5b0e699b930d5b6ac4158dde30eb11b298a58 », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `ok` ; injection « sur clic » (classe B : geste admin à la demande), aucune relance planifiée.

**Verdict fraîcheur — LOCAL : INVÉRIFIABLE — base cite l'arrêté 06-3077 du 21/08/2006 ; le service Lizmap DEAL cite un arrêté du 26/12/2006 (référence différente)**  
**Verdict fraîcheur — PROD : INVÉRIFIABLE (idem)**  
**Écart local ↔ prod** : aucun sur les colonnes `data_sources` comparées ni sur les comptes.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : aucune table ni couche déclarée (voir statut et note registre).
URL/fichier appelé : https://deal974.lizmap.com/cartes/index.php/lizmap/service?repository=00cartogenerale&project=deal_reunion. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `spatial_layers kind=dpf` | 281 | 281 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=111 |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=111) : **ile**
- `kind:dpf` (clé : géométrie ∩ contour communal) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 9 | 9 | | Bras-Panon | 26 | 26 |
  | Entre-Deux | 9 | 9 | | L'Étang-Salé | 15 | 15 |
  | Petite-Île | 9 | 9 | | La Plaine-des-Palmistes | 7 | 7 |
  | Le Port | 2 | 2 | | La Possession | 16 | 16 |
  | Saint-André | 7 | 7 | | Saint-Benoît | 43 | 43 |
  | Saint-Denis | 30 | 30 | | Saint-Joseph | 28 | 28 |
  | Saint-Leu | 2 | 2 | | Saint-Louis | 18 | 18 |
  | Saint-Paul | 23 | 23 | | Saint-Pierre | 11 | 11 |
  | Saint-Philippe | 2 | 2 | | Sainte-Marie | 15 | 15 |
  | Sainte-Rose | 7 | 7 | | Sainte-Suzanne | 22 | 22 |
  | Salazie | 15 | 15 | | Le Tampon | 13 | 13 |
  | Les Trois-Bassins | 2 | 2 | | Cilaos | 15 | 15 |


**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/api/servitudes.py:51` (dpf) ; `src/labuse/api/servitudes.py:304` (dpf) ; `src/labuse/api/servitudes.py:899` (dpf) |
| fiche commune | NON | aucun lecteur trouvé |
| couches de la carte | NON | aucun lecteur trouvé |
| filtres | **OUI** | `src/labuse/filtres/sources.py:629` (dpf) |
| outils (menu Outils) | **OUI** (1 outil(s)) | Assemblage — `src/labuse/assemblage.py:264` |
| exports PDF/Excel | **OUI** | `src/labuse/exports/builder.py:395` (dpf) |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | **OUI** | `src/labuse/cascade/layers/phase1.py:854` (dpf) ; `src/labuse/cascade/layers/phase1.py:861` (dpf) ; `src/labuse/cascade/context.py:178` (dpf) … (+1) |
| moteur de faisabilité | **OUI** | `src/labuse/faisabilite/db.py:190` (dpf) ; `src/labuse/faisabilite/db.py:401` (dpf) ; `src/labuse/faisabilite/db.py:418` (dpf) … (+7) |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 1 donnée(s) déclarée(s) sur ce réservoir — `dpf_couche` (Ravines et reculs — DPF (couche)) → robinets couche.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : outil 1, filtre 1, couche_carte 1.

**Lue par** : 6 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « Ravines — domaine public fluvial (DEAL Carmen) » / « DPF arrêté 06-3077 du 21/08/2006 — 275 tronçons + 6 plans » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : aucune autre ligne `data_sources` avec le même producteur, la même URL ou le même jeu (vérifié sur les 130 lignes : URL endpoint/documentation, `alias_de`, nom du jeu).

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `spatial_layers kind=dpf` — identiques (géométrie+subtype+name+attrs) : local **0** / prod **0** ; même géométrie+subtype (attrs différents) : local 0 / prod 0 ; commune renseignée ≠ géométrie : local **0** / prod **0** ; commune NULL : local 281 / prod 281 ; data_source_id NULL : local 0 / prod 0.

## Verdict de la fiche

**SAINE**

**À trancher par Vic** : DPF : quel arrêté fait foi (06-3077 du 21/08/2006 en base, 26/12/2006 au GetCapabilities DEAL) ?

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
