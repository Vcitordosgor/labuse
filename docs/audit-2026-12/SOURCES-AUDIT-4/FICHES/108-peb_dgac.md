# Fiche 108 — PEB — plans d'exposition au bruit (DGAC via annexes GPU)

**Statut** `connecte` · **slug réservoir** `peb_dgac` · **catégorie** risques · **producteur déclaré** DGAC / DEAL (PEB approuvés) — republication annexes GPU · **accès** REST/GeoJSON
URL documentation : https://apicarto.ign.fr/api/doc/gpu  
URL endpoint : https://apicarto.ign.fr/api/gpu/info-surf  
Nature registre : `propre` · tables déclarées : `spatial_layers` · couches (kind) : `peb`

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | Roland-Garros B/C/D (GPU) ; Pierrefonds non publié | Roland-Garros B/C/D (GPU) ; Pierrefonds non publié |
| horizon de la donnée (`source_horizon_at`) | — | — |
| dernière ingestion (`last_sync_at`) | — | — |
| mode de remplissage / cadence prévue chez nous | job_sur_clic / — (365 j) | job_sur_clic / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `spatial_layers kind=peb` created_at min/max = 2026-09-13 / 2026-12-01 | `spatial_layers kind=peb` created_at min/max = 2026-09-13 / 2026-09-13 |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : PEB Roland-Garros servi par le GPU comme annexe du PLU de Sainte-Marie (DU_97418) : 5 objets typeinf 27 (pas 04) libellés « Plan d'exposition au bruit - Aéroport Roland Garros », datvalid 20251126, gpu_timestamp 2026-03-09 , Pierrefonds non recherché  
Date/millésime publié : 2026-03-09 · Cadence du producteur : continue (republication à chaque téléversement du PLU par la commune)  
Preuve : https://data.geopf.fr/wfs/ows?SERVICE=WFS&VERSION=2.0.0&REQUEST=GetFeature&TYPENAMES=wfs_du:info_surf&outputFormat=application/json&count=20&CQL_FILTER=partition IN ('DU_97418','DU_97411','DU_97420','DU_97416') AND libelle ILIKE '%bruit%'  
Lu sur la page : WFS GPU numberMatched 5 : partition DU_97418, typeinf 27, nomfic 97418_liste_annexes_20251126.pdf, libelle « Plan d'éxposition au bruit - Aéroport Roland Garros », datvalid 20251126, gpu_timestamp 2026-03-09T12:35:25Z , aucun objet PEB dans DU_97411/97420/97416 , apicarto doc GPU ne décrit pas les typeinf ni la fraîcheur

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `temoin`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 1 », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `ok` ; injection « sur clic » (classe B : geste admin à la demande), aucune relance planifiée.

**Verdict fraîcheur — LOCAL : À JOUR (PEB Roland-Garros = 5 objets typeinf 27 au GPU, inchangé)**  
**Verdict fraîcheur — PROD : À JOUR**  
**Écart local ↔ prod** : aucun sur les colonnes `data_sources` comparées ni sur les comptes.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : aucune table ni couche déclarée (voir statut et note registre).
URL/fichier appelé : https://apicarto.ign.fr/api/gpu/info-surf. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `spatial_layers kind=peb` | 8 | 8 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=108 |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=108) : **certaines**
- `kind:peb` (clé : géométrie ∩ contour communal) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons **0** | 0 | 0 | | Bras-Panon **0** | 0 | 0 |
  | Entre-Deux **0** | 0 | 0 | | L'Étang-Salé **0** | 0 | 0 |
  | Petite-Île **0** | 0 | 0 | | La Plaine-des-Palmistes **0** | 0 | 0 |
  | Le Port **0** | 0 | 0 | | La Possession **0** | 0 | 0 |
  | Saint-André **0** | 0 | 0 | | Saint-Benoît **0** | 0 | 0 |
  | Saint-Denis | 4 | 4 | | Saint-Joseph **0** | 0 | 0 |
  | Saint-Leu **0** | 0 | 0 | | Saint-Louis **0** | 0 | 0 |
  | Saint-Paul **0** | 0 | 0 | | Saint-Pierre | 4 | 4 |
  | Saint-Philippe **0** | 0 | 0 | | Sainte-Marie | 4 | 4 |
  | Sainte-Rose **0** | 0 | 0 | | Sainte-Suzanne | 1 | 1 |
  | Salazie **0** | 0 | 0 | | Le Tampon **0** | 0 | 0 |
  | Les Trois-Bassins **0** | 0 | 0 | | Cilaos **0** | 0 | 0 |

