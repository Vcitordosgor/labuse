# F-04 / F-05 — preuve de couverture rejouée (07/12/2026 ~04:00, lecture seule)

Déclaration (code de la branche) : `ppr_etat` → réservoir `deal_ppr` ; `pylone`, `poste_transformation`
→ réservoir `bd_topo` (`registre/tables.py`). Couverture comptée par la géométrie (`couverture._communes_kind_raw`,
même calcul que la garde « jamais moins de communes »), sur `mvt_communes` (24 communes).

| kind | lignes | communes couvertes | absentes |
|---|---:|---:|---|
| `ppr_etat` (approuvé 17 + en révision 7) | 24 | **24 / 24** | — |
| `pylone` | 1 165 | 21 / 24 | Cilaos, Saint-Philippe, Salazie |
| `poste_transformation` | 20 | 11 / 24 | Bras-Panon, Cilaos, Entre-Deux, L'Étang-Salé, La Plaine-des-Palmistes, La Possession, Le Tampon, Les Avirons, Les Trois-Bassins, Petite-Île, Saint-Philippe, Sainte-Suzanne, Salazie |

**ZÉRO PROUVÉ** : les deux ingesteurs chargent l'île entière sans filtre (`BDTOPO_V3:pylone`,
`BDTOPO_V3:poste_de_transformation`, bbox 974). Le WFS IGN interrogé le 07/12 (`RESULTTYPE=hits`, même bbox)
répond **1 165** et **20** : identique à la base. Les communes absentes n'ont aucun objet dans la BD TOPO
elle-même (postes de transformation HTB ; pas de ligne de transport vers Cilaos/Salazie/Saint-Philippe).

Ces deux kinds sont lus par proximité géométrique (`app.py` plus-proches, `ORDER BY geom <-> geom`), jamais
par `commune` : leur colonne `commune` vide (1 185 lignes) n'a aucun effet servi (contrairement au DPF).
