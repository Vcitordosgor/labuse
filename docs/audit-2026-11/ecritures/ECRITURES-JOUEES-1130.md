# Écritures jouées dans `labuse` — 30/11/2026 (autorisation du 30/11 après-midi)

Branche `fix/corrections-2-6` (worktree `~/Desktop/labuse-corrections`), commandes lancées depuis ce dossier avec
`PYTHONPATH=src LABUSE_DATABASE_URL=postgresql+psycopg://openclaw@localhost:5432/labuse ~/Desktop/labuse/.venv/bin/python`.
Un lot à la fois ; après chaque lot : empreintes `count(*), sum(hashtext(t.*::text))` avant/après, q_v20 et
**203 bilans de garde** (3 témoins + 200 parcelles U/AU, graine « correction-2 » ; `scripts/garde_ecritures.py`,
photo de référence prise AVANT le premier lot et vérifiée stable : 0 écart sans écriture).
Sorties : `docs/audit-2026-11/ecritures/*.json` ; journaux : `/tmp/correction2/logs/ecr/`.

## Tableau des lots

| # | Lot | État | Sauvegarde (suffixe) | Empreinte avant → après | q_v20 | Bilans (203) | Effet vérifié |
|---|---|---|---|---|---|---|---|
| 1 | C2 `bati` | **joué** | `20261130_135112` | parcel_bati_emprise 37 259 → 37 250 | inchangé | 0 écart | dormants île 862 → **893**, La Plaine 24 → **31** ; AL0157 109,7 m², EO0638 4,3 m² |
| 2 | C2 `sru` | **joué** | `20261130_135412` | commune_contexte_sru 24 → 24 (contenu 2026) | inchangé | 0 écart | — |
| 3 | C2 `enaf` | **joué** | `20261130_135533` | commune_conso_enaf 24 → 24 (Cerema 2011-2025) | inchangé | 0 écart | — |
| 4 | C2 `rp` | **joué** (fichier INSEE complet, essai fait sur labuse_scanfix) | `20261130_135703` | iris_rp 344 → 344, **9 colonnes ajoutées** | inchangé | 0 écart | Étude de zone BH0104 : « RP 2023 » (écran) |
| 5 | Sitadel 2026-11 | **joué** | `20261130_135931` | sitadel_permits 51 976 → **52 281 (+305)** ; pc_caducs 4 459 → **4 445** ; millésime 2026-09 → 2026-11 | inchangé | 0 écart | `/accueil/chiffres` permis_caducs **4 445 = pc_caducs 4 445** |
| 6 | C2 `dvf` | **joué** | `20261130_140221` | dvf_mutations_parcelle 102 551 → 107 385 ; dvf_mutation_detail 55 016 → 57 872 | inchangé | 0 écart | registre « millésime 2026-S1 », horizon juin 2026 ; Estimer HE0354 « 33 ventes … 2022–2026 » |
| 7 | C3 `blocs` | **joué** | `20261130_140406` | parcel_blocs 11 181 → 11 181 ; membres 60 640 → 60 640 (planchers recalculés) | inchangé | 0 écart | — |
| 8 | C3 `emprise` | **joué** | — (table NOUVELLE) | parcel_emprise_bdtopo absente → **431 663** | inchangé | 0 écart | — |
| 9 | C5 `owner_enrichment` | **joué** (en deux passes, voir Incidents) | `20261130_142815` | 9 685 → **10 540** (10 135 SIREN relus, 27 introuvables : relevé existant gardé) | inchangé | 0 écart | tests CORRECTION-5 13/13 : SCI TECHER « société radiée le 15/07/2026 » ; Département bloqué « personne publique » |
| 10 | C6 purge `comparateur_raw_cache` | **joué** | `20261130_162740` | 5 → 0 | inchangé | 0 écart | test C1 vert (Cilaos : déficit SRU non compté) |
| 11 | C6 recalcul `plu_couverture` | **joué** | `20261130_163103` | 21 → 21 (recalculées) | inchangé | 0 écart | part indexée affichée : La Plaine 100 → 73 %, Le Port 100 → 84 %, Saint-Benoît 100 → 89 %, Petite-Île 100 → 99 %, Étang-Salé 99 → 95 % (règlements réingérés depuis le dernier calcul du 24/11) |
| 12 | purge `fiche_cache`, `commune_contexte_cache` | **joué** (en dernier) | `20261130_180517` | 21 → 0 ; 24 → 0 | inchangé | 0 écart | — |

