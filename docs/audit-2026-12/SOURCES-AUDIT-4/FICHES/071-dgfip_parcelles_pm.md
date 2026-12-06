# Fiche 71 — DGFiP — parcelles des personnes morales

**Statut** `connecte` · **slug réservoir** `dgfip_parcelles_pm` · **catégorie** proprietaire · **producteur déclaré** DGFiP · **accès** téléchargement/CSV
URL documentation : https://data.economie.gouv.fr/explore/dataset/fichiers-des-locaux-et-des-parcelles-des-personnes-morales/  
URL endpoint : https://data.economie.gouv.fr/api/v2/catalog/datasets/fichiers-des-locaux-et-des-parcelles-des-personnes-morales/attachments/fichier_des_parcelles_situation_2025_dpts_57_a_976_zip  
Nature registre : `propre` · tables déclarées : `parcelle_personne_morale`, `pm_proprietaires_millesimes` · couches (kind) : aucune

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | Situation 2026 ; historique des titulaires 2019–2025 | Situations DGFiP au 1er janvier de 2019 à 2026 |
| horizon de la donnée (`source_horizon_at`) | 2025-01-01 | 2026-01-01 |
| dernière ingestion (`last_sync_at`) | 2026-07-12 16:28:56 | 2026-11-26 22:27:27 |
| mode de remplissage / cadence prévue chez nous | one_shot / annuelle (400 j) | one_shot / annuelle (400 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | a_jour | a_jour |
| date réelle des données (max des colonnes date des tables alimentées) | `parcelle_personne_morale.millesime` max = 2026<br>`parcelle_personne_morale.date_import` max = 2026-11-29 21:08:59.722415+04<br>`pm_proprietaires_millesimes.millesime` max = 2025<br>`pm_proprietaires_millesimes.date_import` max = 2026-11-29 21:51:54.403093+04 | `parcelle_personne_morale.millesime` max = 2026<br>`parcelle_personne_morale.date_import` max = 2026-11-26 22:27:27.408487+04<br>`pm_proprietaires_millesimes.millesime` max = 2025<br>`pm_proprietaires_millesimes.date_import` max = 2026-11-26 22:27:27.408487+04 |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : Fichier des parcelles des personnes morales — situation 2026 (pièces jointes « fichiers des parcelles dpts 61 à 976 (situation 2026).zip » et descriptif 2026)  
Date/millésime publié : 2026-11-10 · Cadence du producteur : annuelle (situation au 1er janvier de chaque année, séries 2019 → 2026 en ligne)  
Preuve : https://data.economie.gouv.fr/api/v2/catalog/datasets/fichiers-des-locaux-et-des-parcelles-des-personnes-morales  
Lu sur la page : Métadonnées Opendatasoft : metadata_processed 2026-11-10T15:51:02, modified 2021-03-25, data_processed null, 38 pièces jointes dont « fichiers_des_parcelles_dpts_61_a_976_situation_2026zip », description : personnes morales « en situation du 1er janvier de l'année de référence (n ou n-1 selon la date de téléchargement) », l'endpoint en base pointe encore sur la pièce « situation 2025 dpts 57 à 976 »

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `entete`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « "68b6e479-a36812b" », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `ok` ; ingestion ONE-SHOT à la main (`labuse ingest-…`), aucune relance planifiée.

**Verdict fraîcheur — LOCAL : À JOUR (situation 2026 = dernière)**  
**Verdict fraîcheur — PROD : À JOUR (situations 2019→2026)**  
**Écart local ↔ prod** : millésime : local « Situation 2026 ; historique des titulaires 2019–2025 » ≠ prod « Situations DGFiP au 1er janvier de 2019 à 2026 »; horizon : local « 2025-01-01 » ≠ prod « 2026-01-01 »; last_sync : local « 2026-07-12 16:28:56.429917+04 » ≠ prod « 2026-11-26 22:27:27.408487+04 ».

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : `parcelle_personne_morale` écrite par `src/labuse/ingestion/demo_saint_paul.py:239` (INSERT INTO), `src/labuse/ingestion/personnes_morales.py:100` (INSERT INTO); `pm_proprietaires_millesimes` écrite par `src/labuse/ingestion/pm_droits.py:288` (INSERT INTO), `src/labuse/ingestion/pm_droits.py:314` (INSERT INTO), `src/labuse/ingestion/pm_millesimes.py:142` (INSERT INTO).
URL/fichier appelé : https://data.economie.gouv.fr/api/v2/catalog/datasets/fichiers-des-locaux-et-des-parcelles-des-personnes-morales/attachments/fichier_des_parcelles_situation_2025_dpts_57_a_976_zip. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `parcelle_personne_morale` | 84045 | 84045 | colonne `idu` (idu cadastral) |
| `pm_proprietaires_millesimes` | 544271 | 544271 | colonne `idu` (idu cadastral) |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=71) : **non déclarée au registre labuse.couverture**
- `parcelle_personne_morale` (clé : idu) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 1021 | 1021 | | Bras-Panon | 1205 | 1205 |
  | Entre-Deux | 587 | 587 | | L'Étang-Salé | 1424 | 1424 |
  | Petite-Île | 1481 | 1481 | | La Plaine-des-Palmistes | 1143 | 1143 |
  | Le Port | 4725 | 4725 | | La Possession | 2964 | 2964 |
  | Saint-André | 3667 | 3667 | | Saint-Benoît | 4145 | 4145 |
  | Saint-Denis | 11831 | 11831 | | Saint-Joseph | 3615 | 3615 |
  | Saint-Leu | 4002 | 4002 | | Saint-Louis | 3679 | 3679 |
  | Saint-Paul | 12708 | 12708 | | Saint-Pierre | 8063 | 8063 |
  | Saint-Philippe | 620 | 620 | | Sainte-Marie | 4392 | 4392 |
  | Sainte-Rose | 1292 | 1292 | | Sainte-Suzanne | 2213 | 2213 |
  | Salazie | 1143 | 1143 | | Le Tampon | 5552 | 5552 |
  | Les Trois-Bassins | 1331 | 1331 | | Cilaos | 1242 | 1242 |

