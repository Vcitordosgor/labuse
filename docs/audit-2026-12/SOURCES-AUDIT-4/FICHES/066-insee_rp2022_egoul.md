# Fiche 66 — INSEE RP2022 — fichier détail Logements (EGOUL)

**Statut** `connecte` · **slug réservoir** `insee_rp2022_egoul` · **catégorie** assainissement · **producteur déclaré** INSEE · **accès** import CSV/zip
URL documentation : https://www.insee.fr/fr/statistiques/8647099  
URL endpoint : https://www.insee.fr/fr/statistiques/fichier/8647099/RP2022_logemt.zip  
Nature registre : `propre` · tables déclarées : `anc_maille_taux`, `rp_logement_commune` · couches (kind) : aucune

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | RP2022 — fichier détail Logements, publié le 16/10/2025 (INSEE) | RP2023 — fichier détail Logements INSEE, publié le 15/10/2026 |
| horizon de la donnée (`source_horizon_at`) | — | 2023-01-01 |
| dernière ingestion (`last_sync_at`) | — | 2026-11-26 22:51:04 |
| mode de remplissage / cadence prévue chez nous | one_shot / — (365 j) | one_shot / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `anc_maille_taux.millesime` max = RP2022<br>`rp_logement_commune.millesime` max = RP2022<br>`rp_logement_commune.ingested_at` max = 2026-09-14 23:35:43.949404+04 | `anc_maille_taux.millesime` max = RP2023<br>`rp_logement_commune.millesime` max = RP2022<br>`rp_logement_commune.ingested_at` max = 2026-09-14 23:35:43.949404+04 |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : RP2022 — fichier détail Logements ordinaires en 2022 (Fichier détail - Octobre 2025)  
Date/millésime publié : 2025-10-16 · Cadence du producteur : annuelle (millésime RP publié chaque année, aucune date de prochaine parution affichée sur la page)  
Preuve : https://www.insee.fr/fr/statistiques/8647099  
Lu sur la page : La page « Logements ordinaires en 2022 - Recensement de la population - Fichiers détail » affiche « Paru le 16/10/2025 » et « Fichier détail - Octobre 2025 », fichiers RP2022_logemt.*, aucun RP2023 trouvé sur cette page

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `api`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 2025-02-12T09:44:01.009000+00:00 », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `ok` ; ingestion ONE-SHOT à la main (`labuse ingest-…`), aucune relance planifiée.

**Verdict fraîcheur — LOCAL : EN RETARD (1 millésime : local RP2022 (16/10/2025) ; prod a chargé le RP2023 (15/10/2026))**  
**Verdict fraîcheur — PROD : À JOUR (RP2023 publié le 15/10/2026, sync 26/11/2026)**  
**Écart local ↔ prod** : millésime : local « RP2022 — fichier détail Logements, publié le 16/10/2025 (INS » ≠ prod « RP2023 — fichier détail Logements INSEE, publié le 15/10/202 »; horizon : local « — » ≠ prod « 2023-01-01 »; last_sync : local « — » ≠ prod « 2026-11-26 22:51:04.97958+04 »; `anc_maille_taux` : 350 lignes local / 351 prod.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : `anc_maille_taux` : aucun INSERT/COPY trouvé dans `src/labuse` ni `scripts` (table remplie hors code, ou par ORM/`CREATE TABLE AS`); `rp_logement_commune` : aucun INSERT/COPY trouvé dans `src/labuse` ni `scripts` (table remplie hors code, ou par ORM/`CREATE TABLE AS`).
URL/fichier appelé : https://www.insee.fr/fr/statistiques/fichier/8647099/RP2022_logemt.zip. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `anc_maille_taux` | 350 | 351 | maille commune (`insee`), pas de rattachement parcelle |
| `rp_logement_commune` | 24 | 24 | maille commune (`insee`), pas de rattachement parcelle |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=66) : **non déclarée au registre labuse.couverture**
- `anc_maille_taux` (clé : insee) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 4 | 5 | | Bras-Panon | 6 | 6 |
  | Entre-Deux | 4 | 4 | | L'Étang-Salé | 7 | 7 |
  | Petite-Île | 6 | 6 | | La Plaine-des-Palmistes | 1 | 1 |
  | Le Port | 17 | 17 | | La Possession | 14 | 14 |
  | Saint-André | 16 | 16 | | Saint-Benoît | 14 | 14 |
  | Saint-Denis | 63 | 63 | | Saint-Joseph | 13 | 13 |
  | Saint-Leu | 13 | 13 | | Saint-Louis | 20 | 20 |
  | Saint-Paul | 41 | 41 | | Saint-Pierre | 32 | 32 |
  | Saint-Philippe | 4 | 4 | | Sainte-Marie | 14 | 14 |
  | Sainte-Rose | 8 | 8 | | Sainte-Suzanne | 10 | 10 |
  | Salazie | 7 | 7 | | Le Tampon | 25 | 25 |
  | Les Trois-Bassins | 5 | 5 | | Cilaos | 6 | 6 |

- `rp_logement_commune` (clé : insee) — lignes par commune, local / prod :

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
| fiche parcelle | NON | aucun lecteur trouvé |
| fiche commune | **OUI** | `src/labuse/api/fiche_commune.py:312` (rp_logement_commune) ; `src/labuse/api/fiche_commune.py:314` (rp_logement_commune) ; `src/labuse/api/fiche_commune.py:326` (rp_logement_commune) … (+2) |
| couches de la carte | NON | aucun lecteur trouvé |
| filtres | NON | aucun lecteur trouvé |
| outils (menu Outils) | **OUI** (1 outil(s)) | ANC (service) — `src/labuse/anc_service.py:17` |
| exports PDF/Excel | NON | aucun lecteur trouvé |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | NON | aucun lecteur trouvé |
| moteur de faisabilité | NON | aucun lecteur trouvé |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 2 donnée(s) déclarée(s) sur ce réservoir — `parc_ancien_pct` (Parc construit avant 1991) → robinets fiche ; `part_logements_egout_pct` (Logements raccordés à l'égout) → robinets fiche.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : fiche_parcelle 1, fiche_commune 1.

**Lue par** : 2 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « INSEE RP2022 — fichier détail Logements (EGOUL) » / « RP2023 — fichier détail Logements INSEE, publié le 15/10/2026 » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : PARTIEL — même RP que 41/133.

**C2. Doublon de branchement** : PARTIEL — le taux ANC commune était servi par 68 (retirée) : vérifier qu'aucun export ne lit encore `anc_office_eau_commune` (voir fiche 68 B).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `anc_maille_taux` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.
- `rp_logement_commune` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.

## Verdict de la fiche

**À CORRIGER**

- [fausse un résultat client] local sert le taux de non-raccordement (EGOUL) du RP2022 là où la prod sert le RP2023 : écart local↔prod sur une donnée de fiche

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
