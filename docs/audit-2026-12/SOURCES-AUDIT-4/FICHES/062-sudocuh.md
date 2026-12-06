# Fiche 62 — Sudocuh (procédures d'urbanisme)

**Statut** `connecte` · **slug réservoir** `sudocuh` · **catégorie** urbanisme · **producteur déclaré** Ministère Cohésion des territoires / DGALN · **accès** téléchargement XLSX
URL documentation : https://www.data.gouv.fr/datasets/planification-nationale-des-documents-durbanisme-plu-plui-cc-rnu-donnees-sudocuh-dernier-etat-des-lieux-annuel-au-31-decembre-2024  
URL endpoint : https://www.data.gouv.fr/api/1/datasets/r/61541a0f-e9b0-43dc-bace-6c3905714400  
Nature registre : `propre` · tables déclarées : `sudocuh_procedures` · couches (kind) : aucune

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | Sudocuh — état au 31/12/2024 (Licence Ouverte 2.0) | Sudocuh — état au 31/12/2024 (Licence Ouverte 2.0) |
| horizon de la donnée (`source_horizon_at`) | 2024-12-31 | 2024-12-31 |
| dernière ingestion (`last_sync_at`) | — | — |
| mode de remplissage / cadence prévue chez nous | depot_manuel / — (365 j) | depot_manuel / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `sudocuh_procedures.prescription_proc` max = 2024-09-27<br>`sudocuh_procedures.approbation_opp` max = 2024-12-06<br>`sudocuh_procedures.millesime_date` max = 2024-12-31<br>`sudocuh_procedures.ingested_at` max = 2026-09-14 23:27:22.898047+04<br>`sudocuh_procedures.prescription_du_vigueur` max = 2021-03-18<br>`sudocuh_procedures.executoire_du_vigueur` max = 2020-01-06 | `sudocuh_procedures.prescription_proc` max = 2024-09-27<br>`sudocuh_procedures.approbation_opp` max = 2024-12-06<br>`sudocuh_procedures.millesime_date` max = 2024-12-31<br>`sudocuh_procedures.ingested_at` max = 2026-08-06 18:12:32.4162+04<br>`sudocuh_procedures.executoire_du_vigueur` max = 2020-01-06<br>`sudocuh_procedures.prescription_du_vigueur` max = 2021-03-18 |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : Dernier état des lieux annuel au 31 décembre 2024 (ressource « 2024-SuDocUH - Etat des documents d'urbanisme par commune » du 2025-03-18)  
Date/millésime publié : 2025-03-18 · Cadence du producteur : annuelle (frequency « annual » déclarée)  
Preuve : https://www.data.gouv.fr/api/1/datasets/planification-nationale-des-documents-durbanisme-plu-plui-cc-rnu-donnees-sudocuh-dernier-etat-des-lieux-annuel-au-31-decembre-2024/  
Lu sur la page : API data.gouv : frequency annual, temporal_coverage 2012-12-31 → 2024-12-31, last_modified 2025-11-03, ressource état par commune last_modified 2025-03-18T14:25:58, l'endpoint r/61541a0f… redirige vers 2024-sudocuh-qv-etat-des-documents-durbanisme-par-commune.xlsx (dossier 20250318-142444), aucun état au 31/12/2025 publié à ce jour

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `api`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 2026-12-06T01:14:01.044000+00:00 », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `ok` ; dépôt manuel.

**Verdict fraîcheur — LOCAL : À JOUR (état au 31/12/2024 = dernier état annuel publié)**  
**Verdict fraîcheur — PROD : À JOUR**  
**Écart local ↔ prod** : aucun sur les colonnes `data_sources` comparées ni sur les comptes.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : `sudocuh_procedures` écrite par `src/labuse/ingestion/sudocuh.py:109` (INSERT INTO).
URL/fichier appelé : https://www.data.gouv.fr/api/1/datasets/r/61541a0f-e9b0-43dc-bace-6c3905714400. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `sudocuh_procedures` | 24 | 24 | maille commune (`insee`), pas de rattachement parcelle |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=62) : **non déclarée au registre labuse.couverture**
- `sudocuh_procedures` (clé : commune) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons **0** | 0 | 0 | | Bras-Panon | 1 | 1 |
  | Entre-Deux | 1 | 1 | | L'Étang-Salé **0** | 0 | 0 |
  | Petite-Île | 1 | 1 | | La Plaine-des-Palmistes **0** | 0 | 0 |
  | Le Port **0** | 0 | 0 | | La Possession **0** | 0 | 0 |
  | Saint-André | 1 | 1 | | Saint-Benoît | 1 | 1 |
  | Saint-Denis | 1 | 1 | | Saint-Joseph | 1 | 1 |
  | Saint-Leu | 1 | 1 | | Saint-Louis | 1 | 1 |
  | Saint-Paul | 1 | 1 | | Saint-Pierre | 1 | 1 |
  | Saint-Philippe | 1 | 1 | | Sainte-Marie | 1 | 1 |
  | Sainte-Rose | 1 | 1 | | Sainte-Suzanne | 1 | 1 |
  | Salazie | 1 | 1 | | Le Tampon **0** | 0 | 0 |
  | Les Trois-Bassins **0** | 0 | 0 | | Cilaos | 1 | 1 |
  Lignes hors des 24 communes (clé vide ou non reconnue) : local 7 / prod 7.
  Communes à 0 (7) : Les Avirons, L'Étang-Salé, La Plaine-des-Palmistes, Le Port, La Possession, Le Tampon, Les Trois-Bassins — aucune attente par commune déclarée pour cette couche dans FAMILLES : pour information, pas un défaut retenu.


**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | NON | aucun lecteur trouvé |
| fiche commune | **OUI** | `src/labuse/api/fiche_commune.py:245` (sudocuh_procedures) ; `src/labuse/api/fiche_commune.py:271` (sudocuh_procedures) ; `src/labuse/api/fiche_commune.py:410` (sudocuh_procedures) |
| couches de la carte | NON | aucun lecteur trouvé |
| filtres | NON | aucun lecteur trouvé |
| outils (menu Outils) | NON | aucun lecteur trouvé |
| exports PDF/Excel | NON | aucun lecteur trouvé |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | **OUI** | `src/labuse/scoring/p_v2/qv14.py:95` (sudocuh_procedures) ; `src/labuse/scoring/p_v2/qv14.py:227` (sudocuh_procedures) |
| moteur de faisabilité | NON | aucun lecteur trouvé |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 8 donnée(s) déclarée(s) sur ce réservoir — `n_extraits_plu` (extraits (règlement)) → robinets outil ; `n_communes_rnu` (au RNU) → robinets admin, outil ; `statut_plu` (Règles d'urbanisme (statut)) → robinets fiche ; `plu_procedure_en_cours` (Procédure PLU en cours (Sudocuh)) → robinets fiche ; `habitants_n` (Habitants) → robinets fiche ; `destination_statut` (Peut-on ouvrir une activité ? (verdict)) → robinets copilote ; `n_procedures_plu` (Procédures d'urbanisme (en cours)) → robinets outil ; `reglement_plu_bloc` (Règlement de la zone (extraits)) → robinets fiche.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : fiche_parcelle 2, fiche_commune 4, outil 5.

**Lue par** : 2 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « Sudocuh (procédures d'urbanisme) » / « Sudocuh — état au 31/12/2024 (Licence Ouverte 2.0) » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : aucune autre ligne `data_sources` avec le même producteur, la même URL ou le même jeu (vérifié sur les 130 lignes : URL endpoint/documentation, `alias_de`, nom du jeu).

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `sudocuh_procedures` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.

## Verdict de la fiche

**SAINE**

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
