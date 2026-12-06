# Fiche 86 — SIRENE établissements géolocalisés

**Statut** `connecte` · **slug réservoir** `sirene_etablissements` · **catégorie** economie · **producteur déclaré** INSEE / data.gouv · **accès** parquet (data.gouv)
URL documentation : https://www.data.gouv.fr/fr/datasets/geolocalisation-des-etablissements-du-repertoire-sirene-pour-les-etudes-statistiques/  
URL endpoint : —  
Nature registre : `propre` · tables déclarées : `sirene_etablissements` · couches (kind) : aucune

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | SIRENE géolocalisé — publication mensuelle INSEE | SIRENE géolocalisé 2026-11 (INSEE) |
| horizon de la donnée (`source_horizon_at`) | — | 2026-11-23 |
| dernière ingestion (`last_sync_at`) | 2026-10-18 20:02:18 | 2026-11-26 22:55:40 |
| mode de remplissage / cadence prévue chez nous | cron_mensuel / — (35 j) | cron_mensuel / — (35 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `sirene_etablissements.ingested_at` max = 2026-10-18 20:02:18.126111+04<br>`sirene_etablissements.millesime` max = SIRENE géolocalisé 2026-09 (INSEE)<br>`sirene_etablissements.date_creation` max = 2027-08-17<br>`sirene_etablissements.date_dernier_traitement` max = 2026-09-30 | `sirene_etablissements.millesime` max = SIRENE géolocalisé 2026-11 (INSEE)<br>`sirene_etablissements.ingested_at` max = 2026-11-26 22:55:40.402007+04<br>`sirene_etablissements.date_creation` max = 2027-08-17<br>`sirene_etablissements.date_dernier_traitement` max = 2026-10-31 |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : Sirene : Fichier géolocalisation établissements - novembre 2026  
Date/millésime publié : 2026-11-23 · Cadence du producteur : mensuelle (frequency monthly, « mis en ligne en fin de mois »)  
Preuve : https://www.data.gouv.fr/api/1/datasets/geolocalisation-des-etablissements-du-repertoire-sirene-pour-les-etudes-statistiques/  
Lu sur la page : Ressource « Sirene : Fichier géolocalisation établissements - novembre 2026 » (csv et parquet) last_modified 2026-11-23T06:43, frequency monthly, description « Il est mis en ligne en fin de mois », arrêt des livrables csv prévu 2e semestre 2027

**Mécanisme de mise à jour** : job du registre `ingest-sirene` (`src/labuse/jobs.py`) — prod : dernier succès 2026-11-07 04:05, dernier échec — (1 ok / 0 échecs dans `job_runs`) ; local : jamais exécuté (`job_runs` vide pour ce job) ; sentinelle `source_veille` (méthode `api`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 2026-11-23T06:43:21.764000+00:00 », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `ok`.

**Verdict fraîcheur — LOCAL : EN RETARD (1 mois : local sync 18/10/2026 (fichier octobre), INSEE novembre 2026 publié le 23/11)**  
**Verdict fraîcheur — PROD : À JOUR (SIRENE géolocalisé 2026-11 ; job ingest-sirene le 7)**  
**Écart local ↔ prod** : horizon : local « — » ≠ prod « 2026-11-23 »; last_sync : local « 2026-10-18 20:02:18.126111+04 » ≠ prod « 2026-11-26 22:55:40.402007+04 »; `sirene_etablissements` : 155505 lignes local / 160221 prod.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : `sirene_etablissements` : aucun INSERT/COPY trouvé dans `src/labuse` ni `scripts` (table remplie hors code, ou par ORM/`CREATE TABLE AS`).
URL/fichier appelé : —. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `sirene_etablissements` | 155505 | 160221 | géométrie `geom` (intersection avec parcels à la lecture) |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=86) : **non déclarée au registre labuse.couverture**
- `sirene_etablissements` (clé : commune) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 1831 | 1851 | | Bras-Panon | 2025 | 2051 |
  | Entre-Deux | 1143 | 1158 | | L'Étang-Salé | 3314 | 3365 |
  | Petite-Île | 2141 | 2175 | | La Plaine-des-Palmistes | 978 | 995 |
  | Le Port | 6511 | 6620 | | La Possession | 5348 | 5443 |
  | Saint-André | 8198 | 8325 | | Saint-Benoît | 5097 | 5174 |
  | Saint-Denis | 29849 | 30271 | | Saint-Joseph | 5295 | 5379 |
  | Saint-Leu | 7117 | 7192 | | Saint-Louis | 7411 | 7525 |
  | Saint-Paul | 25497 | 28298 | | Saint-Pierre | 17563 | 17856 |
  | Saint-Philippe | 819 | 823 | | Sainte-Marie | 6063 | 6168 |
  | Sainte-Rose | 958 | 974 | | Sainte-Suzanne | 3257 | 3308 |
  | Salazie | 1108 | 1118 | | Le Tampon | 12080 | 12219 |
  | Les Trois-Bassins | 1070 | 1094 | | Cilaos | 832 | 839 |


**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/api/app.py:390` (sirene_etablissements) ; `src/labuse/api/app.py:2327` (sirene_etablissements) ; `src/labuse/api/app.py:2362` (sirene_etablissements) … (+3) |
| fiche commune | NON | aucun lecteur trouvé |
| couches de la carte | NON | aucun lecteur trouvé |
| filtres | **OUI** | `src/labuse/filtres/sources.py:224` (sirene_etablissements) ; `src/labuse/filtres/sources.py:225` (sirene_etablissements) ; `src/labuse/filtres/echantillons/sirene_etablissements.json:2` (sirene_etablissements) … (+1) |
| outils (menu Outils) | NON | aucun lecteur trouvé |
| exports PDF/Excel | NON | aucun lecteur trouvé |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | **OUI** | `src/labuse/api/veille_promoteurs.py:315` (sirene_etablissements) ; `src/labuse/api/veille_promoteurs.py:317` (sirene_etablissements) |
| scoring | NON | aucun lecteur trouvé |
| moteur de faisabilité | NON | aucun lecteur trouvé |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 4 donnée(s) déclarée(s) sur ce réservoir — `n_concurrents_zone` (Concurrents (NAF)) → robinets outil ; `emplois_fourchette` (Emplois (fourchette)) → robinets outil ; `etablissements_parcelle_liste` (Établissements sur la parcelle) → robinets fiche ; `evenements_proprietaire_liste` (Événements propriétaire (BODACC)) → robinets fiche.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : fiche_parcelle 2, outil 3, filtre 1.

**Lue par** : 3 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « SIRENE établissements géolocalisés » / « SIRENE géolocalisé 2026-11 (INSEE) » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : OUI — fiche 21 (alias, canal live) et fiche 45 (DINUM, Sirene+RNE).

**C2. Doublon de branchement** : OUI — voir 21.

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `sirene_etablissements` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0** ; rattachement communal incohérent avec la géométrie (commune/geom) : local **98** / prod **101**.

## Verdict de la fiche

**À CORRIGER**

- [propreté] sirene_etablissements : 98 (local) / 101 (prod) ligne(s) dont la colonne commune ne correspond pas à la géométrie — fausse les comptages par commune si cette colonne est lue

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
