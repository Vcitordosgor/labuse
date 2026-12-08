# SOURCES-FIX-4 — décision de Vic du 08/12/2026 : bande littorale (option 1, étendue à la prod)

**Constat (push refusé le 07/12 au soir).** 3 témoins de cohérence littoraux étaient rouges
(BL0308, AO0648, panne littorale). Le chargement INEC 2026 avait remplacé les polygones de l'indicateur 2018
(environ 39 700 m² chacun) par des profils d'environ 700 m² portant les mêmes sous-types `bande_courte`/`bande_longue`.
Or c'est avec ces sous-types que la fiche construit la bande littorale. Surface de bande sur l'île (contours
communaux réels) : 4,39 km² avec 2018, 0,42 km² avec l'INEC.

## 1. Mac — indicateur 2018 restauré
`scripts/sources_fix4_restaure_2018.py`, dans une seule transaction :
- sauvegarde de l'état INEC ;
- remplacement depuis `spatial_layers_bak_sourcesfix4_inec__20261207_220858` ;
- millésime remis à « millésime 2018 ».

Le code est entièrement gardé, garde corrigée comprise. La nouvelle garde de bande a refusé la restauration
brute : Les Avirons (519 m²) et Petite-Île (194 m²) n'ont de bande que dans l'INEC. La restauration autorise
ces 2 communes et elles seules ; toute autre chute annule la transaction.
Résultat, appliqué le 08/12 à 18:52 (`restaure-2018.json`) :
- trait_de_cote passe de 4 461 à 1 007 objets (202 de bande, 140 indéterminés, 665 stables) ;
- la surface de bande passe de 0,42 à 4,39 km² ;
- l'état INEC est sauvegardé dans `spatial_layers_bak_sourcesfix4_inec2026__20261208_185224`.

Incident sans effet sur les données : le script a levé une erreur après le commit, au nettoyage du drapeau. Il a
été rejoué par erreur, ce qui a remplacé 2018 par 2018 à l'identique. La sauvegarde de ce rejeu, qui contient 2018,
est renommée `…_2018_rejeu__20261208_185430`. Le script est corrigé.

## 2. Mesure en prod (lecture seule)
Voir PAUSE-PROD-FINALE.md, étape ⓪.
- **294 parcelles** ont aujourd'hui une capacité servie plus grande qu'avec la bande 2018, de **76 867 m² SDP au
  total**. Parmi elles, 166 devraient afficher « à vérifier » au lieu d'un chiffre.
- Méthode, données brutes et 10 plus gros écarts : `mesure-prod/`.
- Pendant la mesure, le hook de rollback de la garde (`couverture._au_rollback`) a levé `PendingRollbackError` sur
  une connexion invalidée et a masqué l'erreur d'origine. C'est corrigé dans la branche : le hook ne lève plus.

## 3. Séparation INEC / bande (PAUSE ⓪)
La séparation passe par un sous-type préfixé `inec_*` pour les profils INEC ; aucun nouveau kind, moteur inchangé.
- `bande_courte`/`bande_longue` redeviennent les 202 polygones 2018. Ils sont figés dans
  `ingestion/donnees/trait_de_cote_bande_2018.jsonl.gz`.
- `layers_ingest.ingest_trait_de_cote` charge l'INEC sous `inec_*` et ne purge que `inec_*`.

## 4. Garde « bande −30 % »
`couverture.installer_garde_spatial` (même point que la garde « jamais moins de communes ») fonctionne ainsi :
- à la première purge de `trait_de_cote` d'une transaction, la surface de bande de chaque commune est photographiée ;
- au COMMIT, si une commune perd plus de 30 %, `BandeLittoraleEnBaisse` est levée et rien n'est publié.

L'autorisation générale `couverture_baisse_autorisee` ne suffit pas : il faut le geste propre
`bande_baisse_autorisee`. Verrous : `tests/test_sources_fix4_bande.py` (seuil, sous-types lus par la fiche,
refus réel sur la base de test, INEC en `inec_*`, fichier figé).
