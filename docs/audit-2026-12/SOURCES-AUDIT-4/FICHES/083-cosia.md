# Fiche 83 — CoSIA (couverture du sol IA, IGN)

**Statut** `connecte` · **slug réservoir** `cosia` · **catégorie** occupation_sol · **producteur déclaré** IGN / Géoplateforme · **accès** téléchargement/GPKG
URL documentation : https://geoservices.ign.fr/cosia  
URL endpoint : https://data.geopf.fr/telechargement/download/COSIA/COSIA_1-0__GPKG_RGR92UTM40S_D974_2025-01-01/COSIA_1-0__GPKG_RGR92UTM40S_D974_2025-01-01.7z  
Nature registre : `propre` · tables déclarées : `spatial_layers`, `p_model_bati_cosia`, `qa_cosia_bati`, `parcel_cosia_couverture` · couches (kind) : `batiment_cosia`, `piscine_cosia`

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | CoSIA 2025 (PVA juil.-août 2025, 20 cm) | CoSIA 2025 (PVA juil.-août 2025, 20 cm) |
| horizon de la donnée (`source_horizon_at`) | 2025-01-01 | 2025-01-01 |
| dernière ingestion (`last_sync_at`) | 2026-09-14 18:16:16 | 2026-09-14 18:16:16 |
| mode de remplissage / cadence prévue chez nous | one_shot / pluriannuelle (800 j) | one_shot / pluriannuelle (800 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `p_model_bati_cosia.computed_at` max = 2026-08-04 21:59:36.214943+04<br>`parcel_cosia_couverture.computed_at` max = 2026-09-14 18:14:48.091241+04<br>`spatial_layers kind=batiment_cosia` created_at min/max = 2026-08-22 / 2026-08-22<br>`spatial_layers kind=piscine_cosia` created_at min/max = 2026-09-14 / 2026-09-14 | `p_model_bati_cosia.computed_at` max = 2026-08-04 21:59:36.214943+04<br>`parcel_cosia_couverture.computed_at` max = 2026-09-14 18:14:48.091241+04<br>`spatial_layers kind=batiment_cosia` created_at min/max = 2026-08-22 / 2026-08-22<br>`spatial_layers kind=piscine_cosia` created_at min/max = 2026-09-14 / 2026-09-14 |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : COSIA_1-0__GPKG_RGR92UTM40S_D974_2025-01-01 (millésime 2025)  
Date/millésime publié : 2026-06-24 · Cadence du producteur : irrégulière (millésimes D974 : 2017, 2022, 2025 — suit les millésimes BD ORTHO, soit ~tous les 3-5 ans)  
Preuve : https://data.geopf.fr/telechargement/resource/COSIA?zone=D974  
Lu sur la page : Flux Géoplateforme : 3 entrées D974, « COSIA_1-0__GPKG_RGR92UTM40S_D974_2025-01-01 » editionDate 2025-01-01 updated 2026-06-24T14:59:00+01:00, 2022 updated 2025-06-25, 2017 updated 2025-06-24, la fiche geoservices.ign.fr/cosia redirige vers cartes.gouv.fr (SPA, non lisible), aucune cadence publiée, la date de PVA juil.-août 2025 notée en base n'a pas été relue aujourd'hui

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `api`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 2026-11-25T00:00:00+00:00 », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `ok` ; ingestion ONE-SHOT à la main (`labuse ingest-…`), aucune relance planifiée.

**Verdict fraîcheur — LOCAL : À JOUR (CoSIA 2025 = dernier millésime)**  
**Verdict fraîcheur — PROD : À JOUR**  
**Écart local ↔ prod** : aucun sur les colonnes `data_sources` comparées ni sur les comptes.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : `p_model_bati_cosia` : aucun INSERT/COPY trouvé dans `src/labuse` ni `scripts` (table remplie hors code, ou par ORM/`CREATE TABLE AS`); `qa_cosia_bati` : aucun INSERT/COPY trouvé dans `src/labuse` ni `scripts` (table remplie hors code, ou par ORM/`CREATE TABLE AS`); `parcel_cosia_couverture` : aucun INSERT/COPY trouvé dans `src/labuse` ni `scripts` (table remplie hors code, ou par ORM/`CREATE TABLE AS`).
URL/fichier appelé : https://data.geopf.fr/telechargement/download/COSIA/COSIA_1-0__GPKG_RGR92UTM40S_D974_2025-01-01/COSIA_1-0__GPKG_RGR92UTM40S_D974_2025-01-01.7z. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `p_model_bati_cosia` | 321314 | 321314 | colonne `idu` (idu cadastral) |
| `qa_cosia_bati` | 445190 | 445190 | géométrie `geom` (intersection avec parcels à la lecture) |
| `parcel_cosia_couverture` | 1947019 | 1947019 | colonne `idu` (idu cadastral) |
| `spatial_layers kind=batiment_cosia` | 445190 | 445190 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=83 |
| `spatial_layers kind=piscine_cosia` | 46599 | 46599 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=83 |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=83) : **non déclarée au registre labuse.couverture**
- `kind:batiment_cosia` (clé : colonne commune (jointure géométrique non aboutie en 120 s)) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 8010 | 8010 | | Bras-Panon | 6051 | 6051 |
  | Entre-Deux | 5582 | 5582 | | L'Étang-Salé | 10149 | 10149 |
  | Petite-Île | 10144 | 10144 | | La Plaine-des-Palmistes | 7546 | 7546 |
  | Le Port | 7952 | 7952 | | La Possession | 15452 | 15452 |
  | Saint-André | 23181 | 23181 | | Saint-Benoît | 19623 | 19623 |
  | Saint-Denis | 37231 | 37231 | | Saint-Joseph | 27441 | 27441 |
  | Saint-Leu | 23335 | 23335 | | Saint-Louis | 26923 | 26923 |
  | Saint-Paul | 61027 | 61027 | | Saint-Pierre | 41476 | 41476 |
  | Saint-Philippe | 3994 | 3994 | | Sainte-Marie | 16221 | 16221 |
  | Sainte-Rose | 7288 | 7288 | | Sainte-Suzanne | 12576 | 12576 |
  | Salazie | 8812 | 8812 | | Le Tampon | 53097 | 53097 |
  | Les Trois-Bassins | 6166 | 6166 | | Cilaos | 5637 | 5637 |
  Lignes hors des 24 communes (clé vide ou non reconnue) : local 276 / prod 276.

