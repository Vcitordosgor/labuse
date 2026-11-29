# FUSION-GITHUB-1129 — étapes 2 et 3 : fusion et contrôle

**29/11/2026.** Worktree `~/Desktop/labuse-fusion-1129`, branche `fusion/github-1129`.
Commit de fusion **`2dfb75daf`** (parents `5d1385e6c` = main, Mac, et `c70541275` = origin/main, GitHub),
suivi de **`272e99400`** (RisquesLayer remis à la version du Mac, §1.2) et du commit de ce rapport.
État contrôlé : **`272e99400`**.
**Rien n'est poussé, `main` est intacte (`5d1385e6c`), `~/Desktop/labuse-main` n'a pas été touché.**
Base `labuse` en lecture seule (toutes les requêtes en `default_transaction_read_only=on`). Rien
d'installé : le `node_modules` du front est un **clone APFS** (`cp -c`) de celui de labuse-main, ignoré
par git.

Décisions de Vic (29/11) : **comportement du Mac pour les trois changements de calcul, aucun changement de
calcul dans cette fusion.** On ne reprend de GitHub que ce qui ne change aucun chiffre servi (documents,
notes, couches, libellés, ingestions nouvelles). Partout où GitHub ramènerait une ancienne correction, la
version du Mac est remise. L'inventaire qui précède la fusion est dans `reports/FUSION-1129-INVENTAIRE.md`.

---

## 1. Les trois changements de calcul ÉCARTÉS — un mandat séparé chacun, avec mesure avant/après

Lignes données **dans `origin/main` (`c70541275`)**, qui reste la référence pour reprendre chaque chantier.

### 1.1 Saint-André UA/UA1 — modification n° 1 du 22/09/2023

| Fichier (origin/main) | Lignes | Contenu écarté |
|---|---|---|
| `config/plu_destinations/97409_saint_andre.yaml` | `meta` l. 1-43 (dont `documents_par_zone` l. 19-43), `UA` l. 45-189, `UA1` l. 190-315 | règles 2023 : hauteurs passées en `propose`, CES 60 %, pleine terre UA1 20 %, reculs ; documents par zone (`Affaire-12-Annexe1.pdf`) |
| `src/labuse/api/app.py` | 7270-7314 (`_couverture_er_saint_andre`, `_note_couverture_er`) ; 7371-7377 (appel dans `_reglement_plu_block`) ; 8079-8081 (jeton du cache de la fiche) | note « N des M emplacements réservés du registre municipal », registre `Affaire-12-Annexe3.pdf` |
| `frontend/src/components/fiche/blocks.tsx` | 139-148, 205 | liens « Registre municipal / Plan et délibération / Plans de 2019 » pour 97409 |
| `declarations/couches/saint_andre_lineaire_commercial.yaml` | fichier entier | couche « Linéaires commerciaux protégés » |
| `declarations/couches/saint_andre_reperes_er.yaml` | fichier entier | couche « ER — repères indicatifs » |

