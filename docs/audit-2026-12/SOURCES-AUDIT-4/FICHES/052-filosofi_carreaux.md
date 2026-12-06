# Fiche 52 — Filosofi INSEE (carreaux 200 m)

**Statut** `connecte` · **slug réservoir** `filosofi_carreaux` · **catégorie** attractivite · **producteur déclaré** INSEE · **accès** import GeoJSON
URL documentation : https://www.insee.fr/fr/statistiques/8735162?sommaire=8735243  
URL endpoint : —  
Nature registre : `propre` · tables déclarées : `filosofi_carreaux_200m`, `p_model_filo` · couches (kind) : aucune

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | millésime 2021 | millésime 2021 |
| horizon de la donnée (`source_horizon_at`) | — | — |
| dernière ingestion (`last_sync_at`) | — | — |
| mode de remplissage / cadence prévue chez nous | one_shot / — (365 j) | one_shot / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | aucune table datée | aucune table datée |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : Filosofi 2021 carreaux 200 m (y compris données imputées), Paru le 12/02/2026 (dispositif Paru le 16/02/2026)  
Date/millésime publié : 2026-02-12 · Cadence du producteur : non précisée (éditions 2010, 2015, 2017, 2019, 2021 citées, environ bisannuelle non annoncée)  
Preuve : https://www.insee.fr/fr/statistiques/8735162?sommaire=8735243  
Lu sur la page : Page INSEE : Données au carreau de 200m - Revenus pauvreté et niveau de vie en 2021 Paru le 12/02/2026, fichiers Filosofi2021_carreaux_200m shp/gpkg/csv Métropole Martinique La Réunion, aucun millésime 2022 trouvé par recherche

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `api`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 2026-10-16T20:48:07.909000+00:00 », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `ok` ; ingestion ONE-SHOT à la main (`labuse ingest-…`), aucune relance planifiée.

**Verdict fraîcheur — LOCAL : À JOUR (2021 = dernier millésime carroyé publié, 12/02/2026)**  
**Verdict fraîcheur — PROD : À JOUR**  
**Écart local ↔ prod** : `p_model_filo` : 386887 lignes local / 386861 prod.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : `filosofi_carreaux_200m` : aucun INSERT/COPY trouvé dans `src/labuse` ni `scripts` (table remplie hors code, ou par ORM/`CREATE TABLE AS`); `p_model_filo` : aucun INSERT/COPY trouvé dans `src/labuse` ni `scripts` (table remplie hors code, ou par ORM/`CREATE TABLE AS`).
URL/fichier appelé : —. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `filosofi_carreaux_200m` | 14773 | 14773 | géométrie `geom` (intersection avec parcels à la lecture) |
| `p_model_filo` | 386887 | 386861 | colonne `idu` (idu cadastral) |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=52) : **non déclarée au registre labuse.couverture**
- `filosofi_carreaux_200m` (clé : idcar_200m) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons **0** | 0 | 0 | | Bras-Panon **0** | 0 | 0 |
  | Entre-Deux **0** | 0 | 0 | | L'Étang-Salé **0** | 0 | 0 |
  | Petite-Île **0** | 0 | 0 | | La Plaine-des-Palmistes **0** | 0 | 0 |
  | Le Port **0** | 0 | 0 | | La Possession **0** | 0 | 0 |
  | Saint-André **0** | 0 | 0 | | Saint-Benoît **0** | 0 | 0 |
  | Saint-Denis **0** | 0 | 0 | | Saint-Joseph **0** | 0 | 0 |
  | Saint-Leu **0** | 0 | 0 | | Saint-Louis **0** | 0 | 0 |
  | Saint-Paul **0** | 0 | 0 | | Saint-Pierre **0** | 0 | 0 |
  | Saint-Philippe **0** | 0 | 0 | | Sainte-Marie **0** | 0 | 0 |
  | Sainte-Rose **0** | 0 | 0 | | Sainte-Suzanne **0** | 0 | 0 |
  | Salazie **0** | 0 | 0 | | Le Tampon **0** | 0 | 0 |
  | Les Trois-Bassins **0** | 0 | 0 | | Cilaos **0** | 0 | 0 |
  Lignes hors des 24 communes (clé vide ou non reconnue) : local 14773 / prod 14773.
  Communes à 0 (24) : Les Avirons, Bras-Panon, Entre-Deux, L'Étang-Salé, Petite-Île, La Plaine-des-Palmistes, Le Port, La Possession, Saint-André, Saint-Benoît, Saint-Denis, Saint-Joseph, Saint-Leu, Saint-Louis, Saint-Paul, Saint-Pierre, Saint-Philippe, Sainte-Marie, Sainte-Rose, Sainte-Suzanne, Salazie, Le Tampon, Les Trois-Bassins, Cilaos — aucune attente par commune déclarée pour cette couche dans FAMILLES : pour information, pas un défaut retenu.

