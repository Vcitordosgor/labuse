# CORRECTION-1 — compte rendu de la bascule et de la preuve (29/11/2026)

Branche `fix/correction-1` (worktree `~/Desktop/labuse-correction-1`), commits locaux, **ni push ni fusion**.
Bascule lancée sur « GO BASCULE » du commanditaire.

## 1. Fenêtre et précautions

- **Sessions** sur `labuse` au lancement : uniquement des connexions de pool **inactives**, aucune requête en cours.
- **Disque** : 22 Go libres avant et après.
- **Caches** (non vides au moment de la bascule) : sauvegardés avant toute écriture, avec empreintes identiques aux originaux.
  - `fiche_cache_bak_correction1__20261129_210847` (18 lignes) ;
  - `commune_contexte_cache_bak_correction1__20261129_210847` (16 lignes).

## 2. Bascule (`bascule_2026_labuse.py --go --sans-bodacc`) — 34 s, code de retour OK

| Table | Avant | Après |
|---|---|---|
| `parcelle_personne_morale` | 82 701 / −545725838001 | 84 045 / −237445650837 (principal 2026, + `droit_code`, `droit_label`) |
| `pm_proprietaires_millesimes` | 461 570 / −348291045160 | 544 271 / −360363728169 (+ archive 2025, 82 701) |
| `parcelle_pm_droit` | absente | 178 224 / 399242977170 (droits 2025 + 2026) |
| `bodacc_depots` | 14 078 / 32159547385 | **inchangée** (étape sautée) |
| `parcel_blocs` | 11 222 / 100254397671 | 11 181 / 122399566072 (= simulation) |
| `parcel_bloc_membres` | 59 870 / −763547523122 | 60 640 / −62054401511 |

- **Sauvegarde #1 à conserver** : `_bascule_bak__1__*`. Retour arrière :
  `--rollback --sauvegarde 1 --confirme labuse@7648954216930168276:5432`.
- **Après la bascule**, purge de `fiche_cache` (2 fiches dont le propriétaire change, puis 3 fiches recalculées pendant la preuve) et de `commune_contexte_cache` (16 → 0, recalcul à la demande).

## 3. Garde-fous

- `q_v20` : **433 229 / −444371845711, identique**.
- `data_sources` (ligne BODACC) : `last_sync_at` inchangé (2026-09-14 22:55:24+04).
- **Bilans** : `compute_bilan_servi` sur 14 témoins + 200 parcelles → **0 différence sur 214** contre `bilans_avant.json`.
- **Titulaires non propriétaires** servis : **1 577** (le chiffre prévu).
- Table d'attente `parcelle_pm_droit_staging` : supprimée.

## 4. Tests

- **CORRECTION-1** (`test_correction1_proprietaire`, `_titulaire`, `_structure`) : **30/30 verts** sur la base basculée.
- Le témoin 9 a été reformulé : la SAFER est aussi propriétaire (P et B) ailleurs. L'invariant testé est « aucun membre de bloc dont la société n'est pas propriétaire », vérifié à 0 sur l'île.
- **Non-régression** ciblée : 108 tests back ; front : `tsc` + 44 tests vitest.
- Les 6 échecs de `test_notifications_m85` et l'échec de `test_circuit2_lot6` existaient déjà sur `main`.

## 5. Preuve par l'écran réel et les PDF (application de la branche, ports 7711 / 10511)

Extraits dans `preuves/` : `fiche_api_temoins.txt`, `titulaires_HM0085.json`, `ecrans_api.txt`, `pdf_extraits.txt`, `courrier_composer.txt`, et les 3 PDF.

**Fiches**

