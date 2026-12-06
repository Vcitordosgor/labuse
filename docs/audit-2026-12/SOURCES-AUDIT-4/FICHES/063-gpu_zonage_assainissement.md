# Fiche 63 — GPU — zonages d'assainissement

**Statut** `connecte` · **slug réservoir** `gpu_zonage_assainissement` · **catégorie** urbanisme · **producteur déclaré** IGN / Géoportail de l'urbanisme · **accès** REST/GeoJSON
URL documentation : https://apicarto.ign.fr/api/doc/gpu  
URL endpoint : https://apicarto.ign.fr/api/gpu/municipality/document/info-surf  
Nature registre : `propre` · tables déclarées : `spatial_layers`, `parcel_anc` · couches (kind) : `zonage_assainissement`

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | GPU — idurba par commune ; SIG 4/24 au 11/07/2026 | GPU — idurba par commune ; SIG 4/24 au 11/07/2026 |
| horizon de la donnée (`source_horizon_at`) | 2026-12-31 | 2026-12-31 |
| dernière ingestion (`last_sync_at`) | — | — |
| mode de remplissage / cadence prévue chez nous | one_shot / — (365 j) | one_shot / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `parcel_anc.updated_at` max = 2026-07-11 21:29:15.167331+04<br>`spatial_layers kind=zonage_assainissement` created_at min/max = 2026-07-11 / 2026-07-11 | `parcel_anc.updated_at` max = 2026-07-11 21:29:15.167331+04<br>`spatial_layers kind=zonage_assainissement` created_at min/max = 2026-07-11 / 2026-07-11 |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : Flux continu GPU (API apicarto v2.10.6) — réponse horodatée 2026-12-06T05:31:47Z pour insee 97411  
Date/millésime publié : 2026-12-06 · Cadence du producteur : continue (publications quotidiennes sur geoportail-urbanisme.gouv.fr, dernières le 05/12/2026)  
Preuve : https://apicarto.ign.fr/api/gpu/municipality?insee=97411 et https://www.geoportail-urbanisme.gouv.fr/  
Lu sur la page : L'endpoint municipality répond (SAINT-DENIS, is_rnu false, timeStamp 2026-12-06T05:31:47.365Z), la page d'accueil GPU affiche 12820 documents d'urbanisme et des publications datées « Samedi 05 Décembre 2026 » avec un bandeau « incident en cours sur l'alimentation du géoportail », la doc apicarto (gpu.yml, version 2.10.6) ne publie aucune date de fraîcheur ni cadence, et aucune date propre à l'assainissement/typeinf n'est publiée

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `temoin`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 1 », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `ok` ; ingestion ONE-SHOT à la main (`labuse ingest-…`), aucune relance planifiée.

**Verdict fraîcheur — LOCAL : INVÉRIFIABLE (flux GPU, 4/24 communes au SIG ; last_sync vide)**  
**Verdict fraîcheur — PROD : INVÉRIFIABLE**  
**Écart local ↔ prod** : aucun sur les colonnes `data_sources` comparées ni sur les comptes.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : couche `zonage_assainissement` → `src/labuse/ingestion/layers_ingest.py` KIND_SOURCE (source déclarée « GPU — zonages d'assainissement »); `parcel_anc` écrite par `src/labuse/ingestion/anc.py:298` (INSERT INTO).
URL/fichier appelé : https://apicarto.ign.fr/api/gpu/municipality/document/info-surf. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `parcel_anc` | 278685 | 278685 | colonne `idu` (idu cadastral) |
| `spatial_layers kind=zonage_assainissement` | 258 | 258 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=63 |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=63) : **communes_a_plu**
- `kind:zonage_assainissement` (clé : géométrie ∩ contour communal) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 1 | 1 | | Bras-Panon **0** | 0 | 0 |
  | Entre-Deux **0** | 0 | 0 | | L'Étang-Salé | 20 | 20 |
  | Petite-Île **0** | 0 | 0 | | La Plaine-des-Palmistes **0** | 0 | 0 |
  | Le Port | 92 | 92 | | La Possession | 3 | 3 |
  | Saint-André **0** | 0 | 0 | | Saint-Benoît **0** | 0 | 0 |
  | Saint-Denis | 119 | 119 | | Saint-Joseph **0** | 0 | 0 |
  | Saint-Leu **0** | 0 | 0 | | Saint-Louis *faible* | 1 | 1 |
  | Saint-Paul | 27 | 27 | | Saint-Pierre **0** | 0 | 0 |
  | Saint-Philippe **0** | 0 | 0 | | Sainte-Marie *faible* | 1 | 1 |
  | Sainte-Rose **0** | 0 | 0 | | Sainte-Suzanne **0** | 0 | 0 |
  | Salazie **0** | 0 | 0 | | Le Tampon **0** | 0 | 0 |
  | Les Trois-Bassins **0** | 0 | 0 | | Cilaos **0** | 0 | 0 |
  Couverture partielle DÉCLARÉE au client dans le millésime (« SIG 4/24 au 11/07/2026 ») : défaut rétrogradé en propreté.

