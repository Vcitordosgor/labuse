# Fiche 30 — DEAL Réunion — PPR / aléas

**Statut** `connecte` · **slug réservoir** `deal_ppr` · **catégorie** risques · **producteur déclaré** DEAL Réunion (Lizmap) · **accès** WFS/GeoJSON
URL documentation : https://deal974.lizmap.com/cartes/index.php/view/map?repository=02sprinr&project=01risque  
URL endpoint : https://deal974.lizmap.com/cartes/index.php/lizmap/service?repository=02sprinr&project=01risque  
Nature registre : `propre` · tables déclarées : `spatial_layers` · couches (kind) : `ppr`, `georisque_alea`

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | PPR/PPRL approuvés 2011–2026 (arrêtés, DEAL Réunion) | PPR/PPRL approuvés, état et aléas DEAL au 26/11/2026 |
| horizon de la donnée (`source_horizon_at`) | 2026-12-31 | 2026-11-26 |
| dernière ingestion (`last_sync_at`) | 2026-12-05 11:12:38 | 2026-11-26 23:54:59 |
| mode de remplissage / cadence prévue chez nous | one_shot / — (365 j) | one_shot / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `spatial_layers kind=ppr` created_at min/max = 2026-06-30 / 2026-12-01<br>`spatial_layers kind=georisque_alea` created_at min/max = 2026-09-14 / 2026-12-05 | `spatial_layers kind=ppr` created_at min/max = 2026-06-30 / 2026-11-26<br>`spatial_layers kind=georisque_alea` created_at min/max = 2026-09-14 / 2026-11-26 |

**Producteur, vérifié en ligne le 2026-12-06** (NON VÉRIFIÉ) : service WMS « Aléas littoraux et continentaux, PPR approuvés et TRI » accessible, aucune date de millésime pour les couches PPR  
Date/millésime publié : NON VÉRIFIÉ · Cadence du producteur : non énoncée  
Preuve : https://deal974.lizmap.com/cartes/index.php/lizmap/service?repository=02sprinr&project=01risque&SERVICE=WMS&REQUEST=GetCapabilities  
Lu sur la page : GetCapabilities WMS 1.3.0 lu en entier : couches PPR_et_aleas_littoraux, PPR_et_aleas_continentaux, PPL_approuves (PPRL approuvés), PPR_APPROUVE sans aucune date dans titres ou résumés (seules dates : ortho 2011 mouvement de terrain, EAIP « transmise par le SDES en 2024 », PAPI 2002/2017), carte Lizmap charge sans date, getProjectConfig sans date

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `temoin`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 2:a7bc8f69fa49a3be », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `ok` ; ingestion ONE-SHOT à la main (`labuse ingest-…`), aucune relance planifiée.

**Verdict fraîcheur — LOCAL : INVÉRIFIABLE (WMS DEAL sans date de millésime ; last_sync 05/12/2026)**  
**Verdict fraîcheur — PROD : INVÉRIFIABLE (idem ; 26/11/2026)**  
**Écart local ↔ prod** : millésime : local « PPR/PPRL approuvés 2011–2026 (arrêtés, DEAL Réunion) » ≠ prod « PPR/PPRL approuvés, état et aléas DEAL au 26/11/2026 »; horizon : local « 2026-12-31 » ≠ prod « 2026-11-26 »; last_sync : local « 2026-12-05 11:12:38.715147+04 » ≠ prod « 2026-11-26 23:54:59.11537+04 »; kind `georisque_alea` : 1110 lignes local / 1118 prod.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : couche `ppr` → `src/labuse/ingestion/layers_ingest.py` KIND_SOURCE (source déclarée « DEAL Réunion — PPR / aléas »); couche `georisque_alea` → `src/labuse/ingestion/layers_ingest.py` KIND_SOURCE (source déclarée « DEAL Réunion — PPR / aléas »).
URL/fichier appelé : https://deal974.lizmap.com/cartes/index.php/lizmap/service?repository=02sprinr&project=01risque. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `spatial_layers kind=ppr` | 166 | 166 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=30 |
| `spatial_layers kind=georisque_alea` | 1110 | 1118 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=30 |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=30) : **ile**
- `kind:georisque_alea` (clé : géométrie ∩ contour communal) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 45 | 45 | | Bras-Panon | 48 | 48 |
  | Entre-Deux | 33 | 35 | | L'Étang-Salé | 43 | 43 |
  | Petite-Île | 34 | 34 | | La Plaine-des-Palmistes | 24 | 24 |
  | Le Port | 30 | 30 | | La Possession | 451 | 452 |
  | Saint-André | 38 | 38 | | Saint-Benoît | 49 | 49 |
  | Saint-Denis | 41 | 40 | | Saint-Joseph | 50 | 50 |
  | Saint-Leu | 45 | 45 | | Saint-Louis | 59 | 59 |
  | Saint-Paul | 237 | 238 | | Saint-Pierre | 55 | 55 |
  | Saint-Philippe | 18 | 18 | | Sainte-Marie | 50 | 53 |
  | Sainte-Rose | 46 | 46 | | Sainte-Suzanne | 77 | 77 |
  | Salazie | 33 | 34 | | Le Tampon | 51 | 51 |
  | Les Trois-Bassins | 53 | 52 | | Cilaos | 56 | 65 |

