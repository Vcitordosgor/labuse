# Fiche 150 — GéoMCE — mesures compensatoires

**Statut** `connecte` · **slug réservoir** `geomce` · **catégorie** environnement · **producteur déclaré** MTE / OFB / DREAL (GéoMCE) · **accès** WFS/GeoJSON
URL documentation : https://www.geoportail-mesures-compensatoires.developpement-durable.gouv.fr/  
URL endpoint : https://data.geopf.fr/wfs/ows  
Nature registre : `propre` · tables déclarées : `spatial_layers` · couches (kind) : `mesures_compensatoires`

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | GéoMCE — géoportail des mesures compensatoires (national) | GéoMCE, extrait des trois couches 974 du 26/11/2026 |
| horizon de la donnée (`source_horizon_at`) | — | — |
| dernière ingestion (`last_sync_at`) | 2026-09-26 01:32:27 | 2026-11-26 22:25:49 |
| mode de remplissage / cadence prévue chez nous | one_shot / — (365 j) | one_shot / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | — | — |
| date réelle des données (max des colonnes date des tables alimentées) | `spatial_layers kind=mesures_compensatoires` created_at min/max = 2026-09-26 / 2026-09-26 | `spatial_layers kind=mesures_compensatoires` created_at min/max = 2026-09-26 / 2026-09-26 |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : GéoMCE France entière (Cerema pour CGDD) - jeu data.gouv last_update 2026-12-03, dernier fichier mensuel « novembre 2026 » (l-mesure-compensatoire-novembre-2026.gpkg 2026-11-05) - flux Géoplateforme MESURES_COMPENSATOIRES_wfs__VALID publication_date 2026-01-14  
Date/millésime publié : 2026-12-03 · Cadence du producteur : mensuelle (frequency monthly, un fichier par mois, « Une actualisation régulière ... est prévue »)  
Preuve : https://www.data.gouv.fr/api/1/datasets/66d1ac0abfa15762753d8355/ et https://data.geopf.fr/recherche/api/indexes/geoplateforme/suggest?text=compensatoires  
Lu sur la page : API data.gouv : last_modified 2026-12-03T11:26:42, frequency monthly, ressource « Mesures compensatoires pour le mois de novembre 2026 (Données anonymisées) » - le portail www.geoportail-mesures-compensatoires.developpement-durable.gouv.fr est INJOIGNABLE aujourd'hui (DNS ENOTFOUND avec et sans www) - le portail public est le Géoportail/Géoplateforme

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `temoin`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 2020-10-07 », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `ok` ; ingestion ONE-SHOT à la main (`labuse ingest-…`), aucune relance planifiée.

**Verdict fraîcheur — LOCAL : À JOUR (cadence prévue 365 j) — extrait du 26/09/2026, GéoMCE mensuel (fichier novembre 2026 le 03/12)**  
**Verdict fraîcheur — PROD : À JOUR (cadence prévue) — 26/11/2026**  
**Écart local ↔ prod** : millésime : local « GéoMCE — géoportail des mesures compensatoires (national) » ≠ prod « GéoMCE, extrait des trois couches 974 du 26/11/2026 »; last_sync : local « 2026-09-26 01:32:27.106857+04 » ≠ prod « 2026-11-26 22:25:49.191371+04 »; kind `mesures_compensatoires` : 24 lignes local / 20 prod.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : couche `mesures_compensatoires` → `src/labuse/ingestion/layers_ingest.py` KIND_SOURCE (source déclarée « GéoMCE — mesures compensatoires »).
URL/fichier appelé : https://data.geopf.fr/wfs/ows. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `spatial_layers kind=mesures_compensatoires` | 24 | 20 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=150 |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=150) : **certaines**
- `kind:mesures_compensatoires` (clé : géométrie ∩ contour communal) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 2 | 2 | | Bras-Panon **0** | 0 | 0 |
  | Entre-Deux | 3 | 3 | | L'Étang-Salé | 1 | 1 |
  | Petite-Île | 2 | 1 | | La Plaine-des-Palmistes **0** | 0 | 0 |
  | Le Port **0** | 0 | 0 | | La Possession | 1 | 1 |
  | Saint-André | 1 | 1 | | Saint-Benoît **0** | 0 | 0 |
  | Saint-Denis | 2 | 2 | | Saint-Joseph | 5 | 4 |
  | Saint-Leu | 2 | 2 | | Saint-Louis | 1 | 0 |
  | Saint-Paul | 6 | 4 | | Saint-Pierre | 2 | 2 |
  | Saint-Philippe | 3 | 3 | | Sainte-Marie **0** | 0 | 0 |
  | Sainte-Rose **0** | 0 | 0 | | Sainte-Suzanne **0** | 0 | 0 |
  | Salazie **0** | 0 | 0 | | Le Tampon | 4 | 4 |
  | Les Trois-Bassins | 2 | 2 | | Cilaos **0** | 0 | 0 |

**À signaler** : `kind:mesures_compensatoires` : 9 commune(s) à 0 — Bras-Panon, La Plaine-des-Palmistes, Le Port, Saint-Benoît, Sainte-Marie, Sainte-Rose, Sainte-Suzanne, Salazie, Cilaos (famille `mesures_compensatoires`, attendu certaines).

**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/api/servitudes.py:59` (mesures_compensatoires) ; `src/labuse/api/servitudes.py:324` (mesures_compensatoires) ; `src/labuse/api/servitudes.py:900` (mesures_compensatoires) … (+3) |
| fiche commune | NON | aucun lecteur trouvé |
| couches de la carte | NON | aucun lecteur trouvé |
| filtres | NON | aucun lecteur trouvé |
| outils (menu Outils) | NON | aucun lecteur trouvé |
| exports PDF/Excel | **OUI** | `src/labuse/exports/robinet_fiche.py:324` (mesures_compensatoires) ; `src/labuse/exports/oracle_dossier.py:182` (mesures_compensatoires) |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | NON | aucun lecteur trouvé |
| moteur de faisabilité | NON | aucun lecteur trouvé |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 2 donnée(s) déclarée(s) sur ce réservoir — `mesures_compensatoires_couche` (Mesures compensatoires ERC (couche)) → robinets couche ; `mesures_compensatoires_parcelle` (Mesure compensatoire (GéoMCE)) → robinets fiche.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : fiche_parcelle 1, outil 1, couche_carte 1.

**Lue par** : 2 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « GéoMCE — mesures compensatoires » / « GéoMCE, extrait des trois couches 974 du 26/11/2026 » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : aucune autre ligne `data_sources` avec le même producteur, la même URL ou le même jeu (vérifié sur les 130 lignes : URL endpoint/documentation, `alias_de`, nom du jeu).

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `spatial_layers kind=mesures_compensatoires` — identiques (géométrie+subtype+name+attrs) : local **0** / prod **0** ; même géométrie+subtype (attrs différents) : local 0 / prod 0 ; commune renseignée ≠ géométrie : local **0** / prod **0** ; commune NULL : local 24 / prod 20 ; data_source_id NULL : local 0 / prod 0.

## Verdict de la fiche

**À CORRIGER**

- [propreté] `fraicheur_statut` vide local et prod (source hors calcul de fraîcheur)
- [propreté] couverture : `kind:mesures_compensatoires` : 9 commune(s) à 0 — Bras-Panon, La Plaine-des-Palmistes, Le Port, Saint-Benoît, Sainte-Marie, Sainte-Rose, Sainte-Suzanne, Salazie, Cilaos (famille `mesures_compensatoires`, attendu certaines) — le client lit « rien à signaler » là où la donnée est absente

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
