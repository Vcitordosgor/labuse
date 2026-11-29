# FUSION-GITHUB-1129 — ÉTAPE 1 : inventaire avant fusion

**29/11/2026.** Worktree `~/Desktop/labuse-fusion-1129`, branche `fusion/github-1129` créée depuis `main`
(`5d1385e6c`). **Aucune fusion faite, aucun commit, aucun push.** Base `labuse` lue en lecture seule
(`SET default_transaction_read_only=on`). La fusion a été **simulée** avec `git merge-tree --write-tree`
(n'écrit ni l'arbre de travail ni une branche) pour voir exactement ce qu'elle apporterait.

## 0. Ce qui a été mesuré

| | |
|---|---|
| `main` (Mac, en production) | `5d1385e6c` — 220 commits depuis l'ancêtre commun |
| `origin/main` (GitHub) | `c70541275` ← `0df702128`, 27/11, auteur « Vic » |
| Ancêtre commun | `86e338924` (25/11 08:39) |
| Fichiers différents main ↔ origin/main | **97** |
| … dont la version GitHub est **inconnue** de tout l'historique du Mac | **81** |
| … dont la version GitHub est une **ancienne version du Mac** (déjà dépassée) | 14 |
| … absents de GitHub (ajoutés par le Mac) | 2 (`reports/DEPLOY-1127*.md`) |
| Conflits prévus par la fusion simulée | **26** (comme annoncé) |

Les 81 fichiers inconnus se répartissent ainsi : 39 modifiés des deux côtés depuis l'ancêtre, 24 modifiés
par GitHub seul (le Mac ne les a pas touchés), 17 fichiers neufs, 1 ajouté des deux côtés
(`tests/test_assemblage_fix4.py`).

Le commit `c70541275` touche 660 fichiers, mais **seuls 97 diffèrent du Mac** : le reste était déjà arrivé
sur le Mac par d'autres fusions. Son message dit qu'il « consolide (…) les correctifs applicatifs livrés
directement en production » : une partie de ces changements a peut-être déjà tourné sur le serveur.

> **Lecture de la suite.** Le « ce que GitHub apporte » ci-dessous est le diff **main → résultat de la
> fusion simulée**, pas le diff ancêtre → GitHub : ce dernier gonfle les chiffres avec du travail que le
> Mac a déjà.

---

## 1. ⚠ Ce qui peut changer un chiffre servi ou le classement des parcelles

Rappel : `q_v20` est **stocké** (`score_labuse`, 433 229 lignes). Aucune de ces modifications ne le change
tant qu'on ne relance pas un calcul (cascade, résiduel, scoring). Elles changent : (a) ce que l'API calcule
**à la volée** dès le déploiement (fiche, Gabarit, Étude, filtres de la liste et de la carte) ; (b) le
**prochain** classement. La preuve que q_v20 ne bouge pas sera faite à l'étape 3.

### 1.1 `config/plu_destinations/97409_saint_andre.yaml` — Saint-André UA/UA1 réécrites (CONFLIT) — **le plus lourd**

GitHub passe Saint-André, en UA et UA1, sur la **modification n° 1 du 22/09/2023** (`Affaire-12-Annexe1.pdf`)
au lieu du règlement 2019. Ajouts : `meta.documents_par_zone.{ua,ua1}` (document, URL, millésime
2023-09-22, `note_locale`) ; nouvelles citations et pages. Changements **de valeur** (comparaison
champ par champ des deux YAML) :

| Zone | Règle | Mac (2019) | GitHub (modif. 2023) |
|---|---|---|---|
| UA, UA1 | hauteur égout 14 m / faîtage 17 m | `valide` | **`propose`** (même valeur) |
| UA, UA1 | emprise au sol (CES) | absente | **60 % `valide`** |
| UA1 | pleine terre | absente | **20 % `valide`** |
| UA | recul voie | min 4 / max 4 m `valide` | **plus de valeur, `propose`** |
| UA, UA1 | entre constructions | UA : 8 m entre ouvertures (`conditionnelle`) | **H/2 cumulée, min 3 m** `valide` |
| UA | implantation fond | `limite_sous_conditions` `valide` | `retrait_obligatoire` `propose` |
| UA, UA1 | implantation latérales | `valide` | `propose` |
| UA1 | limites séparatives | — | min 3 m `valide` |
| UA1 | recul voie, stationnement | — | `propose` |

