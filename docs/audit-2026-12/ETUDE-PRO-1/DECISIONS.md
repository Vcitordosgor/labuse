# ETUDE-PRO-1 — décisions de produit en attente de Vic

## QUESTION EN TÊTE — surface par défaut du Studio

Le Studio devient un type distinct du T1 (phase 2b). Sa surface par défaut est une hypothèse de produit.

| Option | Surface | D'où vient le chiffre |
|---|---|---|
| A | 20 m² + varangue 3 m² | valeur déjà au catalogue (`modules_optionnels.Studio`), proche du studio dessiné dans l'étude de résidence étudiante du banc |
| B | 25 m² | studio « classique » de logement familial |
| C | 18 m² | studio minimal courant en résidence services |

**Recommandation : A (20 m²)**, déjà au catalogue et mesurée sur la seule étude qui en dessine. Codé en attendant avec A, modifiable par la saisie.

---
## D1 — Lotissement : diviser le terrain et non la zone d'implantation des bâtiments (essai 1) — témoins à changer

Branche locale `feat/etude-pro-1-lotissement` (commit `5bb522f79`), non fusionnée. Elle change 3 tests témoins :

| Témoin | Aujourd'hui | Avec l'essai 1 | Pourquoi |
|---|---|---|---|
| Saint-Paul EP 865 (cible 450 m²) | 19 lots | 20 lots | lots jusqu'à la limite de l'opération, voie sur l'axe du terrain |
| Saint-Benoît AI 1002 (1 128 m²) | 1 lot | 2 lots (362 et 334 m², emprises constructibles 158 et 137 m²) | idem |
| Saint-Leu CX 2347 (624 m²) | « Surface disponible insuffisante » | « Desserte à étudier » (0 lot, raison chiffrée) | le terrain net n'est plus amputé des reculs, il dépasse le seuil de 400 m² |

Options : **A** accepter l'essai et mettre à jour ces 3 témoins ; **B** le refuser (les lots restent dans la zone après reculs) ; **C** l'accepter sans le point 1 (garder la zone après reculs, ne prendre que les nouveaux tracés et la façade adaptée).
**Recommandation : A.** Le recul est une règle de construction, pas de division ; chaque lot garde une emprise constructible dessinée et contrôlée.


## Décisions de Vic du 09/12/2026

- **D0, Studio : option A.** Surface par défaut 20 m² + 3 m² de varangue, étiquetée comme hypothèse et
  modifiable à la saisie.
- **D1, Lotissement : option A.** On divise le terrain et non la zone après reculs ; chaque lot garde une
  emprise constructible dessinée et contrôlée. Accord pour ces 3 témoins, avec ces valeurs et rien d'autre :
  - Saint-Paul EP 865 (cible 450 m²) : 19 lots → 20 lots ;
  - Saint-Benoît AI 1002 : 1 lot → 2 lots (362 et 334 m²) ;
  - Saint-Leu CX 2347 : « Surface disponible insuffisante » → « Desserte à étudier », 0 lot, raison chiffrée.
  Chaque test modifié porte « accord Vic 09/12/2026 » et l'ancienne valeur.
- **Marche à suivre** : finir l'essai 6 ; intégrer feat/etude-pro-1-lotissement dans feat/etude-pro-1 ;
  rejouer tout le banc et les 30 parcelles (aucune ligne ne recule) ; si un autre témoin que ces trois bouge,
  arrêt et le dire. Hook complet au prochain palier.
