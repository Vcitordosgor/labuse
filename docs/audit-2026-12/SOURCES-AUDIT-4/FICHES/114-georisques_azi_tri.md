# Fiche 114 — AZI / TRI — inondation (Géorisques GASPAR)

**Statut** `connecte` · **slug réservoir** `georisques_azi_tri` · **catégorie** risques · **producteur déclaré** BRGM / Géorisques (GASPAR) · **accès** REST
URL documentation : https://www.georisques.gouv.fr/doc-api  
URL endpoint : https://www.georisques.gouv.fr/api/v1/gaspar/azi  
Nature registre : `propre` · tables déclarées : `azi_communes`, `spatial_layers` · couches (kind) : `tri_zone`

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | GASPAR azi+tri par commune (07/09/2026) | GASPAR azi+tri par commune (07/09/2026) |
| horizon de la donnée (`source_horizon_at`) | 2026-12-31 | 2026-12-31 |
| dernière ingestion (`last_sync_at`) | — | — |
| mode de remplissage / cadence prévue chez nous | job_sur_clic / — (365 j) | job_sur_clic / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `azi_communes.maj_at` max = 2026-09-14 22:45:54.954133+04<br>`spatial_layers kind=tri_zone` created_at min/max = 2026-09-14 / 2026-09-14 | `azi_communes.maj_at` max = 2026-09-14 22:45:54.954133+04<br>`spatial_layers kind=tri_zone` created_at min/max = 2026-09-14 / 2026-09-14 |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : API Géorisques GASPAR en service : /gaspar/azi 97411 → « La Montagne » date_diffusion 23/03/2004 , /gaspar/tri 97411 → FRL_TRI_SAINT_DENIS_SAINTE_MARIE arrêté carte 26/12/2013 , export national gaspar.zip (data.gouv) last_update 2026-11-02, frequency daily  
Date/millésime publié : 2026-11-02 · Cadence du producteur : quotidienne (frequency « daily » de l'export GASPAR data.gouv, API sans date globale)  
Preuve : https://www.georisques.gouv.fr/api/v1/gaspar/azi?code_insee=97411&page=1&page_size=10 + https://www.data.gouv.fr/api/1/datasets/base-nationale-de-gestion-assistee-des-procedures-administratives-relatives-aux-risques-gaspar/  
Lu sur la page : API azi : response_code 200, libelle_azi « La Montagne », date_debut/fin_programmation et date_diffusion 23/03/2004 , API tri : date_arrete_pcb 25/01/2013, date_arrete_carte 26/12/2013 , data.gouv GASPAR : ressource gaspar.zip last_modified 2026-11-02T08:26:44Z, frequency daily , doc https://www.georisques.gouv.fr/doc-api HTTP 406 et page base-gaspar 404

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `temoin`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 2:f68766ddc759c4bd », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `ok` ; injection « sur clic » (classe B : geste admin à la demande), aucune relance planifiée.

**Verdict fraîcheur — LOCAL : À JOUR (AZI 2004 / TRI 2013, GASPAR sans nouvel acte)**  
**Verdict fraîcheur — PROD : À JOUR**  
**Écart local ↔ prod** : aucun sur les colonnes `data_sources` comparées ni sur les comptes.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : `azi_communes` : aucun INSERT/COPY trouvé dans `src/labuse` ni `scripts` (table remplie hors code, ou par ORM/`CREATE TABLE AS`).
URL/fichier appelé : https://www.georisques.gouv.fr/api/v1/gaspar/azi. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `azi_communes` | 39 | 39 | maille commune (`insee`), pas de rattachement parcelle |
| `spatial_layers kind=tri_zone` | 128 | 128 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=114 |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=114) : **certaines**
- `azi_communes` (clé : insee) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons **0** | 0 | 0 | | Bras-Panon | 2 | 2 |
  | Entre-Deux | 1 | 1 | | L'Étang-Salé | 1 | 1 |
  | Petite-Île | 2 | 2 | | La Plaine-des-Palmistes | 1 | 1 |
  | Le Port | 1 | 1 | | La Possession | 2 | 2 |
  | Saint-André | 3 | 3 | | Saint-Benoît | 2 | 2 |
  | Saint-Denis | 2 | 2 | | Saint-Joseph | 3 | 3 |
  | Saint-Leu | 1 | 1 | | Saint-Louis | 2 | 2 |
  | Saint-Paul | 2 | 2 | | Saint-Pierre | 2 | 2 |
  | Saint-Philippe | 1 | 1 | | Sainte-Marie | 4 | 4 |
  | Sainte-Rose | 1 | 1 | | Sainte-Suzanne | 2 | 2 |
  | Salazie | 1 | 1 | | Le Tampon | 2 | 2 |
  | Les Trois-Bassins **0** | 0 | 0 | | Cilaos | 1 | 1 |
  Communes à 0 (2) : Les Avirons, Les Trois-Bassins — aucune attente par commune déclarée pour cette couche dans FAMILLES : pour information, pas un défaut retenu.

