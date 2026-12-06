# Fiche 73 — FRR ex-ZRR — zone spéciale d'action rurale (Légifrance)

**Statut** `connecte` · **slug réservoir** `frr_ex_zrr` · **catégorie** fiscal · **producteur déclaré** Légifrance / Région Réunion · **accès** seed CSV (texte réglementaire)
URL documentation : https://www.legifrance.gouv.fr/jorf/id/JORFTEXT000049746820  
URL endpoint : https://www.legifrance.gouv.fr/jorf/id/JORFTEXT000049746820  
Nature registre : `propre` · tables déclarées : `spatial_layers`, `territoire_fiscal_commune` · couches (kind) : `frr`

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | ZSAR 1978 · FRR 01/07/2024 · réf. ZRR 2017 (Région) | ZSAR 1978 · FRR 01/07/2024 · réf. ZRR 2017 (Région) |
| horizon de la donnée (`source_horizon_at`) | 2024-12-31 | 2024-12-31 |
| dernière ingestion (`last_sync_at`) | — | — |
| mode de remplissage / cadence prévue chez nous | one_shot / — (365 j) | one_shot / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `territoire_fiscal_commune.updated_at` max = 2026-08-17 16:50:48.762997+04<br>`spatial_layers kind=frr` created_at min/max = 2026-08-24 / 2026-08-24 | `territoire_fiscal_commune.updated_at` max = 2026-11-03 22:45:24.651352+04<br>`spatial_layers kind=frr` created_at min/max = 2026-11-03 / 2026-11-03 |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : Arrêté du 19 juin 2024 constatant le classement de communes en zone France ruralités revitalisation (JORF n°0144 du 20 juin 2024, texte 51, NOR TREB2414964A), effet au 1er juillet 2024  
Date/millésime publié : 2024-06-20 · Cadence du producteur : figée (arrêté de classement, révision par nouvel arrêté)  
Preuve : https://www.legifrance.gouv.fr/jorf/id/JORFTEXT000049746820  
Lu sur la page : Légifrance : « Les communes classées en zone France ruralités revitalisation figurent en annexe » (art. 1), classement prenant effet au 1er juillet 2024 (art. 2), la page ne mentionne ni ZSAR 1978 ni référence ZRR 2017 Région (ces mentions locales ne sont pas vérifiables sur cette URL)

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `agent`, actif=t) — prod : dernier passage 2026-11-29 23:00, vu « Arrêté du 14 avril 2025 », statut `nouvelle_version` ; local : dernier passage 2026-09-24 03:48, statut `nouvelle_version` ; ingestion ONE-SHOT à la main (`labuse ingest-…`), aucune relance planifiée.

