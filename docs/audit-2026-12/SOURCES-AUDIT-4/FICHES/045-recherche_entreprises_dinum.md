# Fiche 45 — Recherche d'entreprises (DINUM)

**Statut** `connecte` · **slug réservoir** `recherche_entreprises_dinum` · **catégorie** economie · **producteur déclaré** DINUM (api.gouv.fr) · **accès** REST
URL documentation : https://recherche-entreprises.api.gouv.fr/docs/  
URL endpoint : https://recherche-entreprises.api.gouv.fr/search  
Nature registre : `propre` · tables déclarées : `owner_denom_lookup`, `owner_enrichment` · couches (kind) : aucune

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | Sirene INSEE / RNE INPI (api.gouv.fr) — courant | DINUM · sociétés du portefeuille vérifiées le 26/11/2026 |
| horizon de la donnée (`source_horizon_at`) | — | — |
| dernière ingestion (`last_sync_at`) | — | 2026-11-26 23:16:56 |
| mode de remplissage / cadence prévue chez nous | en_direct / — (— j) | en_direct / — (— j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `owner_denom_lookup.fetched_at` max = 2026-07-10 16:22:50.161855+04<br>`owner_enrichment.fetched_at` max = 2026-11-30 17:59:14.013961+04 | `owner_denom_lookup.fetched_at` max = 2026-07-10 16:22:50.161855+04<br>`owner_enrichment.fetched_at` max = 2026-11-26 23:16:45.528151+04 |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : API en production, exemple entreprise date_mise_a_jour 2026-12-05T09:21:43 (RNE 2026-09-23, INSEE 2025-12-06)  
Date/millésime publié : 2026-12-05 · Cadence du producteur : continue, cadence non chiffrée (fiche data.gouv : Base Sirene mise à jour il y a 4 jours)  
Preuve : https://recherche-entreprises.api.gouv.fr/search?q=EDF&per_page=1  
Lu sur la page : Endpoint /search répond (1260 résultats) avec date_mise_a_jour 2026-12-05T09:21:43, date_mise_a_jour_insee 2025-12-06, date_mise_a_jour_rne 2026-09-23, fiche data.gouv dataservices/672cf684c3488a0c533f7094 cite INSEE et INPI comme partenaires sans fréquence, /docs/ = ReDoc sans texte lisible

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `temoin`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 417 », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `nouvelle_version` ; lecture en direct de l'API à la requête (pas de stock).

**Verdict fraîcheur — LOCAL : À JOUR (API en direct)**  
**Verdict fraîcheur — PROD : À JOUR**  
RETRAIT DIFFÉRÉ noté dans technical_notes (sort avec q_v15) : la source est encore `connecte`.
**Écart local ↔ prod** : millésime : local « Sirene INSEE / RNE INPI (api.gouv.fr) — courant » ≠ prod « DINUM · sociétés du portefeuille vérifiées le 26/11/2026 »; last_sync : local « — » ≠ prod « 2026-11-26 23:16:56.726891+04 »; `owner_enrichment` : 10540 lignes local / 10281 prod.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : `owner_denom_lookup` écrite par `src/labuse/ingestion/score_v_fetch.py:111` (INSERT INTO); `owner_enrichment` écrite par `src/labuse/ingestion/score_v_fetch.py:61` (INSERT INTO).
URL/fichier appelé : https://recherche-entreprises.api.gouv.fr/search. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `owner_denom_lookup` | 2650 | 2650 | `siren` → parcelle_personne_morale (propriétaire) |
| `owner_enrichment` | 10540 | 10281 | `siren` → parcelle_personne_morale (propriétaire) |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=45) : **non déclarée au registre labuse.couverture**
- `owner_denom_lookup` : (aucune colonne commune) — couverture par commune NON VÉRIFIABLE (pas de rattachement communal direct).
- `owner_enrichment` : (aucune colonne commune) — couverture par commune NON VÉRIFIABLE (pas de rattachement communal direct).

**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/api/app.py:7330` (owner_enrichment) ; `src/labuse/api/app.py:7428` (owner_enrichment) |
| fiche commune | NON | aucun lecteur trouvé |
| couches de la carte | NON | aucun lecteur trouvé |
| filtres | NON | aucun lecteur trouvé |
| outils (menu Outils) | **OUI** (1 outil(s)) | Courrier propriétaire — `src/labuse/courrier_adressage.py:97` |
| exports PDF/Excel | NON | aucun lecteur trouvé |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | **OUI** | `src/labuse/scoring/score_v.py:90` (owner_denom_lookup) ; `src/labuse/scoring/score_v.py:98` (owner_enrichment) |
| moteur de faisabilité | NON | aucun lecteur trouvé |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 1 donnée(s) déclarée(s) sur ce réservoir — `evenements_proprietaire_liste` (Événements propriétaire (BODACC)) → robinets fiche.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : outil 1.

**Lue par** : 3 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « Recherche d'entreprises (DINUM) » / « DINUM · sociétés du portefeuille vérifiées le 26/11/2026 » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : PARTIEL — DINUM agrège Sirene (21/86) et RNE (31) : recouvre deux autres sources du catalogue.

**C2. Doublon de branchement** : OUI — voir 21.

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `owner_denom_lookup` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.
- `owner_enrichment` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.

## Verdict de la fiche

**SAINE**

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
