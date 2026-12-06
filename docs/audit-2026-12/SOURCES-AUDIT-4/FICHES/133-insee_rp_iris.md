# Fiche 133 — INSEE RP2022 — bases IRIS (logement, population)

**Statut** `connecte` · **slug réservoir** `insee_rp_iris` · **catégorie** attractivite · **producteur déclaré** INSEE (recensement de la population, bases infra-communales) · **accès** téléchargement/CSV
URL documentation : https://www.insee.fr/fr/statistiques/8647012  
URL endpoint : https://www.insee.fr/fr/statistiques/fichier/8647012/base-ic-logement-2022_csv.zip  
Nature registre : `propre` · tables déclarées : `iris_rp` · couches (kind) : aucune

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | RP2022 — parution 16/10/2025 (géographie 01/01/2024) | RP2023 — parution 15/10/2026, géographie du 01/01/2025 |
| horizon de la donnée (`source_horizon_at`) | — | 2023-01-01 |
| dernière ingestion (`last_sync_at`) | — | 2026-11-26 23:13:57 |
| mode de remplissage / cadence prévue chez nous | job_sur_clic / — (365 j) | job_sur_clic / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `iris_rp.millesime` max = RP2023, parution 15/10/2026, géographie 01/01/2025<br>`iris_rp.maj_at` max = 2026-11-30 13:57:04.169221+04 | `iris_rp.millesime` max = RP2023, parution 15/10/2026, géographie 01/01/2025<br>`iris_rp.maj_at` max = 2026-11-26 23:13:57.721125+04 |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : RP2023 base infracommunale Iris Logement (géographie 01/01/2025) - plus récent que le RP2022 en base  
Date/millésime publié : 2026-10-15 · Cadence du producteur : annuelle (parutions Logement Iris : RP2022 le 16/10/2025, RP2023 le 15/10/2026)  
Preuve : https://www.insee.fr/fr/statistiques/9061333  
Lu sur la page : « Logement en 2023, Recensement de la population - Base infracommunale (Iris) » Paru le 15/10/2026, « diffusées selon la géographie en vigueur au 1er janvier 2025 », la page 8647012 (RP2022) confirme Paru le 16/10/2025 géographie 01/01/2024

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `page`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 2022 », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `ok` ; injection « sur clic » (classe B : geste admin à la demande), aucune relance planifiée.

**Verdict fraîcheur — LOCAL : EN RETARD (1 millésime : local RP2022 ; prod RP2023 (15/10/2026))**  
**Verdict fraîcheur — PROD : À JOUR (RP2023, géographie 01/01/2025)**  
**Écart local ↔ prod** : millésime : local « RP2022 — parution 16/10/2025 (géographie 01/01/2024) » ≠ prod « RP2023 — parution 15/10/2026, géographie du 01/01/2025 »; horizon : local « — » ≠ prod « 2023-01-01 »; last_sync : local « — » ≠ prod « 2026-11-26 23:13:57.721125+04 ».

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : `iris_rp` écrite par `src/labuse/ingestion/iris_rp.py:142` (INSERT INTO).
URL/fichier appelé : https://www.insee.fr/fr/statistiques/fichier/8647012/base-ic-logement-2022_csv.zip. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `iris_rp` | 344 | 344 | maille commune (`insee`), pas de rattachement parcelle |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=133) : **non déclarée au registre labuse.couverture**
- `iris_rp` (clé : insee) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 4 | 4 | | Bras-Panon | 5 | 5 |
  | Entre-Deux | 3 | 3 | | L'Étang-Salé | 6 | 6 |
  | Petite-Île | 5 | 5 | | La Plaine-des-Palmistes | 1 | 1 |
  | Le Port | 16 | 16 | | La Possession | 13 | 13 |
  | Saint-André | 15 | 15 | | Saint-Benoît | 14 | 14 |
  | Saint-Denis | 64 | 64 | | Saint-Joseph | 14 | 14 |
  | Saint-Leu | 12 | 12 | | Saint-Louis | 19 | 19 |
  | Saint-Paul | 43 | 43 | | Saint-Pierre | 31 | 31 |
  | Saint-Philippe | 5 | 5 | | Sainte-Marie | 14 | 14 |
  | Sainte-Rose | 9 | 9 | | Sainte-Suzanne | 9 | 9 |
  | Salazie | 8 | 8 | | Le Tampon | 25 | 25 |
  | Les Trois-Bassins | 4 | 4 | | Cilaos | 5 | 5 |


**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/api/app.py:5932` (iris_rp) ; `src/labuse/api/app.py:5933` (iris_rp) ; `src/labuse/api/app.py:5935` (iris_rp) |
| fiche commune | **OUI** | `src/labuse/api/fiche_commune.py:290` (iris_rp) ; `src/labuse/api/fiche_commune.py:291` (iris_rp) |
| couches de la carte | NON | aucun lecteur trouvé |
| filtres | **OUI** | `src/labuse/filtres/sources.py:1066` (iris_rp) ; `src/labuse/filtres/sources.py:1072` (iris_rp) ; `src/labuse/filtres/sources.py:1083` (iris_rp) … (+1) |
| outils (menu Outils) | NON | aucun lecteur trouvé |
| exports PDF/Excel | NON | aucun lecteur trouvé |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | NON | aucun lecteur trouvé |
| moteur de faisabilité | NON | aucun lecteur trouvé |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 2 donnée(s) déclarée(s) sur ce réservoir — `iris_quartier` (Quartier INSEE (IRIS)) → robinets fiche, outil ; `iris_commune_quartiers` (Quartiers de la commune (IRIS)) → robinets fiche.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : fiche_parcelle 1, fiche_commune 1, outil 2, filtre 1.

**Lue par** : 3 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « INSEE RP2022 — bases IRIS (logement, population) » / « RP2023 — parution 15/10/2026, géographie du 01/01/2025 » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : PARTIEL — même RP que 41/66 ; contours IRIS (64).

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `iris_rp` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.

## Verdict de la fiche

**À CORRIGER**

- [fausse un résultat client] local sert les bases IRIS RP2022 là où la prod sert RP2023 (écart local↔prod sur la fiche commune / Étude de zone)

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
