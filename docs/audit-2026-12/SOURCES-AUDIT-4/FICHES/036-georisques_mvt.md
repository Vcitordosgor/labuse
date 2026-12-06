# Fiche 36 — Géorisques — mouvements de terrain

**Statut** `connecte` · **slug réservoir** `georisques_mvt` · **catégorie** risques · **producteur déclaré** BRGM / Géorisques · **accès** REST
URL documentation : https://www.georisques.gouv.fr/doc-api  
URL endpoint : https://www.georisques.gouv.fr/api/v1/mvt  
Nature registre : `propre` · tables déclarées : `spatial_layers` · couches (kind) : `mvt`

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | Dates de mise à jour par événement (base évolutive) | Géorisques mouvements de terrain — extrait 974 du 26/11/2026 |
| horizon de la donnée (`source_horizon_at`) | — | — |
| dernière ingestion (`last_sync_at`) | 2026-12-05 09:58:41 | 2026-11-26 22:20:36 |
| mode de remplissage / cadence prévue chez nous | one_shot / — (365 j) | one_shot / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `spatial_layers kind=mvt` created_at min/max = 2026-09-14 / 2026-12-05 | `spatial_layers kind=mvt` created_at min/max = 2026-09-14 / 2026-11-26 |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : base évolutive, date_maj par événement, plus récente observée 2026-10-10 (commune 97411)  
Date/millésime publié : 2026-10-10 · Cadence du producteur : continue (dates par événement), cadence non annoncée  
Preuve : https://www.georisques.gouv.fr/api/v1/mvt?code_insee=97411&page=1&page_par_page=3  
Lu sur la page : API mvt code_insee=97411 : 452 résultats, date_maj=2026-10-10 sur les 10 premiers enregistrements (date_debut 2025-02-28), page documentation georisques.gouv.fr/risques/mouvements-de-terrain/donnees et /doc-api en HTTP 406, échantillon 97416 date_maj max 2013-09-04

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `temoin`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 2:520e907309bf538b », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `nouvelle_version` ; ingestion ONE-SHOT à la main (`labuse ingest-…`), aucune relance planifiée.

**Verdict fraîcheur — LOCAL : À JOUR (dernière date_maj observée 2026-10-10 ; sync 05/12)**  
**Verdict fraîcheur — PROD : À JOUR (sync 26/11)**  
**Écart local ↔ prod** : millésime : local « Dates de mise à jour par événement (base évolutive) » ≠ prod « Géorisques mouvements de terrain — extrait 974 du 26/11/2026 »; last_sync : local « 2026-12-05 09:58:41.622488+04 » ≠ prod « 2026-11-26 22:20:36.322531+04 »; kind `mvt` : 3101 lignes local / 3268 prod.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : couche `mvt` → `src/labuse/ingestion/georisques_layers.py` KIND_SOURCE (source déclarée « Géorisques — mouvements de terrain »).
URL/fichier appelé : https://www.georisques.gouv.fr/api/v1/mvt. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `spatial_layers kind=mvt` | 3101 | 3268 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=36 |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=36) : **certaines**
- `kind:mvt` (clé : géométrie ∩ contour communal) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 35 | 36 | | Bras-Panon | 13 | 13 |
  | Entre-Deux | 99 | 99 | | L'Étang-Salé | 38 | 38 |
  | Petite-Île | 55 | 60 | | La Plaine-des-Palmistes | 15 | 16 |
  | Le Port *faible* | 2 | 2 | | La Possession | 180 | 215 |
  | Saint-André | 361 | 366 | | Saint-Benoît | 29 | 31 |
  | Saint-Denis | 372 | 447 | | Saint-Joseph | 97 | 106 |
  | Saint-Leu | 148 | 152 | | Saint-Louis | 229 | 242 |
  | Saint-Paul | 178 | 178 | | Saint-Pierre *faible* | 30 | 30 |
  | Saint-Philippe | 8 | 8 | | Sainte-Marie | 43 | 44 |
  | Sainte-Rose | 20 | 21 | | Sainte-Suzanne | 25 | 25 |
  | Salazie | 771 | 773 | | Le Tampon | 79 | 81 |
  | Les Trois-Bassins | 21 | 21 | | Cilaos | 252 | 264 |


**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/api/served_cascade.py:175` (mvt) |
| fiche commune | **OUI** | `src/labuse/api/exposition_commune.py:61` (mvt) |
| couches de la carte | NON | aucun lecteur trouvé |
| filtres | **OUI** | `src/labuse/filtres/sources.py:215` (mvt) |
| outils (menu Outils) | NON | aucun lecteur trouvé |
| exports PDF/Excel | **OUI** | `src/labuse/flash/data.py:62` (mvt) ; `src/labuse/flash/data.py:443` (mvt) ; `src/labuse/api/pdf_premium.py:613` (mvt) |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | **OUI** | `src/labuse/cascade/layers/etage1.py:249` (mvt) ; `src/labuse/cascade/context.py:261` (mvt) |
| moteur de faisabilité | NON | aucun lecteur trouvé |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 3 donnée(s) déclarée(s) sur ce réservoir — `n_vigilances` (Vigilances) → robinets fiche, outil ; `aleas_parcelle_liste` (Aléas de la parcelle) → robinets fiche ; `contraintes_parcelle_liste` (Contraintes relevées (liste)) → robinets pdf.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : fiche_commune 1, outil 3, filtre 1.

**Lue par** : 5 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « Géorisques — mouvements de terrain » / « Géorisques mouvements de terrain — extrait 974 du 26/11/2026 » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : PARTIEL — API Géorisques (fiche 4).

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `spatial_layers kind=mvt` — identiques (géométrie+subtype+name+attrs) : local **0** / prod **0** ; même géométrie+subtype (attrs différents) : local 348 / prod 353 ; commune renseignée ≠ géométrie : local **55** / prod **55** ; commune NULL : local 0 / prod 0 ; data_source_id NULL : local 0 / prod 0.

## Verdict de la fiche

**À CORRIGER**

- [propreté] kind=mvt : 55 (local) / 55 (prod) ligne(s) dont la colonne commune ne correspond pas à la géométrie — fausse les comptages par commune si cette colonne est lue ; cause vue sur échantillon (cimetières) : ingestion par bbox de commune, l'objet voisin est inséré sous la commune demandée

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