**Effet mesuré si on le reprend** (inventaire §1.1) : UA 643 parcelles (348 avec SDP > 0, 455 944 m²) et
UA1 110 parcelles (44, 26 986 m²), soit **392 parcelles et environ 483 000 m² de SDP servie** qui
passeraient à « non chiffré » : avec la hauteur en `propose`, `zonage._regles_sdp_non_validees` rend la
zone non calculable.
**Pourquoi tout le paquet est écarté, documents compris** : le registre des ER, les couches et la
métadonnée `documents_par_zone` appartiennent à la modification 2023. Pris seuls, ils feraient pointer
« Lire l'article p. N » vers le PDF 2023 alors que les pages et citations servies sont celles de 2019. La
base du Mac ne contient d'ailleurs ni le registre (0 ligne `Affaire-12-Annexe3.pdf` dans
`plu_reglement_extrait`), ni `plu_repere_er`, ni `plu_lineaire_commercial` (0 ligne), et GitHub n'apporte
aucun code d'ingestion pour ces deux couches.
**Repris (sans effet tant qu'aucun YAML ne déclare `documents_par_zone`)** : le support générique
« document par zone » dans `plu/destinations.py`, `faisabilite/zonage.py`, `plu_reglement.py`,
`copilote_v2/outils.py` et `implantation/service.py`.

### 1.2 PM1 de Saint-Philippe hors du rouge

| Fichier (origin/main) | Lignes | Contenu écarté |
|---|---|---|
| `src/labuse/models.py` | 1277 | `labuse_ppr_couleur` : `WHEN suptype='PM1' THEN NULL` |
| `src/labuse/cascade/layers/phase1.py` | 677-680 | `RisquesLayer` : PM1 filtrées avant le jugement rouge et bleu |
| `src/labuse/cascade/layers/phase1.py` | 794-813 | `RisquesLayer` aléas : `negligeable` → `passed` ; libellé « niveau très élevé / élevé » (classe), document, date du PAC, source `SRC_DEAL_PPR` |
| `src/labuse/ppr.py` | 113 | `lire_zones_interdites_wkt` : `AND labuse_ppr_couleur(...) IS NOT NULL` |
| `src/labuse/api/servitudes.py` | 432 | même prédicat sur le PPR zoné de la fiche |
| `src/labuse/ingestion/layers_ingest.py` | 452-519 (`_filtres_deal`, `_lire_deal`, `_anciens_identifiants_risque`, `_rafraichir_derives_risque`), 520-541 (`ingest_ppr_zone` sans repli PM1, `raise` si DEAL vide, PPRL), 552-577 (`ingest_georisque_alea` strict, purge et dérivés internes) | ingestion PPR et aléas sans repli PM1 |
| `src/labuse/cli.py` | 2306-2309 (purge des aléas retirée, `begin_nested`), 3020 (purge épargnant `ppr`/`georisque_alea`) | va avec les fonctions ci-dessus |
| `src/labuse/ingestion/run_all.py` | 61 | idem |
| `tests/test_lecteurs_ppr_pac.py` | 18-21 (`test_pm1_sans_zonage`), 24-32 (`test_alea_pac`) | tests des comportements écartés |
| `declarations/couches/famille_risques.yaml` | 18-19 | légende PPR sans le niveau « Information » (`i`) des PM1 |

**Effet mesuré si on le reprend** : 2 assiettes PM1 (5,0 km² et 0,39 km², subtype `i`) ; **1 243
parcelles** (Saint-Philippe 1 237, Saint-Joseph 6), dont 1 213 sans autre PPR. Dans q_v20, elles portent
toutes un motif PPR : 336 `NC` exclues, 14 en bande 0 exclues, 890 `NC` non exclues. Capacité servie
inchangée aujourd'hui (toutes ont déjà une cause PLU, `hors_plu` ou `zone_non_constructible`). Au
prochain passage de la cascade, le motif PPR et les exclusions PPR seraient retirés.
**Pourquoi la partie aléas de `RisquesLayer` est écartée aussi** (commit `272e99400`) : elle ne change ni
le résultat ni la sévérité (mesuré, §4.3), mais elle change le texte, et ce texte est **relu** par
`api/risques_arbitrage.arbitrer_risques` (`_ALEA_RE = …niveau\s+(?P<niveau>[^.\s]+)`), qui garde le niveau le plus
contraignant par type. « niveau très élevé » y capture « très », donc le rang 0 : une parcelle en
mouvement de terrain très élevé + moyen afficherait « moyen ». Vérifié :
`arbitrer_risques([« … niveau très élevé. », « … niveau moyen. »])` → `['Aléa mouvement de terrain — niveau moyen.']`.
Sur l'échantillon, cela concerne 204 verdicts « très élevé » et 2 865 « élevé » au prochain passage de la
cascade. À reprendre dans ce mandat avec `_NIVEAU_RANK` et `_ALEA_RE` corrigés.

**Pourquoi l'ingestion PPR et aléas est écartée avec** : les tests du Mac `tests/test_deal_risques.py`
(non modifiés par GitHub) vérifient le **repli PM1** quand le DEAL est vide et l'insertion des aléas. La
réécriture GitHub les fait échouer (4 rouges au passage 1). De plus, ses purges internes supposent les
purges de `cli.py`/`run_all.py` qui épargnent `ppr`/`georisque_alea` : prendre l'un sans l'autre
créerait des doublons à la ré-ingestion. **Repris** dans `layers_ingest.py` : les tables
`_ALEA_NIVEAU`/`_ALEA_CLASSE` (négligeable, très fort), les prescriptions GPU par partition, INEC,
PatriNat, le commentaire `KIND_SOURCE`.

### 1.3 Filtre « Construite au maximum » et état du bien

| Fichier (origin/main) | Lignes | Contenu écarté |
|---|---|---|
| `src/labuse/api/app.py` | 19 | `from ..faisabilite.potentiel_batir import sql_analyse_incomplete` |
| `src/labuse/api/app.py` | 2162, 2169-2170 | facette `droits_residuels=maximum` : `sdp = 0 AND NOT analyse_incomplete` (au lieu de `sdp=0 sans cause OU cause ≠ hors_plu`) |
| `src/labuse/api/app.py` | 4405-4407 | `etat_bien` de la carte : SDP NULL → `non_mesure` |
| `src/labuse/api/app.py` | 4565-4567 | `_ETAT_BIEN_SQL` (liste, `/parcels`, etc. ; utilisé aussi l. 4777, 5206) : analyse incomplète ou SDP NULL → `non_mesure` |
| `src/labuse/api/app.py` | 5032 | `_q_v2_stats` : compteurs de segmentation passés sur `_ETAT_BIEN_SQL` |

**Effet mesuré si on le reprend** (`parcel_residuel`, 433 229) : facette « maximum » **229 971 → 217 954**
(−12 017) ; 16 272 analyses incomplètes et 4 255 SDP NULL basculeraient en « non mesuré » sur la carte,
dans la liste et dans les compteurs.

---

## 2. Autres reprises écartées ou restreintes (le Mac prime, aucun chiffre servi ne doit bouger)

| Fichier | Écarté | Raison |
|---|---|---|
| `api/servitudes.py` | % bornés à 0–100 (PPR et aléas) ; niveau d'aléa lu de `attrs.classe` au lieu de `attrs.niveau` | le bornage change des % servis ; la base a 360 `eleve` et 124 `tres_eleve` (mouvement de terrain, niveau `fort`) : lire la classe redécoupe les lignes et leurs % |
| `registre/tables.py` | trois libellés de millésime (INEC 2026, PatriNat 26/11/2026, CBS) | la base du Mac contient encore le SHP Cerema 06/2018 (24 168 lignes), PatriNat `patrinat_cdl:*` et les CBS Carmen : le libellé décrirait des données absentes |
| `declarations/couches/famille_risques.yaml` | note « PAC du 26/11/2026 » à Saint-Denis (aléa mouvement de terrain) | 0 aléa mouvement de terrain à Saint-Denis dans la base du Mac ; la note « Pas de donnée publiée pour Saint-Denis » est gardée |
| `tests/test_relief_carte.py` | ré-ajout | le Mac l'a renommé (`6b51c5bb1`) à cause d'un doublon de nom avec `tests/gabarit/` |

**Retours en arrière neutralisés** (fusion sans conflit, mais la version GitHub effaçait une correction du
Mac présente dans l'ancêtre commun ; version Mac remise) :

| Fichier | Correction Mac gardée |
|---|---|
| `copilote_v2/answering.py`, `copilote_v2/resume_fiche.py` | OUTIL-PERMIS-FIX-5 : pas de délai d'instruction dans le Copilote |
| `exports/robinet_fiche.py` (`_c_permis`) | OUTIL-PERMIS-FIX-6/7 : zéro restitué, logements, sans-logements, annulés |
| `ingestion/fraicheur.py` | OUTIL-PERMIS-FIX-8 LOT 3 : plus de build hebdo `m10_delais` |
| `implantation/service.py`, `outils/EtudeV6.tsx` | OUTIL-PLU-FIX-7 point 2 : `distingue_autres_cas` (back et écran) |
| `outils/Blocs.tsx`, `outils/Successions.tsx` | MINI-CORRECTIONS-2 pt 11 bis : croix de réinitialisation |

---

## 3. Les 26 conflits, fichier par fichier

« Mac » = version `main` gardée en entier ; « mixte » = blocs choisis un à un.

| # | Fichier | Résolution | Détail |
|---|---|---|---|
| 1 | `config/plu_destinations/97409_saint_andre.yaml` | **Mac** | §1.1 (seule différence Mac/ancêtre, UC espaces libres 40 %, déjà identique chez GitHub) |
| 2 | `frontend/src/App.tsx` | Mac | conflit sur une ligne vide |
| 3 | `frontend/src/components/fiche/Fiche.tsx` | **mixte** | gardés du Mac : `motifSdpAbsente`, `tuileSdp` (surface incertaine, ppr partiel), import `modParcelleTitulaires`, verdict avec repli `potentiel_transformation.libelle`. Repris de GitHub : `libelleNonChiffre` (`libellePotentielNonChiffre`), contexte « surface non chiffrée », verdict `libelleNonChiffre ?? (…)`, « pourquoi » masqué si non chiffré, repli « Détails de l'étude ». Écartés : la tuile SDP de GitHub (doublon de celle du Mac) et le doublon d'import |
| 4 | `frontend/src/components/header/Header.tsx` | Mac | forme SCAN-FIX-1 de `modPatrimoineSearch` |
| 5 | `frontend/src/components/map/MapToolbar.tsx` | Mac | texte Relief « … visibles à partir du zoom 15 » |
| 6 | `frontend/src/components/map/MapView.tsx` | Mac | ordre d'import et commentaire du terrain |
| 7 | `frontend/src/components/outils/EtudeV6.tsx` | Mac | écartés : `?? 0` (« 0 logements » fabriqué) et retrait de `distingue_autres_cas` |
| 8 | `frontend/src/components/outils/Gabarit.tsx` | Mac | phrase RETOURS-28 « médiane sur 6 601 permis » gardée |
| 9 | `frontend/src/components/outils/VeillePromoteurs.tsx` | Mac | « (propriétaire non nommé) » |
| 10 | `frontend/src/components/outils/moteurs.tsx` | **mixte** | conflit : Mac (`Number()` sans `\|\| 0`, TESTS-1127). Repris sans conflit : bloc ZAN « consommation observée 2024–2025 » (n'affiche rien tant que les colonnes ENAF n'existent pas en base, ce qui est le cas aujourd'hui) |
| 11 | `frontend/src/components/outils/registry.ts` | GitHub | `descSmall: true` sur Blocs fonciers (affichage) |
| 12 | `frontend/src/lib/api.ts` | Mac | champs SCAN-FIX-1/2 d'`OperationPromoteur` |
| 13 | `frontend/src/lib/types.ts` | **mixte** | conflit : Mac (`effectif`, `effectif_unite`). Ligne `terrain_nu` de GitHub remise à la forme du Mac (doublon `effectif`). Repris : `display_name`, `provenance_alea`, `part_65_plus_pct` |
| 14 | `frontend/src/main.tsx` | Mac | routage Gabarit hors bureau gardé ; un seul import `useApp` |
| 15 | `src/labuse/api/app.py` | **mixte** | conflits : bloc ER Saint-André écarté (§1.1), bloc SMS Saint-Paul du Mac gardé (OUTIL-ASSEMBLAGE-FIX-8). Hors conflit : écartés §1.3 et les appels ER ; repris `_nom_source_affiche`/`display_name`, `_ALEA_NIVEAU_RANG` (rangs ajoutés), `ppr_couvre` (pas de PPR rattaché à un aléa si aucun document ne couvre la parcelle), `provenance_alea`, `log` → `_FICHE_LOG` (4 handlers : `log` n'est pas défini au niveau module, NameError latente dans les `except`) |
| 16 | `src/labuse/api/modules.py` | Mac | champ `parution` |
| 17 | `src/labuse/api/projets.py` | Mac | statut CRM recalé via `crm_columns` à la réactivation |
| 18 | `src/labuse/api/servitudes.py` | **mixte** | bloc 1 Mac (pas de bornage) ; bloc 2 Mac pour le niveau + agrégats `documents`/`dates_pac` de GitHub ; bloc 3 GitHub (`provenance_alea`, libellé « … Carte d'aléa. ») sans bornage. Hors conflit : prédicat PM1 écarté (§1.2) ; repris `_NIVEAU_RANK` (négligeable, très élevé), cumul sans négligeable, négligeable hors contraintes (0 ligne en base) |
| 19 | `src/labuse/api/veille_promoteurs.py` | Mac | OUTIL-PERMIS-FIX-16 (pétitionnaire, `depot_date_sql`, `NOTE_SOURCE`, `n_depots_a_confirmer`) |
| 20 | `src/labuse/exports/provenance.py` | Mac | commentaire relief |
| 21 | `src/labuse/implantation/service.py` | **mixte** | GitHub : `_plu_doc_url`/`_plu_millesime`/`_plu_source_url` par zone (inertes sans `documents_par_zone`). Mac : `distingue_autres_cas` remis. Ajout : `getattr(regles, "zone", None)` dans `_stationnement_regimes`, car les faux objets du test Mac `test_remise1_stationnement_l151` n'ont pas de `zone` (10 rouges au passage 1) |
| 22 | `src/labuse/ingestion/dvf_marche.py` | Mac | terrain nu FIX-4 LOT 1 |
| 23 | `src/labuse/ingestion/pc_caducs.py` | Mac | `today_reunion()` |
| 24 | `src/labuse/registre/lectures.py` | Mac | `dvf_mutations_parcelle` |
| 25 | `tests/test_assemblage_fix4.py` | Mac | test FIX-9 LOT 3(b) |
| 26 | `tests/test_communes_fix6.py` | Mac | commentaire OUTIL-COMMUNES-FIX-13 (même assertion) |

**Bilan des 97 fichiers qui différaient** : 42 pris de GitHub tels quels, 46 gardés du Mac (dont les 14
où GitHub avait une ancienne version du Mac, les 2 rapports DEPLOY-1127, `phase1.py` et les écartés
ci-dessus), 9 mixtes (`famille_risques.yaml`, `Fiche.tsx`, `moteurs.tsx`, `types.ts`, `app.py`,
`servitudes.py`, `implantation/service.py`, `layers_ingest.py`, `test_lecteurs_ppr_pac.py`).
`git diff --stat main 272e99400` : 52 fichiers (code, config, tests, scripts et rapports GitHub).

**Repris de GitHub sans effet sur les chiffres servis** (ils agissent à la prochaine ingestion, ou
touchent un libellé) :
- ingestions : `iris_rp.py` + `iris_rp_2023.py` (RP2023), `anc_vegetation.yaml` (RP2023),
  `scripts/ingest_conso_enaf.py`, `bruit_cartes.py` + `filtres/sources.py`, `archives_littoral.py`,
  `rnb.py`, `ban_adresses.py`, `scot.py`, `georisques_layers.py`, `layers_ingest.py` (parties citées en
  §1.2), `config.py` (`mnt5m_path`) ;
- scripts et rapports MISE-EN-LIGNE-4/5/6/7/8, avec 2 tests neufs ;
- libellés : `engine.cause_libelle`, `verdict_servi` (« Analyse incomplète » au lieu de « rien à
  bâtir » ; `declasse` inchangé), `constructibilite.tsx`, `SourcesPage.tsx`, `format.ts`,
  `risques_arbitrage.py`, `pige/api.py`, `registre/moteurs/commune.py` ;
- 65 ans et plus en repli dans `miroir.py`, `blocs/autour.py` et `autour.tsx` (la colonne n'existe pas
  en base aujourd'hui).

---

## 4. Contrôle — sortie brute

### 4.1 Hook pre-push rejoué en entier (`bash scripts/git-hooks/pre-push`, `LABUSE_DATABASE_URL=postgresql+psycopg://openclaw@localhost:5432/labuse`)

Logs complets versionnés : `reports/FUSION-1129-prepush.log` (passage 3, **état final `272e99400`**, vert),
`reports/FUSION-1129-prepush-passage2.log` (passage 2, état `2dfb75daf`, vert) et
`reports/FUSION-1129-prepush-passage1.log` (passage 1, rouge).

**Passage 1 — rouge**, corrigé avant le commit :
```
Test Files  11 failed | 78 passed (89)      ← « Denied ID …/labuse-main/frontend/node_modules/maplibre-gl/… »
     Tests  383 passed (383)                   (artefact du lien symbolique node_modules → remplacé par un clone APFS)
FAILED tests/test_deal_risques.py::test_ppr_zone_subtype_degre - AttributeErr...
FAILED tests/test_deal_risques.py::test_ppr_zone_ignore_sans_degre_ou_geom - ...
FAILED tests/test_deal_risques.py::test_ppr_zone_fallback_pm1_si_zero_deal - ...
FAILED tests/test_deal_risques.py::test_georisque_alea_insert - KeyError: 'DE...
FAILED tests/test_remise1_stationnement_l151.py::… (10)   ← AttributeError: 'types.SimpleNamespace' object has no attribute 'zone'
14 failed, 5417 passed, 50 skipped, 2254 deselected, 69 warnings, 8 subtests passed in 477.10s (0:07:57)
87 passed, 22 warnings in 286.16s (0:04:46)
✓ cohérence : aucun écart (1 €/1 m²) sur les témoins.
✗ PUSH REFUSÉ — une vérification a échoué (détail ci-dessus).
```
Corrections : `ingest_ppr_zone`/`ingest_georisque_alea` du Mac remis, avec `cli.py`/`run_all.py` (§1.2) ;
`getattr(regles, "zone", None)` (§3 #21). Vérification ciblée ensuite :
`tests/test_deal_risques.py tests/test_remise1_stationnement_l151.py tests/test_lecteurs_ppr_pac.py tests/test_gpu_prescriptions_partition.py` → `30 passed in 3.62s`.

**Passage 2 — vert** sur l'état commité en `2dfb75daf` : `5431 passed`, vitest 426/426, cohérence
87/87 (log passage 2). La sonde de la cascade (§4.3) a ensuite fait remettre `phase1.py` au Mac (`272e99400`).

**Passage 3 — vert, état final `272e99400`** (sortie brute) :
```
HEAD=272e99400
▶ Scan de secrets
scan secrets : rien trouvé.

▶ Front — tsc -b

▶ Front — vitest
 Test Files  89 passed (89)
      Tests  426 passed (426)

▶ Python — tests unitaires (sans base)
5430 passed, 50 skipped, 2254 deselected, 69 warnings, 8 subtests passed in 405.87s (0:06:45)

▶ Cohérence (12 témoins — base locale)
✓ base locale OK (run résiduel servi = 17) — suite de cohérence lancée…
87 passed, 22 warnings in 215.94s (0:03:35)
✓ cohérence : aucun écart (1 €/1 m²) sur les témoins.

✓ Vérifications OK — envoi autorisé.
rc=0
```
(5 430 = 5 431 du passage 2 moins `test_alea_pac`, écarté. Parmi les 50 skips, 3 dans `test_saint_paul_quality.py` : « base applicative indisponible
(OperationalError) ». Ce sont des skips du hook lui-même, sans lien avec la fusion.)

### 4.2 Le classement servi q_v20 ne bouge pas

**(a) Empreinte de la table** (avant toute fusion, puis après le commit final `272e99400`, après les trois passages du hook) :
```
lignes | empreinte_score_labuse           | dernier_calcul
433229 | b6240cd12f75a9bfbdcd35c31f619b8e | 2026-10-21 11:43:53     ← avant
433229 | b6240cd12f75a9bfbdcd35c31f619b8e | 2026-10-21 11:43:53     ← après
parcel_residuel | empreinte_residuel
433229 | b2d293e8e5b44d6cfc98b19b6459a6fb                            ← avant = après
```
(md5 ordonné par `parcel_id` de `score, bande, non_calculable, cause, cascade_exclue, signal_niveau,
sdp_residuelle_m2, cascade_motifs` pour `run_label='q_v20'`.)

**(b) Le classement tel que le code le sert** : le même script, `sonde_classement.py` (FastAPI
TestClient, sans lifespan, base forcée en lecture seule par
`options=-c default_transaction_read_only=on`), lancé une fois avec le code de `main`
(`~/Desktop/labuse-main`, `5d1385e6c`) et une fois avec celui de la fusion (`2dfb75daf`) :
- `/parcels?source=q_v20` : île, rangs 1–2 000 (4 pages de 500) ; 500 premiers de Saint-André,
  Saint-Philippe, Saint-Paul, Saint-Denis et Saint-Joseph ;
- `/stats?source=q_v20` : île et ces 5 communes ;
- `/filtre?source=q_v20&droits_residuels=maximum|encore` : île et Saint-André. Totaux identiques des deux
  côtés : maximum 229 335 (Saint-André 8 785), encore 199 003 (Saint-André 13 885).
```
md5 sonde_main.json         = e5c65202bc3b736fac4287969236211e   (6 882 297 octets)
md5 sonde_fusion_final.json = e5c65202bc3b736fac4287969236211e
cmp → IDENTIQUE octet pour octet
```

### 4.3 Couche Risques de la cascade (prochain classement)

La cascade n'est pas relancée ici : q_v20 est stocké. Pour montrer que le **prochain** classement ne
bougerait pas, `RisquesLayer` est rejoué avec le code de chaque arbre, sans base, sur des **intersections
réelles** extraites en lecture seule de `spatial_layers_sub`. L'échantillon compte 3 500 parcelles et
18 639 intersections : **toutes les parcelles touchant une assiette PM1** (Saint-Philippe, Saint-Joseph),
plus des parcelles tirées au sort parmi celles qui touchent un aléa ou un PPR DEAL (Saint-Paul, Le Tampon,
Saint-Leu, Saint-Louis, Saint-Pierre, Les Avirons…). Les règles appliquées sont celles de
`config/cascade_rules.yaml` de chaque arbre ; le contexte est factice et déterministe (le même pour les
deux arbres). Scripts : `sonde_risques.py` et `compare_risques.py`, dans le scratchpad de la session.

```
# état 2dfb75daf (avant le commit 272e99400)
parcelles : 3500 | verdicts (résultat, sévérité, type) différents : 0 | textes différents : 2487
   2865 × MAIN : Aléa mouvement_terrain — niveau fort.
          FUSION : Aléa mouvement_terrain — niveau élevé.
    204 × MAIN : Aléa mouvement_terrain — niveau fort.
          FUSION : Aléa mouvement_terrain — niveau très élevé.
résultats (main) : {'HARD_EXCLUDE': 1382, 'SOFT_FLAG': 15827}

# état final 272e99400
parcelles : 3500 | verdicts (résultat, sévérité, type) différents : 0 | textes différents : 0
RISQUES IDENTIQUE octet pour octet
md5 risques_main.json = md5 risques_fusion2.json = c27d1183232d67f358043bed34dc82aa
```
Ces textes différents ont conduit à remettre `phase1.py` à la version du Mac (§1.2) : ils auraient changé
la ligne d'aléa servie par `arbitrer_risques`.

La sonde du classement (§4.2 b), rejouée sur `272e99400`, donne toujours
`e5c65202bc3b736fac4287969236211e`, identique à `main`.

---

## 5. Ce qui reste

- Rien n'est fusionné dans `main` ni poussé (consigne). Pour livrer : relire, puis fusionner
  `fusion/github-1129` dans `main` en avance rapide.
- Trois mandats à ouvrir (§1.1, §1.2, §1.3), chacun avec sa mesure avant/après. Pour §1.2,
  re-mesurer aussi la partie aléas négligeables le jour où les aléas DEAL seront ré-ingérés.
- `git rerere` a enregistré les 26 résolutions dans le `rr-cache` commun du dépôt (comportement git
  par défaut ici, sans effet sur les branches).
