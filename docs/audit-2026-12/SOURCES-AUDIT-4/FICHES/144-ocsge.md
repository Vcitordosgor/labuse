# Fiche 144 — OCS GE (IGN) — occupation du sol et artificialisation

**Statut** `connecte` · **slug réservoir** `ocsge` · **catégorie** topographie · **producteur déclaré** IGN / Géoplateforme (portail de l'artificialisation) · **accès** téléchargement/GPKG
URL documentation : https://geoservices.ign.fr/ocsge  
URL endpoint : https://data.geopf.fr/telechargement/resource/OCSGE  
Nature registre : `propre` · tables déclarées : `ocsge_sol`, `ocsge_evolution`, `parcel_ocsge` · couches (kind) : `artificialisation`

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | OCS GE 2.0 D974 — 2017 + 2022 ; diff artif 2025-09-16 | OCS GE 2.0 D974 — 2017 + 2022 ; diff artif 2025-09-16 |
| horizon de la donnée (`source_horizon_at`) | 2022-01-01 | 2022-01-01 |
| dernière ingestion (`last_sync_at`) | — | — |
| mode de remplissage / cadence prévue chez nous | one_shot / — (365 j) | one_shot / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `ocsge_sol.millesime` max = 2022<br>`ocsge_sol.ingere_le` max = 2026-09-13 20:12:32.975284+04<br>`parcel_ocsge.millesime` max = 2022<br>`parcel_ocsge.calcule_le` max = 2026-10-13 02:20:56.971245+04<br>`spatial_layers kind=artificialisation` created_at min/max = 2026-10-13 / 2026-10-13 | `ocsge_sol.millesime` max = 2022<br>`ocsge_sol.ingere_le` max = 2026-09-13 20:12:32.975284+04<br>`parcel_ocsge.millesime` max = 2022<br>`parcel_ocsge.calcule_le` max = 2026-09-13 21:24:04.078709+04<br>`spatial_layers kind=artificialisation` created_at min/max = 2026-10-13 / 2026-10-13 |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : OCS GE 2.0 D974 millésimes 2017-01-01 et 2022-01-01 (GPKG) + DIFF-2017-2022 editionDate 2025-04-10 (et OCS GE 1.1 SHP 2017)  
Date/millésime publié : 2025-04-10 · Cadence du producteur : non publiée (pas de fréquence dans le flux, millésimes 2017 et 2022 seulement pour D974, flux Géoplateforme updated 2026-12-02)  
Preuve : https://data.geopf.fr/telechargement/resource/OCSGE?zone=D974  
Lu sur la page : Flux Atom D974 : OCS-GE_2-0__GPKG_RGR92UTM40S_D974_2017-01-01 (updated 2025-04-09), OCS-GE_2-0__GPKG_RGR92UTM40S_D974_2022-01-01 (updated 2025-04-10), OCS-GE_2-0_DIFF-2017-2022_GPKG_RGR92UTM40S_D974_2025-04-10 (updated 2025-04-10), aucun millésime postérieur à 2022, la date « diff artif 2025-09-16 » de la base locale n'apparaît pas dans le flux, geoservices.ign.fr/ocsge redirige vers cartes.gouv.fr/rechercher-une-donnee/dataset/IGNF_OCS-GE (page JS vide en texte)

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `temoin`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 2:bc93ceae1c7f4517 », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `illisible` ; ingestion ONE-SHOT à la main (`labuse ingest-…`), aucune relance planifiée.

**Verdict fraîcheur — LOCAL : À JOUR (2017 + 2022 = seuls millésimes D974)**  
**Verdict fraîcheur — PROD : À JOUR**  
**Écart local ↔ prod** : `parcel_ocsge` : 434582 lignes local / 431663 prod.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : `ocsge_sol` écrite par `src/labuse/ingestion/ocsge.py:148` (INSERT INTO); `ocsge_evolution` : aucun INSERT/COPY trouvé dans `src/labuse` ni `scripts` (table remplie hors code, ou par ORM/`CREATE TABLE AS`); `parcel_ocsge` : aucun INSERT/COPY trouvé dans `src/labuse` ni `scripts` (table remplie hors code, ou par ORM/`CREATE TABLE AS`).
URL/fichier appelé : https://data.geopf.fr/telechargement/resource/OCSGE. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `ocsge_sol` | 391803 | 391803 | géométrie `geom_2975` (intersection avec parcels à la lecture) |
| `ocsge_evolution` | 10633 | 10633 | géométrie `geom_2975` (intersection avec parcels à la lecture) |
| `parcel_ocsge` | 434582 | 431663 | colonne `idu` (idu cadastral) |
| `spatial_layers kind=artificialisation` | 12107 | 12107 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=144 |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=144) : **ile**
- `kind:artificialisation` (clé : géométrie ∩ contour communal) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 215 | 215 | | Bras-Panon | 187 | 187 |
  | Entre-Deux | 176 | 176 | | L'Étang-Salé | 333 | 333 |
  | Petite-Île | 380 | 380 | | La Plaine-des-Palmistes | 341 | 341 |
  | Le Port | 152 | 152 | | La Possession | 378 | 378 |
  | Saint-André | 597 | 597 | | Saint-Benoît | 732 | 732 |
  | Saint-Denis | 646 | 646 | | Saint-Joseph | 795 | 795 |
  | Saint-Leu | 677 | 677 | | Saint-Louis | 667 | 667 |
  | Saint-Paul | 1169 | 1169 | | Saint-Pierre | 1437 | 1437 |
  | Saint-Philippe | 182 | 182 | | Sainte-Marie | 614 | 614 |
  | Sainte-Rose | 155 | 155 | | Sainte-Suzanne | 513 | 513 |
  | Salazie | 270 | 270 | | Le Tampon | 1305 | 1305 |
  | Les Trois-Bassins | 198 | 198 | | Cilaos | 52 | 52 |