**Effet sur le moteur** : `faisabilite/zonage._regles_sdp_non_validees` déclare la capacité **non
calculable** dès qu'une feuille SDP (hauteur, CES, reculs, pleine terre) est `propose` avec une valeur. Avec
la hauteur passée en `propose`, **toute la zone UA et UA1 de Saint-André tombe en « règle PLU non
validée »** : la surface constructible n'est plus chiffrée.
Mesure en base (`parcel_residuel`, résiduel servi) : UA **643** parcelles dont **348** avec SDP > 0
(capacité totale servie 455 944 m²) ; UA1 **110** parcelles dont **44** avec SDP > 0 (26 986 m²). Ce sont
donc **392 parcelles et environ 483 000 m² de SDP** qui passeraient à « non chiffré » : tout de suite dans
le Gabarit, l'Étude et la fiche (calcul à la volée), puis dans le résiduel et le classement au prochain
calcul.
Côté Mac, ce fichier n'a reçu qu'une modification depuis l'ancêtre (`14d0a92f1`, UC espaces libres 40 %),
que GitHub contient aussi. GitHub **efface** au passage les notes MOTEUR-VERITE-FIX-1/FIX-2 sur le recul
voie UA.
→ **Décision demandée** (§5, Q1).

### 1.2 `src/labuse/models.py` — fonction SQL `labuse_ppr_couleur` : PM1 → NULL (fusion propre)

Ajout d'une première branche `WHEN suptype='PM1' THEN NULL`. Cette fonction sert de prédicat unique « zone
interdite » (`<> 'bleu'`) au calcul de capacité (`faisabilite/db.py` : 9 requêtes), au Gabarit
(`gabarit/builder.py`), à la cascade (`context.union_coverage_interdit`) et à la fiche
(`api/servitudes.py`). Aujourd'hui, les **2 assiettes PM1 de Saint-Philippe** (subtype `i`, couleur
`autre`, 5,0 km² et 0,39 km²) sont traitées **comme du rouge** : c'est voulu côté Mac (NU-D-001, « code
non classé `i` traité en ROUGE par prudence »). Avec GitHub, elles ne compteraient plus du tout. Parcelles
touchées : **1 243** (Saint-Philippe 1 237, Saint-Joseph 6), dont **1 213** sans autre PPR. Effet sur la
capacité aujourd'hui : nul, car ces 1 243 parcelles portent déjà une cause PLU (`hors_plu` ou
`zone_non_constructible`) et aucune n'a de SDP chiffrée. Prend effet au prochain `ensure_schema`
(déploiement).

### 1.3 `src/labuse/cascade/layers/phase1.py` — RisquesLayer (fusion propre)

- **PM1 exclues** du calcul PPR (`suptype == 'PM1'` filtré avant le test rouge et avant la boucle
  bleu/périmètre). Dans q_v20, ces 1 240 parcelles de Saint-Philippe et Saint-Joseph portent toutes un
  motif PPR (890 en `NC` non exclues, 336 en `NC` exclues, 14 en bande 0 exclues). Au **prochain** passage
  de la cascade, elles perdraient ce motif et, si la couverture rouge atteignait 50 %, leur exclusion PPR.
  Leur bande dépend surtout du PLU (`hors_plu`) : un changement de bande est possible, sans être sûr.
- **Aléas** : un aléa de niveau `negligeable` devient un `passed`, sans aucun signal (avant : `soft_flag`
  de sévérité « moyen » par défaut). Le libellé dit désormais « très fort / très élevé / élevé »,
  mentionne le document et la date du porter à connaissance, et la source passe de `SRC_GEORISQUES` à
  `SRC_DEAL_PPR`. Sévérités inchangées pour faible, moyen et fort. **Base actuelle : 0 aléa
  `negligeable`** (547 fort, 366 moyen, 180 faible) : rien ne change tant qu'on ne ré-ingère pas les aléas
  (voir 1.8).

### 1.4 `src/labuse/ppr.py` — 1 ligne (fusion propre)

`lire_zones_interdites_wkt` ajoute `AND labuse_ppr_couleur(subtype,attrs) IS NOT NULL`. Avec la
fonction actuelle, aucune ligne PPR n'a de couleur NULL en base (0 sur 164) : aucun effet aujourd'hui.
Combiné à 1.2, les PM1 sortiraient des zones interdites du Gabarit et de l'implantation.

### 1.5 `src/labuse/faisabilite/engine.py` — libellé seulement (fusion propre)

`cause_libelle('regle_plu_non_validee')` : « règle PLU de la zone X non validée » devient « la surface
constructible ne peut pas être chiffrée par Labuse pour la zone X ». Aucun calcul ne change. (Les ajouts
de mixité que le diff ancêtre → GitHub montre ici sont déjà sur le Mac.)