- `pm_proprietaires_millesimes` (clé : idu) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 6221 | 6221 | | Bras-Panon | 7816 | 7816 |
  | Entre-Deux | 3659 | 3659 | | L'Étang-Salé | 9236 | 9236 |
  | Petite-Île | 8864 | 8864 | | La Plaine-des-Palmistes | 7124 | 7124 |
  | Le Port | 32835 | 32835 | | La Possession | 19869 | 19869 |
  | Saint-André | 24111 | 24111 | | Saint-Benoît | 27722 | 27722 |
  | Saint-Denis | 78730 | 78730 | | Saint-Joseph | 23106 | 23106 |
  | Saint-Leu | 26096 | 26096 | | Saint-Louis | 22293 | 22293 |
  | Saint-Paul | 82880 | 82880 | | Saint-Pierre | 50658 | 50658 |
  | Saint-Philippe | 4189 | 4189 | | Sainte-Marie | 28415 | 28415 |
  | Sainte-Rose | 8608 | 8608 | | Sainte-Suzanne | 14874 | 14874 |
  | Salazie | 7729 | 7729 | | Le Tampon | 33853 | 33853 |
  | Les Trois-Bassins | 8327 | 8327 | | Cilaos | 7056 | 7056 |


**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/api/enrichment.py:382` (parcelle_personne_morale) ; `src/labuse/api/fiche_blocs3.py:161` (parcelle_personne_morale) ; `src/labuse/api/fiche_blocs3.py:176` (parcelle_personne_morale) … (+20) |
| fiche commune | **OUI** | `src/labuse/api/fiche_commune.py:735` (parcelle_personne_morale) |
| couches de la carte | NON | aucun lecteur trouvé |
| filtres | **OUI** | `src/labuse/filtres/sources.py:160` (parcelle_personne_morale) ; `src/labuse/filtres/echantillons/dgfip_parcelles_pm.json:4` (parcelle_personne_morale) ; `src/labuse/api/recherche.py:40` (parcelle_personne_morale) … (+1) |
| outils (menu Outils) | **OUI** (7 outil(s)) | Courrier propriétaire — `src/labuse/courrier.py:370` ; Projets — `src/labuse/api/projets.py:1168` ; promo.py — `src/labuse/api/promo.py:35` ; api/moteurs.py (Assemblage / Communes) — `src/labuse/api/moteurs.py:256` ; api/modules.py (outils serveur) — `src/labuse/api/modules.py:245` ; Blocs fonciers — `src/labuse/blocs.py:11` ; (panneau) — `frontend/src/components/outils/ModulePanel.tsx:531` |
| exports PDF/Excel | NON | aucun lecteur trouvé |
| Copilote | **OUI** | `src/labuse/copilote_v2/outils.py:88` (parcelle_personne_morale) ; `src/labuse/copilote_v2/outils.py:335` (parcelle_personne_morale) |
| Radar / Veille | **OUI** | `src/labuse/alertes.py:264` (parcelle_personne_morale) ; `src/labuse/api/events.py:503` (parcelle_personne_morale) ; `src/labuse/api/veille_promoteurs.py:7` (parcelle_personne_morale) … (+6) |
| scoring | **OUI** | `src/labuse/cascade/context.py:305` (parcelle_personne_morale) ; `src/labuse/cascade/context.py:618` (parcelle_personne_morale) ; `src/labuse/cascade/context.py:677` (parcelle_personne_morale) … (+9) |
| moteur de faisabilité | **OUI** | `src/labuse/implantation/assiette.py:267` (parcelle_personne_morale) ; `src/labuse/implantation/assiette.py:269` (parcelle_personne_morale) |
| dashboard admin | **OUI** | `src/labuse/api/accueil.py:107` (parcelle_personne_morale) |

Registre des données : 8 donnée(s) déclarée(s) sur ce réservoir — `n_parcelles_pm` (Parcelles détenues) → robinets copilote, fiche, outil ; `acquisitions_pm_n` (Acquisitions récentes (PM)) → robinets outil ; `n_successions_veille` (Successions à venir) → robinets outil ; `n_blocs_pm` (Blocs fonciers) → robinets outil ; `n_parcelles_bloc` (Parcelles du bloc) → robinets outil ; `type_proprietaire` (Propriétaire (type)) → robinets fiche, outil ; `proprietaire_timeline_liste` (Historique propriétaire (millésimes PM)) → robinets fiche ; `acquereurs_pro_voisins` (Acquéreurs professionnels à proximité) → robinets fiche.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : fiche_parcelle 4, fiche_commune 1, outil 20, filtre 1, export 4, copilote 3, veille_producteur 2.

**Lue par** : 9 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « DGFiP — parcelles des personnes morales » / « Situations DGFiP au 1er janvier de 2019 à 2026 » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : aucune autre ligne `data_sources` avec le même producteur, la même URL ou le même jeu (vérifié sur les 130 lignes : URL endpoint/documentation, `alias_de`, nom du jeu).

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `parcelle_personne_morale` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.
- `pm_proprietaires_millesimes` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.

## Verdict de la fiche

**SAINE**

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
