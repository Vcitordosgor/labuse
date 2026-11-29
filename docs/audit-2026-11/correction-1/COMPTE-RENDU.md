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

1. **Archives 2019-2024 construites avec l'ancienne règle.** La frise de HM0085 montre encore SELARL FRANKLIN BACH pour 2019-2024, en gérant non signalé.
   - Remède : réarchiver ces millésimes à partir des fichiers officiels (ils portent le code droit), par la même règle.
   - Il faut une **écriture** dans `pm_proprietaires_millesimes` : sauvegarde, empreinte et retour arrière comme pour la bascule. **À autoriser.**
2. **Successions, effet de données 2026.**
   - « GRAND MOKA DE », codée GFA en 2025 puis « STE » dans le fichier 2026, sort du filtre de formes : **188 lignes**, une seule société. 6 autres lignes sont passées en « SAS ».
   - Au total, Successions : 5 735 → 5 364, soit 177 retirées prévues + 194.
   - Décision : ajouter « STE » au filtre, ou reprendre la forme d'un millésime précédent.
3. **L'application en service (port 8000) tourne avec `main`.** Elle lit les données basculées avec l'ancien code :
   - les propriétaires corrigés s'affichent ;
   - mais les 1 577 titulaires non propriétaires y apparaissent encore comme propriétaires, sans filtre Successions ni Courrier.
   - Fusion de la branche : décision du commanditaire.
4. **La note du runbook** « propriétaires 2026 ; classement sur la photo 2025 » n'est **pas encore affichée** à l'écran.