- `kind:piscine_cosia` (clé : géométrie ∩ contour communal) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 970 | 970 | | Bras-Panon | 651 | 651 |
  | Entre-Deux | 656 | 656 | | L'Étang-Salé | 1416 | 1416 |
  | Petite-Île | 1148 | 1148 | | La Plaine-des-Palmistes | 591 | 591 |
  | Le Port | 379 | 379 | | La Possession | 2415 | 2415 |
  | Saint-André | 2126 | 2126 | | Saint-Benoît | 1776 | 1776 |
  | Saint-Denis | 4915 | 4915 | | Saint-Joseph | 2901 | 2901 |
  | Saint-Leu | 2220 | 2220 | | Saint-Louis | 2689 | 2689 |
  | Saint-Paul | 6945 | 6945 | | Saint-Pierre | 4689 | 4689 |
  | Saint-Philippe | 335 | 335 | | Sainte-Marie | 1902 | 1902 |
  | Sainte-Rose | 440 | 440 | | Sainte-Suzanne | 1218 | 1218 |
  | Salazie | 510 | 510 | | Le Tampon | 4957 | 4957 |
  | Les Trois-Bassins | 434 | 434 | | Cilaos | 291 | 291 |

- `p_model_bati_cosia` (clé : idu) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 5497 | 5497 | | Bras-Panon | 4792 | 4792 |
  | Entre-Deux | 3855 | 3855 | | L'Étang-Salé | 6780 | 6780 |
  | Petite-Île | 7616 | 7616 | | La Plaine-des-Palmistes | 4455 | 4455 |
  | Le Port | 8677 | 8677 | | La Possession | 10582 | 10582 |
  | Saint-André | 19454 | 19454 | | Saint-Benoît | 15359 | 15359 |
  | Saint-Denis | 30666 | 30666 | | Saint-Joseph | 19389 | 19389 |
  | Saint-Leu | 16133 | 16133 | | Saint-Louis | 22565 | 22565 |
  | Saint-Paul | 37922 | 37922 | | Saint-Pierre | 33763 | 33763 |
  | Saint-Philippe | 2723 | 2723 | | Sainte-Marie | 12423 | 12423 |
  | Sainte-Rose | 3563 | 3563 | | Sainte-Suzanne | 9512 | 9512 |
  | Salazie | 4158 | 4158 | | Le Tampon | 33893 | 33893 |
  | Les Trois-Bassins | 3472 | 3472 | | Cilaos | 4065 | 4065 |

