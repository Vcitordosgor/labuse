# Étude de faisabilité — maquette de l'écran, validée par Vic le 10/12/2026

Ce dossier décrit l'écran à construire dans LABUSE. La maquette a été faite hors du dépôt ;
elle montre le rendu voulu et le comportement, pas le code à copier.

## Contenu du dossier

| Élément | Rôle |
|---|---|
| `captures/01` à `12` | L'écran dans chaque état. C'est la référence visuelle. |
| `planches/*.dc.html` | Le balisage de la maquette, styles en ligne. Ne s'ouvre pas seul dans un navigateur ; sert à relever les valeurs exactes (couleurs, tailles, espacements) et la logique d'état (script en bas de fichier). |
| `reference-maquette-3d.py` | Le script qui a produit les dessins 3D et la vue aérienne à partir du résultat réel d'une étude. Référence d'algorithme, à réécrire dans le front. |
| Donnée d'exemple | `~/Desktop/etude-reprise/pro/sonde-T06-programme_reel.json` : parcelle 97404000AW0008, L'Étang-Salé, zone UA. Tous les chiffres de la maquette en viennent, sauf mention contraire plus bas. |

## Le parcours

Cinq écrans, dans Docs, sans carte. Variantes retenues par Vic : étape 1 « plan en grand »,
étape 2 « cartes sur deux colonnes », étape 3 « tableau », étape 5 « trois colonnes ».

| Étape | Capture | Contenu |
|---|---|---|
| 1 Parcelles | 01 | Champ avec les parcelles en pastilles (jusqu'à 8, contiguës). Plan du terrain avec la longueur des côtés, zone constructible, PPR, voie. Quatre chiffres : zone constructible, espace boisé classé, PPR bleu, pente. « Aussi à savoir » : surface, voie, servitudes, bâti supposé démoli. Règles clés du PLU avec article et page. |
| 2 Projet | 02 | Cinq types : collectif, résidence étudiante, résidence senior, logement social, lotissement. Chaque carte dit la règle de stationnement qui s'applique. |
| 3 Programme | 03 | Bascule nombre / pourcentage. Tableau : type, surface modifiable, varangue, nombre, sous-total. Types : Studio, T1, T2, T3, T4, T5. Total. Bouton « Rétablir les surfaces par défaut », visible seulement si une surface a changé. Stationnement aérien ou sous-sol 1 niveau, places exigées en direct. Jauge « Estimation avant calcul ». |
| 4 Calcul | 04 | Indicateur de chargement de l'app (l'oiseau), cinq phases, mention « jusqu'à 2 minutes », bouton Annuler. |
| 5 Étude | 05 à 12 | Voir plus bas. |

