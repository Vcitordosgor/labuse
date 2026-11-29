# CORRECTION-1 — réarchivage des millésimes PM 2019-2024 : liste à autoriser (ARRÊT)

**Exécuté le 29/11/2026 au soir sur « GO RÉARCHIVAGE »** (voir `COMPTE-RENDU.md` § 8). Avant cela, rien n'avait été écrit dans `labuse` pour ce réarchivage. Le script a été éprouvé sur `labuse_scanfix` (base d'essai) : exécution, retour arrière à l'identique, sauvegarde d'essai supprimée.

## Pourquoi

Depuis la bascule, deux règles cohabitent dans l'historique :
- l'archive 2025 et le millésime servi 2026 suivent la règle « propriétaire d'abord » ;
- les archives **2019 à 2024** ont été construites avec l'ancienne règle, « 1re ligne du fichier ».

Deux conséquences visibles :
- un gérant ou un emphytéote apparaît encore « propriétaire » dans la frise historique. Exemple : HM0085, où SELARL FRANKLIN BACH figure sur 2019-2024, en gérant non signalé. Les dates « propriétaire depuis… » en dépendent aussi ;
- la frontière 2024 → 2025 compte 2 751 transitions, dont environ 1 457 sans cession. Elles sont masquées à la lecture depuis le LOT 5, mais la donnée reste fausse.

## Mesure complète 2019-2024 (lecture seule, `labuse`, 29/11/2026 au soir)

Les 5 fichiers 2019-2023 ont été téléchargés (autorisation du 29/11/2026), soit 623,8 Mo de ZIP, dans `/tmp/dgfip_pm_millesimes/`. Contrôles :
- même format que 2024-2026 (24 colonnes, « Code droit » en colonne 18) ;
- **nombre de parcelles identique** à celui des archives actuelles pour chaque millésime ;
- dans les fichiers 2019-2023, la colonne ne porte que le code (« P », « G »…) : le libellé est complété par la table officielle des libellés (`pm_droits.LIBELLES_DROIT`, testé). Le groupe y est déjà stocké sous forme de chiffre (« 0 », « 4 »…), comme dans l'archive actuelle, donc pas de régression.

**Titulaire principal, par millésime :**

| Millésime | Parcelles | Inchangé | Gérant ou autre titulaire remplacé par le propriétaire | Copropriétaire réordonné | Principal sans propriétaire PM |
|---|---|---|---|---|---|
| 2019 | 72 709 | 68 724 | **3 455** | 530 | 1 316 |
| 2020 | 74 029 | 69 700 | **3 776** | 553 | 1 343 |
| 2021 | 76 270 | 73 945 | **1 751** | 574 | 1 295 |
| 2022 | 78 056 | 75 725 | **1 760** | 571 | 1 345 |
| 2023 | 79 345 | 77 842 | **936** | 567 | 1 447 |
| 2024 | 81 161 | 79 660 | **895** | 606 | 1 512 |
| **Total** | 461 570 | 445 596 | **12 573** | 3 401 | — |

**Transitions entre millésimes**, classées par la règle de l'application (`proprietaire_historique`) :
- « vrai changement » : deux SIREN réels différents ;
- « non identifiable » : transition apparente sans SIREN réel des deux côtés ;
- « même entité » : identifiant provisoire « U… » résolu en vrai SIREN, déjà ignoré à l'écran.

| Transition | Vrais changements, aujourd'hui → après | Non identifiables, aujourd'hui → après | Même entité, aujourd'hui → après |
|---|---|---|---|
| 2019 → 2020 | 627 → **612** | 1 437 → **1 024** | 10 120 → 12 427 |
| 2020 → 2021 | 972 → **1 002** | 3 458 → **1 573** | 2 025 → 3 218 |
| 2021 → 2022 | 1 431 → **1 422** | 440 → **436** | 23 → 18 |
| 2022 → 2023 | 1 365 → **1 357** | 922 → **908** | 3 → 3 |
| 2023 → 2024 | 1 303 → **1 258** | 271 → **233** | 37 → 36 |
| 2024 → 2025 | 2 007 → **951** | 648 → **261** | 96 → 72 |

Lecture :
- **la frontière de règle 2024 → 2025 disparaît** : 2 007 « vrais » changements dont environ la moitié sans cession, contre 951 après, le niveau habituel ;
- les transitions non identifiables baissent partout (−2 699 au total) ;
- la hausse « même entité » tient aux propriétaires désormais retenus, souvent passés d'un identifiant provisoire à un SIREN réel entre 2019 et 2021 ; elle est sans effet à l'écran ;
- la seule hausse de vrais changements (+30 en 2020 → 2021) correspond à des propriétaires jusque-là masqués par un gérant inchangé.