- `kind:tri_zone` (clé : géométrie ∩ contour communal) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons **0** | 0 | 0 | | Bras-Panon **0** | 0 | 0 |
  | Entre-Deux **0** | 0 | 0 | | L'Étang-Salé **0** | 0 | 0 |
  | Petite-Île **0** | 0 | 0 | | La Plaine-des-Palmistes **0** | 0 | 0 |
  | Le Port **0** | 0 | 0 | | La Possession **0** | 0 | 0 |
  | Saint-André | 21 | 21 | | Saint-Benoît | 20 | 20 |
  | Saint-Denis | 21 | 21 | | Saint-Joseph | 15 | 15 |
  | Saint-Leu **0** | 0 | 0 | | Saint-Louis **0** | 0 | 0 |
  | Saint-Paul | 30 | 30 | | Saint-Pierre | 21 | 21 |
  | Saint-Philippe **0** | 0 | 0 | | Sainte-Marie | 18 | 18 |
  | Sainte-Rose **0** | 0 | 0 | | Sainte-Suzanne | 21 | 21 |
  | Salazie **0** | 0 | 0 | | Le Tampon | 10 | 10 |
  | Les Trois-Bassins | 3 | 3 | | Cilaos **0** | 0 | 0 |

**À signaler** : `kind:tri_zone` : 14 commune(s) à 0 — Les Avirons, Bras-Panon, Entre-Deux, L'Étang-Salé, Petite-Île, La Plaine-des-Palmistes, Le Port, La Possession, Saint-Leu, Saint-Louis, Saint-Philippe, Sainte-Rose, Salazie, Cilaos (famille `tri_zone`, attendu certaines).

**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/api/served_cascade.py:178` (tri_zone) |
| fiche commune | NON | aucun lecteur trouvé |
| couches de la carte | NON | aucun lecteur trouvé |
| filtres | **OUI** | `src/labuse/filtres/sources.py:673` (azi_communes) |
| outils (menu Outils) | **OUI** (1 outil(s)) | api/modules.py (outils serveur) — `src/labuse/api/modules.py:2691` |
| exports PDF/Excel | **OUI** | `src/labuse/exports/builder.py:394` (tri_zone) ; `src/labuse/exports/robinet_fiche.py:767` (tri_zone) ; `src/labuse/exports/robinet_fiche.py:770` (tri_zone) |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | **OUI** | `src/labuse/cascade/layers/fiche_couches2.py:75` (tri_zone) |
| moteur de faisabilité | NON | aucun lecteur trouvé |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 4 donnée(s) déclarée(s) sur ce réservoir — `aleas_parcelle_liste` (Aléas de la parcelle) → robinets fiche ; `contraintes_parcelle_liste` (Contraintes relevées (liste)) → robinets pdf ; `azi_tri_commune` (AZI / TRI de la commune) → robinets fiche ; `tri_zone_inondable` (Zone inondable (TRI)) → robinets fiche.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : fiche_commune 1, filtre 1, couche_carte 1.

**Lue par** : 5 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « AZI / TRI — inondation (Géorisques GASPAR) » / « GASPAR azi+tri par commune (07/09/2026) » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : PARTIEL — API Géorisques GASPAR (fiches 4, 97).

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `azi_communes` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.
- `spatial_layers kind=tri_zone` — identiques (géométrie+subtype+name+attrs) : local **0** / prod **0** ; même géométrie+subtype (attrs différents) : local 0 / prod 0 ; commune renseignée ≠ géométrie : local **0** / prod **0** ; commune NULL : local 128 / prod 128 ; data_source_id NULL : local 0 / prod 0.

## Verdict de la fiche

**À CORRIGER**

- [propreté] couverture : `kind:tri_zone` : 14 commune(s) à 0 — Les Avirons, Bras-Panon, Entre-Deux, L'Étang-Salé, Petite-Île, La Plaine-des-Palmistes, Le Port, La Possession, Saint-Leu, Saint-Louis, Saint-Philippe, Sainte-Rose, Salazie, Cilaos (famille `tri_zone`, attendu certaines) — le client lit « rien à signaler » là où la donnée est absente

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
