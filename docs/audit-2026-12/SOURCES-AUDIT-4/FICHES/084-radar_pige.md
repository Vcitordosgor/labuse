# Fiche 84 — Radar (pige d'annonces)

**Statut** `manuel` · **slug réservoir** `radar_pige` · **catégorie** marche · **producteur déclaré** LABUSE — collecte humaine · **accès** saisie admin (100% humaine)
URL documentation : —  
URL endpoint : —  
Nature registre : `propre` · tables déclarées : `pige_annonces`, `pige_biens`, `pige_faits`, `pige_depots`, `pige_captures`, `pige_clics`, `pige_prix_historique`, `pige_interets_agence`, `radar_releves`, `pige_passes` · couches (kind) : aucune

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | Collecte manuelle — biens en vente (faits + lien) | Collecte manuelle — biens en vente (faits + lien) |
| horizon de la donnée (`source_horizon_at`) | — | — |
| dernière ingestion (`last_sync_at`) | 2026-10-27 00:39:41 | 2026-12-05 23:19:18 |
| mode de remplissage / cadence prévue chez nous | depot_manuel / quotidien (3 j) | auto_quotidien / quotidien (1 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `pige_annonces.date_saisie` max = 2026-10-29 17:04:04.215694+04<br>`pige_annonces.created_at` max = 2026-10-29 17:04:04.215694+04<br>`pige_annonces.first_publication_date` max = 2026-10-29 05:14:49.243+04<br>`pige_annonces.index_date` max = 2026-10-29 10:48:20.146+04<br>`pige_annonces.expiration_date` max = 2026-12-08 20:06:31+04<br>`pige_biens.date_publication` max = 2026-10-29<br>`pige_biens.date_premiere_saisie` max = 2026-10-29 17:04:04.215694+04<br>`pige_biens.date_derniere_confirmation` max = 2026-10-30 02:38:59.46791+04<br>`pige_biens.created_at` max = 2026-10-29 17:04:04.215694+04<br>`pige_biens.retiree_le` max = 2026-10-27 00:42:03.508215+04<br>`pige_biens.vendue_le` max = <br>`pige_biens.last_seen_at` max = 2026-10-30 02:38:59.46791+04<br>`pige_faits.valide_at` max = 2026-10-29 17:04:04.215694+04<br>`pige_faits.updated_at` max = 2026-10-30 02:38:59.46791+04<br>`pige_depots.date_depot` max = 2026-10-27 00:37:39.665056+04<br>`pige_captures.date_capture` max = <br>`pige_captures.created_at` max = <br>`pige_clics.date_clic` max = 2026-09-28 01:34:47.433303+04<br>`pige_prix_historique.date_constat` max = 2026-10-27<br>`pige_prix_historique.created_at` max = 2026-10-27 00:34:04.150014+04<br>`pige_interets_agence.created_at` max = <br>`radar_releves.jour` max = <br>`radar_releves.created_at` max = <br>`pige_passes.captured_at` max = 2026-10-27 00:34:00.29+04<br>`pige_passes.created_at` max = 2026-10-27 00:39:52.675885+04<br>`pige_passes.updated_at` max = 2026-10-27 00:42:03.508215+04 | `pige_annonces.date_saisie` max = 2026-12-05 23:19:18.072795+04<br>`pige_annonces.created_at` max = 2026-12-05 23:19:02.019361+04<br>`pige_annonces.first_publication_date` max = 2026-12-05 11:56:42.779+04<br>`pige_annonces.index_date` max = 2026-12-05 22:10:48.355+04<br>`pige_annonces.expiration_date` max = 2027-02-01 17:52:55+04<br>`pige_biens.date_publication` max = 2026-12-05<br>`pige_biens.date_premiere_saisie` max = 2026-12-05 23:19:02.019361+04<br>`pige_biens.date_derniere_confirmation` max = 2026-12-05 23:19:18.072795+04<br>`pige_biens.created_at` max = 2026-12-05 23:19:02.019361+04<br>`pige_biens.retiree_le` max = 2026-12-06 04:00:04.259726+04<br>`pige_biens.vendue_le` max = <br>`pige_biens.last_seen_at` max = 2026-12-05 23:19:18.072795+04<br>`pige_faits.valide_at` max = 2026-12-05 23:19:02.019361+04<br>`pige_faits.updated_at` max = 2026-12-05 23:19:18.072795+04<br>`pige_depots.date_depot` max = 2026-12-05 23:19:18.072795+04<br>`pige_captures.date_capture` max = <br>`pige_captures.created_at` max = <br>`pige_clics.date_clic` max = 2026-09-28 01:34:47.433303+04<br>`pige_prix_historique.date_constat` max = 2026-12-05<br>`pige_prix_historique.created_at` max = 2026-12-05 23:18:48.473113+04<br>`pige_interets_agence.created_at` max = <br>`radar_releves.jour` max = <br>`radar_releves.created_at` max = <br>`pige_passes.captured_at` max = 2026-12-05 22:59:23.911+04<br>`pige_passes.created_at` max = 2026-12-05 23:16:49.998649+04<br>`pige_passes.updated_at` max = 2026-12-05 23:30:27.88834+04 |

**Producteur, vérifié en ligne le 2026-12-06** (NON VÉRIFIÉ) : sans producteur externe (collecte manuelle interne LABUSE)  
Date/millésime publié : — · Cadence du producteur : manuelle / irrégulière  
Preuve : —  
Lu sur la page : Source interne sans URL de documentation ni d'endpoint, aucune page producteur à consulter en ligne

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `rappel`, actif=t) — prod : dernier passage —, vu « — », statut `—` ; local : dernier passage —, statut `—` ; rappel manuel tous les 7 j ; la sentinelle « rappel » ne sonde rien : elle rappelle un geste manuel à échéance ; dépôt automatique par l'extension Radar (pas un job du registre).
→ **AUCUN MÉCANISME automatique** : ni job d'ingestion, ni sonde amont (au mieux un rappel).

