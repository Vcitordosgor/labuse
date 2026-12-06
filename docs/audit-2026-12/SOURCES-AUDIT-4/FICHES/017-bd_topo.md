# Fiche 17 — BD TOPO IGN

**Statut** `connecte` · **slug réservoir** `bd_topo` · **catégorie** topographie · **producteur déclaré** IGN / Géoplateforme · **accès** WFS/téléchargement
URL documentation : https://geoservices.ign.fr/bdtopo  
URL endpoint : https://data.geopf.fr/wfs/ows  
Nature registre : `propre` · tables déclarées : `spatial_layers` · couches (kind) : `batiment`, `voirie`, `water`, `ravine`, `cimetiere`, `construction_lineaire`, `construction_surfacique`, `zone_activite`, `bassin_versant`, `axe_structurant`, `ligne_ht`

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | BD TOPO V3 — édition non datée ; Saint-Paul | BD TOPO IGN D974 — édition du 15/09/2026 (13 thèmes) |
| horizon de la donnée (`source_horizon_at`) | — | 2026-09-15 |
| dernière ingestion (`last_sync_at`) | 2026-12-05 11:30:10 | 2026-11-26 23:05:14 |
| mode de remplissage / cadence prévue chez nous | one_shot / — (365 j) | one_shot / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `spatial_layers kind=batiment` created_at min/max = 2026-06-28 / 2026-12-05<br>`spatial_layers kind=voirie` created_at min/max = 2026-06-28 / 2026-12-05<br>`spatial_layers kind=water` created_at min/max = 2026-06-28 / 2026-12-05<br>`spatial_layers kind=ravine` created_at min/max = 2026-06-28 / 2026-12-01<br>`spatial_layers kind=cimetiere` created_at min/max = 2026-09-14 / 2026-09-14<br>`spatial_layers kind=construction_lineaire` created_at min/max = 2026-09-14 / 2026-09-14<br>`spatial_layers kind=construction_surfacique` created_at min/max = 2026-09-14 / 2026-09-14<br>`spatial_layers kind=zone_activite` created_at min/max = 2026-09-14 / 2026-09-14<br>`spatial_layers kind=bassin_versant` created_at min/max = 2026-09-14 / 2026-09-14<br>`spatial_layers kind=axe_structurant` created_at min/max = 2026-10-11 / 2026-10-11<br>`spatial_layers kind=ligne_ht` created_at min/max = 2026-10-11 / 2026-10-11 | `spatial_layers kind=batiment` created_at min/max = 2026-06-28 / 2026-11-26<br>`spatial_layers kind=voirie` created_at min/max = 2026-06-28 / 2026-11-26<br>`spatial_layers kind=water` created_at min/max = 2026-06-28 / 2026-11-26<br>`spatial_layers kind=ravine` created_at min/max = 2026-06-28 / 2026-11-26<br>`spatial_layers kind=cimetiere` created_at min/max = 2026-09-14 / 2026-11-26<br>`spatial_layers kind=construction_lineaire` created_at min/max = 2026-09-14 / 2026-11-26<br>`spatial_layers kind=construction_surfacique` created_at min/max = 2026-09-14 / 2026-11-26<br>`spatial_layers kind=zone_activite` created_at min/max = 2026-09-14 / 2026-11-26<br>`spatial_layers kind=bassin_versant` created_at min/max = 2026-09-14 / 2026-09-14<br>`spatial_layers kind=axe_structurant` created_at min/max = 2026-10-11 / 2026-11-26<br>`spatial_layers kind=ligne_ht` created_at min/max = 2026-10-11 / 2026-11-26 |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : BD TOPO 3.5 La Réunion édition 2026-09-15 (BDTOPO_3-5_TOUSTHEMES_SHP_RGR92UTM40S_D974_2026-09-15, publiée le 2026-10-05), jeu national data.gouv last_modified 2026-11-12  
Date/millésime publié : 2026-09-15 · Cadence du producteur : trimestrielle (frequency quarterly sur data.gouv)  
Preuve : https://data.geopf.fr/telechargement/resource/BDTOPO?zone=D974&page=4 + https://www.data.gouv.fr/api/1/datasets/bd-topo-r/ + https://data.geopf.fr/wfs/ows?SERVICE=WFS&REQUEST=GetCapabilities&VERSION=2.0.0  
Lu sur la page : Flux IGN page 4/4 : « BDTOPO_3-5_TOUSTHEMES_SHP_RGR92UTM40S_D974_2026-09-15 » editionDate 2026-09-15 updated 2026-10-05T14:59:00+01:00 , data.gouv : description « La BD TOPO® version 3.5 contient une description vectorielle 3D », last_modified 2026-11-12, frequency quarterly , WFS répond (updateSequence 5980, espace de noms BDTOPO_V3) sans date d'édition de couche , geoservices.ign.fr/bdtopo redirige 301 vers cartes.gouv.fr

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `api`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 2026-11-12T00:00:00+00:00 », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `ok` ; ingestion ONE-SHOT à la main (`labuse ingest-…`), aucune relance planifiée.

