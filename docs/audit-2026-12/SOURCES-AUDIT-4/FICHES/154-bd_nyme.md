# Fiche 154 — BD NYME — lieux-dits (IGN)

**Statut** `connecte` · **slug réservoir** `bd_nyme` · **catégorie** topographie · **producteur déclaré** IGN / Géoplateforme · **accès** WFS/GeoJSON
URL documentation : https://geoservices.ign.fr/bdtopo  
URL endpoint : https://data.geopf.fr/wfs/ows  
Nature registre : `propre` · tables déclarées : `lieux_dits` · couches (kind) : aucune

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | BD TOPO® V3 (IGN) — toponymes / lieux-dits | IGN BD TOPO V3 D974 — 1 795 toponymes, WFS du 26/11/2026 |
| horizon de la donnée (`source_horizon_at`) | — | — |
| dernière ingestion (`last_sync_at`) | 2026-09-26 02:09:36 | 2026-11-26 22:26:13 |
| mode de remplissage / cadence prévue chez nous | one_shot / — (365 j) | one_shot / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | — | — |
| date réelle des données (max des colonnes date des tables alimentées) | aucune table datée | aucune table datée |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : BD TOPO® édition Septembre 2026 (« BD TOPO® Différentiel entre les éditions de Juin 2026 et Septembre 2026 ») - jeu data.gouv IGN bd-topo-r last_update 2026-11-12 - thème « lieux nommés » / ressource « BD TOPO® - Dénominations géographiques » - BD NYME non citée  
Date/millésime publié : 2026-09 (édition Septembre 2026, last_update data.gouv 2026-11-12) · Cadence du producteur : trimestrielle (frequency quarterly, « entre deux éditions trimestrielles successives ») + édition hebdomadaire BD TOPO® Express depuis mai 2025  
Preuve : https://www.data.gouv.fr/api/1/datasets/bd-topo-r/  
Lu sur la page : API data.gouv IGN : last_modified 2026-11-12, frequency quarterly, provenance « BD TOPO® édition Septembre 2026 » - geoservices.ign.fr/bdtopo redirige vers cartes.gouv.fr/rechercher-une-donnee/dataset/IGNF_BD-TOPO (contenu JS non lisible) - aucune mention de « BD NYME » sur la fiche

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `api`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 2026-11-12T00:00:00+00:00 », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `ok` ; ingestion ONE-SHOT à la main (`labuse ingest-…`), aucune relance planifiée.

**Verdict fraîcheur — LOCAL : EN RETARD (1 édition : WFS lu le 26/09/2026 = édition BD TOPO juin 2026 ; édition septembre 2026 publiée le 05/10/2026 (prod l'a, 26/11))**  
**Verdict fraîcheur — PROD : À JOUR (1 795 toponymes, WFS du 26/11/2026)**  
**Écart local ↔ prod** : millésime : local « BD TOPO® V3 (IGN) — toponymes / lieux-dits » ≠ prod « IGN BD TOPO V3 D974 — 1 795 toponymes, WFS du 26/11/2026 »; last_sync : local « 2026-09-26 02:09:36.705595+04 » ≠ prod « 2026-11-26 22:26:13.179916+04 »; `lieux_dits` : 1762 lignes local / 1795 prod.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : `lieux_dits` : aucun INSERT/COPY trouvé dans `src/labuse` ni `scripts` (table remplie hors code, ou par ORM/`CREATE TABLE AS`).
URL/fichier appelé : https://data.geopf.fr/wfs/ows. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `lieux_dits` | 1762 | 1795 | géométrie `geom` (intersection avec parcels à la lecture) |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=154) : **non déclarée au registre labuse.couverture**
- `lieux_dits` (clé : commune) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 28 | 28 | | Bras-Panon | 51 | 53 |
  | Entre-Deux | 45 | 45 | | L'Étang-Salé | 58 | 58 |
  | Petite-Île | 32 | 32 | | La Plaine-des-Palmistes | 30 | 30 |
  | Le Port | 11 | 11 | | La Possession | 89 | 89 |
  | Saint-André | 99 | 101 | | Saint-Benoît | 108 | 113 |
  | Saint-Denis | 123 | 143 | | Saint-Joseph | 94 | 94 |
  | Saint-Leu | 63 | 63 | | Saint-Louis | 91 | 91 |
  | Saint-Paul | 233 | 233 | | Saint-Pierre | 97 | 97 |
  | Saint-Philippe | 46 | 46 | | Sainte-Marie | 145 | 148 |
  | Sainte-Rose | 45 | 46 | | Sainte-Suzanne | 64 | 64 |
  | Salazie | 63 | 63 | | Le Tampon | 75 | 75 |
  | Les Trois-Bassins | 23 | 23 | | Cilaos | 49 | 49 |


**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/api/app.py:1962` (lieux_dits) ; `src/labuse/api/app.py:1965` (lieux_dits) |
| fiche commune | NON | aucun lecteur trouvé |
| couches de la carte | NON | aucun lecteur trouvé |
| filtres | **OUI** | `src/labuse/api/recherche.py:302` (lieux_dits) ; `src/labuse/api/recherche.py:305` (lieux_dits) ; `src/labuse/api/recherche.py:318` (lieux_dits) … (+1) |
| outils (menu Outils) | NON | aucun lecteur trouvé |
| exports PDF/Excel | NON | aucun lecteur trouvé |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | NON | aucun lecteur trouvé |
| moteur de faisabilité | NON | aucun lecteur trouvé |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 1 donnée(s) déclarée(s) sur ce réservoir — `secteur_lieu_dit` (Secteur (lieu-dit)) → robinets fiche.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : fiche_parcelle 1.

**Lue par** : 2 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « BD NYME — lieux-dits (IGN) » / « IGN BD TOPO V3 D974 — 1 795 toponymes, WFS du 26/11/2026 » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : OUI — thème de la BD TOPO (fiche 17), même édition.

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `lieux_dits` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0** ; rattachement communal incohérent avec la géométrie (commune/geom) : local **1** / prod **1**.

## Verdict de la fiche

**À CORRIGER**

- [propreté] lieux_dits : 1 (local) / 1 (prod) ligne(s) dont la colonne commune ne correspond pas à la géométrie — fausse les comptages par commune si cette colonne est lue

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
