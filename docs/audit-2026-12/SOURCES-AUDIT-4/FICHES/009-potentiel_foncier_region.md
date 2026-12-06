# Fiche 9 — Potentiel foncier Région (Région ODS)

**Statut** `alias` · **slug réservoir** `potentiel_foncier_region` · **catégorie** urbanisme · **producteur déclaré** Région Réunion / AGORAH · **accès** import · **alias de** 15
URL documentation : https://peigeo.re  
URL endpoint : —  
Nature registre : `propre` · tables déclarées : `spatial_layers` · couches (kind) : `potentiel_foncier`, `sar`

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | îlots non urbanisés — estimation Région (ODS, non versionné) | îlots non urbanisés — estimation Région (ODS, non versionné) |
| horizon de la donnée (`source_horizon_at`) | — | — |
| dernière ingestion (`last_sync_at`) | — | — |
| mode de remplissage / cadence prévue chez nous | one_shot / — (365 j) | one_shot / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `spatial_layers kind=potentiel_foncier` created_at min/max = 2026-09-14 / 2026-12-05<br>`spatial_layers kind=sar` created_at min/max = 2026-06-28 / 2026-06-29 | `spatial_layers kind=potentiel_foncier` created_at min/max = 2026-09-14 / 2026-09-14<br>`spatial_layers kind=sar` created_at min/max = 2026-06-28 / 2026-06-29 |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : Potentiel foncier (AGORAH/Région) : jeu ODS « Potentiel foncier » figé au 2023-07-03 (2458 îlots), PEIGEO n'affiche qu'un tableau de bord « Potentiel_foncier » sans date  
Date/millésime publié : 2023-07-03 · Cadence du producteur : figée (aucune mise à jour depuis 2023-07-03, aucune fréquence publiée)  
Preuve : https://peigeo.re + https://data.regionreunion.com/api/explore/v2.1/catalog/datasets/potentiel-foncier  
Lu sur la page : PEIGEO accessible (« Le portail régional de la connaissance du territoire mis en œuvre par l'agorah »), aucune date de jeu de données, mention « îlots non urbanisés » absente , ODS potentiel-foncier modified 2023-07-03T07:13:26+00:00, data_processed 2023-07-03, metadata_processed 2026-06-17, records_count 2458

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `api`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 2023-07-03T07:13:26+00:00 », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `ok` ; ingestion ONE-SHOT à la main (`labuse ingest-…`), aucune relance planifiée.

**Verdict fraîcheur — LOCAL : À JOUR (jeu figé 2023-07-03, alias de 15)**  
**Verdict fraîcheur — PROD : À JOUR**  
**Écart local ↔ prod** : aucun sur les colonnes `data_sources` comparées ni sur les comptes.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : couche `potentiel_foncier` → `src/labuse/ingestion/layers_ingest.py` KIND_SOURCE (source déclarée « data.regionreunion.com — Potentiel foncier »); couche `sar` → `src/labuse/ingestion/layers_ingest.py` KIND_SOURCE (source déclarée « data.regionreunion.com — Potentiel foncier »).
URL/fichier appelé : —. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `spatial_layers kind=potentiel_foncier` | 2453 | 2453 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=15 |
| `spatial_layers kind=sar` | 2453 | 2453 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=15 |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=9) : **non déclarée au registre labuse.couverture**
- `kind:potentiel_foncier` (clé : géométrie ∩ contour communal) — lignes par commune, local / prod :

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
| filtres | **OUI** | `src/labuse/filtres/sources.py:807` (potentiel_foncier) ; `src/labuse/filtres/sources.py:830` (potentiel_foncier) |
| outils (menu Outils) | NON | aucun lecteur trouvé |
| exports PDF/Excel | **OUI** | `src/labuse/exports/robinet_fiche.py:359` (sar) ; `src/labuse/api/export_commun.py:126` (sar) ; `src/labuse/api/export_commun.py:153` (sar) … (+1) |
| Copilote | **OUI** | `src/labuse/ai/agent.py:100` (sar) |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | **OUI** | `src/labuse/cascade/layers/phase1.py:164` (sar) |
| moteur de faisabilité | NON | aucun lecteur trouvé |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : **aucune donnée déclarée sur ce réservoir** (`registre/donnees.py`).
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : filtre 1.

**Lue par** : 5 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « Potentiel foncier Région (Région ODS) » / « îlots non urbanisés — estimation Région (ODS, non versionné) » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : OUI — alias déclaré de 15 (`alias_de`=15) ; même jeu ODS « Potentiel foncier ».

**C2. Doublon de branchement** : NON (alias, même lecteur que 15).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `spatial_layers kind=potentiel_foncier` — identiques (géométrie+subtype+name+attrs) : local **0** / prod **0** ; même géométrie+subtype (attrs différents) : local 0 / prod 0 ; commune renseignée ≠ géométrie : local **34** / prod **34** ; commune NULL : local 0 / prod 0 ; data_source_id NULL : local 0 / prod 0.
- `spatial_layers kind=sar` — identiques (géométrie+subtype+name+attrs) : local **0** / prod **0** ; même géométrie+subtype (attrs différents) : local 0 / prod 0 ; commune renseignée ≠ géométrie : local **34** / prod **34** ; commune NULL : local 0 / prod 0 ; data_source_id NULL : local 0 / prod 0.

## Verdict de la fiche

**À CORRIGER**

- [propreté] kind=potentiel_foncier : 34 (local) / 34 (prod) ligne(s) dont la colonne commune ne correspond pas à la géométrie — fausse les comptages par commune si cette colonne est lue ; cause vue sur échantillon (cimetières) : ingestion par bbox de commune, l'objet voisin est inséré sous la commune demandée
- [propreté] kind=sar : 34 (local) / 34 (prod) ligne(s) dont la colonne commune ne correspond pas à la géométrie — fausse les comptages par commune si cette colonne est lue ; cause vue sur échantillon (cimetières) : ingestion par bbox de commune, l'objet voisin est inséré sous la commune demandée

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