### 1.6 `src/labuse/verdict_servi.py` — avertissement (fusion propre)

Pour une cause **incertaine** (ni `cause_certaine`, ni `assiette_a_verifier`), l'avertissement servi
devient `cause_libelle(...)` (« Analyse incomplète — … ») au lieu de « Pas de potentiel constructible
résiduel — rien à bâtir ». Les deux restent non nuls, donc `declasse=True` est **inchangé** : ni palier ni
rang ne bougent, seuls le texte du motif et de l'avertissement changent.

### 1.7 `src/labuse/plu/destinations.py` + `faisabilite/zonage.py` — métadonnées par zone (fusion propre)

`reglement_meta(commune, zone)`, `etat_commune(commune, zone)` et `reglement_source(commune, zone)`
superposent `documents_par_zone[zone]` aux métadonnées de la commune et exposent `note_locale`. Seuls
l'URL, le document, le millésime et la note changent, et seulement là où un YAML déclare
`documents_par_zone` (aujourd'hui Saint-André UA/UA1, voir 1.1). Les règles et l'état de calibrage ne
changent pas. Prépare le 1.1, sans effet propre sur les chiffres.

### 1.8 Ingestion des risques — sans effet avant ré-ingestion (fusions propres)

- `ingestion/layers_ingest.py` : `ingest_ppr_zone` lit `PPR_APPROUVE` **et** `PPL_approuves` (PPRL),
  **ne se rabat plus** sur le PM1 et **lève une erreur** si le flux est vide (avant : 0 ligne, puis repli
  PM1) ; `ingest_georisque_alea` lit les 4 couches avec des contrôles stricts (géographie, degré), ajoute
  `NUL_A_NEGLIGEABLE`/`NEGLIGEABLE`→`negligeable` et `TRES_FORT`→fort/`tres_fort`, lit le PAC Saint-Denis
  du 26/11/2026 sous le code 97400, et rafraîchit dans la même transaction `spatial_layers_sub`,
  `tuyau_subdivise`, les tuiles et le `fiche_cache` de la commune. Prescriptions GPU **par partition
  `DU_<insee>`** au lieu de la bbox (MISE-EN-LIGNE-7). Trait de côte : **INEC 2026, profils Cerema P0**
  (remplace le SHP 06/2018 ; `trait_de_cote` sert d'exclusion et de signal dans la cascade). PatriNat :
  `patrinat_cdl2:cdl`, les protections marines `M` sont exclues, et une réponse incomplète lève une
  erreur.
- `declarations/couches/famille_risques.yaml` : légende PPR « Information » (jaune) retirée,
  prescriptions en bleu ; aléas inondation et mouvement de terrain gagnent les classes négligeable et très
  fort, avec la note « PAC du 26/11/2026 » à Saint-Denis.
- `ingestion/georisques_layers.py` : les sols pollués hors de l'emprise de La Réunion sont écartés pour les
  communes 974.
- `cli.py` / `ingestion/run_all.py` : les purges de commune **épargnent** désormais `ppr` et
  `georisque_alea`, et l'ingestion des aléas passe en `begin_nested`.

### 1.9 `src/labuse/registre/moteurs/commune.py` + `registre/tables.py` (fusions propres)

- `pct_parcelles_couche` : pour `georisque_alea`, les polygones `niveau='negligeable'` sont exclus du % de
  parcelles touchées (chiffre de la fiche commune). Aucun effet aujourd'hui (0 négligeable).
- `tables.py` : trois **libellés de millésime** changent : bruit « CBS 4e échéance (2022) », trait de côte
  « INEC 2026 — profils Cerema P0, 1950–2020 », espaces protégés « PatriNat — WFS du 26/11/2026 ». Le
  texte affiché change, pas les données.
- `registre/lectures.py` (CONFLIT, version GitHub = ancienne version Mac) : GitHub remet `dvf_mutations`
  là où le Mac a corrigé en `dvf_mutations_parcelle`. **Le Mac garde sa version.**

### 1.10 `src/labuse/api/app.py` — filtres et compteurs servis (CONFLIT sur d'autres blocs)

- Facette « droits résiduels = **maximum** » : avant, `sdp=0` sans cause **ou** une cause autre que
  `hors_plu` ; après, `sdp=0` **et** pas d'analyse incomplète. Mesure (`parcel_residuel`, 433 229) :
  **229 971 → 217 954** parcelles (−12 017).
- `etat_bien` (carte, liste, `_q_v2_stats`) : une parcelle en analyse incomplète (16 272) ou avec une SDP
  NULL (4 255) passe à `non_mesure` au lieu de `bati_max`, ou de `bati_encore` pour une SDP NULL. Les
  compteurs de segmentation de l'accueil et du volet Résultats changent.
- `_ALEA_NIVEAU_RANG` / `_aleas_block` : les rangs très fort et négligeable sont ajoutés ; le PPR de la
  commune n'est **plus** rattaché par défaut à un aléa quand aucun document ne couvre la parcelle. Ajout
  de `provenance_alea`.
- Saint-André : `_couverture_er_saint_andre` (registre des ER de la modification 2023, contours et
  repères) est ajouté à la note du règlement et au jeton du cache de la fiche 97409.
- `/sources` : `display_name` (« INSEE RP2023 » pour les sources 66 et 133).
- Conflit `_mixite_fiche_block` : GitHub n'a pas le bloc OUTIL-ASSEMBLAGE-FIX-8 (régime SMS de
  Saint-Paul). **Le Mac garde sa version.**

### 1.11 Autres effets sur des chiffres affichés

- `api/servitudes.py` (CONFLIT) : pourcentages bornés à 0–100 ; aléa `negligeable` exclu du cumul et des
  contraintes ; libellé avec provenance (document, date du PAC) ; PM1 sorti du PPR zoné (via 1.2).
- `api/risques_arbitrage.py`, `pige/api.py`, `frontend/src/lib/format.ts` : rangs et libellés négligeable
  et très élevé ; le négligeable n'est pas compté parmi les aléas distincts (compteur fiche, Estimer et
  PDF).
