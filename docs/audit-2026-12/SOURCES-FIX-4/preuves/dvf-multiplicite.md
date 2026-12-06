# DVF — les lignes « identiques » ne sont pas des doublons d'ingestion (défauts 23 et 24)

Décision Vic (PAUSE-1 §3.4, 06/12/2026) : on ne supprime rien et on ne regroupe pas.

Calculé le 06/12/2026 sur les fichiers source en cache (`~/Desktop/labuse/data/dvf/`, `data/dvf_histo/`)
et comparé à la base locale, par une lecture légère. Clé de comparaison : les colonnes de la table
(id_mutation, date, nature, valeur, commune, parcelle, type de local, surfaces, culture, et pour geo-DVF les coordonnées).

## dvf_mutations_parcelle (geo-DVF)

| millésime | lignes en trop dans la source geo-DVF | lignes en trop dans la table |
|---|---:|---:|
| 2021 | 5 972 | 5 972 |
| 2022 | 5 021 | 5 021 |
| 2023 | 4 900 | 4 900 |
| 2024 | 5 960 | 5 960 |
| 2025 | 1 614 | 1 614 |
| 2026 | (fichier non en cache) | 822 |

La table reproduit **exactement** la multiplicité publiée : l'ingestion n'ajoute aucune ligne.
Sur les 23 467 lignes en trop de 2021 à 2025 :
- 7 562 sont distinguées dans la source par `lot1_numero` (lots distincts d'un même acte ; exemple 2021-1677346,
  parcelle 97411000AE0129, 197 lignes, 196 numéros de lot) ;
- 703 sont distinguées par une autre colonne de la source (n° de volume, adresse, surface Carrez…) ;
- 15 202 sont identiques à l'octet dans geo-DVF même : la DGFiP publie plusieurs lignes de la même disposition
  (subdivisions fiscales, lots sans numéro). Ce sont des lignes de la source, pas des doublons d'ingestion.

## dvf_mutations_histo (archives DGFiP brutes)

Millésime 2015 (archive `valeursfoncieres-2015-ed202004.txt`, seule en cache) : 12 031 lignes 974, 1 733 en trop
dans la source, **1 733 en trop dans la table**. 1 079 d'entre elles sont distinguées par « 1er lot ».
Les autres archives (2014, 2016-2020) ne sont pas en cache : même écrivain (`dvf_histo.ingest_millesime`,
une ligne insérée par ligne source, sans fusion), donc même conclusion, non recalculée ici.

## Suite

- Numéro du 1er lot ajouté aux deux écrivains (`dvf_periode.COLONNES`, `dvf_histo._COL["lot1"]`), colonne
  `lot1_numero` créée à la prochaine ingestion.
- Les deux tables sont exclues du verrou « doublons » (motif écrit dans le verrou).