**Verdict fraîcheur — LOCAL : EN RETARD (1 acte : la sentinelle `agent` signale « Arrêté du 14 avril 2025 » (nouvelle_version) non intégré ; base au classement FRR 01/07/2024 — contenu de l'arrêté pour le 974 NON VÉRIFIÉ)**  
**Verdict fraîcheur — PROD : idem**  
**Écart local ↔ prod** : aucun sur les colonnes `data_sources` comparées ni sur les comptes.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : couche `frr` → `src/labuse/ingestion/layers_ingest.py` KIND_SOURCE (source déclarée « FRR ex-ZRR — zone spéciale d'action rurale (Légifrance) »); `territoire_fiscal_commune` écrite par `src/labuse/territoire_fiscal.py:139` (INSERT INTO).
URL/fichier appelé : https://www.legifrance.gouv.fr/jorf/id/JORFTEXT000049746820. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `territoire_fiscal_commune` | 24 | 24 | maille commune (`insee`), pas de rattachement parcelle |
| `spatial_layers kind=frr` | 23 | 23 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=73 |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=73) : **non déclarée au registre labuse.couverture**
- `kind:frr` (clé : géométrie ∩ contour communal) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 5 | 5 | | Bras-Panon | 4 | 4 |
  | Entre-Deux | 6 | 6 | | L'Étang-Salé | 3 | 3 |
  | Petite-Île | 3 | 3 | | La Plaine-des-Palmistes | 4 | 4 |
  | Le Port | 2 | 2 | | La Possession | 5 | 5 |
  | Saint-André | 4 | 4 | | Saint-Benoît | 8 | 8 |
  | Saint-Denis | 4 | 4 | | Saint-Joseph | 6 | 6 |
  | Saint-Leu | 4 | 4 | | Saint-Louis | 6 | 6 |
  | Saint-Paul | 4 | 4 | | Saint-Pierre | 6 | 6 |
  | Saint-Philippe | 3 | 3 | | Sainte-Marie | 4 | 4 |
  | Sainte-Rose | 6 | 6 | | Sainte-Suzanne | 4 | 4 |
  | Salazie | 9 | 9 | | Le Tampon | 7 | 7 |
  | Les Trois-Bassins | 4 | 4 | | Cilaos | 10 | 10 |

- `territoire_fiscal_commune` (clé : commune) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 1 | 1 | | Bras-Panon | 1 | 1 |
  | Entre-Deux | 1 | 1 | | L'Étang-Salé | 1 | 1 |
  | Petite-Île | 1 | 1 | | La Plaine-des-Palmistes | 1 | 1 |
  | Le Port | 1 | 1 | | La Possession | 1 | 1 |
  | Saint-André | 1 | 1 | | Saint-Benoît | 1 | 1 |
  | Saint-Denis | 1 | 1 | | Saint-Joseph | 1 | 1 |
  | Saint-Leu | 1 | 1 | | Saint-Louis | 1 | 1 |
  | Saint-Paul | 1 | 1 | | Saint-Pierre | 1 | 1 |
  | Saint-Philippe | 1 | 1 | | Sainte-Marie | 1 | 1 |
  | Sainte-Rose | 1 | 1 | | Sainte-Suzanne | 1 | 1 |
  | Salazie | 1 | 1 | | Le Tampon | 1 | 1 |
  | Les Trois-Bassins | 1 | 1 | | Cilaos | 1 | 1 |


**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/api/app.py:2404` (territoire_fiscal_commune) ; `src/labuse/api/app.py:2408` (territoire_fiscal_commune) ; `src/labuse/api/app.py:2412` (territoire_fiscal_commune) … (+4) |
| fiche commune | **OUI** | `src/labuse/api/fiche_commune.py:706` (frr) |
| couches de la carte | NON | aucun lecteur trouvé |
| filtres | NON | aucun lecteur trouvé |
| outils (menu Outils) | **OUI** (2 outil(s)) | ZFANG/FRR (fiche) — `src/labuse/territoire_fiscal.py:114` ; Projets — `src/labuse/api/projets.py:233` |
| exports PDF/Excel | **OUI** | `src/labuse/exports/blocs/commune.py:50` (frr) ; `src/labuse/exports/blocs/commune.py:51` (frr) ; `src/labuse/exports/miroir.py:1423` (frr) … (+1) |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | **OUI** | `src/labuse/api/events.py:1053` (frr) |
| scoring | NON | aucun lecteur trouvé |
| moteur de faisabilité | NON | aucun lecteur trouvé |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 3 donnée(s) déclarée(s) sur ce réservoir — `dispositifs_couche` (Dispositifs et périmètres (couche)) → robinets couche ; `perimetres_dispositifs_liste` (Périmètres et dispositifs (parcelle)) → robinets fiche ; `frr_classement_commune` (FRR — classement de la commune) → robinets fiche.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : fiche_parcelle 2, fiche_commune 1, outil 1, couche_carte 1.

**Lue par** : 5 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « FRR ex-ZRR — zone spéciale d'action rurale (Légifrance) » / « ZSAR 1978 · FRR 01/07/2024 · réf. ZRR 2017 (Région) » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : aucune autre ligne `data_sources` avec le même producteur, la même URL ou le même jeu (vérifié sur les 130 lignes : URL endpoint/documentation, `alias_de`, nom du jeu).

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `territoire_fiscal_commune` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.
- `spatial_layers kind=frr` — identiques (géométrie+subtype+name+attrs) : local **0** / prod **0** ; même géométrie+subtype (attrs différents) : local 0 / prod 0 ; commune renseignée ≠ géométrie : local **0** / prod **0** ; commune NULL : local 0 / prod 0 ; data_source_id NULL : local 0 / prod 0.

## Verdict de la fiche

**SAINE**

**À trancher par Vic** : l'arrêté du 14/04/2025 (sentinelle FRR) modifie-t-il le classement d'une commune 974 ? à lire avant toute correction.

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
