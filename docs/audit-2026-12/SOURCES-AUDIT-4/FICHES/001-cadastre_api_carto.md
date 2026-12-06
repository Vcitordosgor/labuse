# Fiche 1 — Cadastre (API Carto PCI)

**Statut** `connecte` · **slug réservoir** `cadastre_api_carto` · **catégorie** cadastre · **producteur déclaré** IGN / API Carto · **accès** REST/GeoJSON
URL documentation : https://apicarto.ign.fr/api/doc/cadastre  
URL endpoint : https://apicarto.ign.fr/api/cadastre/parcelle  
Nature registre : `propre` · tables déclarées : `parcels` · couches (kind) : `limites_parcelles`

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | PCI Parcellaire Express (DGFiP) — « latest » ingérée | PCI Parcellaire Express (DGFiP) — « latest » ingérée |
| horizon de la donnée (`source_horizon_at`) | — | — |
| dernière ingestion (`last_sync_at`) | 2026-10-11 00:52:53 | 2026-10-11 00:52:53 |
| mode de remplissage / cadence prévue chez nous | one_shot / — (365 j) | one_shot / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `parcels.created_at` max = 2026-10-11 00:52:24.552351+04<br>`parcels.updated_at` max = 2026-10-15 11:57:03.353681+04<br>`parcels.cadastre_disparue_le` max = 2026-09-01<br>`spatial_layers kind=limites_parcelles` created_at min/max =  /  | `parcels.created_at` max = 2026-10-13 03:30:15.520516+04<br>`parcels.updated_at` max = 2026-10-13 03:30:15.520516+04<br>`parcels.cadastre_disparue_le` max = 2026-09-01<br>`spatial_layers kind=limites_parcelles` created_at min/max =  /  |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : API Carto Cadastre v2.10.6 (source PCI = Parcellaire Express par défaut), millésime servi par l'API non publié, édition Parcellaire Express D974 téléchargeable la plus récente = 2026-06-01  
Date/millésime publié : 2026-06-01 (édition Parcellaire Express D974, pas une date publiée du flux API) · Cadence du producteur : semestrielle (doc API Carto), quarterly (fiche data.gouv Parcellaire Express)  
Preuve : https://apicarto.ign.fr/api/doc/cadastre.yml + https://data.geopf.fr/telechargement/resource/PARCELLAIRE-EXPRESS?zone=D974 + https://www.data.gouv.fr/api/1/datasets/parcellaire-express-pci/  
Lu sur la page : Doc API Carto : « fortement conseillé d'utiliser le produit Parcellaire Express qui bénéficie d'une mise à jour semestrielle », aucun millésime indiqué , flux téléchargement IGN : une seule entrée PARCELLAIRE-EXPRESS_1-1__SHP_RGR92UTM40S_D974_2026-06-01 (fiche updated 2026-08-07) , data.gouv last_modified 2026-09-09 frequency quarterly

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `api`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 2026-09-09T00:00:00+00:00 », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `ok` ; ingestion ONE-SHOT à la main (`labuse ingest-…`), aucune relance planifiée.

