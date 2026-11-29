# CORRECTION-1 — LOT 4 : écritures en base `labuse` à autoriser

Branche `fix/correction-1` (worktree `~/Desktop/labuse-correction-1`). **Rien n'a été écrit dans `labuse`.**
Les essais d'écriture ont été faits sur `labuse_scanfix` (base d'essai du script).

La bascule se lance **uniquement au signal du commanditaire**, **quand aucune autre session ne lit la base** : les étapes [1], [2] et [4] committent séparément, comme le dit le runbook `docs/audit-2026-11/outil-scan-fix-1/BASCULE-PROD.md`.

## Identité de la cible et empreintes AVANT (relevées le 29/11/2026, lecture seule)

Identité serveur (`--confirme`) : `labuse@7648954216930168276:5432`. Aucune sauvegarde de bascule n'existe sur `labuse`.

| Table | Lignes | Empreinte (Σ hashtext de la ligne entière) | Taille |
|---|---|---|---|
| `parcelle_personne_morale` | 82 701 | −545725838001 | 35 Mo |
| `pm_proprietaires_millesimes` | 461 570 | −348291045160 | 194 Mo |
| `parcelle_pm_droit` | (absente) | — | — |
| `bodacc_depots` | 14 078 | 32159547385 | 30 Mo |
| `parcel_blocs` | 11 222 | 100254397671 | 3,6 Mo |
| `parcel_bloc_membres` | 59 870 | −763547523122 | 16 Mo |
| `fiche_cache` | 0 | 0 | — |
| `commune_contexte_cache` | 0 | 0 | — |
| `data_sources` (ligne BODACC) | `last_sync_at` = 2026-09-14 22:55:24+04 | — | — |
| `parcel_p_score_v2` run `q_v20` (garde-fou, **non écrit**) | 433 229 | −444371845711 | — |

## Écritures demandées, table par table