| Écran | Constat |
|---|---|
| Fiche `97415000HM0085` | Identité **BATIPRO** (SIREN 310837133) ; « Autres titulaires : + 1 titulaire » = SELARL FRANKLIN BACH, Gérant / mandataire ; plus aucun « changement » 2024 → 2025 |
| Fiche `97419000AH0185` | « **Emphytéote : BONNE ESPERANCE** — n'est pas le propriétaire — propriétaire non identifié dans le fichier des personnes morales (DGFiP) » ; bloc « Historique du titulaire (DGFiP) » |
| Fiches BX0085 / CH0073 / BK0403 / BD0026 | Commune de Saint-Denis / ministère de l'Économie / Grand Sud Sauvage Développement / Tereos Océan Indien, avec le gérant ou l'emphytéote en autre titulaire |

**Outils**

| Écran | Constat |
|---|---|
| Blocs Saint-Paul | 741 blocs, aucun « SELARL FRANKLIN BACH » ; 756 publics et parapublics masqués |
| Blocs Saint-Joseph | 1 bloc Grand Sud Sauvage Développement (14 parcelles) |
| Blocs, SIDR (SEM) | 0 bloc par défaut ; 457 blocs avec la case « Inclure les propriétaires publics et parapublics » |
| Successions | 5 364 lignes ; BV1174, AZ0083, IB0065, AE0045 absentes |
| Courrier HM0085 | « SAS BATIPRO — au siège social déclaré », 190 rue des Deux Canons, Saint-Denis |
| Courrier AH0185 | bloqué, code `proprio_non_identifie` |
| Scan patrimoine SIDR | 4 140 parcelles recensées en 2026 ; par droit : propriété 4 118, gestion 9, autres 13 |

**PDF**

| Document | Constat |
|---|---|
| Dossier HM0085 | « Personne morale — BATIPRO — propriétaire depuis au moins 2025 » ; frise « ELARL FRANKLIN BACH (2019–2020) · SELARL FRANKLIN BACH (2021–2024) · BATIPRO (2025–2026) » |
| Dossier AH0185 | « Propriétaire non identifié (Emphytéote : BONNE ESPERANCE). » ; frise « … · Emphytéote : BONNE ESPERANCE » |
| Comparatif BK0403 + HM0085 | « personne morale » pour les deux |

## 6. Défauts trouvés pendant la preuve, corrigés dans le code (aucune écriture)

1. **Faux changements de propriétaire 2024 → 2025.**
   - Cause : l'archive 2025 suit la nouvelle règle, les archives 2019-2024 l'ancienne (« 1re ligne »). Cela créait 1 457 faux « changements » (historique de la fiche, Acquisitions de Communes, Étude de zone).
   - Correction : une transition dont l'ancien titulaire est toujours au fichier n'est plus un changement (`proprietaire_historique.sql_encore_titulaire`).
2. **Historique présentant l'emphytéote comme propriétaire** : le rôle est désormais affiché, et le titre du bloc devient « Historique du titulaire ».
3. **Dossier PDF**.
   - Avant : le premier nom couvrait toute la frise (« ELARL FRANKLIN BACH (2019–2026) »), et l'emphytéote recevait « propriétaire depuis au moins 2019 ».
   - Après : frise par segments, ancienneté calculée sur le titulaire actuel, omise pour un non-propriétaire.

## 7. Reste à décider ou à faire

1. ~~**Archives 2019-2024 construites avec l'ancienne règle.**~~ **Fait** le 29/11/2026 au soir sur « GO RÉARCHIVAGE » : voir § 8.
2. **Successions, effet de données 2026.**
   - « GRAND MOKA DE », codée GFA en 2025 puis « STE » dans le fichier 2026, sort du filtre de formes : **188 lignes**, une seule société. 6 autres lignes sont passées en « SAS ».
   - Au total, Successions : 5 735 → 5 364, soit 177 retirées prévues + 194.
   - Décision : ajouter « STE » au filtre, ou reprendre la forme d'un millésime précédent.
3. **L'application en service (port 8000) tourne avec `main`.** Elle lit les données basculées avec l'ancien code :
   - les propriétaires corrigés s'affichent ;
   - mais les 1 577 titulaires non propriétaires y apparaissent encore comme propriétaires, sans filtre Successions ni Courrier.
   - Fusion de la branche : décision du commanditaire.
