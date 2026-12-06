# Fiche 153 — Contraintes EnR près des habitations (Géoplateforme)

**Statut** `live` · **slug réservoir** `enr_habitation_wmts` · **catégorie** energie · **producteur déclaré** IGN / Géoplateforme (loi APER) · **accès** WMTS
URL documentation : https://geoservices.ign.fr/services-geoplateforme-diffusion  
URL endpoint : https://data.geopf.fr/wmts  
Note registre (`registre/tables.py`) : couche RASTER WMTS (ENR.PERIMETRE.HABITATION) — pas de table locale
Nature registre : `flux` · tables déclarées : aucune · couches (kind) : aucune

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | Géoplateforme — ENR.PERIMETRE.HABITATION (APER) | Géoplateforme — ENR.PERIMETRE.HABITATION (APER) |
| horizon de la donnée (`source_horizon_at`) | — | — |
| dernière ingestion (`last_sync_at`) | 2026-10-19 14:11:04 | — |
| mode de remplissage / cadence prévue chez nous | one_shot / — (365 j) | one_shot / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | — | — |
| date réelle des données (max des colonnes date des tables alimentées) | aucune table datée | aucune table datée |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : Couche WMTS ENR.PERIMETRE.HABITATION « Contraintes réglementaires liées aux habitatons » publication_date 2024-02-09 (WMS 2024-02-12) - téléchargement ENR_1-0_ENR-PERIM-HAB_GPKG_WGS84G_FRA_2024-04-01 « Contraintes réglementaires liées à l'habitat (2024) » publié 2025-07-08 (version précédente 2023-11-01 « Périmètre de 500m aux habitations (2023) »)  
Date/millésime publié : 2024-02-09 (flux) / 2024-04-01 (millésime du fichier) · Cadence du producteur : non publiée (deux millésimes de fichier 2023-11-01 et 2024-04-01, aucune cadence énoncée, GetCapabilities WMTS sans date)  
Preuve : https://data.geopf.fr/recherche/api/indexes/geoplateforme/suggest?text=habitations et https://data.geopf.fr/recherche/api/indexes/geoplateforme/suggest?text=Contraintes%20reglementaires  
Lu sur la page : Index Géoplateforme : ENR.PERIMETRE.HABITATION WMTS publication_date 2024-02-09T14:28:32Z, fichier ENR-PERIM-HAB 2024-04-01 publication_date 2025-07-08 - GetCapabilities WMTS confirme la couche (Title « Contraintes réglementaires liées aux habitatons ») sans date - geoservices.ign.fr redirige vers cartes.gouv.fr (page JS vide)

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `agent`, actif=t) — prod : dernier passage 2026-11-29 23:00, vu « 2024-04-01 », statut `ok` ; local : dernier passage —, statut `—` ; ingestion ONE-SHOT à la main (`labuse ingest-…`), aucune relance planifiée.

**Verdict fraîcheur — LOCAL : À JOUR (relais WMTS, millésime producteur 2024-04-01)**  
**Verdict fraîcheur — PROD : À JOUR**  
**Écart local ↔ prod** : last_sync : local « 2026-10-19 14:11:04.244468+04 » ≠ prod « — ».

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : aucune table ni couche déclarée (voir statut et note registre).
URL/fichier appelé : https://data.geopf.fr/wmts. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| (aucune) | — | — | — |

**Couverture par commune (24)**

Aucune table ni couche à compter pour cette source (voir B2).

**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | NON | aucun lecteur trouvé |
| fiche commune | NON | aucun lecteur trouvé |
| couches de la carte | NON | aucun lecteur trouvé |
| filtres | NON | aucun lecteur trouvé |
| outils (menu Outils) | NON | aucun lecteur trouvé |
| exports PDF/Excel | NON | aucun lecteur trouvé |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | NON | aucun lecteur trouvé |
| moteur de faisabilité | NON | aucun lecteur trouvé |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : **aucune donnée déclarée sur ce réservoir** (`registre/donnees.py`).
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : couche_carte 1.
Lecteur client direct déclaré : `frontend/src/components/map/CouchesTuyau.tsx#enr_habitation`.

**Lue par** : 0 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « Contraintes EnR près des habitations (Géoplateforme) » / « Géoplateforme — ENR.PERIMETRE.HABITATION (APER) » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : aucune autre ligne `data_sources` avec le même producteur, la même URL ou le même jeu (vérifié sur les 130 lignes : URL endpoint/documentation, `alias_de`, nom du jeu).

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- aucune table ni couche propre à compter.

## Verdict de la fiche

**SAINE**

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
