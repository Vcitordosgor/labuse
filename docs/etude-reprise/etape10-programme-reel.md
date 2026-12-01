# ETUDE-REPRISE-4 — étape 10 : programme réel

Rien n'est ajouté sans choix explicite du client : un programme T1–T4 ordinaire donne des conventions et des
résultats inchangés (banc identique à l'étape 9).

| Besoin | Ce qui est fait | Où |
|---|---|---|
| Surfaces par type modifiables avant l'analyse | Déjà en place (surface par ligne de programme, hypothèses T1–T4) ; la **varangue** saisie est désormais lue par le moteur (étape 9). | écran étape 3, `hypotheses.varangues` |
| Studios, deux tailles d'un même type | Chaque ligne saisie devient un type de module : « T2 45 m² » et « T2 60 m² », « Studio ». Types optionnels du catalogue (Studio 20 m² + 3 m² de balcon, T5 95 m² dont 11 m² de varangue, relevés au banc d'architectes), surfaces modifiables. | `specs_programme`, `conventions_programme`, `modules_optionnels` |
| Libres et sociaux dans la même étude | Case « logement aidé » par ligne : chaque logement relève de sa destination pour le stationnement (somme des exigences, visiteurs et arrondi de chaque part — lecture prudente) ; nombre d'aidés saisis rendu au payload. | `capacite._places_imposees` |
| Commerce ou local commun en rez-de-chaussée | Surface demandée → les modules du rez-de-chaussée du bâtiment le plus long sont convertis depuis une extrémité, jusqu'à la couvrir (modules entiers : la surface réservée peut dépasser la demande, elle est dite). Contrôle « Rez-de-chaussée » à confirmer : stationnement, accès et règles propres non chiffrés. | `geometrie.reserver_rdc` |
| T5 et duplex | Ligne T5 ; case « duplex » (T4/T5) : deux demi-modules superposés font un logement ; un demi-module orphelin ne compte pas. | `Module.part`, `capacite._logements_par_type` |

Démonstration (HB 208, programme réel de l'architecte : 3 T1, 5 T2, 6 T3, 6 T4, 1 T5 en duplex, commerce de 150 m²) :
16 des 21 logements tiennent tels que demandés, 17 avec une autre répartition ; 227,6 m² réservés au commerce
(modules entiers) ; le duplex n'y trouve pas ses deux demi-modules superposés (compté 0).
