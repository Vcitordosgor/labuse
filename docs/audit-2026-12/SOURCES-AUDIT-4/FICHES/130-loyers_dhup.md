# Fiche 130 — Loyers DHUP — carte des loyers (annonces)

**Statut** `connecte` · **slug réservoir** `loyers_dhup` · **catégorie** marche · **producteur déclaré** DHUP / MTE (carte des loyers, data.gouv) · **accès** fichier embarqué
URL documentation : https://www.data.gouv.fr/datasets/carte-des-loyers-indicateurs-de-loyers-dannonce-par-commune-en-2024  
URL endpoint : —  
Note registre (`registre/tables.py`) : extrait embarqué versionné (data/carte_loyers_reunion_2025.json, loyers.py) — repli de l'OLL, aucun réservoir en base
Nature registre : `code` · tables déclarées : aucune · couches (kind) : aucune

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | carte des loyers 2025 (extrait 974 versionné, offline) | carte des loyers 2025 (extrait 974 versionné, offline) |
| horizon de la donnée (`source_horizon_at`) | — | — |
| dernière ingestion (`last_sync_at`) | — | — |
| mode de remplissage / cadence prévue chez nous | depot_manuel / — (365 j) | depot_manuel / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | aucune table datée | aucune table datée |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : Carte des loyers - indicateurs de loyers d'annonce par commune en 2025 (jeu distinct du 2024)  
Date/millésime publié : 2025-12-11 · Cadence du producteur : annuelle par millésime (metas data.gouv frequency=punctual, un jeu par année 2024 puis 2025)  
Preuve : https://www.data.gouv.fr/api/1/datasets/?q=carte%20des%20loyers%20indicateurs%20de%20loyers%20d%27annonce%202025  
Lu sur la page : Jeu 2025 created_at 2025-12-11 last_update 2025-12-11T14:58 (6 ressources du 11/12/2025), le jeu 2024 (last_update 2024-12-23) renvoie vers la version 2025 et dit que les versions successives ne sont pas comparables, aucune édition 2026 mentionnée

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `api`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 2025-12-11T14:58:19.899000+00:00 », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `ok` ; dépôt manuel.

**Verdict fraîcheur — LOCAL : À JOUR (carte des loyers 2025 = dernier jeu)**  
**Verdict fraîcheur — PROD : À JOUR**  
**Écart local ↔ prod** : aucun sur les colonnes `data_sources` comparées ni sur les comptes.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : aucune table ni couche déclarée (voir statut et note registre).
URL/fichier appelé : —. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| (aucune) | — | — | — |

**Couverture par commune (24)**

Aucune table ni couche à compter pour cette source (voir B2).

**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | NON | aucun lecteur trouvé |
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

Registre des données : 1 donnée(s) déclarée(s) sur ce réservoir — `loyer_median_eur_m2` (Loyer médian) → robinets fiche.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : fiche_commune 1, outil 1, filtre 1.

**Lue par** : 0 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « Loyers DHUP — carte des loyers (annonces) » / « carte des loyers 2025 (extrait 974 versionné, offline) » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : PARTIEL — même thème que 129 (loyers observés) : deux loyers au client.

**C2. Doublon de branchement** : OUI — voir 129.

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- aucune table ni couche propre à compter.

## Verdict de la fiche

**SAINE**

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
