# Fiche F-07 — FANTÔME · `cadastre_historique` (archives PCI, fiche 96) — rattachée

**Statut** : aucune ligne `data_sources` (source fantôme au sens du mandat : table ou couche lue par le code ou alimentée par un job, sans ligne catalogue).

## A. Fraîcheur

Entrée / écrivain : `src/labuse/ingestion/cadastre_historique.py:77-238`.  
Source catalogue la plus proche : fiche 96 (Cadastre d'époque) — table DÉCLARÉE au réservoir `cadastre_epoque` : PAS un fantôme, listée ici pour clore la vérification.  
Millésime : **AUCUN** (pas de ligne `data_sources`, donc ni `source_millesime`, ni `last_sync_at`, ni sentinelle `source_veille`). Dates connues = `created_at` des lignes :

- table `cadastre_historique` : local 6526 lignes (4 Mo) / prod 6526 lignes (4 Mo) ; dates max : millesime=2026-06-01

**Mécanisme de mise à jour** : AUCUN MÉCANISME (aucun job du registre `jobs.py`, aucune sentinelle ; réécriture seulement lors d'un geste manuel ou d'un calcul).

**Verdict fraîcheur — LOCAL : INVÉRIFIABLE (pas de millésime ni de catalogue)**  
**Verdict fraîcheur — PROD : INVÉRIFIABLE (idem)**  

## B. Injection

Entrée : `src/labuse/ingestion/cadastre_historique.py:77-238`.  
Lecteurs (fichier:ligne) : `src/labuse/api/moteurs.py:790,802` (Remonter le temps), `src/labuse/ingestion/dfi.py:20`.  


Étiquette client : **AUCUNE** (la provenance affichée au client ne peut pas nommer une source absente du catalogue).

## C. Doublons

C1. Doublon de source : sans objet (pas de ligne catalogue) — voir « source la plus proche » ci-dessus.  
C2. Doublon de branchement : voir la fiche de la source la plus proche.  
C3. table `cadastre_historique` — lignes identiques : local 0 / prod 0.  

## Verdict de la fiche

**SAINE** (rattachée à une source du catalogue, listée pour clore la vérification)

_Preuves : `spatial_layers`/tables lues le 2026-12-06 (local et prod, lecture seule) ; grep du code `origin/main` ab914ab45._