**Verdict fraîcheur — LOCAL : INVÉRIFIABLE — édition non enregistrée (« non datée ; Saint-Paul »)**  
**Verdict fraîcheur — PROD : À JOUR (édition 15/09/2026 = dernière édition IGN D974, publiée le 05/10/2026)**  
**Écart local ↔ prod** : millésime : local « BD TOPO V3 — édition non datée ; Saint-Paul » ≠ prod « BD TOPO IGN D974 — édition du 15/09/2026 (13 thèmes) »; horizon : local « — » ≠ prod « 2026-09-15 »; last_sync : local « 2026-12-05 11:30:10.950424+04 » ≠ prod « 2026-11-26 23:05:14.278086+04 »; kind `batiment` : 823534 lignes local / 857756 prod; kind `voirie` : 236846 lignes local / 242592 prod; kind `water` : 6128 lignes local / 6169 prod; kind `ravine` : 13321 lignes local / 12783 prod; kind `construction_lineaire` : 6719 lignes local / 6783 prod; kind `zone_activite` : 9020 lignes local / 9140 prod; kind `bassin_versant` : 150 lignes local / 136 prod; kind `axe_structurant` : 3481 lignes local / 3515 prod; kind `ligne_ht` : 48 lignes local / 51 prod.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : couche `batiment` → `src/labuse/ingestion/layers_ingest.py` KIND_SOURCE (source déclarée « BD TOPO IGN »); couche `voirie` → `src/labuse/ingestion/layers_ingest.py` KIND_SOURCE (source déclarée « BD TOPO IGN »); couche `water` → `src/labuse/ingestion/layers_ingest.py` KIND_SOURCE (source déclarée « BD TOPO IGN »); couche `ravine` → `src/labuse/ingestion/layers_ingest.py` KIND_SOURCE (source déclarée « BD TOPO IGN »); couche `cimetiere` → `src/labuse/ingestion/layers_ingest.py` KIND_SOURCE (source déclarée « BD TOPO IGN »); couche `construction_lineaire` → `src/labuse/ingestion/layers_ingest.py` KIND_SOURCE (source déclarée « BD TOPO IGN »); couche `construction_surfacique` → `src/labuse/ingestion/layers_ingest.py` KIND_SOURCE (source déclarée « BD TOPO IGN »); couche `zone_activite` → `src/labuse/ingestion/layers_ingest.py` KIND_SOURCE (source déclarée « BD TOPO IGN »); couche `bassin_versant` → `src/labuse/ingestion/layers_ingest.py` KIND_SOURCE (source déclarée « BD TOPO IGN »); couche `axe_structurant` → `src/labuse/ingestion/layers_ingest.py` KIND_SOURCE (source déclarée « BD TOPO IGN »); couche `ligne_ht` → `src/labuse/ingestion/layers_ingest.py` KIND_SOURCE (source déclarée « BD TOPO IGN »).
URL/fichier appelé : https://data.geopf.fr/wfs/ows. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `spatial_layers kind=batiment` | 823534 | 857756 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=17 |
| `spatial_layers kind=voirie` | 236846 | 242592 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=17 |
| `spatial_layers kind=water` | 6128 | 6169 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=17 |
| `spatial_layers kind=ravine` | 13321 | 12783 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=17 |
| `spatial_layers kind=cimetiere` | 164 | 164 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=17 |
| `spatial_layers kind=construction_lineaire` | 6719 | 6783 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=17 |
| `spatial_layers kind=construction_surfacique` | 305 | 305 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=17 |
| `spatial_layers kind=zone_activite` | 9020 | 9140 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=17 |
| `spatial_layers kind=bassin_versant` | 150 | 136 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=17 |
| `spatial_layers kind=axe_structurant` | 3481 | 3515 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=17 |
| `spatial_layers kind=ligne_ht` | 48 | 51 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=17 |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=17) : **ile**
- `kind:axe_structurant` (clé : géométrie ∩ contour communal) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons *faible* | 6 | 6 | | Bras-Panon | 32 | 32 |
  | Entre-Deux **0** | 0 | 0 | | L'Étang-Salé | 46 | 46 |
  | Petite-Île | 89 | 89 | | La Plaine-des-Palmistes | 132 | 139 |
  | Le Port | 334 | 336 | | La Possession | 57 | 57 |
  | Saint-André | 42 | 43 | | Saint-Benoît | 346 | 366 |
  | Saint-Denis | 374 | 376 | | Saint-Joseph | 302 | 302 |
  | Saint-Leu | 151 | 151 | | Saint-Louis | 42 | 42 |
  | Saint-Paul | 233 | 233 | | Saint-Pierre | 241 | 241 |
  | Saint-Philippe | 193 | 195 | | Sainte-Marie | 92 | 92 |
  | Sainte-Rose | 308 | 309 | | Sainte-Suzanne | 69 | 69 |
  | Salazie **0** | 0 | 0 | | Le Tampon | 394 | 393 |
  | Les Trois-Bassins | 30 | 30 | | Cilaos **0** | 0 | 0 |
  Communes à 0 (3) : Entre-Deux, Salazie, Cilaos — aucune attente par commune déclarée pour cette couche dans FAMILLES : pour information, pas un défaut retenu.

