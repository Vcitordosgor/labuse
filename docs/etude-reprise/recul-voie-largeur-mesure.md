# Recul sur voie selon la largeur réelle de la voie — mesure avant / après (Saint-Denis)

Décision du 30/11/2026 : l'article 6 est appliqué tel qu'écrit selon la largeur RÉELLE de la voie (emprise mesurée entre la limite et les parcelles cadastrées d'en face, médiane de 5 rayons, portée 40 m) ; largeur inconnue → 4 m. Calibration partagée (Gabarit, Bilan, Étude). Zones de Saint-Denis à règle du même type lues de la même façon : Ud, Ui, Uj, Um, Uh, AUj, AUm, AUh (3 m sous 3,50 m, 4 m sinon), Udop, Udp (4 m sous 12 m, 6 m au-delà).

Mesure : `scripts/etude_mesure_recul_voie_largeur.py`, lecture seule, code avant (commit précédent) et après ; échantillon de 250 parcelles par zone (graine fixe, zone entière si plus petite), Bilan servi des 40 premières.

| Zone | Parcelles (population) | Mesurées | Recul de voie changé (Gabarit) | Reculs servis après | Largeur mesurée (voies) | Bilans mesurés | Bilans changés | CA central (médiane, min–max) | Catégorie de verdict changée |
|---|---|---|---|---|---|---|---|---|---|
| Ud | 3549 | 250 | 153 | 3.0 m : 10, 4.0 m : 277 | 166 | 25 | 11 | -6.7 % (-13.6 à -0.6) | 0 |
| Ui | 6176 | 250 | 0 | 4.0 m : 149 | 68 | 17 | 0 | — | 0 |
| Udp | 343 | 250 | 115 | 4.0 m : 174, 6.0 m : 131 | 211 | 7 | 4 | -9.7 % (-26.8 à -7.8) | 0 |
| Um | 11752 | 250 | 134 | 3.0 m : 4, 4.0 m : 197 | 46 | 29 | 15 | -7.7 % (-21.1 à -3.3) | 0 |
| Uh | 5621 | 250 | 150 | 3.0 m : 1, 4.0 m : 236 | 54 | 29 | 0 | — | 0 |
| Udop | 55 | 55 | 12 | 4.0 m : 47, 6.0 m : 13 | 26 | 10 | 3 | -6.3 % (-23.2 à -3.9) | 0 |
| Uj | 2583 | 250 | 140 | 3.0 m : 1, 4.0 m : 205 | 56 | 26 | 5 | -5.7 % (-7.2 à -2.7) | 0 |
| AUh | 207 | 207 | 1 | 3.0 m : 1, 4.0 m : 263 | 5 | 34 | 0 | — | 0 |
| AUm | 387 | 250 | 0 | 4.0 m : 257 | 3 | 30 | 0 | — | 0 |
| AUj | 117 | 117 | 0 | 4.0 m : 176 | 8 | 29 | 0 | — | 0 |

« Recul de voie changé » compte les parcelles dont au moins une limite sur voie change de recul ; l'entrée du Gabarit porte en plus, pour toutes, la largeur lue (`raccordement.voies_largeur`). Les bilans baissent là où le recul augmente (valeur servie 3 → 4 m en Ud, Uj, Um, Uh ; 6 m sur les voies de 12 m ou plus en Udop, Udp) ; aucune catégorie de verdict ne change. Ui, Uh, AU* : recul inchangé (déjà 4 m) sauf voies de moins de 3,50 m.

Garde standard (3 témoins + 200 parcelles de l'île, graine `etude-reprise-1`) : seules 18 parcelles de Saint-Denis changent (Gabarit), dont 6 bilans ; 0 différence hors Saint-Denis.
