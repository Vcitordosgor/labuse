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

## 3. Appliqué — tes recommandations, avec tes trois réserves

Avant de toucher aux 18 textes, j'ai fusionné la branche locale main (CORRECTION-1) dans
`fix/retouches-1129` : commit `24b0b19a0`, **sans conflit**. Mon travail en cours avait été mis de côté en
patch, puis réappliqué proprement. La référence « avant » des captures est la branche fusionnée, avant les
textes F.

**Les trois réserves**
- **n° 64** : relu sur le code fusionné. La règle est maintenant « propriétaire d'abord »
  (`blocs.py` + `proprietaire_servi`). Le « i » dit : titulaire principal DGFiP retenu **seulement s'il
  est propriétaire**, jamais un gérant, un syndic ni un preneur ; droits des autres propriétaires
  (indivision) à vérifier.
- **n° 63** : la case « Inclure les propriétaires publics et parapublics » le dit déjà. Le bandeau ne
  garde que « N masqués », sans redite.
- **n° 29** : la note CORRECTION-1 « Propriétaires à jour (2026) ; classement encore sur la photo 2025 »
  est au-dessus du pied, **inchangée**.
- **Fraîcheur (n° 14, 17, 33)** : « Sitadel, à jour au 30/09/2026 » reste visible à côté ; seul le reste
  va dans le « i ». Même règle appliquée aux Successions (n° 72) : la date du signal et la date RNE restent
  visibles (un test existant le verrouille).

| N° | Écran | Version | Commit | Capture |
|---|---|---|---|---|
| 6, 7, 9, 13 | PLU | B (n° 7 : « i » sur la pastille **et** dans l'en-tête « PLU approuvé · modifié ») | `c75f5dc38` | F13-plu-liste, F07-plu-pastille-i, F06-plu-choix, F09-plu-recherche |
| 14, 17 | Permis | B + fraîcheur visible | `c44e9fd17` | F14-permis-entete, F17-permis-liste |
| 29 | Scan, Possession | A | `4c6f59bdd` | F29-scan-possession-pied |
| 31, 33, 34 | Veille / Scan Construction | 31 A, 33 B + fraîcheur, 34 B | `4eb9e526f` | F31-veille-construction |
| 46 | Comparateur | A (provenance sur chaque badge, au survol, au clic, au clavier) | `5b54bc6f7` | F46-comparer |
| 49 | Pièges et risques | B | `53781a51a` | F49-pieges-couverture |
| 60 | Piscines | A | `6656624ce` | F60-piscines-liste |
| 63, 64 | Blocs | 63 A, 64 B (réécrit sur la règle CORRECTION-1) | `44b2d9b6b` | F63-blocs-bandeau, F64-blocs-regle-i |
| 72 | Successions | A (deux lignes, dates visibles) | `2059d522c` | F72-successions-entete |
| 75 | Liste | A (« Liste brute ») | `7edb77b8c` | F75-liste-brute |
| 80 | Relief | A | `95be3048b` | F80-relief |

**Ce qui n'est pas perdu**
- **PLU** : le « i » reprend les dates qualifiées « en couverture » (OUTIL-PLU-FIX-15), l'opposabilité sous
  réserve et le lien vers l'acte (ex. vote des Zattes, Trois-Bassins). Le test
  `PluRestitutionFix15.test.tsx` ouvre désormais le « i » pour les vérifier.
- **Libellés internes** : les sources « relevé relecteur » / « contre-audit » de l'inventaire des
  procédures ne sont plus montrées au client ; le fait (type de procédure, date de délibération) l'est.
- **Note de la Veille** : le texte servi par l'API (`NOTE_SOURCE`) n'est pas modifié (test
  `test_outil_permis_fix16` vert). L'écran en affiche une version sans majuscules criardes, dans le « i ».

**Vérifications**
- `tsc` vert.
- Tests d'écran outils, comparateur, panneau, carte, fiche : 52 fichiers, 222 tests verts.
- Verrou O1 (noms internes) + `test_outil_permis_fix16` : 14 verts.
- Aucune écriture en base, aucun chiffre servi touché.

**Remarqué, non touché** : le badge « estimé » du comparateur s'affiche en gris et non en ambre, déjà avant
(classe `text-amber-500` absente de la palette). C'est une retouche A si tu veux.
