# Fiche F-01 — FANTÔME · Conservatoire du littoral — périmètres d'intervention (kind `cdl_intervention`)

**Statut** : aucune ligne `data_sources` (source fantôme au sens du mandat : table ou couche lue par le code ou alimentée par un job, sans ligne catalogue).

## A. Fraîcheur

Entrée / écrivain : `src/labuse/ingestion/cdl_perimetres.py:45-51` (`_insert_layer(session, 'cdl_intervention', 'perimetre_intervention', …)`).  
Source catalogue la plus proche : famille couverture `cdl_intervention` → source_id=25 (INPN) dans `couverture.py:83` ; mais le kind est ABSENT de `RESERVOIR_TABLES['inpn_espaces_proteges'].couches` et de `KIND_SOURCE` (`layers_ingest.py`).  
Millésime : **AUCUN** (pas de ligne `data_sources`, donc ni `source_millesime`, ni `last_sync_at`, ni sentinelle `source_veille`). Dates connues = `created_at` des lignes :

- kind `cdl_intervention` : local 27 lignes (created_at 2026-12-01 → 2026-12-01, data_source_id 25) / prod 0 lignes (created_at — → —, data_source_id —)

**Mécanisme de mise à jour** : AUCUN MÉCANISME (aucun job du registre `jobs.py`, aucune sentinelle ; réécriture seulement lors d'un geste manuel ou d'un calcul).

**Verdict fraîcheur — LOCAL : INVÉRIFIABLE (pas de millésime ni de catalogue)**  
**Verdict fraîcheur — PROD : **SANS OBJET — 0 ligne en PROD (couche absente)****  

## B. Injection

Entrée : `src/labuse/ingestion/cdl_perimetres.py:45-51` (`_insert_layer(session, 'cdl_intervention', 'perimetre_intervention', …)`).  
Lecteurs (fichier:ligne) : `src/labuse/api/servitudes.py:64,68` (fiche parcelle, bloc servitudes ; `_SANS_CONTROLE_ABSENCE`).  

Couverture `cdl_intervention` (local, colonne commune) : 0/24 communes ; à 0 : Les Avirons, Bras-Panon, Entre-Deux, L'Étang-Salé, Petite-Île, La Plaine-des-Palmistes, Le Port, La Possession, Saint-André, Saint-Benoît, Saint-Denis, Saint-Joseph, Saint-Leu, Saint-Louis, Saint-Paul, Saint-Pierre, Saint-Philippe, Sainte-Marie, Sainte-Rose, Sainte-Suzanne, Salazie, Le Tampon, Les Trois-Bassins, Cilaos.

Étiquette client : **AUCUNE** (la provenance affichée au client ne peut pas nommer une source absente du catalogue).

## C. Doublons

C1. Doublon de source : sans objet (pas de ligne catalogue) — voir « source la plus proche » ci-dessus.  
C2. Doublon de branchement : voir la fiche de la source la plus proche.  
C3. kind `cdl_intervention` — lignes identiques : local 0 / prod n.v. ; commune ≠ géométrie : local n.v. / prod n.v..  

## Verdict de la fiche

**À CORRIGER**

- [fausse un résultat client] couche servie à la fiche parcelle sans ligne `data_sources`, sans slug, sans sentinelle : fraîcheur et provenance invisibles du client et de l'admin
- [fausse un résultat client] PROD : 0 ligne `cdl_intervention` (27 en local, créées le 01/12/2026) — `servitudes.py` classe ce kind `_SANS_CONTROLE_ABSENCE` : la fiche prod affiche « aucun périmètre du Conservatoire » pour toute parcelle, sans signaler l'absence de donnée

_Preuves : `spatial_layers`/tables lues le 2026-12-06 (local et prod, lecture seule) ; grep du code `origin/main` ab914ab45._
