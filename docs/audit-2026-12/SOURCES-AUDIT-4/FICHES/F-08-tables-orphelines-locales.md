# Fiche F-08 — FANTÔME · Tables sans ligne catalogue ni réservoir (locales et communes)

**Statut** : aucune ligne `data_sources` (source fantôme au sens du mandat : table ou couche lue par le code ou alimentée par un job, sans ligne catalogue).

## A. Fraîcheur

Entrée / écrivain : `faisabilite/viabilisation_build.py:82-345` (parcel_bati_emprise, parcel_viabilisation_meta) ; `scripts/bascule_2026_labuse.py:204` (parcelle_pm_droit) ; `scripts/mesure_couverture_plu_outil_plu_fix_1.py:61` (plu_couverture) ; `controle_plu.py:453-687` (plu_veille_etat, plu_recalibrage, plu_layer_archive) ; `implantation/revisions.py:31` ; `scoring/scenarios_v2_persist.py:28` (parcel_scenario_v2_runs) ; `pige/banc_estimer.py:669` (estimer3_precision) ; `api/exposition_commune.py:15` ; `communes_contours` et `parcel_emprise_bdtopo` : AUCUN écrivain trouvé.  
Source catalogue la plus proche : tables FABRIQUÉES (calculs internes) ou caches : hors `data_sources` par nature, mais hors `TABLES_FABRIQUEES`/`TABLES_EXPLOITATION` du registre pour celles listées ici (vérifié `registre/tables.py`).  
Millésime : **AUCUN** (pas de ligne `data_sources`, donc ni `source_millesime`, ni `last_sync_at`, ni sentinelle `source_veille`). Dates connues = `created_at` des lignes :

- table `parcel_bati_emprise` : local 37465 lignes (6 Mo) / prod ABSENTE lignes (— Mo)
- table `parcel_bati_emprise_meta` : local 1 lignes (0 Mo) / prod ABSENTE lignes (— Mo)
- table `parcel_emprise_bdtopo` : local 431663 lignes (42 Mo) / prod ABSENTE lignes (— Mo)
- table `parcel_viabilisation_meta` : local 1 lignes (0 Mo) / prod ABSENTE lignes (— Mo)
- table `parcelle_pm_droit` : local 178224 lignes (92 Mo) / prod ABSENTE lignes (— Mo)
- table `plu_couverture` : local 21 lignes (0 Mo) / prod ABSENTE lignes (— Mo)
- table `plu_layer_archive` : local 2584 lignes (18 Mo) / prod NON VÉRIFIÉ (permission refusée au rôle de service) lignes (15 Mo)
- table `plu_recalibrage` : local 2 lignes (0 Mo) / prod 0 lignes (0 Mo)
- table `plu_veille_etat` : local 24 lignes (0 Mo) / prod 24 lignes (0 Mo)
- table `etude_revisions` : local 85 lignes (3 Mo) / prod 9 lignes (0 Mo)
- table `parcel_scenario_v2_runs` : local 866458 lignes (904 Mo) / prod 1732916 lignes (1065 Mo)
- table `estimer3_precision` : local 74 lignes (0 Mo) / prod 74 lignes (0 Mo)
- table `estimer_precision_calibration` : local 19 lignes (0 Mo) / prod 27 lignes (0 Mo)
- table `commune_exposition_cache` : local 24 lignes (0 Mo) / prod 24 lignes (0 Mo)
- table `communes_contours` : local 24 lignes (0 Mo) / prod ABSENTE lignes (— Mo)

**Mécanisme de mise à jour** : AUCUN MÉCANISME (aucun job du registre `jobs.py`, aucune sentinelle ; réécriture seulement lors d'un geste manuel ou d'un calcul).

**Verdict fraîcheur — LOCAL : INVÉRIFIABLE (pas de millésime ni de catalogue)**  
**Verdict fraîcheur — PROD : INVÉRIFIABLE (idem)**  

## B. Injection

Entrée : `faisabilite/viabilisation_build.py:82-345` (parcel_bati_emprise, parcel_viabilisation_meta) ; `scripts/bascule_2026_labuse.py:204` (parcelle_pm_droit) ; `scripts/mesure_couverture_plu_outil_plu_fix_1.py:61` (plu_couverture) ; `controle_plu.py:453-687` (plu_veille_etat, plu_recalibrage, plu_layer_archive) ; `implantation/revisions.py:31` ; `scoring/scenarios_v2_persist.py:28` (parcel_scenario_v2_runs) ; `pige/banc_estimer.py:669` (estimer3_precision) ; `api/exposition_commune.py:15` ; `communes_contours` et `parcel_emprise_bdtopo` : AUCUN écrivain trouvé.  
Lecteurs (fichier:ligne) : aucun lecteur hors leur module écrivain (grep `lecteurs.json` : 0 catégorie client) — `parcel_scenario_v2_runs` : 870 749 lignes local / 1 730 532 prod (journal de runs).  


Étiquette client : **AUCUNE** (la provenance affichée au client ne peut pas nommer une source absente du catalogue).

## C. Doublons

C1. Doublon de source : sans objet (pas de ligne catalogue) — voir « source la plus proche » ci-dessus.  
C2. Doublon de branchement : voir la fiche de la source la plus proche.  
C3. table `parcel_bati_emprise` — lignes identiques : local n.v. / prod n.v..  
C3. table `parcel_bati_emprise_meta` — lignes identiques : local n.v. / prod n.v..  
C3. table `parcel_emprise_bdtopo` — lignes identiques : local n.v. / prod n.v..  
C3. table `parcel_viabilisation_meta` — lignes identiques : local n.v. / prod n.v..  
C3. table `parcelle_pm_droit` — lignes identiques : local n.v. / prod n.v..  
C3. table `plu_couverture` — lignes identiques : local n.v. / prod n.v..  
C3. table `plu_layer_archive` — lignes identiques : local n.v. / prod n.v..  
C3. table `plu_recalibrage` — lignes identiques : local n.v. / prod n.v..  
C3. table `plu_veille_etat` — lignes identiques : local n.v. / prod n.v..  
C3. table `etude_revisions` — lignes identiques : local n.v. / prod n.v..  
C3. table `parcel_scenario_v2_runs` — lignes identiques : local n.v. / prod n.v..  
C3. table `estimer3_precision` — lignes identiques : local n.v. / prod n.v..  
C3. table `estimer_precision_calibration` — lignes identiques : local n.v. / prod n.v..  
C3. table `commune_exposition_cache` — lignes identiques : local n.v. / prod n.v..  
C3. table `communes_contours` — lignes identiques : local n.v. / prod n.v..  

## Verdict de la fiche

**À CORRIGER**

- [propreté] tables fabriquées non inventoriées au registre : impossible de dire au client d'où vient `parcel_bati_emprise` (37 465 lignes locales) ni de les purger en confiance ; `parcel_scenario_v2_runs` grossit sans lecteur

_Preuves : `spatial_layers`/tables lues le 2026-12-06 (local et prod, lecture seule) ; grep du code `origin/main` ab914ab45._