**Verdict fraîcheur — LOCAL : INVÉRIFIABLE — millésime « latest » non enregistré ; l'ingestion du 11/10/2026 est postérieure à la publication du millésime PCI 09/2026 (05/10/2026), donc vraisemblablement à jour**  
**Verdict fraîcheur — PROD : INVÉRIFIABLE — idem (même ingestion 11/10/2026)**  
L'API Carto n'est qu'un lookup unitaire ; le stock `parcels` vient du bulk Etalab (fiche 2). Le producteur ne publie pas le millésime servi par l'API.
**Écart local ↔ prod** : aucun sur les colonnes `data_sources` comparées ni sur les comptes.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : `parcels` écrite par `src/labuse/ingestion/cadastre_ingest.py:36` (INSERT INTO), `src/labuse/ingestion/demo_saint_paul.py:136` (INSERT INTO).
URL/fichier appelé : https://apicarto.ign.fr/api/cadastre/parcelle. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `parcels` | 434582 | 434582 | colonne `idu` (idu cadastral) |
| `spatial_layers kind=limites_parcelles` | 0 | 0 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=∅ |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=1) : **non déclarée au registre labuse.couverture**
- `kind:limites_parcelles` (clé : colonne commune (jointure géométrique non aboutie en 120 s)) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons **0** | 0 | 0 | | Bras-Panon **0** | 0 | 0 |
  | Entre-Deux **0** | 0 | 0 | | L'Étang-Salé **0** | 0 | 0 |
  | Petite-Île **0** | 0 | 0 | | La Plaine-des-Palmistes **0** | 0 | 0 |
  | Le Port **0** | 0 | 0 | | La Possession **0** | 0 | 0 |
  | Saint-André **0** | 0 | 0 | | Saint-Benoît **0** | 0 | 0 |
  | Saint-Denis **0** | 0 | 0 | | Saint-Joseph **0** | 0 | 0 |
  | Saint-Leu **0** | 0 | 0 | | Saint-Louis **0** | 0 | 0 |
  | Saint-Paul **0** | 0 | 0 | | Saint-Pierre **0** | 0 | 0 |
  | Saint-Philippe **0** | 0 | 0 | | Sainte-Marie **0** | 0 | 0 |
  | Sainte-Rose **0** | 0 | 0 | | Sainte-Suzanne **0** | 0 | 0 |
  | Salazie **0** | 0 | 0 | | Le Tampon **0** | 0 | 0 |
  | Les Trois-Bassins **0** | 0 | 0 | | Cilaos **0** | 0 | 0 |
  Communes à 0 (24) : Les Avirons, Bras-Panon, Entre-Deux, L'Étang-Salé, Petite-Île, La Plaine-des-Palmistes, Le Port, La Possession, Saint-André, Saint-Benoît, Saint-Denis, Saint-Joseph, Saint-Leu, Saint-Louis, Saint-Paul, Saint-Pierre, Saint-Philippe, Sainte-Marie, Sainte-Rose, Sainte-Suzanne, Salazie, Le Tampon, Les Trois-Bassins, Cilaos — aucune attente par commune déclarée pour cette couche dans FAMILLES : pour information, pas un défaut retenu.

- `parcels` (clé : commune) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 8655 | 8655 | | Bras-Panon | 6066 | 6066 |
  | Entre-Deux | 6361 | 6361 | | L'Étang-Salé | 9167 | 9167 |
  | Petite-Île | 13246 | 13246 | | La Plaine-des-Palmistes | 6475 | 6475 |
  | Le Port | 10277 | 10277 | | La Possession | 13450 | 13450 |
  | Saint-André | 22759 | 22759 | | Saint-Benoît | 21804 | 21804 |
  | Saint-Denis | 38557 | 38557 | | Saint-Joseph | 29081 | 29081 |
  | Saint-Leu | 23114 | 23114 | | Saint-Louis | 29342 | 29342 |
  | Saint-Paul | 51597 | 51597 | | Saint-Pierre | 42654 | 42654 |
  | Saint-Philippe | 4180 | 4180 | | Sainte-Marie | 16832 | 16832 |
  | Sainte-Rose | 6302 | 6302 | | Sainte-Suzanne | 12677 | 12677 |
  | Salazie | 7063 | 7063 | | Le Tampon | 42974 | 42974 |
  | Les Trois-Bassins | 5358 | 5358 | | Cilaos | 6591 | 6591 |


