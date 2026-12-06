# Fiche 157 — Population légale (INSEE via geo.api.gouv)

**Statut** `connecte` · **slug réservoir** `population_legale` · **catégorie** demographie · **producteur déclaré** INSEE via geo.api.gouv.fr · **accès** api
URL documentation : https://geo.api.gouv.fr/decoupage-administratif/communes  
URL endpoint : https://geo.api.gouv.fr/departements/974/communes?fields=population,code,nom  
Nature registre : `propre` · tables déclarées : `population_legale` · couches (kind) : aucune

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | 2023 | 2023 |
| horizon de la donnée (`source_horizon_at`) | — | — |
| dernière ingestion (`last_sync_at`) | 2026-09-28 21:12:50 | 2026-11-30 01:00:06 |
| mode de remplissage / cadence prévue chez nous | — / annuelle (— j) | — / annuelle (— j) |
| statut fraîcheur calculé (`fraicheur_statut`) | — | — |
| date réelle des données (max des colonnes date des tables alimentées) | `population_legale.millesime` max = 2023<br>`population_legale.importe_le` max = 2026-09-28 21:12:50.418859+04 | `population_legale.millesime` max = 2023<br>`population_legale.importe_le` max = 2026-11-30 01:00:06.316523+04 |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : Populations de référence 2023 INSEE (« Le terme populations de référence se substitue à l'ancien terme de populations légales », paru le 18/12/2025, « entrent en vigueur au 1er janvier 2026 ») via @etalab/decoupage-administratif 6.1.0 (release 23 nov « Fix data for EPCI », v6.0.0 « Mise à jour COG 2026 », v5.3.0 « Update pop 2023 ») - endpoint 974 répond 24 communes sans champ année  
Date/millésime publié : 2023 (millésime population) / 18/12/2025 (parution INSEE) · Cadence du producteur : une version du paquet par millésime (table README 2019→2026 = 6.0.0) - l'API geo.api.gouv ne publie pas de cadence  
Preuve : https://www.insee.fr/fr/statistiques/8680726?sommaire=8681011 et https://raw.githubusercontent.com/etalab/decoupage-administratif/master/README.md et https://raw.githubusercontent.com/datagouv/api-geo/master/package.json  
Lu sur la page : INSEE : « Téléchargement du fichier d'ensemble des populations en 2023 − Populations de référence 2023 », Paru le 18/12/2025, « Ces populations entrent en vigueur au 1er janvier 2026 » - README decoupage-administratif pointe cette page comme source « Population légale » - package.json api-geo : @etalab/decoupage-administratif 6.1.0 - geo.api.gouv.fr/departements/974/communes renvoie 24 communes (ex. Les Avirons 11536) sans année

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `agent`, actif=t) — prod : dernier passage 2026-11-29 23:00, vu « 2025 », statut `ok` ; local : dernier passage —, statut `—` ; mode de remplissage non renseigné.

**Verdict fraîcheur — LOCAL : À JOUR (populations de référence 2023 = dernières publiées, 18/12/2025)**  
**Verdict fraîcheur — PROD : À JOUR**  
**Écart local ↔ prod** : last_sync : local « 2026-09-28 21:12:50.418859+04 » ≠ prod « 2026-11-30 01:00:06.316523+04 ».

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : `population_legale` écrite par `src/labuse/ingestion/population_legale.py:84` (INSERT INTO).
URL/fichier appelé : https://geo.api.gouv.fr/departements/974/communes?fields=population,code,nom. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `population_legale` | 24 | 24 | maille commune (`insee`), pas de rattachement parcelle |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=157) : **non déclarée au registre labuse.couverture**
- `population_legale` (clé : commune) — lignes par commune, local / prod :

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
| fiche parcelle | NON | aucun lecteur trouvé |
| fiche commune | **OUI** | `src/labuse/api/fiche_commune.py:263` (population_legale) ; `src/labuse/api/fiche_commune.py:267` (population_legale) |
| couches de la carte | NON | aucun lecteur trouvé |
| filtres | NON | aucun lecteur trouvé |
| outils (menu Outils) | NON | aucun lecteur trouvé |
| exports PDF/Excel | NON | aucun lecteur trouvé |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | NON | aucun lecteur trouvé |
| moteur de faisabilité | NON | aucun lecteur trouvé |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 1 donnée(s) déclarée(s) sur ce réservoir — `habitants_n` (Habitants) → robinets fiche.

**Lue par** : 1 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « Population légale (INSEE via geo.api.gouv) » / « 2023 » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : PARTIEL — même service geo.api.gouv que 148.

**C2. Doublon de branchement** : PARTIEL — la population commune existe aussi dans les tables INSEE RP (41/133) : deux chiffres de population possibles.

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `population_legale` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.

## Verdict de la fiche

**À CORRIGER**

- [propreté] mode_remplissage VIDE ; `fraicheur_statut` vide

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
