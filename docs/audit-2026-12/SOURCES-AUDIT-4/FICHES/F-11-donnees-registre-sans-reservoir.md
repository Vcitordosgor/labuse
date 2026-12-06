# Fiche F-11 — FANTÔME · Données du registre sans réservoir source (`densifier_couche`, `copilote_texte_web`)

**Statut** : aucune ligne `data_sources` (source fantôme au sens du mandat : table ou couche lue par le code ou alimentée par un job, sans ligne catalogue).

## A. Fraîcheur

Entrée / écrivain : `registre/donnees.py:1101` (densifier_couche → robinet `/map/renouvellement.geojson`, `robinets.py:93`) ; `registre/donnees.py:1199` (copilote_texte_web → `/api/copilote-v2/ask`, `robinets.py:384`).  
Source catalogue la plus proche : aucune : donnée calculée (densifier) et texte LLM web (Copilote dernier recours).  
Millésime : **AUCUN** (pas de ligne `data_sources`, donc ni `source_millesime`, ni `last_sync_at`, ni sentinelle `source_veille`). Dates connues = `created_at` des lignes :


**Mécanisme de mise à jour** : AUCUN MÉCANISME (aucun job du registre `jobs.py`, aucune sentinelle ; réécriture seulement lors d'un geste manuel ou d'un calcul).

**Verdict fraîcheur — LOCAL : INVÉRIFIABLE (pas de millésime ni de catalogue)**  
**Verdict fraîcheur — PROD : INVÉRIFIABLE (idem)**  

## B. Injection

Entrée : `registre/donnees.py:1101` (densifier_couche → robinet `/map/renouvellement.geojson`, `robinets.py:93`) ; `registre/donnees.py:1199` (copilote_texte_web → `/api/copilote-v2/ask`, `robinets.py:384`).  
Lecteurs (fichier:ligne) : `regles/n_densifiables.py:5` ; Copilote v2.  


Étiquette client : **AUCUNE** (la provenance affichée au client ne peut pas nommer une source absente du catalogue).

## C. Doublons

C1. Doublon de source : sans objet (pas de ligne catalogue) — voir « source la plus proche » ci-dessus.  
C2. Doublon de branchement : voir la fiche de la source la plus proche.  

## Verdict de la fiche

**À CORRIGER**

- [propreté] deux données servies au client dont la provenance déclarée est « aucune source » : le texte web du Copilote n'a pas de source citée au catalogue

_Preuves : `spatial_layers`/tables lues le 2026-12-06 (local et prod, lecture seule) ; grep du code `origin/main` ab914ab45._