- `api/moteurs.py`, `api/carnet.py`, `scripts/ingest_conso_enaf.py`, `components/outils/moteurs.tsx` :
  ZAN, consommation observée 2024–2025 et cumul 2021–2025 (Cerema), lus en `to_jsonb` (tolère l'absence
  des colonnes).
- `ingestion/iris_rp.py` + `iris_rp_2023.py` (neuf, duckdb, déjà présent dans le venv) : bascule **RP2022 →
  RP2023** (INSEE Melodi, parquet), nouvelles colonnes dont `part_65_plus_pct`, affichée quand le 60 ans
  et plus manque. `config/anc_vegetation.yaml` : ANC RP2022 → **RP2023**, fichier zone E. Sans effet avant
  ré-ingestion.
- `ingestion/bruit_cartes.py` : CBS téléchargées depuis data.gouv (shapefile) au lieu du WFS Carmen ;
  sous-types `route_lden`/`route_ln` ; `filtres/sources.py` accepte ces sous-types.
- `ingestion/ban_adresses.py` : partage d'adresse entre parcelles d'un même bâtiment recalculé sans
  `parcel_residuel_bati`, plus `_actualiser_adresses_affichees`. `ingestion/rnb.py` : ajoute les statuts
  `notUsable,demolished` et exclut les démolis du rattachement. `ingestion/scot.py` : SCoT Grand Sud
  forcé « approuvé » (modification simplifiée du 02/09/2024). Tout cela agit à la prochaine ingestion.

---

## 2. ⚠ Retours en arrière que la fusion ferait **sans conflit**