- `ocsge_evolution` : (aucune colonne commune) — couverture par commune NON VÉRIFIABLE (pas de rattachement communal direct).
- `ocsge_sol` : (aucune colonne commune) — couverture par commune NON VÉRIFIABLE (pas de rattachement communal direct).
- `parcel_ocsge` (clé : idu) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 8655 | 8611 | | Bras-Panon | 6066 | 6041 |
  | Entre-Deux | 6361 | 6312 | | L'Étang-Salé | 9167 | 9070 |
  | Petite-Île | 13246 | 13137 | | La Plaine-des-Palmistes | 6475 | 6450 |
  | Le Port | 10277 | 10195 | | La Possession | 13450 | 13338 |
  | Saint-André | 22759 | 22600 | | Saint-Benoît | 21804 | 21671 |
  | Saint-Denis | 38557 | 38138 | | Saint-Joseph | 29081 | 28959 |
  | Saint-Leu | 23114 | 22959 | | Saint-Louis | 29342 | 29241 |
  | Saint-Paul | 51597 | 51129 | | Saint-Pierre | 42654 | 42425 |
  | Saint-Philippe | 4180 | 4162 | | Sainte-Marie | 16832 | 16746 |
  | Sainte-Rose | 6302 | 6287 | | Sainte-Suzanne | 12677 | 12527 |
  | Salazie | 7063 | 7035 | | Le Tampon | 42974 | 42756 |
  | Les Trois-Bassins | 5358 | 5314 | | Cilaos | 6591 | 6560 |


**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/bati.py:402` (parcel_ocsge) ; `src/labuse/bati.py:406` (parcel_ocsge) ; `src/labuse/bati.py:409` (parcel_ocsge) |
| fiche commune | NON | aucun lecteur trouvé |
| couches de la carte | NON | aucun lecteur trouvé |
| filtres | **OUI** | `src/labuse/filtres/sources.py:931` (ocsge_sol) ; `src/labuse/filtres/sources.py:938` (ocsge_sol) |
| outils (menu Outils) | NON | aucun lecteur trouvé |
| exports PDF/Excel | **OUI** | `src/labuse/api/pdf_premium.py:620` (artificialisation) |
| Copilote | **OUI** | `src/labuse/copilote_v2/answering.py:1939` (artificialisation) |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | **OUI** | `src/labuse/scoring/cascade_v2.py:14` (parcel_ocsge) ; `src/labuse/scoring/cascade_v2.py:158` (parcel_ocsge) |
| moteur de faisabilité | NON | aucun lecteur trouvé |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 4 donnée(s) déclarée(s) sur ce réservoir — `part_artificialisee_pct` (Part artificialisée (OCS GE)) → robinets couche, fiche ; `usage_sol_dominant` (Usage du sol dominant (OCS GE)) → robinets fiche ; `zan_evolution_commune` (Artificialisation 2017→2022 (OCS GE)) → robinets fiche ; `artificialisation_couche` (Artificialisation OCS GE (couche)) → robinets couche.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : fiche_parcelle 1, filtre 1, couche_carte 1, export 2.

**Lue par** : 5 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « OCS GE (IGN) — occupation du sol et artificialisation » / « OCS GE 2.0 D974 — 2017 + 2022 ; diff artif 2025-09-16 » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : OUI — la fiche 22 (BD CARTO) est un proxy de cette donnée (kind `ocs_ge`).

**C2. Doublon de branchement** : OUI — voir 22.

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `ocsge_sol` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **NON VÉRIFIÉ (délai 120 s ou type)** / prod **NON VÉRIFIÉ (délai 120 s ou type)**.
- `ocsge_evolution` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.
- `parcel_ocsge` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.
- `spatial_layers kind=artificialisation` — identiques (géométrie+subtype+name+attrs) : local **0** / prod **0** ; même géométrie+subtype (attrs différents) : local 0 / prod 0 ; commune renseignée ≠ géométrie : local **0** / prod **0** ; commune NULL : local 12107 / prod 12107 ; data_source_id NULL : local 0 / prod 0.

## Verdict de la fiche

**SAINE**

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
