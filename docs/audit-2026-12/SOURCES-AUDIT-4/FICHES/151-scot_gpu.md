# Fiche 151 — SCOT (GPU)

**Statut** `connecte` · **slug réservoir** `scot_gpu` · **catégorie** urbanisme · **producteur déclaré** IGN / Géoportail de l'urbanisme · **accès** WFS/GeoJSON
URL documentation : https://www.geoportail-urbanisme.gouv.fr/  
URL endpoint : https://data.geopf.fr/wfs/ows  
Nature registre : `propre` · tables déclarées : `spatial_layers` · couches (kind) : `scot`

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | GPU — périmètres SCOT (idurba CNIG par document) | GPU — périmètres SCOT (idurba CNIG par document) |
| horizon de la donnée (`source_horizon_at`) | — | — |
| dernière ingestion (`last_sync_at`) | 2026-09-26 01:45:14 | 2026-11-26 22:47:42 |
| mode de remplissage / cadence prévue chez nous | one_shot / — (365 j) | one_shot / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | — | — |
| date réelle des données (max des colonnes date des tables alimentées) | `spatial_layers kind=scot` created_at min/max = 2026-09-26 / 2026-09-26 | `spatial_layers kind=scot` created_at min/max = 2026-09-26 / 2026-09-26 |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : GPU - flux continu, dernières publications affichées samedi 05/12/2026 (KEMBS PLU 09h45, SUCCIEU PLU 09h00, PLUI PAYS DE GEX 00h09) - « Le service en chiffres » : 323 SCOT, 12 820 documents d'urbanisme - couche WFS wfs_scot:scot publication_date Géoplateforme 2024-02-13  
Date/millésime publié : 2026-12-05 · Cadence du producteur : continue (publication au fil de l'eau par les autorités compétentes) avec « chaque semaine la dernière extraction hebdomadaire de la base de données du GPU »  
Preuve : https://www.geoportail-urbanisme.gouv.fr/ et https://www.geoportail-urbanisme.gouv.fr/services/  
Lu sur la page : Accueil GPU : liste « dernières publications » datées du 05/12/2026 et 04/12/2026, 323 SCOT - page services : « Retrouvez chaque semaine la dernière extraction hebdomadaire de la base de données du GPU », WFS paginé 5 000 objets - bandeau « Un incident est en cours sur l'alimentation du Géoportail de l'urbanisme »

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `temoin`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 2024-09-17T00:00:00Z », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `illisible` ; ingestion ONE-SHOT à la main (`labuse ingest-…`), aucune relance planifiée.

**Verdict fraîcheur — LOCAL : À JOUR (périmètres SCOT, témoin 2024-09-17 inchangé)**  
**Verdict fraîcheur — PROD : À JOUR**  
**Écart local ↔ prod** : last_sync : local « 2026-09-26 01:45:14.850242+04 » ≠ prod « 2026-11-26 22:47:42.062228+04 ».

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : couche `scot` → `src/labuse/ingestion/layers_ingest.py` KIND_SOURCE (source déclarée « SCOT (GPU) »).
URL/fichier appelé : https://data.geopf.fr/wfs/ows. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `spatial_layers kind=scot` | 3 | 3 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=151 |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=151) : **certaines**
- `kind:scot` (clé : géométrie ∩ contour communal) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 2 | 2 | | Bras-Panon **0** | 0 | 0 |
  | Entre-Deux | 1 | 1 | | L'Étang-Salé | 1 | 1 |
  | Petite-Île | 1 | 1 | | La Plaine-des-Palmistes | 1 | 1 |
  | Le Port | 1 | 1 | | La Possession | 3 | 3 |
  | Saint-André | 1 | 1 | | Saint-Benoît | 1 | 1 |
  | Saint-Denis | 2 | 2 | | Saint-Joseph | 1 | 1 |
  | Saint-Leu | 2 | 2 | | Saint-Louis | 1 | 1 |
  | Saint-Paul | 2 | 2 | | Saint-Pierre | 1 | 1 |
  | Saint-Philippe | 1 | 1 | | Sainte-Marie | 1 | 1 |
  | Sainte-Rose | 1 | 1 | | Sainte-Suzanne | 1 | 1 |
  | Salazie | 3 | 3 | | Le Tampon | 1 | 1 |
  | Les Trois-Bassins | 2 | 2 | | Cilaos | 2 | 2 |

**À signaler** : `kind:scot` : 1 commune(s) à 0 — Bras-Panon (famille `scot`, attendu certaines).

**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/api/fiche_blocs3.py:277` (scot) ; `src/labuse/api/fiche_blocs3.py:285` (scot) ; `src/labuse/api/app.py:3251` (scot) … (+1) |
| fiche commune | **OUI** | `src/labuse/api/fiche_commune.py:490` (scot) ; `src/labuse/api/fiche_commune.py:499` (scot) ; `src/labuse/api/fiche_commune.py:762` (scot) … (+1) |
| couches de la carte | **OUI** | `src/labuse/api/couches_tuyau.py:833` (scot) ; `src/labuse/api/couches_tuyau.py:835` (scot) |
| filtres | NON | aucun lecteur trouvé |
| outils (menu Outils) | NON | aucun lecteur trouvé |
| exports PDF/Excel | **OUI** | `src/labuse/exports/robinet_fiche.py:340` (scot) ; `src/labuse/exports/oracle_dossier.py:188` (scot) |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | NON | aucun lecteur trouvé |
| moteur de faisabilité | **OUI** | `src/labuse/plu/destinations.py:177` (scot) ; `src/labuse/plu/destinations.py:180` (scot) ; `src/labuse/plu/destinations.py:473` (scot) |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 3 donnée(s) déclarée(s) sur ce réservoir — `scot_nom_date` (SCOT (nom + approbation)) → robinets fiche ; `scot_couche` (SCOT — périmètre (couche)) → robinets couche ; `scot_parcelle` (SCOT (schéma de cohérence territoriale)) → robinets fiche.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : fiche_parcelle 1, fiche_commune 1, outil 1, couche_carte 1.

**Lue par** : 5 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « SCOT (GPU) » / « GPU — périmètres SCOT (idurba CNIG par document) » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : PARTIEL — même flux GPU (WFS wfs_scot).

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `spatial_layers kind=scot` — identiques (géométrie+subtype+name+attrs) : local **0** / prod **0** ; même géométrie+subtype (attrs différents) : local 0 / prod 0 ; commune renseignée ≠ géométrie : local **0** / prod **0** ; commune NULL : local 3 / prod 3 ; data_source_id NULL : local 0 / prod 0.

## Verdict de la fiche

**À CORRIGER**

- [propreté] `fraicheur_statut` vide
- [propreté] couverture : `kind:scot` : 1 commune(s) à 0 — Bras-Panon (famille `scot`, attendu certaines) — le client lit « rien à signaler » là où la donnée est absente

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