- `kind:bassin_versant` (clé : géométrie ∩ contour communal) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 28 | 26 | | Bras-Panon | 23 | 21 |
  | Entre-Deux | 31 | 27 | | L'Étang-Salé | 16 | 14 |
  | Petite-Île | 13 | 13 | | La Plaine-des-Palmistes | 22 | 20 |
  | Le Port | 14 | 14 | | La Possession | 37 | 33 |
  | Saint-André | 27 | 26 | | Saint-Benoît | 68 | 61 |
  | Saint-Denis | 30 | 27 | | Saint-Joseph | 47 | 41 |
  | Saint-Leu | 22 | 20 | | Saint-Louis | 29 | 26 |
  | Saint-Paul | 38 | 35 | | Saint-Pierre | 24 | 21 |
  | Saint-Philippe | 7 | 5 | | Sainte-Marie | 27 | 24 |
  | Sainte-Rose | 28 | 26 | | Sainte-Suzanne | 27 | 24 |
  | Salazie | 65 | 60 | | Le Tampon | 44 | 39 |
  | Les Trois-Bassins | 29 | 26 | | Cilaos | 65 | 57 |

- `kind:batiment` (clé : colonne commune (jointure géométrique non aboutie en 120 s)) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 18077 | 18972 | | Bras-Panon | 14272 | 14977 |
  | Entre-Deux | 46493 | 49147 | | L'Étang-Salé | 20407 | 21327 |
  | Petite-Île | 17222 | 17973 | | La Plaine-des-Palmistes | 7618 | 8067 |
  | Le Port | 15828 | 16877 | | La Possession | 42217 | 44282 |
  | Saint-André | 50910 | 53442 | | Saint-Benoît | 34683 | 36344 |
  | Saint-Denis | 61522 | 62871 | | Saint-Joseph | 25454 | 27246 |
  | Saint-Leu | 35339 | 37752 | | Saint-Louis | 41031 | 42317 |
  | Saint-Paul | 90009 | 90009 | | Saint-Pierre | 119094 | 123472 |
  | Saint-Philippe | 4512 | 4731 | | Sainte-Marie | 48795 | 50277 |
  | Sainte-Rose | 6229 | 6585 | | Sainte-Suzanne | 28794 | 30378 |
  | Salazie | 7410 | 7658 | | Le Tampon | 74136 | 78402 |
  | Les Trois-Bassins | 7898 | 8883 | | Cilaos | 5584 | 5767 |

- `kind:cimetiere` (clé : géométrie ∩ contour communal) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 6 | 6 | | Bras-Panon | 6 | 6 |
  | Entre-Deux | 4 | 4 | | L'Étang-Salé | 5 | 5 |
  | Petite-Île | 4 | 4 | | La Plaine-des-Palmistes | 4 | 4 |
  | Le Port | 7 | 7 | | La Possession | 14 | 14 |
  | Saint-André | 4 | 4 | | Saint-Benoît | 2 | 2 |
  | Saint-Denis | 23 | 23 | | Saint-Joseph | 7 | 7 |
  | Saint-Leu | 11 | 11 | | Saint-Louis | 4 | 4 |
  | Saint-Paul | 16 | 16 | | Saint-Pierre | 9 | 9 |
  | Saint-Philippe | 3 | 3 | | Sainte-Marie | 7 | 7 |
  | Sainte-Rose | 2 | 2 | | Sainte-Suzanne | 3 | 3 |
  | Salazie | 5 | 5 | | Le Tampon | 17 | 17 |
  | Les Trois-Bassins | 2 | 2 | | Cilaos | 4 | 4 |

