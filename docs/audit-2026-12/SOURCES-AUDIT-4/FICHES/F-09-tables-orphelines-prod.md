# Fiche F-09 — FANTÔME · Tables présentes en PROD seulement (`agent_runs`, `fraicheur_controle_nuit`, `mvt_overlays`, `conso_baseline_commune`)

**Statut** : aucune ligne `data_sources` (source fantôme au sens du mandat : table ou couche lue par le code ou alimentée par un job, sans ligne catalogue).

## A. Fraîcheur

Entrée / écrivain : `src/labuse/controle_millesime.py:149-181` (fraicheur_controle_nuit) ; `src/labuse/api/tiles.py` (mvt_overlays) ; `src/labuse/copilote_v2/historique.py` (agent_*) ; `conso_baseline_commune` : AUCUN écrivain dans `src`/`scripts` du commit audité.  
Source catalogue la plus proche : internes (journaux de jobs, tuiles, baseline ZAN).  
Millésime : **AUCUN** (pas de ligne `data_sources`, donc ni `source_millesime`, ni `last_sync_at`, ni sentinelle `source_veille`). Dates connues = `created_at` des lignes :

- table `agent_runs` : local ABSENTE lignes (— Mo) / prod 36 lignes (0 Mo)
- table `fraicheur_controle_nuit` : local ABSENTE lignes (— Mo) / prod 114 lignes (0 Mo)
- table `mvt_overlays` : local ABSENTE lignes (— Mo) / prod 6009 lignes (118 Mo)
- table `conso_baseline_commune` : local ABSENTE lignes (— Mo) / prod 24 lignes (0 Mo)

**Mécanisme de mise à jour** : AUCUN MÉCANISME (aucun job du registre `jobs.py`, aucune sentinelle ; réécriture seulement lors d'un geste manuel ou d'un calcul).

**Verdict fraîcheur — LOCAL : SANS OBJET — 0 ligne en local**  
**Verdict fraîcheur — PROD : INVÉRIFIABLE (idem)**  

## B. Injection

Entrée : `src/labuse/controle_millesime.py:149-181` (fraicheur_controle_nuit) ; `src/labuse/api/tiles.py` (mvt_overlays) ; `src/labuse/copilote_v2/historique.py` (agent_*) ; `conso_baseline_commune` : AUCUN écrivain dans `src`/`scripts` du commit audité.  
Lecteurs (fichier:ligne) : journaux : lus par le dashboard admin/jobs ; `conso_baseline_commune` (24 lignes) : aucun lecteur trouvé dans le code audité.  


Étiquette client : **AUCUNE** (la provenance affichée au client ne peut pas nommer une source absente du catalogue).

## C. Doublons

C1. Doublon de source : sans objet (pas de ligne catalogue) — voir « source la plus proche » ci-dessus.  
C2. Doublon de branchement : voir la fiche de la source la plus proche.  
C3. table `agent_runs` — lignes identiques : local n.v. / prod n.v..  
C3. table `fraicheur_controle_nuit` — lignes identiques : local n.v. / prod n.v..  
C3. table `mvt_overlays` — lignes identiques : local n.v. / prod n.v..  
C3. table `conso_baseline_commune` — lignes identiques : local n.v. / prod n.v..  

## Verdict de la fiche

**À CORRIGER**

- [propreté] écart de schéma local↔prod : 4 tables prod absentes en local (dont `mvt_overlays` 6 009 lignes) ; `conso_baseline_commune` (24 lignes) sans écrivain ni lecteur dans le code = résidu ; `plu_layer_archive` appartient en prod à un autre rôle que le service (count refusé)

_Preuves : `spatial_layers`/tables lues le 2026-12-06 (local et prod, lecture seule) ; grep du code `origin/main` ab914ab45._
