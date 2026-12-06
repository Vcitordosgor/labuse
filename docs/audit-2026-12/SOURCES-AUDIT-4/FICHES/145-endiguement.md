# Fiche 145 — Systèmes d'endiguement et zones protégées (DEAL Lizmap)

**Statut** `connecte` · **slug réservoir** `endiguement` · **catégorie** risques · **producteur déclaré** DEAL Réunion (Lizmap — deal974.lizmap.com) · **accès** WFS/GeoJSON
URL documentation : https://deal974.lizmap.com/cartes/index.php/view/map?repository=02sprinr&project=03digues  
URL endpoint : https://deal974.lizmap.com/cartes/index.php/lizmap/service?repository=02sprinr&project=03digues  
Nature registre : `propre` · tables déclarées : `spatial_layers` · couches (kind) : `endiguement`

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | EDD Hydrétudes déc. 2024 (attrs Source par zone) | EDD Hydrétudes déc. 2024 (attrs Source par zone) |
| horizon de la donnée (`source_horizon_at`) | 2024-12-31 | 2024-12-31 |
| dernière ingestion (`last_sync_at`) | — | — |
| mode de remplissage / cadence prévue chez nous | one_shot / — (365 j) | one_shot / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `spatial_layers kind=endiguement` created_at min/max = 2026-09-14 / 2026-09-14 | `spatial_layers kind=endiguement` created_at min/max = 2026-09-14 / 2026-09-14 |

**Producteur, vérifié en ligne le 2026-12-06** (NON VÉRIFIÉ) : NON VÉRIFIÉ (service en ligne, aucune date publiée)  
Date/millésime publié : — · Cadence du producteur : —  
Preuve : https://deal974.lizmap.com/cartes/index.php/lizmap/service?repository=02sprinr&project=03digues&SERVICE=WMS&REQUEST=GetCapabilities  
Lu sur la page : Carte « Carte des systèmes d'endiguement et zones protégées » accessible, WMS GetCapabilities répond (couches digues_zones_protegees et Zones_protegee_-_Systeme_d_endiguement, avertissement « Ces informations sont mises à disposition à des fins de sensibilisation et d'information du public »), WFS GetFeature renvoie seulement Lineaire/fid/layer (ex. « SE Rivière des Marsouins »), aucune date, résumé vide dans le catalogue 02sprinr : la date EDD déc. 2024 de la base locale n'est pas lisible en ligne

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `entete`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 47-da719ef6ba9b142b21d7a039aa245856816de91e », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `ok` ; ingestion ONE-SHOT à la main (`labuse ingest-…`), aucune relance planifiée.

**Verdict fraîcheur — LOCAL : INVÉRIFIABLE (service sans date ; EDD déc. 2024)**  
**Verdict fraîcheur — PROD : INVÉRIFIABLE**  
**Écart local ↔ prod** : aucun sur les colonnes `data_sources` comparées ni sur les comptes.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : aucune table ni couche déclarée (voir statut et note registre).
URL/fichier appelé : https://deal974.lizmap.com/cartes/index.php/lizmap/service?repository=02sprinr&project=03digues. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `spatial_layers kind=endiguement` | 117 | 117 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=145 |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=145) : **certaines**
- `kind:endiguement` (clé : géométrie ∩ contour communal) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons **0** | 0 | 0 | | Bras-Panon **0** | 0 | 0 |
  | Entre-Deux **0** | 0 | 0 | | L'Étang-Salé **0** | 0 | 0 |
  | Petite-Île | 2 | 2 | | La Plaine-des-Palmistes **0** | 0 | 0 |
  | Le Port | 2 | 2 | | La Possession | 13 | 13 |
  | Saint-André **0** | 0 | 0 | | Saint-Benoît | 14 | 14 |
  | Saint-Denis | 33 | 33 | | Saint-Joseph **0** | 0 | 0 |
  | Saint-Leu | 10 | 10 | | Saint-Louis **0** | 0 | 0 |
  | Saint-Paul | 16 | 16 | | Saint-Pierre | 16 | 16 |
  | Saint-Philippe **0** | 0 | 0 | | Sainte-Marie | 8 | 8 |
  | Sainte-Rose **0** | 0 | 0 | | Sainte-Suzanne | 5 | 5 |
  | Salazie **0** | 0 | 0 | | Le Tampon **0** | 0 | 0 |
  | Les Trois-Bassins **0** | 0 | 0 | | Cilaos **0** | 0 | 0 |

**À signaler** : `kind:endiguement` : 14 commune(s) à 0 — Les Avirons, Bras-Panon, Entre-Deux, L'Étang-Salé, La Plaine-des-Palmistes, Saint-André, Saint-Joseph, Saint-Louis, Saint-Philippe, Sainte-Rose, Salazie, Le Tampon, Les Trois-Bassins, Cilaos (famille `endiguement`, attendu certaines).

**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/api/served_cascade.py:178` (endiguement) |
| fiche commune | NON | aucun lecteur trouvé |
| couches de la carte | NON | aucun lecteur trouvé |
| filtres | **OUI** | `src/labuse/filtres/sources.py:899` (endiguement) ; `src/labuse/filtres/sources.py:900` (endiguement) |
| outils (menu Outils) | **OUI** (1 outil(s)) | api/modules.py (outils serveur) — `src/labuse/api/modules.py:2703` |
| exports PDF/Excel | **OUI** | `src/labuse/exports/robinet_fiche.py:759` (endiguement) ; `src/labuse/api/pre_dossier.py:1051` (endiguement) ; `src/labuse/api/pre_dossier.py:1053` (endiguement) |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | **OUI** | `src/labuse/cascade/layers/fiche_couches2.py:19` (endiguement) ; `src/labuse/cascade/layers/fiche_couches2.py:124` (endiguement) |
| moteur de faisabilité | NON | aucun lecteur trouvé |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 1 donnée(s) déclarée(s) sur ce réservoir — `endiguement_zone_protegee` (Système d'endiguement) → robinets fiche.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : filtre 1, couche_carte 1.

**Lue par** : 5 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « Systèmes d'endiguement et zones protégées (DEAL Lizmap) » / « EDD Hydrétudes déc. 2024 (attrs Source par zone) » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : aucune autre ligne `data_sources` avec le même producteur, la même URL ou le même jeu (vérifié sur les 130 lignes : URL endpoint/documentation, `alias_de`, nom du jeu).

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `spatial_layers kind=endiguement` — identiques (géométrie+subtype+name+attrs) : local **0** / prod **0** ; même géométrie+subtype (attrs différents) : local 0 / prod 0 ; commune renseignée ≠ géométrie : local **1** / prod **1** ; commune NULL : local 69 / prod 69 ; data_source_id NULL : local 0 / prod 0.

## Verdict de la fiche

**À CORRIGER**

- [propreté] kind=endiguement : 1 (local) / 1 (prod) ligne(s) dont la colonne commune ne correspond pas à la géométrie — fausse les comptages par commune si cette colonne est lue ; cause vue sur échantillon (cimetières) : ingestion par bbox de commune, l'objet voisin est inséré sous la commune demandée
- [propreté] couverture : `kind:endiguement` : 14 commune(s) à 0 — Les Avirons, Bras-Panon, Entre-Deux, L'Étang-Salé, La Plaine-des-Palmistes, Saint-André, Saint-Joseph, Saint-Louis, Saint-Philippe, Sainte-Rose, Salazie, Le Tampon, Les Trois-Bassins, Cilaos (famille `endiguement`, attendu certaines) — le client lit « rien à signaler » là où la donnée est absente

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
