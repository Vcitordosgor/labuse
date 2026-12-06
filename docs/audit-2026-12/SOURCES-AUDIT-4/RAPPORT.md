# SOURCES-AUDIT-4 — Rapport (chaque source : fraîcheur, injection, doublon)

Audit du 2026-12-06 · lecture seule (locale `labuse@localhost`, prod `labuse-vps` en SELECT) · code `origin/main` ab914ab45 · 130 fiches de source + 11 fiches fantômes dans `FICHES/` · tableau `SYNTHESE.csv` · preuve de complétude `CONTROLE.md`.

## 1. Comptes par statut (`data_sources`)

| statut | local | prod |
|---|---:|---:|
| `alias` | 6 | 6 |
| `connecte` | 94 | 94 |
| `hub` | 4 | 4 |
| `interne` | 1 | 1 |
| `live` | 3 | 3 |
| `manuel` | 2 | 2 |
| `partenariat_requis` | 14 | 14 |
| `retiree` | 5 | 6 |
| **total** | **129** | **130** |

Écart : la ligne **80** (ZNIEFF Région, `retiree`) n'existe qu'en prod ; les 129 autres id sont communs. Les colonnes `source_millesime` / `last_sync_at` / `mode_remplissage` divergent sur 44 sources (détail dans chaque fiche, bloc A « Écart local ↔ prod »).

## 2. Sources par verdict

- **Verdict de fiche** : SAINE 55 · À CORRIGER 75 (sur 130).
- **Fraîcheur LOCAL** : À JOUR 57 · INVÉRIFIABLE 30 · SANS OBJET 24 · EN RETARD 18 · ABSENTE 1.
- **Fraîcheur PROD** : À JOUR 67 · INVÉRIFIABLE 29 · SANS OBJET 25 · EN RETARD 9.
- « SANS OBJET » (4e libellé, hors mandat) = aucune donnée stockée : hubs, retirées, partenariats, relais de flux. « À JOUR (cadence prévue) » = derrière le producteur mais dans la `cadence_attendue_jours` déclarée (voir §5).
- **Mécanisme** : 7 sources portées par un job du registre (`ingest-bodacc`, `ingest-sitadel`, `ingest-inpi-rne`, `ingest-dpe`, `ingest-sirene`, `ingest-dvf`, `sync-gpu`/`plu-veille-nuit`) ; 87 avec une sonde amont seulement ; 36 sans aucun mécanisme (ou simple rappel). Les 4 sources déclarées `cron_mensuel` sans job : 44, 99, 143, 147.

## 3. Défauts par gravité (numéro de fiche entre crochets)

### 3.1 Fausse un résultat client — 11

- [17] kind=batiment : 275020 ligne(s) strictement identique(s) en local / 318278 en prod — effet client : VÉRIFIÉ sur échantillon local : 222 737 géométries de bâtiment présen…
- [28] LOCAL sert l'érosion côtière 2018 (taux m/an → exclude/flag) alors que l'INEC 2026 existe et est en prod : écart local↔prod sur une règle éliminatoire
- [66] local sert le taux de non-raccordement (EGOUL) du RP2022 là où la prod sert le RP2023 : écart local↔prod sur une donnée de fiche
- [102] local : pression ZAN et enveloppe ZAN restante calculées sur 2021-2024, prod sur la série au 01/01/2025 — écart local↔prod
- [133] local sert les bases IRIS RP2022 là où la prod sert RP2023 (écart local↔prod sur la fiche commune / Étude de zone)
- [F-01] couche servie à la fiche parcelle sans ligne `data_sources`, sans slug, sans sentinelle : fraîcheur et provenance invisibles du client et de l'admin
- [F-01] PROD : 0 ligne `cdl_intervention` (27 en local, créées le 01/12/2026) — `servitudes.py` classe ce kind `_SANS_CONTROLE_ABSENCE` : la fiche prod affiche « aucun périmètre…
- [F-02] deux couches réglementaires (préemption) servies sans ligne catalogue : le client ne peut pas savoir de quand date l'info-surf GPU lue
- [F-02] PROD : 0 ligne `zad` et 0 `ens_preemption` (5 et 3 en local, créées le 01/12/2026) — en prod la fiche dit « hors ZAD / hors préemption ENS » partout, sans signaler l'abs…
- [F-03] dérivé PLU rattaché par la couverture à la source RPG : provenance trompeuse ; aucune ligne catalogue ni mécanisme
- [F-03] PROD : 0 ligne `safer_preemption` (3 146 en local, créées le 01/12/2026) — la fiche prod dit « hors préemption SAFER » pour toute parcelle (`_SANS_CONTROLE_ABSENCE`)

