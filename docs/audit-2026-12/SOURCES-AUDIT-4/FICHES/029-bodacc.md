# Fiche 29 — BODACC (procédures collectives)

**Statut** `connecte` · **slug réservoir** `bodacc` · **catégorie** economie · **producteur déclaré** DILA (Opendatasoft) · **accès** REST
URL documentation : https://bodacc-datadila.opendatasoft.com/explore/dataset/annonces-commerciales/  
URL endpoint : https://bodacc-datadila.opendatasoft.com/api/explore/v2.1/catalog/datasets/annonces-commerciales/records  
Nature registre : `propre` · tables déclarées : `bodacc_sondages`, `bodacc_procedures`, `bodacc_annonces_owner`, `annonces`, `bodacc_depots` · couches (kind) : aucune

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | — | — |
| horizon de la donnée (`source_horizon_at`) | 2026-07-02 | 2026-12-04 |
| dernière ingestion (`last_sync_at`) | 2026-12-05 11:10:38 | 2026-12-06 06:43:39 |
| mode de remplissage / cadence prévue chez nous | job_sur_clic / — (3 j) | job_sur_clic / — (3 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `bodacc_sondages.sonde_le` max = 2026-12-05 11:10:38.312749+04<br>`bodacc_procedures.date_annonce` max = 2026-08-21<br>`bodacc_procedures.ingested_at` max = 2026-09-05 21:40:00.895321+04<br>`bodacc_annonces_owner.date_annonce` max = 2026-07-09<br>`bodacc_annonces_owner.fetched_at` max = 2026-07-10 16:25:54.006036+04<br>`annonces.at` max = <br>`bodacc_depots.date_cloture` max = 2117-11-03<br>`bodacc_depots.date_parution` max = 2026-09-13<br>`bodacc_depots.ingested_at` max = 2026-09-14 22:55:24.448873+04 | `bodacc_sondages.sonde_le` max = 2026-12-06 06:40:05.414349+04<br>`bodacc_procedures.date_annonce` max = 2026-12-04<br>`bodacc_procedures.ingested_at` max = 2026-12-05 06:40:05.584745+04<br>`bodacc_annonces_owner.date_annonce` max = 2026-07-09<br>`bodacc_annonces_owner.fetched_at` max = 2026-07-10 16:25:54.006036+04<br>`annonces.at` max = <br>`bodacc_depots.date_cloture` max = 2117-11-03<br>`bodacc_depots.date_parution` max = 2026-09-13<br>`bodacc_depots.ingested_at` max = 2026-09-14 22:55:24.448873+04 |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : annonces-commerciales : data_processed 2026-12-06T00:18:02 (51 672 470 enregistrements)  
Date/millésime publié : 2026-12-06 · Cadence du producteur : non publiée (metas update_frequency = null)  
Preuve : https://bodacc-datadila.opendatasoft.com/api/explore/v2.1/catalog/datasets/annonces-commerciales  
Lu sur la page : metas.default.modified 2021-06-22T09:07:24, data_processed 2026-12-06T00:18:02.863, records_count 51672470, update_frequency null, page information Opendatasoft n'affiche que des placeholders non rendus

**Mécanisme de mise à jour** : job du registre `ingest-bodacc` (`src/labuse/jobs.py`) — prod : dernier succès 2026-12-06 06:46, dernier échec 2026-11-30 06:40 (51 ok / 1 échecs dans `job_runs`) — dernière erreur : « RuntimeError: ingest-bodacc a échoué (code 1) :    216 │   @staticmethod                                                      │ │   217 │   def _where_score_v(s » ; local : jamais exécuté (`job_runs` vide pour ce job) ; sentinelle `source_veille` (méthode `api`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 2026-12-06 », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `ok`.

**Verdict fraîcheur — LOCAL : EN RETARD (5 mois : horizon local 02/07/2026 malgré last_sync 05/12/2026)**  
**Verdict fraîcheur — PROD : À JOUR (horizon 04/12/2026, last_sync 06/12/2026, job ingest-bodacc)**  
**Écart local ↔ prod** : horizon : local « 2026-07-02 » ≠ prod « 2026-12-04 »; last_sync : local « 2026-12-05 11:10:38.312749+04 » ≠ prod « 2026-12-06 06:43:39.519396+04 »; `bodacc_sondages` : 12607 lignes local / 13282 prod; `bodacc_procedures` : 674 lignes local / 694 prod.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : `bodacc_sondages` écrite par `src/labuse/ingestion/bodacc.py:111` (INSERT INTO); `bodacc_procedures` écrite par `src/labuse/ingestion/bodacc.py:176` (INSERT INTO); `bodacc_annonces_owner` écrite par `src/labuse/ingestion/score_v_fetch.py:179` (INSERT INTO); `annonces` écrite par `src/labuse/api/events.py:1609` (INSERT INTO); `bodacc_depots` écrite par `src/labuse/ingestion/bodacc.py:58` (INSERT INTO).
URL/fichier appelé : https://bodacc-datadila.opendatasoft.com/api/explore/v2.1/catalog/datasets/annonces-commerciales/records. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `bodacc_sondages` | 12607 | 13282 | `siren` → parcelle_personne_morale (propriétaire) |
| `bodacc_procedures` | 674 | 694 | `siren` → parcelle_personne_morale (propriétaire) |
| `bodacc_annonces_owner` | 1418 | 1418 | `siren` → parcelle_personne_morale (propriétaire) |
| `annonces` | 0 | 0 | aucune clé parcelle/commune directe (colonnes : id, type, titre, corps, lien, envoye_par, at, n_cible) |
| `bodacc_depots` | 14078 | 14078 | `siren` → parcelle_personne_morale (propriétaire) |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=29) : **non déclarée au registre labuse.couverture**
- `annonces` : (aucune colonne commune) — couverture par commune NON VÉRIFIABLE (pas de rattachement communal direct).
- `bodacc_annonces_owner` : (aucune colonne commune) — couverture par commune NON VÉRIFIABLE (pas de rattachement communal direct).
- `bodacc_depots` : (aucune colonne commune) — couverture par commune NON VÉRIFIABLE (pas de rattachement communal direct).
- `bodacc_procedures` : (aucune colonne commune) — couverture par commune NON VÉRIFIABLE (pas de rattachement communal direct).
- `bodacc_sondages` : (aucune colonne commune) — couverture par commune NON VÉRIFIABLE (pas de rattachement communal direct).

**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/api/app.py:2159` (bodacc_procedures) ; `src/labuse/api/app.py:7305` (bodacc_procedures) ; `src/labuse/api/app.py:7309` (bodacc_procedures) … (+16) |
| fiche commune | **OUI** | `src/labuse/api/fiche_commune.py:38` (annonces) ; `src/labuse/api/fiche_commune.py:42` (annonces) ; `src/labuse/api/fiche_commune.py:67` (annonces) … (+14) |
| couches de la carte | NON | aucun lecteur trouvé |
| filtres | **OUI** | `src/labuse/filtres/sources.py:241` (bodacc_procedures) ; `src/labuse/filtres/echantillons/bodacc.json:4` (bodacc_procedures) ; `src/labuse/filtres/echantillon_communes.py:42` (annonces) … (+3) |
| outils (menu Outils) | **OUI** (6 outil(s)) | Projets — `src/labuse/api/projets.py:1169` ; Mon secteur — `src/labuse/api/mon_secteur.py:5` ; Étude de zone — `frontend/src/components/outils/EtudeZone.tsx:313` ; Estimer un bien — `frontend/src/components/outils/AnalyserAnnonce.tsx:348` ; Assemblage / Communes (moteurs) — `frontend/src/components/outils/moteurs.tsx:885` ; api/modules.py (outils serveur) — `src/labuse/api/modules.py:276` |
| exports PDF/Excel | **OUI** | `src/labuse/api/pdf_premium.py:426` (annonces) |
| Copilote | **OUI** | `src/labuse/copilote_v2/resume_fiche.py:330` (annonces) ; `src/labuse/copilote_v2/resume_fiche.py:331` (annonces) ; `src/labuse/copilote_v2/resume_fiche.py:382` (annonces) … (+2) |
| Radar / Veille | **OUI** | `src/labuse/alertes.py:265` (bodacc_procedures) ; `src/labuse/api/events.py:503` (bodacc_procedures) ; `src/labuse/pige/comptage_nuit.py:7` (annonces) … (+101) |
| scoring | **OUI** | `src/labuse/cascade/context.py:61` (bodacc_sondages) ; `src/labuse/cascade/context.py:302` (bodacc_sondages) ; `src/labuse/cascade/context.py:306` (bodacc_sondages) … (+7) |
| moteur de faisabilité | NON | aucun lecteur trouvé |
| dashboard admin | **OUI** | `src/labuse/cockpit_resume.py:777` (annonces) ; `src/labuse/cockpit_resume.py:794` (annonces) ; `frontend/src/components/admin/__fixtures__/adminFluxReal.json:847` (annonces) … (+8) |

Registre des données : 3 donnée(s) déclarée(s) sur ce réservoir — `etablissements_parcelle_liste` (Établissements sur la parcelle) → robinets fiche ; `evenements_proprietaire_liste` (Événements propriétaire (BODACC)) → robinets fiche ; `dernier_depot_comptes` (Dépôt de comptes (dernier / silence)) → robinets outil.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : fiche_parcelle 2, outil 3, filtre 1, copilote 2, veille_producteur 1.

**Lue par** : 9 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « BODACC (procédures collectives) » / « — » (prod) — millésime VIDE sur la page Sources & fraîcheur : le client ne voit aucune date (propreté).

## C. Doublons

**C1. Doublon de source** : aucune autre ligne `data_sources` avec le même producteur, la même URL ou le même jeu (vérifié sur les 130 lignes : URL endpoint/documentation, `alias_de`, nom du jeu).

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `bodacc_sondages` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.
- `bodacc_procedures` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.
- `bodacc_annonces_owner` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.
- `annonces` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.
- `bodacc_depots` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.

## Verdict de la fiche

**À CORRIGER**

- [propreté] millésime vide local et prod (seul `source_horizon_at` est renseigné)

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
