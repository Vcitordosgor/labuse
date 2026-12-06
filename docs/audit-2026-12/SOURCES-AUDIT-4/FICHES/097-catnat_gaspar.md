# Fiche 97 — CatNat (arrêtés GASPAR / Géorisques)

**Statut** `connecte` · **slug réservoir** `catnat_gaspar` · **catégorie** risques · **producteur déclaré** BRGM / Géorisques (GASPAR) · **accès** REST
URL documentation : https://www.georisques.gouv.fr/doc-api  
URL endpoint : https://www.georisques.gouv.fr/api/v1/gaspar/catnat  
Nature registre : `propre` · tables déclarées : `catnat_arretes` · couches (kind) : aucune

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | GASPAR — arrêtés CatNat 974 (paginés, 06/09/2026) | GASPAR — arrêtés CatNat 974 (paginés, 06/09/2026) |
| horizon de la donnée (`source_horizon_at`) | — | — |
| dernière ingestion (`last_sync_at`) | 2026-12-05 09:58:49 | — |
| mode de remplissage / cadence prévue chez nous | job_sur_clic / — (190 j) | job_sur_clic / — (190 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `catnat_arretes.date_arrete` max = 2026-04-02<br>`catnat_arretes.date_debut` max = 2025-02-26<br>`catnat_arretes.date_fin` max = 2025-03-01<br>`catnat_arretes.ingested_at` max = 2026-10-13 02:17:17.868219+04 | `catnat_arretes.date_arrete` max = 2026-04-03<br>`catnat_arretes.date_debut` max = 2025-02-27<br>`catnat_arretes.date_fin` max = 2025-03-02<br>`catnat_arretes.ingested_at` max = 2026-12-03 01:00:06.659796+04 |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : GASPAR CatNat — API Géorisques accessible aujourd'hui (sans champ de date de màj), export GASPAR data.gouv (BRGM) last_modified 2026-11-02, dernier arrêté 974 lu 17/06/2024 (97411 IOME2415880A)  
Date/millésime publié : 2026-11-02 · Cadence du producteur : quotidienne (frequency daily sur data.gouv, « mis à jour directement par les services instructeurs départementaux ou régionaux »)  
Preuve : https://www.data.gouv.fr/api/1/datasets/base-nationale-de-gestion-assistee-des-procedures-administratives-relatives-aux-risques-gaspar/  
Lu sur la page : /api/v1/gaspar/catnat?code_insee=97411 → 21 résultats (dernier arrêté 17/06/2024 Mouvement de Terrain, JO 28/06/2024), 97415 → 24 résultats (dernier 19/01/2024), aucun champ last update dans l'API. Jeu GASPAR data.gouv frequency daily, ressource GASPAR csv last_modified 2026-11-02T08:26. Pages www.georisques.gouv.fr (doc-api, base-gaspar, catnat) en ECONNRESET aujourd'hui

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `temoin`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 2:b228e1a0131a7dd5 », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `ok` ; injection « sur clic » (classe B : geste admin à la demande), aucune relance planifiée.

**Verdict fraîcheur — LOCAL : À JOUR (GASPAR quotidien ; last_sync 05/12/2026)**  
**Verdict fraîcheur — PROD : À JOUR (cadence prévue 190 j) — millésime « 06/09/2026 », last_sync vide : 3 mois derrière un flux quotidien**  
**Écart local ↔ prod** : last_sync : local « 2026-12-05 09:58:49.455429+04 » ≠ prod « — ».

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : `catnat_arretes` : aucun INSERT/COPY trouvé dans `src/labuse` ni `scripts` (table remplie hors code, ou par ORM/`CREATE TABLE AS`).
URL/fichier appelé : https://www.georisques.gouv.fr/api/v1/gaspar/catnat. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `catnat_arretes` | 426 | 426 | maille commune (`insee`), pas de rattachement parcelle |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=97) : **non déclarée au registre labuse.couverture**
- `catnat_arretes` (clé : commune) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 16 | 16 | | Bras-Panon | 17 | 17 |
  | Entre-Deux | 14 | 14 | | L'Étang-Salé | 21 | 21 |
  | Petite-Île | 19 | 19 | | La Plaine-des-Palmistes | 12 | 12 |
  | Le Port | 11 | 11 | | La Possession | 17 | 17 |
  | Saint-André | 17 | 17 | | Saint-Benoît | 17 | 17 |
  | Saint-Denis | 21 | 21 | | Saint-Joseph | 20 | 20 |
  | Saint-Leu | 21 | 21 | | Saint-Louis | 23 | 23 |
  | Saint-Paul | 24 | 24 | | Saint-Pierre | 20 | 20 |
  | Saint-Philippe | 21 | 21 | | Sainte-Marie | 22 | 22 |
  | Sainte-Rose | 10 | 10 | | Sainte-Suzanne | 19 | 19 |
  | Salazie | 19 | 19 | | Le Tampon | 18 | 18 |
  | Les Trois-Bassins | 11 | 11 | | Cilaos | 16 | 16 |


**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/api/fiche_blocs3.py:133` (catnat_arretes) ; `src/labuse/api/fiche_blocs3.py:137` (catnat_arretes) ; `src/labuse/api/fiche_blocs3.py:140` (catnat_arretes) |
| fiche commune | **OUI** | `src/labuse/api/fiche_commune.py:153` (catnat_arretes) ; `src/labuse/api/fiche_commune.py:160` (catnat_arretes) ; `src/labuse/api/fiche_commune.py:164` (catnat_arretes) … (+7) |
| couches de la carte | NON | aucun lecteur trouvé |
| filtres | **OUI** | `src/labuse/filtres/echantillon_communes.py:51` (catnat_arretes) ; `src/labuse/filtres/sources.py:400` (catnat_arretes) ; `src/labuse/filtres/sources.py:418` (catnat_arretes) … (+1) |
| outils (menu Outils) | NON | aucun lecteur trouvé |
| exports PDF/Excel | **OUI** | `src/labuse/exports/miroir.py:1222` (catnat_arretes) ; `src/labuse/exports/robinet_fiche.py:1278` (catnat_arretes) ; `src/labuse/exports/oracle_dossier.py:149` (catnat_arretes) |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | NON | aucun lecteur trouvé |
| moteur de faisabilité | NON | aucun lecteur trouvé |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 2 donnée(s) déclarée(s) sur ce réservoir — `catnat_n` (Arrêtés CatNat) → robinets fiche ; `catnat_arretes_liste` (Arrêtés CatNat (détail)) → robinets fiche.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : fiche_parcelle 1, fiche_commune 1, outil 1, filtre 1.

**Lue par** : 4 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « CatNat (arrêtés GASPAR / Géorisques) » / « GASPAR — arrêtés CatNat 974 (paginés, 06/09/2026) » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : PARTIEL — API Géorisques GASPAR (fiches 4, 114).

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `catnat_arretes` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.

## Verdict de la fiche

**SAINE**

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