Ces fichiers fusionnent sans conflit, mais la version GitHub part d'un état plus ancien : elle **efface
une correction du Mac** présente dans l'ancêtre commun, ou en **restaure une version antérieure**
(détecté en cherchant, dans les lignes ajoutées par GitHub, des lignes d'anciennes versions du fichier
absentes de l'ancêtre, et en relevant les étiquettes FIX dans les lignes supprimées). À l'étape 2, je les
**rétablis du côté Mac** (règle « aucune correction du Mac ne disparaît ») :

| Fichier | Ce que GitHub ferait | Correction Mac effacée |
|---|---|---|
| `copilote_v2/answering.py` | remet l'outil `delais_instruction` au catalogue et dans le prompt | OUTIL-PERMIS-FIX-5 (délai jamais mesuré, non montré) |
| `copilote_v2/resume_fiche.py` | remet la carte « Instruction » (délai médian) | OUTIL-PERMIS-FIX-5 |
| `exports/robinet_fiche.py` `_c_permis` | renvoie `None` sur 0 permis et perd logements, sans-logements et annulés | OUTIL-PERMIS-FIX-6/7 |
| `ingestion/fraicheur.py` | rebranche le build hebdo `m10_delais` | OUTIL-PERMIS-FIX-8 LOT 3 (couche décommissionnée) |
| `implantation/service.py` | retire `distingue_autres_cas` du stationnement | OUTIL-PLU-FIX-7 point 2 |
| `components/outils/EtudeV6.tsx` | retire l'affichage « valeur du logement ordinaire, le barème distingue d'autres cas » | OUTIL-PLU-FIX-7 point 2 |
| `components/outils/Blocs.tsx`, `Successions.tsx` | remet le bouton vert « Réinitialiser » (RETOURS-25, RECETTE-OUTILS-1) | MINI-CORRECTIONS-2 pt 11 bis (croix en haut à droite) |
| `config/plu_destinations/97409_saint_andre.yaml` | supprime les notes MOTEUR-VERITE-FIX-1/2 (recul voie UA) | voir §1.1 |
| `tests/test_relief_carte.py` (version GitHub = ancienne version Mac) | **ré-ajoute** le fichier que le Mac a renommé (`6b51c5bb1`) à cause d'un **doublon de nom** avec `tests/gabarit/` | casserait la collecte pytest → **ne pas le ré-ajouter** |

Et dans les conflits, la version GitHub est **plus ancienne** que celle du Mac (le Mac prime, rien à
reprendre) : `veille_promoteurs.py` (FIX-16 pétitionnaire, `depot_date_sql`), `pc_caducs.py`
(`today_reunion`), `dvf_marche.py` (terrain nu FIX-4 LOT 1), `modules.py` (`parution`), `projets.py`
(statut CRM via `crm_columns`), `Gabarit.tsx` (phrase RETOURS-28), `moteurs.tsx` (`Number(...)||0`
fabriquerait « 0 logements », corrigé par TESTS-1127), `lectures.py`, `api.ts` (champs SCAN-FIX-1/2),
`types.ts` (doublon `effectif`), `Header.tsx`, `MapToolbar.tsx`, `MapView.tsx`, `provenance.py`,
`tests/test_communes_fix6.py`, `tests/test_assemblage_fix4.py`.

---

## 3. Inventaire des 81 fichiers par thème (une ligne : ce que GitHub apporte)

`[C]` = conflit prévu · `[S]` = sensible (§1) · `[R]` = retour en arrière à neutraliser (§2) · `[N]` = fichier neuf.

### 3.1 PLU Saint-André (modification n° 1 du 22/09/2023)
- `config/plu_destinations/97409_saint_andre.yaml` [C][S][R] — règles UA/UA1 de la modification 2023, avec `documents_par_zone` (§1.1).
- `declarations/couches/saint_andre_lineaire_commercial.yaml` [N] — couche « linéaires commerciaux protégés » (tuiles `plu_lineaire_commercial`).
- `declarations/couches/saint_andre_reperes_er.yaml` [N] — couche « ER, repères indicatifs » (tuiles `plu_repere_er`).
- `src/labuse/plu/destinations.py` [S] — métadonnées du règlement par zone (§1.7).
- `src/labuse/faisabilite/zonage.py` [S] — `reglement_source(commune, zone)` et `note_locale` (§1.7).
- `src/labuse/plu_reglement.py` — URL du règlement par zone ; `note_locale` servie en zone calibrée.
- `src/labuse/copilote_v2/outils.py` — `reglement_source(commune, zone)` pour la source affichée.
- `src/labuse/implantation/service.py` [C][R] — lien « Lire l'article » et millésime par zone ; retire `distingue_autres_cas` (§2).
- `frontend/src/components/fiche/blocks.tsx` — note ER et liens (registre, délibération, plans 2019) sur la fiche 97409.

### 3.2 Risques : PPR, PM1, aléas DEAL, PAC
- `src/labuse/cascade/layers/phase1.py` [S] — PM1 hors calcul PPR ; aléa négligeable sans signal (§1.3).
- `src/labuse/models.py` [S] — `labuse_ppr_couleur` : PM1 → NULL (§1.2).
- `src/labuse/ppr.py` [S] — zones interdites limitées aux couleurs non NULL (§1.4).
- `src/labuse/api/servitudes.py` [C] — aléas : classes, provenance, bornes 0–100 ; PM1 hors PPR zoné (§1.11).
- `src/labuse/api/risques_arbitrage.py` — rangs et libellés négligeable / très élevé.
- `src/labuse/pige/api.py` — négligeable exclu des aléas distincts et des lignes risques.
- `src/labuse/registre/moteurs/commune.py` [S] — négligeable exclu du % de parcelles (§1.9).
- `src/labuse/ingestion/layers_ingest.py` [S] — PPR et PPRL stricts sans repli PM1, aléas DEAL stricts, rafraîchissement des dérivés, prescriptions par partition, INEC, PatriNat (§1.8).
- `src/labuse/ingestion/georisques_layers.py` — sols pollués hors emprise Réunion écartés.
- `declarations/couches/famille_risques.yaml` — légendes PPR et aléas (négligeable, très fort, PAC).
- `src/labuse/cli.py` — purge épargnant `ppr`/`georisque_alea` ; aléas en sous-transaction.
- `src/labuse/ingestion/run_all.py` — même épargne à la purge de commune.
- `tests/test_lecteurs_ppr_pac.py` [N] — PM1, carte d'aléa et zonage PPR ont trois effets distincts.

### 3.3 Prescriptions GPU et contrôles indépendants (MISE-EN-LIGNE-6/7/8)
- `scripts/controle_prescriptions_gpu.py` [N] — contrôle GPU / base servie par différence d'aire (n'importe rien de LABUSE).
- `scripts/controle_sup_ppr.py` [N] — même contrôle pour PPR et SUP (lecture seule).
- `scripts/corriger_prescriptions_lot4.py` [N] — ré-ingère les prescriptions de 4 communes après archivage.
- `scripts/mise_en_ligne_8_prescriptions.sh` [N] — envoi en prod des prescriptions corrigées (97402/97412/97414/97419).
- `tests/test_controle_prescriptions_seuil.py` [N] — plancher de bruit de 200 m² (GeometryCollection).
- `tests/test_gpu_prescriptions_partition.py` [N] — ingestion par partition, pagination comprise.

