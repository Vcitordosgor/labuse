# Fiche 28 — Cerema / GéoLittoral — indicateur d'érosion côtière

**Statut** `connecte` · **slug réservoir** `erosion_cotiere_geolittoral` · **catégorie** risques · **producteur déclaré** Cerema / GéoLittoral · **accès** import/SHP
URL documentation : https://www.geolittoral.developpement-durable.gouv.fr/indicateur-national-de-l-erosion-cotiere-a1434.html  
URL endpoint : https://geolittoral.din.developpement-durable.gouv.fr/telechargement/couches_sig/N_evolution_trait_cote_S_reunion_epsg2975_062018_shape.zip  
Nature registre : `propre` · tables déclarées : `spatial_layers` · couches (kind) : `trait_de_cote`

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | millésime 2018 | INEC 2026 · archive Réunion du 23/10/2026 · P0 1950–2020 |
| horizon de la donnée (`source_horizon_at`) | 2018-01-01 | 2026-10-23 |
| dernière ingestion (`last_sync_at`) | — | 2026-11-26 22:28:57 |
| mode de remplissage / cadence prévue chez nous | one_shot / — (365 j) | one_shot / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `spatial_layers kind=trait_de_cote` created_at min/max = 2026-09-14 / 2026-09-14 | `spatial_layers kind=trait_de_cote` created_at min/max = 2026-11-26 / 2026-11-26 |

**Producteur, vérifié en ligne le 2026-12-06** (NON VÉRIFIÉ) : millésime 2018 non confirmable aujourd'hui  
Date/millésime publié : NON VÉRIFIÉ · Cadence du producteur : non énoncée (data.gouv frequency = unknown)  
Preuve : https://www.data.gouv.fr/api/1/datasets/indicateur-national-de-lerosion-cotiere/  
Lu sur la page : geolittoral.developpement-durable.gouv.fr HTTP 403 (page documentation, zip non testé), fiche data.gouv Cerema « Indicateur national de l'érosion côtière » created 2015-12-01, last_modified 2024-12-09, aucune ressource ni millésime indiqué, « évolution de la position du trait de côte sur une durée d'au moins 50 ans »

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `entete`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « "d12d-56fa1dda4702d" », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `ok` ; ingestion ONE-SHOT à la main (`labuse ingest-…`), aucune relance planifiée.

