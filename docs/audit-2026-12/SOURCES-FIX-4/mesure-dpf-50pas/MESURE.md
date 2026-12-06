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

## Mesure complète (à lancer après ton signal, environ 4 h en lecture)
```
PYTHONPATH=src python scripts/sources_fix4_mesure_dpf_50pas.py --variante actuel  --sortie actuel.json
PYTHONPATH=src python scripts/sources_fix4_mesure_dpf_50pas.py --variante corrige --sortie corrige.json
PYTHONPATH=src python scripts/sources_fix4_mesure_dpf_50pas.py --comparer actuel.json corrige.json
```
À vérifier avant toute décision : la largeur du marchepied (`dpf_m`) et la géométrie des 50 pas
(couche d'État ? zone du PLU ?) — un passage massif en « à vérifier » peut venir d'une couche trop large.