**À signaler** : `kind:peb` : 20 commune(s) à 0 — Les Avirons, Bras-Panon, Entre-Deux, L'Étang-Salé, Petite-Île, La Plaine-des-Palmistes, Le Port, La Possession, Saint-André, Saint-Benoît, Saint-Joseph, Saint-Leu, Saint-Louis, Saint-Paul, Saint-Philippe, Sainte-Rose, Salazie, Le Tampon, Les Trois-Bassins, Cilaos (famille `peb`, attendu certaines).

**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/api/servitudes.py:57` (peb) ; `src/labuse/api/servitudes.py:193` (peb) ; `src/labuse/api/servitudes.py:332` (peb) … (+9) |
| fiche commune | NON | aucun lecteur trouvé |
| couches de la carte | **OUI** | `src/labuse/couche_intersection.py:36` (peb) ; `src/labuse/couche_intersection.py:39` (peb) |
| filtres | **OUI** | `src/labuse/filtres/sources.py:564` (peb) ; `src/labuse/filtres/sources.py:576` (peb) ; `src/labuse/filtres/sources.py:577` (peb) |
| outils (menu Outils) | **OUI** (1 outil(s)) | Assemblage — `src/labuse/assemblage.py:261` |
| exports PDF/Excel | **OUI** | `src/labuse/exports/robinet_fiche.py:270` (peb) ; `src/labuse/exports/oracle_dossier.py:163` (peb) ; `src/labuse/api/pre_dossier.py:347` (peb) … (+1) |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | **OUI** | `src/labuse/cascade/layers/phase1.py:510` (peb) ; `src/labuse/cascade/layers/phase1.py:518` (peb) |
| moteur de faisabilité | **OUI** | `src/labuse/faisabilite/db.py:187` (peb) ; `src/labuse/faisabilite/db.py:397` (peb) ; `src/labuse/faisabilite/db.py:420` (peb) … (+7) |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 3 donnée(s) déclarée(s) sur ce réservoir — `peb_zone` (Plan d'exposition au bruit (PEB)) → robinets fiche ; `peb_couche` (Plan d'exposition au bruit (couche)) → robinets couche ; `dispositifs_parcelle` (Dispositifs et périmètres (parcelle)) → robinets fiche.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : fiche_parcelle 1, outil 1, filtre 1, couche_carte 1.

**Lue par** : 7 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « PEB — plans d'exposition au bruit (DGAC via annexes GPU) » / « Roland-Garros B/C/D (GPU) ; Pierrefonds non publié » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : PARTIEL — même flux GPU (annexes typeinf 27).

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `spatial_layers kind=peb` — identiques (géométrie+subtype+name+attrs) : local **0** / prod **0** ; même géométrie+subtype (attrs différents) : local 0 / prod 0 ; commune renseignée ≠ géométrie : local **0** / prod **0** ; commune NULL : local 4 / prod 4 ; data_source_id NULL : local 0 / prod 0.

## Verdict de la fiche

**À CORRIGER**

- [propreté] couverture : `kind:peb` : 20 commune(s) à 0 — Les Avirons, Bras-Panon, Entre-Deux, L'Étang-Salé, Petite-Île, La Plaine-des-Palmistes, Le Port, La Possession, Saint-André, Saint-Benoît, Saint-Joseph, Saint-Leu, Saint-Louis, Saint-Paul, Saint-Philippe, Sainte-Rose, Salazie, Le Tampon, Les Trois-Bassins, Cilaos (famille `peb`, attendu certaines) — le client lit « rien à signaler » là où la donnée est absente

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