- `parcel_anc` (clé : idu) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 4878 | 4878 | | Bras-Panon | 4393 | 4393 |
  | Entre-Deux | 3222 | 3222 | | L'Étang-Salé | 5966 | 5966 |
  | Petite-Île | 6595 | 6595 | | La Plaine-des-Palmistes | 3932 | 3932 |
  | Le Port | 7042 | 7042 | | La Possession | 9280 | 9280 |
  | Saint-André | 17166 | 17166 | | Saint-Benoît | 13266 | 13266 |
  | Saint-Denis | 27538 | 27538 | | Saint-Joseph | 16438 | 16438 |
  | Saint-Leu | 13461 | 13461 | | Saint-Louis | 19970 | 19970 |
  | Saint-Paul | 32045 | 32045 | | Saint-Pierre | 29355 | 29355 |
  | Saint-Philippe | 2408 | 2408 | | Sainte-Marie | 10861 | 10861 |
  | Sainte-Rose | 3036 | 3036 | | Sainte-Suzanne | 8210 | 8210 |
  | Salazie | 3661 | 3661 | | Le Tampon | 29456 | 29456 |
  | Les Trois-Bassins | 2943 | 2943 | | Cilaos | 3563 | 3563 |

**À signaler** : `kind:zonage_assainissement` : 16 commune(s) à 0 — Bras-Panon, Entre-Deux, Petite-Île, La Plaine-des-Palmistes, Saint-André, Saint-Benoît, Saint-Joseph, Saint-Leu, Saint-Pierre, Saint-Philippe, Sainte-Rose, Sainte-Suzanne, Salazie, Le Tampon, Les Trois-Bassins, Cilaos (famille `zonage_assainissement`, attendu communes_a_plu).

**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/api/app.py:7071` (parcel_anc) ; `src/labuse/api/servitudes.py:46` (zonage_assainissement) ; `src/labuse/api/servitudes.py:274` (zonage_assainissement) … (+1) |
| fiche commune | NON | aucun lecteur trouvé |
| couches de la carte | NON | aucun lecteur trouvé |
| filtres | NON | aucun lecteur trouvé |
| outils (menu Outils) | **OUI** (1 outil(s)) | ANC (service) — `src/labuse/anc_service.py:15` |
| exports PDF/Excel | **OUI** | `src/labuse/flash/data.py:106` (parcel_anc) ; `src/labuse/flash/data.py:728` (parcel_anc) |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | NON | aucun lecteur trouvé |
| moteur de faisabilité | **OUI** | `src/labuse/implantation/lotissement.py:259` (zonage_assainissement) ; `src/labuse/faisabilite/viabilisation_build.py:195` (zonage_assainissement) |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 1 donnée(s) déclarée(s) sur ce réservoir — `part_logements_egout_pct` (Logements raccordés à l'égout) → robinets fiche.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : fiche_parcelle 1, outil 3.

**Lue par** : 4 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « GPU — zonages d'assainissement » / « GPU — idurba par commune ; SIG 4/24 au 11/07/2026 » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : PARTIEL — même flux GPU que 3 ; 67 est son alias déclaré (`alias_de`=63).

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `parcel_anc` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.
- `spatial_layers kind=zonage_assainissement` — identiques (géométrie+subtype+name+attrs) : local **0** / prod **0** ; même géométrie+subtype (attrs différents) : local 0 / prod 0 ; commune renseignée ≠ géométrie : local **0** / prod **0** ; commune NULL : local 0 / prod 0 ; data_source_id NULL : local 0 / prod 0.

## Verdict de la fiche

**À CORRIGER**

- [propreté] couverture : `kind:zonage_assainissement` : 16 commune(s) à 0 — Bras-Panon, Entre-Deux, Petite-Île, La Plaine-des-Palmistes, Saint-André, Saint-Benoît, Saint-Joseph, Saint-Leu, Saint-Pierre, Saint-Philippe, Sainte-Rose, Sainte-Suzanne, Salazie, Le Tampon, Les Trois-Bassins, Cilaos (famille `zonage_assainissement`, attendu communes_a_plu) — le client lit « rien à signaler » là où la donnée est absente

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
