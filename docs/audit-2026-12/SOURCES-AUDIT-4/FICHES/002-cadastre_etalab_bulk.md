# Fiche 2 — Cadastre Etalab (bulk DGFiP/Etalab)

**Statut** `alias` · **slug réservoir** `cadastre_etalab_bulk` · **catégorie** cadastre · **producteur déclaré** DGFiP / Etalab · **accès** téléchargement/GeoJSON · **alias de** 1
URL documentation : https://cadastre.data.gouv.fr/datasets/cadastre-etalab  
URL endpoint : https://cadastre.data.gouv.fr/data/etalab-cadastre/latest/geojson/communes/974/97415/cadastre-97415-parcelles.json.gz  
Note registre (`registre/tables.py`) : DOUBLON (canal bulk du même réservoir que cadastre_api_carto)
Nature registre : `propre` · tables déclarées : `parcels` · couches (kind) : `limites_parcelles`

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | Etalab cadastre — « latest » ingérée (DGFiP) | Etalab cadastre — « latest » ingérée (DGFiP) |
| horizon de la donnée (`source_horizon_at`) | — | — |
| dernière ingestion (`last_sync_at`) | — | — |
| mode de remplissage / cadence prévue chez nous | one_shot / — (365 j) | one_shot / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `parcels.created_at` max = 2026-10-11 00:52:24.552351+04<br>`parcels.updated_at` max = 2026-10-15 11:57:03.353681+04<br>`parcels.cadastre_disparue_le` max = 2026-09-01<br>`spatial_layers kind=limites_parcelles` created_at min/max =  /  | `parcels.created_at` max = 2026-10-13 03:30:15.520516+04<br>`parcels.updated_at` max = 2026-10-13 03:30:15.520516+04<br>`parcels.cadastre_disparue_le` max = 2026-09-01<br>`spatial_layers kind=limites_parcelles` created_at min/max =  /  |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : millésime PCI septembre 2026 (« Dernier millésime » 1er septembre 2026) publié le 05/10/2026  
Date/millésime publié : 2026-09-01 · Cadence du producteur : irrégulière, environ trimestrielle (sept 2025, déc 2025, mars 2026, juin 2026, sept 2026), fréquence non annoncée  
Preuve : https://cadastre.data.gouv.fr/datasets/cadastre-etalab  
Lu sur la page : Historique : « 05/10/2026 : nouveau millésime PCI septembre 2026 », « 01/07/2026 : nouveau millésime PCI juin 2026 », « 09/04/2026 : nouveau millésime PCI mars 2026 », « 08/01/2026 : nouveau millésime PCI décembre 2025 », la page n'indique pas de fréquence explicite

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `entete`, actif=t) — prod : dernier passage —, vu « — », statut `—` ; local : dernier passage 2026-10-21 00:07, statut `nouvelle_version` ; ingestion ONE-SHOT à la main (`labuse ingest-…`), aucune relance planifiée.

**Verdict fraîcheur — LOCAL : INVÉRIFIABLE — « latest » non daté (voir fiche 1)**  
**Verdict fraîcheur — PROD : INVÉRIFIABLE — idem**  
**Écart local ↔ prod** : aucun sur les colonnes `data_sources` comparées ni sur les comptes.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : `parcels` écrite par `src/labuse/ingestion/cadastre_ingest.py:36` (INSERT INTO), `src/labuse/ingestion/demo_saint_paul.py:136` (INSERT INTO).
URL/fichier appelé : https://cadastre.data.gouv.fr/data/etalab-cadastre/latest/geojson/communes/974/97415/cadastre-97415-parcelles.json.gz. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `parcels` | 434582 | 434582 | colonne `idu` (idu cadastral) |
| `spatial_layers kind=limites_parcelles` | 0 | 0 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=∅ |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=2) : **non déclarée au registre labuse.couverture**
- `kind:limites_parcelles` (clé : colonne commune (jointure géométrique non aboutie en 120 s)) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons **0** | 0 | 0 | | Bras-Panon **0** | 0 | 0 |
  | Entre-Deux **0** | 0 | 0 | | L'Étang-Salé **0** | 0 | 0 |
  | Petite-Île **0** | 0 | 0 | | La Plaine-des-Palmistes **0** | 0 | 0 |
  | Le Port **0** | 0 | 0 | | La Possession **0** | 0 | 0 |
  | Saint-André **0** | 0 | 0 | | Saint-Benoît **0** | 0 | 0 |
  | Saint-Denis **0** | 0 | 0 | | Saint-Joseph **0** | 0 | 0 |
  | Saint-Leu **0** | 0 | 0 | | Saint-Louis **0** | 0 | 0 |
  | Saint-Paul **0** | 0 | 0 | | Saint-Pierre **0** | 0 | 0 |
  | Saint-Philippe **0** | 0 | 0 | | Sainte-Marie **0** | 0 | 0 |
  | Sainte-Rose **0** | 0 | 0 | | Sainte-Suzanne **0** | 0 | 0 |
  | Salazie **0** | 0 | 0 | | Le Tampon **0** | 0 | 0 |
  | Les Trois-Bassins **0** | 0 | 0 | | Cilaos **0** | 0 | 0 |
  Communes à 0 (24) : Les Avirons, Bras-Panon, Entre-Deux, L'Étang-Salé, Petite-Île, La Plaine-des-Palmistes, Le Port, La Possession, Saint-André, Saint-Benoît, Saint-Denis, Saint-Joseph, Saint-Leu, Saint-Louis, Saint-Paul, Saint-Pierre, Saint-Philippe, Sainte-Marie, Sainte-Rose, Sainte-Suzanne, Salazie, Le Tampon, Les Trois-Bassins, Cilaos — aucune attente par commune déclarée pour cette couche dans FAMILLES : pour information, pas un défaut retenu.

