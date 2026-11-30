# RETOUCHES-1129 — Famille E (refontes) — rapport

Branche `fix/retouches-1129`, commits locaux (rien poussé, rien fusionné dans main). Base `labuse` en lecture
seule. Ordre du 30/11/2026 : « toutes les familles jusqu'à la fin ». Les maquettes ont donc été écrites
puis codées sans attendre ton retour.

- Maquettes : [`maquettes/E-refontes.html`](maquettes/E-refontes.html) (commit `7d0b346b5`).
- Captures : `captures/retouches-1129/E<n°>-…__avant.png / __apres.png / __compare.png`.

Règles tenues partout : aucune précision de vérité ne disparaît (elle passe dans une ligne courte, un « i »
ou « À vérifier ») et aucun chiffre servi ne change.

| N° | Écran | Ce qui change | Commit | Capture |
|---|---|---|---|---|
| 25 | Communes → Nouveaux propriétaires | Une carte par nouveau propriétaire, sur le modèle du Scan patrimoine : « Nouveau propriétaire », nom, « N parcelles · M anciens propriétaires · millésimes », SIREN. Dépliée : un bloc par ancien propriétaire (son nom dit une fois) et ses parcelles en puces cliquables. Fini les 70 lignes « COMMUNE DU TAMPON → SOCIETE… ». | `ed3858cdf` | E25-nouveaux-proprietaires |
| 40 | Scan → Toutes les opérations (Veille promoteurs) | Un seul bloc de filtres : recherche, Commune + « Déposées depuis » sur une ligne, catégorie en puces (Toutes · Promoteur · Bailleur · SEM). Espacement resserré. | `5f3cc51f5` | E40-veille-filtres |
| 35 | Scan → Construction → Programmes publiés | « Publiés sur son site · 9 », la date du relevé en tête (« relevés le 31/08/2026 »), une ligne par programme (nom, commune · année), l'opération liée en puce. | `5f3cc51f5` | E35-programmes-publies |
| 45 | Comparateur | Sans Étude dessinée, « Capacité du projet » et « Surface à retenir » ne s'affichent plus quand elles redisent « Plancher possible · reconstruction ». Avant, 810 m² apparaissait trois fois. Elles reviennent dès qu'une colonne a une esquisse ou une capacité non calculée. Mixité non déclenchée en une ligne + « i ». Badge « estimé » enfin ambre. | `baaf013d1` | E45-comparateur |
| 52 | Étude de zone → Population (et Immobilier) | Trois tuiles égales sur une rangée. La tuile ne coupe plus « 22 653 € » et le badge passe sous le libellé. Ajout « 2,8 pers. / ménage » (habitants ÷ ménages, deux valeurs déjà servies). Structure d'âge en barres épaisses à l'échelle de la plus grande tranche. Sources dites une fois en pied. | `1cd92cd14` | E52-zone-population |
| 78 | Analyse LABUSE | Un seul écran : objectif, projet, « N parcelles analysées », la bande de répartition, puis la liste tout de suite. Les cohortes et « Inclure le foncier public » passent dans « Filtrer · N », fermé par défaut. Cohortes cochées par défaut inchangées. | `942c6f8ff` | E78-analyse-un-ecran, E78-analyse-filtrer |
| 44 | Assemblage + **export PDF** | Voir le détail ci-dessous. | `ffe4afe08` | E44-assemblage-haut, E44-assemblage-bas, E44-assemblage-export.pdf |

## n° 44 — Assemblage

**L'écran**
- Trois tuiles : assiette, plancher possible (après démolition, estimé), existant.
- Sous les tuiles, une ligne : écart à l'existant et lecture « si conservé ».
- Le bilan, avec la charge foncière en gros.
- « À vérifier (N) », ouvert par défaut, qui regroupe toutes les réserves : maîtrise foncière, existant partiel, recul sur voie, mixité non déclenchée, astérisque.
- Le tableau des parcelles et « Exporter en PDF ».
- 808 m² n'est plus écrit trois fois ; « sans personne morale identifiée » n'est plus répété sous chaque parcelle.
- Les alertes qui changent l'argent restent en encadré au-dessus, comme avant : mixité déclenchée ou en borne haute, contraintes retranchées, pas d'un seul tenant.
- Les 18 tests existants de l'Assemblage passent sans modification.

**L'export**
- Route `GET /assemblage.pdf?idus=…` → `builder.construire_assemblage`. C'est un miroir de `/moteurs/assemblage`, sans recalcul.
- DA du Comparatif : en-tête, tuiles, plan de situation de l'assiette réunie (ortho IGN), pied juridique, numéro `AS-…`.
- Contenu : contiguïté, bilan, parcelles (particuliers « non déterminé »), « À vérifier ».
- Une parcelle disparue du cadastre est refusée, comme pour le Comparatif.
- Test : `tests/test_retouches_1129_assemblage_pdf.py` (4). Il vérifie les mêmes chiffres que l'écran, les réserves, la carte et le refus.

## Écarts par rapport aux maquettes
- **n° 45** : la ligne Propriétaire reste. « Non déterminé » est un fait ; la masquer aurait perdu l'information.
  Une clause de mixité déclenchée ou en borne haute reste écrite en entier (un test existant le verrouille).
  La maquette est mise à jour.
- **n° 52** : la maquette montrait des pourcentages d'âge illustratifs ; l'écran montre ceux de la base
  (21/17/21/21/14/6 % pour CP0755, rayon 1 km).

## Vérifications
- `tsc` vert.
- Tests d'écran outils, comparateur, analyse, panneau, carte, fiche, lib : 74 fichiers, 333 tests verts.
- Python ciblé (servitudes, blocs, Radar, assemblage PDF, couverture île, noms internes, propriétaire CORRECTION-1) : 135 verts.
- Sonde des réponses de l'API (121 routes) : 0 nom de tour interne.

**Préexistant, non touché** : `tests/test_nu5_fix_1.py::test_bf1_garde_disparue_sur_toutes_les_routes` échoue
aussi sur le code d'avant ces retouches, pour deux raisons :
- `/apporteur/…pdf` répond d'abord « Renseignez le nom de votre société dans Compte » ;
- `/financier/…pdf` n'existe plus (404).

La nouvelle route `/assemblage.pdf`, elle, refuse bien une parcelle disparue (testé à part).