- `p_model_filo` (clé : idu) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 7223 | 7225 | | Bras-Panon | 5131 | 5133 |
  | Entre-Deux | 4934 | 4935 | | L'Étang-Salé | 8129 | 8130 |
  | Petite-Île | 10993 | 10992 | | La Plaine-des-Palmistes | 5597 | 5596 |
  | Le Port | 9397 | 9395 | | La Possession | 12504 | 12505 |
  | Saint-André | 21879 | 21880 | | Saint-Benoît | 17880 | 17879 |
  | Saint-Denis | 37036 | 37032 | | Saint-Joseph | 24856 | 24857 |
  | Saint-Leu | 20370 | 20358 | | Saint-Louis | 26754 | 26756 |
  | Saint-Paul | 45804 | 45793 | | Saint-Pierre | 38898 | 38894 |
  | Saint-Philippe | 3108 | 3108 | | Sainte-Marie | 15009 | 15011 |
  | Sainte-Rose | 4179 | 4182 | | Sainte-Suzanne | 11342 | 11340 |
  | Salazie | 5485 | 5489 | | Le Tampon | 40649 | 40645 |
  | Les Trois-Bassins | 4389 | 4389 | | Cilaos | 5341 | 5337 |


**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/api/app.py:5645` (filosofi_carreaux_200m) ; `src/labuse/api/app.py:8678` (filosofi_carreaux_200m) |
| fiche commune | **OUI** | `src/labuse/api/fiche_commune.py:256` (filosofi_carreaux_200m) |
| couches de la carte | NON | aucun lecteur trouvé |
| filtres | **OUI** | `src/labuse/filtres/sources.py:370` (filosofi_carreaux_200m) ; `src/labuse/filtres/echantillons/filosofi.json:4` (filosofi_carreaux_200m) |
| outils (menu Outils) | NON | aucun lecteur trouvé |
| exports PDF/Excel | **OUI** | `src/labuse/flash/data.py:100` (filosofi_carreaux_200m) |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | **OUI** | `src/labuse/scoring/p_model/sql.py:235` (filosofi_carreaux_200m) ; `src/labuse/scoring/p_model/sql.py:290` (filosofi_carreaux_200m) ; `src/labuse/scoring/p_model/sql.py:301` (filosofi_carreaux_200m) … (+4) |
| moteur de faisabilité | NON | aucun lecteur trouvé |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 5 donnée(s) déclarée(s) sur ce réservoir — `tier_opportunite` (Verdict · Classement servi) → robinets couche, fiche, outil, pdf ; `population_zone` (Habitants (zone)) → robinets fiche, outil, pdf ; `revenu_approche_eur` (Revenu (valeur approchée)) → robinets outil ; `verdict_couche` (Verdict · Classement servi (couche)) → robinets couche ; `filosofi_200m` (Niveau de vie (Filosofi 200 m)) → robinets fiche.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : fiche_parcelle 6, fiche_commune 1, outil 4, filtre 1, export 3, veille_producteur 1.

**Lue par** : 5 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « Filosofi INSEE (carreaux 200 m) » / « millésime 2021 » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : aucune autre ligne `data_sources` avec le même producteur, la même URL ou le même jeu (vérifié sur les 130 lignes : URL endpoint/documentation, `alias_de`, nom du jeu).

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `filosofi_carreaux_200m` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.
- `p_model_filo` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.
La ligne « idcar_200m/geom » du contrôle de cohérence est un ARTEFACT de la requête (l'identifiant de carreau n'est pas un code commune) : NON VÉRIFIÉ, aucune incohérence retenue.

## Verdict de la fiche

**SAINE**

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
