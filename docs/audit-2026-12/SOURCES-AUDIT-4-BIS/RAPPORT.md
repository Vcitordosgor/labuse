# SOURCES-AUDIT-4-BIS — rejeu des preuves après SOURCES-FIX-4 (Mac, 07/12/2026 04:18-04:50, lecture seule)

Mêmes requêtes que SOURCES-AUDIT-4 (`scratch/sql/pack_local.sql`, `kinds_fantomes.sql`, `orphelines.sql`, commit
0df353699), même base (Mac), `default_transaction_read_only`, `statement_timeout` 120 s. Sorties brutes :
`pack_local_bis.txt.gz` (19 639 lignes), `fantomes_bis.txt`, `orphelines_bis.txt`. Comparaison ligne à ligne avec
les chiffres « local » des défauts : `COMPARAISON.csv` (script `scripts/sources_fix4_lot_g_rejouer.py`).
4 requêtes sur 930 en erreur, les mêmes qu'à l'audit (types/timeout sur `left(integer)`, sous-requête multiple,
buildarea interrompue) : sans défaut associé.

## Bilan chiffré
**72 mesures chiffrées : 959 844 lignes en défaut à l'audit → 52 749 au rejeu** (−94,5 %).
Doublons stricts de `spatial_layers` : **0** sur tous les kinds traités (batiment 275 020 → 0, voirie 54 288 → 0,
safer 16 004 → 0, ravine, water, amenite, zone_activite, construction_*, osm_faux_positif, amenite_bpe, cimetière,
bassin_versant…). Le reste se range en cinq familles, toutes expliquées :

| famille | défauts | rejeu | pourquoi ce n'est pas un défaut ouvert |
|---|---|---:|---|
| hors contours terrestres | 26, 41, 43, 45, 47, 51, 53, 55, 61, 63, 65, 75, 137 | 3 508 objets (dont pente 3 433) | l'audit compare aux polygones `mvt_communes` ; le rattachement se fait sur les contours IGN. Contre les contours IGN il ne reste **que** des objets en mer / au-delà du trait de côte (0 « autre commune », distance moyenne 0,8 à 475 m) : leur commune est la plus proche, aucune autre ne les revendique |
| `commune_geometrie` ajoutée (décision §3.3) | 22, 39, 58, 110, 132 | 13 / 20 / 120 / 98 / 145 | la colonne `commune` des tables de points reste celle du producteur ; la commune par la géométrie est dans `commune_geometrie` (le test de l'audit lit `commune`) |
| règle producteur | 18, 20, 78, 81, 83, 86, 115, 117, 118, 126, 128 | identique | la commune est celle que l'acte du producteur désigne (PLU, ICPE, BASOL, cavités, DPU) : conservée exprès |
| zéro prouvé / décidé | 23, 24, 97, 98, 103, 106 | identique | doublons DVF = lots d'une même mutation (prouvé) ; `sup` conservé (PAUSE-2 B) ; ortho prouvé |
| prod en PAUSE | 109 | 62 | `pige_prix_historique` : écrivain corrigé, dédoublonnage en E4 |

## Fantômes et orphelines (F-01 → F-11)
- Les 7 kinds fantômes de l'audit sont **déclarés** à leur réservoir : `cdl_intervention`, `zad`+`ens_preemption`
  (gpu_zad_ens), `safer_preemption`, `ppr_etat` (deal_ppr), `pylone`+`poste_transformation` (bd_topo), et datés (G5).
  Restent non déclarés : `plu_gpu_zone__archive_m40` (archive réversible voulue, F-06) et les 2 kinds Saint-André
  présents en prod seulement (F-06, décision a/b/c).
- Tables fabriquées de F-08 : toutes classées (`TABLES_FABRIQUEES` / `TABLES_EXPLOITATION` / réservoir) ;
  `agent_runs`, `mvt_overlays`, `conso_baseline_commune` absentes du Mac, purge prod = E8 (ton geste).
- F-10 : ligne « Fonds de carte IGN en direct » + sonde (ok). F-11 : réservoirs de « Densifier » déclarés.