### 3.4 Capacité, potentiel, verdict servi (fiche « SDP non chiffrée », commit `0df702128`)
- `src/labuse/faisabilite/engine.py` [S] — libellé « ne peut pas être chiffrée par Labuse » (§1.5).
- `src/labuse/verdict_servi.py` [S] — avertissement « Analyse incomplète » pour les causes incertaines (§1.6).
- `src/labuse/api/app.py` [C][S] — facette « maximum » et `etat_bien` sans les analyses incomplètes, aléas, ER Saint-André, `display_name` (§1.10).
- `frontend/src/components/fiche/constructibilite.tsx` — `libellePotentielNonChiffre` ; puce « non chiffré » ; zone « statut à vérifier ».
- `frontend/src/components/fiche/Fiche.tsx` [C] — tuile et verdict « SDP non chiffrée » (à combiner avec le `tuileSdp`/`motifSdpAbsente` du Mac).
- `frontend/src/lib/types.ts` [C] — `display_name`, `provenance_alea`, `part_65_plus_pct` (doublon `effectif` à écarter).

### 3.5 Démographie, ANC, ZAN, bruit, SCoT, adresses (sources)
- `src/labuse/ingestion/iris_rp.py` — bascule RP2023, colonnes ajoutées par `ALTER … IF NOT EXISTS`.
- `src/labuse/ingestion/iris_rp_2023.py` [N] — lecteur RP2023 de l'INSEE Melodi (duckdb).
- `config/anc_vegetation.yaml` — ANC INSEE RP2022 → RP2023 (zone E).
- `src/labuse/exports/miroir.py` — tuile « 65 ans et plus » en repli.
- `src/labuse/exports/blocs/autour.py` — idem dans le PDF.
- `frontend/src/components/fiche/autour.tsx` — idem sur la fiche.
- `scripts/ingest_conso_enaf.py` — consommation ENAF 2024–2025 et 2021–2025 (Cerema).
- `src/labuse/api/moteurs.py` — ZAN : bloc `consommation_observee`.
- `src/labuse/api/carnet.py` — carnet de secteur : mêmes colonnes ENAF.
- `src/labuse/ingestion/bruit_cartes.py` — CBS depuis data.gouv (shapefile), deux contours de type C.
- `src/labuse/filtres/sources.py` — sous-types `route_lden`/`route_ln` acceptés.
- `src/labuse/registre/tables.py` [S] — trois libellés de millésime (§1.9).
- `src/labuse/ingestion/archives_littoral.py` [N] — lecteur des archives Cerema (INEC, shapefile 2975).
- `src/labuse/ingestion/scot.py` — SCoT Grand Sud approuvé (modification simplifiée du 02/09/2024).
- `src/labuse/ingestion/ban_adresses.py` — partage d'adresse recalculé et adresse affichée actualisée.
- `src/labuse/ingestion/rnb.py` — statuts démolis et inutilisables ingérés, démolis exclus du rattachement.
- `src/labuse/config.py` — `mnt5m_path` (MNT 5 m).
- `frontend/src/components/sources/SourcesPage.tsx` — nom public des sources INSEE (`display_name`).
- `frontend/src/lib/format.ts` — intensités négligeable, élevé, très élevé.

