# Fiche 24 — ABF / Monuments historiques

**Statut** `connecte` · **slug réservoir** `abf_merimee` · **catégorie** patrimoine · **producteur déclaré** Base Mérimée (Ministère Culture) · **accès** REST/GeoJSON
URL documentation : https://www.data.gouv.fr/fr/datasets/5af120e5b595087cfabcde81/  
URL endpoint : https://tabular-api.data.gouv.fr/api/resources/3a52af4a-f9da-4dcc-8110-b07774dfb3bc/data/  
Nature registre : `propre` · tables déclarées : `spatial_layers` · couches (kind) : `abf`

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | Export POP/Mérimée du 03/12/2026 (dates par notice) | Mérimée, extrait des monuments 974 du 26/11/2026 |
| horizon de la donnée (`source_horizon_at`) | 2026-12-03 | — |
| dernière ingestion (`last_sync_at`) | 2026-12-05 10:07:26 | 2026-11-26 22:25:49 |
| mode de remplissage / cadence prévue chez nous | one_shot / — (365 j) | one_shot / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `spatial_layers kind=abf` created_at min/max = 2026-12-05 / 2026-12-05 | `spatial_layers kind=abf` created_at min/max = 2026-07-05 / 2026-11-26 |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : Jeu data.gouv « Immeubles protégés au titre des Monuments Historiques » ressource csv du 2026-12-03T02:16:55  
Date/millésime publié : 2026-12-03 · Cadence du producteur : hebdomadaire (frequency = weekly)  
Preuve : https://www.data.gouv.fr/api/1/datasets/5af120e5b595087cfabcde81/  
Lu sur la page : last_modified 2026-12-03T02:16:55, last_update 2026-12-03T02:16:55, frequency weekly, ressource unique liste-des-immeubles-proteges-au-titre-des-monuments-historiques.csv - API data.culture.gouv.fr redirige (301) vers culture.data.gouv.fr dont les metas n'ont pas pu être lues (page JS)

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `api`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 2026-12-03T02:16:55+00:00 », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `ok` ; ingestion ONE-SHOT à la main (`labuse ingest-…`), aucune relance planifiée.

**Verdict fraîcheur — LOCAL : À JOUR (export POP du 03/12/2026 = dernière ressource hebdo)**  
**Verdict fraîcheur — PROD : À JOUR (cadence prévue 365 j) — extrait du 26/11/2026, 1 publication hebdo derrière**  
**Écart local ↔ prod** : millésime : local « Export POP/Mérimée du 03/12/2026 (dates par notice) » ≠ prod « Mérimée, extrait des monuments 974 du 26/11/2026 »; horizon : local « 2026-12-03 » ≠ prod « — »; last_sync : local « 2026-12-05 10:07:26.1354+04 » ≠ prod « 2026-11-26 22:25:49.191371+04 ».

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : couche `abf` → `src/labuse/ingestion/layers_ingest.py` KIND_SOURCE (source déclarée « ABF / Monuments historiques »).
URL/fichier appelé : https://tabular-api.data.gouv.fr/api/resources/3a52af4a-f9da-4dcc-8110-b07774dfb3bc/data/. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `spatial_layers kind=abf` | 202 | 202 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=24 |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=24) : **certaines**
- `kind:abf` (clé : géométrie ∩ contour communal) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 1 | 1 | | Bras-Panon | 1 | 1 |
  | Entre-Deux | 2 | 2 | | L'Étang-Salé **0** | 0 | 0 |
  | Petite-Île | 3 | 3 | | La Plaine-des-Palmistes **0** | 0 | 0 |
  | Le Port | 5 | 5 | | La Possession | 3 | 3 |
  | Saint-André | 13 | 13 | | Saint-Benoît | 8 | 8 |
  | Saint-Denis | 65 | 65 | | Saint-Joseph | 5 | 5 |
  | Saint-Leu | 5 | 5 | | Saint-Louis | 9 | 9 |
  | Saint-Paul | 28 | 28 | | Saint-Pierre | 34 | 34 |
  | Saint-Philippe | 4 | 4 | | Sainte-Marie | 5 | 5 |
  | Sainte-Rose | 3 | 3 | | Sainte-Suzanne | 5 | 5 |
  | Salazie | 7 | 7 | | Le Tampon | 5 | 5 |
  | Les Trois-Bassins **0** | 0 | 0 | | Cilaos | 1 | 1 |

**À signaler** : `kind:abf` : 3 commune(s) à 0 — L'Étang-Salé, La Plaine-des-Palmistes, Les Trois-Bassins (famille `abf`, attendu certaines).

**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/api/resume.py:50` (abf) ; `src/labuse/api/served_cascade.py:176` (abf) ; `src/labuse/api/app.py:65` (abf) … (+1) |
| fiche commune | NON | aucun lecteur trouvé |
| couches de la carte | **OUI** | `src/labuse/api/tiles.py:287` (abf) ; `src/labuse/api/tiles.py:331` (abf) ; `src/labuse/api/tiles.py:338` (abf) |
| filtres | **OUI** | `src/labuse/api/nl_semantics.py:42` (abf) |
| outils (menu Outils) | NON | aucun lecteur trouvé |
| exports PDF/Excel | **OUI** | `src/labuse/exports/miroir.py:253` (abf) ; `src/labuse/flash/data.py:69` (abf) ; `src/labuse/flash/data.py:499` (abf) … (+6) |
| Copilote | **OUI** | `src/labuse/copilote_v2/resume_fiche.py:301` (abf) ; `src/labuse/api/ia.py:110` (abf) ; `src/labuse/api/ia.py:112` (abf) … (+2) |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | **OUI** | `src/labuse/cascade/layers/phase1.py:998` (abf) ; `src/labuse/scoring/dryrun.py:158` (abf) |
| moteur de faisabilité | NON | aucun lecteur trouvé |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 1 donnée(s) déclarée(s) sur ce réservoir — `n_vigilances` (Vigilances) → robinets fiche, outil.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : couche_carte 1.

**Lue par** : 6 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « ABF / Monuments historiques » / « Mérimée, extrait des monuments 974 du 26/11/2026 » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : aucune autre ligne `data_sources` avec le même producteur, la même URL ou le même jeu (vérifié sur les 130 lignes : URL endpoint/documentation, `alias_de`, nom du jeu).

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `spatial_layers kind=abf` — identiques (géométrie+subtype+name+attrs) : local **0** / prod **0** ; même géométrie+subtype (attrs différents) : local 0 / prod 0 ; commune renseignée ≠ géométrie : local **0** / prod **0** ; commune NULL : local 9 / prod 9 ; data_source_id NULL : local 0 / prod 0.

## Verdict de la fiche

**À CORRIGER**

- [propreté] couverture : `kind:abf` : 3 commune(s) à 0 — L'Étang-Salé, La Plaine-des-Palmistes, Les Trois-Bassins (famille `abf`, attendu certaines) — le client lit « rien à signaler » là où la donnée est absente

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