**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/bati.py:124` (parcels) ; `src/labuse/bati.py:149` (parcels) ; `src/labuse/bati.py:167` (parcels) … (+190) |
| fiche commune | **OUI** | `src/labuse/marche_dvf_commune.py:153` (parcels) ; `src/labuse/marche_dvf_commune.py:157` (parcels) ; `src/labuse/communes.py:67` (parcels) … (+27) |
| couches de la carte | **OUI** | `src/labuse/couche_intersection.py:52` (parcels) ; `src/labuse/couche_intersection.py:138` (parcels) ; `src/labuse/couche_intersection.py:188` (parcels) … (+98) |
| filtres | **OUI** | `src/labuse/filtres/echantillon.py:14` (parcels) ; `src/labuse/filtres/sources.py:118` (parcels) ; `src/labuse/filtres/sources.py:805` (parcels) … (+7) |
| outils (menu Outils) | **OUI** (19 outil(s)) | Courrier propriétaire — `src/labuse/courrier_adressage.py:125` ; Assemblage — `src/labuse/assemblage.py:34` ; Gabarit réglementaire — `src/labuse/gabarit/scene.py:374` ; ZFANG/FRR (fiche) — `src/labuse/territoire_fiscal.py:97` ; Projets — `src/labuse/api/projets.py:175` ; api/moteurs.py (Assemblage / Communes) — `src/labuse/api/moteurs.py:95` ; rarete.py — `src/labuse/api/rarete.py:37` ; CRM / carnet — `src/labuse/api/carnet.py:71` |
| exports PDF/Excel | **OUI** | `src/labuse/exports/builder.py:285` (parcels) ; `src/labuse/exports/builder.py:289` (parcels) ; `src/labuse/exports/builder.py:330` (parcels) … (+66) |
| Copilote | **OUI** | `src/labuse/copilote_v2/answering.py:1419` (parcels) ; `src/labuse/copilote_v2/answering.py:1430` (parcels) ; `src/labuse/copilote_v2/missions_lourdes.py:66` (parcels) … (+11) |
| Radar / Veille | **OUI** | `src/labuse/alertes.py:263` (parcels) ; `src/labuse/alertes.py:277` (parcels) ; `src/labuse/alertes.py:345` (parcels) … (+32) |
| scoring | **OUI** | `src/labuse/cascade/layers/fiche_couches4.py:35` (parcels) ; `src/labuse/cascade/layers/phase1.py:712` (parcels) ; `src/labuse/cascade/layers/phase1.py:1124` (parcels) … (+102) |
| moteur de faisabilité | **OUI** | `src/labuse/plu/largeur_voie.py:65` (parcels) ; `src/labuse/implantation/service.py:70` (parcels) ; `src/labuse/implantation/service.py:1227` (parcels) … (+88) |
| dashboard admin | **OUI** | `src/labuse/api/accueil.py:75` (parcels) ; `src/labuse/api/accueil.py:87` (parcels) ; `src/labuse/api/accueil.py:97` (parcels) … (+4) |

Registre des données : 24 donnée(s) déclarée(s) sur ce réservoir — `classe_residuel` (Densifier l'existant) → robinets couche ; `surface_parcelle_m2` (Surface) → robinets copilote, outil ; `gabarit_implantation_m2` (Zone d'implantation réglementaire) → robinets outil ; `gabarit_zone_libere_m2` (Zone d'implantation, terrain libéré) → robinets outil ; `gabarit_bati_deduit_m2` (Bâti existant déduit) → robinets outil ; `gabarit_emprise_plafond_m2` (Plafond d'emprise) → robinets outil ; `gabarit_plan_2d` (Gabarit — plan 2D (zone d'implantation)) → robinets outil ; `charge_fonciere_eur` (Charge foncière) → robinets fiche, outil, pdf ; `prix_terrain_secteur_eur_m2` (Terrain nu · section cadastrale) → robinets fiche, pdf ; `divisible_classe` (Division (candidate)) → robinets fiche ; `n_parcelles_commune` (N parcelles) → robinets fiche ; `part_zone_U_pct` (Zonage — U) → robinets fiche … (+12).
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : fiche_parcelle 4, fiche_commune 3, outil 20, couche_carte 3, export 6, copilote 5, dashboard 1.

**Lue par** : 11 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « Cadastre (API Carto PCI) » / « PCI Parcellaire Express (DGFiP) — « latest » ingérée » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : OUI — même donnée PCI que la fiche 2 (`alias_de`=1, canal bulk Etalab) et que la fiche 96 (archives PCI/Etalab, référentiel interne) : 3 lignes catalogue pour le parcellaire DGFiP.

**C2. Doublon de branchement** : OUI — parcelle servie par le stock `parcels` (Etalab, fiche 2) ET par lookups API Carto en direct : si l'API sert un PCI plus récent que le stock, géométrie/numéro peuvent diverger entre la carte (stock) et la vérification unitaire.

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `parcels` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **NON VÉRIFIÉ (délai 120 s ou type)** / prod **NON VÉRIFIÉ (délai 120 s ou type)**.
- `spatial_layers kind=limites_parcelles` — identiques (géométrie+subtype+name+attrs) : local **0** / prod **0** ; même géométrie+subtype (attrs différents) : local 0 / prod 0 ; commune renseignée ≠ géométrie : local **0** / prod **0** ; commune NULL : local 0 / prod 0 ; data_source_id NULL : local 0 / prod 0.

## Verdict de la fiche

**À CORRIGER**

- [propreté] millésime réellement ingéré non enregistré (« latest ») : impossible de prouver quel PCI est servi sans recompter contre l'amont

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