### 3.6 Permis, Copilote, exports
- `src/labuse/copilote_v2/answering.py` [R] — remet `delais_instruction` (§2).
- `src/labuse/copilote_v2/resume_fiche.py` [R] — remet la carte « Instruction » (§2).
- `src/labuse/exports/robinet_fiche.py` [R] — `_c_permis` simplifié (§2).
- `src/labuse/ingestion/fraicheur.py` [R] — rebranche `m10_delais` (§2).
- `src/labuse/ingestion/dvf_marche.py` [C] — version plus ancienne (pas de terrain nu FIX-4) ; le Mac prime.
- `src/labuse/api/modules.py` [C] — sans le champ `parution` ; le Mac prime.
- `src/labuse/api/projets.py` [C] — réactivation de projet sans recalage du statut CRM ; le Mac prime.
- `src/labuse/exports/provenance.py` [C] — un commentaire (relief) en moins ; le Mac prime.

### 3.7 Interface (outils, carte, en-tête)
- `frontend/src/App.tsx` [C] — une ligne vide (conflit cosmétique).
- `frontend/src/main.tsx` [C] — retire le routage Gabarit hors bureau (le Mac prime) ; déplace l'import `useApp` (doublon à éviter).
- `frontend/src/components/header/Header.tsx` [C] — forme plus ancienne de la recherche propriétaire ; le Mac prime.
- `frontend/src/components/map/MapToolbar.tsx` [C] — texte du menu Relief sans « zoom 15 » ; le Mac prime.
- `frontend/src/components/map/MapView.tsx` [C] — ordre d'import et un commentaire ; le Mac prime.
- `frontend/src/lib/api.ts` [C] — sans les champs SCAN-FIX-1/2 d'`OperationPromoteur` ; le Mac prime.
- `frontend/src/components/outils/EtudeV6.tsx` [C][R] — `?? 0` sur les logements ; retire `distingue_autres_cas` (§2).
- `frontend/src/components/outils/moteurs.tsx` [C] — ZAN observé (à prendre) ; `Number()||0` (à écarter).
- `frontend/src/components/outils/registry.ts` [C] — `descSmall: true` sur Blocs fonciers.
- `frontend/src/components/outils/Blocs.tsx` [R] — bouton « Réinitialiser » vert (§2).
- `frontend/src/components/outils/Successions.tsx` [R] — idem (§2).
- `frontend/src/components/outils/VeillePromoteurs.tsx` [C] — « nom inconnu » contre « (propriétaire non nommé) » du Mac ; le Mac prime.

### 3.8 Rapports, scripts d'exploitation, tests
- `reports/MISE-EN-LIGNE-4.md` [N] — redéploiement openpyxl du 21/11 (q_v20 intact, 433 229).
- `reports/MISE-EN-LIGNE-5.md` [N] — préparation serveur du 22/11 (sauvegarde, purge déjà faite, PLU minimal, ARRÊT au LOT 3).
- `reports/MISE-EN-LIGNE-6.md` [N] — comparaison des prescriptions Bras-Panon et Saint-Joseph (ARRÊT, rien ingéré).
- `scripts/mise_en_ligne_5_plu.sh` [N] — geste PLU minimal en prod (idurba 97408/97411).
- `scripts/mise_en_ligne_5_purge.sh` [N] — purge des runs morts (liste figée MENAGE-PROD-1).
- `scripts/_etude_audit_fix1_pdfs.py` [N] — génère les PDF « après » d'ETUDE-AUDIT-FIX-1 (utilitaire hors suite).
- `tests/test_assemblage_fix4.py` [C] — ajouté des deux côtés ; GitHub renomme un test ; le Mac prime (FIX-9 LOT 3b).
- `tests/test_communes_fix6.py` [C] — même assertion, formatage différent ; le Mac prime (commentaire FIX-13).

---

## 4. Les 26 conflits et le sens de résolution prévu (étape 2)