**Verdict fraîcheur — LOCAL : EN RETARD (6 semaines : dernière collecte locale 27/10/2026)**  
**Verdict fraîcheur — PROD : À JOUR (collecte du 05/12/2026 ; source interne)**  
**Écart local ↔ prod** : last_sync : local « 2026-10-27 00:39:41.850086+04 » ≠ prod « 2026-12-05 23:19:18.072795+04 »; mode : local « depot_manuel » ≠ prod « auto_quotidien »; cadence_j : local « 3 » ≠ prod « 1 »; `pige_annonces` : 528 lignes local / 2166 prod; `pige_biens` : 513 lignes local / 1881 prod; `pige_faits` : 513 lignes local / 1881 prod; `pige_depots` : 73 lignes local / 705 prod; `pige_prix_historique` : 70 lignes local / 590 prod; `pige_passes` : 25 lignes local / 107 prod.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : `pige_annonces` écrite par `src/labuse/pige/depot_agence.py:66` (INSERT INTO), `src/labuse/pige/html_ingest.py:398` (INSERT INTO), `src/labuse/pige/html_ingest.py:414` (INSERT INTO), `src/labuse/pige/intake.py:152` (INSERT INTO); `pige_biens` écrite par `src/labuse/pige/depot_agence.py:53` (INSERT INTO), `src/labuse/pige/html_ingest.py:410` (INSERT INTO), `src/labuse/pige/intake.py:146` (INSERT INTO); `pige_faits` écrite par `src/labuse/pige/depot_agence.py:76` (INSERT INTO), `src/labuse/pige/html_ingest.py:292` (INSERT INTO), `src/labuse/pige/intake.py:159` (INSERT INTO); `pige_depots` écrite par `src/labuse/pige/html_ingest.py:507` (INSERT INTO); `pige_captures` écrite par `src/labuse/pige/intake.py:168` (INSERT INTO); `pige_clics` écrite par `src/labuse/pige/client.py:340` (INSERT INTO); `pige_prix_historique` écrite par `src/labuse/pige/api.py:516` (INSERT INTO), `src/labuse/pige/html_ingest.py:78` (INSERT INTO), `src/labuse/pige/intake.py:251` (INSERT INTO); `pige_interets_agence` écrite par `src/labuse/pige/depot_agence.py:104` (INSERT INTO); `radar_releves` écrite par `src/labuse/pige/releves.py:94` (INSERT INTO); `pige_passes` écrite par `src/labuse/pige/api.py:182` (INSERT INTO).
URL/fichier appelé : —. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `pige_annonces` | 528 | 2166 | aucune clé parcelle/commune directe (colonnes : annonce_id, bien_id, portail, url_sortante, date_saisie, created_at, list_id, first_publication_date) |
| `pige_biens` | 513 | 1881 | colonne `idu` (idu cadastral) |
| `pige_faits` | 513 | 1881 | aucune clé parcelle/commune directe (colonnes : bien_id, prix, type_bien, pieces, surface_hab, surface_terrain, dpe_classe, dpe_conso) |
| `pige_depots` | 73 | 705 | aucune clé parcelle/commune directe (colonnes : id, nom_fichier, hash, chemin_archive, nb_annonces, nb_nouvelles, nb_maj, nb_a_qualifier) |
| `pige_captures` | 0 | 0 | aucune clé parcelle/commune directe (colonnes : id, bien_id, annonce_id, chemin_prive, hash, date_capture, created_at) |
| `pige_clics` | 4 | 4 | aucune clé parcelle/commune directe (colonnes : id, compte_id, bien_id, annonce_id, portail, date_clic) |
| `pige_prix_historique` | 70 | 590 | aucune clé parcelle/commune directe (colonnes : id, bien_id, date_constat, ancien_prix, nouveau_prix, created_at) |
| `pige_interets_agence` | 0 | 0 | aucune clé parcelle/commune directe (colonnes : id, bien_id, compte_id, created_at) |
| `radar_releves` | 0 | 0 | aucune clé parcelle/commune directe (colonnes : jour, annonces, rattachees, paires, communes, types, created_at) |
| `pige_passes` | 25 | 107 | aucune clé parcelle/commune directe (colonnes : id, passe, captured_at, n_pages, n_nouvelles, n_maj, n_prix_modifies, n_supprimees) |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=84) : **non déclarée au registre labuse.couverture**
- `pige_annonces` : (aucune colonne commune) — couverture par commune NON VÉRIFIABLE (pas de rattachement communal direct).
- `pige_biens` (clé : commune) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 3 | 21 | | Bras-Panon | 4 | 7 |
  | Entre-Deux | 3 | 24 | | L'Étang-Salé | 6 | 30 |
  | Petite-Île | 6 | 25 | | La Plaine-des-Palmistes | 9 | 18 |
  | Le Port | 4 | 9 | | La Possession | 21 | 73 |
  | Saint-André | 18 | 58 | | Saint-Benoît | 10 | 45 |
  | Saint-Denis | 149 | 458 | | Saint-Joseph | 12 | 80 |
  | Saint-Leu | 15 | 84 | | Saint-Louis | 24 | 98 |
  | Saint-Paul | 72 | 266 | | Saint-Pierre | 69 | 250 |
  | Saint-Philippe **0** | 0 | 8 | | Sainte-Marie | 21 | 64 |
  | Sainte-Rose | 1 | 6 | | Sainte-Suzanne | 5 | 26 |
  | Salazie | 5 | 12 | | Le Tampon | 45 | 196 |
  | Les Trois-Bassins | 8 | 12 | | Cilaos | 3 | 11 |
  Communes à 0 (1) : Saint-Philippe — aucune attente par commune déclarée pour cette couche dans FAMILLES : pour information, pas un défaut retenu.

