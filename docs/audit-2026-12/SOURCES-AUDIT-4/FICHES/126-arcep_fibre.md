# Fiche 126 — Fibre Arcep — Ma connexion internet (immeuble)

**Statut** `connecte` · **slug réservoir** `arcep_fibre` · **catégorie** reseaux · **producteur déclaré** Arcep (Ma connexion internet) · **accès** téléchargement/CSV
URL documentation : https://www.data.gouv.fr/datasets/ma-connexion-internet  
URL endpoint : https://data.arcep.fr/fixe/maconnexioninternet/base_imb/last/departement/base_imb_974.csv.gz  
Nature registre : `propre` · tables déclarées : `arcep_immeubles` · couches (kind) : aucune

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | 2026_T1 — 330 051 immeubles 974 (découpage départemental) | 2026_T1 — 330 051 immeubles 974 (découpage départemental) |
| horizon de la donnée (`source_horizon_at`) | — | — |
| dernière ingestion (`last_sync_at`) | 2026-10-11 00:25:00 | 2026-10-11 00:25:00 |
| mode de remplissage / cadence prévue chez nous | job_sur_clic / — (100 j) | job_sur_clic / — (100 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `arcep_immeubles.millesime` max = 2026_T2<br>`arcep_immeubles.maj_at` max = 2026-10-11 00:24:24.189035+04 | `arcep_immeubles.millesime` max = 2026_T2<br>`arcep_immeubles.maj_at` max = 2026-10-11 00:24:24.189035+04 |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : Ma connexion internet 2026_T2 (données au 30/06/2026) : répertoire base_imb/last/ contient 2026_T2 et base_imb_974.csv.gz 14.82 Mo du 14 sept. 2026 16:03:11  
Date/millésime publié : 2026-09-14 · Cadence du producteur : trimestrielle (frequency « quarterly », temporal_coverage fin 2026-06-30)  
Preuve : https://data.arcep.fr/fixe/maconnexioninternet/base_imb/last/departement/ + https://www.data.gouv.fr/api/1/datasets/ma-connexion-internet/  
Lu sur la page : Listing Arcep : « base_imb_974.csv.gz 14.82 Mo 14 sept. 2026, 16:03:11 », sous-dossier 2026_T2 , data.gouv : frequency quarterly, last_update 2026-09-14, description « Les données les plus récentes sont celles du T2 2026 (30 juin 2026) » — le local est en 2026_T1 : un millésime de retard

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `api`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 2026-09-14T16:22:34+00:00 », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `ok` ; injection « sur clic » (classe B : geste admin à la demande), aucune relance planifiée.

**Verdict fraîcheur — LOCAL : EN RETARD (1 trimestre : base 2026_T1 ; l'Arcep a publié 2026_T2 le 14/09/2026, AVANT notre ingestion du 11/10/2026 (qui a repris T1))**  
**Verdict fraîcheur — PROD : EN RETARD (1 trimestre (idem))**  
**Écart local ↔ prod** : aucun sur les colonnes `data_sources` comparées ni sur les comptes.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : `arcep_immeubles` : aucun INSERT/COPY trouvé dans `src/labuse` ni `scripts` (table remplie hors code, ou par ORM/`CREATE TABLE AS`).
URL/fichier appelé : https://data.arcep.fr/fixe/maconnexioninternet/base_imb/last/departement/base_imb_974.csv.gz. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `arcep_immeubles` | 330310 | 330310 | géométrie `geom` (intersection avec parcels à la lecture) |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=126) : **non déclarée au registre labuse.couverture**
- `arcep_immeubles` (clé : commune) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 4921 | 4921 | | Bras-Panon | 4517 | 4517 |
  | Entre-Deux | 3380 | 3380 | | L'Étang-Salé | 6628 | 6628 |
  | Petite-Île | 6463 | 6463 | | La Plaine-des-Palmistes | 4057 | 4057 |
  | Le Port | 9017 | 9017 | | La Possession | 12239 | 12239 |
  | Saint-André | 20335 | 20335 | | Saint-Benoît | 16515 | 16515 |
  | Saint-Denis | 35883 | 35883 | | Saint-Joseph | 17667 | 17667 |
  | Saint-Leu | 15530 | 15530 | | Saint-Louis | 22159 | 22159 |
  | Saint-Paul | 42820 | 42820 | | Saint-Pierre | 37985 | 37985 |
  | Saint-Philippe | 2568 | 2568 | | Sainte-Marie | 12975 | 12975 |
  | Sainte-Rose | 2902 | 2902 | | Sainte-Suzanne | 8987 | 8987 |
  | Salazie | 3601 | 3601 | | Le Tampon | 32549 | 32549 |
  | Les Trois-Bassins | 3470 | 3470 | | Cilaos | 3142 | 3142 |


**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/api/app.py:8883` (arcep_immeubles) |
| fiche commune | NON | aucun lecteur trouvé |
| couches de la carte | NON | aucun lecteur trouvé |
| filtres | **OUI** | `src/labuse/filtres/sources.py:956` (arcep_immeubles) |
| outils (menu Outils) | NON | aucun lecteur trouvé |
| exports PDF/Excel | NON | aucun lecteur trouvé |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | NON | aucun lecteur trouvé |
| moteur de faisabilité | NON | aucun lecteur trouvé |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 1 donnée(s) déclarée(s) sur ce réservoir — `fibre_parcelle` (Fibre (raccordable FttH)) → robinets fiche.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : fiche_parcelle 1, fiche_commune 1, filtre 1.

**Lue par** : 2 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « Fibre Arcep — Ma connexion internet (immeuble) » / « 2026_T1 — 330 051 immeubles 974 (découpage départemental) » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : aucune autre ligne `data_sources` avec le même producteur, la même URL ou le même jeu (vérifié sur les 130 lignes : URL endpoint/documentation, `alias_de`, nom du jeu).

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `arcep_immeubles` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0** ; rattachement communal incohérent avec la géométrie (commune/geom) : local **145**.

## Verdict de la fiche

**À CORRIGER**

- [retard] éligibilité fibre servie au T1 2026 alors que le T2 était publié avant l'ingestion : la chaîne a repris l'ancien fichier
- [propreté] arcep_immeubles : 145 (local) / n.v. (prod) ligne(s) dont la colonne commune ne correspond pas à la géométrie — fausse les comptages par commune si cette colonne est lue

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
