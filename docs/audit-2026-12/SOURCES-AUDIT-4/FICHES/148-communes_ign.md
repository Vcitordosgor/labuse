# Fiche 148 — Communes La Réunion — contours (IGN ADMIN EXPRESS via geo.api.gouv, seed)

**Statut** `connecte` · **slug réservoir** `communes_ign` · **catégorie** administratif · **producteur déclaré** IGN / geo.api.gouv · **accès** seed (référentiel embarqué)
URL documentation : —  
URL endpoint : —  
Nature registre : `propre` · tables déclarées : aucune · couches (kind) : `limites_communes`

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | ADMIN EXPRESS — contours communaux | ADMIN EXPRESS — contours communaux |
| horizon de la donnée (`source_horizon_at`) | — | — |
| dernière ingestion (`last_sync_at`) | — | — |
| mode de remplissage / cadence prévue chez nous | — / — (— j) | — / — (— j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `spatial_layers kind=limites_communes` created_at min/max =  /  | `spatial_layers kind=limites_communes` created_at min/max =  /  |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : Contours communaux millésime 2026 servis par api-geo (image Docker api-2026, dossier contours-administratifs/2026/) - édition ADMIN EXPRESS sous-jacente non publiée par geo.api.gouv (chez l'IGN : ADMIN EXPRESS Edition Novembre 2026, mensuelle, last_update data.gouv 2026-11-23)  
Date/millésime publié : 2026 (jour non affiché, colonne Date vide dans le dépôt) · Cadence du producteur : un dossier par millésime sur le dépôt (2018, 2019, 2021→2026, latest) - cadence non énoncée par geo.api.gouv, IGN ADMIN EXPRESS frequency monthly  
Preuve : https://etalab-datasets.geo.data.gouv.fr/contours-administratifs/ et https://raw.githubusercontent.com/datagouv/api-geo/master/README.md et https://www.data.gouv.fr/api/1/datasets/admin-express/  
Lu sur la page : Index du dépôt : dossiers 2018/ 2019/ 2021/ 2022/ 2023/ 2024/ 2025/ 2026/ latest/ sans date - README api-geo : « Pour les données 2026 » (image api-2026) - IGN : « API de diffusion : ADMIN EXPRESS - flux TMS, WFS, WMS-Raster et WMTS - Edition Novembre 2026 » - les pages geo.api.gouv.fr (communes, FAQ) ne citent ni millésime ni édition

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `agent`, actif=t) — prod : dernier passage 2026-11-29 23:00, vu « ADMIN EXPRESS - Edition Octobre 2026 », statut `nouvelle_version` ; local : dernier passage 2026-09-24 20:51, statut `nouvelle_version` ; mode de remplissage non renseigné.

**Verdict fraîcheur — LOCAL : INVÉRIFIABLE — édition ADMIN EXPRESS non enregistrée ; sentinelle `agent` : « Edition Octobre 2026 » nouvelle_version**  
**Verdict fraîcheur — PROD : INVÉRIFIABLE (idem)**  
**Écart local ↔ prod** : aucun sur les colonnes `data_sources` comparées ni sur les comptes.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : aucune table ni couche déclarée (voir statut et note registre).
URL/fichier appelé : —. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `spatial_layers kind=limites_communes` | 0 | 0 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=∅ |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=148) : **non déclarée au registre labuse.couverture**
- `kind:limites_communes` (clé : colonne commune (jointure géométrique non aboutie en 120 s)) — lignes par commune, local / prod :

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
  Communes à 0 (24) : Les Avirons, Bras-Panon, Entre-Deux, L'Étang-Salé, Petite-Île, La Plaine-des-Palmistes, Le Port, La Possession, Saint-André, Saint-Benoît, Saint-Denis, Saint-Joseph, Saint-Leu, Saint-Louis, Saint-Paul, Saint-Pierre, Saint-Philippe, Sainte-Marie, Sainte-Rose, Sainte-Suzanne, Salazie, Le Tampon, Les Trois-Bassins, Cilaos — aucune attente par commune déclarée pour cette couche dans FAMILLES : pour information, pas un défaut retenu.


**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/api/app.py:8972` (limites_communes) |
| fiche commune | NON | aucun lecteur trouvé |
| couches de la carte | **OUI** | `src/labuse/api/couches_tuyau.py:253` (limites_communes) |
| filtres | NON | aucun lecteur trouvé |
| outils (menu Outils) | NON | aucun lecteur trouvé |
| exports PDF/Excel | NON | aucun lecteur trouvé |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | NON | aucun lecteur trouvé |
| moteur de faisabilité | NON | aucun lecteur trouvé |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 1 donnée(s) déclarée(s) sur ce réservoir — `communes_couche` (Limites communes (couche)) → robinets couche.

**Lue par** : 2 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « Communes La Réunion — contours (IGN ADMIN EXPRESS via geo.api.gouv, seed) » / « ADMIN EXPRESS — contours communaux » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : PARTIEL — fiche 157 lit le même service geo.api.gouv ; les contours communaux existent aussi dans `mvt_communes`, `communes_referentiel` et `communes_contours` (fantôme F-08).

**C2. Doublon de branchement** : OUI — contours communaux : kind `limites_communes` (148), `mvt_communes` (tuiles), `communes_referentiel` (noms/INSEE), `communes_contours` (table orpheline) : 4 tables pour 24 polygones.

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `spatial_layers kind=limites_communes` — identiques (géométrie+subtype+name+attrs) : local **0** / prod **0** ; même géométrie+subtype (attrs différents) : local 0 / prod 0 ; commune renseignée ≠ géométrie : local **0** / prod **0** ; commune NULL : local 0 / prod 0 ; data_source_id NULL : local 0 / prod 0.

## Verdict de la fiche

**À CORRIGER**

- [propreté] mode_remplissage VIDE, millésime sans édition, sentinelle nouvelle_version sans suite

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
