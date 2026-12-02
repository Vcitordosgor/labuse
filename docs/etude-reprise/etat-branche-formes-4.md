# État de la branche fix/etude-formes-2 — 02/12/2026 (ETUDE-FORMES-4, point 3)

- **Base** : la branche part de `5c25bab59` (10 commits d'avance, 0 de retard sur ce commit). **Mais `main` local est
  désormais à `6c4f10fbd`** (fusion de COUVERTURE-24), avec 36 commits que la branche n'a pas. Ce n'est donc plus une
  avance directe. `git merge-tree` ne signale aucun conflit, mais rien n'a été testé sur l'état fusionné : il faut
  intégrer `main` à la branche, puis repasser les tests, le banc et la garde.
- **Tests de l'Étude** (`tests/test_etude*.py`, 28 fichiers, avec la base réelle) : 283 réussis, 5 ignorés, 2 échecs.
  - `test_etude_stationnement_fix_1::test_etude_constructible_atteint_le_solveur` : cassé par le point 1 de
    FORMES-4 (l'appel sans base lisait la surface). Corrigé en (1 bis) ; le fichier repasse à 100 %.
  - `test_etude_v6_stationnement::test_senior_regle_generale_plus_plafond_a_confirmer` (`assert 0.5 == 1.0`) :
    échec antérieur à la branche, déjà relevé à REPRISE-7.
- **Banc des 13 terrains** : identique à FORMES-3 (logements et places) ; le maximum est au moins égal au programme
  sur tous les terrains.
- **Garde des 203 bilans** : 0 différence contre `5c25bab59`.
- **Verdict : PAS PRÊTE** (main a avancé).
