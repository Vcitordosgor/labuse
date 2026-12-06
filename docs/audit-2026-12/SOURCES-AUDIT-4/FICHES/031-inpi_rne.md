# Fiche 31 — INPI RNE (dirigeants)

**Statut** `connecte` · **slug réservoir** `inpi_rne` · **catégorie** economie · **producteur déclaré** INPI (Registre National des Entreprises) · **accès** REST
URL documentation : https://www.inpi.fr/ressources/propriete-intellectuelle/acces-aux-api-et-ftp  
URL endpoint : https://registre-national-entreprises.inpi.fr/api/companies/{siren}  
Nature registre : `propre` · tables déclarées : `pm_dirigeants`, `pm_dirigeant_gigogne` · couches (kind) : aucune

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | Registre continu — date de mise à jour par entreprise | RNE · sociétés foncières vérifiées le 26/11/2026 |
| horizon de la donnée (`source_horizon_at`) | — | 2026-11-26 |
| dernière ingestion (`last_sync_at`) | 2026-12-05 10:07:26 | 2026-12-06 05:03:37 |
| mode de remplissage / cadence prévue chez nous | sans_millesime / — (— j) | sans_millesime / — (— j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `pm_dirigeants.date_prise_fonction` max = 2023-12-01<br>`pm_dirigeants.ingested_at` max = 2026-12-05 10:07:26.704558+04<br>`pm_dirigeant_gigogne.ingested_at` max = 2026-07-06 13:46:56.129184+04 | `pm_dirigeants.date_prise_fonction` max = 2023-12-01<br>`pm_dirigeants.ingested_at` max = 2026-11-26 23:18:33.553172+04<br>`pm_dirigeant_gigogne.ingested_at` max = 2026-07-06 13:46:56.129184+04 |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : Registre continu sans millésime - données entreprises « mises à jour quotidiennement »  
Date/millésime publié : continu (page publiée le 07 avril 2025) · Cadence du producteur : quotidienne pour les entreprises (hebdomadaire marques/brevets, bimensuelle dessins et modèles)  
Preuve : https://www.inpi.fr/ressources/formalites-dentreprises/acces-lapi-formalite-rne  
Lu sur la page : « mises à jour quotidiennement pour les entreprises, hebdomadairement pour les marques et les brevets, toutes les deux semaines pour les dessins et modèles », « Publié le 07 avril 2025 », formats Notice JSON/xml - endpoint API non interrogé (authentification requise)

**Mécanisme de mise à jour** : job du registre `ingest-inpi-rne` (`src/labuse/jobs.py`) — prod : dernier succès 2026-12-06 05:03, dernier échec — (2 ok / 0 échecs dans `job_runs`) ; local : jamais exécuté (`job_runs` vide pour ce job) ; sentinelle `source_veille` (méthode `rappel`, actif=t) — prod : dernier passage —, vu « — », statut `—` ; local : dernier passage —, statut `—` ; rappel manuel tous les 40 j ; la sentinelle « rappel » ne sonde rien : elle rappelle un geste manuel à échéance.

**Verdict fraîcheur — LOCAL : À JOUR (registre continu ; last_sync 05/12/2026)**  
**Verdict fraîcheur — PROD : À JOUR (last_sync 06/12/2026, job ingest-inpi-rne)**  
**Écart local ↔ prod** : millésime : local « Registre continu — date de mise à jour par entreprise » ≠ prod « RNE · sociétés foncières vérifiées le 26/11/2026 »; horizon : local « — » ≠ prod « 2026-11-26 »; last_sync : local « 2026-12-05 10:07:26.704558+04 » ≠ prod « 2026-12-06 05:03:37.867094+04 »; `pm_dirigeants` : 27041 lignes local / 29385 prod.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : `pm_dirigeants` écrite par `src/labuse/ingestion/inpi_rne.py:100` (INSERT INTO); `pm_dirigeant_gigogne` écrite par `src/labuse/ingestion/inpi_rne.py:209` (INSERT INTO).
URL/fichier appelé : https://registre-national-entreprises.inpi.fr/api/companies/{siren}. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `pm_dirigeants` | 27041 | 29385 | `siren` → parcelle_personne_morale (propriétaire) |
| `pm_dirigeant_gigogne` | 2124 | 2124 | `siren` → parcelle_personne_morale (propriétaire) |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=31) : **non déclarée au registre labuse.couverture**
- `pm_dirigeant_gigogne` : (aucune colonne commune) — couverture par commune NON VÉRIFIABLE (pas de rattachement communal direct).
- `pm_dirigeants` : (aucune colonne commune) — couverture par commune NON VÉRIFIABLE (pas de rattachement communal direct).

**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/api/app.py:7238` (pm_dirigeants) ; `src/labuse/api/app.py:7258` (pm_dirigeants) |
| fiche commune | NON | aucun lecteur trouvé |
| couches de la carte | NON | aucun lecteur trouvé |
| filtres | **OUI** | `src/labuse/filtres/sources.py:252` (pm_dirigeants) ; `src/labuse/filtres/sources.py:254` (pm_dirigeants) ; `src/labuse/filtres/echantillons/inpi_rne.json:4` (pm_dirigeants) |
| outils (menu Outils) | **OUI** (1 outil(s)) | api/modules.py (outils serveur) — `src/labuse/api/modules.py:452` |
| exports PDF/Excel | NON | aucun lecteur trouvé |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | **OUI** | `src/labuse/api/veille_promoteurs.py:454` (pm_dirigeants) ; `src/labuse/api/veille_promoteurs.py:464` (pm_dirigeants) |
| scoring | NON | aucun lecteur trouvé |
| moteur de faisabilité | NON | aucun lecteur trouvé |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 2 donnée(s) déclarée(s) sur ce réservoir — `n_successions_veille` (Successions à venir) → robinets outil ; `dirigeant_pm_signal` (Dirigeant de la société (INPI RNE)) → robinets outil.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : outil 4, filtre 1.

**Lue par** : 4 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « INPI RNE (dirigeants) » / « RNE · sociétés foncières vérifiées le 26/11/2026 » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : PARTIEL — le RNE est aussi servi via DINUM (fiche 45).

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `pm_dirigeants` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.
- `pm_dirigeant_gigogne` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.

## Verdict de la fiche

**SAINE**

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
