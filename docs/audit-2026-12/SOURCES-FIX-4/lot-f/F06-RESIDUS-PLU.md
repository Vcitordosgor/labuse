# F-06 — kinds PLU sans écrivain (défaut 151) — contrôle du 07/12/2026 ~00:45 (prod en READ ONLY)

| kind | lignes | écrivain | lecteur | verdict |
|---|---|---|---|---|
| `plu_gpu_zone__archive_m40` | 3 local / 3 prod | **`scripts/m40_archive_residu_sj.py`** (renommage réversible du résidu Saint-Joseph 97412_PLU_20240320, rollback écrit dans le script) — le grep de l'audit l'a manqué | aucun, voulu (sort du zonage servi) | CONFORME — archive réversible doctrine M32/M37 |
| `plu_lineaire_commercial` | 0 local / **15 prod** (Saint-André, LINESTRING, 26/11/2026 23:24) | **aucun dans le code** | `declarations/couches/saint_andre_lineaire_commercial.yaml` + tuiles (commit c70541275, 27/11, sur main) | DÉCISION |
| `plu_repere_er` | 0 local / **88 prod** (Saint-André, POINT, sous-types indicatif_2019 / indicatif_2023, 26/11/2026 23:35) | **aucun dans le code** | `saint_andre_reperes_er.yaml` + `app.py` (bool_or repère ER) | DÉCISION |

Origine lue dans `attrs` : numérisation de pièces de la **Ville de Saint-André** — linéaire commercial =
« Règlement graphique du centre-ville, annexe 6 » (PDF saint-andre.re 2023/10, `sequence_pdf`) ; repères ER =
position du numéro imprimé sur les planches 4a–4d (`pixel_x/pixel_y`, « la délimitation figure sur le plan communal »).

Écarts : (1) **provenance fausse** : rattachées aux sources 3 (« Urbanisme PLU/GPU (API Carto) ») et 105
(« GPU — emplacements réservés »), alors que la source est la commune, pas le GPU ; (2) **pas d'écrivain** :
non reproductible, absent du Mac (la carte locale n'affiche pas ces deux couches) ; un rechargement GPU ne les recrée pas.

Proposition (rien d'écrit) : (a) versionner le script de numérisation qui a produit ces lignes s'il existe
hors dépôt, sinon un chargeur qui les relit depuis un fichier figé commité ; (b) ligne catalogue
« Ville de Saint-André — pièces graphiques du PLU (numérisation LABUSE) » et `data_source_id` corrigé en prod
(→ PAUSE) ; (c) copie des 103 lignes prod → Mac pour que le local serve la même carte.
