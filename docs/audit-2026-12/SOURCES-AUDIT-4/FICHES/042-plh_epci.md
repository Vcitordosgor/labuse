# Fiche 42 — PLH des 5 EPCI (extraction documentaire)

**Statut** `connecte` · **slug réservoir** `plh_epci` · **catégorie** logement · **producteur déclaré** EPCI 974 · DEAL Réunion (CDHH) · **accès** documentaire
URL documentation : https://www.reunion.developpement-durable.gouv.fr/IMG/pdf/20191205_rapport-cdhh-091219.pdf  
URL endpoint : —  
Nature registre : `propre` · tables déclarées : `plh_epci` · couches (kind) : aucune

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | — | PLH des 5 EPCI — périodes vérifiées le 26/11/2026 |
| horizon de la donnée (`source_horizon_at`) | — | — |
| dernière ingestion (`last_sync_at`) | 2026-07-08 01:59:52 | 2026-11-26 22:47:42 |
| mode de remplissage / cadence prévue chez nous | depot_manuel / — (365 j) | depot_manuel / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `plh_epci.importe_le` max = 2026-07-08 01:59:52.279584+04 | `plh_epci.importe_le` max = 2026-11-26 22:18:00.441969+04 |

**Producteur, vérifié en ligne le 2026-12-06** (NON VÉRIFIÉ) : NON VÉRIFIÉ  
Date/millésime publié : NON VÉRIFIÉ · Cadence du producteur : NON VÉRIFIÉ  
Preuve : https://www.reunion.gouv.fr/contenu/telechargement/41973/314361/file/Rapport%20CDHH%202024.pdf  
Lu sur la page : url_documentation (PDF rapport CDHH 2019) HTTP 403, site DEAL reunion.developpement-durable.gouv.fr HTTP 403 (accueil et page PLH), seul document ouvert = rapport CDHH La Réunion Mars 2024 (sommaire sans section PLH), aucune date d'approbation de PLH des 5 EPCI lue aujourd'hui

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `rappel`, actif=t) — prod : dernier passage —, vu « — », statut `—` ; local : dernier passage —, statut `—` ; rappel manuel tous les 365 j ; la sentinelle « rappel » ne sonde rien : elle rappelle un geste manuel à échéance ; dépôt manuel.
→ **AUCUN MÉCANISME automatique** : ni job d'ingestion, ni sonde amont (au mieux un rappel).

**Verdict fraîcheur — LOCAL : INVÉRIFIABLE (DEAL HTTP 403 ; extraction documentaire du 07/07/2026)**  
**Verdict fraîcheur — PROD : INVÉRIFIABLE (périodes vérifiées le 26/11/2026)**  
**Écart local ↔ prod** : millésime : local « — » ≠ prod « PLH des 5 EPCI — périodes vérifiées le 26/11/2026 »; last_sync : local « 2026-07-08 01:59:52.339407+04 » ≠ prod « 2026-11-26 22:47:42.062228+04 ».

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : `plh_epci` : aucun INSERT/COPY trouvé dans `src/labuse` ni `scripts` (table remplie hors code, ou par ORM/`CREATE TABLE AS`).
URL/fichier appelé : —. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `plh_epci` | 5 | 5 | aucune clé parcelle/commune directe (colonnes : epci, periode, statut, obj_logements_an, part_sociale_pct, detail, refs, importe_le) |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=42) : **non déclarée au registre labuse.couverture**
- `plh_epci` : (aucune colonne commune) — couverture par commune NON VÉRIFIABLE (pas de rattachement communal direct).

**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/api/app.py:3183` (plh_epci) |
| fiche commune | NON | aucun lecteur trouvé |
| couches de la carte | NON | aucun lecteur trouvé |
| filtres | NON | aucun lecteur trouvé |
| outils (menu Outils) | NON | aucun lecteur trouvé |
| exports PDF/Excel | NON | aucun lecteur trouvé |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | NON | aucun lecteur trouvé |
| moteur de faisabilité | NON | aucun lecteur trouvé |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 1 donnée(s) déclarée(s) sur ce réservoir — `plh_objectif_logements_an` (Objectif logements/an) → robinets fiche.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : fiche_commune 1, outil 1.

**Lue par** : 1 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « PLH des 5 EPCI (extraction documentaire) » / « PLH des 5 EPCI — périodes vérifiées le 26/11/2026 » (prod) — local : millésime vide.

## C. Doublons

**C1. Doublon de source** : aucune autre ligne `data_sources` avec le même producteur, la même URL ou le même jeu (vérifié sur les 130 lignes : URL endpoint/documentation, `alias_de`, nom du jeu).

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `plh_epci` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.

## Verdict de la fiche

**À CORRIGER**

- [propreté] millésime vide en local

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
