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

## 6. Effet du SEUL millésime 2026 (règle CORRECTION-1 des deux côtés)

Mesure du 29/11/2026 20:41. Règle nouvelle appliquée au fichier DGFiP 2025 ET au fichier 2026 : seules les différences dues au millésime restent. Aucune écriture (lecture seule).

### labuse_scanfix (base d'essai) — 6083 parcelles au cadastre de la base

**Propriétaire affiché** (ne dépend que des fichiers DGFiP, donc identique sur les deux bases) :

| Effet 2025 → 2026 | Parcelles |
|---|---|
| meme_proprietaire | 78479 |
| gagne_un_proprietaire_PM | 2782 |
| sans_proprietaire_PM_les_deux_annees | 1606 |
| perd_son_proprietaire_PM (cédée à un particulier ou titulaire seul) | 1536 |
| proprietaire_change | 1207 |

**Blocs** (géométrie de la base) : 660 blocs avec 2025 → 668 avec 2026

| Effet | Blocs |
|---|---|
| inchange | 613 |
| nouveau | 50 |
| disparu_ou_recompose | 42 |
| tete_changee | 5 |

**Successions** (liste servie de la base : 0 lignes) : gardées 0 avec 2025, 0 avec 2026 → **0 lignes retirées par le seul millésime** (liste vide sur cette base)

**Courrier** (destinataire par parcelle au cadastre de la base ; table du bâti absente : « non_nominatif » = occupant ou bloqué) :

| Effet | Parcelles |
|---|---|
| inchange | 5751 |
| non_nominatif->PM | 298 |
| destinataire_change | 34 |

q_v20 : (0, 0) avant, (0, 0) après la mesure

### île entière (labuse, lecture seule) — 434582 parcelles au cadastre de la base

**Propriétaire affiché** (ne dépend que des fichiers DGFiP, donc identique sur les deux bases) :

| Effet 2025 → 2026 | Parcelles |
|---|---|
| meme_proprietaire | 78479 |
| gagne_un_proprietaire_PM | 2782 |
| sans_proprietaire_PM_les_deux_annees | 1606 |
| perd_son_proprietaire_PM (cédée à un particulier ou titulaire seul) | 1536 |
| proprietaire_change | 1207 |

**Blocs** (géométrie de la base) : 10982 blocs avec 2025 → 11181 avec 2026

| Effet | Blocs |
|---|---|
| inchange | 10149 |
| nouveau | 949 |
| disparu_ou_recompose | 750 |
| tete_changee | 83 |

**Successions** (liste servie de la base : 5735 lignes) : gardées 5661 avec 2025, 5558 avec 2026 → **103 lignes retirées par le seul millésime**

**Courrier** (destinataire par parcelle au cadastre de la base) :

| Effet | Parcelles |
|---|---|
| inchange | 79981 |
| bloque->PM | 1424 |
| occupant->PM | 1352 |
| destinataire_change | 1207 |
| PM->occupant | 644 |
| PM->bloque | 395 |

q_v20 : (433229, -444371845711) avant, (433229, -444371845711) après la mesure

## 7. Les chiffres « propriétaire non identifié » (1 479, 1 448, 1 577)

Recomptés avec le parseur officiel (`pm_droits.parse_droits`) sur les fichiers DGFiP :

| Chiffre | Ce qu'il compte |
|---|---|
| **1 479** | parcelles du fichier **2025** sans aucun titulaire personne morale de la famille propriété (toutes servies aujourd'hui) : effet de la **règle seule** |
| **1 448** | parcelles du fichier **2026** sans propriétaire PM **et déjà servies aujourd'hui** (cause `devient_titulaire_non_proprietaire` du § 1) |
| **129** | parcelles **nouvelles** en 2026, sans propriétaire PM (cause `nouveau_titulaire_non_proprietaire`) |
| **1 577** | total après bascule (fichier 2026) = 1 448 + 129 : c'est le chiffre à retenir pour l'écran |

Le « 1 481 » du mandat venait d'un parseur provisoire de l'audit (2 parcelles d'écart) ; le parseur officiel donne 1 479.
Le § 6 compte 1 606 « sans propriétaire PM les deux années » : il inclut aussi les parcelles présentes dans un seul des deux fichiers.

Successions : sur les 177 lignes retirées (§ 3), 74 viennent de la règle (57 titulaires non propriétaires + 17 où un
autre copropriétaire PM devient le titulaire principal), 103 du millésime 2026 (§ 6).
