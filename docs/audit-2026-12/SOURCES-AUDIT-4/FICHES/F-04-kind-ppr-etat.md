# Fiche F-04 — FANTÔME · État des PPR par commune (kind `ppr_etat`)

**Statut** : aucune ligne `data_sources` (source fantôme au sens du mandat : table ou couche lue par le code ou alimentée par un job, sans ligne catalogue).

## A. Fraîcheur

Entrée / écrivain : `src/labuse/ingestion/deal_carmen.py:235` (`_insert_layer(session, 'ppr_etat', …)`).  
Source catalogue la plus proche : fiche 30 (DEAL PPR) — le réservoir `deal_ppr` ne déclare que `ppr` et `georisque_alea`.  
Millésime : **AUCUN** (pas de ligne `data_sources`, donc ni `source_millesime`, ni `last_sync_at`, ni sentinelle `source_veille`). Dates connues = `created_at` des lignes :

- kind `ppr_etat` : local 24 lignes (created_at 2026-10-27 → 2026-10-27, data_source_id 30) / prod 24 lignes (created_at 2026-10-27 → 2026-10-27, data_source_id 30)

**Mécanisme de mise à jour** : AUCUN MÉCANISME (aucun job du registre `jobs.py`, aucune sentinelle ; réécriture seulement lors d'un geste manuel ou d'un calcul).

**Verdict fraîcheur — LOCAL : INVÉRIFIABLE (pas de millésime ni de catalogue)**  
**Verdict fraîcheur — PROD : INVÉRIFIABLE (idem)**  

## B. Injection

Entrée : `src/labuse/ingestion/deal_carmen.py:235` (`_insert_layer(session, 'ppr_etat', …)`).  
Lecteurs (fichier:ligne) : `src/labuse/ppr.py:147,158` (réserves PPR de la fiche et des études).  

Couverture `ppr_etat` (local, colonne commune) : 24/24 communes ; à 0 : aucune.

Étiquette client : **AUCUNE** (la provenance affichée au client ne peut pas nommer une source absente du catalogue).

## C. Doublons

C1. Doublon de source : sans objet (pas de ligne catalogue) — voir « source la plus proche » ci-dessus.  
C2. Doublon de branchement : voir la fiche de la source la plus proche.  
C3. kind `ppr_etat` — lignes identiques : local 0 / prod 0 ; commune ≠ géométrie : local n.v. / prod n.v..  

## Verdict de la fiche

**À CORRIGER**

- [propreté] couche lue par le moteur PPR sans être déclarée au réservoir 30 : échappe à la couverture 24 et au contrôle de fraîcheur

_Preuves : `spatial_layers`/tables lues le 2026-12-06 (local et prod, lecture seule) ; grep du code `origin/main` ab914ab45._