- `parcels` (clé : commune) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 8655 | 8655 | | Bras-Panon | 6066 | 6066 |
  | Entre-Deux | 6361 | 6361 | | L'Étang-Salé | 9167 | 9167 |
  | Petite-Île | 13246 | 13246 | | La Plaine-des-Palmistes | 6475 | 6475 |
  | Le Port | 10277 | 10277 | | La Possession | 13450 | 13450 |
  | Saint-André | 22759 | 22759 | | Saint-Benoît | 21804 | 21804 |
  | Saint-Denis | 38557 | 38557 | | Saint-Joseph | 29081 | 29081 |
  | Saint-Leu | 23114 | 23114 | | Saint-Louis | 29342 | 29342 |
  | Saint-Paul | 51597 | 51597 | | Saint-Pierre | 42654 | 42654 |
  | Saint-Philippe | 4180 | 4180 | | Sainte-Marie | 16832 | 16832 |
  | Sainte-Rose | 6302 | 6302 | | Sainte-Suzanne | 12677 | 12677 |
  | Salazie | 7063 | 7063 | | Le Tampon | 42974 | 42974 |
  | Les Trois-Bassins | 5358 | 5358 | | Cilaos | 6591 | 6591 |


**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/bati.py:124` (parcels) ; `src/labuse/bati.py:149` (parcels) ; `src/labuse/bati.py:167` (parcels) … (+190) |
| fiche commune | **OUI** | `src/labuse/marche_dvf_commune.py:153` (parcels) ; `src/labuse/marche_dvf_commune.py:157` (parcels) ; `src/labuse/communes.py:67` (parcels) … (+27) |
| couches de la carte | **OUI** | `src/labuse/couche_intersection.py:52` (parcels) ; `src/labuse/couche_intersection.py:138` (parcels) ; `src/labuse/couche_intersection.py:188` (parcels) … (+98) |
| filtres | **OUI** | `src/labuse/filtres/echantillon.py:14` (parcels) ; `src/labuse/filtres/sources.py:118` (parcels) ; `src/labuse/filtres/sources.py:805` (parcels) … (+7) |
| outils (menu Outils) | **OUI** (19 outil(s)) | Courrier propriétaire — `src/labuse/courrier_adressage.py:125` ; Assemblage — `src/labuse/assemblage.py:34` ; Gabarit réglementaire — `src/labuse/gabarit/scene.py:374` ; ZFANG/FRR (fiche) — `src/labuse/territoire_fiscal.py:97` ; Projets — `src/labuse/api/projets.py:175` ; api/moteurs.py (Assemblage / Communes) — `src/labuse/api/moteurs.py:95` ; rarete.py — `src/labuse/api/rarete.py:37` ; CRM / carnet — `src/labuse/api/carnet.py:71` |
| exports PDF/Excel | **OUI** | `src/labuse/exports/builder.py:285` (parcels) ; `src/labuse/exports/builder.py:289` (parcels) ; `src/labuse/exports/builder.py:330` (parcels) … (+66) |
| Copilote | **OUI** | `src/labuse/copilote_v2/answering.py:1419` (parcels) ; `src/labuse/copilote_v2/answering.py:1430` (parcels) ; `src/labuse/copilote_v2/missions_lourdes.py:66` (parcels) … (+11) |
| Radar / Veille | **OUI** | `src/labuse/alertes.py:263` (parcels) ; `src/labuse/alertes.py:277` (parcels) ; `src/labuse/alertes.py:345` (parcels) … (+32) |
| scoring | **OUI** | `src/labuse/cascade/layers/fiche_couches4.py:35` (parcels) ; `src/labuse/cascade/layers/phase1.py:712` (parcels) ; `src/labuse/cascade/layers/phase1.py:1124` (parcels) … (+102) |
| moteur de faisabilité | **OUI** | `src/labuse/plu/largeur_voie.py:65` (parcels) ; `src/labuse/implantation/service.py:70` (parcels) ; `src/labuse/implantation/service.py:1227` (parcels) … (+88) |
| dashboard admin | **OUI** | `src/labuse/api/accueil.py:75` (parcels) ; `src/labuse/api/accueil.py:87` (parcels) ; `src/labuse/api/accueil.py:97` (parcels) … (+4) |

Registre des données : **aucune donnée déclarée sur ce réservoir** (`registre/donnees.py`).
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : filtre 1.

**Lue par** : 11 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « Cadastre Etalab (bulk DGFiP/Etalab) » / « Etalab cadastre — « latest » ingérée (DGFiP) » (prod) — conforme mais sans millésime daté ; `alias_de`=1 (ne compte pas dans le bandeau).

## C. Doublons

**C1. Doublon de source** : OUI — alias déclaré de 1 (`alias_de`=1) ; voir aussi 96 (mêmes répertoires Etalab, millésimes archivés).

**C2. Doublon de branchement** : OUI — voir fiche 1 (stock vs API).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `parcels` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **NON VÉRIFIÉ (délai 120 s ou type)** / prod **NON VÉRIFIÉ (délai 120 s ou type)**.
- `spatial_layers kind=limites_parcelles` — identiques (géométrie+subtype+name+attrs) : local **0** / prod **0** ; même géométrie+subtype (attrs différents) : local 0 / prod 0 ; commune renseignée ≠ géométrie : local **0** / prod **0** ; commune NULL : local 0 / prod 0 ; data_source_id NULL : local 0 / prod 0.

## Verdict de la fiche

**SAINE**

**À trancher par Vic** : enregistrer le millésime Etalab réellement chargé (répertoire 2026-09-01/) dans source_millesime ?

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
