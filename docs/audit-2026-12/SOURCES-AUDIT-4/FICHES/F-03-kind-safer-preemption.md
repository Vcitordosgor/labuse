# Fiche F-03 — FANTÔME · Préemption SAFER dérivée des zones A/N (kind `safer_preemption`)

**Statut** : aucune ligne `data_sources` (source fantôme au sens du mandat : table ou couche lue par le code ou alimentée par un job, sans ligne catalogue).

## A. Fraîcheur

Entrée / écrivain : écrit par `scripts/couverture24_ecritures.py:33` (script, pas un module d'ingestion) ; famille `couverture.py:87` source_id=10 (RPG proxy).  
Source catalogue la plus proche : fiche 10 (RPG) — le réservoir `rpg_proxy_ign` déclare le kind `safer`, pas `safer_preemption`.  
Millésime : **AUCUN** (pas de ligne `data_sources`, donc ni `source_millesime`, ni `last_sync_at`, ni sentinelle `source_veille`). Dates connues = `created_at` des lignes :

- kind `safer_preemption` : local 3146 lignes (created_at 2026-12-01 → 2026-12-01, data_source_id 3) / prod 0 lignes (created_at — → —, data_source_id —)

**Mécanisme de mise à jour** : AUCUN MÉCANISME (aucun job du registre `jobs.py`, aucune sentinelle ; réécriture seulement lors d'un geste manuel ou d'un calcul).

**Verdict fraîcheur — LOCAL : INVÉRIFIABLE (pas de millésime ni de catalogue)**  
**Verdict fraîcheur — PROD : **SANS OBJET — 0 ligne en PROD (couche absente)****  

## B. Injection

Entrée : écrit par `scripts/couverture24_ecritures.py:33` (script, pas un module d'ingestion) ; famille `couverture.py:87` source_id=10 (RPG proxy).  
Lecteurs (fichier:ligne) : `src/labuse/api/servitudes.py:65,68,286` (fiche parcelle).  

Couverture `safer_preemption` (local, colonne commune) : 23/24 communes ; à 0 : Saint-Philippe.

Étiquette client : **AUCUNE** (la provenance affichée au client ne peut pas nommer une source absente du catalogue).

## C. Doublons

C1. Doublon de source : sans objet (pas de ligne catalogue) — voir « source la plus proche » ci-dessus.  
C2. Doublon de branchement : voir la fiche de la source la plus proche.  
C3. kind `safer_preemption` — lignes identiques : local 0 / prod n.v. ; commune ≠ géométrie : local n.v. / prod n.v..  

## Verdict de la fiche

**À CORRIGER**

- [fausse un résultat client] dérivé PLU rattaché par la couverture à la source RPG : provenance trompeuse ; aucune ligne catalogue ni mécanisme
- [fausse un résultat client] PROD : 0 ligne `safer_preemption` (3 146 en local, créées le 01/12/2026) — la fiche prod dit « hors préemption SAFER » pour toute parcelle (`_SANS_CONTROLE_ABSENCE`)

_Preuves : `spatial_layers`/tables lues le 2026-12-06 (local et prod, lecture seule) ; grep du code `origin/main` ab914ab45._
