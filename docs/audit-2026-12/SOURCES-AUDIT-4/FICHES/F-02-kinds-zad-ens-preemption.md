# Fiche F-02 — FANTÔME · ZAD et zones de préemption ENS (GPU info-surf, kinds `zad`, `ens_preemption`)

**Statut** : aucune ligne `data_sources` (source fantôme au sens du mandat : table ou couche lue par le code ou alimentée par un job, sans ligne catalogue).

## A. Fraîcheur

Entrée / écrivain : `src/labuse/ingestion/gpu_infos.py:99-104,157` (typeinf GPU → kind `ens_preemption` si TYPEINF_ENS sinon `zad`).  
Source catalogue la plus proche : famille couverture source_id=107 (DPU, `couverture.py:76-79`) — le réservoir `dpu_perimetres` ne déclare que le kind `dpu`.  
Millésime : **AUCUN** (pas de ligne `data_sources`, donc ni `source_millesime`, ni `last_sync_at`, ni sentinelle `source_veille`). Dates connues = `created_at` des lignes :

- kind `zad` : local 5 lignes (created_at 2026-12-01 → 2026-12-01, data_source_id 107) / prod 0 lignes (created_at — → —, data_source_id —)
- kind `ens_preemption` : local 3 lignes (created_at 2026-12-01 → 2026-12-01, data_source_id 107) / prod 0 lignes (created_at — → —, data_source_id —)

**Mécanisme de mise à jour** : AUCUN MÉCANISME (aucun job du registre `jobs.py`, aucune sentinelle ; réécriture seulement lors d'un geste manuel ou d'un calcul).

**Verdict fraîcheur — LOCAL : INVÉRIFIABLE (pas de millésime ni de catalogue)**  
**Verdict fraîcheur — PROD : **SANS OBJET — 0 ligne en PROD (couche absente)****  

## B. Injection

Entrée : `src/labuse/ingestion/gpu_infos.py:99-104,157` (typeinf GPU → kind `ens_preemption` si TYPEINF_ENS sinon `zad`).  
Lecteurs (fichier:ligne) : `src/labuse/api/servitudes.py:62-63,68` (fiche parcelle).  

Couverture `zad` (local, colonne commune) : 4/24 communes ; à 0 : Les Avirons, Bras-Panon, Entre-Deux, Petite-Île, La Plaine-des-Palmistes, Le Port, La Possession, Saint-André, Saint-Benoît, Saint-Joseph, Saint-Leu, Saint-Louis, Saint-Pierre, Saint-Philippe, Sainte-Rose, Sainte-Suzanne, Salazie, Le Tampon, Les Trois-Bassins, Cilaos.
Couverture `ens_preemption` (local, colonne commune) : 2/24 communes ; à 0 : Les Avirons, Bras-Panon, Entre-Deux, Petite-Île, La Plaine-des-Palmistes, Le Port, La Possession, Saint-André, Saint-Benoît, Saint-Joseph, Saint-Leu, Saint-Louis, Saint-Paul, Saint-Pierre, Saint-Philippe, Sainte-Marie, Sainte-Rose, Sainte-Suzanne, Salazie, Le Tampon, Les Trois-Bassins, Cilaos.

Étiquette client : **AUCUNE** (la provenance affichée au client ne peut pas nommer une source absente du catalogue).

## C. Doublons

C1. Doublon de source : sans objet (pas de ligne catalogue) — voir « source la plus proche » ci-dessus.  
C2. Doublon de branchement : voir la fiche de la source la plus proche.  
C3. kind `zad` — lignes identiques : local 0 / prod n.v. ; commune ≠ géométrie : local n.v. / prod n.v..  
C3. kind `ens_preemption` — lignes identiques : local 0 / prod n.v. ; commune ≠ géométrie : local n.v. / prod n.v..  

## Verdict de la fiche

**À CORRIGER**

- [fausse un résultat client] deux couches réglementaires (préemption) servies sans ligne catalogue : le client ne peut pas savoir de quand date l'info-surf GPU lue
- [fausse un résultat client] PROD : 0 ligne `zad` et 0 `ens_preemption` (5 et 3 en local, créées le 01/12/2026) — en prod la fiche dit « hors ZAD / hors préemption ENS » partout, sans signaler l'absence

_Preuves : `spatial_layers`/tables lues le 2026-12-06 (local et prod, lecture seule) ; grep du code `origin/main` ab914ab45._
