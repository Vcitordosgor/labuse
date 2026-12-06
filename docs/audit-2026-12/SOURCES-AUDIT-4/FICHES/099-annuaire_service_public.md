# Fiche 99 — Annuaire de l'administration (service-public.fr / DILA)

**Statut** `connecte` · **slug réservoir** `annuaire_service_public` · **catégorie** acces · **producteur déclaré** DILA (service-public.fr) · **accès** API/JSON
URL documentation : https://api-lannuaire.service-public.fr/  
URL endpoint : https://api-lannuaire.service-public.fr/api/explore/v2.1/catalog/datasets/api-lannuaire-administration/records  
Nature registre : `propre` · tables déclarées : `mairies`, `annuaire_services` · couches (kind) : aucune

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | annuaire service-public.fr — 24 mairies (OUTILS K2) | annuaire service-public.fr — 24 mairies (OUTILS K2) |
| horizon de la donnée (`source_horizon_at`) | — | — |
| dernière ingestion (`last_sync_at`) | — | — |
| mode de remplissage / cadence prévue chez nous | cron_mensuel / — (35 j) | cron_mensuel / — (35 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `mairies.date_import` max = 2026-08-27 23:41:32.312422+04<br>`annuaire_services.date_import` max = 2026-09-14 22:41:39.651828+04 | `mairies.date_import` max = 2026-08-27 23:41:32.312422+04<br>`annuaire_services.date_import` max = 2026-12-05 01:00:06.189024+04 |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : Annuaire de l'administration (DILA) — data_processed 2026-12-06T03:37, metas modified 2023-12-11  
Date/millésime publié : 2026-12-06 · Cadence du producteur : non publiée (update_frequency null, portail sans mention de fréquence) — data_processed daté du jour  
Preuve : https://api-lannuaire.service-public.fr/api/explore/v2.1/catalog/datasets/api-lannuaire-administration  
Lu sur la page : metas data_processed 2026-12-06T03:37:33, metadata_processed 2026-12-06T03:37:33, modified 2023-12-11T09:14, 93792 enregistrements, description/publisher/update_frequency null, page d'accueil api-lannuaire.service-public.fr « API Annuaire de l'administration et des services publics » sans fréquence ni date de données

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `temoin`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 93792 », statut `nouvelle_version` (la donnée amont a changé (empreinte de requête témoin) depuis le dernier passage) ; local : dernier passage 2026-10-21 00:07, statut `nouvelle_version` ; déclaré `cron_mensuel` MAIS aucun job du registre ne le porte.
mode `cron_mensuel` DÉCLARÉ, aucun job du registre ne le porte.

**Verdict fraîcheur — LOCAL : INVÉRIFIABLE (annuaire régénéré chaque nuit chez DILA ; last_sync vide)**  
**Verdict fraîcheur — PROD : INVÉRIFIABLE — sentinelle `nouvelle_version` non suivie d'ingestion**  
**Écart local ↔ prod** : `annuaire_services` : 436 lignes local / 438 prod.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : `mairies` écrite par `src/labuse/ingestion/mairies.py:120` (INSERT INTO); `annuaire_services` écrite par `src/labuse/ingestion/annuaire_services.py:148` (INSERT INTO).
URL/fichier appelé : https://api-lannuaire.service-public.fr/api/explore/v2.1/catalog/datasets/api-lannuaire-administration/records. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `mairies` | 24 | 24 | maille commune (`insee`), pas de rattachement parcelle |
| `annuaire_services` | 436 | 438 | maille commune (`insee`), pas de rattachement parcelle |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=99) : **non déclarée au registre labuse.couverture**
- `annuaire_services` (clé : commune) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 5 | 6 | | Bras-Panon | 8 | 8 |
  | Entre-Deux | 6 | 6 | | L'Étang-Salé | 6 | 5 |
  | Petite-Île | 6 | 6 | | La Plaine-des-Palmistes | 6 | 7 |
  | Le Port | 21 | 20 | | La Possession | 11 | 12 |
  | Saint-André | 15 | 16 | | Saint-Benoît | 21 | 21 |
  | Saint-Denis | 148 | 150 | | Saint-Joseph | 14 | 14 |
  | Saint-Leu | 13 | 12 | | Saint-Louis | 13 | 12 |
  | Saint-Paul | 42 | 41 | | Saint-Pierre | 40 | 40 |
  | Saint-Philippe | 5 | 5 | | Sainte-Marie | 10 | 10 |
  | Sainte-Rose | 5 | 5 | | Sainte-Suzanne | 7 | 8 |
  | Salazie | 7 | 7 | | Le Tampon | 15 | 15 |
  | Les Trois-Bassins | 6 | 6 | | Cilaos | 6 | 6 |

- `mairies` (clé : commune) — lignes par commune, local / prod :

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
| fiche parcelle | **OUI** | `src/labuse/api/app.py:3215` (mairies) |
| fiche commune | NON | aucun lecteur trouvé |
| couches de la carte | NON | aucun lecteur trouvé |
| filtres | NON | aucun lecteur trouvé |
| outils (menu Outils) | **OUI** (1 outil(s)) | api/modules.py (outils serveur) — `src/labuse/api/modules.py:3509` |
| exports PDF/Excel | NON | aucun lecteur trouvé |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | NON | aucun lecteur trouvé |
| moteur de faisabilité | NON | aucun lecteur trouvé |
| dashboard admin | **OUI** | `src/labuse/api/ops.py:209` (mairies) ; `src/labuse/api/ops.py:218` (mairies) ; `src/labuse/api/ops.py:221` (mairies) … (+9) |

Registre des données : 1 donnée(s) déclarée(s) sur ce réservoir — `mairie_coordonnees` (Mairie & service urbanisme (coordonnées)) → robinets fiche.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : fiche_commune 1.

**Lue par** : 3 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « Annuaire de l'administration (service-public.fr / DILA) » / « annuaire service-public.fr — 24 mairies (OUTILS K2) » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : aucune autre ligne `data_sources` avec le même producteur, la même URL ou le même jeu (vérifié sur les 130 lignes : URL endpoint/documentation, `alias_de`, nom du jeu).

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `mairies` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.
- `annuaire_services` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.

## Verdict de la fiche

**À CORRIGER**

- [propreté] cron_mensuel déclaré sans job ; sentinelle nouvelle_version sans relance

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