### 3.2 Retard — 4

- [16] prod : permis arrêtés au 30/09/2026 alors que SDES a diffusé 2026-10 et 2026-11 ; dernier job du 15/11 en échec (voir mécanisme)
- [37] incohérence cadence déclarée (hebdo, 9 j) vs job mensuel (le 12) : la prod est structurellement en retard de 2 à 4 semaines sur l'ADEME
- [64] Contours IRIS 2024 alors que 2025 et 2026 sont publiés ; les bases IRIS RP2023 (fiche 133, prod) sont en géographie 2025 → risque de non-appariement IRIS
- [126] éligibilité fibre servie au T1 2026 alors que le T2 était publié avant l'ingestion : la chaîne a repris l'ancien fichier

### 3.3 Propreté — 140, regroupés par motif

- **colonne commune ≠ géométrie** (46) : fiches 3, 5, 6, 8, 9, 10, 15, 16, 17, 18, 19, 20, 22, 25, 28, 32, 33, 34, 36, 38, 44, 61, 69, 86, 105, 106, 107, 113, 115, 116, 118, 126, 145, 154.
- **doublons de lignes (tables / couches)** (25) : fiches 3, 5, 8, 10, 17, 19, 20, 25, 28, 44, 84, 88, 105, 106, 112, 113.
- **couverture : communes à 0** (21) : fiches 8, 24, 25, 32, 33, 34, 35, 38, 46, 63, 107, 108, 112, 114, 115, 116, 117, 145, 150, 151.
- **millésime vide au catalogue** (15) : fiches 4, 15, 16, 19, 29, 32, 33, 39, 40, 41, 42, 43, 44, 51, 69.
- **autre (voir la fiche)** (11) : fiches 3, 13, 80, 146, F-04, F-05, F-06, F-08, F-09, F-10, F-11.
- **édition / millésime réel non enregistré** (5) : fiches 1, 6, 8, 17, 22.
- **sentinelle morte ou sans suite** (5) : fiches 51, 61, 75, 94, 148.
- **colonnes catalogue vides (fraicheur_statut / mode / last_sync)** (5) : fiches 128, 150, 151, 152, 157.
- **libellé millésime périmé** (3) : fiches 27, 141, 142.
- **`cron_mensuel` déclaré sans job** (3) : fiches 99, 143, 147.
- **étiquette locale « Saint-Paul »** (1) : fiches 25.

## 4. Sources fantômes (sans ligne `data_sources`)

