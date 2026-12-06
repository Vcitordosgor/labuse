# Fiche 35 — Cartofriches (Cerema)

**Statut** `connecte` · **slug réservoir** `cartofriches` · **catégorie** foncier · **producteur déclaré** Cerema / DGALN · **accès** REST/GeoJSON
URL documentation : https://schema.data.gouv.fr/cnigfr/schema-friches  
URL endpoint : https://apidf-preprod.cerema.fr/cartofriches/geofriches/  
Nature registre : `propre` · tables déclarées : `spatial_layers` · couches (kind) : `friche`

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | Export du 07/10/2026 ; compléments API non datés | Cartofriches Cerema, extrait 974 du 26/11/2026 |
| horizon de la donnée (`source_horizon_at`) | 2026-10-07 | — |
| dernière ingestion (`last_sync_at`) | 2026-12-05 10:42:32 | 2026-11-26 22:25:49 |
| mode de remplissage / cadence prévue chez nous | one_shot / — (365 j) | one_shot / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `spatial_layers kind=friche` created_at min/max = 2026-08-13 / 2026-12-05 | `spatial_layers kind=friche` created_at min/max = 2026-08-13 / 2026-08-13 |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : friches-standard.csv et friches-surfaces.gpkg du 2026-10-07  
Date/millésime publié : 2026-10-07 · Cadence du producteur : trimestrielle (frequency = quarterly)  
Preuve : https://www.data.gouv.fr/api/1/datasets/sites-references-dans-cartofriches/  
Lu sur la page : « Sites référencés dans Cartofriches », frequency quarterly, last_modified 2026-11-24, last_update 2026-10-18, ressources friches-standard.csv 2026-10-07T12:22 et friches-surfaces.gpkg 2026-10-07T12:24 - apidf-preprod geofriches 97415 répond HTTP 200 count 9 sans aucun champ de date

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `api`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 2023-04-14T00:00:00+00:00 », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `ok` ; ingestion ONE-SHOT à la main (`labuse ingest-…`), aucune relance planifiée.

**Verdict fraîcheur — LOCAL : À JOUR (export du 07/10/2026 = dernière ressource Cerema)**  
**Verdict fraîcheur — PROD : À JOUR (extrait du 26/11/2026)**  
**Écart local ↔ prod** : millésime : local « Export du 07/10/2026 ; compléments API non datés » ≠ prod « Cartofriches Cerema, extrait 974 du 26/11/2026 »; horizon : local « 2026-10-07 » ≠ prod « — »; last_sync : local « 2026-12-05 10:42:32.371339+04 » ≠ prod « 2026-11-26 22:25:49.191371+04 »; kind `friche` : 373 lignes local / 372 prod.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : aucune table ni couche déclarée (voir statut et note registre).
URL/fichier appelé : https://apidf-preprod.cerema.fr/cartofriches/geofriches/. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `spatial_layers kind=friche` | 373 | 372 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=35 |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=35) : **certaines**
- `kind:friche` (clé : géométrie ∩ contour communal) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 15 | 15 | | Bras-Panon | 26 | 26 |
  | Entre-Deux | 6 | 6 | | L'Étang-Salé | 16 | 16 |
  | Petite-Île | 6 | 6 | | La Plaine-des-Palmistes | 43 | 43 |
  | Le Port | 21 | 21 | | La Possession | 2 | 2 |
  | Saint-André | 17 | 17 | | Saint-Benoît *faible* | 1 | 1 |
  | Saint-Denis | 6 | 6 | | Saint-Joseph | 26 | 26 |
  | Saint-Leu **0** | 0 | 0 | | Saint-Louis | 42 | 42 |
  | Saint-Paul | 10 | 9 | | Saint-Pierre | 45 | 45 |
  | Saint-Philippe | 12 | 12 | | Sainte-Marie **0** | 0 | 0 |
  | Sainte-Rose | 9 | 9 | | Sainte-Suzanne *faible* | 1 | 1 |
  | Salazie | 20 | 20 | | Le Tampon *faible* | 2 | 2 |
  | Les Trois-Bassins | 15 | 15 | | Cilaos | 32 | 32 |

**À signaler** : `kind:friche` : 2 commune(s) à 0 — Saint-Leu, Sainte-Marie (famille `friche`, attendu certaines).

**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/api/fiche_blocs3.py:56` (friche) ; `src/labuse/api/served_cascade.py:174` (friche) ; `src/labuse/api/app.py:2170` (friche) … (+1) |
| fiche commune | NON | aucun lecteur trouvé |
| couches de la carte | NON | aucun lecteur trouvé |
| filtres | **OUI** | `frontend/src/components/panel/FiltreLabuse.tsx:95` (friche) |
| outils (menu Outils) | **OUI** (2 outil(s)) | Projets — `src/labuse/api/projets.py:1146` ; api/moteurs.py (Assemblage / Communes) — `src/labuse/api/moteurs.py:916` |
| exports PDF/Excel | **OUI** | `src/labuse/flash/data.py:72` (friche) ; `src/labuse/flash/data.py:489` (friche) ; `src/labuse/api/pdf_premium.py:621` (friche) |
| Copilote | **OUI** | `src/labuse/copilote_v2/answering.py:188` (friche) ; `src/labuse/copilote_v2/outils.py:131` (friche) ; `src/labuse/copilote_v2/outils.py:134` (friche) … (+1) |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | **OUI** | `src/labuse/cascade/layers/etage1.py:37` (friche) ; `src/labuse/cascade/layers/etage1.py:55` (friche) ; `src/labuse/scoring/score_v.py:162` (friche) … (+8) |
| moteur de faisabilité | NON | aucun lecteur trouvé |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : **aucune donnée déclarée sur ce réservoir** (`registre/donnees.py`).
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : fiche_parcelle 1, couche_carte 1.

**Lue par** : 6 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « Cartofriches (Cerema) » / « Cartofriches Cerema, extrait 974 du 26/11/2026 » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : aucune autre ligne `data_sources` avec le même producteur, la même URL ou le même jeu (vérifié sur les 130 lignes : URL endpoint/documentation, `alias_de`, nom du jeu).

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `spatial_layers kind=friche` — identiques (géométrie+subtype+name+attrs) : local **0** / prod **0** ; même géométrie+subtype (attrs différents) : local 0 / prod 0 ; commune renseignée ≠ géométrie : local **0** / prod **0** ; commune NULL : local 0 / prod 0 ; data_source_id NULL : local 0 / prod 0.

## Verdict de la fiche

**À CORRIGER**

- [propreté] couverture : `kind:friche` : 2 commune(s) à 0 — Saint-Leu, Sainte-Marie (famille `friche`, attendu certaines) — le client lit « rien à signaler » là où la donnée est absente

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
