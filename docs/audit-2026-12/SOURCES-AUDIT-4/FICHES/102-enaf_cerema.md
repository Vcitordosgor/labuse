# Fiche 102 — Consommation d'espaces NAF (Cerema — portail de l'artificialisation)

**Statut** `connecte` · **slug réservoir** `enaf_cerema` · **catégorie** urbanisme · **producteur déclaré** Cerema (portail national de l'artificialisation des sols) · **accès** téléchargement/CSV
URL documentation : https://artificialisation.developpement-durable.gouv.fr/mesurer-la-consommation-despaces/telecharger-les-donnees  
URL endpoint : https://static.data.gouv.fr/resources/consommation-despaces-naturels-agricoles-et-forestiers-du-1er-janvier-2011-au-1er-janvier-2025/20260724-142953/conso-com-974.gpkg  
Nature registre : `propre` · tables déclarées : `commune_conso_enaf` · couches (kind) : aucune

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | conso ENAF 2021-2024 (portail artificialisation, Cerema) | Cerema ENAF au 01/01/2025 — fichier 974 révisé le 24/07/2026 |
| horizon de la donnée (`source_horizon_at`) | — | 2025-01-01 |
| dernière ingestion (`last_sync_at`) | — | 2026-11-26 22:47:54 |
| mode de remplissage / cadence prévue chez nous | one_shot / — (365 j) | one_shot / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `commune_conso_enaf.millesime` max = consommation ENAF 2011-2025 · publié 24/07/2026 · Licence Ouverte 2.0<br>`commune_conso_enaf.importe_le` max = 2026-11-30 13:55:34.648834+04 | `commune_conso_enaf.millesime` max = ENAF du 01/01/2011 au 01/01/2025 · Cerema 974, révision du 24/07/2026<br>`commune_conso_enaf.importe_le` max = 2026-11-26 22:47:54.314546+04 |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : Conso ENAF du 1er janvier 2011 au 1er janvier 2025 (COG 2025), ratios « recalculés le 24/07/2026 », conso_com_974.gpkg 24/07/2026  
Date/millésime publié : 2026-07-24 · Cadence du producteur : annuelle (frequency annual, « Les données communales produites annuellement sont diffusées en opendata »)  
Preuve : https://www.data.gouv.fr/api/1/datasets/consommation-despaces-naturels-agricoles-et-forestiers-du-1er-janvier-2011-au-1er-janvier-2025/  
Lu sur la page : Jeu créé 2026-05-11, conso_com.csv/xlsx et conso_com_974.gpkg last_modified 2026-07-24T14:29, note « ont été recalculés le 24/07/2026 suite à une anomalie dans le traitement », dataset last_modified 2026-12-03 (guide ENAF 2026-11-17, dictionnaire 2026-10-08), page portail Cerema (url_documentation) sans date ni millésime — base locale 2021-2024 : même période, vérifier que la version recalculée du 24/07/2026 est celle chargée

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `api`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 2025-05-12T13:23:18.624000+00:00 », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `ok` ; ingestion ONE-SHOT à la main (`labuse ingest-…`), aucune relance planifiée.

**Verdict fraîcheur — LOCAL : EN RETARD (1 millésime : local ENAF 2021-2024 ; Cerema a publié le 01/01/2025 (révisé 24/07/2026), chargé en prod)**  
**Verdict fraîcheur — PROD : À JOUR (ENAF au 01/01/2025, révision du 24/07/2026)**  
**Écart local ↔ prod** : millésime : local « conso ENAF 2021-2024 (portail artificialisation, Cerema) » ≠ prod « Cerema ENAF au 01/01/2025 — fichier 974 révisé le 24/07/2026 »; horizon : local « — » ≠ prod « 2025-01-01 »; last_sync : local « — » ≠ prod « 2026-11-26 22:47:54.314546+04 ».

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : `commune_conso_enaf` écrite par `src/labuse/ingestion/conso_enaf.py:66` (INSERT INTO).
URL/fichier appelé : https://static.data.gouv.fr/resources/consommation-despaces-naturels-agricoles-et-forestiers-du-1er-janvier-2011-au-1er-janvier-2025/20260724-142953/conso-com-974.gpkg. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `commune_conso_enaf` | 24 | 24 | maille commune (`insee`), pas de rattachement parcelle |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=102) : **non déclarée au registre labuse.couverture**
- `commune_conso_enaf` (clé : commune) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 1 | 1 | | Bras-Panon | 1 | 1 |
  | Entre-Deux | 1 | 1 | | L'Étang-Salé | 1 | 1 |
  | Petite-Île | 1 | 1 | | La Plaine-des-Palmistes | 1 | 1 |
  | Le Port | 1 | 1 | | La Possession | 1 | 1 |
  | Saint-André | 1 | 1 | | Saint-Benoît | 1 | 1 |
  | Saint-Denis | 1 | 1 | | Saint-Joseph | 1 | 1 |
  | Saint-Leu | 1 | 1 | | Saint-Louis | 1 | 1 |
  | Saint-Paul | 1 | 1 | | Saint-Pierre | 1 | 1 |
  | Saint-Philippe | 1 | 1 | | Sainte-Marie | 1 | 1 |
  | Sainte-Rose | 1 | 1 | | Sainte-Suzanne | 1 | 1 |
  | Salazie | 1 | 1 | | Le Tampon | 1 | 1 |
  | Les Trois-Bassins | 1 | 1 | | Cilaos | 1 | 1 |


**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/api/app.py:3059` (commune_conso_enaf) |
| fiche commune | NON | aucun lecteur trouvé |
| couches de la carte | NON | aucun lecteur trouvé |
| filtres | NON | aucun lecteur trouvé |
| outils (menu Outils) | **OUI** (4 outil(s)) | api/moteurs.py (Assemblage / Communes) — `src/labuse/api/moteurs.py:181` ; rarete.py — `src/labuse/api/rarete.py:45` ; CRM / carnet — `src/labuse/api/carnet.py:135` ; Assemblage / Communes (moteurs) — `frontend/src/components/outils/moteurs.tsx:731` |
| exports PDF/Excel | **OUI** | `src/labuse/flash/data.py:104` (commune_conso_enaf) ; `src/labuse/flash/data.py:864` (commune_conso_enaf) ; `src/labuse/flash/data.py:867` (commune_conso_enaf) |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | NON | aucun lecteur trouvé |
| moteur de faisabilité | NON | aucun lecteur trouvé |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 2 donnée(s) déclarée(s) sur ce réservoir — `pression_zan_ha` (Pression ZAN (ENAF consommé 2021-2024, ha)) → robinets outil ; `zan_reste_ha` (Enveloppe ZAN (reste)) → robinets fiche.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : fiche_commune 2, outil 1.

**Lue par** : 3 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « Consommation d'espaces NAF (Cerema — portail de l'artificialisation) » / « Cerema ENAF au 01/01/2025 — fichier 974 révisé le 24/07/2026 » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : aucune autre ligne `data_sources` avec le même producteur, la même URL ou le même jeu (vérifié sur les 130 lignes : URL endpoint/documentation, `alias_de`, nom du jeu).

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `commune_conso_enaf` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.

## Verdict de la fiche

**À CORRIGER**

- [fausse un résultat client] local : pression ZAN et enveloppe ZAN restante calculées sur 2021-2024, prod sur la série au 01/01/2025 — écart local↔prod

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