4. **La note du runbook** « propriétaires 2026 ; classement sur la photo 2025 » n'est **pas encore affichée** à l'écran.

## 8. Réarchivage des millésimes 2019-2024 (« GO RÉARCHIVAGE », 29/11/2026 au soir)

Autorisation limitée à `pm_proprietaires_millesimes` et à la purge des caches (`REARCHIVAGE-LISTE.md`). Journal complet : `preuves/rearchivage_go.log`.

### Fenêtre et précautions

- **Sessions** sur `labuse` : 21 connexions de pool inactives, aucune requête en cours.
- **Disque** : 21 Go libres avant, 20 Go après (seuil 10 Go).
- **Caches sauvegardés** avant écriture : `fiche_cache_bak_rearchivage__20261129_215022` (22 lignes), `commune_contexte_cache_bak_rearchivage__20261129_215022` (0 ligne).

### Écriture et empreintes (`correction1_rearchivage.py --go`)

| `pm_proprietaires_millesimes` | Lignes | Empreinte (Σ hashtext) |
|---|---|---|
| Avant | 544 271 | −360363728169 |
| Sauvegarde `_rearchivage_bak__20261129_215153` | 544 271 | −360363728169 (identique) |
| Après | 544 271 | −1219434981647 |

- Lignes par millésime **inchangées** : 2019 72 709 · 2020 74 029 · 2021 76 270 · 2022 78 056 · 2023 79 345 · 2024 81 161 · 2025 82 701.
- 2019-2024 réinsérés depuis les fichiers officiels, règle « propriétaire d'abord », avec `droit_code` / `droit_label` ; 2025 : droit renseigné sur 82 701 lignes.
- Aucune autre table écrite, hors purge des caches.

### Garde-fous

- `q_v20` : **433 229 / −444371845711, identique** avant et après.
- **Bilans** : 214 recalculés (`compute_bilan_servi`) contre `bilans_avant.json` → **0 différence**.
- **Caches purgés** : `fiche_cache` 22 → 0, `commune_contexte_cache` 0 → 0.
- **Tests** : 55/55 verts (CORRECTION-1, `test_pm_droits`, `test_donnees_fix1_proprietaire`, historique).

### Preuves (application de la branche, ports 7711 / 10511, API redémarrée après l'écriture)

**Frise HM0085**
- Écran (fiche › Identité) : « Historique du propriétaire · 2019 → 2026 · BATIPRO · Détention ≥ 7 ans (depuis 2019) ».
- Avant : « ELARL FRANKLIN BACH (2019–2020) · SELARL FRANKLIN BACH (2021–2024) · BATIPRO (2025–2026) ».
- API : `preuves/hist_97415000HM0085.json`, 8 millésimes BATIPRO propriétaire, 0 changement.

**Dossier PDF HM0085** (`preuves/dossier_HM0085.pdf`, précédent conservé en `dossier_HM0085_avant_rearchivage.pdf`)

| | Avant | Après |
|---|---|---|
| Verdict | « BATIPRO — propriétaire depuis au moins 2025 » | « BATIPRO — propriétaire depuis au moins **2019** » |
| Historique de détention | « ELARL FRANKLIN BACH (2019–2020) · SELARL FRANKLIN BACH (2021–2024) · BATIPRO (2025–2026) » | « **BATIPRO (2019–2026)** » |

**Frise AH0185**
- Écran : « Emphytéote : BONNE ESPERANCE n'est pas le propriétaire — propriétaire non identifié… » ; « Historique du titulaire (DGFiP) · 2019 → 2026 · Emphytéote : BONNE ESPERANCE ».
- Avant : les millésimes 2019-2024 n'avaient pas de droit.
- Après : le rôle d'emphytéote est porté sur les 8 millésimes (`preuves/hist_97419000AH0185.json`).