- `pige_captures` : (aucune colonne commune) — couverture par commune NON VÉRIFIABLE (pas de rattachement communal direct).
- `pige_clics` : (aucune colonne commune) — couverture par commune NON VÉRIFIABLE (pas de rattachement communal direct).
- `pige_depots` : (aucune colonne commune) — couverture par commune NON VÉRIFIABLE (pas de rattachement communal direct).
- `pige_faits` : (aucune colonne commune) — couverture par commune NON VÉRIFIABLE (pas de rattachement communal direct).
- `pige_interets_agence` : (aucune colonne commune) — couverture par commune NON VÉRIFIABLE (pas de rattachement communal direct).
- `pige_passes` : (aucune colonne commune) — couverture par commune NON VÉRIFIABLE (pas de rattachement communal direct).
- `pige_prix_historique` : (aucune colonne commune) — couverture par commune NON VÉRIFIABLE (pas de rattachement communal direct).
- `radar_releves` : (aucune colonne commune) — couverture par commune NON VÉRIFIABLE (pas de rattachement communal direct).

**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/api/app.py:5635` (pige_annonces) ; `src/labuse/api/app.py:6259` (pige_annonces) ; `src/labuse/api/app.py:5634` (pige_biens) … (+4) |
| fiche commune | **OUI** | `src/labuse/api/fiche_commune.py:76` (pige_annonces) |
| couches de la carte | NON | aucun lecteur trouvé |
| filtres | NON | aucun lecteur trouvé |
| outils (menu Outils) | **OUI** (1 outil(s)) | Mon secteur — `src/labuse/api/mon_secteur.py:137` |
| exports PDF/Excel | NON | aucun lecteur trouvé |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | **OUI** | `src/labuse/pige/comptage_nuit.py:12` (pige_annonces) ; `src/labuse/pige/comptage_nuit.py:14` (pige_annonces) ; `src/labuse/pige/comptage_nuit.py:29` (pige_annonces) … (+320) |
| scoring | NON | aucun lecteur trouvé |
| moteur de faisabilité | NON | aucun lecteur trouvé |
| dashboard admin | **OUI** | `src/labuse/cockpit_resume.py:794` (pige_annonces) ; `src/labuse/api/dashboard.py:3126` (pige_annonces) ; `frontend/src/components/admin/Radar.tsx:75` (pige_depots) … (+7) |

Registre des données : 9 donnée(s) déclarée(s) sur ce réservoir — `radar_annonces_liste` (Annonces Radar de la parcelle) → robinets fiche ; `annonces_actives_n` (Biens en vente) → robinets fiche, outil ; `prix_demande_median_eur_m2` (Prix demandé (médiane)) → robinets fiche, outil ; `delai_vente_median_j` (Délai médian) → robinets outil ; `ecart_demande_acte_pct` (Écart demandé/acté) → robinets fiche, outil ; `prix_demande_eur` (Prix demandé) → robinets fiche, outil ; `n_biens_du_jour` (Biens du jour (digest)) → robinets notification ; `n_biens_veille` (NB_BIENS (Brevo 13)) → robinets notification ; `n_depots_a_verifier` (Dépôts à vérifier) → robinets admin.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : fiche_parcelle 2, fiche_commune 1, outil 1, radar 18, digest 5.

**Lue par** : 5 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « Radar (pige d'annonces) » / « Collecte manuelle — biens en vente (faits + lien) » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : aucune autre ligne `data_sources` avec le même producteur, la même URL ou le même jeu (vérifié sur les 130 lignes : URL endpoint/documentation, `alias_de`, nom du jeu).

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `pige_annonces` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.
- `pige_biens` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.
- `pige_faits` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.
- `pige_depots` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.
- `pige_captures` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.
- `pige_clics` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.
- `pige_prix_historique` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **62** / prod **217**.
- `pige_interets_agence` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.
- `radar_releves` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.
- `pige_passes` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.
`pige_prix_historique` : 62 (local) / 217 (prod) lignes identiques = relevés de prix répétés sans changement ; effet : historique de prix gonflé de points plats (affichage Radar), aucun montant faussé.

## Verdict de la fiche

**À CORRIGER**

- [propreté] pige_prix_historique : 62 ligne(s) strictement identique(s) en local / 217 en prod — effet client : aucun compteur client sommant ces lignes sans DISTINCT identifié — à confirmer (NON VÉRIFIÉ)

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
