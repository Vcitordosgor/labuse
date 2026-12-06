# DPF et cinquante pas jamais appliqués — mesure (lecture seule) · 06/12/2026

**Constat.** `spatial_layers` kind `dpf` (281 objets) et `cinquante_pas` (163) ont toutes leurs communes à
NULL. La fiche (`faisabilite/db.py`, 10 lectures dans 7 requêtes) et l'assemblage (2) filtrent par
`commune = p.commune`, ce qui est toujours faux : le marchepied DPF et les 50 pas géométriques n'ont
**jamais été soustraits** de la capacité servie. Décision Vic : ne pas corriger maintenant, mesurer.

**Méthode.** `scripts/sources_fix4_mesure_dpf_50pas.py` : même base, même code, deux processus ; la
variante « corrigé » retire le filtre à l'exécution (aucune modification du code servi). Transactions
`READ ONLY`. Candidats : parcelles U/AU touchant les 50 pas ou à moins de 10 m d'un objet DPF :
**15 007** parcelles. Fiche seulement (l'assemblage n'est pas mesuré ici).

## Échantillon de 40 candidats (tirage stable md5)
- 29 ont une capacité servie aujourd'hui ; **20 en perdent** ; **15 passent à « capacité à vérifier »** ;
  perte totale 6 575 m², médiane 233 m², max 1 346 m².

| parcelle | servi aujourd'hui | avec DPF / 50 pas |
|---|---:|---|
| 97416000ET0700 | 1 346 m² | à vérifier |
| 97411000AY0188 | 1 117 m² | à vérifier |
| 97410000BM1080 | 1 670 m² | 856 m² |
| 97410000BN0210 | 399 m² | à vérifier |
| 97409000AS0656 | 390 m² | à vérifier |
| 97410000AO0462 | 329 m² | à vérifier |
| 97413000CU0044 | 443 m² | 133 m² |
| 97411000AC0007 | 277 m² | à vérifier |
| 97410000AP0102 | 255 m² | à vérifier |
| 97415000BP0916 | 233 m² | à vérifier |

## Vérification des deux couches (06/12/2026, lecture seule)

**Marchepied DPF.** `config/cascade_rules.yaml` règle `dpf` : `marchepied_m: 3.25`, avec la référence
L2131-2 CGPPP (servitude de marchepied de 3,25 m le long du domaine public fluvial). La fiche le lit par
`_layer_params("dpf")`. La bande de 10 m le long de toutes les ravines (R.174-2 code forestier) est
portée à part par la couche `ravine` : pas de double compte. **La largeur est la largeur légale.**
La couche : 275 cours d'eau (MultiLineString, 1 846 km) + 6 plans d'eau (MultiPolygon, 0,88 km²),
source DEAL Réunion (Lizmap). Chaque objet porte la commune du producteur dans ses attributs
(`attrs.commune`, ex. « SAINT-BENOIT ») alors que la colonne `commune` est vide.

**Cinquante pas.** 163 polygones, sous-type `corridor_limite_haute`, attribut `corridor_m: 90`, 37,10 km²,
généalogie « cadastre 1877, géoréf. orthos 2012/1950 ». Ce n'est pas la zone délimitée par l'État :
c'est un **corridor de 90 m** tracé autour d'une ligne historique, que la cascade traite déjà comme une
approximation (« LOT 6 data-gap : corridor limite haute des 50 pas (approximation documentée) »,
sévérité `faible`). Il est plus large que la bande légale (81,20 m à La Réunion), et la zone des 50 pas
n'est pas inconstructible en tant que telle dans les secteurs urbanisés. Le soustraire comme une
contrainte certaine fausserait la capacité dans l'autre sens.

**Lecture des premiers chiffres.** Sur la paire d'assemblage 97418000AC1610 + AC0581 (UC, 1 013 m²
servis), l'union est à 100 % dans le corridor des 50 pas : la variante « 50 pas » la passe à 0 m²
(« capacité non calculée »), la variante « DPF » ne la change pas.

## Mesure complète (à lancer après ton signal, environ 4 h en lecture)
```
PYTHONPATH=src python scripts/sources_fix4_mesure_dpf_50pas.py --variante actuel  --sortie actuel.json
PYTHONPATH=src python scripts/sources_fix4_mesure_dpf_50pas.py --variante corrige --sortie corrige.json
PYTHONPATH=src python scripts/sources_fix4_mesure_dpf_50pas.py --comparer actuel.json corrige.json
```
À vérifier avant toute décision : la largeur du marchepied (`dpf_m`) et la géométrie des 50 pas
(couche d'État ? zone du PLU ?) — un passage massif en « à vérifier » peut venir d'une couche trop large.