- `kind:construction_lineaire` (clé : géométrie ∩ contour communal) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 232 | 232 | | Bras-Panon | 152 | 156 |
  | Entre-Deux | 65 | 65 | | L'Étang-Salé | 116 | 116 |
  | Petite-Île | 112 | 112 | | La Plaine-des-Palmistes | 357 | 367 |
  | Le Port | 148 | 148 | | La Possession | 198 | 198 |
  | Saint-André | 150 | 153 | | Saint-Benoît | 353 | 357 |
  | Saint-Denis | 623 | 639 | | Saint-Joseph | 212 | 212 |
  | Saint-Leu | 489 | 489 | | Saint-Louis | 426 | 426 |
  | Saint-Paul | 873 | 874 | | Saint-Pierre | 287 | 287 |
  | Saint-Philippe | 85 | 85 | | Sainte-Marie | 187 | 198 |
  | Sainte-Rose | 174 | 188 | | Sainte-Suzanne | 143 | 143 |
  | Salazie | 252 | 253 | | Le Tampon | 551 | 551 |
  | Les Trois-Bassins | 288 | 288 | | Cilaos | 315 | 315 |

- `kind:construction_surfacique` (clé : géométrie ∩ contour communal) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 6 | 6 | | Bras-Panon | 6 | 6 |
  | Entre-Deux **0** | 0 | 0 | | L'Étang-Salé | 20 | 20 |
  | Petite-Île | 4 | 4 | | La Plaine-des-Palmistes | 2 | 2 |
  | Le Port | 7 | 7 | | La Possession | 10 | 10 |
  | Saint-André | 6 | 6 | | Saint-Benoît | 6 | 7 |
  | Saint-Denis | 58 | 58 | | Saint-Joseph | 4 | 4 |
  | Saint-Leu | 41 | 41 | | Saint-Louis | 14 | 14 |
  | Saint-Paul | 40 | 39 | | Saint-Pierre | 21 | 21 |
  | Saint-Philippe | 1 | 1 | | Sainte-Marie | 28 | 28 |
  | Sainte-Rose | 2 | 2 | | Sainte-Suzanne | 24 | 24 |
  | Salazie **0** | 0 | 0 | | Le Tampon | 14 | 14 |
  | Les Trois-Bassins | 14 | 14 | | Cilaos **0** | 0 | 0 |
  Communes à 0 (3) : Entre-Deux, Salazie, Cilaos — aucune attente par commune déclarée pour cette couche dans FAMILLES : pour information, pas un défaut retenu.

- `kind:ligne_ht` (clé : géométrie ∩ contour communal) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 1 | 1 | | Bras-Panon | 2 | 2 |
  | Entre-Deux | 2 | 2 | | L'Étang-Salé | 1 | 1 |
  | Petite-Île | 1 | 1 | | La Plaine-des-Palmistes | 2 | 2 |
  | Le Port | 4 | 4 | | La Possession | 2 | 2 |
  | Saint-André | 6 | 6 | | Saint-Benoît | 14 | 17 |
  | Saint-Denis | 14 | 14 | | Saint-Joseph | 1 | 1 |
  | Saint-Leu | 3 | 3 | | Saint-Louis | 4 | 4 |
  | Saint-Paul | 3 | 3 | | Saint-Pierre | 7 | 7 |
  | Saint-Philippe **0** | 0 | 0 | | Sainte-Marie | 7 | 7 |
  | Sainte-Rose | 2 | 2 | | Sainte-Suzanne | 4 | 4 |
  | Salazie **0** | 0 | 0 | | Le Tampon | 2 | 2 |
  | Les Trois-Bassins | 3 | 3 | | Cilaos **0** | 0 | 0 |
  Communes à 0 (3) : Saint-Philippe, Salazie, Cilaos — aucune attente par commune déclarée pour cette couche dans FAMILLES : pour information, pas un défaut retenu.

