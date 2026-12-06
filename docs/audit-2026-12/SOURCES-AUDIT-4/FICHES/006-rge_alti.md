# Fiche 6 — RGE ALTI (altimétrie)

**Statut** `connecte` · **slug réservoir** `rge_alti` · **catégorie** topographie · **producteur déclaré** IGN / Géoplateforme · **accès** REST
URL documentation : https://geoservices.ign.fr/services-geoplateforme-altimetrie  
URL endpoint : https://data.geopf.fr/altimetrie/1.0/calcul/alti/rest/elevation.json  
Nature registre : `propre` · tables déclarées : `rgealti_pente_5m`, `rgealti_mnt_5m`, `spatial_layers` · couches (kind) : `pente`, `altitude`

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | RGE ALTI® (IGN) — édition non enregistrée | RGE ALTI® (IGN) — édition non enregistrée |
| horizon de la donnée (`source_horizon_at`) | — | — |
| dernière ingestion (`last_sync_at`) | — | — |
| mode de remplissage / cadence prévue chez nous | one_shot / — (365 j) | one_shot / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `spatial_layers kind=pente` created_at min/max = 2026-06-28 / 2026-06-29<br>`spatial_layers kind=altitude` created_at min/max =  /  | `spatial_layers kind=pente` created_at min/max = 2026-06-28 / 2026-06-29<br>`spatial_layers kind=altitude` created_at min/max =  /  |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : RGE ALTI 2.0 1 m La Réunion : RGEALTI_2-0_1M_TIF_RGR92UTM40S-REUN89_D974_2023-09-05 (fiche updated 2026-09-28), jeu national data.gouv last_modified 2026-10-01, service de calcul altimétrique sans version affichée  
Date/millésime publié : 2023-09-05 (édition D974) · Cadence du producteur : irrégulière (frequency irregular sur data.gouv)  
Preuve : https://data.geopf.fr/telechargement/resource/RGEALTI?zone=D974 + https://www.data.gouv.fr/api/1/datasets/rge-alti-r/ + https://cartes.gouv.fr/aide/fr/guides-utilisateur/utiliser-les-services-de-la-geoplateforme/calcul-altimetrique/  
Lu sur la page : Flux IGN : 3 entrées D974 toutes à l'editionDate 2023-09-05 (TIF 1M updated 2026-09-28, ASC 1M et 5M updated 2024-10-02) , data.gouv RGE ALTI last_modified 2026-10-01 frequency irregular , page du service alti « Modifié le 14 septembre 2026 » ressource « Pyramide RGE Alti France Entière (Métropole, DOM et COM couvertes) » sans date de données , geoservices.ign.fr/services-geoplateforme-altimetrie redirige 301 vers cartes.gouv.fr

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `api`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 2026-10-01T00:00:00+00:00 », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `ok` ; ingestion ONE-SHOT à la main (`labuse ingest-…`), aucune relance planifiée.

**Verdict fraîcheur — LOCAL : À JOUR de fait (une seule édition D974 publiée : 2023-09-05) — édition non enregistrée en base**  
**Verdict fraîcheur — PROD : À JOUR de fait (idem)**  
**Écart local ↔ prod** : aucun sur les colonnes `data_sources` comparées ni sur les comptes.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : couche `pente` → `src/labuse/ingestion/layers_ingest.py` KIND_SOURCE (source déclarée « RGE ALTI (altimétrie) »); `rgealti_pente_5m` : aucun INSERT/COPY trouvé dans `src/labuse` ni `scripts` (table remplie hors code, ou par ORM/`CREATE TABLE AS`); `rgealti_mnt_5m` écrite par `src/labuse/ingestion/rgealti_mnt.py:122` (INSERT INTO).
URL/fichier appelé : https://data.geopf.fr/altimetrie/1.0/calcul/alti/rest/elevation.json. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `rgealti_pente_5m` | 2793 | 2793 | aucune clé parcelle/commune directe (colonnes : rid, rast) |
| `rgealti_mnt_5m` | 2 | 2 | aucune clé parcelle/commune directe (colonnes : rid, rast) |
| `spatial_layers kind=pente` | 147398 | 147398 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=6 |
| `spatial_layers kind=altitude` | 0 | 0 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=∅ |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=6) : **ile**
- `kind:altitude` (clé : colonne commune (jointure géométrique non aboutie en 120 s)) — lignes par commune, local / prod :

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

- `kind:pente` (clé : géométrie ∩ contour communal) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 2782 | 2782 | | Bras-Panon | 6681 | 6681 |
  | Entre-Deux | 3872 | 3872 | | L'Étang-Salé | 3018 | 3018 |
  | Petite-Île | 2599 | 2599 | | La Plaine-des-Palmistes | 7427 | 7427 |
  | Le Port | 717 | 717 | | La Possession | 8632 | 8632 |
  | Saint-André | 3310 | 3310 | | Saint-Benoît | 13377 | 13377 |
  | Saint-Denis | 9365 | 9365 | | Saint-Joseph | 9464 | 9464 |
  | Saint-Leu | 6758 | 6758 | | Saint-Louis | 6390 | 6390 |
  | Saint-Paul | 12524 | 12524 | | Saint-Pierre | 5297 | 5297 |
  | Saint-Philippe | 5815 | 5815 | | Sainte-Marie | 4967 | 4967 |
  | Sainte-Rose | 7700 | 7700 | | Sainte-Suzanne | 4185 | 4185 |
  | Salazie | 7214 | 7214 | | Le Tampon | 11936 | 11936 |
  | Les Trois-Bassins | 3148 | 3148 | | Cilaos | 5717 | 5717 |

