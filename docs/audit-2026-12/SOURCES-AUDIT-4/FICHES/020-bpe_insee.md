# Fiche 20 — BPE INSEE

**Statut** `connecte` · **slug réservoir** `bpe_insee` · **catégorie** attractivite · **producteur déclaré** INSEE · **accès** import
URL documentation : https://www.insee.fr/fr/statistiques/8217525  
URL endpoint : https://www.insee.fr/fr/statistiques/fichier/8217525/BPE25.zip  
Nature registre : `propre` · tables déclarées : `spatial_layers` · couches (kind) : `amenite_bpe`

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | millésime 2025 (géographie au 01/01/2025) | BPE 2025 · fichier géolocalisé révisé le 02/11/2026 |
| horizon de la donnée (`source_horizon_at`) | 2025-12-31 | 2026-11-02 |
| dernière ingestion (`last_sync_at`) | 2026-09-14 16:22:50 | 2026-11-26 22:35:26 |
| mode de remplissage / cadence prévue chez nous | one_shot / — (365 j) | one_shot / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `spatial_layers kind=amenite_bpe` created_at min/max = 2026-09-14 / 2026-09-14 | `spatial_layers kind=amenite_bpe` created_at min/max = 2026-11-26 / 2026-11-26 |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : BPE 2025 (BPE25.zip / BPE25.parquet) - Fichier détail Décembre 2026  
Date/millésime publié : 2026-12-03 · Cadence du producteur : millésime annuel (2025), fichier « actualisé mensuellement » selon la page  
Preuve : https://www.insee.fr/fr/statistiques/8217525  
Lu sur la page : « Équipements géolocalisés (commerce, services, sport, santé...) en 2025 », Paru le 03/12/2026, « Les données sont toutes diffusées en géographie au 1er janvier 2025 », fichier actualisé mensuellement (oppositions sirene)

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `api`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 2026-03-30T14:54:09.198000+00:00 », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `ok` ; ingestion ONE-SHOT à la main (`labuse ingest-…`), aucune relance planifiée.

**Verdict fraîcheur — LOCAL : EN RETARD (1 révision : BPE 2025 fichier révisé 02/11 puis 03/12/2026 (page INSEE « actualisé mensuellement ») ; local chargé le 14/09/2026)**  
**Verdict fraîcheur — PROD : EN RETARD (1 révision : prod porte la révision du 02/11/2026, l'INSEE a republié le 03/12/2026 — même millésime 2025)**  
Même millésime annuel (2025) des deux côtés : le retard porte sur les révisions mensuelles du fichier géolocalisé.
**Écart local ↔ prod** : millésime : local « millésime 2025 (géographie au 01/01/2025) » ≠ prod « BPE 2025 · fichier géolocalisé révisé le 02/11/2026 »; horizon : local « 2025-12-31 » ≠ prod « 2026-11-02 »; last_sync : local « 2026-09-14 16:22:50.671278+04 » ≠ prod « 2026-11-26 22:35:26.647069+04 »; kind `amenite_bpe` : 35544 lignes local / 35550 prod.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : couche `amenite_bpe` → `src/labuse/ingestion/layers_ingest.py` KIND_SOURCE (source déclarée « BPE INSEE »).
URL/fichier appelé : https://www.insee.fr/fr/statistiques/fichier/8217525/BPE25.zip. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `spatial_layers kind=amenite_bpe` | 35544 | 35550 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=20 |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=20) : **non déclarée au registre labuse.couverture**
- `kind:amenite_bpe` (clé : géométrie ∩ contour communal) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 353 | 354 | | Bras-Panon | 519 | 520 |
  | Entre-Deux | 271 | 271 | | L'Étang-Salé | 634 | 634 |
  | Petite-Île | 506 | 505 | | La Plaine-des-Palmistes | 213 | 213 |
  | Le Port | 1514 | 1514 | | La Possession | 1105 | 1102 |
  | Saint-André | 2423 | 2425 | | Saint-Benoît | 1265 | 1265 |
  | Saint-Denis | 6203 | 6207 | | Saint-Joseph | 1331 | 1332 |
  | Saint-Leu | 1645 | 1649 | | Saint-Louis | 1965 | 1963 |
  | Saint-Paul | 4968 | 4969 | | Saint-Pierre | 4243 | 4239 |
  | Saint-Philippe | 183 | 183 | | Sainte-Marie | 1345 | 1350 |
  | Sainte-Rose | 215 | 215 | | Sainte-Suzanne | 814 | 811 |
  | Salazie | 259 | 258 | | Le Tampon | 2993 | 2994 |
  | Les Trois-Bassins | 315 | 316 | | Cilaos | 239 | 238 |


**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/api/app.py:6918` (amenite_bpe) ; `src/labuse/api/app.py:6919` (amenite_bpe) ; `src/labuse/api/app.py:6937` (amenite_bpe) … (+1) |
| fiche commune | NON | aucun lecteur trouvé |
| couches de la carte | NON | aucun lecteur trouvé |
| filtres | **OUI** | `src/labuse/filtres/sources.py:332` (amenite_bpe) ; `src/labuse/filtres/sources.py:363` (amenite_bpe) |
| outils (menu Outils) | NON | aucun lecteur trouvé |
| exports PDF/Excel | NON | aucun lecteur trouvé |
| Copilote | **OUI** | `src/labuse/copilote_v2/resume_fiche.py:641` (amenite_bpe) |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | **OUI** | `src/labuse/scoring/scenarios_v2_build.py:379` (amenite_bpe) ; `src/labuse/scoring/equipement_public.py:15` (amenite_bpe) |
| moteur de faisabilité | NON | aucun lecteur trouvé |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 2 donnée(s) déclarée(s) sur ce réservoir — `bpe_couche` (Équipements INSEE BPE (couche)) → robinets couche ; `equipements_proximite_liste` (À proximité (équipements)) → robinets fiche.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : fiche_parcelle 1, fiche_commune 1, outil 2, filtre 1, couche_carte 1, copilote 1.

**Lue par** : 4 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « BPE INSEE » / « BPE 2025 · fichier géolocalisé révisé le 02/11/2026 » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : aucune autre ligne `data_sources` avec le même producteur, la même URL ou le même jeu (vérifié sur les 130 lignes : URL endpoint/documentation, `alias_de`, nom du jeu).

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `spatial_layers kind=amenite_bpe` — identiques (géométrie+subtype+name+attrs) : local **2179** / prod **2179** ; même géométrie+subtype (attrs différents) : local 10253 / prod 10256 ; commune renseignée ≠ géométrie : local **58** / prod **58** ; commune NULL : local 0 / prod 0 ; data_source_id NULL : local 0 / prod 0.

## Verdict de la fiche

**À CORRIGER**

- [propreté] kind=amenite_bpe : 2179 ligne(s) strictement identique(s) en local / 2179 en prod — effet client : aucun compteur client sommant ces lignes sans DISTINCT identifié — à confirmer (NON VÉRIFIÉ)
- [propreté] kind=amenite_bpe : 58 (local) / 58 (prod) ligne(s) dont la colonne commune ne correspond pas à la géométrie — fausse les comptages par commune si cette colonne est lue ; cause vue sur échantillon (cimetières) : ingestion par bbox de commune, l'objet voisin est inséré sous la commune demandée

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