Incident Sitadel (sans effet) : un premier lancement s'est arrêté avant toute écriture (variable
`LABUSE_DATABASE_URL` absente : le code d'ingestion ouvre sa propre session) ; seules ses 3 sauvegardes
(`…__20261130_135914`, identiques aux tables) avaient été créées : supprimées, puis relance.
Sitadel : les 4 fichiers SDES/Dido 2026-11 déjà téléchargés et relus (`/tmp/correction2/sitadel/`) ont nourri la
chaîne existante `permits_sdes.run(refresh=True)` (repli de géolocalisation compris : 15 permis rattachés par
l'adresse), puis `pc_caducs.build_pc_caducs` (swap refusé si vide). Les autres dérivés de la chaîne nocturne
(`defisc_fenetres`, `surface_d`) n'ont pas été reconstruits (non demandés) : la chaîne nocturne s'en charge.

**Aucun lot sauté, aucun lot annulé** (q_v20 et les 203 bilans de garde n'ont bougé après aucun des 12 lots).

## Commandes de retour arrière

```bash
cd ~/Desktop/labuse-corrections
export PYTHONPATH=src LABUSE_DATABASE_URL=postgresql+psycopg://openclaw@localhost:5432/labuse
P=~/Desktop/labuse/.venv/bin/python
```

Ordre : du dernier lot au premier. **Attention `data_sources`** : la sauvegarde Sitadel (`135931`) est antérieure
au lot DVF ; restaurer Sitadel SEUL après DVF remettrait aussi l'ancien millésime DVF de `data_sources`. Pour
annuler Sitadel seul : restaurer `sitadel_permits` et `pc_caducs`, et pour `data_sources` la seule ligne
`name = 'SITADEL (autorisations d''urbanisme)'` depuis `data_sources_bak_correction2__20261130_135931`.

| Lot | Retour arrière |
|---|---|
| bati | `$P scripts/correction2_ecritures.py retour --lot bati --autorise --bak 20261130_135112` |
| sru | `$P scripts/correction2_ecritures.py retour --lot sru --autorise --bak 20261130_135412` |
| enaf | `$P scripts/correction2_ecritures.py retour --lot enaf --autorise --bak 20261130_135533` |
| rp | `$P scripts/correction2_ecritures.py retour --lot rp --autorise --bak 20261130_135703` puis `psql -d labuse -c "ALTER TABLE iris_rp DROP COLUMN ach_2020, DROP COLUMN pop_1517, DROP COLUMN pop_1824, DROP COLUMN pop_2539, DROP COLUMN pop_4054, DROP COLUMN pop_5564, DROP COLUMN pop_6579, DROP COLUMN pop_80p, DROP COLUMN pop_65p"` |
| Sitadel | `$P scripts/ecriture_sitadel.py retour --autorise --bak 20261130_135931` (sitadel_permits, pc_caducs, data_sources) |
| dvf | `$P scripts/correction2_ecritures.py retour --lot dvf --autorise --bak 20261130_140221` |
| blocs | `psql -d labuse -c "BEGIN; TRUNCATE parcel_blocs, parcel_bloc_membres; INSERT INTO parcel_blocs SELECT * FROM parcel_blocs_bak_correction2__20261130_140406; INSERT INTO parcel_bloc_membres SELECT * FROM parcel_bloc_membres_bak_correction2__20261130_140406; COMMIT;"` |
| emprise | `psql -d labuse -c "DROP TABLE parcel_emprise_bdtopo"` (table nouvelle ; le Solaire retombe sur la mesure à la volée) |
| owner_enrichment | `$P scripts/ecritures_c5_c6.py retour --lot owner_enrichment --autorise --bak 20261130_142815` (TRUNCATE + réinsertion ; jamais DELETE … WHERE fetched_at) |
| comparateur | `$P scripts/ecritures_c5_c6.py retour --lot comparateur --autorise --bak 20261130_162740` |
| couverture | `$P scripts/ecritures_c5_c6.py retour --lot couverture --autorise --bak 20261130_163103` |
| caches | `$P scripts/ecritures_c5_c6.py retour --lot caches --autorise --bak 20261130_180517` (inutile en pratique : caches reconstruits à la lecture) |

## Incidents

- **plu_couverture** : le script de recalcul (`mesure_couverture_plu_outil_plu_fix_1.py`) appelait `_clean_pages` avec
  2 valeurs de retour (la fonction en rend 3 depuis OUTIL-PLU-FIX-11) : arrêt AVANT toute écriture (table inchangée,
  dernier calcul 24/11) ; sauvegarde vide de ce premier essai supprimée ; script corrigé (commit `d0997edd6`), relancé.
- **owner_enrichment** : l'API Recherche d'entreprises a répondu HTTP 429 (trop de requêtes) après ≈ 600 SIREN ;
  les tranches déjà écrites sont cohérentes (upsert par SIREN, commit toutes les 200). Reprise sans nouvelle
  sauvegarde (`--sans-sauvegarde --reprise-depuis "2026-11-30 14:28:00+04"`, la sauvegarde de retour reste
  `20261130_142815`), ≈ 3 requêtes/s, pause de 120 s sur refus.

## Tests après les écritures (30/11/2026, fin de journée)

- **Tests des corrections 2 à 6** (9 fichiers) : 147 verts ; 2 rouges attendus = RNE et BODACC (exclus le 30/11).
  CORRECTION-5 : 13/13 (SCI TECHER radiée, Département « personne publique »).
- **Suite Python complète** (pendant les écritures) : 7 646 verts, 112 rouges, 169 ignorés. Tri :
  - 18 rouges dus à la charge de la machine (verts au rejeu) ;
  - 63 rouges qui le sont **aussi sur `main`** (antérieurs, non touchés) ;
  - 7 sur des tests absents de `main` : RNE et BODACC (attendus), et 5 tests figés sur la donnée d'avant
    les écritures (dormants 907 après Sitadel, millésime Sitadel, RP 2023 en 8 tranches, permis 5 ans) → mis à jour ;
  - **24 rouges propres à la branche** : 22 introduits par CORRECTION-4/6 → **corrigés** (commit `cb70159c7`) ;
    2 déjà rouges sur `fix/retouches-1129` et verts sur `main` → **non corrigés, à reprendre dans
    `fix/retouches-1129`** : `test_outil_permis_fix10::test_lot4_structurel_usage_par_usage_du_depot`,
    `test_retours17_permis::test_w1_w2_partition_exacte_somme_egale_total`.
- **Front** : TypeScript propre ; vitest 402 verts, 2 rouges (`NoteClassement`, **aussi rouges sur `main`**, erreur
  d'environnement maplibre), 13 fichiers non chargés (même cause : `node_modules` lié par lien symbolique,
  « Denied ID maplibre-gl-worker »). Instantané de la page Données mis à jour (oiseau de chargement,
  RETOUCHES-1129 A, commit `bcc3a2e99`).
