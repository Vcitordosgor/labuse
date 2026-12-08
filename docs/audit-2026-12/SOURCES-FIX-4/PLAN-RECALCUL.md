# PLAN-RECALCUL — recalcul unique sur le Mac (SOURCES-FIX-4 + PLU-FIX-1), branche `fix/sources-fix-4`

Écrit le 08/12/2026 vers 22:30. **Statut : PAS LANCÉ.** Le préalable disque n'est pas rempli (voir §0), et la
consigne de Vic dit de s'arrêter avant le recalcul et d'expliquer. Aucune écriture en prod.

## 0. Préalable disque — NON REMPLI
- Espace libre sur le volume de la base (`/`, `~/labuse-pgdata`) : **9,4 Gio** au repos (23:15, aucun hook), et 8,2 Gio
  pendant un hook (bases de test). Vic l'estimait à environ 14 Go. Il n'y a aucun disque externe.
- Sauvegardes nécessaires pour les tables recalculées sur place (§2) : **environ 2,5 Go**, ce qui laisse environ 6,9 Go
  libres. C'est **sous le plancher de 8 Go**, avant même tout calcul.
- Le calcul AJOUTE ensuite un nouveau run à côté du run servi (cascade et scoring) : **environ 6,5 à 7 Go**, d'après
  la taille d'un run existant : `dryrun_cascade_results` 4,1 Go pour 21 M lignes, `score_labuse` 1,9 Go par run,
  `parcel_p_score_v2` 0,54 Go par run, plus le résiduel, `dryrun_parcel_evaluations` et le WAL. Le disque tomberait
  sous 1 Go : risque de saturation de PostgreSQL (règle : ne jamais arrêter ni relancer Postgres).

### Ce qui libérerait la place (décision de Vic : ce sont des suppressions)
| quoi | gain | remarque |
|---|---:|---|
| runs NON servis dans les tables de run : `score_labuse` q_v19 (433 229 lignes), `parcel_p_score_v2` q_v19 + q_v21, cascade `q_v21_sources` (61 324 lignes, partiel) | ~3 Go réutilisables | `DELETE` puis `VACUUM` simple : la place est réutilisée par le nouveau run, sans que les fichiers grossissent ni qu'il faille un `VACUUM FULL`. Le run servi (q_v20 / q_v19_sources, résiduel 17) n'est pas touché. |
| `cascade_results` (table historique sans libellé de run, évaluations du 17/10 au 15/11) | 3,8 Go | à vérifier : est-elle encore lue ? |
| 64 tables de sauvegarde `*_bak_*` dans `labuse` | 2,3 Go | dont `spatial_layers_bak_sourcesfix4_bdtopo__20261206_160940` (718 Mo), `…couv24_f2` (525 Mo), `…couv24` (453 Mo) |
| base `labuse_scanfix` | 2,1 Go | base de travail de COUVERTURE-24 |
| fichiers du Mac hors base | ? | non inventoriés |

Avec la première ligne (runs non servis) et les 3 plus grosses sauvegardes, il resterait environ 9,4 − 2,5 + 1,7 = 8,6 Go libres
avant le calcul, et le nouveau run occuperait en grande partie la place rendue. Pour garder 8 Go libres **pendant**
tout le calcul, il faut aussi la base `labuse_scanfix` ou `cascade_results`.

## 1. Tables calculées périmées (inventaire)
Sources : `lot-a-nuit/TABLES-DERIVEES-BATI.md` (bâti BD TOPO dédoublonné, SOURCES-FIX-4) et
`reports/plu-fix-1/MESURE.md` (zone servie D2/D3, hauteur générique D1). S'y ajoute la bande littorale 2018 (fiche
seulement : aucune table pré-calculée ne lit `trait_de_cote` hors cascade).

