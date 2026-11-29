# CORRECTION-1 — mesure AVANT / APRÈS (lecture seule) — 29/11/2026 19:52

Base `labuse` lue en `default_transaction_read_only=on` ; état APRÈS simulé à partir des fichiers DGFiP officiels 2025 et 2026 (`pm_droits.parse_droits`) et de la règle unique du propriétaire servi.

## Garde-fou classement servi q_v20

- avant : 433229 lignes, somme -444371845711 ; après : 433229 lignes, somme -444371845711
- référence du 29/11/2026 : 433229 / -444371845711 → **identique**
- inchangé pendant la mesure

## 1. Nom affiché comme propriétaire (fiche, Courrier, Copilote…)

| Cause | Parcelles |
|---|---|
| inchange | 77024 |
| nouvelle_pm_2026 | 2780 |
| sort_du_fichier_2026 | 1565 |
| devient_titulaire_non_proprietaire | 1448 |
| cession_2026 | 1209 |
| proprietaire_corrige_regle | 864 |
| coproprietaire_reordonne | 591 |
| nouveau_titulaire_non_proprietaire | 129 |

Effet de la **seule règle** (fichier 2025, sans changement de millésime) :

- titulaire_non_proprietaire_2025 : 1479
- gerant_ou_autre_remplace_par_proprietaire : 875
- coproprietaire_reordonne : 604

## 2. Blocs fonciers

| Effet | Blocs |
|---|---|
| inchange | 9859 |
| disparu_ou_recompose | 1179 |
| nouveau | 1138 |
| bascule_public_parapublic | 969 |
| tete_changee | 184 |

- blocs avant : 11222 (dont 6357 servis par défaut, non publics) ; après : 11181 (dont 5303 servis par défaut — SEM et bailleurs sociaux masqués)

## 3. Successions à venir

- lignes servies aujourd'hui : 5735 ; retirées après bascule : **177** (société non propriétaire en 2026, ou parcelle cédée)

## 4. Courrier (parcelles avec personne morale)

| Effet | Parcelles |
|---|---|
| inchange | 77055 |
| destinataire_change | 2661 |
| PM->occupant | 1653 |
| bloque->PM | 1423 |
| occupant->PM | 1351 |
| PM->bloque | 860 |

Détail : `parcelles_proprietaire_avant_apres.csv`, `blocs_avant_apres.csv`, `successions_retirees.csv`, `courrier_avant_apres.csv`.

## 5. Bilans (garde-fou)

`compute_bilan_servi` sur les 14 témoins + 200 parcelles U/AU (graine `"correction-1"`) : 194 bilans calculés, 20 non calculables. Code de `main` contre code de la branche sur la même base : **0 différence sur 214** (`bilans_avant.json`). À rejouer après la bascule (`--comparer-bilans`).