- `kind:ravine` (clé : géométrie ∩ contour communal) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 222 | 222 | | Bras-Panon | 1130 | 1117 |
  | Entre-Deux | 192 | 192 | | L'Étang-Salé | 190 | 190 |
  | Petite-Île | 217 | 217 | | La Plaine-des-Palmistes | 567 | 576 |
  | Le Port | 46 | 51 | | La Possession | 1401 | 1395 |
  | Saint-André | 283 | 295 | | Saint-Benoît | 1477 | 1484 |
  | Saint-Denis | 1210 | 1212 | | Saint-Joseph | 745 | 655 |
  | Saint-Leu | 614 | 613 | | Saint-Louis | 592 | 627 |
  | Saint-Paul | 1201 | 1205 | | Saint-Pierre | 323 | 333 |
  | Saint-Philippe | 564 | 41 | | Sainte-Marie | 549 | 552 |
  | Sainte-Rose | 347 | 352 | | Sainte-Suzanne | 404 | 404 |
  | Salazie | 987 | 984 | | Le Tampon | 490 | 488 |
  | Les Trois-Bassins | 242 | 242 | | Cilaos | 568 | 568 |

- `kind:voirie` (clé : colonne commune (jointure géométrique non aboutie en 120 s)) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 6063 | 6242 | | Bras-Panon | 7744 | 7862 |
  | Entre-Deux | 8804 | 8976 | | L'Étang-Salé | 6986 | 7159 |
  | Petite-Île | 6585 | 6650 | | La Plaine-des-Palmistes | 3178 | 3333 |
  | Le Port | 5221 | 5434 | | La Possession | 13730 | 12262 |
  | Saint-André | 13264 | 13719 | | Saint-Benoît | 14921 | 15214 |
  | Saint-Denis | 13638 | 13876 | | Saint-Joseph | 8907 | 9161 |
  | Saint-Leu | 11815 | 12282 | | Saint-Louis | 9019 | 9220 |
  | Saint-Paul | 19880 | 24201 | | Saint-Pierre | 25948 | 26310 |
  | Saint-Philippe | 2591 | 2640 | | Sainte-Marie | 12745 | 12978 |
  | Sainte-Rose | 6945 | 7013 | | Sainte-Suzanne | 10884 | 11186 |
  | Salazie | 2897 | 2779 | | Le Tampon | 17347 | 17859 |
  | Les Trois-Bassins | 5375 | 3858 | | Cilaos | 2359 | 2378 |

- `kind:water` (clé : géométrie ∩ contour communal) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 37 | 37 | | Bras-Panon | 526 | 531 |
  | Entre-Deux | 170 | 170 | | L'Étang-Salé | 84 | 84 |
  | Petite-Île | 66 | 69 | | La Plaine-des-Palmistes | 278 | 275 |
  | Le Port | 35 | 38 | | La Possession | 301 | 303 |
  | Saint-André | 233 | 235 | | Saint-Benoît | 709 | 720 |
  | Saint-Denis | 359 | 362 | | Saint-Joseph | 237 | 239 |
  | Saint-Leu | 381 | 385 | | Saint-Louis | 352 | 354 |
  | Saint-Paul | 687 | 691 | | Saint-Pierre | 262 | 262 |
  | Saint-Philippe | 19 | 19 | | Sainte-Marie | 226 | 221 |
  | Sainte-Rose | 185 | 183 | | Sainte-Suzanne | 179 | 185 |
  | Salazie | 318 | 318 | | Le Tampon | 695 | 699 |
  | Les Trois-Bassins | 241 | 240 | | Cilaos | 242 | 249 |

- `kind:zone_activite` (clé : géométrie ∩ contour communal) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 262 | 262 | | Bras-Panon | 272 | 278 |
  | Entre-Deux | 112 | 112 | | L'Étang-Salé | 125 | 125 |
  | Petite-Île | 168 | 168 | | La Plaine-des-Palmistes | 317 | 336 |
  | Le Port | 239 | 242 | | La Possession | 426 | 424 |
  | Saint-André | 416 | 426 | | Saint-Benoît | 409 | 409 |
  | Saint-Denis | 1218 | 1264 | | Saint-Joseph | 290 | 294 |
  | Saint-Leu | 311 | 310 | | Saint-Louis | 516 | 520 |
  | Saint-Paul | 795 | 791 | | Saint-Pierre | 722 | 723 |
  | Saint-Philippe | 101 | 101 | | Sainte-Marie | 304 | 316 |
  | Sainte-Rose | 127 | 126 | | Sainte-Suzanne | 254 | 254 |
  | Salazie | 414 | 420 | | Le Tampon | 813 | 831 |
  | Les Trois-Bassins | 136 | 136 | | Cilaos | 311 | 311 |


