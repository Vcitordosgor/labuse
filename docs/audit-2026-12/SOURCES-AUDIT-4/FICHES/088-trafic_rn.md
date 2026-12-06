# Fiche 88 — Trafic RN (Région Réunion — SIR)

**Statut** `connecte` · **slug réservoir** `trafic_rn` · **catégorie** economie · **producteur déclaré** Région Réunion (Système d'Information Routier) · **accès** ODS (open data)
URL documentation : https://data.regionreunion.com/explore/dataset/trafic-mja-rn-lareunion/  
URL endpoint : —  
Nature registre : `propre` · tables déclarées : `trafic_rn` · couches (kind) : aucune

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | Trafic RN Région — comptages (millésime porté par tronçon) | Trafic RN Région — comptages 1992–2023 (octobre 2025) |
| horizon de la donnée (`source_horizon_at`) | — | — |
| dernière ingestion (`last_sync_at`) | 2026-08-29 02:06:53 | 2026-11-26 22:35:34 |
| mode de remplissage / cadence prévue chez nous | one_shot / — (365 j) | one_shot / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `trafic_rn.annee` max = 2023 | `trafic_rn.annee` max = 2023 |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : Trafic MJA RN La Réunion — « Dernière mise à jour : octobre 2025 »  
Date/millésime publié : 2025-10-21 · Cadence du producteur : annuelle (update_frequency ANNUAL)  
Preuve : https://data.regionreunion.com/api/explore/v2.1/catalog/datasets/trafic-mja-rn-lareunion  
Lu sur la page : metas modified 2025-10-21T11:48, data_processed 2025-10-21T11:43, 1429 enregistrements, description « Dernière mise à jour : octobre 2025 », update_frequency ANNUAL, champ annee (Annee TMJA) par tronçon

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `api`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 2025-10-21T11:48:43.397000+00:00 », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `ok` ; ingestion ONE-SHOT à la main (`labuse ingest-…`), aucune relance planifiée.

**Verdict fraîcheur — LOCAL : À JOUR (dernière màj Région octobre 2025, ingérée 29/08/2026 ?? → voir note)**  
**Verdict fraîcheur — PROD : À JOUR (comptages 1992–2023, octobre 2025)**  
Le millésime local « porté par tronçon » et le last_sync 29/08/2026 sont postérieurs à la publication du 21/10/2025 : à jour. 24 lignes strictement identiques en LOCAL seulement (0 en prod) : rechargement local partiel.
**Écart local ↔ prod** : last_sync : local « 2026-08-29 02:06:53.905385+04 » ≠ prod « 2026-11-26 22:35:34.227292+04 »; `trafic_rn` : 692 lignes local / 1429 prod.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : `trafic_rn` : aucun INSERT/COPY trouvé dans `src/labuse` ni `scripts` (table remplie hors code, ou par ORM/`CREATE TABLE AS`).
URL/fichier appelé : —. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `trafic_rn` | 692 | 1429 | géométrie `geom` (intersection avec parcels à la lecture) |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=88) : **non déclarée au registre labuse.couverture**
- `trafic_rn` : (aucune colonne commune) — couverture par commune NON VÉRIFIABLE (pas de rattachement communal direct).

**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/api/fiche_blocs3.py:99` (trafic_rn) ; `src/labuse/api/fiche_blocs3.py:101` (trafic_rn) ; `src/labuse/api/fiche_blocs3.py:108` (trafic_rn) … (+4) |
| fiche commune | NON | aucun lecteur trouvé |
| couches de la carte | NON | aucun lecteur trouvé |
| filtres | **OUI** | `src/labuse/filtres/sources.py:452` (trafic_rn) ; `src/labuse/filtres/echantillons/trafic_rn.json:2` (trafic_rn) ; `src/labuse/filtres/echantillons/trafic_rn.json:4` (trafic_rn) |
| outils (menu Outils) | NON | aucun lecteur trouvé |
| exports PDF/Excel | NON | aucun lecteur trouvé |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | NON | aucun lecteur trouvé |
| moteur de faisabilité | NON | aucun lecteur trouvé |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 1 donnée(s) déclarée(s) sur ce réservoir — `trafic_mja` (Trafic (MJA)) → robinets outil.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : fiche_parcelle 1, outil 1, filtre 1.

**Lue par** : 2 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « Trafic RN (Région Réunion — SIR) » / « Trafic RN Région — comptages 1992–2023 (octobre 2025) » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : aucune autre ligne `data_sources` avec le même producteur, la même URL ou le même jeu (vérifié sur les 130 lignes : URL endpoint/documentation, `alias_de`, nom du jeu).

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `trafic_rn` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **24** / prod **39**.

## Verdict de la fiche

**À CORRIGER**

- [propreté] trafic_rn : 24 ligne(s) strictement identique(s) en local / 39 en prod — effet client : tronçons comptés deux fois dans les moyennes de trafic locales (local seulement)

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
