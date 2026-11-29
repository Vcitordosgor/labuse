# RETOUCHES-1129 — Famille F (textes d'avertissement et de source) — rapport

Branche `fix/retouches-1129`, commits locaux (rien poussé, rien fusionné). Base `labuse` en lecture seule.
Captures : `captures/retouches-1129/F<n°>-…__avant.png / __apres.png / __compare.png`.

Règle suivie : un texte qui porte une précision de vérité n'est **jamais** supprimé. Il est raccourci
(version A, une ligne) ou rangé dans un « i » (version B), et tu choisis. Un texte décoratif ou redondant
est retiré.

## 1. Retirés (décoratifs ou redondants) — faits

| N° | Écran | Texte retiré | Pourquoi c'est sans perte | Commit | Capture |
|---|---|---|---|---|---|
| 24 | Communes → Marché des annonces (Radar), en-tête et bandeau « corpus jeune » | « — jamais de fausse précision » | La règle reste dite : « servi qu'à partir de 5 biens » | `26c8e154c` | F24-radar-marche-entete |
| 30 | Scan patrimoine → onglet Construction | « Opérations bâties et programmes (Sitadel + sites promoteurs) — indépendant du nombre de parcelles possédées. » | L'onglet et ses cartes le montrent | `842f65da8` | F30-scan-construction |
| 58 | Prospection solaire → Piscines, étape 1 | « Toute l'île ou une commune — le compte est à côté. » | La liste le montre | `64d334baa` | F58-piscines-perimetre |
| 73 | Filtres de l'Analyse | les « i » de Communes, Le terrain, Affiner la recherche, Le propriétaire | Relus un par un : ils décrivent la section, sans source ni date ni réserve. Les « i » **à l'intérieur** des sections (Copropriété, Risques, Qui détient…) restent | `13b6805bf` | F73-filtres-sections |

`tsc` vert ; aucun test ne citait ces textes.

## 2. Textes de vérité — deux versions, à toi de choisir

Page de choix : [`maquettes/F-textes-versions.html`](maquettes/F-textes-versions.html). Elle montre,
pour chacun, l'actuel, A et B rendus aux couleurs de l'app ; les « i » s'ouvrent au survol. Les valeurs
viennent de tes captures. **Aucune ligne de l'app n'est modifiée pour ces 18 textes avant ton choix.**

| N° | Écran | Précision à garder | Ma reco |
|---|---|---|---|
| 6 | PLU, carte « Rechercher dans le règlement » | texte d'un dépôt daté | B |
| 7 | PLU, bloc dépôt / approbation / opposabilité | opposabilité sous réserve | B (« i » sur la pastille, ta suggestion) |
| 9 | PLU, « ⚠ Recherche communale… » | périmètre de la recherche | B |
| 13 | PLU, « Un badge « révision » signale… » | pas de badge ≠ pas de procédure | B |
| 14 | Permis, en-tête | fraîcheur Sitadel, non géolocalisés, sans date | B |
| 17 | Permis, « Voir les permis » | fraîcheur (déjà dite en tête) | B |
| 29 | Scan, pied de Possession | « ce SIREN seul », millésimes | A |
| 31 | Veille, « Permis sur son foncier » | propriétaire ≠ demandeur | A |
| 33 | Veille, totaux | fraîcheur Sitadel | B |
| 34 | Veille, note de pied (servie par l'API) | propriétaire ≠ demandeur | B |
| 46 | Comparateur, « sourcé / estimé » | provenance des valeurs | A |
| 49 | Pièges, « Couverture inconnue » | absence d'alerte ≠ absence réelle | B |
| 60 | Piscines, source | source | A |
| 63 | Blocs, bandeau | blocs publics masqués, fraîcheur | A |
| 64 | Blocs, pied 0,5 m / cotitulaires | un seul titulaire retenu | B (ta suggestion) |
| 72 | Successions, en-tête | fraîcheur RNE, « ne confirme pas une succession » | A |
| 75 | Liste, « Tri factuel — sans analyse » | la liste n'est pas classée par LABUSE | A (« Liste brute ») |
| 80 | Carte, Relief | source du relief et des bâtiments | A |

Réponse attendue : A ou B par numéro, ou « tes recommandations ». Ensuite, un commit par écran avec
captures avant/après.