**Verdict fraîcheur — LOCAL : EN RETARD (8 millésimes : local = indicateur 2018 ; la PROD a ingéré l'INEC 2026 (archive Réunion du 23/10/2026) — l'existence du 2026 est prouvée par la prod elle-même)**  
**Verdict fraîcheur — PROD : À JOUR (INEC 2026, archive du 23/10/2026)**  
**Écart local ↔ prod** : millésime : local « millésime 2018 » ≠ prod « INEC 2026 · archive Réunion du 23/10/2026 · P0 1950–2020 »; horizon : local « 2018-01-01 » ≠ prod « 2026-10-23 »; last_sync : local « — » ≠ prod « 2026-11-26 22:28:57.009172+04 »; kind `trait_de_cote` : 24168 lignes local / 4464 prod.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : couche `trait_de_cote` → `src/labuse/ingestion/layers_ingest.py` KIND_SOURCE (source déclarée « Cerema / GéoLittoral — indicateur d'érosion côtière »).
URL/fichier appelé : https://geolittoral.din.developpement-durable.gouv.fr/telechargement/couches_sig/N_evolution_trait_cote_S_reunion_epsg2975_062018_shape.zip. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `spatial_layers kind=trait_de_cote` | 24168 | 4464 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=28 |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=28) : **certaines** — exceptions déclarées : trait_de_cote: Cilaos, Entre-Deux, La Plaine-des-Palmistes, Salazie, Le Tampon
- `kind:trait_de_cote` (clé : géométrie ∩ contour communal) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 72 | 8 | | Bras-Panon | 384 | 64 |
  | Entre-Deux **0** | 0 | 0 | | L'Étang-Salé | 1152 | 188 |
  | Petite-Île | 696 | 60 | | La Plaine-des-Palmistes **0** | 0 | 0 |
  | Le Port | 1008 | 151 | | La Possession | 768 | 110 |
  | Saint-André | 1392 | 225 | | Saint-Benoît | 1680 | 212 |
  | Saint-Denis | 1800 | 249 | | Saint-Joseph | 1680 | 231 |
  | Saint-Leu | 1776 | 211 | | Saint-Louis | 240 | 13 |
  | Saint-Paul | 2664 | 277 | | Saint-Pierre | 1800 | 231 |
  | Saint-Philippe | 2712 | 296 | | Sainte-Marie | 1008 | 138 |
  | Sainte-Rose | 2640 | 315 | | Sainte-Suzanne | 768 | 99 |
  | Salazie **0** | 0 | 0 | | Le Tampon **0** | 0 | 0 |
  | Les Trois-Bassins | 432 | 69 | | Cilaos **0** | 0 | 0 |
  Communes à 0 couvertes par une exception déclarée : Entre-Deux, La Plaine-des-Palmistes, Salazie, Le Tampon, Cilaos.


**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/api/resume.py:45` (trait_de_cote) ; `src/labuse/api/servitudes.py:42` (trait_de_cote) ; `src/labuse/api/servitudes.py:899` (trait_de_cote) … (+3) |
| fiche commune | NON | aucun lecteur trouvé |
| couches de la carte | NON | aucun lecteur trouvé |
| filtres | NON | aucun lecteur trouvé |
| outils (menu Outils) | **OUI** (2 outil(s)) | Gabarit réglementaire — `src/labuse/gabarit/builder.py:407` ; Courrier propriétaire — `src/labuse/courrier_compose.py:22` |
| exports PDF/Excel | **OUI** | `src/labuse/flash/data.py:65` (trait_de_cote) ; `src/labuse/flash/data.py:444` (trait_de_cote) ; `src/labuse/api/pdf_premium.py:614` (trait_de_cote) |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | **OUI** | `src/labuse/cascade/layers/phase1.py:923` (trait_de_cote) ; `src/labuse/scoring/dryrun.py:308` (trait_de_cote) |
| moteur de faisabilité | **OUI** | `src/labuse/faisabilite/db.py:51` (trait_de_cote) ; `src/labuse/faisabilite/db.py:215` (trait_de_cote) ; `src/labuse/faisabilite/db.py:242` (trait_de_cote) |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : **aucune donnée déclarée sur ce réservoir** (`registre/donnees.py`).
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : outil 1, couche_carte 1.

**Lue par** : 5 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « Cerema / GéoLittoral — indicateur d'érosion côtière » / « INEC 2026 · archive Réunion du 23/10/2026 · P0 1950–2020 » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : aucune autre ligne `data_sources` avec le même producteur, la même URL ou le même jeu (vérifié sur les 130 lignes : URL endpoint/documentation, `alias_de`, nom du jeu).

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `spatial_layers kind=trait_de_cote` — identiques (géométrie+subtype+name+attrs) : local **23161** / prod **3** ; même géométrie+subtype (attrs différents) : local 23161 / prod 3 ; commune renseignée ≠ géométrie : local **23140** / prod **1328** ; commune NULL : local 0 / prod 0 ; data_source_id NULL : local 0 / prod 0.

## Verdict de la fiche

**À CORRIGER**

- [fausse un résultat client] LOCAL sert l'érosion côtière 2018 (taux m/an → exclude/flag) alors que l'INEC 2026 existe et est en prod : écart local↔prod sur une règle éliminatoire
- [propreté] kind=trait_de_cote : 23161 ligne(s) strictement identique(s) en local / 3 en prod — effet client : aucun compteur client sommant ces lignes sans DISTINCT identifié — à confirmer (NON VÉRIFIÉ)
- [propreté] kind=trait_de_cote : 23140 (local) / 1328 (prod) ligne(s) dont la colonne commune ne correspond pas à la géométrie — fausse les comptages par commune si cette colonne est lue ; cause vue sur échantillon (cimetières) : ingestion par bbox de commune, l'objet voisin est inséré sous la commune demandée

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
