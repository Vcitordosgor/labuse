# DPF et cinquante pas jamais appliqués — mesure (lecture seule) · 06/12/2026

**Constat.** `spatial_layers` kind `dpf` (281 objets) et `cinquante_pas` (163) ont toutes leurs communes à
NULL. La fiche (`faisabilite/db.py`, 10 lectures dans 7 requêtes) et l'assemblage (2) filtrent par
`commune = p.commune`, ce qui est toujours faux : le marchepied DPF et les 50 pas géométriques n'ont
**jamais été soustraits** de la capacité servie. Décision Vic : ne pas corriger maintenant, mesurer.

**Méthode.** `scripts/sources_fix4_mesure_dpf_50pas.py` : même base, même code, deux processus ; la
variante « corrigé » retire le filtre à l'exécution (aucune modification du code servi). Transactions
`READ ONLY`. Candidats : parcelles U/AU touchant les 50 pas ou à moins de 10 m d'un objet DPF :
**15 007** parcelles. Fiche et assemblage mesurés (voir plus bas).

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

## Mesure complète — fiche (nuit du 06 au 07/12/2026, lecture seule, 23:55 → 02:35)

Trois processus sur les **15 007** candidats, même base, même code : `actuel` (servi aujourd'hui),
`dpf` (filtre commune retiré pour le marchepied seul), `cinquante_pas` (pour le corridor seul).
0 erreur dans les trois passes. Détail : `comparer_fiche_dpf.txt`, `comparer_fiche_cinquante_pas.txt`.

| | DPF (3,25 m) | 50 pas (corridor 90 m) |
|---|---:|---:|
| candidats avec capacité servie | 10 461 | 10 461 |
| perdent de la capacité | **30** | **7 816** |
| dont passent à « à vérifier » / 0 | 0 | **6 498** |
| perte totale (m² de plancher) | **1 312** | **4 232 713** (41 % des 10,27 M m² servis sur ces candidats) |
| perte médiane / max | 11 / 434 m² | 187 / 55 616 m² |
| capacité qui monte | 0 | 3 (effet de bord de forme) |

**DPF — 10 plus fortes pertes** : 97410000AI0339 4 964→4 530 · AI1165 1 936→1 772 · 97403000AP2232 396→237 ·
97410000AI1166 2 723→2 602 · AH0230 6 696→6 593 · AH0681 288→214 · AH0564 96→46 · AH1220 1 115→1 081 ·
97403000AP0824 516→492 · 97420000BI0282 297→282. Saint-Benoît (rive de la rivière des Marsouins) surtout.

**50 pas — 10 plus fortes pertes** : 97409000AB0523 165 998→110 382 · 97415000BO0027 53 910→à vérifier ·
97413000CD0389 64 019→23 275 · 97416000DT0323 42 765→7 559 · 97416000EN1472 112 234→78 597 ·
97407000AM1478 40 690→9 235 · 97411000AB0366 36 214→6 247 · 97416000DN0067 27 537→à vérifier ·
97414000DI0125 26 381→à vérifier · 97411000AP0001 25 891→à vérifier.
Par commune (parcelles qui perdent / m²) : Saint-Paul 1 800 / 996 k · Saint-Pierre 1 719 / 674 k ·
Saint-Benoît 808 / 478 k · Saint-André 480 / 473 k · Saint-Denis 582 / 438 k · Sainte-Suzanne 482 / 254 k ·
Saint-Leu 399 / 182 k · Le Port 14 / 138 k · Étang-Salé 283 / 105 k · Sainte-Rose 281 / 99 k · La Possession 182 / 87 k · Sainte-Marie 183 / 81 k · Saint-Joseph 343 / 79 k · Saint-Louis 75 / 79 k · Trois-Bassins 108 / 52 k · Bras-Panon 49 / 12 k · Les Avirons 9 / 4 k · Petite-Île 19 / 2 k : tout le littoral.

## Mesure complète — assemblage (07/12/2026, 02:35 → 03:35, lecture seule)

1 500 premiers candidats (ordre md5), chacun assemblé avec son voisin (`aggregate_assiette`), 3 variantes.
0 erreur ; 11 sans voisin. Détail : `comparer_assemblage_dpf.txt`, `comparer_assemblage_cinquante_pas.txt`.

| | DPF | 50 pas |
|---|---:|---:|
| assemblages avec capacité servie | 1 288 | 1 288 |
| perdent de la capacité | **11** | **935** (73 %) |
| dont passent à « à vérifier » / 0 | 0 | **732** |
| perte totale | **509 m²** | **1 039 588 m²** |
| perte médiane / max | 29 / 104 m² | 434 / 55 558 m² |

DPF : Saint-Benoît AH (6 909→6 805, 7 490→7 386…), Étang-Salé AP, Sainte-Suzanne BI — même zone que la fiche.
50 pas : 97409000AB0523 168 906→113 348 (« à vérifier »), 97416000EN1101 111 460→77 965, 97407000AS0016
28 044→0 (« capacité non calculée »), 97416000DN0258 27 852→0…
Les deux moteurs disent la même chose : DPF négligeable et légal, 50 pas massif et approximatif.

### Lecture et recommandation
- **DPF : appliquer.** Largeur légale (L2131-2 CGPPP, 3,25 m), couche DEAL, effet minime et localisé
  (30 parcelles, 1 312 m² au total). Correction = rattacher les 281 objets à leur commune (géométrie,
  comme le lot A) ou retirer le filtre commune pour ce kind. Ne change aucun classement de façon visible.
- **50 pas : ne pas soustraire tel quel.** Le corridor de 90 m est une approximation plus large que la
  bande légale (81,20 m), tracée sur une ligne de 1877 ; la zone des 50 pas n'est pas inconstructible en
  soi en secteur urbanisé (cessions/régularisations, zones urbaines des PLU). Le soustraire ferait
  passer 6 498 parcelles en « à vérifier » et retirerait 4,2 M m² — ce serait faux dans l'autre sens.
  Proposition : **alerte d'information** (« dans la zone des 50 pas géométriques — statut foncier à
  vérifier auprès de l'État ») sans retranchement, et chercher la délimitation officielle (DEAL/AGORAH)
  avant toute soustraction.
- Rien n'a été modifié dans le code servi : décision à toi (les deux corrections changent des fiches,
  donc ARRÊT avant écriture).

## Mesure complète (à lancer après ton signal, environ 4 h en lecture)
```
PYTHONPATH=src python scripts/sources_fix4_mesure_dpf_50pas.py --variante actuel  --sortie actuel.json
PYTHONPATH=src python scripts/sources_fix4_mesure_dpf_50pas.py --variante corrige --sortie corrige.json
PYTHONPATH=src python scripts/sources_fix4_mesure_dpf_50pas.py --comparer actuel.json corrige.json
```
À vérifier avant toute décision : la largeur du marchepied (`dpf_m`) et la géométrie des 50 pas
(couche d'État ? zone du PLU ?) — un passage massif en « à vérifier » peut venir d'une couche trop large.
