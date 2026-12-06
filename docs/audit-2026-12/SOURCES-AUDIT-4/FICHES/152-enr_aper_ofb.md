# Fiche 152 — Zones exclues EnR sauf toiture (OFB/APER)

**Statut** `connecte` · **slug réservoir** `enr_aper_ofb` · **catégorie** energie · **producteur déclaré** OFB / INPN (loi APER) · **accès** WFS/GeoJSON
URL documentation : https://www.data.gouv.fr/datasets/zones-daccelaration-des-energies-renouvelables  
URL endpoint : https://data.geopf.fr/wfs/ows  
Nature registre : `propre` · tables déclarées : `spatial_layers` · couches (kind) : `enr_exclue_hors_toiture`

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | OFB — zonages exclus des aires d'accélération EnR (loi APER) | OFB — zonages exclus des aires d'accélération EnR (loi APER) |
| horizon de la donnée (`source_horizon_at`) | — | — |
| dernière ingestion (`last_sync_at`) | 2026-09-26 01:53:15 | 2026-12-05 01:00:06 |
| mode de remplissage / cadence prévue chez nous | one_shot / — (365 j) | one_shot / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | — | — |
| date réelle des données (max des colonnes date des tables alimentées) | `spatial_layers kind=enr_exclue_hors_toiture` created_at min/max = 2026-09-26 / 2026-09-26 | `spatial_layers kind=enr_exclue_hors_toiture` created_at min/max = 2026-12-05 / 2026-12-05 |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : Géoplateforme WFS OFB_ZONES.EXCLUES.SAUF.TOITURE:zones_exclues_aires_acceleration_sauf_toiture « OFB zonages exclus des aires d'accélération sauf toitures » publication_date 2025-05-16 - couche WMS/WMTS/TMS OFB_INTERDICTION-ZAER-SAUF-TOITURE « Interdiction ZAER toutes EnR sauf toiture (loi APER) » publication_date 2026-06-29  
Date/millésime publié : 2025-05-16 (WFS) / 2026-06-29 (WMTS) · Cadence du producteur : non publiée (aucune cadence ni millésime source lisible dans l'index Géoplateforme, pas de fiche data.gouv trouvée)  
Preuve : https://data.geopf.fr/recherche/api/indexes/geoplateforme/suggest?text=OFB et https://data.geopf.fr/recherche/api/indexes/geoplateforme/suggest?text=exclues%20toiture  
Lu sur la page : Index Géoplateforme : WFS publication_date 2025-05-16T15:14:53Z, WMTS 2026-06-29T07:35:36Z - url_documentation data.gouv « zones-daccelaration-des-energies-renouvelables » renvoie HTTP 404 et la recherche data.gouv ne trouve aucun jeu OFB « zones exclues » - cadence de mise à jour non trouvée

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `temoin`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 7:7dce99ffb6ded562 », statut `nouvelle_version` (la donnée amont a changé (empreinte de requête témoin) depuis le dernier passage) ; local : dernier passage 2026-10-21 00:07, statut `ok` ; ingestion ONE-SHOT à la main (`labuse ingest-…`), aucune relance planifiée.

**Verdict fraîcheur — LOCAL : À JOUR (sync 26/09/2026 ; WFS publié 16/05/2025)**  
**Verdict fraîcheur — PROD : EN RETARD (sentinelle prod `nouvelle_version` (témoin 7:7dce…) postérieure à la sync du 05/12/2026 — nouvelle version OFB non ingérée (contenu NON VÉRIFIÉ))**  
**Écart local ↔ prod** : last_sync : local « 2026-09-26 01:53:15.976367+04 » ≠ prod « 2026-12-05 01:00:06.305685+04 ».

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : couche `enr_exclue_hors_toiture` → `src/labuse/ingestion/layers_ingest.py` KIND_SOURCE (source déclarée « Zones exclues EnR sauf toiture (OFB/APER) »).
URL/fichier appelé : https://data.geopf.fr/wfs/ows. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `spatial_layers kind=enr_exclue_hors_toiture` | 3 | 3 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=152 |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=152) : **certaines**
- `kind:enr_exclue_hors_toiture` (clé : géométrie ∩ contour communal) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 2 | 2 | | Bras-Panon | 2 | 2 |
  | Entre-Deux | 2 | 2 | | L'Étang-Salé | 2 | 2 |
  | Petite-Île | 2 | 2 | | La Plaine-des-Palmistes | 2 | 2 |
  | Le Port | 1 | 1 | | La Possession | 2 | 2 |
  | Saint-André | 2 | 2 | | Saint-Benoît | 2 | 2 |
  | Saint-Denis | 2 | 2 | | Saint-Joseph | 2 | 2 |
  | Saint-Leu | 2 | 2 | | Saint-Louis | 2 | 2 |
  | Saint-Paul | 3 | 3 | | Saint-Pierre | 2 | 2 |
  | Saint-Philippe | 2 | 2 | | Sainte-Marie | 2 | 2 |
  | Sainte-Rose | 2 | 2 | | Sainte-Suzanne | 2 | 2 |
  | Salazie | 2 | 2 | | Le Tampon | 2 | 2 |
  | Les Trois-Bassins | 2 | 2 | | Cilaos | 2 | 2 |


**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/api/fiche_blocs3.py:227` (enr_exclue_hors_toiture) ; `src/labuse/api/fiche_blocs3.py:238` (enr_exclue_hors_toiture) |
| fiche commune | NON | aucun lecteur trouvé |
| couches de la carte | NON | aucun lecteur trouvé |
| filtres | NON | aucun lecteur trouvé |
| outils (menu Outils) | **OUI** (1 outil(s)) | api/modules.py (outils serveur) — `src/labuse/api/modules.py:1310` |
| exports PDF/Excel | NON | aucun lecteur trouvé |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | NON | aucun lecteur trouvé |
| moteur de faisabilité | NON | aucun lecteur trouvé |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 2 donnée(s) déclarée(s) sur ce réservoir — `enr_exclue_hors_toiture_couche` (EnR interdites hors toiture — APER (couche)) → robinets couche ; `enr_exclue_parcelle` (EnR au sol interdites (APER, sauf toiture)) → robinets fiche.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : fiche_parcelle 1, outil 1, couche_carte 1.

**Lue par** : 2 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « Zones exclues EnR sauf toiture (OFB/APER) » / « OFB — zonages exclus des aires d'accélération EnR (loi APER) » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : aucune autre ligne `data_sources` avec le même producteur, la même URL ou le même jeu (vérifié sur les 130 lignes : URL endpoint/documentation, `alias_de`, nom du jeu).

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `spatial_layers kind=enr_exclue_hors_toiture` — identiques (géométrie+subtype+name+attrs) : local **0** / prod **0** ; même géométrie+subtype (attrs différents) : local 0 / prod 0 ; commune renseignée ≠ géométrie : local **0** / prod **0** ; commune NULL : local 3 / prod 3 ; data_source_id NULL : local 0 / prod 0.

## Verdict de la fiche

**À CORRIGER**

- [propreté] `fraicheur_statut` vide

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
