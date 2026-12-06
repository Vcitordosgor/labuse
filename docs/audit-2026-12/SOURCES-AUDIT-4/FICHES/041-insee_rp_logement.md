# Fiche 41 — INSEE RP Logement 2023

**Statut** `connecte` · **slug réservoir** `insee_rp_logement` · **catégorie** logement · **producteur déclaré** INSEE · **accès** fichier
URL documentation : https://www.insee.fr/fr/statistiques/8997194?sommaire=9003154  
URL endpoint : https://www.insee.fr/fr/statistiques/fichier/8997194/base_cc_logement_2023_xlsx.zip  
Nature registre : `propre` · tables déclarées : `commune_insee_logement` · couches (kind) : aucune

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | — | — |
| horizon de la donnée (`source_horizon_at`) | — | — |
| dernière ingestion (`last_sync_at`) | 2026-07-08 01:37:42 | 2026-07-08 01:37:42 |
| mode de remplissage / cadence prévue chez nous | one_shot / — (365 j) | one_shot / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `commune_insee_logement.millesime` max = RP 2023 (exploitation principale, géographie 01/01/2026)<br>`commune_insee_logement.importe_le` max = 2026-07-08 01:37:30.315366+04 | `commune_insee_logement.millesime` max = RP 2023 (exploitation principale, géographie 01/01/2026)<br>`commune_insee_logement.importe_le` max = 2026-07-08 01:37:30.315366+04 |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : RP 2023 Logement, base_cc_logement_2023 (Principaux indicateurs Paru le 13/10/2026, publication principale 25/06/2026)  
Date/millésime publié : 2026-10-13 · Cadence du producteur : non précisée sur la page (millésimes 2012, 2017, 2023 cités, géographie au 1er janvier 2026)  
Preuve : https://www.insee.fr/fr/statistiques/8997194?sommaire=9003154  
Lu sur la page : Page Logement en 2023 - Logements et résidences principales en 2023, base Principaux indicateurs Paru le 13/10/2026, fichier base_cc_logement_2023_xlsx.zip 59 Mo commune France hors Mayotte, données diffusées selon la géographie en vigueur au 1er janvier 2026

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `rappel`, actif=t) — prod : dernier passage —, vu « — », statut `—` ; local : dernier passage 2026-09-24 00:13, statut `nouvelle_version` ; rappel manuel tous les 365 j ; la sentinelle « rappel » ne sonde rien : elle rappelle un geste manuel à échéance ; ingestion ONE-SHOT à la main (`labuse ingest-…`), aucune relance planifiée.
→ **AUCUN MÉCANISME automatique** : ni job d'ingestion, ni sonde amont (au mieux un rappel).

**Verdict fraîcheur — LOCAL : INVÉRIFIABLE — millésime non enregistré ; ingestion 08/07/2026 postérieure à la publication RP2023 (25/06/2026) ; « Principaux indicateurs » republiés le 13/10/2026 non repris**  
**Verdict fraîcheur — PROD : INVÉRIFIABLE (idem)**  
**Écart local ↔ prod** : aucun sur les colonnes `data_sources` comparées ni sur les comptes.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : `commune_insee_logement` écrite par `scripts/ingest_insee_logement.py:48` (INSERT INTO).
URL/fichier appelé : https://www.insee.fr/fr/statistiques/fichier/8997194/base_cc_logement_2023_xlsx.zip. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `commune_insee_logement` | 24 | 24 | maille commune (`insee`), pas de rattachement parcelle |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=41) : **non déclarée au registre labuse.couverture**
- `commune_insee_logement` (clé : commune) — lignes par commune, local / prod :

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
| fiche parcelle | **OUI** | `src/labuse/api/app.py:3172` (commune_insee_logement) ; `src/labuse/api/app.py:3963` (commune_insee_logement) |
| fiche commune | **OUI** | `src/labuse/api/fiche_commune.py:248` (commune_insee_logement) ; `src/labuse/api/fiche_commune.py:276` (commune_insee_logement) ; `src/labuse/api/fiche_commune.py:287` (commune_insee_logement) … (+1) |
| couches de la carte | NON | aucun lecteur trouvé |
| filtres | NON | aucun lecteur trouvé |
| outils (menu Outils) | NON | aucun lecteur trouvé |
| exports PDF/Excel | NON | aucun lecteur trouvé |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | NON | aucun lecteur trouvé |
| moteur de faisabilité | NON | aucun lecteur trouvé |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 3 donnée(s) déclarée(s) sur ce réservoir — `habitants_n` (Habitants) → robinets fiche ; `vacance_pct` (Vacance) → robinets fiche ; `autres_loges_pct` (logés gratuitement) → robinets fiche.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : fiche_commune 5, outil 1, copilote 2.

**Lue par** : 2 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « INSEE RP Logement 2023 » / « — » (prod) — millésime VIDE sur la page Sources & fraîcheur : le client ne voit aucune date (propreté).

## C. Doublons

**C1. Doublon de source** : PARTIEL — fiches 66 (EGOUL, fichier détail) et 133 (bases IRIS) : trois produits du même recensement INSEE (logement).

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `commune_insee_logement` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.

## Verdict de la fiche

**À CORRIGER**

- [propreté] millésime vide local et prod

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
