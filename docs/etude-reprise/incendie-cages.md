# ETUDE-FORMES-2 (point 3) — logements par cage d'escalier : ce que dit la réglementation incendie

Lecture seule : **rien n'est modifié dans le moteur sur ce point.** Texte : arrêté du 31 janvier 1986 relatif à la
protection contre l'incendie des bâtiments d'habitation, version consolidée Légifrance au 01/12/2026.

| Article (vigueur) | Ce qu'il fixe |
|---|---|
| Art. 3 (depuis le 01/01/2020) | 2ᵉ famille : collectifs d'au plus trois étages sur rez-de-chaussée. 3ᵉ famille : plancher bas du logement le plus haut à 28 m au plus. **3ᵉ A** : au plus sept étages sur rez-de-chaussée et « la distance entre la porte palière de logement la plus éloignée et l'accès à l'escalier soit au plus égale à dix mètres ». 3ᵉ B : les autres bâtiments de 3ᵉ famille (escaliers à moins de 50 m d'une voie engins). |
| Art. 30 (depuis le 01/10/2015) | Circulations horizontales **à l'air libre** (coursives ouvertes sur au moins la moitié de leur paroi extérieure) des bâtiments de 3ᵉ B et 4ᵉ familles : **25 m au plus** entre la porte de logement la plus éloignée et l'accès à l'escalier. |
| Art. 31 (depuis le 05/03/1986) | Circulations horizontales à l'abri des fumées : 15 m au plus entre la porte palière de chaque logement et l'escalier ou l'air libre. La famille visée n'a pas été établie dans la lecture. |

- Le texte borne une **distance**, jamais un **nombre** de logements par cage.
- Pour la **2ᵉ famille**, aucune distance n'a été trouvée dans les articles lus (3, 29, 30, 31, 39 à 42). Les articles 4 à 28, 29 bis, 32 à 38 et 43 n'ont pas été lus : la limite de la 2ᵉ famille n'est pas établie ici.

**Moteur actuel** (`geometrie._tile_seq`) : un noyau en tête, puis jusqu'à `max_logements_par_noyau` = 6 logements
d'un seul côté, sur au plus `longueur_max_coursive_par_noyau_m` = 30 m. La porte la plus éloignée peut donc se trouver
à 25-30 m de l'escalier, au-delà des 25 m de l'art. 30 (3ᵉ B, 4ᵉ), et bien au-delà des 10 m qui définissent la 3ᵉ A.

**Ce que le moteur pourrait desservir par cage en respectant ces distances** (modules par défaut T2 5,43 m, T3 6,78 m,
T4 7,75 m de façade ; porte à ≈ 1 m du bord du logement, côté noyau) :

| Famille | Distance | Noyau en bout | Noyau au milieu |
|---|---|---|---|
| 2ᵉ (≤ R+3) | non établie | — | — |
| 3ᵉ A (R+4 à R+7) | 10 m | 2 | 4 |
| 3ᵉ B / 4ᵉ, coursive à l'air libre | 25 m | 4 (T3) à 5 (T2) | 8 à 10 |
