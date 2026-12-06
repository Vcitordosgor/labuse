# Fiche F-05 — FANTÔME · Pylônes et postes de transformation BD TOPO (kinds `pylone`, `poste_transformation`)

**Statut** : aucune ligne `data_sources` (source fantôme au sens du mandat : table ou couche lue par le code ou alimentée par un job, sans ligne catalogue).

## A. Fraîcheur

Entrée / écrivain : `src/labuse/ingestion/pylones.py:27`, `src/labuse/ingestion/postes_transformation.py:27` ; `KIND_SOURCE` les attribue à « BD TOPO IGN » (`layers_ingest.py:83-84`).  
Source catalogue la plus proche : fiche 17 (BD TOPO) — ABSENTS de `RESERVOIR_TABLES['bd_topo'].couches`.  
Millésime : **AUCUN** (pas de ligne `data_sources`, donc ni `source_millesime`, ni `last_sync_at`, ni sentinelle `source_veille`). Dates connues = `created_at` des lignes :

- kind `pylone` : local 1187 lignes (created_at 2026-09-26 → 2026-09-26, data_source_id 17) / prod 1165 lignes (created_at 2026-09-26 → 2026-11-26, data_source_id 17)
- kind `poste_transformation` : local 20 lignes (created_at 2026-09-26 → 2026-09-26, data_source_id 17) / prod 20 lignes (created_at 2026-09-26 → 2026-09-26, data_source_id 17)

**Mécanisme de mise à jour** : AUCUN MÉCANISME (aucun job du registre `jobs.py`, aucune sentinelle ; réécriture seulement lors d'un geste manuel ou d'un calcul).

**Verdict fraîcheur — LOCAL : INVÉRIFIABLE (pas de millésime ni de catalogue)**  
**Verdict fraîcheur — PROD : INVÉRIFIABLE (idem)**  

## B. Injection

Entrée : `src/labuse/ingestion/pylones.py:27`, `src/labuse/ingestion/postes_transformation.py:27` ; `KIND_SOURCE` les attribue à « BD TOPO IGN » (`layers_ingest.py:83-84`).  
Lecteurs (fichier:ligne) : `src/labuse/exports/blocs/reseaux.py:37` (export PDF, bloc réseaux), `src/labuse/api/app.py:6684` (fiche parcelle).  

Couverture `pylone` (local, colonne commune) : 0/24 communes ; à 0 : Les Avirons, Bras-Panon, Entre-Deux, L'Étang-Salé, Petite-Île, La Plaine-des-Palmistes, Le Port, La Possession, Saint-André, Saint-Benoît, Saint-Denis, Saint-Joseph, Saint-Leu, Saint-Louis, Saint-Paul, Saint-Pierre, Saint-Philippe, Sainte-Marie, Sainte-Rose, Sainte-Suzanne, Salazie, Le Tampon, Les Trois-Bassins, Cilaos.
Couverture `poste_transformation` (local, colonne commune) : 0/24 communes ; à 0 : Les Avirons, Bras-Panon, Entre-Deux, L'Étang-Salé, Petite-Île, La Plaine-des-Palmistes, Le Port, La Possession, Saint-André, Saint-Benoît, Saint-Denis, Saint-Joseph, Saint-Leu, Saint-Louis, Saint-Paul, Saint-Pierre, Saint-Philippe, Sainte-Marie, Sainte-Rose, Sainte-Suzanne, Salazie, Le Tampon, Les Trois-Bassins, Cilaos.

Étiquette client : **AUCUNE** (la provenance affichée au client ne peut pas nommer une source absente du catalogue).

## C. Doublons

C1. Doublon de source : sans objet (pas de ligne catalogue) — voir « source la plus proche » ci-dessus.  
C2. Doublon de branchement : voir la fiche de la source la plus proche.  
C3. kind `pylone` — lignes identiques : local 0 / prod 0 ; commune ≠ géométrie : local n.v. / prod n.v..  
C3. kind `poste_transformation` — lignes identiques : local 0 / prod 0 ; commune ≠ géométrie : local n.v. / prod n.v..  

## Verdict de la fiche

**À CORRIGER**

- [propreté] servis au PDF client avec la provenance BD TOPO mais hors réservoir : non comptés dans la couverture ni dans les tables de la fiche 17

_Preuves : `spatial_layers`/tables lues le 2026-12-06 (local et prod, lecture seule) ; grep du code `origin/main` ab914ab45._
