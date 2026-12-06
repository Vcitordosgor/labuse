# Fiche F-10 — FANTÔME · Fonds de carte WMTS sans ligne catalogue (Plan IGN v2, Ortho Express 2025, orthos historiques 1950→2023)

**Statut** : aucune ligne `data_sources` (source fantôme au sens du mandat : table ou couche lue par le code ou alimentée par un job, sans ligne catalogue).

## A. Fraîcheur

Entrée / écrivain : `frontend/src/components/map/basemaps.ts:60-79` (BASEMAP_SOURCES : `bm-plan` PLANIGNV2, `bm-ortho-now` Ortho Express RVB 2025, `bm-ortho-1950/2000/2006/2011/2016/2021`), relais `/map/tiles/ortho/…` (`src/labuse/api/tiles.py`).  
Source catalogue la plus proche : fiches 61 (BD ORTHO 2025), 155 (SCAN 50), 156 (EduGéo) ont une ligne ; les 7 fonds ci-dessus n'en ont AUCUNE.  
Millésime : **AUCUN** (pas de ligne `data_sources`, donc ni `source_millesime`, ni `last_sync_at`, ni sentinelle `source_veille`). Dates connues = `created_at` des lignes :


**Mécanisme de mise à jour** : AUCUN MÉCANISME (aucun job du registre `jobs.py`, aucune sentinelle ; réécriture seulement lors d'un geste manuel ou d'un calcul).

**Verdict fraîcheur — LOCAL : INVÉRIFIABLE (pas de millésime ni de catalogue)**  
**Verdict fraîcheur — PROD : INVÉRIFIABLE (idem)**  

## B. Injection

Entrée : `frontend/src/components/map/basemaps.ts:60-79` (BASEMAP_SOURCES : `bm-plan` PLANIGNV2, `bm-ortho-now` Ortho Express RVB 2025, `bm-ortho-1950/2000/2006/2011/2016/2021`), relais `/map/tiles/ortho/…` (`src/labuse/api/tiles.py`).  
Lecteurs (fichier:ligne) : carte (fond) et Remonter le temps (`TEMPS_MILLESIMES` `basemaps.ts:85-99`, `ORTHO_YEARS` :105-109) — exports PDF (plan de situation).  


Étiquette client : **AUCUNE** (la provenance affichée au client ne peut pas nommer une source absente du catalogue).

## C. Doublons

C1. Doublon de source : sans objet (pas de ligne catalogue) — voir « source la plus proche » ci-dessus.  
C2. Doublon de branchement : voir la fiche de la source la plus proche.  

## Verdict de la fiche

**À CORRIGER**

- [propreté] 7 fonds servis au client (dont l'ortho « Actuelle · Ortho Express 2025 » et le Plan IGN) sans provenance ni fraîcheur au catalogue : le label « 2021-2023 » ou « 1950-1965 » n'est vérifié par personne

_Preuves : `spatial_layers`/tables lues le 2026-12-06 (local et prod, lecture seule) ; grep du code `origin/main` ab914ab45._
