# À AUTORISER — écritures dans la base `labuse`

> **30/11/2026 après-midi — écritures autorisées JOUÉES** : voir `ECRITURES-JOUEES-1130.md` (lots joués / sautés /
> annulés, sauvegardes, empreintes, commandes de retour arrière). Ce qui reste à autoriser est en fin de fichier
> (« Reste à autoriser après le 30/11 »).

Session autonome du 30/11/2026, branche `fix/corrections-2-6` (worktree `~/Desktop/labuse-corrections`).
**Rien de ce qui suit n'a été écrit dans `labuse`.** Chaque lot a été joué sur la base d'essai
`labuse_scanfix` (schéma isolé `c2`, copie des tables concernées), avec sauvegarde, empreinte avant/après
et retour arrière vérifié (empreinte après retour = empreinte d'avant).

Commande type, une fois le lot autorisé (depuis `~/Desktop/labuse-corrections`) :

```bash
PYTHONPATH=src ~/Desktop/labuse/.venv/bin/python scripts/correction2_ecritures.py appliquer --lot <lot> --db postgresql+psycopg://openclaw@localhost:5432/labuse --autorise
```

Le script crée d'abord `<table>_bak_correction2__AAAAMMJJ_HHMMSS` pour chaque table du lot, imprime les
empreintes `count(*), sum(hashtext(t.*::text))` avant/après et le suffixe de sauvegarde. Retour arrière :

```bash
PYTHONPATH=src ~/Desktop/labuse/.venv/bin/python scripts/correction2_ecritures.py retour --lot <lot> --db postgresql+psycopg://openclaw@localhost:5432/labuse --autorise --bak <suffixe>
```

Après chaque lot : `q_v20` (433 229 / −444371845711) et les bilans à recontrôler
(`scripts/correction2_mesure.py --bilans`), purge des caches `fiche_cache` / `commune_contexte_cache`
(vides au 30/11), redémarrage de l'API.

---

## CORRECTION-2 — millésimes publiés et bâti compté une fois

Fichiers officiels téléchargés (hors dépôt) : `/tmp/correction2/` (DVF 2026-S1, SRU 2026, Cerema 2011-2025,
Sitadel 2026-11, RP 2023). Mesure de l'effet, sans écrire : `docs/audit-2026-11/correction-2/*.json`.
Preuve d'essai : `docs/audit-2026-11/correction-2/essai_<lot>.json`.

Ordre conseillé : bâti → SRU → ENAF → RP → Sitadel → (RNE, BODACC) → DVF.

| Lot | Tables écrites | Volume | Essai `labuse_scanfix` | Effet mesuré (session ombre sur `labuse`) | Risque Bilan |
|---|---|---|---|---|---|
| `bati` | `parcel_bati_emprise` (reconstruction complète), `parcel_bati_emprise_meta` | 37 259 → 37 250 lignes ; 14 662 baissent | ✅ 37 259 → 37 250, retour OK | dormants **862 → 893**, La Plaine **24 → 31** ; AL0157 329 → 110 m² ; EO0638 8,6 → 4,3 m² | aucun (le Bilan ne lit pas cette table) |
| `sru` | `commune_contexte_sru` (24 lignes remplacées) | 24 | ✅ retour OK | 24 taux, 12 déficits, 6 cibles changent (Saint-Joseph 20 → 25 %, déficit 6,1 → 10,9) | aucun (affichage, composite Communes) |
| `enaf` | `commune_conso_enaf` (upsert 24) | 24 | ✅ retour OK | conso 2021-2024 change pour 23 communes (Saint-Denis 82,4 → 43,2 ha), 4 statuts ZAN changent | aucun |
| `rp` | `iris_rp` (upsert 344 IRIS, RP 2023) | 344 | ⏳ fichier INSEE en cours de téléchargement (Melodi bridé) | voir `rp.json` quand mesuré | aucun |
| `dvf` | `dvf_mutations_parcelle`, `dvf_mutation_detail`, `fraicheur_etat` (`dvf:res:2026-S1`), `data_sources` (millésime DVF) | +4 834 lignes par parcelle (2 351 mutations), +2 856 détails | ✅ 102 551 → 107 385, retour OK | voir `dvf.json` (Estimer, séries terrain nu) et `bilans.json` | **OUI** — le DVF par parcelle nourrit le terrain nu et des repères du Bilan : voir DECISIONS.md C2-D2 |

Lots préparés mais **non joués même sur l'essai** (ils passent par des appels réseau longs ou bloqués) :

| Lot | Commande existante | Volume / état | Blocage |
|---|---|---|---|
| Sitadel 2026-11 | `labuse ingest-permits --refresh` (puis la chaîne existante rebâtit `pc_caducs`, qui refuse un swap vide) | fichier 2026-11 relu : 52 113 permis (clé numéro × type), **305 nouveaux**, 168 de la base absents du fichier (fonds ODS/SDES anciens, déjà connus) ; dernière autorisation 02/11/2026 | aucun ; à rejouer après les autres lots (les dormants en dépendent) |
| RNE dirigeants | `labuse ingest-inpi-rne` (relecture roulante, ≈ 2 h, ≈ 9 600 SIREN) | `pm_dirigeants` 27 037 lignes, chargées le 05/07/2026 | identifiants `INPI_API_*` dans `~/Desktop/labuse/.env` : appel réseau authentifié + 2 h, non lancé |
| BODACC | `labuse ingest-bodacc` | procédures jusqu'au 21/08/2026 | **API BODACC (opendatasoft) en quota dépassé jusqu'au 01/12/2026 00:00 UTC** (« Too many requests on the domain ») : relancer après |
| Doublons BD TOPO (option) | suppression de 303 576 lignes `spatial_layers kind='batiment'` | 817 506 → 513 930 | décision à part (DECISIONS.md C2-D1) ; le code « union » suffit à corriger les chiffres |

---

## CORRECTION-3 — une seule source par grandeur

Script : `scripts/correction3_ecritures.py` (`essai` sur labuse_scanfix, `appliquer --db … --autorise`
sur labuse ; sauvegardes `<table>_bak_correction2__AAAAMMJJ_HHMMSS`, nom commun au script d'écriture).

| Lot | Tables | Volume | Essai `labuse_scanfix` | Effet |
|---|---|---|---|---|
| `blocs` | `parcel_blocs`, `parcel_bloc_membres` (reconstruction `blocs.build_blocs`, plancher servi) | 11 181 blocs ; voir `correction-3/mesure.json` (blocs dont le plancher change) | ✅ 669 → 668 blocs, retour OK (TRUNCATE commun des deux tables, clé étrangère) | Blocs fonciers : plancher = somme de `potentiel_batir` des membres |
| `emprise` | `parcel_emprise_bdtopo` (**table nouvelle**, emprise BD TOPO union des parcelles de `parcel_solar`) | ≈ 431 663 lignes | ✅ 39 354 lignes (sous-ensemble), témoins AL0157 109,7 / EO0638 4,3 / AD0827 7,4 m², retour = DROP OK | tri « toiture » de la Prospection solaire sur la même valeur que l'écran (DECISIONS C3-D1) |
| `fiche_cache`, `commune_contexte_cache` | purge | 0 ligne au 30/11 (tables vides) | — | sinon l'ancien texte « Analyse LABUSE » / piscine resterait servi en prod |

Aucune autre écriture : Successions, Solaire (page), Scan, Piscines et la fiche sont calculés à la lecture.

---

## CORRECTION-5 — état des sociétés propriétaires

| Lot | Table | Écriture | Volume / durée | Essai `labuse_scanfix` (c2) | Effet mesuré sans écrire |
|---|---|---|---|---|---|
| `owner_enrichment` | `owner_enrichment` (**upsert par SIREN**, une ligne par SIREN : pas d'historique) | `labuse owner-enrichment-rafraichir` (nouvelle commande ; `score-v-fetch` ne requête QUE les SIREN absents et n'aurait rien rafraîchi) | 10 162 SIREN propriétaires (dont 855 jamais relevés, publics compris) à ≤ 7 req/s ≈ 25 min ; client générique « LA-BUSE/0.1 », aucun contact personnel | ✅ 23 SIREN rafraîchis, 9 685 → 9 686 lignes, retour arrière OK ; SCI TECHER → « société radiée le 15/07/2026 », Département 229740014 → actif, 2 rue de la Source | 303 SIREN relus : **36 changent d'état (11,9 %)**, ≈ 1 200 extrapolés ; 8 sociétés passent « radiées » ; 24 inconnues deviennent actives |
| | `fiche_cache` | purge | 0 ligne au 30/11 | — | sinon l'ancien état resterait servi |
| | `data_sources` | `last_sync_at` « Recherche d'entreprises » | 1 ligne | — | — |

**Retour arrière** : le mandat proposait `DELETE … WHERE fetched_at >= début` ; c'est **faux** ici — la
table est en upsert (une ligne par SIREN, `fetched_at` réécrit) : un DELETE supprimerait les relevés
existants. Retour = `TRUNCATE owner_enrichment; INSERT … SELECT * FROM owner_enrichment_bak_…`
(essayé sur l'essai, empreinte égale). Aucune clé étrangère ne pointe vers `owner_enrichment`.
Aucun recalcul de score ne doit suivre (`score_v.py:313` ne lit l'état C qu'au recalcul).

---

## CORRECTION-6 — écritures préparées (non essayées, faute de temps, sauf mention)

| Sous-lot | Table | Écriture | Volume | Retour arrière |
|---|---|---|---|---|
| 6.C (C1) | `comparateur_raw_cache` | purge (le code ne compte plus le déficit SRU des exemptées ; le cache en base garde l'ancien calcul) | 5 lignes | réinsertion depuis la sauvegarde |
| 6.A (A3) | `plu_couverture` | recalcul après la réingestion du 26/11 (`scripts/mesure_couverture_plu_outil_plu_fix_1.py`) | 24 communes | sauvegarde + réinsertion |
| 6.A (A4) | `plu_reglement_extrait.tsv` | recalcul sur texte normalisé (U+00A0, U+202F → espace) ; **le code de normalisation n'est pas écrit** | ≈ 3 209 extraits | sauvegarde de la colonne |
| 6.G (G4) | nouvelle `ppr_etat` | état des PPR (GASPAR `pprn?codeInsee=`) ; **chargeur non écrit** | 24 communes | DROP TABLE |
| 6.J (J2) | `taxe_amenagement_secteur` | +1 171 lignes « taux non publié » — **après décision C6-D2** | 1 171 | DELETE des lignes marqueur |
| 6.L (L1) | `toiture_lidar` | purge du cache — **après** correction du choix du bâtiment (non faite) | tout le cache | sauvegarde + réinsertion |
| tous | `fiche_cache`, `commune_contexte_cache` | purge | 0 ligne au 30/11 | — |


---

## Reste à autoriser après le 30/11/2026

| Lot | Pourquoi pas aujourd'hui | Commande / état |
|---|---|---|
| RNE dirigeants | exclu le 30/11 | `labuse ingest-inpi-rne` (identifiants INPI, ≈ 2 h) |
| BODACC | exclu le 30/11 (aucun appel, même en essai) | `labuse ingest-bodacc` après le 01/12 |
| Doublons `spatial_layers` bâtiment | exclu le 30/11 | 303 576 lignes ; voir DECISIONS C2-D1 (mesure : 0 bilan ne bouge) |
| Taxe d'aménagement — 1 171 marqueurs code 99 (C6-D2) | code écrit le 30/11 (commit `267c541c5`), lot non listé dans l'autorisation | ré-ingestion DELTA `labuse ingest-taxe-amenagement` (réseau data.economie.gouv.fr) : sauvegarde `taxe_amenagement_secteur`, puis contrôle « aucun montant ne bouge » sur les bilans des 1 171 parcelles ; retour = restauration de la sauvegarde |
| `plu_reglement_extrait.tsv` (A4), `ppr_etat` (G4), purge `toiture_lidar` (L1) | code non écrit | — |
| ZAN 2021-2025 (C2-D3, option 2) | à faire dans la suite de CORRECTION-6 | colonne `conso_2021_2025_m2` + texte de méthode |