- `kind:ppr` (clé : géométrie ∩ contour communal) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 18 | 18 | | Bras-Panon | 18 | 18 |
  | Entre-Deux | 11 | 11 | | L'Étang-Salé | 14 | 14 |
  | Petite-Île | 14 | 14 | | La Plaine-des-Palmistes | 9 | 9 |
  | Le Port | 11 | 11 | | La Possession | 15 | 15 |
  | Saint-André | 15 | 15 | | Saint-Benoît | 21 | 21 |
  | Saint-Denis | 16 | 16 | | Saint-Joseph | 16 | 16 |
  | Saint-Leu | 14 | 14 | | Saint-Louis | 22 | 22 |
  | Saint-Paul | 18 | 18 | | Saint-Pierre | 21 | 21 |
  | Saint-Philippe | 8 | 8 | | Sainte-Marie | 14 | 14 |
  | Sainte-Rose | 13 | 13 | | Sainte-Suzanne | 18 | 18 |
  | Salazie | 16 | 16 | | Le Tampon | 16 | 16 |
  | Les Trois-Bassins | 15 | 14 | | Cilaos | 13 | 13 |


**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/bati.py:349` (ppr) ; `src/labuse/api/servitudes.py:194` (ppr) ; `src/labuse/api/servitudes.py:516` (ppr) … (+18) |
| fiche commune | **OUI** | `src/labuse/api/fiche_commune.py:115` (ppr) ; `src/labuse/api/fiche_commune.py:130` (ppr) ; `src/labuse/api/exposition_commune.py:33` (ppr) … (+4) |
| couches de la carte | **OUI** | `src/labuse/api/couches_tuyau.py:63` (georisque_alea) ; `src/labuse/api/couches_tuyau.py:64` (georisque_alea) |
| filtres | **OUI** | `src/labuse/filtres/sources.py:215` (ppr) ; `src/labuse/filtres/sources.py:198` (georisque_alea) ; `src/labuse/filtres/sources.py:215` (georisque_alea) |
| outils (menu Outils) | **OUI** (3 outil(s)) | Assemblage — `src/labuse/assemblage.py:258` ; Gabarit réglementaire — `src/labuse/gabarit/builder.py:762` ; Étude de faisabilité — `frontend/src/components/outils/M22Programme.tsx:54` |
| exports PDF/Excel | **OUI** | `src/labuse/exports/blocs/sources.py:61` (ppr) ; `src/labuse/exports/blocs/sources.py:90` (ppr) ; `src/labuse/exports/builder.py:1174` (ppr) … (+3) |
| Copilote | **OUI** | `src/labuse/copilote_v2/answering.py:338` (ppr) ; `src/labuse/copilote_v2/answering.py:418` (ppr) ; `src/labuse/copilote_v2/answering.py:2107` (ppr) … (+3) |
| Radar / Veille | **OUI** | `src/labuse/pige/api.py:2167` (ppr) ; `src/labuse/pige/api.py:2370` (ppr) ; `src/labuse/pige/api.py:2375` (ppr) |
| scoring | **OUI** | `src/labuse/cascade/layers/phase1.py:38` (ppr) |
| moteur de faisabilité | **OUI** | `src/labuse/implantation/service.py:1228` (ppr) ; `src/labuse/implantation/ppr_diagnostic.py:22` (ppr) ; `src/labuse/implantation/terrain.py:23` (ppr) … (+12) |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 8 donnée(s) déclarée(s) sur ce réservoir — `gabarit_couverture_verdict` (Couverture réglementaire) → robinets outil ; `n_vigilances` (Vigilances) → robinets fiche, outil ; `aleas_parcelle_liste` (Aléas de la parcelle) → robinets fiche ; `contraintes_parcelle_liste` (Contraintes relevées (liste)) → robinets pdf ; `ppr_pct` (PPR (part des parcelles)) → robinets fiche ; `alea_inondation_couche` (Aléa inondation (couche)) → robinets couche ; `alea_mvt_couche` (Aléa mouvement de terrain (couche)) → robinets couche ; `ppr_couche` (PPR multirisque (couche)) → robinets couche.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : fiche_parcelle 2, fiche_commune 2, outil 8, couche_carte 1, export 6.

**Lue par** : 10 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « DEAL Réunion — PPR / aléas » / « PPR/PPRL approuvés, état et aléas DEAL au 26/11/2026 » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : aucune autre ligne `data_sources` avec le même producteur, la même URL ou le même jeu (vérifié sur les 130 lignes : URL endpoint/documentation, `alias_de`, nom du jeu).

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `spatial_layers kind=ppr` — identiques (géométrie+subtype+name+attrs) : local **0** / prod **0** ; même géométrie+subtype (attrs différents) : local 0 / prod 0 ; commune renseignée ≠ géométrie : local **0** / prod **0** ; commune NULL : local 0 / prod 0 ; data_source_id NULL : local 0 / prod 0.
- `spatial_layers kind=georisque_alea` — identiques (géométrie+subtype+name+attrs) : local **0** / prod **0** ; même géométrie+subtype (attrs différents) : local 0 / prod 0 ; commune renseignée ≠ géométrie : local **0** / prod **0** ; commune NULL : local 0 / prod 0 ; data_source_id NULL : local 0 / prod 0.

## Verdict de la fiche

**SAINE**

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