- `rgealti_mnt_5m` : (aucune colonne commune) — couverture par commune NON VÉRIFIABLE (pas de rattachement communal direct).
- `rgealti_pente_5m` : (aucune colonne commune) — couverture par commune NON VÉRIFIABLE (pas de rattachement communal direct).

**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/api/served_cascade.py:175` (pente) ; `src/labuse/faits_parcelle.py:273` (pente) ; `frontend/src/components/fiche/risques.tsx:219` (pente) … (+1) |
| fiche commune | NON | aucun lecteur trouvé |
| couches de la carte | **OUI** | `frontend/src/components/map/MapToolbar.tsx:27` (altitude) |
| filtres | NON | aucun lecteur trouvé |
| outils (menu Outils) | **OUI** (1 outil(s)) | Étude de faisabilité — `frontend/src/components/outils/EtudeV6.tsx:130` |
| exports PDF/Excel | **OUI** | `src/labuse/exports/robinet_fiche.py:711` (pente) ; `src/labuse/exports/provenance.py:138` (pente) ; `src/labuse/flash/data.py:63` (pente) … (+5) |
| Copilote | **OUI** | `src/labuse/copilote_v2/resume_fiche.py:266` (pente) ; `src/labuse/copilote_v2/resume_fiche.py:457` (pente) ; `src/labuse/copilote_v2/router.py:250` (pente) … (+1) |
| Radar / Veille | **OUI** | `src/labuse/pige/estimer3.py:269` (pente) |
| scoring | **OUI** | `src/labuse/cascade/layers/phase1.py:948` (pente) ; `src/labuse/cascade/layers/phase1.py:951` (pente) ; `src/labuse/cascade/layers/phase1.py:952` (pente) … (+10) |
| moteur de faisabilité | **OUI** | `src/labuse/implantation/contexte.py:5` (rgealti_mnt_5m) ; `src/labuse/implantation/contexte.py:149` (rgealti_mnt_5m) ; `src/labuse/faisabilite/profil_altimetrique.py:4` (rgealti_mnt_5m) … (+9) |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 6 donnée(s) déclarée(s) sur ce réservoir — `pente_deg` (Pente) → robinets fiche ; `exposition_versant` (Exposition (versant)) → robinets fiche ; `viabilisation_verdict` (Viabilisation (faisceau)) → robinets fiche ; `bilan_vrd_eur` (VRD (bilan)) → robinets pdf ; `pente_max_deg` (Pente maximale) → robinets fiche ; `terrassement_alerte` (Alerte terrassement) → robinets fiche.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : fiche_parcelle 4, couche_carte 1, export 2.

**Lue par** : 8 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « RGE ALTI (altimétrie) » / « RGE ALTI® (IGN) — édition non enregistrée » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : OUI — fiche 65 (`alias_de`=6) : même référentiel RGE ALTI à 5 m ; fiche 70 (LiDAR HD MNH) = autre produit (hauteurs), pas un doublon.

**C2. Doublon de branchement** : PARTIEL — altitude/pente servies par RGE ALTI 1 m (6), 5 m (65, `rgealti_pente_5m`) et MNH LiDAR (70) : trois altimétries.

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `rgealti_pente_5m` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.
- `rgealti_mnt_5m` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.
- `spatial_layers kind=pente` — identiques (géométrie+subtype+name+attrs) : local **0** / prod **0** ; même géométrie+subtype (attrs différents) : local 0 / prod 0 ; commune renseignée ≠ géométrie : local **66325** / prod **66325** ; commune NULL : local 0 / prod 0 ; data_source_id NULL : local 0 / prod 0.
- `spatial_layers kind=altitude` — identiques (géométrie+subtype+name+attrs) : local **0** / prod **0** ; même géométrie+subtype (attrs différents) : local 0 / prod 0 ; commune renseignée ≠ géométrie : local **0** / prod **0** ; commune NULL : local 0 / prod 0 ; data_source_id NULL : local 0 / prod 0.

## Verdict de la fiche

**À CORRIGER**

- [propreté] « édition non enregistrée » : le client lit un millésime sans date alors que l'édition IGN est connue (2023-09-05)
- [propreté] kind=pente : 66325 (local) / 66325 (prod) ligne(s) dont la colonne commune ne correspond pas à la géométrie — fausse les comptages par commune si cette colonne est lue ; cause vue sur échantillon (cimetières) : ingestion par bbox de commune, l'objet voisin est inséré sous la commune demandée

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