- [F-01] Conservatoire du littoral — périmètres d'intervention (kind `cdl_intervention`)
- [F-02] ZAD et zones de préemption ENS (GPU info-surf, kinds `zad`, `ens_preemption`)
- [F-03] Préemption SAFER dérivée des zones A/N (kind `safer_preemption`)
- [F-04] État des PPR par commune (kind `ppr_etat`)
- [F-05] Pylônes et postes de transformation BD TOPO (kinds `pylone`, `poste_transformation`)
- [F-06] Résidus de couches PLU (kinds `plu_gpu_zone__archive_m40`, `plu_lineaire_commercial`, `plu_repere_er`)
- [F-07] `cadastre_historique` (archives PCI, fiche 96) — rattachée — rattachée, sans défaut
- [F-08] Tables sans ligne catalogue ni réservoir (locales et communes)
- [F-09] Tables présentes en PROD seulement (`agent_runs`, `fraicheur_controle_nuit`, `mvt_overlays`, `conso_baseline_…
- [F-10] Fonds de carte WMTS sans ligne catalogue (Plan IGN v2, Ortho Express 2025, orthos historiques 1950→2023)
- [F-11] Données du registre sans réservoir source (`densifier_couche`, `copilote_texte_web`)

## 5. À trancher par Vic

- [2] enregistrer le millésime Etalab réellement chargé (répertoire 2026-09-01/) dans source_millesime ?
- [10] basculer le proxy RPG sur le GPKG téléchargeable (campagne 2025) ou rester sur le WFS (2024) ?
- [16] relancer `ingest-sitadel` en prod et traiter l'échec du 15/11 ?
- [22] OCS GE 2.0 D974 est désormais ingéré (fiche 144) : le PROXY BD CARTO (ajouté faute d'OCS GE) a-t-il encore une raison d'être ?
- [49] EDF SEI a REPUBLIÉ un portail (23 jeux, Koumoul, données du 05/12/2026) alors que la raison du retrait était « amont 410 Gone » : rouvrir ?
- [73] l'arrêté du 14/04/2025 (sentinelle FRR) modifie-t-il le classement d'une commune 974 ? à lire avant toute correction.
- [89] BDNB 2026-02.b (07/10/2026) signalé par la sentinelle : le 974 y est-il couvert ? (non vérifié : export France 39 Go)
- [100] RNIC quotidien depuis avril 2026 : garder une cadence annuelle (365 j) ?
- [111] DPF : quel arrêté fait foi (06-3077 du 21/08/2006 en base, 26/12/2006 au GetCapabilities DEAL) ?
- [règle] Les cadences déclarées (`cadence_attendue_jours`) sont souvent bien plus lâches que le producteur (BAN 35 j vs quotidien, RNIC 365 j vs quotidien, CatNat 190 j vs quotidien, ABF 365 j vs hebdo, RNB 30 j vs hebdo) : l'audit a jugé « À JOUR (cadence prévue) » dans ces cas — faut-il resserrer les cadences ou assumer l'écart ?
- [règle] BD TOPO (17) et toutes les couches ingérées par bbox de commune : purger les doublons géométriques et recalculer la colonne `commune` par la géométrie (touche 8 kinds, ~275 k lignes locales / ~318 k prod) — ou garder et dédoublonner à la lecture ?
- [règle] Les lignes `data_sources` au millésime vide (4, 29, 33, 40, 41, 43 des deux côtés ; 15, 16, 44 en prod ; 19, 32, 39, 42, 51, 69 en local) : remplir ou masquer la date sur la page Sources ?
- [règle] Sources `cron_mensuel` sans job (44, 99, 143, 147) et `job_sur_clic` : créer les jobs ou requalifier le mode ?
- [écart] 7 sources servent une donnée plus récente en prod qu'en local (28, 39, 66, 86, 102, 133, 154) et 3 l'inverse (16, 18, 20) : quelle base est la référence de recette ?

## 6. Ce qui n'a pas pu être vérifié

- Producteur NON VÉRIFIÉ le 06/12/2026 pour 22 sources (4, 13, 19, 26, 28, 30, 32, 33, 34, 42, 47, 51, 75, 84, 94, 115, 117, 135, 136, 139, 145, 146) : site 403/500/injoignable ou sans date publiée (motif en fiche).
- Cellules « NON VÉRIFIÉ (délai) » : ordres SQL au-delà de 120 s ou type incompatible (liste dans CONTROLE.md) ; couverture 24 non calculable pour 10 sources ; tables sans commune ni géométrie « NON VÉRIFIABLE » par construction. Sorties prouvées par grep fichier:ligne (aucune API lancée).
