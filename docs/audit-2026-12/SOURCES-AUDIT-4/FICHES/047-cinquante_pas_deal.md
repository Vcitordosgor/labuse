# Fiche 47 — 50 pas géométriques — limite haute (DEAL)

**Statut** `connecte` · **slug réservoir** `cinquante_pas_deal` · **catégorie** reglement · **producteur déclaré** DEAL Réunion (Lizmap) · **accès** WFS/GeoJSON
URL documentation : https://deal974.lizmap.com/cartes/  
URL endpoint : https://deal974.lizmap.com/cartes/index.php/lizmap/service?repository=00cartogenerale&project=deal_reunion  
Nature registre : `propre` · tables déclarées : `spatial_layers` · couches (kind) : `cinquante_pas`

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | cadastre 1877 (géoréf. 2012/1950) | Limite historique des 50 pas, WFS DEAL au 26/11/2026 |
| horizon de la donnée (`source_horizon_at`) | — | — |
| dernière ingestion (`last_sync_at`) | — | 2026-11-26 22:25:49 |
| mode de remplissage / cadence prévue chez nous | one_shot / — (365 j) | one_shot / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `spatial_layers kind=cinquante_pas` created_at min/max = 2026-07-10 / 2026-07-10 | `spatial_layers kind=cinquante_pas` created_at min/max = 2026-11-26 / 2026-11-26 |

**Producteur, vérifié en ligne le 2026-12-06** (NON VÉRIFIÉ) : couche WMS LIMITE_HA Limite haute des 50 pas géométriques (numérisée cadastre 1877, géoréférencée orthophotos 2012 et 1950)  
Date/millésime publié : NON VÉRIFIÉ · Cadence du producteur : figée (aucune date de publication ni cadence indiquée)  
Preuve : https://deal974.lizmap.com/cartes/index.php/lizmap/service?repository=00cartogenerale&project=deal_reunion&SERVICE=WMS&REQUEST=GetCapabilities  
Lu sur la page : Service WMS répond (GetCapabilities 1.3.0), abstract : La limite haute des 50 pas a été numérisée à partir du cadastre de 1877 puis géoréférencée sur les orthophotos de 2012 et 1950, aucune date de publication ou de mise à jour publiée

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `entete`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 52-8ab5b0e699b930d5b6ac4158dde30eb11b298a58 », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `ok` ; ingestion ONE-SHOT à la main (`labuse ingest-…`), aucune relance planifiée.

**Verdict fraîcheur — LOCAL : À JOUR (donnée historique figée, aucune nouvelle version)**  
**Verdict fraîcheur — PROD : À JOUR**  
**Écart local ↔ prod** : millésime : local « cadastre 1877 (géoréf. 2012/1950) » ≠ prod « Limite historique des 50 pas, WFS DEAL au 26/11/2026 »; last_sync : local « — » ≠ prod « 2026-11-26 22:25:49.191371+04 »; kind `cinquante_pas` : 163 lignes local / 25 prod.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : couche `cinquante_pas` → `src/labuse/ingestion/layers_ingest.py` KIND_SOURCE (source déclarée « 50 pas géométriques — limite haute (DEAL) »).
URL/fichier appelé : https://deal974.lizmap.com/cartes/index.php/lizmap/service?repository=00cartogenerale&project=deal_reunion. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `spatial_layers kind=cinquante_pas` | 163 | 25 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=47 |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=47) : **certaines** — exceptions déclarées : cinquante_pas: Cilaos, Entre-Deux, La Plaine-des-Palmistes, Salazie, Le Tampon
- `kind:cinquante_pas` (clé : géométrie ∩ contour communal) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 2 | 3 | | Bras-Panon | 12 | 3 |
  | Entre-Deux **0** | 0 | 0 | | L'Étang-Salé | 1 | 2 |
  | Petite-Île | 4 | 3 | | La Plaine-des-Palmistes **0** | 0 | 0 |
  | Le Port | 4 | 2 | | La Possession | 6 | 4 |
  | Saint-André | 7 | 2 | | Saint-Benoît | 20 | 3 |
  | Saint-Denis | 19 | 7 | | Saint-Joseph | 18 | 2 |
  | Saint-Leu | 2 | 3 | | Saint-Louis | 4 | 2 |
  | Saint-Paul *faible* | 1 | 2 | | Saint-Pierre | 18 | 3 |
  | Saint-Philippe | 17 | 1 | | Sainte-Marie | 29 | 3 |
  | Sainte-Rose | 17 | 2 | | Sainte-Suzanne | 8 | 3 |
  | Salazie **0** | 0 | 0 | | Le Tampon **0** | 0 | 0 |
  | Les Trois-Bassins | 1 | 3 | | Cilaos **0** | 0 | 0 |
  Communes à 0 couvertes par une exception déclarée : Entre-Deux, La Plaine-des-Palmistes, Salazie, Le Tampon, Cilaos.


**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/api/servitudes.py:39` (cinquante_pas) ; `src/labuse/api/servitudes.py:899` (cinquante_pas) ; `src/labuse/api/served_cascade.py:176` (cinquante_pas) |
| fiche commune | NON | aucun lecteur trouvé |
| couches de la carte | NON | aucun lecteur trouvé |
| filtres | NON | aucun lecteur trouvé |
| outils (menu Outils) | **OUI** (1 outil(s)) | Assemblage — `src/labuse/assemblage.py:270` |
| exports PDF/Excel | **OUI** | `src/labuse/flash/data.py:68` (cinquante_pas) ; `src/labuse/flash/data.py:444` (cinquante_pas) ; `src/labuse/api/pdf_premium.py:611` (cinquante_pas) |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | **OUI** | `src/labuse/cascade/layers/etage1.py:195` (cinquante_pas) |
| moteur de faisabilité | **OUI** | `src/labuse/faisabilite/db.py:196` (cinquante_pas) ; `src/labuse/faisabilite/db.py:407` (cinquante_pas) ; `src/labuse/faisabilite/db.py:475` (cinquante_pas) … (+2) |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 1 donnée(s) déclarée(s) sur ce réservoir — `cinquante_pas_couche` (50 pas géométriques (couche)) → robinets couche.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : outil 1, couche_carte 1.

**Lue par** : 5 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « 50 pas géométriques — limite haute (DEAL) » / « Limite historique des 50 pas, WFS DEAL au 26/11/2026 » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : aucune autre ligne `data_sources` avec le même producteur, la même URL ou le même jeu (vérifié sur les 130 lignes : URL endpoint/documentation, `alias_de`, nom du jeu).

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `spatial_layers kind=cinquante_pas` — identiques (géométrie+subtype+name+attrs) : local **0** / prod **0** ; même géométrie+subtype (attrs différents) : local 0 / prod 0 ; commune renseignée ≠ géométrie : local **0** / prod **0** ; commune NULL : local 163 / prod 25 ; data_source_id NULL : local 0 / prod 0.

## Verdict de la fiche

**SAINE**

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
