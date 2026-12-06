# Fiche 147 — BAN PLUS — lien adresse ↔ bâtiment (IGN)

**Statut** `connecte` · **slug réservoir** `ban_plus` · **catégorie** cadastre · **producteur déclaré** IGN (Géoplateforme — BAN PLUS) · **accès** WFS/GeoJSON
URL documentation : https://www.data.gouv.fr/datasets/ban-plus  
URL endpoint : https://data.geopf.fr/wfs/ows (BAN-PLUS:lien_adresse_bati)  
Nature registre : `propre` · tables déclarées : `ban_plus_liens` · couches (kind) : aucune

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | BAN PLUS — édition non datée du service IGN | BAN PLUS IGN D974 — 15/09/2026, publié le 02/11/2026 |
| horizon de la donnée (`source_horizon_at`) | — | — |
| dernière ingestion (`last_sync_at`) | 2026-12-05 11:29:00 | 2026-11-26 22:50:56 |
| mode de remplissage / cadence prévue chez nous | cron_mensuel / — (30 j) | cron_mensuel / — (30 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `ban_plus_liens.ingere_le` max = 2026-12-05 11:29:00.279348+04 | `ban_plus_liens.ingere_le` max = 2026-11-26 22:50:56.691681+04 |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : BAN PLUS - jeu data.gouv last_update 2026-11-09, couverture temporelle 2022-12-15 → 2026-09-15, ressource WFS BAN-PLUS:lien_adresse_bati last_modified 2026-05-13  
Date/millésime publié : 2026-11-09 · Cadence du producteur : trimestrielle (frequency quarterly, « BAN PLUS est calculé chaque trimestre » et « diffusé peu après chaque édition BDTOPO »)  
Preuve : https://www.data.gouv.fr/api/1/datasets/ban-plus/  
Lu sur la page : API data.gouv : last_update 2026-11-09, frequency quarterly, temporal_coverage end 2026-09-15 - la page HTML dit « Dernière mise à jour 9 novembre 2026 » et « BAN PLUS est calculé chaque trimestre »

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `api`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 2026-11-09T00:00:00+00:00 », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `ok` ; déclaré `cron_mensuel` MAIS aucun job du registre ne le porte.
mode `cron_mensuel` DÉCLARÉ, aucun job du registre ne le porte.

**Verdict fraîcheur — LOCAL : INVÉRIFIABLE — « édition non datée », sync 05/12/2026**  
**Verdict fraîcheur — PROD : À JOUR (BAN PLUS 15/09/2026, publié 02/11/2026 = dernière édition)**  
**Écart local ↔ prod** : millésime : local « BAN PLUS — édition non datée du service IGN » ≠ prod « BAN PLUS IGN D974 — 15/09/2026, publié le 02/11/2026 »; last_sync : local « 2026-12-05 11:29:00.279348+04 » ≠ prod « 2026-11-26 22:50:56.691681+04 »; `ban_plus_liens` : 745464 lignes local / 737864 prod.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : `ban_plus_liens` : aucun INSERT/COPY trouvé dans `src/labuse` ni `scripts` (table remplie hors code, ou par ORM/`CREATE TABLE AS`).
URL/fichier appelé : https://data.geopf.fr/wfs/ows (BAN-PLUS:lien_adresse_bati). Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `ban_plus_liens` | 745464 | 737864 | colonne `idu` (idu cadastral) |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=147) : **non déclarée au registre labuse.couverture**
- `ban_plus_liens` (clé : idu) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 9279 | 9267 | | Bras-Panon | 11073 | 11035 |
  | Entre-Deux | 5748 | 5724 | | L'Étang-Salé | 12809 | 12782 |
  | Petite-Île | 13212 | 12582 | | La Plaine-des-Palmistes | 8139 | 8130 |
  | Le Port | 20259 | 19667 | | La Possession | 24638 | 24006 |
  | Saint-André | 53525 | 53100 | | Saint-Benoît | 31760 | 28892 |
  | Saint-Denis | 84674 | 83992 | | Saint-Joseph | 35668 | 35564 |
  | Saint-Leu | 36972 | 36882 | | Saint-Louis | 47635 | 47522 |
  | Saint-Paul | 100922 | 100829 | | Saint-Pierre | 80083 | 79891 |
  | Saint-Philippe | 6844 | 6823 | | Sainte-Marie | 28487 | 28321 |
  | Sainte-Rose | 6861 | 6854 | | Sainte-Suzanne | 23259 | 22951 |
  | Salazie | 9269 | 9250 | | Le Tampon | 77078 | 77001 |
  | Les Trois-Bassins | 11150 | 10696 | | Cilaos | 6120 | 6103 |


**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/bati.py:389` (ban_plus_liens) ; `src/labuse/bati.py:393` (ban_plus_liens) |
| fiche commune | NON | aucun lecteur trouvé |
| couches de la carte | NON | aucun lecteur trouvé |
| filtres | **OUI** | `src/labuse/filtres/sources.py:915` (ban_plus_liens) |
| outils (menu Outils) | NON | aucun lecteur trouvé |
| exports PDF/Excel | NON | aucun lecteur trouvé |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | NON | aucun lecteur trouvé |
| moteur de faisabilité | NON | aucun lecteur trouvé |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 1 donnée(s) déclarée(s) sur ce réservoir — `ban_plus_adresses_bati` (Adresses liées au bâti (BAN PLUS)) → robinets fiche.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : fiche_parcelle 2, outil 1, filtre 1, export 3.

**Lue par** : 2 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « BAN PLUS — lien adresse ↔ bâtiment (IGN) » / « BAN PLUS IGN D974 — 15/09/2026, publié le 02/11/2026 » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : PARTIEL — dérivé BD TOPO (17) × BAN (18).

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `ban_plus_liens` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.

## Verdict de la fiche

**À CORRIGER**

- [propreté] cron_mensuel déclaré sans job ; édition non enregistrée en local

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
