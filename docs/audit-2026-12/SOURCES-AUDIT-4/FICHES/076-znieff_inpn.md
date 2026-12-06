# Fiche 76 — ZNIEFF (INPN/MNHN)

**Statut** `connecte` · **slug réservoir** `znieff_inpn` · **catégorie** environnement · **producteur déclaré** INPN/MNHN · PatriNat · **accès** WFS/GeoJSON
URL documentation : https://www.data.gouv.fr/datasets/inventaire-des-zones-naturelles-dinteret-ecologique-faunistique-et-floristique-znieff  
URL endpoint : https://data.geopf.fr/wfs/ows  
Nature registre : `propre` · tables déclarées : `spatial_layers` · couches (kind) : `znieff`

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | INPN, mise à jour 29/08/2025 | INPN, mise à jour 29/08/2025 |
| horizon de la donnée (`source_horizon_at`) | 2025-12-31 | 2025-12-31 |
| dernière ingestion (`last_sync_at`) | 2026-09-14 22:15:20 | 2026-09-14 22:15:20 |
| mode de remplissage / cadence prévue chez nous | one_shot / — (365 j) | one_shot / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `spatial_layers kind=znieff` created_at min/max = 2026-09-14 / 2026-09-14 | `spatial_layers kind=znieff` created_at min/max = 2026-09-14 / 2026-09-14 |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : Jeu data.gouv « Inventaire des ZNIEFF » last_modified 2025-08-29, ressources régénérées en septembre-octobre 2026 (continentales type 1 2026-09-29, type 2 2026-10-08, marines type 1 2026-10-08, type 2 2026-10-02) et « Base de données ZNIEFF » 2026-12-06  
Date/millésime publié : 2026-12-06 · Cadence du producteur : irrégulière (frequency « unknown » déclarée, ressources rafraîchies à des dates différentes)  
Preuve : https://www.data.gouv.fr/api/1/datasets/inventaire-des-zones-naturelles-dinteret-ecologique-faunistique-et-floristique-znieff/  
Lu sur la page : API data.gouv : title « Inventaire des Zones naturelles d'intérêt écologique, faunistique et floristique - Znieff », last_modified 2025-08-29T08:32:27, last_update 2026-12-06T01:46:35, frequency unknown, temporal_coverage null, la date 29/08/2025 en base correspond au last_modified du jeu mais les couches ont été re-publiées après (sept.-oct. 2026)

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `api`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 2026-12-06T01:46:35.773000+00:00 », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `ok` ; ingestion ONE-SHOT à la main (`labuse ingest-…`), aucune relance planifiée.

**Verdict fraîcheur — LOCAL : À JOUR (INPN 29/08/2025, ressources régénérées sans nouveau millésime)**  
**Verdict fraîcheur — PROD : À JOUR**  
**Écart local ↔ prod** : aucun sur les colonnes `data_sources` comparées ni sur les comptes.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : couche `znieff` → `src/labuse/ingestion/layers_ingest.py` KIND_SOURCE (source déclarée « ZNIEFF (INPN/MNHN) »).
URL/fichier appelé : https://data.geopf.fr/wfs/ows. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `spatial_layers kind=znieff` | 162 | 162 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=76 |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=76) : **certaines**
- `kind:znieff` (clé : géométrie ∩ contour communal) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 3 | 3 | | Bras-Panon | 3 | 3 |
  | Entre-Deux | 8 | 8 | | L'Étang-Salé | 3 | 3 |
  | Petite-Île | 5 | 5 | | La Plaine-des-Palmistes | 10 | 10 |
  | Le Port | 1 | 1 | | La Possession | 13 | 13 |
  | Saint-André | 6 | 6 | | Saint-Benoît | 13 | 13 |
  | Saint-Denis | 16 | 16 | | Saint-Joseph | 22 | 22 |
  | Saint-Leu | 16 | 16 | | Saint-Louis | 5 | 5 |
  | Saint-Paul | 26 | 26 | | Saint-Pierre | 10 | 10 |
  | Saint-Philippe | 14 | 14 | | Sainte-Marie | 6 | 6 |
  | Sainte-Rose | 10 | 10 | | Sainte-Suzanne | 6 | 6 |
  | Salazie | 8 | 8 | | Le Tampon | 19 | 19 |
  | Les Trois-Bassins | 8 | 8 | | Cilaos | 18 | 18 |


**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/api/servitudes.py:48` (znieff) ; `src/labuse/api/servitudes.py:280` (znieff) ; `src/labuse/api/served_cascade.py:178` (znieff) |
| fiche commune | NON | aucun lecteur trouvé |
| couches de la carte | NON | aucun lecteur trouvé |
| filtres | NON | aucun lecteur trouvé |
| outils (menu Outils) | NON | aucun lecteur trouvé |
| exports PDF/Excel | NON | aucun lecteur trouvé |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | **OUI** | `src/labuse/cascade/layers/fiche_couches2.py:45` (znieff) |
| moteur de faisabilité | NON | aucun lecteur trouvé |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 2 donnée(s) déclarée(s) sur ce réservoir — `n_vigilances` (Vigilances) → robinets fiche, outil ; `znieff_couche` (ZNIEFF type I & II (couche)) → robinets couche.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : outil 2, couche_carte 1.

**Lue par** : 2 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « ZNIEFF (INPN/MNHN) » / « INPN, mise à jour 29/08/2025 » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : OUI — fiche 80 (ZNIEFF Région ODS, retirée, prod seulement) : copie régionale du même inventaire INPN.

**C2. Doublon de branchement** : NON — 80 n'a aucune donnée.

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `spatial_layers kind=znieff` — identiques (géométrie+subtype+name+attrs) : local **0** / prod **0** ; même géométrie+subtype (attrs différents) : local 0 / prod 0 ; commune renseignée ≠ géométrie : local **0** / prod **0** ; commune NULL : local 162 / prod 162 ; data_source_id NULL : local 0 / prod 0.

## Verdict de la fiche

**SAINE**

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
