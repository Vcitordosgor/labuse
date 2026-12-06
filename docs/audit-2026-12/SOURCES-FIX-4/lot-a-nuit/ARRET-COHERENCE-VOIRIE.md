# SOURCES-FIX-4 — ARRÊT : 2 témoins de cohérence bougent avec la voirie IGN 15/09 · 06/12/2026

Suite de cohérence (base Mac, lecture seule) : 87 verts, 2 rouges (`coherence-fin-lot-a.log`).

Attribution (rejoué dans une transaction ANNULÉE, ancienne couche réinsérée depuis
`spatial_layers_bak_sourcesfix4_bdtopo__20261206_160940`) :

| parcelle | données actuelles | ancienne voirie | ancien bâti | cause |
|---|---|---|---|---|
| 97408000BL0314 (La Possession, UA) | 176 m², chemin gabarit, recul 3/3/3 | 352 m², repli residuel_legacy | 176 m² | voirie |
| 97419000AK0024 (Sainte-Rose, 1AUa) | 5 895 m² | 5 894 m² | 5 895 m² | voirie |

Le code n'y est pour rien : le code de la base ab914ab45 donne les mêmes 2 rouges sur ces données.

BL0314 : l'édition 15/09 contient un tronçon NOUVEAU à 1,1 m de la parcelle, absent de l'ancien contenu :
TRONROUT0000002499999751, « Route à 1 chaussée », importance 5, largeur 0, en service, accès libre,
créé par l'IGN le 28/05/2026. La parcelle a désormais une voie au contact → chemin gabarit (176 m²) au lieu
du repli uniforme (352 m²). Le test (MOTEUR-VERITE-FIX-9) figeait le chemin du repli sur l'ancienne voirie.

AK0024 : +1 m² au-dessus du chiffre de main (règle de non-hausse FIX-5), même cause.

La prod a déjà l'édition 15/09 (chargée le 26/11) : elle sert probablement déjà ces valeurs — NON VÉRIFIÉ.
