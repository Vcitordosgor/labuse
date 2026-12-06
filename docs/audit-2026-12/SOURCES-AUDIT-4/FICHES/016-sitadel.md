# Fiche 16 — SITADEL (autorisations d'urbanisme)

**Statut** `connecte` · **slug réservoir** `sitadel` · **catégorie** dynamique · **producteur déclaré** SDES (Dido) · **accès** REST/CSV
URL documentation : https://www.statistiques.developpement-durable.gouv.fr/donnees-des-permis-de-construire-et-autres-autorisations-durbanisme  
URL endpoint : https://data.statistiques.developpement-durable.gouv.fr/dido/api/v1/datafiles/{rid}/csv  
Nature registre : `propre` · tables déclarées : `sitadel_permits`, `via_permits_geo` · couches (kind) : aucune

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | 2026-11 | — |
| horizon de la donnée (`source_horizon_at`) | 2026-06-30 | 2026-09-30 |
| dernière ingestion (`last_sync_at`) | 2026-11-30 13:59:32 | 2026-11-15 06:12:51 |
| mode de remplissage / cadence prévue chez nous | cron_mensuel / mensuelle (35 j) | cron_mensuel / mensuel (35 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | a_jour | a_jour |
| date réelle des données (max des colonnes date des tables alimentées) | `sitadel_permits.date` max = 2026-11-02 00:00:00+04<br>`sitadel_permits.date_depot` max = 2026-10-14<br>`via_permits_geo.d` max = 2026-10-30 | `sitadel_permits.date` max = 2026-09-30 00:00:00+04<br>`sitadel_permits.date_depot` max = 2026-09-30<br>`via_permits_geo.d` max = 2026-09-30 |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : Sitadel « Liste des permis de construire et autres autorisations d'urbanisme » millésime 2026-11 diffusé le 2026-11-27 (couverture jusqu'au 2026-10-31)  
Date/millésime publié : 2026-11-27 · Cadence du producteur : mensuelle (« Mise à jour mensuelle », frequency monthly)  
Preuve : https://www.statistiques.developpement-durable.gouv.fr/donnees-des-permis-de-construire-et-autres-autorisations-durbanisme + https://data.statistiques.developpement-durable.gouv.fr/dido/api/v1/datasets?text=sitadel  
Lu sur la page : Page SDES : « Dernière mise à jour : 27 novembre 2026 », « Mise à jour mensuelle », diffusé « chaque mois en même temps que les statistiques sur la construction neuve » , Dido : dataset last_modified 2026-11-27T09:48:04Z, temporal_coverage 2013-01-01 à 2026-10-31, millésime « 2026-11 » diffusé 2026-11-27T07:45:00Z , publication « Construction de logements : résultats à fin octobre 2026 (France entière) » « Publié le 27/11/2026 »

