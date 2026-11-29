# CORRECTION-1 — réarchivage des millésimes PM 2019-2024 : liste à autoriser (ARRÊT)

**Rien n'a été écrit dans `labuse` pour ce réarchivage.** Le script a été éprouvé sur `labuse_scanfix` (base d'essai) : exécution, retour arrière à l'identique, sauvegarde d'essai supprimée.

## Pourquoi

Depuis la bascule, deux règles cohabitent dans l'historique :
- l'archive 2025 et le millésime servi 2026 suivent la règle « propriétaire d'abord » ;
- les archives **2019 à 2024** ont été construites avec l'ancienne règle, « 1re ligne du fichier ».

Deux conséquences visibles :
- un gérant ou un emphytéote apparaît encore « propriétaire » dans la frise historique. Exemple : HM0085, où SELARL FRANKLIN BACH figure sur 2019-2024, en gérant non signalé. Les dates « propriétaire depuis… » en dépendent aussi ;
- la frontière 2024 → 2025 compte 2 751 transitions, dont environ 1 457 sans cession. Elles sont masquées à la lecture depuis le LOT 5, mais la donnée reste fausse.

## Mesure (lecture seule, `labuse`, 29/11/2026)

Millésime 2024 (le seul fichier disponible en local) :

| Parcelles | Inchangé | Gérant ou autre titulaire remplacé par le propriétaire | Copropriétaire réordonné | Titulaire principal sans propriétaire PM |
|---|---|---|---|---|
| 81 161 | 79 660 | **895** | 606 | 1 512 |

Transitions entre millésimes (SIREN différent) :

| Transition | Aujourd'hui | Si 2024 seul est réarchivé |
|---|---|---|
| 2023 → 2024 | 1 611 | **2 911** |
| 2024 → 2025 | 2 751 | **1 284** (1 314 avant la bascule) |

Réarchiver 2024 seul déplacerait la frontière de règle vers 2023 → 2024. **Il faut réarchiver 2019 à 2024 ensemble**, et donc disposer des 5 fichiers manquants.

## Téléchargements nécessaires (à autoriser)

Fichiers officiels DGFiP « parcelles des personnes morales », jeu `fichiers-des-locaux-et-des-parcelles-des-personnes-morales` sur data.economie.gouv.fr (Licence Ouverte), par la fonction officielle `pm_millesimes.fetch_974_csv`. Destination : cache `/tmp/dgfip_pm_millesimes/`, hors du dépôt.

| Millésime | Pièce jointe | Taille |
|---|---|---|
| 2019 | `fichier_des_parcelles_situation_2019_dept_62_a_976_zip` | 123,4 Mo |
| 2020 | `fichier_des_parcelles_situation_2020_dept_62_a_976_zip` | 127,4 Mo |
| 2021 | `fichier_des_parcelles_situation_2021_dept_61_a_976_zip` | 137,0 Mo |
| 2022 | `fichier_des_parcelles_situation_2022_dept_62_a_976_zip` | 116,8 Mo |
| 2023 | `fichier_des_parcelles_situation_2023_dept_62_a_976_zip` | 119,2 Mo |
| **Total** | | **≈ 624 Mo** |

Le fichier 2024 est déjà en local (téléchargé le 29/11/2026). Son format est le même que celui des fichiers 2025-2026 (24 colonnes, « Code droit » en colonne 18). Après téléchargement : **mesure complète 2019-2024 en lecture seule, puis nouvel ARRÊT avec les chiffres définitifs**, avant toute écriture.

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
- Pic < 0,5 Go ; **22 Go libres**, donc largement au-dessus du seuil de 10 Go.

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

1. **Autorisation n° 1** : télécharger les 5 fichiers (≈ 624 Mo).
2. Mesure complète 2019-2024 (lecture seule), puis **ARRÊT** avec les chiffres.
3. **Autorisation n° 2** : `--go`, dans une fenêtre où aucune autre session ne lit la base. Puis garde-fous, purge des caches, preuve à l'écran (frises de HM0085 et AH0185, Acquisitions de Communes) et dans les PDF (Dossier HM0085).
