# Fiche 96 — Cadastre d'époque (Etalab / PCI vecteur DGFiP)

**Statut** `interne` · **slug réservoir** `cadastre_epoque` · **catégorie** topographie · **producteur déclaré** Etalab / DGFiP via cadastre.data.gouv.fr · **accès** GeoJSON + EDIGEO (archives)
URL documentation : https://cadastre.data.gouv.fr/datasets/cadastre-etalab  
URL endpoint : https://cadastre.data.gouv.fr/data/etalab-cadastre/  
Nature registre : `propre` · tables déclarées : `cadastre_historique` · couches (kind) : aucune

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | archives 2017-02 (PCI) et 2017-07→2026-06 (Etalab) | archives 2017-02 (PCI) et 2017-07→2026-06 (Etalab) |
| horizon de la donnée (`source_horizon_at`) | — | — |
| dernière ingestion (`last_sync_at`) | — | — |
| mode de remplissage / cadence prévue chez nous | one_shot / — (365 j) | one_shot / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `cadastre_historique.millesime` max = 2026-06-01 | `cadastre_historique.millesime` max = 2026-06-01 |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : Cadastre Etalab millésime 2026-09-01 (dernier répertoire listé)  
Date/millésime publié : 2026-09-01 · Cadence du producteur : trimestrielle d'après l'espacement des répertoires listés (01/01, 01/04, 01/07, 01/10 puis 2025-09, 2025-12, 2026-03, 2026-06, 2026-09)  
Preuve : https://cadastre.data.gouv.fr/data/etalab-cadastre/  
Lu sur la page : Listing brut de 36 répertoires de 2017-07-06/ à 2026-09-01/, pas d'entrée latest/ — la base locale s'arrête à 2026-06, le millésime 2026-09-01 est publié

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `api`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 2026-11-24T23:38:04.787000+00:00 », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `ok` ; ingestion ONE-SHOT à la main (`labuse ingest-…`), aucune relance planifiée.

**Verdict fraîcheur — LOCAL : EN RETARD (1 millésime : archives → 2026-06 ; Etalab a publié 2026-09-01 (05/10/2026))**  
**Verdict fraîcheur — PROD : EN RETARD (1 millésime (idem))**  
Référentiel interne (Remonter le temps) : le retard ne touche que la frise historique.
**Écart local ↔ prod** : aucun sur les colonnes `data_sources` comparées ni sur les comptes.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : `cadastre_historique` écrite par `src/labuse/ingestion/cadastre_historique.py:120` (INSERT INTO), `src/labuse/ingestion/cadastre_historique.py:179` (INSERT INTO), `src/labuse/ingestion/cadastre_historique.py:238` (INSERT INTO).
URL/fichier appelé : https://cadastre.data.gouv.fr/data/etalab-cadastre/. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `cadastre_historique` | 6526 | 6526 | colonne `idu` (idu cadastral) |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=96) : **non déclarée au registre labuse.couverture**
- `cadastre_historique` (clé : idu) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 116 | 116 | | Bras-Panon | 70 | 70 |
  | Entre-Deux | 118 | 118 | | L'Étang-Salé | 200 | 200 |
  | Petite-Île | 194 | 194 | | La Plaine-des-Palmistes | 116 | 116 |
  | Le Port | 129 | 129 | | La Possession | 236 | 236 |
  | Saint-André | 342 | 342 | | Saint-Benoît | 245 | 245 |
  | Saint-Denis | 476 | 476 | | Saint-Joseph | 388 | 388 |
  | Saint-Leu | 377 | 377 | | Saint-Louis | 427 | 427 |
  | Saint-Paul | 722 | 722 | | Saint-Pierre | 906 | 906 |
  | Saint-Philippe | 40 | 40 | | Sainte-Marie | 252 | 252 |
  | Sainte-Rose | 48 | 48 | | Sainte-Suzanne | 166 | 166 |
  | Salazie | 41 | 41 | | Le Tampon | 751 | 751 |
  | Les Trois-Bassins | 130 | 130 | | Cilaos | 36 | 36 |


**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | NON | aucun lecteur trouvé |
| fiche commune | NON | aucun lecteur trouvé |
| couches de la carte | NON | aucun lecteur trouvé |
| filtres | NON | aucun lecteur trouvé |
| outils (menu Outils) | **OUI** (2 outil(s)) | api/moteurs.py (Assemblage / Communes) — `src/labuse/api/moteurs.py:790` ; Remonter le temps — `frontend/src/components/outils/TimeMachine.tsx:81` |
| exports PDF/Excel | NON | aucun lecteur trouvé |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | NON | aucun lecteur trouvé |
| moteur de faisabilité | NON | aucun lecteur trouvé |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 1 donnée(s) déclarée(s) sur ce réservoir — `historique_permis_liste` (Sur cette parcelle (permis)) → robinets fiche.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : outil 1.

**Lue par** : 1 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « Cadastre d'époque (Etalab / PCI vecteur DGFiP) » / « archives 2017-02 (PCI) et 2017-07→2026-06 (Etalab) » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : OUI — mêmes répertoires Etalab que la fiche 2 (cadastre.data.gouv.fr), millésimes archivés au lieu du « latest ».

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `cadastre_historique` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0** ; rattachement communal incohérent avec la géométrie (idu/geom) : local **0** / prod **0**.

## Verdict de la fiche

**SAINE**

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
