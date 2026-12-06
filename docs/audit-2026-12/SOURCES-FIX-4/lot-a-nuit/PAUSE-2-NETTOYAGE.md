# SOURCES-FIX-4 — PAUSE 2 (nettoyage spatial_layers) · 06/12/2026 ~19:30

Base du Mac uniquement. Rien en prod.

## Fait depuis le go « édition IGN »
- water et zone_activite à l'édition 15/09 (3 292 et 5 735 lignes, 0 doublon, 0 commune fausse) ; millésime
  source 17 = « BD TOPO 3.5 — édition du 15/09/2026 (IGN) ».
- Voirie prouvée : géométries distinctes 146 627 → 149 708 ; les 33 000 « distincts » en moins = même
  géométrie, attributs vides/remplis selon l'ingestion. 50 tronçons disparus (tirés parmi les moins
  couverts) comparés au WFS IGN : 50/50 identiques au nouveau contenu (`voirie-echantillon-50.csv`).
  AP0762 = 1 411 m².
- Nettoyage (sauvegarde `spatial_layers_bak_sourcesfix4__20261206_184931`) — 23 kinds propres :
  safer −16 004 doublons / 7 853 communes ; amenite_bpe −2 179 ; pente 66 502 communes ; ocs_ge 672 ;
  cavite 61 ; mvt 35 ; sol_pollue 27 ; sar 37 ; potentiel_foncier 37 ; zone_humide −3 ; plu_gpu_prescription −7.
- `commune_geometrie` posée et remplie : adresses 301 écarts, SIRENE 13, DVF 10, Sitadel 0, Arcep 383.

## Deux corrections faites en route (aucun chiffre ne bouge)
1. **Une seule commune par objet casse les lecteurs « commune = p.commune ».** Avant, un objet à cheval
   existait en une copie par commune ; après dédoublonnage il n'en reste qu'une. 563 parcelles n'avaient plus
   que des ravines étiquetées voisines à moins de 10 m. Lecteurs des couches PHYSIQUES rendus purement
   géométriques (fiche, assemblage, cascade, déclassement, viabilisation, enrichissement). Mesure ancien/nouveau
   code : 0/20 témoins, 0/40 parcelles exposées (`lecteurs-geometriques-sdp-*.json`). Commit fa7a863f0.
2. **26 prescriptions PLU et 2 DPU réétiquetées à tort** (ex. prescription du PLU de Saint-Benoît, partition
   DU_97410, passée à Bras-Panon). Rétablies depuis la sauvegarde.

## Décisions à prendre
**A. 5 kinds dont toutes les pertes sont prouvées fausses** (objets étiquetés d'une commune où leur géométrie
n'est pas) — même règle que ton go water/zone_activite : amenite (5 200 doublons, 5 391 communes),
osm_faux_positif (1 893 / 1 893), qpv (0 / 2), tva_primo (0 / 1), endiguement (0 / 10). → go ?

**B. 4 kinds à « vraie perte » d'étiquette seulement** : la même géométrie copiée une fois par commune
(sup/el10 parc national = 1 géométrie × 23 copies ; trait de côte = 24 copies de chaque objet). Aucune
géométrie ne disparaît ; seule la colonne commune n'en garde qu'une.
- trait_de_cote (23 161 doublons), ens (34), foret_publique (11) : couches physiques, lecteurs désormais
  géométriques → je propose de dédoublonner.
- sup (289) : couche RÉGLEMENTAIRE, la commune dit « servitude listée au GPU de cette commune » ; un lecteur
  (gabarit, AC2) filtre par commune exprès → je propose de NE PAS la toucher.

**C. Trigger v4.5 (même logique que ton §3.3)** : garder la commune du producteur pour les couches
documentaires (plu_gpu_zone, plu_gpu_prescription, dpu, sup, ppr, ppr_etat, zad, ens_preemption,
safer_preemption, zonage_assainissement, peb, scot), sinon la prochaine ingestion PLU réétiquette encore.
Question liée : cavite (61), mvt (35), sol_pollue (27) portent un INSEE Géorisques officiel et ont été
recalculés par la géométrie ; les rétablir comme le §3.3, ou garder la géométrie ?
