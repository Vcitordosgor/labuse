# ETUDE-REPRISE-4 — temps de calcul (Saint-André AX 255-256)

## Où part le temps (profil, maximum)

- Trois recherches complètes : la grille d'origine, puis une par variante d'implantation sur limite (UC 7.2).
- Dans chaque recherche, le stationnement AÉRIEN domine (~ 50 % sous profileur) : `_bandes_stationnement` fait
  glisser une bande d'allée de 5 m par pas de 0,5 m sur l'assiette et découpe l'espace libre à chaque pas
  (~ 200 000 intersections), puis teste chaque place (`covers`).
- Requêtes en base : ~ 9 s, lectures uniques (contraintes signalées), hors recherche.

## Ce qui est fait (résultat inchangé)

1. Prédicats PRÉPARÉS (`shapely.prepare`) avant les tests `covers` en lot (bandes de bâtiment, étendue libre, places).
2. Découpe RECTANGULAIRE (`clip_by_rect`) de la bande d'allée au lieu d'une intersection générale.

| Mesure (profil, T02 maximum) | Avant | Après |
|---|---|---|
| Total | 93,2 s | 78,6 s (−16 %) |
| Recherche | 71,2 s | 57,4 s |
| Bandes de stationnement | 34,0 s | 26,1 s |
| `_bande_x` (bandes de bâtiment) | 7,8 s | 2,3 s |

Résultat inchangé : banc complet rejoué, 0 écart sur 31 études (logements, places, niveaux, formes, statuts) ;
géométries identiques (seul le point de départ du contour d'une allée peut différer, même polygone).
Les durées murales de la machine de développement sont trop bruitées (autres sessions, suites de tests) pour
une mesure fine : 106 → 83 s au banc sous charge, 64,5 → 53 s CPU en moyenne sur des essais alternés.

## Ce qui reste

Les trois recherches sont indépendantes : les lancer en parallèle (processus) diviserait le temps mural par ~ 2 à 3
sans toucher au résultat. Changement d'architecture, non fait ici.