**Communes › Acquisitions récentes** (depuis 2022), par commune.
- Avant = sauvegarde, lue par le même code ; après = archive réécrite.
- Le total « après » est vérifié égal à la route servie pour chaque commune (`acquisitions_recentes`) ; contrôle à l'écran par `/communes/Saint-Denis/acquisitions-pm` = 709.
- Script et sortie : `preuves/acq_avant_apres.py`, `preuves/acquisitions_communes_avant_apres.json`.

| Commune | INSEE | Avant | Après | Écart | Dont 2024 (avant → après) |
|---|---|---|---|---|---|
| Les Avirons | 97401 | 62 | 62 | +0 | 5 → 5 |
| Bras-Panon | 97402 | 62 | 62 | +0 | 7 → 7 |
| Entre-Deux | 97403 | 155 | 153 | -2 | 4 → 3 |
| L'Étang-Salé | 97404 | 304 | 299 | -5 | 46 → 39 |
| Petite-Île | 97405 | 141 | 141 | +0 | 55 → 55 |
| La Plaine-des-Palmistes | 97406 | 92 | 89 | -3 | 22 → 19 |
| Le Port | 97407 | 750 | 753 | +3 | 230 → 231 |
| La Possession | 97408 | 570 | 588 | +18 | 49 → 51 |
| Saint-André | 97409 | 272 | 269 | -3 | 29 → 29 |
| Saint-Benoît | 97410 | 460 | 452 | -8 | 68 → 61 |
| Saint-Denis | 97411 | 757 | 709 | -48 | 163 → 133 |
| Saint-Joseph | 97412 | 645 | 642 | -3 | 39 → 36 |
| Saint-Leu | 97413 | 240 | 235 | -5 | 60 → 59 |
| Saint-Louis | 97414 | 383 | 376 | -7 | 56 → 51 |
| Saint-Paul | 97415 | 1045 | 1040 | -5 | 264 → 268 |
| Saint-Pierre | 97416 | 557 | 536 | -21 | 114 → 105 |
| Saint-Philippe | 97417 | 30 | 28 | -2 | 3 → 2 |
| Sainte-Marie | 97418 | 535 | 525 | -10 | 91 → 86 |
| Sainte-Rose | 97419 | 91 | 91 | +0 | 12 → 12 |
| Sainte-Suzanne | 97420 | 229 | 226 | -3 | 121 → 119 |
| Salazie | 97421 | 82 | 80 | -2 | 8 → 7 |
| Le Tampon | 97422 | 398 | 388 | -10 | 88 → 78 |
| Les Trois-Bassins | 97423 | 210 | 209 | -1 | 25 → 22 |
| Cilaos | 97424 | 47 | 42 | -5 | 15 → 13 |
| **Île** | | **8117** | **7995** | **-122** | 1 574 → 1 491 |

Par millésime d'arrivée, île :
- 2022 : 1 871 → 1 858 ;
- 2023 : 2 287 → 2 265 ;
- 2024 : 1 574 → 1 491 ;
- 2025 : 1 198 → 1 194 ;
- 2026 : 1 187 → 1 187.

La frontière 2024 → 2025 bouge peu ici : depuis le LOT 5, le filtre de lecture « ancien titulaire toujours au fichier » masquait déjà ses faux changements. La donnée est maintenant juste sans dépendre de ce filtre. Les retraits viennent des gérants qui alternaient avec le propriétaire dans les anciennes archives.

### Retour arrière (une transaction : restaure les lignes et retire les deux colonnes)

```
cd ~/Desktop/labuse-correction-1 && PYTHONPATH=src LABUSE_DATABASE_URL=postgresql+psycopg://openclaw@localhost:5432/labuse ~/Desktop/labuse/.venv/bin/python scripts/correction1_rearchivage.py --db postgresql+psycopg://openclaw@localhost:5432/labuse --rollback --sauvegarde _rearchivage_bak__20261129_215153 --confirme labuse@7648954216930168276:5432
```

Puis purger `fiche_cache` et `commune_contexte_cache`.