**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/bati.py:7` (batiment) ; `src/labuse/bati.py:95` (batiment) ; `src/labuse/bati.py:125` (batiment) … (+19) |
| fiche commune | NON | aucun lecteur trouvé |
| couches de la carte | NON | aucun lecteur trouvé |
| filtres | **OUI** | `src/labuse/filtres/sources.py:318` (ligne_ht) |
| outils (menu Outils) | **OUI** (8 outil(s)) | Gabarit réglementaire — `src/labuse/gabarit/limites.py:521` ; gabarit.py — `src/labuse/api/gabarit.py:35` ; api/modules.py (outils serveur) — `src/labuse/api/modules.py:132` ; Division (revue) — `src/labuse/api/division_review.py:28` ; Prospection solaire — `src/labuse/solaire_toiture.py:176` ; Étude de faisabilité — `frontend/src/components/outils/M22Programme.tsx:48` ; Assemblage — `src/labuse/assemblage.py:267` ; Courrier propriétaire — `src/labuse/courrier_compose.py:22` |
| exports PDF/Excel | **OUI** | `src/labuse/api/pre_dossier.py:737` (batiment) ; `src/labuse/api/pre_dossier.py:742` (batiment) ; `src/labuse/api/pre_dossier.py:770` (batiment) … (+14) |
| Copilote | **OUI** | `src/labuse/copilote_v2/answering.py:1338` (batiment) ; `src/labuse/copilote_v2/resolveur.py:31` (ravine) |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | **OUI** | `src/labuse/cascade/layers/phase1.py:1187` (batiment) ; `src/labuse/cascade/context.py:53` (batiment) ; `src/labuse/cascade/context.py:82` (batiment) … (+13) |
| moteur de faisabilité | **OUI** | `src/labuse/implantation/ppr_diagnostic.py:95` (batiment) ; `src/labuse/implantation/terrain.py:96` (batiment) ; `src/labuse/implantation/contexte.py:4` (batiment) … (+41) |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 23 donnée(s) déclarée(s) sur ce réservoir — `tier_opportunite` (Verdict · Classement servi) → robinets couche, fiche, outil, pdf ; `classe_residuel` (Densifier l'existant) → robinets couche ; `gabarit_bati_deduit_m2` (Bâti existant déduit) → robinets outil ; `capacite_logements` (Nombre de logements (renvoi)) → robinets fiche, outil ; `potentiel_verdict` (Potentiel (verdict)) → robinets fiche, pdf ; `prod_spec_kwh_kwc` (Productible) → robinets fiche, outil ; `azimut_bati_deg` (Azimut (Estimé)) → robinets outil ; `verdict_couche` (Verdict · Classement servi (couche)) → robinets couche ; `axes_couche` (Axes structurants (couche)) → robinets couche ; `lignes_ht_couche` (Lignes haute tension (couche)) → robinets couche ; `pylone_couche` (Pylônes électriques (couche)) → robinets couche ; `poste_transformation_couche` (Postes de transformation (couche)) → robinets couche … (+11).
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : fiche_parcelle 14, outil 18, couche_carte 11, export 11, copilote 7, veille_producteur 1.

**Lue par** : 7 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « BD TOPO IGN » / « BD TOPO IGN D974 — édition du 15/09/2026 (13 thèmes) » (prod) — le millésime LOCAL dit « Saint-Paul » alors que la couche couvre l'île (comptes par commune ci-dessus) — étiquette fausse en local ; prod correcte.

## C. Doublons

**C1. Doublon de source** : PARTIEL — fiches 8 (forêts), 154 (BD NYME = thème toponymes), 147 (BAN PLUS, dérivé BD TOPO+BAN) sont des thèmes/dérivés de la même BD TOPO ; kinds `pylone`/`poste_transformation` déclarés « BD TOPO IGN » dans KIND_SOURCE mais absents du réservoir `bd_topo` (fantôme F-05).

**C2. Doublon de branchement** : OUI — bâti existant : `batiment` BD TOPO (17), `batiment_cosia` (83), `rnb_batiments` (143), `parcel_bati_emprise`/`parcel_emprise_bdtopo` (fantôme F-08) : la fiche compte 43 existants COSIA quand BD TOPO en voit un autre nombre (constat OUTIL-ASSEMBLAGE-FIX-9).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `spatial_layers kind=batiment` — identiques (géométrie+subtype+name+attrs) : local **275020** / prod **318278** ; même géométrie+subtype (attrs différents) : local 303106 / prod 318278 ; commune renseignée ≠ géométrie : local **304615** / prod **318261** ; commune NULL : local 0 / prod 0 ; data_source_id NULL : local 0 / prod 0.
- `spatial_layers kind=voirie` — identiques (géométrie+subtype+name+attrs) : local **54288** / prod **92868** ; même géométrie+subtype (attrs différents) : local 90200 / prod 92868 ; commune renseignée ≠ géométrie : local **85602** / prod **92238** ; commune NULL : local 0 / prod 0 ; data_source_id NULL : local 0 / prod 0.
- `spatial_layers kind=water` — identiques (géométrie+subtype+name+attrs) : local **2843** / prod **2875** ; même géométrie+subtype (attrs différents) : local 2843 / prod 2875 ; commune renseignée ≠ géométrie : local **2554** / prod **2568** ; commune NULL : local 0 / prod 0 ; data_source_id NULL : local 0 / prod 0.
- `spatial_layers kind=ravine` — identiques (géométrie+subtype+name+attrs) : local **6364** / prod **6375** ; même géométrie+subtype (attrs différents) : local 6368 / prod 6375 ; commune renseignée ≠ géométrie : local **5977** / prod **5904** ; commune NULL : local 0 / prod 0 ; data_source_id NULL : local 0 / prod 0.
- `spatial_layers kind=cimetiere` — identiques (géométrie+subtype+name+attrs) : local **56** / prod **56** ; même géométrie+subtype (attrs différents) : local 56 / prod 56 ; commune renseignée ≠ géométrie : local **54** / prod **54** ; commune NULL : local 0 / prod 0 ; data_source_id NULL : local 0 / prod 0.
- `spatial_layers kind=construction_lineaire` — identiques (géométrie+subtype+name+attrs) : local **2602** / prod **2622** ; même géométrie+subtype (attrs différents) : local 2603 / prod 2624 ; commune renseignée ≠ géométrie : local **2582** / prod **2603** ; commune NULL : local 0 / prod 0 ; data_source_id NULL : local 0 / prod 0.
- `spatial_layers kind=construction_surfacique` — identiques (géométrie+subtype+name+attrs) : local **80** / prod **80** ; même géométrie+subtype (attrs différents) : local 80 / prod 80 ; commune renseignée ≠ géométrie : local **70** / prod **70** ; commune NULL : local 0 / prod 0 ; data_source_id NULL : local 0 / prod 0.
- `spatial_layers kind=zone_activite` — identiques (géométrie+subtype+name+attrs) : local **3360** / prod **3404** ; même géométrie+subtype (attrs différents) : local 3360 / prod 3404 ; commune renseignée ≠ géométrie : local **3365** / prod **3410** ; commune NULL : local 0 / prod 0 ; data_source_id NULL : local 0 / prod 0.
- `spatial_layers kind=bassin_versant` — identiques (géométrie+subtype+name+attrs) : local **126** / prod **112** ; même géométrie+subtype (attrs différents) : local 126 / prod 112 ; commune renseignée ≠ géométrie : local **48** / prod **34** ; commune NULL : local 0 / prod 0 ; data_source_id NULL : local 0 / prod 0.
- `spatial_layers kind=axe_structurant` — identiques (géométrie+subtype+name+attrs) : local **0** / prod **0** ; même géométrie+subtype (attrs différents) : local 0 / prod 0 ; commune renseignée ≠ géométrie : local **0** / prod **0** ; commune NULL : local 3481 / prod 3515 ; data_source_id NULL : local 0 / prod 0.
- `spatial_layers kind=ligne_ht` — identiques (géométrie+subtype+name+attrs) : local **0** / prod **0** ; même géométrie+subtype (attrs différents) : local 0 / prod 0 ; commune renseignée ≠ géométrie : local **0** / prod **0** ; commune NULL : local 48 / prod 51 ; data_source_id NULL : local 0 / prod 0.
Cause commune à toute la BD TOPO (vu sur échantillon cimetières, local) : l'ingestion par BBOX de commune insère l'objet voisin sous la commune demandée → doublons géométriques ET colonne `commune` fausse.

## Verdict de la fiche

**À CORRIGER**

- [fausse un résultat client] kind=batiment : 275020 ligne(s) strictement identique(s) en local / 318278 en prod — effet client : VÉRIFIÉ sur échantillon local : 222 737 géométries de bâtiment présentes 2 à 5 fois (275 020 lignes en trop ; prod 318 278) — tout décompte de bâtiments existants par intersection parcelle (`bati.py`, moteur de faisabilité, Gabarit) compte le même bâtiment plusieurs fois
- [propreté] local : édition non enregistrée + « Saint-Paul »
- [propreté] kind=batiment : 304615 (local) / 318261 (prod) ligne(s) dont la colonne commune ne correspond pas à la géométrie — fausse les comptages par commune si cette colonne est lue ; cause vue sur échantillon (cimetières) : ingestion par bbox de commune, l'objet voisin est inséré sous la commune demandée
- [propreté] kind=voirie : 54288 ligne(s) strictement identique(s) en local / 92868 en prod — effet client : tronçons dupliqués : recul voie et largeur réelle peuvent retenir deux fois le même tronçon (effet neutre sur une distance min, non neutre sur un comptage)
- [propreté] kind=voirie : 85602 (local) / 92238 (prod) ligne(s) dont la colonne commune ne correspond pas à la géométrie — fausse les comptages par commune si cette colonne est lue ; cause vue sur échantillon (cimetières) : ingestion par bbox de commune, l'objet voisin est inséré sous la commune demandée
- [propreté] kind=water : 2843 ligne(s) strictement identique(s) en local / 2875 en prod — effet client : cours d'eau dupliqués (distance min : effet neutre)
- [propreté] kind=water : 2554 (local) / 2568 (prod) ligne(s) dont la colonne commune ne correspond pas à la géométrie — fausse les comptages par commune si cette colonne est lue ; cause vue sur échantillon (cimetières) : ingestion par bbox de commune, l'objet voisin est inséré sous la commune demandée
- [propreté] kind=ravine : 6364 ligne(s) strictement identique(s) en local / 6375 en prod — effet client : ravines dupliquées (distance min : effet neutre)
- [propreté] kind=ravine : 5977 (local) / 5904 (prod) ligne(s) dont la colonne commune ne correspond pas à la géométrie — fausse les comptages par commune si cette colonne est lue ; cause vue sur échantillon (cimetières) : ingestion par bbox de commune, l'objet voisin est inséré sous la commune demandée
- [propreté] kind=cimetiere : 56 ligne(s) strictement identique(s) en local / 56 en prod — effet client : cimetières dupliqués sous deux communes (vu : même emprise 9 118 m² sous « Les Avirons » et « L'Étang-Salé »)
- [propreté] kind=cimetiere : 54 (local) / 54 (prod) ligne(s) dont la colonne commune ne correspond pas à la géométrie — fausse les comptages par commune si cette colonne est lue ; cause vue sur échantillon (cimetières) : ingestion par bbox de commune, l'objet voisin est inséré sous la commune demandée
- [propreté] kind=construction_lineaire : 2602 ligne(s) strictement identique(s) en local / 2622 en prod — effet client : murs/lignes dupliqués
- [propreté] kind=construction_lineaire : 2582 (local) / 2603 (prod) ligne(s) dont la colonne commune ne correspond pas à la géométrie — fausse les comptages par commune si cette colonne est lue ; cause vue sur échantillon (cimetières) : ingestion par bbox de commune, l'objet voisin est inséré sous la commune demandée
- [propreté] kind=construction_surfacique : 80 ligne(s) strictement identique(s) en local / 80 en prod — effet client : dupliqués
- [propreté] kind=construction_surfacique : 70 (local) / 70 (prod) ligne(s) dont la colonne commune ne correspond pas à la géométrie — fausse les comptages par commune si cette colonne est lue ; cause vue sur échantillon (cimetières) : ingestion par bbox de commune, l'objet voisin est inséré sous la commune demandée
- [propreté] kind=zone_activite : 3360 ligne(s) strictement identique(s) en local / 3404 en prod — effet client : aucun compteur client sommant ces lignes sans DISTINCT identifié — à confirmer (NON VÉRIFIÉ)
- [propreté] kind=zone_activite : 3365 (local) / 3410 (prod) ligne(s) dont la colonne commune ne correspond pas à la géométrie — fausse les comptages par commune si cette colonne est lue ; cause vue sur échantillon (cimetières) : ingestion par bbox de commune, l'objet voisin est inséré sous la commune demandée
- [propreté] kind=bassin_versant : 126 ligne(s) strictement identique(s) en local / 112 en prod — effet client : bassins dupliqués
- [propreté] kind=bassin_versant : 48 (local) / 34 (prod) ligne(s) dont la colonne commune ne correspond pas à la géométrie — fausse les comptages par commune si cette colonne est lue ; cause vue sur échantillon (cimetières) : ingestion par bbox de commune, l'objet voisin est inséré sous la commune demandée

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
