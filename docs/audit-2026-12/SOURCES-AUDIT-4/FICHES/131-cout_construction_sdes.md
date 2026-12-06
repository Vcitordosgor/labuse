# Fiche 131 — Coût de construction (EPTB SDES + choix LABUSE)

**Statut** `connecte` · **slug réservoir** `cout_construction_sdes` · **catégorie** fiscalite · **producteur déclaré** SDES (EPTB) · choix LABUSE (promotion) · **accès** import
URL documentation : https://dreal.statistiques.developpement-durable.gouv.fr/eptb/2024/la_reunion/index.html  
URL endpoint : —  
Nature registre : `propre` · tables déclarées : `cout_construction_ref` · couches (kind) : aucune

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | EPTB 2024 (contexte) ; choix promotion 2300-2800 €/m² SDP | EPTB 2024 (contexte) ; choix promotion 2300-2800 €/m² SDP |
| horizon de la donnée (`source_horizon_at`) | — | — |
| dernière ingestion (`last_sync_at`) | — | — |
| mode de remplissage / cadence prévue chez nous | sans_millesime / — (— j) | sans_millesime / — (— j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `cout_construction_ref.millesime` max = choix 2026 — inchangé depuis M-Q<br>`cout_construction_ref.maj_at` max = 2026-09-14 23:06:24.487481+04 | `cout_construction_ref.millesime` max = choix 2026 — inchangé depuis M-Q<br>`cout_construction_ref.maj_at` max = 2026-09-14 23:06:24.487481+04 |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : EPTB 2024 La Réunion (publication SDES Janvier 2026, fichier EPTB_2024 daté 2026-01-21)  
Date/millésime publié : 2026-01 · Cadence du producteur : annuelle (SDES : « Les résultats de l'enquête EPTB sont publiés annuellement par le SDES », provisoire T4 N+1, définitif T4 N+2)  
Preuve : https://dreal.statistiques.developpement-durable.gouv.fr/eptb/2024/la_reunion/index.html  
Lu sur la page : Page « Les prix du terrain et du bâti pour les maisons individuelles de La Réunion en 2024 » datée Janvier 2026 (prix moyen terrain 117 100 €), la page /eptb/2025/la_reunion/ répond 404, page SDES nationale publiée le 26/11/2025 cite le questionnaire EPTB 2025

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `rappel`, actif=t) — prod : dernier passage —, vu « — », statut `—` ; local : dernier passage —, statut `—` ; rappel manuel tous les 365 j ; la sentinelle « rappel » ne sonde rien : elle rappelle un geste manuel à échéance ; sans millésime par nature.
→ **AUCUN MÉCANISME automatique** : ni job d'ingestion, ni sonde amont (au mieux un rappel).

**Verdict fraîcheur — LOCAL : À JOUR (EPTB 2024 publié janvier 2026 = dernier)**  
**Verdict fraîcheur — PROD : À JOUR**  
**Écart local ↔ prod** : aucun sur les colonnes `data_sources` comparées ni sur les comptes.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : `cout_construction_ref` écrite par `src/labuse/ingestion/cout_construction.py:81` (INSERT INTO).
URL/fichier appelé : —. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `cout_construction_ref` | 3 | 3 | aucune clé parcelle/commune directe (colonnes : id, segment, cout_bas_eur_m2, cout_haut_eur_m2, unite, source, millesime, servi) |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=131) : **non déclarée au registre labuse.couverture**
- `cout_construction_ref` : (aucune colonne commune) — couverture par commune NON VÉRIFIABLE (pas de rattachement communal direct).

**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | NON | aucun lecteur trouvé |
| fiche commune | NON | aucun lecteur trouvé |
| couches de la carte | NON | aucun lecteur trouvé |
| filtres | **OUI** | `src/labuse/filtres/sources.py:1008` (cout_construction_ref) |
| outils (menu Outils) | NON | aucun lecteur trouvé |
| exports PDF/Excel | **OUI** | `src/labuse/bilan/reperes.py:518` (cout_construction_ref) |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | NON | aucun lecteur trouvé |
| moteur de faisabilité | **OUI** | `src/labuse/faisabilite/engine.py:38` (cout_construction_ref) ; `src/labuse/faisabilite/engine.py:44` (cout_construction_ref) ; `src/labuse/faisabilite/engine.py:153` (cout_construction_ref) |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 1 donnée(s) déclarée(s) sur ce réservoir — `cout_construction_ref_eur_m2` (Coût de construction (référence)) → robinets outil.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : filtre 1.

**Lue par** : 3 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « Coût de construction (EPTB SDES + choix LABUSE) » / « EPTB 2024 (contexte) ; choix promotion 2300-2800 €/m² SDP » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : aucune autre ligne `data_sources` avec le même producteur, la même URL ou le même jeu (vérifié sur les 130 lignes : URL endpoint/documentation, `alias_de`, nom du jeu).

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `cout_construction_ref` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.

## Verdict de la fiche

**SAINE**

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