- `parcel_cosia_couverture` (clé : idu) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 36873 | 36873 | | Bras-Panon | 27778 | 27778 |
  | Entre-Deux | 26686 | 26686 | | L'Étang-Salé | 41604 | 41604 |
  | Petite-Île | 58137 | 58137 | | La Plaine-des-Palmistes | 31554 | 31554 |
  | Le Port | 38407 | 38407 | | La Possession | 60522 | 60522 |
  | Saint-André | 101360 | 101360 | | Saint-Benoît | 96823 | 96823 |
  | Saint-Denis | 163529 | 163529 | | Saint-Joseph | 129400 | 129400 |
  | Saint-Leu | 104273 | 104273 | | Saint-Louis | 125595 | 125595 |
  | Saint-Paul | 240644 | 240644 | | Saint-Pierre | 186142 | 186142 |
  | Saint-Philippe | 18209 | 18209 | | Sainte-Marie | 75087 | 75087 |
  | Sainte-Rose | 26782 | 26782 | | Sainte-Suzanne | 57583 | 57583 |
  | Salazie | 33596 | 33596 | | Le Tampon | 210476 | 210476 |
  | Les Trois-Bassins | 25423 | 25423 | | Cilaos | 30536 | 30536 |

- `qa_cosia_bati` : (aucune colonne commune) — couverture par commune NON VÉRIFIABLE (pas de rattachement communal direct).

**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/bati.py:238` (parcel_cosia_couverture) ; `src/labuse/bati.py:241` (parcel_cosia_couverture) ; `src/labuse/bati.py:420` (parcel_cosia_couverture) |
| fiche commune | NON | aucun lecteur trouvé |
| couches de la carte | **OUI** | `src/labuse/api/couches_tuyau.py:208` (piscine_cosia) ; `src/labuse/api/couches_tuyau.py:210` (piscine_cosia) ; `src/labuse/api/couches_tuyau.py:211` (piscine_cosia) … (+2) |
| filtres | **OUI** | `src/labuse/filtres/sources.py:276` (batiment_cosia) |
| outils (menu Outils) | NON | aucun lecteur trouvé |
| exports PDF/Excel | NON | aucun lecteur trouvé |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | **OUI** | `src/labuse/scoring/p_model/sql.py:171` (p_model_bati_cosia) ; `src/labuse/scoring/p_model/sql.py:183` (p_model_bati_cosia) ; `src/labuse/scoring/p_model/sql.py:203` (p_model_bati_cosia) |
| moteur de faisabilité | **OUI** | `src/labuse/faisabilite/bati_revele.py:15` (p_model_bati_cosia) ; `src/labuse/faisabilite/bati_revele.py:20` (p_model_bati_cosia) ; `src/labuse/faisabilite/bati_revele.py:33` (p_model_bati_cosia) … (+2) |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 17 donnée(s) déclarée(s) sur ce réservoir — `tier_opportunite` (Verdict · Classement servi) → robinets couche, fiche, outil, pdf ; `classe_residuel` (Densifier l'existant) → robinets couche ; `capacite_logements` (Nombre de logements (renvoi)) → robinets fiche, outil ; `sdp_residuelle_m2` (SDP résiduelle) → robinets fiche, outil, pdf ; `potentiel_verdict` (Potentiel (verdict)) → robinets fiche, pdf ; `comparateur_composite` (Score composite) → robinets outil ; `stock_opportunites` (Stock d'opportunités (brûlantes + chaudes)) → robinets fiche, outil ; `cosia_detecte_m2` (Bâti détecté CoSIA (hors BD TOPO)) → robinets fiche ; `divisible_classe` (Division (candidate)) → robinets fiche ; `verdict_couche` (Verdict · Classement servi (couche)) → robinets couche ; `surface_vendable_m2` (Surface vendable (Estimé)) → robinets fiche, pdf ; `surface_plancher_m2` (Surface de plancher estimée (table rase)) → robinets fiche … (+5).
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : fiche_parcelle 11, fiche_commune 2, outil 21, filtre 1, couche_carte 2, export 13, copilote 8, veille_producteur 1.

**Lue par** : 5 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « CoSIA (couverture du sol IA, IGN) » / « CoSIA 2025 (PVA juil.-août 2025, 20 cm) » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : PARTIEL — dérivé des orthos 2025 (61/69).

**C2. Doublon de branchement** : OUI — voir 17.

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `p_model_bati_cosia` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.
- `qa_cosia_bati` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.
- `parcel_cosia_couverture` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.
- `spatial_layers kind=batiment_cosia` — identiques (géométrie+subtype+name+attrs) : local **0** / prod **0** ; même géométrie+subtype (attrs différents) : local 0 / prod 0 ; commune renseignée ≠ géométrie : local **0** / prod **0** ; commune NULL : local 276 / prod 276 ; data_source_id NULL : local 0 / prod 0.
- `spatial_layers kind=piscine_cosia` — identiques (géométrie+subtype+name+attrs) : local **0** / prod **0** ; même géométrie+subtype (attrs différents) : local 0 / prod 0 ; commune renseignée ≠ géométrie : local **0** / prod **0** ; commune NULL : local 49 / prod 49 ; data_source_id NULL : local 0 / prod 0.

## Verdict de la fiche

**SAINE**

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