Communs aux étapes 1 à 3 : titre au-dessus ; à droite un récapitulatif aligné sur le premier bloc
de contenu, avec des tirets tant que rien n'est choisi ; dessous, « Retour » et « Continuer »
(« Analyser » à l'étape 3). « Continuer » est estompé tant que l'étape n'est pas remplie.
En-tête : logo, « Docs · Étude de faisabilité », titre de la parcelle, quatre pastilles d'étape
(l'active en vert plein, les faites en contour vert et cliquables).

## Écran 5 — l'étude

Trois colonnes.

**Gauche, mode Consulter** : « Votre programme » en lecture seule (type, logements, surfaces,
stationnement) avec « Modifier le programme » qui ramène à l'étape 3 ; puis les règles du PLU de la
commune avec article et page.

**Gauche, mode Retoucher** : cinq retouches (niveaux, type d'un logement, position, longueur d'une
aile, stationnement), journal des retouches, « Revenir à la proposition LABUSE », rappel du principe.
Seul le réglage des niveaux est actif dans la maquette.

**Centre** : cinq vues en onglets, puis six chiffres (logements, niveaux, plancher, places, emprise,
pleine terre).

| Vue | Capture | Ce qu'elle montre |
|---|---|---|
| Maquette 3D | 05, 06, 11 | Le projet en volumes, par niveau, coloré par type de logement. Assemblé ou éclaté. Sélection d'un niveau (les autres s'estompent, une phrase décrit le niveau). Rotation sur quatre faces. |
| Dans la ville | 07 | Le projet au milieu des bâtiments voisins et des voies. |
| Vue aérienne | 08 | Emprise, zone constructible, sous-sol, places et PPR sur le terrain, avec la longueur des côtés. |
| Plan masse | 09 | `planche_svg` du moteur, tel quel. |
| Coupe | 10 | `coupe_svg` du moteur, tel quel. |

**Droite** : verdict avec sa raison ; « LABUSE voit plus grand » (capacité maximale) ; les contrôles,
échoués et à confirmer d'abord, les réussis derrière un bouton (capture 12), puis une ligne pour les
sans objet.

En-tête de l'écran 5 : bascule Consulter / Retoucher, « Partager la vue 3D », « Exporter le PDF ».

## D'où vient chaque donnée

Les chemins sont ceux du fichier de résultat d'une étude.

| À l'écran | Champ |
|---|---|
| Parcelle, commune, zone | `entrees.idus`, `entrees.commune`, `entrees.zone` |
| Surface du terrain | `terrain.contenance_totale_m2` |
| Zone constructible et sa part | `terrain.zone_implantation_m2`, `terrain.pct_constructible` |
| Espace boisé et prescriptions retirées | `terrain.prescriptions_libelles`, `terrain.prescriptions_retirees_m2` |
| PPR bleu | `terrain.ppr_bleue_m2` |
| Pente | `terrain.pente_lidar.pente_moyenne_pct`, `.denivele_m` |
| Servitudes | `terrain.contraintes.sup` |
| Terrain nu | `terrain_suppose_libere` |
| Règles du PLU | `regles.lignes[]` : `nom`, `valeur`, `unite`, `article`, `page_pdf`, millésime |
| Surfaces par défaut | `hypotheses.surfaces`, `hypotheses.varangues` |
| Logements, places, plancher | `variantes[0].resume` |
| Niveaux | `variantes[0].niveaux_label` |
| Emprise, pleine terre | `variantes[0].emprise_sol_m2`, `.pleine_terre_m2` |
| Contenu de chaque niveau | `variantes[0].distribution_niveaux` |
| Contrôles | `variantes[0].controles[]` : `nom`, `regle`, `mesure`, `resultat`, `citation`, `detail` |
| Verdict | `verdict`, `statut_global`, `potentiel` |
| Capacité maximale | `capacite_maximale` : `logements`, `par_type`, `sdp_m2`, `niveaux_label`, `forme`, `places` |
| Nombre de candidats examinés | `recherche.candidats_examines` |
| Numéro d'étude | `study_id` |
| Géométrie | `variantes[0].geojson` |
| Plan masse, coupe | `variantes[0].planche_svg`, `.coupe_svg` |

À ne pas utiliser, d'après la session moteur : les champs qui commencent par `_`, et
`repli_sous_sol`, `grille_note`, `capacite_reduite`, `facteur_limitant`, souvent vides.
Les clés de `hypotheses.surfaces` suivent les types du programme : Studio et T5 n'y sont que si
le programme en contient.

## La maquette 3D, à partir du geojson

`variantes[0].geojson` contient des entités avec `kind` : `parcelle`, `zone`, `voie`, `ppr_bleue`,
`batiment_emprise`, `module` (avec `type_logement`), `noyau`, `coursive`, `allee`, `acces`, `place`,
`sous_sol_emprise`, `allee_ss`, `place_ss`, `rampe`.

Ce que fait le script de référence :
- Le geojson ne décrit que le rez-de-chaussée. Les étages reprennent le même plan ; les logements
  absents d'un niveau se lisent dans `distribution_niveaux`.
- Hauteur d'étage : `hypotheses.hauteur_etage_m`. Dalle fine, puis volumes des logements, colorés par
  type ; noyaux et coursives en gris.
- Chaque emprise est extrudée en prisme. Vue de dessus inclinée, sans perspective. Faces visibles
  ombrées selon leur orientation.
- Ordre de dessin : niveau par niveau, et dans un niveau du fond vers l'avant.
- Quatre faces : la scène tourne par quarts de tour autour du bâtiment.
- Éclaté : chaque niveau glisse verticalement, le sous-sol vers le bas.

Le front peut le refaire en SVG comme ici, ou en vraie 3D orientable ; le rendu doit rester celui
des captures.

## Ce qui est fictif dans la maquette

À remplacer par des données réelles, ou à ne pas reprendre :
- Les bâtiments voisins, leurs hauteurs et les voies de la vue « Dans la ville ».
- Le fond de la vue aérienne (toits, arbres, routes). Dans le produit : la photo aérienne de LABUSE.
- La jauge « environ 24 » : c'est la capacité maximale de cette étude ; elle ne suit pas les changements de répartition.
- Les chiffres après retrait d'un niveau : soustractions faites à la main, pas un calcul du moteur.
- Le résultat ne change pas quand on modifie le programme ou le type : il reste celui de l'étude d'exemple.
- L'oiseau de l'écran de calcul est un dessin de remplacement. Utiliser l'indicateur de chargement de l'app.
- « Partager la vue 3D » et « Exporter le PDF » ne font que changer de libellé.
- Le lotissement est grisé : son parcours n'est pas maquetté.
- Les surfaces affichées dans le résultat (T2 53, T3 78, T4 102 m²) sont celles de l'architecte, propres à l'étude d'exemple.

## Ce qui demande une évolution du moteur

- Retouche des niveaux : relancer le calcul avec un nombre de niveaux imposé.
- « Voir cette version » de la capacité maximale : le moteur donne les chiffres, pas la géométrie.
- Les quatre autres retouches.
- Jauge avant calcul qui suit la répartition saisie.
- Bâtiments voisins avec leur hauteur pour la vue « Dans la ville ».

## Décisions de Vic à respecter

- L'étude vit dans Docs. Pas de carte dans l'écran d'étude.
- Le client saisit son programme ; les surfaces par défaut sont T1 30, T2 56, T3 70, T4 80 m², varangue comprise, Studio 20 m² plus 3 m² de varangue, et elles sont modifiables.
- Stationnement choisi à l'étape Programme : aérien ou sous-sol à 1 niveau.
- Résidences étudiante et senior, logement social : au plus 1 place par logement (Code de l'urbanisme, L151-35).
- Étude toujours sur terrain nu, et l'écran le dit.
- Chaque règle est écrite avec l'article et la page du PLU de la commune.
- Contrôles : Réussi, Échoué, À confirmer, Non effectué, Non applicable. Jamais « conforme ».
- Le PDF se génère toujours, même si la demande dépasse.
- On peut retoucher une étude, sans que l'outil devienne un outil de construction de zéro : on part toujours de la proposition LABUSE.
- Pas d'image de perspective inventée.
- Rien de faux, rien d'inventé dans le produit.

## Règles de DA appliquées

Thème sombre. Vert de marque `#4ADE80`, texte sur vert `#07130C`. Rayons : 4 px sous 20 px, 6 px
ailleurs, pilule pour les pastilles. Contrôles de 32 px, champ de 40 px. Bouton principal en vert
plein, secondaire en contour vert. Survol : fond vert opaque, contenu sombre. Sélection en vert
opaque, sans transparence. Pas de bleu dans l'interface ; le bleu ne sert qu'au symbole du PPR.
Chiffres en police à chasse fixe, petits libellés en capitales. Aucun texte tronqué, aucune barre de
défilement horizontale. Nombres au format français.

## Points ouverts

- Dans la maquette, « Retour » de l'écran 5 et « Retour » de l'étape 1 ne mènent nulle part : à relier à Docs.
- Une retouche reste appliquée quand on repasse en mode Consulter (capture 12) : à trancher, version retouchée enregistrée ou non.
- Écrans étroits : la maquette passe les colonnes l'une sous l'autre ; non vérifié sur téléphone.
