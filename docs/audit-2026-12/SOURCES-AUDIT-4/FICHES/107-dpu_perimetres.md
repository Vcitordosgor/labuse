# Fiche 107 — GPU — droit de préemption urbain (info-surf)

**Statut** `connecte` · **slug réservoir** `dpu_perimetres` · **catégorie** urbanisme · **producteur déclaré** IGN / Géoportail de l'urbanisme (informations des PLU) · **accès** REST/GeoJSON
URL documentation : https://apicarto.ign.fr/api/doc/gpu  
URL endpoint : https://apicarto.ign.fr/api/gpu/info-surf  
Nature registre : `propre` · tables déclarées : `spatial_layers` · couches (kind) : `dpu`

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | GPU typeinf 04 — partiel, non-publiées listées | GPU typeinf 04 — partiel, non-publiées listées |
| horizon de la donnée (`source_horizon_at`) | — | — |
| dernière ingestion (`last_sync_at`) | — | — |
| mode de remplissage / cadence prévue chez nous | job_sur_clic / — (190 j) | job_sur_clic / — (190 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `spatial_layers kind=dpu` created_at min/max = 2026-12-01 / 2026-12-01 | `spatial_layers kind=dpu` created_at min/max = 2026-09-13 / 2026-09-13 |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : flux GPU continu — info_surf typeinf 04 « Droit de préemption urbain » DU_97411 (PLU 97411_PLU_20260805, 41 objets, gpu_timestamp 2026-08-24) , accueil GPU : dernier document publié le 05/12/2026 et bannière « incident en cours sur l'alimentation »  
Date/millésime publié : 2026-12-05 · Cadence du producteur : continue (publications quotidiennes par les collectivités, timestamp par document)  
Preuve : https://data.geopf.fr/wfs/ows?SERVICE=WFS&VERSION=2.0.0&REQUEST=GetFeature&TYPENAMES=wfs_du:info_surf&outputFormat=application/json&count=10&CQL_FILTER=partition='DU_97411' AND typeinf='04' + https://www.geoportail-urbanisme.gouv.fr/ + https://apicarto.ign.fr/api/gpu/info-surf?geom=...  
Lu sur la page : WFS GPU : libelle « Droit de préemption urbain », datvalid 20260805, gpu_timestamp 2026-08-24T10:12:05Z, numberMatched 41 , accueil GPU : « Le PLU de la commune KEMBS a été publié le Samedi 05 Décembre 2026 à 09h45 » et « Un incident est en cours sur l'alimentation du Géoportail de l'urbanisme » , apicarto info-surf répond (version API 2.10.6) sans date de millésime propre

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `temoin`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 1 », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `ok` ; injection « sur clic » (classe B : geste admin à la demande), aucune relance planifiée.

**Verdict fraîcheur — LOCAL : INVÉRIFIABLE (flux GPU partiel ; last_sync vide, mode job_sur_clic 190 j)**  
**Verdict fraîcheur — PROD : INVÉRIFIABLE**  
**Écart local ↔ prod** : kind `dpu` : 303 lignes local / 202 prod.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : aucune table ni couche déclarée (voir statut et note registre).
URL/fichier appelé : https://apicarto.ign.fr/api/gpu/info-surf. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `spatial_layers kind=dpu` | 303 | 202 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=107 |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=107) : **certaines, communes_a_plu**
- `kind:dpu` (clé : géométrie ∩ contour communal) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons **0** | 0 | 0 | | Bras-Panon **0** | 0 | 0 |
  | Entre-Deux **0** | 0 | 0 | | L'Étang-Salé **0** | 0 | 0 |
  | Petite-Île **0** | 0 | 0 | | La Plaine-des-Palmistes **0** | 0 | 0 |
  | Le Port | 101 | 0 | | La Possession | 7 | 0 |
  | Saint-André **0** | 0 | 0 | | Saint-Benoît **0** | 0 | 0 |
  | Saint-Denis | 40 | 40 | | Saint-Joseph **0** | 0 | 0 |
  | Saint-Leu **0** | 0 | 0 | | Saint-Louis **0** | 0 | 0 |
  | Saint-Paul | 158 | 158 | | Saint-Pierre *faible* | 1 | 1 |
  | Saint-Philippe **0** | 0 | 0 | | Sainte-Marie | 6 | 6 |
  | Sainte-Rose **0** | 0 | 0 | | Sainte-Suzanne **0** | 0 | 0 |
  | Salazie **0** | 0 | 0 | | Le Tampon *faible* | 2 | 2 |
  | Les Trois-Bassins | 1 | 1 | | Cilaos **0** | 0 | 0 |
  Couverture partielle DÉCLARÉE au client dans le millésime (« partiel, non-publiées listées ») : défaut rétrogradé en propreté.

**À signaler** : `kind:dpu` : 16 commune(s) à 0 — Les Avirons, Bras-Panon, Entre-Deux, L'Étang-Salé, Petite-Île, La Plaine-des-Palmistes, Saint-André, Saint-Benoît, Saint-Joseph, Saint-Leu, Saint-Louis, Saint-Philippe, Sainte-Rose, Sainte-Suzanne, Salazie, Cilaos (famille `dpu`, attendu communes_a_plu).

**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/api/servitudes.py:50` (dpu) ; `src/labuse/api/servitudes.py:194` (dpu) ; `src/labuse/api/servitudes.py:299` (dpu) … (+10) |
| fiche commune | NON | aucun lecteur trouvé |
| couches de la carte | **OUI** | `src/labuse/couche_intersection.py:36` (dpu) ; `src/labuse/couche_intersection.py:39` (dpu) |
| filtres | **OUI** | `src/labuse/filtres/sources.py:542` (dpu) ; `src/labuse/filtres/sources.py:543` (dpu) ; `src/labuse/filtres/sources.py:547` (dpu) … (+1) |
| outils (menu Outils) | **OUI** (1 outil(s)) | api/modules.py (outils serveur) — `src/labuse/api/modules.py:2670` |
| exports PDF/Excel | **OUI** | `src/labuse/exports/robinet_fiche.py:253` (dpu) ; `src/labuse/exports/robinet_fiche.py:263` (dpu) ; `src/labuse/exports/oracle_dossier.py:157` (dpu) … (+2) |
| Copilote | **OUI** | `src/labuse/copilote_v2/resume_fiche.py:259` (dpu) ; `src/labuse/copilote_v2/resume_fiche.py:674` (dpu) ; `src/labuse/api/fiche_ask.py:193` (dpu) |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | **OUI** | `src/labuse/cascade/layers/phase1.py:565` (dpu) ; `src/labuse/cascade/layers/phase1.py:572` (dpu) |
| moteur de faisabilité | NON | aucun lecteur trouvé |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 3 donnée(s) déclarée(s) sur ce réservoir — `dpu_perimetre` (Droit de préemption urbain (DPU)) → robinets fiche ; `dpu_couche` (Droit de préemption urbain (couche)) → robinets couche ; `dispositifs_parcelle` (Dispositifs et périmètres (parcelle)) → robinets fiche.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : fiche_parcelle 1, outil 1, filtre 1.

**Lue par** : 7 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « GPU — droit de préemption urbain (info-surf) » / « GPU typeinf 04 — partiel, non-publiées listées » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : PARTIEL — même flux GPU (info-surf typeinf 04) que 63/67.

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `spatial_layers kind=dpu` — identiques (géométrie+subtype+name+attrs) : local **0** / prod **0** ; même géométrie+subtype (attrs différents) : local 0 / prod 0 ; commune renseignée ≠ géométrie : local **1** / prod **1** ; commune NULL : local 0 / prod 0 ; data_source_id NULL : local 0 / prod 0.

## Verdict de la fiche

**À CORRIGER**

- [propreté] kind=dpu : 1 (local) / 1 (prod) ligne(s) dont la colonne commune ne correspond pas à la géométrie — fausse les comptages par commune si cette colonne est lue ; cause vue sur échantillon (cimetières) : ingestion par bbox de commune, l'objet voisin est inséré sous la commune demandée
- [propreté] couverture : `kind:dpu` : 16 commune(s) à 0 — Les Avirons, Bras-Panon, Entre-Deux, L'Étang-Salé, Petite-Île, La Plaine-des-Palmistes, Saint-André, Saint-Benoît, Saint-Joseph, Saint-Leu, Saint-Louis, Saint-Philippe, Sainte-Rose, Sainte-Suzanne, Salazie, Cilaos (famille `dpu`, attendu communes_a_plu) — le client lit « rien à signaler » là où la donnée est absente

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