## Fichiers téléchargés (autorisation du 29/11/2026)

Jeu `fichiers-des-locaux-et-des-parcelles-des-personnes-morales` (data.economie.gouv.fr, Licence Ouverte), téléchargé par `pm_millesimes.fetch_974_csv` dans `/tmp/dgfip_pm_millesimes/`. Tailles conformes à celles annoncées par le serveur ; 21 Go libres après téléchargement.

| Millésime | ZIP | CSV 974 extrait |
|---|---|---|
| 2019 | 123 424 020 o | `PM_2019_974.csv` (16,4 Mo) |
| 2020 | 127 366 547 o | `PM_2020_974.csv` (16,9 Mo) |
| 2021 | 136 957 573 o | `PM_2021_974.csv` (17,4 Mo) |
| 2022 | 116 840 189 o | `PM_2022_974.csv` (17,8 Mo) |
| 2023 | 119 217 390 o | `PM_2023_974.csv` (18,0 Mo) |
| 2024 | (téléchargé plus tôt le 29/11) | `PM_2024_974.csv` (15,1 Mo) |

## Écritures en base (une seule table)

| Table | Écriture |
|---|---|
| `pm_proprietaires_millesimes` | + colonnes `droit_code`, `droit_label` (additives) ; millésimes 2019 à 2024 supprimés puis réinsérés depuis les fichiers officiels, titulaire principal par la règle unique (`pm_droits.principaux_depuis_csv`, propriétaire d'abord) **avec son droit** ; millésime 2025 : droit renseigné (82 701 lignes, depuis `parcelle_pm_droit` 2025) |
| `fiche_cache`, `commune_contexte_cache` | purge (frises et acquisitions recalculées), après sauvegarde datée |

**Non écrits :** `parcelle_personne_morale`, `parcelle_pm_droit`, blocs, `data_sources`, `parcel_p_score_v2`.

## Volume et disque

- `pm_proprietaires_millesimes` : 544 271 lignes (158 Mo de données, 229 Mo avec index).
- **Sauvegarde** `_rearchivage_bak__<horodatage>` : copie intégrale de la table, ≈ 160 Mo.
- Le réarchivage garde à peu près le même nombre de lignes (de 72 709 à 81 161 parcelles par millésime).
- Pic < 0,5 Go ; **21 Go libres**, donc largement au-dessus du seuil de 10 Go.

## Garde-fous et retour arrière

- Empreinte avant / après (lignes + Σ hashtext de la ligne entière) et décompte par millésime, imprimés par le script.
- `q_v20` relu avant et après : **ARRÊT** s'il bouge.
  - Le scoring (`qv12`, `qv14`) ne relit l'archive qu'au **recalcul** du V-score ; le run servi est stocké.
  - Le prochain recalcul profitera des archives corrigées.
- **Bilans** (`correction1_mesure.py --bilans` + `--comparer-bilans bilans_avant.json`) : **ARRÊT** si un chiffre bouge. Attendu : 0 ; les bilans ne lisent pas l'archive.
- **Retour arrière**, en une transaction : `--rollback --sauvegarde _rearchivage_bak__<horodatage> --confirme labuse@7648954216930168276:5432`. Il restaure les lignes et retire les colonnes ajoutées.
  - Testé sur `labuse_scanfix` le 29/11/2026 : empreinte restaurée **à l'identique** (110 891 / 516369775947).

## Code prêt sur la branche (déjà testé, 46 tests verts)

- `pm_droits.principaux_depuis_csv` : le principal d'un fichier, par la même règle que le chargement.
- `pm_droits.archive_principal_depuis_droits` écrit aussi le droit quand les colonnes existent.
- `proprietaire_historique` lit le droit de l'archive : la frise affichera « Gérant / mandataire : X » pour un millésime ancien où le titulaire principal n'est pas propriétaire.
- `scripts/correction1_rearchivage.py` : modes `--mesure`, `--empreinte`, `--go`, `--rollback`, `--purge-sauvegarde`, `--lister-sauvegardes`.

## Séquence proposée

1. ~~Autorisation n° 1 : télécharger les 5 fichiers~~ — fait.
2. ~~Mesure complète 2019-2024~~ — faite (ci-dessus). **ARRÊT.**
3. ~~**Autorisation n° 2**~~ — **fait** le 29/11/2026 (« GO RÉARCHIVAGE ») ; compte rendu au § 8 de `COMPTE-RENDU.md` : `--go`, dans une fenêtre où aucune autre session ne lit la base. Puis garde-fous, purge des caches, preuve à l'écran (frises de HM0085 et AH0185, Acquisitions de Communes) et dans les PDF (Dossier HM0085).
