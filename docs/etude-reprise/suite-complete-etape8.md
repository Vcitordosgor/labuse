# ETUDE-REPRISE-4 — étape 8 : suite complète sur l'état de REPRISE-3 (`7764eed10`)

La « suite complète » de REPRISE-3 n'était qu'une sélection de 907 tests liés à l'Étude. Elle est ici rejouée
en entier, par famille (Makefile `test-unit`, `test-db`, `test-reel`), sur deux instantanés identiques hors
de mes commits : la tête de branche (`7764eed10`) et la base de la branche (`267c541c5`). La base `labuse` est
ouverte en LECTURE SEULE forcée (écouteur SQLAlchemy chargé par `sitecustomize`) ; les tests écrivent dans
`labuse_test`.

| Famille | Tête | Base | Propre à ma branche |
|---|---|---|---|
| Unitaires (`not db and not local and not reel and not network`) | 5 376 réussis · 20 échecs · 57 erreurs | 5 251 réussis · 20 échecs · 57 erreurs | aucun (mêmes 77 ; +125 réussis = mes tests) |
| Les 77 rejoués avec l'URL de la base (lecture seule) | 49 réussis · 25 échecs · 2 erreurs | 50 réussis · 24 échecs · 2 erreurs | **1** : `test_stationnement_fix5::test_message_aucun_plan_coherent_avec_le_titre` |
| Base de test (`db and not local and not reel`) | 1 485 réussis · 42 échecs | 1 483 réussis · 44 échecs | aucun |

Les 77 « échecs unitaires » sont pour l'essentiel des tests non marqués `db` qui ouvrent la base sans URL
(« role labuse does not exist ») ; avec l'URL, ceux qui restent rouges le sont aussi sur la base.

## Le seul rouge de mon fait

`test_message_aucun_plan_coherent_avec_le_titre` attendait « Aucun plan trouvé sous ces hypothèses » sur
Saint-Benoît AR 1359-1360 (zone Ub). Depuis ETUDE-REPRISE-1 (« rien de faux »), une zone dont la hauteur ou le
recul séparatif ne sont pas validés rend « Capacité non chiffrée — règles à valider » AVANT toute recherche :
c'est le cas de Saint-Benoît Ub, et ce message est vrai. Correction : le test garde son invariant (message
cohérent avec le titre « Aucun plan trouvé ») sur un témoin dont les règles sont validées et dont l'assiette
reste trop étroite — Saint-Denis Um, 97411000ID0301 (zone après reculs ≈ 12 m²). Vert.

Banc : inchangé (aucun code moteur touché à cette étape).
