# Fiche F-06 — FANTÔME · Résidus de couches PLU (kinds `plu_gpu_zone__archive_m40`, `plu_lineaire_commercial`, `plu_repere_er`)

**Statut** : aucune ligne `data_sources` (source fantôme au sens du mandat : table ou couche lue par le code ou alimentée par un job, sans ligne catalogue).

## A. Fraîcheur

Entrée / écrivain : AUCUN écrivain dans `src/labuse` ni `scripts` du commit audité (grep) : `plu_gpu_zone__archive_m40` = archive M40 (3 lignes, 29/06/2026, local et prod) ; `plu_lineaire_commercial` (15 lignes, dsid 3) et `plu_repere_er` (88 lignes, dsid 105) n'existent qu'en PROD, créées le 26/11/2026 : le code qui les a écrites n'est pas sur `origin/main` ab914ab45.  
Source catalogue la plus proche : fiches 3 et 105 (GPU).  
Millésime : **AUCUN** (pas de ligne `data_sources`, donc ni `source_millesime`, ni `last_sync_at`, ni sentinelle `source_veille`). Dates connues = `created_at` des lignes :

- kind `plu_gpu_zone__archive_m40` : local 3 lignes (created_at 2026-06-29 → 2026-06-29, data_source_id 3) / prod 3 lignes (created_at 2026-06-29 → 2026-06-29, data_source_id 3)
- kind `plu_lineaire_commercial` : local 0 lignes (created_at — → —, data_source_id —) / prod 15 lignes (created_at 2026-11-26 → 2026-11-26, data_source_id 3)
- kind `plu_repere_er` : local 0 lignes (created_at — → —, data_source_id —) / prod 88 lignes (created_at 2026-11-26 → 2026-11-26, data_source_id 105)

**Mécanisme de mise à jour** : AUCUN MÉCANISME (aucun job du registre `jobs.py`, aucune sentinelle ; réécriture seulement lors d'un geste manuel ou d'un calcul).

**Verdict fraîcheur — LOCAL : INVÉRIFIABLE (pas de millésime ni de catalogue)**  
**Verdict fraîcheur — PROD : INVÉRIFIABLE (idem)**  

## B. Injection

Entrée : AUCUN écrivain dans `src/labuse` ni `scripts` du commit audité (grep) : `plu_gpu_zone__archive_m40` = archive M40 (3 lignes, 29/06/2026, local et prod) ; `plu_lineaire_commercial` (15 lignes, dsid 3) et `plu_repere_er` (88 lignes, dsid 105) n'existent qu'en PROD, créées le 26/11/2026 : le code qui les a écrites n'est pas sur `origin/main` ab914ab45.  
Lecteurs (fichier:ligne) : AUCUN lecteur (grep `src/labuse`, `frontend/src`) — code mort / lignes mortes.  


Étiquette client : **AUCUNE** (la provenance affichée au client ne peut pas nommer une source absente du catalogue).

## C. Doublons

C1. Doublon de source : sans objet (pas de ligne catalogue) — voir « source la plus proche » ci-dessus.  
C2. Doublon de branchement : voir la fiche de la source la plus proche.  
C3. kind `plu_gpu_zone__archive_m40` — lignes identiques : local n.v. / prod n.v. ; commune ≠ géométrie : local n.v. / prod n.v..  
C3. kind `plu_lineaire_commercial` — lignes identiques : local n.v. / prod n.v. ; commune ≠ géométrie : local n.v. / prod n.v..  
C3. kind `plu_repere_er` — lignes identiques : local n.v. / prod n.v. ; commune ≠ géométrie : local n.v. / prod n.v..  

## Verdict de la fiche

**À CORRIGER**

- [propreté] lignes `spatial_layers` sans lecteur ni écrivain dans le code audité ; deux kinds écrits en prod le 26/11/2026 par un code absent de main (écart code↔prod à expliquer)

_Preuves : `spatial_layers`/tables lues le 2026-12-06 (local et prod, lecture seule) ; grep du code `origin/main` ab914ab45._
