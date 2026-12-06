# Fiche 105 — GPU — emplacements réservés (prescriptions CNIG)

**Statut** `connecte` · **slug réservoir** `gpu_prescriptions_er` · **catégorie** urbanisme · **producteur déclaré** IGN / Géoportail de l'urbanisme (prescriptions des PLU) · **accès** REST/GeoJSON
URL documentation : https://apicarto.ign.fr/api/doc/gpu  
URL endpoint : https://apicarto.ign.fr/api/gpu/prescription-surf  
Note registre (`registre/tables.py`) : réservoir LOGIQUE sur la famille ER du kind plu_gpu_prescription (typepsc 05 + rescue libellé — même canal que gpu_plu_api_carto)
Nature registre : `logique` · tables déclarées : `spatial_layers` · couches (kind) : `plu_gpu_prescription`

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | GPU — prescriptions typepsc 05 (idurba par commune) | GPU — prescriptions typepsc 05 (idurba par commune) |
| horizon de la donnée (`source_horizon_at`) | — | — |
| dernière ingestion (`last_sync_at`) | — | 2026-11-26 23:40:38 |
| mode de remplissage / cadence prévue chez nous | en_direct / — (— j) | en_direct / — (— j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `spatial_layers kind=plu_gpu_prescription` created_at min/max = 2026-06-28 / 2026-11-22 | `spatial_layers kind=plu_gpu_prescription` created_at min/max = 2026-06-28 / 2026-11-26 |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : GPU flux continu — dernière publication nationale affichée « Samedi 05 Décembre 2026 à 09h45 » (KEMBS), DU_97411 Saint-Denis = 97411_PLU_20260805 gpu_timestamp 2026-08-24, apicarto module GpU v2.10.6  
Date/millésime publié : 2026-12-05 · Cadence du producteur : continue (publications au fil de l'eau par les autorités compétentes), fréquence non énoncée par le producteur  
Preuve : https://www.geoportail-urbanisme.gouv.fr/  
Lu sur la page : Accueil GPU : « La base du service contient actuellement : » ~12 820 documents d'urbanisme, dernières publications KEMBS 05/12/2026 09h45, SUCCIEU 05/12/2026, PLUi Pays de Gex 05/12/2026, bandeau « Un incident est en cours sur l'alimentation du Géoportail de l'urbanisme ». apicarto gpu.yml « Module urbanisme (GpU) » version 2.10.6 sans date de données, /api/gpu/document?partition=DU_97411 → name 97411_PLU_20260805, gpu_status production, gpu_timestamp 2026-08-24T10:12 (prescriptions typepsc 05 servies par partition)

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `temoin`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 1 », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `ok` ; lecture en direct de l'API à la requête (pas de stock).

**Verdict fraîcheur — LOCAL : À JOUR (flux GPU en direct ; stock kind plu_gpu_prescription daté par created_at)**  
**Verdict fraîcheur — PROD : À JOUR (sync 26/11/2026)**  
**Écart local ↔ prod** : last_sync : local « — » ≠ prod « 2026-11-26 23:40:38.108747+04 »; kind `plu_gpu_prescription` : 10498 lignes local / 10502 prod.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : couche `plu_gpu_prescription` → `src/labuse/ingestion/layers_ingest.py` KIND_SOURCE (source déclarée « Urbanisme PLU/GPU (API Carto) »).
URL/fichier appelé : https://apicarto.ign.fr/api/gpu/prescription-surf. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `spatial_layers kind=plu_gpu_prescription` | 10498 | 10502 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=3 |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=105) : **communes_a_plu**
- `kind:plu_gpu_prescription` (clé : géométrie ∩ contour communal) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 108 | 108 | | Bras-Panon | 428 | 428 |
  | Entre-Deux | 514 | 514 | | L'Étang-Salé | 150 | 150 |
  | Petite-Île *faible* | 16 | 16 | | La Plaine-des-Palmistes | 896 | 896 |
  | Le Port | 197 | 197 | | La Possession | 106 | 106 |
  | Saint-André *faible* | 25 | 30 | | Saint-Benoît | 574 | 574 |
  | Saint-Denis | 2916 | 2916 | | Saint-Joseph | 457 | 456 |
  | Saint-Leu *faible* | 24 | 24 | | Saint-Louis | 529 | 529 |
  | Saint-Paul | 429 | 429 | | Saint-Pierre | 727 | 727 |
  | Saint-Philippe *faible* | 6 | 6 | | Sainte-Marie | 712 | 712 |
  | Sainte-Rose | 65 | 64 | | Sainte-Suzanne | 139 | 139 |
  | Salazie | 813 | 813 | | Le Tampon | 622 | 622 |
  | Les Trois-Bassins | 264 | 264 | | Cilaos | 222 | 222 |


**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/api/servitudes.py:56` (plu_gpu_prescription) ; `src/labuse/api/servitudes.py:313` (plu_gpu_prescription) ; `src/labuse/api/servitudes.py:632` (plu_gpu_prescription) … (+8) |
| fiche commune | NON | aucun lecteur trouvé |
| couches de la carte | **OUI** | `src/labuse/couche_intersection.py:37` (plu_gpu_prescription) ; `src/labuse/couche_intersection.py:39` (plu_gpu_prescription) ; `src/labuse/api/couches_tuyau.py:59` (plu_gpu_prescription) … (+1) |
| filtres | **OUI** | `src/labuse/filtres/sources.py:498` (plu_gpu_prescription) ; `src/labuse/filtres/sources.py:510` (plu_gpu_prescription) ; `src/labuse/filtres/sources.py:518` (plu_gpu_prescription) … (+2) |
| outils (menu Outils) | **OUI** (2 outil(s)) | Assemblage — `src/labuse/assemblage.py:318` ; Gabarit réglementaire — `src/labuse/gabarit/builder.py:979` |
| exports PDF/Excel | **OUI** | `src/labuse/flash/data.py:192` (plu_gpu_prescription) |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | NON | aucun lecteur trouvé |
| moteur de faisabilité | **OUI** | `src/labuse/implantation/terrain.py:26` (plu_gpu_prescription) ; `src/labuse/implantation/terrain.py:153` (plu_gpu_prescription) ; `src/labuse/implantation/terrain.py:160` (plu_gpu_prescription) … (+2) |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 3 donnée(s) déclarée(s) sur ce réservoir — `er_emplacement_reserve` (Emplacement réservé (ER)) → robinets fiche ; `er_couche` (Emplacements réservés (couche)) → robinets couche ; `dispositifs_parcelle` (Dispositifs et périmètres (parcelle)) → robinets fiche.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : fiche_parcelle 1, filtre 1.

**Lue par** : 6 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « GPU — emplacements réservés (prescriptions CNIG) » / « GPU — prescriptions typepsc 05 (idurba par commune) » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : PARTIEL — même flux GPU que 3 ; 105 et 106 lisent le MÊME kind `plu_gpu_prescription` (typepsc 05 vs 01).

**C2. Doublon de branchement** : OUI — 105 et 106 lisent le même kind `plu_gpu_prescription` filtré par typepsc : un même objet mal typé bascule d'une fiche à l'autre.

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `spatial_layers kind=plu_gpu_prescription` — identiques (géométrie+subtype+name+attrs) : local **7** / prod **6** ; même géométrie+subtype (attrs différents) : local 7 / prod 6 ; commune renseignée ≠ géométrie : local **26** / prod **25** ; commune NULL : local 0 / prod 0 ; data_source_id NULL : local 0 / prod 0.

## Verdict de la fiche

**À CORRIGER**

- [propreté] kind=plu_gpu_prescription : 7 ligne(s) strictement identique(s) en local / 6 en prod — effet client : aucun compteur client sommant ces lignes sans DISTINCT identifié — à confirmer (NON VÉRIFIÉ)
- [propreté] kind=plu_gpu_prescription : 26 (local) / 25 (prod) ligne(s) dont la colonne commune ne correspond pas à la géométrie — fausse les comptages par commune si cette colonne est lue ; cause vue sur échantillon (cimetières) : ingestion par bbox de commune, l'objet voisin est inséré sous la commune demandée

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