| # | Fichier | Résolution prévue |
|---|---|---|
| 1 | `config/plu_destinations/97409_saint_andre.yaml` | **selon Q1** |
| 2 | `frontend/src/App.tsx` | Mac (ligne vide) |
| 3 | `frontend/src/components/fiche/Fiche.tsx` | **les deux** : `tuileSdp` et `motifSdpAbsente` du Mac + `libelleNonChiffre` de GitHub (verdict, repli, contexte) |
| 4 | `frontend/src/components/header/Header.tsx` | Mac |
| 5 | `frontend/src/components/map/MapToolbar.tsx` | Mac |
| 6 | `frontend/src/components/map/MapView.tsx` | Mac |
| 7 | `frontend/src/components/outils/EtudeV6.tsx` | Mac (+ rétablir `distingue_autres_cas`) |
| 8 | `frontend/src/components/outils/Gabarit.tsx` | Mac (phrase RETOURS-28) |
| 9 | `frontend/src/components/outils/VeillePromoteurs.tsx` | Mac |
| 10 | `frontend/src/components/outils/moteurs.tsx` | Mac pour `Number()` ; GitHub pour le bloc ZAN (fusionné sans conflit) |
| 11 | `frontend/src/components/outils/registry.ts` | les deux (`descSmall: true`, sans contradiction) |
| 12 | `frontend/src/lib/api.ts` | Mac |
| 13 | `frontend/src/lib/types.ts` | Mac (un seul `effectif`) + ajouts GitHub sans conflit |
| 14 | `frontend/src/main.tsx` | Mac (un seul import `useApp`) |
| 15 | `src/labuse/api/app.py` | les deux : ER Saint-André de GitHub (selon Q1) + bloc SMS Saint-Paul du Mac |
| 16 | `src/labuse/api/modules.py` | Mac (`parution`) |
| 17 | `src/labuse/api/projets.py` | Mac (statut CRM) |
| 18 | `src/labuse/api/servitudes.py` | les deux : bornes, classes et provenance de GitHub (selon Q2) dans la structure du Mac |
| 19 | `src/labuse/api/veille_promoteurs.py` | Mac |
| 20 | `src/labuse/exports/provenance.py` | Mac |
| 21 | `src/labuse/implantation/service.py` | les deux : URL et millésime par zone de GitHub + `distingue_autres_cas` du Mac |
| 22 | `src/labuse/ingestion/dvf_marche.py` | Mac |
| 23 | `src/labuse/ingestion/pc_caducs.py` | Mac |
| 24 | `src/labuse/registre/lectures.py` | Mac (`dvf_mutations_parcelle`) |
| 25 | `tests/test_assemblage_fix4.py` | Mac |
| 26 | `tests/test_communes_fix6.py` | Mac |

Plus les retours en arrière sans conflit du §2, à neutraliser dans le même commit de fusion, et
`tests/test_relief_carte.py` à ne pas ré-ajouter.

---

## 5. Décisions demandées avant l'étape 2

- **Q1 — Saint-André UA/UA1.** Prendre les règles de la modification 2023 de GitHub ? Si oui, 392
  parcelles UA/UA1 (environ 483 000 m² de SDP servie) passent à « surface non chiffrée », parce que la
  hauteur est en `propose`. Si non, on garde les règles 2019 du Mac et on ne reprend que l'habillage
  (documents par zone, note locale, couches ER et linéaire commercial, liens) : aucun chiffre ne bouge.
  *Ma recommandation : la seconde option à cette étape. Un changement de calcul de cette taille mérite
  son propre mandat, avec mesure avant/après.*
- **Q2 — PM1 Saint-Philippe hors du rouge** (`models.py` + `phase1.py` + `ppr.py` + `servitudes.py`).
  GitHub annule la prudence NU-D-001 (« code `i` non classé = rouge ») pour les 2 assiettes PM1 : 1 243
  parcelles concernées. Capacité servie inchangée aujourd'hui (causes PLU) ; motif PPR et éventuelles
  exclusions retirés au prochain passage de la cascade. Prendre ou écarter ?
- **Q3 — Facette « maximum » et `etat_bien`** (`app.py`). La facette passe de 229 971 à 217 954
  parcelles et les analyses incomplètes deviennent « non mesuré » dans la carte et les compteurs.
  Cohérent avec la boussole du Mac (« le doute ne classe pas »), mais les chiffres servis changent.
  Prendre ?
- Tout le reste (§3 hors [R], ingestions, couches, RP2023, ENAF, contrôles) est **pris** sans effet
  immédiat sur les chiffres. Tous les [R] sont **neutralisés**, le Mac prime.

*Méthode et sorties brutes (classement des 97 fichiers, liste des conflits, diffs par fichier) dans le
scratchpad de session ; reproductibles avec `git merge-tree --write-tree main origin/main`.*