| # | Table | Écriture | Volume attendu | Par |
|---|---|---|---|---|
| 1 | `parcelle_pm_droit` | **création** + chargement des droits complets 2025 et 2026 (tous titulaires, tous droits, `ordre_titulaire` propriétaire d'abord) | 88 431 (2025) + 89 793 (2026) = 178 224 lignes | `bascule_2026_labuse.py --go`, étape [1] (table d'attente `parcelle_pm_droit_staging`, supprimée ensuite) puis [2] |
| 2 | `pm_proprietaires_millesimes` | archive du titulaire principal **2025** calculé par la même règle (purge puis réinsertion du millésime 2025) | 82 701 lignes 2025 | étape [2], même transaction |
| 3 | `parcelle_personne_morale` | + colonnes `droit_code`, `droit_label` ; principal **2026** (propriétaire d'abord), remplacement atomique (`injection_sure`) | 82 701 → 84 045 lignes | étape [2], même transaction |
| 4 | `bodacc_depots` | **aucune** : étape [3] sautée (`--sans-bodacc`). L'API BODACC a répondu HTTP 429 sur l'essai `labuse_scanfix` ; un 429 en pleine fenêtre imposerait un retour arrière | 0 | — |
| 5 | `parcel_blocs`, `parcel_bloc_membres` | reconstruction avec la **règle CORRECTION-1** : seuls les SIREN propriétaires forment un bloc ; SEM et bailleurs sociaux marqués `is_public` (masqués par défaut) | 11 222 → 11 181 blocs (simulation) | étape [4] (`blocs.build_blocs`, code de la branche) |
| 6 | `fiche_cache` | **purge conditionnelle** des fiches dont le propriétaire affiché change (liste : `parcelles_proprietaire_avant_apres.csv`, causes ≠ `inchange`). Vide aujourd'hui : rien à faire si elle l'est encore au moment de la bascule | 0 aujourd'hui | SQL ci-dessous |
| 7 | `commune_contexte_cache` | **purge conditionnelle** des 24 communes (changements de propriétaires). Vide aujourd'hui | 0 aujourd'hui | SQL ci-dessous |

**Non écrits :**
- `data_sources` : neutralisée, et l'étape [3] est sautée ;
- `parcel_p_score_v2` (`q_v20`) et le feature store `p_model_*` ;
- `parcel_veille_succession` : instantané conservé ; le filtre « propriétaire » s'applique à la lecture ;
- `watched_parcels` : les 4 parcelles suivies gardent le même propriétaire 2026, donc aucune fausse alerte.

## Procédure (au signal, fenêtre fermée)

```bash
cd ~/Desktop/labuse-correction-1
P=~/Desktop/labuse/.venv/bin/python; S=scripts/bascule_2026_labuse.py
U=postgresql+psycopg://openclaw@localhost:5432/labuse
export PYTHONPATH=src LABUSE_DATABASE_URL=$U
# 0. (si les caches ne sont plus vides) sauvegarde datée des deux caches
psql -d labuse -c "CREATE TABLE fiche_cache_bak_correction1__AAAAMMJJ_HHMMSS AS TABLE fiche_cache"
psql -d labuse -c "CREATE TABLE commune_contexte_cache_bak_correction1__AAAAMMJJ_HHMMSS AS TABLE commune_contexte_cache"
# 1. bascule : sauvegarde #1 automatique des 6 tables, droits → archive+flip → blocs
$P $S --db "$U" --go --confirme labuse@7648954216930168276:5432 --sans-bodacc
# 2. empreintes APRÈS + garde-fous
$P $S --db "$U" --empreinte
$P scripts/correction1_mesure.py --bilans /tmp/c1_bilans_apres.json && \
  $P scripts/correction1_mesure.py --comparer-bilans docs/audit-2026-11/correction-1/bilans_avant.json /tmp/c1_bilans_apres.json
# 3. (si caches non vides) purge des entrées touchées, puis empreinte
```

Les fichiers DGFiP 2025 et 2026 sont déjà en cache (`/tmp/dgfip_pm_millesimes/PM_2025_974.csv`, `/tmp/dgfip_pm_2026/PM_26_NB_974.csv`, copies des fichiers officiels téléchargés le 29/11/2026) : pas de téléchargement pendant la fenêtre.

**Durée :** sur `labuse_scanfix`, `--go --sans-bodacc` a pris moins d'une minute. Sur `labuse`, l'étape blocs (île entière) prend quelques minutes. Ordre de grandeur : **5 minutes**.

## Retour arrière

```bash
$P $S --db "$U" --rollback --sauvegarde 1 --confirme labuse@7648954216930168276:5432
```

Il restaure les 6 tables depuis `_bascule_bak__1__*`, en une transaction. `parcelle_pm_droit` est supprimée, puisqu'elle était absente dans la sauvegarde. Pour les caches : `TRUNCATE <t>; INSERT INTO <t> SELECT * FROM <t>_bak_correction1__…`.

**Testé sur `labuse_scanfix`** (29/11/2026) :
1. `--go` (sauvegarde #3) a échoué sur BODACC (HTTP 429) ; le `--rollback 3` a restauré les **6 empreintes à l'identique** ;
2. `--go --sans-bodacc` (sauvegarde #4) a réussi (668 blocs / 5 362 membres, témoins vérifiés) ; le `--rollback 4` a restauré les **6 empreintes à l'identique**.

## ARRÊT conditionnel après exécution

- `q_v20` différent de 433 229 / −444371845711 → **ARRÊT** et retour arrière.
- Un seul bilan différent entre `bilans_avant.json` et `c1_bilans_apres.json` → **ARRÊT** et retour arrière.

**Bilans avant écriture (déjà mesurés)** : `compute_bilan_servi` sur les 14 témoins + 200 parcelles U/AU (graine `"correction-1"`), soit 194 bilans calculés et 20 non calculables. Code de `main` contre code de la branche, même base : **0 différence sur 214** (`bilans_avant.json`).

## Point d'attention : l'application qui tourne aujourd'hui (port 8000) sert `main`, pas la branche

La branche n'est pas fusionnée (consigne). Après la bascule, l'application de `main` lira donc les nouvelles données avec l'ancien code :
- **ce qui s'améliore** : les 875 parcelles où le gérant était affiché reçoivent leur propriétaire (principal « propriétaire d'abord »), ainsi que les cessions 2026 ;
- **ce qui reste faux** : les **1 577** parcelles sans propriétaire PM au fichier 2026 (1 448 déjà servies + 129 nouvelles) continuent d'afficher le titulaire (gérant, emphytéote…) comme propriétaire, et Successions comme Courrier ne filtrent pas les non-propriétaires ;
- **les Blocs** sont reconstruits avec la nouvelle règle (owners seulement, SEM et bailleurs sociaux masqués) et s'afficheront ainsi même dans `main`.

La preuve du LOT 5 se fait sur l'application de la branche (ports 7711 / 10511).

## Espace disque (relevé le 29/11/2026 au soir)

- `df -h /` : **22 Go libres** (volume des données, celui de `~/labuse-pgdata`).
- **Sauvegarde #1 créée par `--go`** : copie des 5 tables existantes = **≈ 197 Mo** (données seules : `pm_proprietaires_millesimes` 132 Mo, `bodacc_depots` 30 Mo, `parcelle_personne_morale` 28 Mo, blocs 7 Mo).
- **Nouvelles données** : `parcelle_pm_droit` ≈ 254 Mo avec index (mesuré sur `labuse_scanfix`). Tables d'attente temporaires (droits, remplacement atomique) supprimées en fin d'étape.
- **Pic** : moins de 1 Go, d'où **> 21 Go libres après la sauvegarde**, au-dessus du seuil d'ARRÊT de 10 Go.
- Sauvegardes d'essai #3 et #4 supprimées de `labuse_scanfix` (`--purge-sauvegarde`) ; restent #1 et #2, qui datent du 24/11, d'une session antérieure.