| table | lignes (Mac) | taille | périmée par | reconstruction |
|---|---:|---:|---|---|
| `parcel_zone_plu` (+ `_version`) | 430 320 | 40 Mo | PLU D2/D3 (190 zones, signature) | `api.tiles.build_parcel_zone_plu` (DROP/CREATE) |
| `parcel_viabilisation` | 434 582 | 105 Mo | zone_fam (PLU), bâti | `labuse viabilisation` |
| `p_model_bati` → `p_model_static` → `p_model_ext_dataset` | 330 k / 433 k / 4,3 M | 26 / 108 / 1 571 Mo | bâti, zone | `build_dataset.build_all` |
| `parcel_filtre_bati` | 294 865 | 64 Mo | bâti | `scripts/bascule_m28.py` |
| `parcel_bati_revele` | 16 142 | 5 Mo | bâti | `scripts/bascule_bati_revele.py` |
| `commune_pau` / `parcel_pau` | 2 656 | 1 Mo | bâti | `labuse rnu-pau` |
| `parcel_au_statut` | 10 537 | 7 Mo | bâti, zone | `labuse compute-au-ouverture` |
| `parcel_v_score` | 431 663 | 116 Mo | bâti (« terrain nu ») | `labuse score-v-compute` |
| `parcel_residuel_runs` | 866 458 (runs 17, 18) | 178 Mo | hauteur 9 m (PLU D1), bâti | `labuse compute-residuel --ile --new-run` (NOUVEAU run_seq, **non servi**) |
| `parcel_blocs` / `parcel_bloc_membres` | 11 181 / 60 640 | 7 / 21 Mo | colonne zone | `labuse blocs-build` |
| `parcel_renouvellement` | 55 991 | 13 Mo | zone_plu, étage 0 | `labuse renouv` |
| cascade `dryrun_*` + `parcel_p_score_v2` + `score_labuse` | nouveau run | ~6,5 Go | tout | `labuse flux-run --label q_v22_recalc` puis `labuse score-labuse --run q_v22_recalc` (**nouveau run, non servi**) |
| `mvt_parcels` / `mvt_tile_cache` | 432 591 / 421 | 251 / 81 Mo | zone_lib/zone_fam | `labuse build-mvt --label q_v20` (label SERVI : on rafraîchit les colonnes de zone sans changer de run) ; purge du cache de tuiles |
| `rnb_rattachement_bdtopo`, `parcel_bati_emprise`, `parcel_emprise_bdtopo` | — | — | bâti | déjà rafraîchies par la nuit lot A (`derives()`) |
| `fiche_cache` / `commune_contexte_cache` | 179 / 24 | 7 Mo | tout | `DELETE` (cache) |
| hors classement : `division_or_candidates`, `parcel_solar.azimut_bati_deg`, `parcel_terrain.pente_non_batie_deg`, `toiture_lidar` | — | — | bâti | après le reste, si le temps le permet |

## 2. Ordre, durée estimée, sauvegarde
Chaque étape suit la même règle : deux contrôles `ps` sans hook, `statement_timeout` posé, sauvegarde
`CREATE TABLE <t>_bak_recalc__AAAAMMJJ_HHMMSS AS …` avant tout remplacement sur place, journal par étape.

| # | étape | durée estimée (Mac) | sauvegarde |
|---|---|---|---|
| 1 | `parcel_zone_plu` (règle de zone servie) | 5–10 min | 40 Mo |
| 2 | `parcel_viabilisation` | 20–30 min | 105 Mo |
| 3 | `p_model_*` (`build_all`) | 45–90 min | 1,7 Go (dont `p_model_ext_dataset` 1,57 Go) |
| 4 | bâti dérivé : filtre, révélé, PAU, AU, V-score | 30–60 min | 0,2 Go |
| 5 | résiduel : nouveau run_seq, non servi | 1–2 h | aucune (ajout) |
| 6 | blocs, renouvellement | 10–20 min | 40 Mo |
| 7 | **classement en dernier** : `flux-run` (cascade 24 communes + scoring), puis `score-labuse`, nouveau label `q_v22_recalc` | 4–6 h (environ 4 h sur le serveur) | aucune (ajout) |
| 8 | `build-mvt --label q_v20`, purge des tuiles, `fiche_cache`, `commune_contexte_cache` | 15–30 min | 0,25 Go |

Total : environ 7 à 10 h, une nuit entière. **Le run servi ne change pas**, ni sur le Mac (manifeste : scoring q_v20,
cascade q_v19_sources, résiduel 17) ni en prod : aucun `residuel-serve`, aucun `golden promote`, aucun `calcul-nuit`
(ce job promeut seul si ses contrôles sont verts).

## 3. Contrôles prévus à la fin
- Suite de cohérence complète et les 20 témoins (valeurs avant/après, arrêt sur un chiffre qui bouge sans raison prévue).
- Mesure du PLU rejouée (`reports/plu-fix-1/mesure_zone.py` + `regles.py`) : 19 988 parcelles attendues ;
  Saint-Benoît sans capacité chiffrée et sans « SDP restante » issue de l'ancien 9 m (dans le nouveau run résiduel).
- Les 294 parcelles du littoral (`vic-0812/mesure-prod/resultat.json`) : dans le **nouveau** run (résiduel et score),
  plus de 0 quand la fiche donne un chiffre.
  **Réserve** : la liste et le classement SERVIS lisent le run servi, qu'on ne change pas. Ils resteront à 0 jusqu'à
  ta bascule.