**Mécanisme de mise à jour** : job du registre `ingest-sitadel` (`src/labuse/jobs.py`) — prod : dernier succès 2026-11-15 06:13, dernier échec 2026-11-15 06:11 (1 ok / 1 échecs dans `job_runs`) — dernière erreur : « PermissionError: [Errno 13] Permission denied: '/home/ubuntu' » ; local : jamais exécuté (`job_runs` vide pour ce job) ; sentinelle `source_veille` (méthode `api`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 2026-10-31 », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `nouvelle_version`.

**Verdict fraîcheur — LOCAL : À JOUR (millésime 2026-11 = diffusion SDES du 27/11/2026)**  
**Verdict fraîcheur — PROD : EN RETARD (1 millésime mensuel au moins : prod horizon 30/09/2026, last_sync 15/11/2026, millésime vide ; le job `ingest-sitadel` a 1 succès et 1 échec le 15/11 dans `job_runs` ; le 2026-11 (27/11) n'est pas chargé)**  
**Écart local ↔ prod** : millésime : local « 2026-11 » ≠ prod « — »; horizon : local « 2026-06-30 » ≠ prod « 2026-09-30 »; last_sync : local « 2026-11-30 13:59:32.09477+04 » ≠ prod « 2026-11-15 06:12:51.266271+04 »; cadence : local « mensuelle » ≠ prod « mensuel »; `sitadel_permits` : 52281 lignes local / 51063 prod; `via_permits_geo` : 50998 lignes local / 50367 prod.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : `sitadel_permits` écrite par `src/labuse/ingestion/demo_saint_paul.py:197` (INSERT INTO), `src/labuse/ingestion/demo_saint_paul.py:206` (INSERT INTO), `src/labuse/ingestion/permits.py:68` (INSERT INTO), `src/labuse/ingestion/permits_sdes.py:116` (INSERT INTO); `via_permits_geo` : aucun INSERT/COPY trouvé dans `src/labuse` ni `scripts` (table remplie hors code, ou par ORM/`CREATE TABLE AS`).
URL/fichier appelé : https://data.statistiques.developpement-durable.gouv.fr/dido/api/v1/datafiles/{rid}/csv. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `sitadel_permits` | 52281 | 51063 | géométrie `geom` (intersection avec parcels à la lecture) |
| `via_permits_geo` | 50998 | 50367 | aucune clé parcelle/commune directe (colonnes : acte_id, permit_id, type, d, etat, g) |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=16) : **non déclarée au registre labuse.couverture**
- `sitadel_permits` (clé : commune) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 941 | 929 | | Bras-Panon | 768 | 753 |
  | Entre-Deux | 785 | 759 | | L'Étang-Salé | 1300 | 1269 |
  | Petite-Île | 1234 | 1217 | | La Plaine-des-Palmistes | 1003 | 988 |
  | Le Port | 1313 | 1264 | | La Possession | 2033 | 1977 |
  | Saint-André | 2815 | 2714 | | Saint-Benoît | 2567 | 2505 |
  | Saint-Denis | 4054 | 3938 | | Saint-Joseph | 2844 | 2737 |
  | Saint-Leu | 2600 | 2579 | | Saint-Louis | 3309 | 3203 |
  | Saint-Paul | 6561 | 6443 | | Saint-Pierre | 6659 | 6539 |
  | Saint-Philippe | 489 | 482 | | Sainte-Marie | 2349 | 2310 |
  | Sainte-Rose | 525 | 492 | | Sainte-Suzanne | 1652 | 1632 |
  | Salazie | 605 | 595 | | Le Tampon | 4577 | 4518 |
  | Les Trois-Bassins | 831 | 815 | | Cilaos | 467 | 405 |

- `via_permits_geo` : (aucune colonne commune) — couverture par commune NON VÉRIFIABLE (pas de rattachement communal direct).

**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/api/site_voisinage.py:53` (sitadel_permits) ; `src/labuse/api/site_voisinage.py:87` (sitadel_permits) ; `src/labuse/api/site_voisinage.py:129` (sitadel_permits) … (+9) |
| fiche commune | **OUI** | `src/labuse/api/fiche_commune.py:520` (sitadel_permits) ; `src/labuse/api/fiche_commune.py:535` (sitadel_permits) |
| couches de la carte | NON | aucun lecteur trouvé |
| filtres | **OUI** | `src/labuse/filtres/sources.py:133` (sitadel_permits) ; `src/labuse/filtres/echantillons/sitadel.json:4` (sitadel_permits) |
| outils (menu Outils) | **OUI** (3 outil(s)) | api/moteurs.py (Assemblage / Communes) — `src/labuse/api/moteurs.py:679` ; CRM / carnet — `src/labuse/api/carnet.py:127` ; api/modules.py (outils serveur) — `src/labuse/api/modules.py:695` |
| exports PDF/Excel | **OUI** | `src/labuse/exports/robinet_fiche.py:194` (sitadel_permits) ; `src/labuse/flash/data.py:98` (sitadel_permits) ; `src/labuse/flash/data.py:653` (sitadel_permits) … (+4) |
| Copilote | **OUI** | `src/labuse/copilote_v2/recap.py:21` (sitadel_permits) ; `src/labuse/copilote_v2/recap.py:24` (sitadel_permits) ; `src/labuse/copilote_v2/veilles.py:103` (sitadel_permits) … (+1) |
| Radar / Veille | **OUI** | `src/labuse/alertes.py:244` (sitadel_permits) ; `src/labuse/alertes_migration.py:32` (sitadel_permits) ; `src/labuse/alertes_migration.py:57` (sitadel_permits) … (+16) |
| scoring | **OUI** | `src/labuse/cascade/layers/phase2.py:92` (sitadel_permits) ; `src/labuse/cascade/context.py:223` (sitadel_permits) ; `src/labuse/cascade/context.py:486` (sitadel_permits) … (+6) |
| moteur de faisabilité | **OUI** | `src/labuse/faisabilite/viabilisation_build.py:56` (sitadel_permits) ; `src/labuse/faisabilite/viabilisation_build.py:61` (sitadel_permits) ; `src/labuse/faisabilite/viabilisation_build.py:65` (sitadel_permits) … (+22) |
| dashboard admin | **OUI** | `src/labuse/api/accueil.py:146` (sitadel_permits) ; `src/labuse/api/accueil.py:147` (sitadel_permits) ; `src/labuse/api/accueil.py:148` (sitadel_permits) |

Registre des données : 16 donnée(s) déclarée(s) sur ce réservoir — `tier_opportunite` (Verdict · Classement servi) → robinets couche, fiche, outil, pdf ; `tranche_prix_vefa` (Prix du logement neuf (VEFA)) → robinets couche ; `capacite_ratio_median_sdp` (Ratio médian autorisé / capacité (SDP)) → robinets pdf ; `capacite_ratio_median_logements` (Ratio médian autorisé / capacité (logements)) → robinets pdf ; `comparateur_composite` (Score composite) → robinets outil ; `stock_opportunites` (Stock d'opportunités (brûlantes + chaudes)) → robinets fiche, outil ; `velocite_delai_median_mois` (Vélocité admin (délai dépôt→autorisation) — NON MESURÉ (dépôt à l'année) : retiré de l'affichage ET du classement (axe sorti du composite, FIX-8)) → robinets  ; `permis_5a_n` (Permis de la commune sur 5 ans (SITADEL)) → robinets outil ; `permis_12m_n` (Permis de la commune sur 12 mois) → robinets copilote, fiche, outil ; `point_mort_n` (Permis au point mort) → robinets fiche, outil ; `n_permis_proximite` (Permis à 500 m sur 24 mois) → robinets fiche ; `depots_secteur_n` (Déposés · section cadastrale (36 mois)) → robinets fiche … (+4).
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : fiche_parcelle 8, fiche_commune 7, outil 16, filtre 1, export 6, copilote 11, veille_producteur 2.

**Lue par** : 10 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « SITADEL (autorisations d'urbanisme) » / « — » (prod) — PROD : millésime vide ; le client prod ne sait pas de quand datent les permis (propreté).

## C. Doublons

**C1. Doublon de source** : aucune autre ligne `data_sources` avec le même producteur, la même URL ou le même jeu (vérifié sur les 130 lignes : URL endpoint/documentation, `alias_de`, nom du jeu).

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `sitadel_permits` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0** ; rattachement communal incohérent avec la géométrie (commune/geom) : local **20** / prod **20**.
- `via_permits_geo` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.

## Verdict de la fiche

**À CORRIGER**

- [retard] prod : permis arrêtés au 30/09/2026 alors que SDES a diffusé 2026-10 et 2026-11 ; dernier job du 15/11 en échec (voir mécanisme)
- [propreté] millésime vide en prod
- [propreté] sitadel_permits : 20 (local) / 20 (prod) ligne(s) dont la colonne commune ne correspond pas à la géométrie — fausse les comptages par commune si cette colonne est lue

**À trancher par Vic** : relancer `ingest-sitadel` en prod et traiter l'échec du 15/11 ?

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
