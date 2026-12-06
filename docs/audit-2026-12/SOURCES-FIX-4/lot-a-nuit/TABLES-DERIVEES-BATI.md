# Tables calculées à partir des bâtiments BD TOPO — garde-fou 3 (préparé le 06/12, avant la nuit)

Relevé fait en lisant le code uniquement. Aucune requête n'a été lancée sur la base. L'état réel (périmée ou non
par rapport au run servi) sera mesuré APRÈS la nuit, en comparant les horodatages. **Aucun calcul de classement
ne sera relancé : décision de Vic.**

## Rafraîchies par le script de la nuit (`derives()`)
- `rnb_rattachement_bdtopo` : seule table qui stocke des **id de bâtiment** (`layer_id`). Elle serait fausse sans ce rafraîchissement.
- `parcel_bati_emprise`, `parcel_emprise_bdtopo` (fiche permis dormants, tri solaire) : pas dans le classement.
- `mvt_tile_cache` : tuiles bâtiments purgées.
- `fiche_cache` : vidée automatiquement par le changement du millésime de la source 17.

## Restent sur les anciens bâtiments, ALIMENTENT LE CLASSEMENT (relance = décision de Vic)
Ces tables ne contiennent que des valeurs par parcelle, sans id de bâtiment : elles sont périmées, mais pas cassées.

| table | reconstruction |
|---|---|
| `parcel_residuel_runs` (vue `parcel_residuel`) | `compute-residuel` puis `residuel-serve` |
| `p_model_bati` → `p_model_static` → `p_model_ext_dataset` | `build_dataset.py` (`build_all`) ; `calcul-nuit` ne le relance que si le nombre de parcelles change |
| `parcel_filtre_bati` | script seulement (`bascule_m28.py`) |
| `parcel_bati_revele` | `scripts/bascule_bati_revele.py` |
| `commune_pau` / `parcel_pau` | `rnu-pau` |
| `parcel_au_statut` | `compute-au-ouverture` |
| `parcel_v_score` (ratio « terrain nu ») | `score-v-compute` |
| `batiment_hauteur_lidar` | scripts `_recette*` |
| `parcel_vegetation`, `ortho_detections` | `vegetation`, `ortho-detect(-pv)` |
| `cascade_results` / `dryrun_cascade_results`, `parcel_p_score_v2` (run servi), `score_labuse_runs`, `parcel_renouvellement` | `flux-run`, `score-labuse`, `renouv` |

Attention : relancer seulement `flux-run` ne suffit pas. Le scoring lit `p_model_static` et `p_model_bati`,
qui ne sont pas recalculées par `flux-run`.

## Restent sur les anciens bâtiments, hors classement
`parcel_viabilisation`, `division_or_candidates`, `parcel_solar.azimut_bati_deg`, `parcel_terrain.pente_non_batie_deg`,
`adresse_parcelles` (étape bâtiment), `module_division`, `toiture_lidar` (remplie à la lecture, jamais invalidée),
`circuit_ecarts` (audit).

## À signaler
`parcel_residuel_bati` : aucun écrivain dans le dépôt (table héritée), pourtant lue par ortho_piscines, ortho_pente
et anc.
