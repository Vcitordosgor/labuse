# Fiche 8 — Forêts publiques (ONF)

**Statut** `connecte` · **slug réservoir** `forets_onf_bdtopo` · **catégorie** environnement · **producteur déclaré** ONF / IGN (BD TOPO) · **accès** WFS
URL documentation : https://geoservices.ign.fr/bdtopo  
URL endpoint : https://data.geopf.fr/wfs/ows  
Nature registre : `propre` · tables déclarées : `spatial_layers` · couches (kind) : `foret_publique`

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | BD TOPO V3 — forêts, édition non datée ; Saint-Paul | BD TOPO® V3 — forêt publique (IGN) |
| horizon de la donnée (`source_horizon_at`) | — | — |
| dernière ingestion (`last_sync_at`) | 2026-12-05 11:30:10 | — |
| mode de remplissage / cadence prévue chez nous | one_shot / — (365 j) | one_shot / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `spatial_layers kind=foret_publique` created_at min/max = 2026-09-14 / 2026-12-05 | `spatial_layers kind=foret_publique` created_at min/max = 2026-09-14 / 2026-09-14 |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : BD TOPO 3.5 La Réunion édition 2026-09-15 (BDTOPO_3-5_TOUSTHEMES_SHP_RGR92UTM40S_D974_2026-09-15, publiée le 2026-10-05), aucune version ONF distincte publiée pour la couche forêts  
Date/millésime publié : 2026-09-15 · Cadence du producteur : trimestrielle (frequency quarterly sur data.gouv)  
Preuve : https://data.geopf.fr/telechargement/resource/BDTOPO?zone=D974&page=4 + https://www.data.gouv.fr/api/1/datasets/bd-topo-r/ + https://data.geopf.fr/wfs/ows?SERVICE=WFS&REQUEST=GetCapabilities&VERSION=2.0.0  
Lu sur la page : Flux IGN page 4/4 : « BDTOPO_3-5_TOUSTHEMES_SHP_RGR92UTM40S_D974_2026-09-15 » editionDate 2026-09-15 updated 2026-10-05T14:59:00+01:00 , data.gouv BD TOPO last_modified 2026-11-12 frequency quarterly , WFS Géoplateforme répond (WFS 2.0.0, updateSequence 5980, espace de noms BDTOPO_V3) sans date de couche , geoservices.ign.fr/bdtopo redirige 301 vers cartes.gouv.fr (page non lisible sans JavaScript)

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `api`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 2026-11-12T00:00:00+00:00 », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `ok` ; ingestion ONE-SHOT à la main (`labuse ingest-…`), aucune relance planifiée.

**Verdict fraîcheur — LOCAL : INVÉRIFIABLE — édition BD TOPO non enregistrée (« non datée ; Saint-Paul »), dernière édition IGN 2026-09-15**  
**Verdict fraîcheur — PROD : INVÉRIFIABLE — édition non enregistrée**  
**Écart local ↔ prod** : millésime : local « BD TOPO V3 — forêts, édition non datée ; Saint-Paul » ≠ prod « BD TOPO® V3 — forêt publique (IGN) »; last_sync : local « 2026-12-05 11:30:10.950424+04 » ≠ prod « — »; kind `foret_publique` : 76 lignes local / 65 prod.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : aucune table ni couche déclarée (voir statut et note registre).
URL/fichier appelé : https://data.geopf.fr/wfs/ows. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `spatial_layers kind=foret_publique` | 76 | 65 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=8 |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=8) : **certaines**
- `kind:foret_publique` (clé : géométrie ∩ contour communal) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 10 | 7 | | Bras-Panon | 8 | 7 |
  | Entre-Deux | 5 | 4 | | L'Étang-Salé | 6 | 5 |
  | Petite-Île | 4 | 4 | | La Plaine-des-Palmistes | 8 | 8 |
  | Le Port **0** | 0 | 0 | | La Possession | 9 | 5 |
  | Saint-André | 5 | 4 | | Saint-Benoît | 16 | 14 |
  | Saint-Denis | 12 | 8 | | Saint-Joseph | 13 | 13 |
  | Saint-Leu | 8 | 4 | | Saint-Louis | 9 | 7 |
  | Saint-Paul | 14 | 7 | | Saint-Pierre | 3 | 3 |
  | Saint-Philippe | 9 | 9 | | Sainte-Marie | 6 | 4 |
  | Sainte-Rose | 11 | 11 | | Sainte-Suzanne | 3 | 2 |
  | Salazie | 14 | 10 | | Le Tampon | 9 | 9 |
  | Les Trois-Bassins | 8 | 4 | | Cilaos | 12 | 8 |

**À signaler** : `kind:foret_publique` : 1 commune(s) à 0 — Le Port (famille `foret_publique`, attendu certaines).

**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/api/resume.py:44` (foret_publique) ; `src/labuse/api/served_cascade.py:173` (foret_publique) ; `src/labuse/api/app.py:61` (foret_publique) … (+1) |
| fiche commune | NON | aucun lecteur trouvé |
| couches de la carte | NON | aucun lecteur trouvé |
| filtres | NON | aucun lecteur trouvé |
| outils (menu Outils) | NON | aucun lecteur trouvé |
| exports PDF/Excel | **OUI** | `src/labuse/flash/data.py:74` (foret_publique) ; `src/labuse/flash/data.py:489` (foret_publique) ; `src/labuse/api/pdf_premium.py:610` (foret_publique) |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | **OUI** | `src/labuse/cascade/layers/phase1.py:133` (foret_publique) ; `src/labuse/scoring/cascade_v2.py:85` (foret_publique) ; `src/labuse/scoring/dryrun.py:306` (foret_publique) |
| moteur de faisabilité | NON | aucun lecteur trouvé |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : **aucune donnée déclarée sur ce réservoir** (`registre/donnees.py`).
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : couche_carte 1.

**Lue par** : 3 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « Forêts publiques (ONF) » / « BD TOPO® V3 — forêt publique (IGN) » (prod) — le millésime LOCAL dit « Saint-Paul » alors que la couche couvre l'île (comptes par commune ci-dessus) — étiquette fausse en local ; prod correcte.

## C. Doublons

**C1. Doublon de source** : OUI — thème « forêt publique » de la BD TOPO (fiche 17) ; même édition IGN.

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `spatial_layers kind=foret_publique` — identiques (géométrie+subtype+name+attrs) : local **11** / prod **0** ; même géométrie+subtype (attrs différents) : local 11 / prod 0 ; commune renseignée ≠ géométrie : local **4** / prod **0** ; commune NULL : local 65 / prod 65 ; data_source_id NULL : local 0 / prod 0.

## Verdict de la fiche

**À CORRIGER**

- [propreté] édition BD TOPO non enregistrée local et prod ; local porte « Saint-Paul » (étiquette fausse)
- [propreté] kind=foret_publique : 11 ligne(s) strictement identique(s) en local / 0 en prod — effet client : aucun compteur client sommant ces lignes sans DISTINCT identifié — à confirmer (NON VÉRIFIÉ)
- [propreté] kind=foret_publique : 4 (local) / 0 (prod) ligne(s) dont la colonne commune ne correspond pas à la géométrie — fausse les comptages par commune si cette colonne est lue ; cause vue sur échantillon (cimetières) : ingestion par bbox de commune, l'objet voisin est inséré sous la commune demandée
- [propreté] couverture : `kind:foret_publique` : 1 commune(s) à 0 — Le Port (famille `foret_publique`, attendu certaines) — le client lit « rien à signaler » là où la donnée est absente

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
