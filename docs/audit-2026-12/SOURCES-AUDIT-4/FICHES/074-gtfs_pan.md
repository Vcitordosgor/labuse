# Fiche 74 — Transport public — GTFS (PAN, 7 réseaux)

**Statut** `connecte` · **slug réservoir** `gtfs_pan` · **catégorie** acces · **producteur déclaré** AOM Réunion (Région, CINOR, TCO, CIVIS, CIREST, CASUD) via transport.data.gouv.fr · **accès** GTFS (zip)
URL documentation : https://transport.data.gouv.fr/datasets/region/04?format=GTFS  
URL endpoint : https://www.data.gouv.fr/api/1/datasets/horaire-du-reseau-citalis/  
Nature registre : `propre` · tables déclarées : `spatial_layers` · couches (kind) : `transport_arret`, `transport_ligne`, `pole_echange`

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | 7 jeux PAN, màj 2025-12-29 → 2026-10-10 | 7 fichiers GTFS du PAN — dernière édition le 17/11/2026 |
| horizon de la donnée (`source_horizon_at`) | 2026-12-31 | 2026-11-17 |
| dernière ingestion (`last_sync_at`) | 2026-10-11 00:30:57 | 2026-11-26 22:41:31 |
| mode de remplissage / cadence prévue chez nous | one_shot / — (365 j) | one_shot / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `spatial_layers kind=transport_arret` created_at min/max = 2026-10-11 / 2026-10-11<br>`spatial_layers kind=transport_ligne` created_at min/max = 2026-10-11 / 2026-10-11<br>`spatial_layers kind=pole_echange` created_at min/max = 2026-10-11 / 2026-10-11 | `spatial_layers kind=transport_arret` created_at min/max = 2026-11-26 / 2026-11-26<br>`spatial_layers kind=transport_ligne` created_at min/max = 2026-11-26 / 2026-11-26<br>`spatial_layers kind=pole_echange` created_at min/max = 2026-11-26 / 2026-11-26 |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : 7 jeux GTFS PAN : Car Jaune 18/11/2026 (valide 18/08/2026→02/08/2027), CarSud 30/11/2026 (01/12/2026→01/12/2027), Alternéo 25/08/2026 (→28/02/2027), Kar'Ouest 17/08/2026 (→31/12/2026), Citalis 16/07/2026 (15/07/2026→31/12/2026), Estival 27/01/2026 (01/01/2026→31/12/2026), Papang 29/12/2025 (01/12/2025→01/03/2028)  
Date/millésime publié : 2026-11-30 · Cadence du producteur : irrégulière par réseau (Citalis déclaré « semiannual » sur data.gouv, les autres à chaque changement d'offre)  
Preuve : https://transport.data.gouv.fr/datasets/region/04?format=GTFS (fiches /datasets/… de chaque réseau) et https://www.data.gouv.fr/api/1/datasets/horaire-du-reseau-citalis/  
Lu sur la page : Chaque fiche transport.data.gouv.fr affiche « Dernière modification du contenu » : Car Jaune 18/11/2026, CarSud 30/11/2026 (gtfs-carsud-24112026V2.zip), Alternéo 25/08/2026, Kar'Ouest 17/08/2026, Citalis 16/07/2026, Estival 27/01/2026, Papang 29/12/2025, data.gouv Citalis last_modified 2026-07-16 frequency semiannual, la fourchette locale 2025-12-29 → 2026-10-10 est donc dépassée par Car Jaune (18/11) et CarSud (30/11)

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `api`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 2026-07-16T06:45:16.443000+00:00 », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `ok` ; ingestion ONE-SHOT à la main (`labuse ingest-…`), aucune relance planifiée.

**Verdict fraîcheur — LOCAL : EN RETARD (3 réseaux : local màj → 10/10/2026 ; PAN : Car Jaune 18/11, CarSud 30/11/2026)**  
**Verdict fraîcheur — PROD : EN RETARD (2 jeux : prod à la dernière édition 17/11/2026 ; Car Jaune republié 18/11, CarSud 30/11/2026)**  
**Écart local ↔ prod** : millésime : local « 7 jeux PAN, màj 2025-12-29 → 2026-10-10 » ≠ prod « 7 fichiers GTFS du PAN — dernière édition le 17/11/2026 »; horizon : local « 2026-12-31 » ≠ prod « 2026-11-17 »; last_sync : local « 2026-10-11 00:30:57.923795+04 » ≠ prod « 2026-11-26 22:41:31.695845+04 »; kind `transport_arret` : 9954 lignes local / 9952 prod.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : couche `transport_arret` → `src/labuse/ingestion/layers_ingest.py` KIND_SOURCE (source déclarée « Transport public — GTFS (PAN, 7 réseaux) »); couche `transport_ligne` → `src/labuse/ingestion/layers_ingest.py` KIND_SOURCE (source déclarée « Transport public — GTFS (PAN, 7 réseaux) »); couche `pole_echange` → `src/labuse/ingestion/layers_ingest.py` KIND_SOURCE (source déclarée « OSM — transport (pôles d'échange & téléphérique) »).
URL/fichier appelé : https://www.data.gouv.fr/api/1/datasets/horaire-du-reseau-citalis/. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `spatial_layers kind=transport_arret` | 9954 | 9952 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=74 |
| `spatial_layers kind=transport_ligne` | 300 | 300 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=74 |
| `spatial_layers kind=pole_echange` | 61 | 61 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=74,75 |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=74) : **ile**
- `kind:pole_echange` (clé : géométrie ∩ contour communal) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 1 | 1 | | Bras-Panon **0** | 0 | 0 |
  | Entre-Deux | 1 | 1 | | L'Étang-Salé **0** | 0 | 0 |
  | Petite-Île **0** | 0 | 0 | | La Plaine-des-Palmistes **0** | 0 | 0 |
  | Le Port | 5 | 5 | | La Possession | 3 | 3 |
  | Saint-André | 2 | 2 | | Saint-Benoît | 4 | 4 |
  | Saint-Denis | 14 | 14 | | Saint-Joseph | 2 | 2 |
  | Saint-Leu | 1 | 1 | | Saint-Louis | 5 | 5 |
  | Saint-Paul | 3 | 3 | | Saint-Pierre | 8 | 8 |
  | Saint-Philippe | 1 | 1 | | Sainte-Marie | 1 | 1 |
  | Sainte-Rose **0** | 0 | 0 | | Sainte-Suzanne | 1 | 1 |
  | Salazie | 1 | 1 | | Le Tampon | 8 | 8 |
  | Les Trois-Bassins **0** | 0 | 0 | | Cilaos **0** | 0 | 0 |
  Communes à 0 (7) : Bras-Panon, L'Étang-Salé, Petite-Île, La Plaine-des-Palmistes, Sainte-Rose, Les Trois-Bassins, Cilaos — aucune attente par commune déclarée pour cette couche dans FAMILLES : pour information, pas un défaut retenu.

- `kind:transport_arret` (clé : géométrie ∩ contour communal) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 212 | 212 | | Bras-Panon | 85 | 85 |
  | Entre-Deux | 153 | 152 | | L'Étang-Salé | 339 | 339 |
  | Petite-Île | 332 | 332 | | La Plaine-des-Palmistes | 86 | 86 |
  | Le Port | 166 | 166 | | La Possession | 256 | 256 |
  | Saint-André | 381 | 381 | | Saint-Benoît | 395 | 395 |
  | Saint-Denis | 985 | 985 | | Saint-Joseph | 795 | 794 |
  | Saint-Leu | 652 | 652 | | Saint-Louis | 670 | 670 |
  | Saint-Paul | 1090 | 1090 | | Saint-Pierre | 791 | 791 |
  | Saint-Philippe | 123 | 123 | | Sainte-Marie | 422 | 422 |
  | Sainte-Rose | 108 | 108 | | Sainte-Suzanne | 281 | 281 |
  | Salazie | 200 | 200 | | Le Tampon | 1054 | 1054 |
  | Les Trois-Bassins | 199 | 199 | | Cilaos | 178 | 178 |

- `kind:transport_ligne` (clé : géométrie ∩ contour communal) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 12 | 12 | | Bras-Panon | 5 | 5 |
  | Entre-Deux | 5 | 5 | | L'Étang-Salé | 16 | 16 |
  | Petite-Île | 14 | 14 | | La Plaine-des-Palmistes | 3 | 3 |
  | Le Port | 22 | 22 | | La Possession | 20 | 20 |
  | Saint-André | 22 | 22 | | Saint-Benoît | 19 | 19 |
  | Saint-Denis | 53 | 53 | | Saint-Joseph | 19 | 19 |
  | Saint-Leu | 24 | 24 | | Saint-Louis | 29 | 29 |
  | Saint-Paul | 53 | 53 | | Saint-Pierre | 43 | 43 |
  | Saint-Philippe | 3 | 3 | | Sainte-Marie | 27 | 27 |
  | Sainte-Rose | 3 | 3 | | Sainte-Suzanne | 22 | 22 |
  | Salazie | 5 | 5 | | Le Tampon | 32 | 32 |
  | Les Trois-Bassins | 18 | 18 | | Cilaos | 4 | 4 |


**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/api/app.py:6705` (transport_arret) ; `src/labuse/api/app.py:6919` (transport_arret) ; `src/labuse/api/app.py:8974` (transport_arret) … (+8) |
| fiche commune | NON | aucun lecteur trouvé |
| couches de la carte | **OUI** | `src/labuse/api/couches_tuyau.py:72` (pole_echange) |
| filtres | **OUI** | `src/labuse/filtres/sources.py:350` (transport_arret) ; `src/labuse/filtres/sources.py:350` (transport_ligne) ; `src/labuse/filtres/sources.py:337` (pole_echange) |
| outils (menu Outils) | NON | aucun lecteur trouvé |
| exports PDF/Excel | **OUI** | `src/labuse/exports/robinet_fiche.py:1256` (transport_ligne) |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | NON | aucun lecteur trouvé |
| moteur de faisabilité | NON | aucun lecteur trouvé |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 4 donnée(s) déclarée(s) sur ce réservoir — `distance_arret_m` (Transport public — au plus proche) → robinets fiche ; `tcsp_stationnement_allege` (Stationnement allégé (TCSP, L151-36)) → robinets fiche ; `transport_couche` (Transport public (couche)) → robinets couche ; `ligne_bus_contact` (Ligne de bus au contact) → robinets fiche.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : fiche_parcelle 2, fiche_commune 1, outil 1, filtre 1, couche_carte 2.

**Lue par** : 4 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « Transport public — GTFS (PAN, 7 réseaux) » / « 7 fichiers GTFS du PAN — dernière édition le 17/11/2026 » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : aucune autre ligne `data_sources` avec le même producteur, la même URL ou le même jeu (vérifié sur les 130 lignes : URL endpoint/documentation, `alias_de`, nom du jeu).

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `spatial_layers kind=transport_arret` — identiques (géométrie+subtype+name+attrs) : local **0** / prod **0** ; même géométrie+subtype (attrs différents) : local 187 / prod 187 ; commune renseignée ≠ géométrie : local **0** / prod **0** ; commune NULL : local 9954 / prod 9952 ; data_source_id NULL : local 0 / prod 0.
- `spatial_layers kind=transport_ligne` — identiques (géométrie+subtype+name+attrs) : local **0** / prod **0** ; même géométrie+subtype (attrs différents) : local 0 / prod 0 ; commune renseignée ≠ géométrie : local **0** / prod **0** ; commune NULL : local 300 / prod 300 ; data_source_id NULL : local 0 / prod 0.
- `spatial_layers kind=pole_echange` — identiques (géométrie+subtype+name+attrs) : local **0** / prod **0** ; même géométrie+subtype (attrs différents) : local 0 / prod 0 ; commune renseignée ≠ géométrie : local **0** / prod **0** ; commune NULL : local 61 / prod 61 ; data_source_id NULL : local 0 / prod 0.

## Verdict de la fiche

**SAINE**

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
