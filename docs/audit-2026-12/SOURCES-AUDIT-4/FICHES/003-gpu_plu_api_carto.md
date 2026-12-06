# Fiche 3 — Urbanisme PLU/GPU (API Carto)

**Statut** `connecte` · **slug réservoir** `gpu_plu_api_carto` · **catégorie** urbanisme · **producteur déclaré** IGN / API Carto GPU · **accès** REST/GeoJSON
URL documentation : https://apicarto.ign.fr/api/doc/gpu  
URL endpoint : https://apicarto.ign.fr/api/gpu/zone-urba  
Nature registre : `propre` · tables déclarées : `spatial_layers`, `plu_reglement_extrait` · couches (kind) : `plu_gpu_zone`, `plu_gpu_prescription`

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | GPU/PLU par commune (révisions — détail en fiche) | GPU/PLU par commune (révisions — détail en fiche) |
| horizon de la donnée (`source_horizon_at`) | — | — |
| dernière ingestion (`last_sync_at`) | — | 2026-11-26 23:24:27 |
| mode de remplissage / cadence prévue chez nous | en_direct / — (— j) | en_direct / — (— j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `plu_reglement_extrait.millesime` max = 2026-08-05<br>`plu_reglement_extrait.fetched_at` max = 2026-11-26 11:28:15.63824+04<br>`spatial_layers kind=plu_gpu_zone` created_at min/max = 2026-09-14 / 2026-11-15<br>`spatial_layers kind=plu_gpu_prescription` created_at min/max = 2026-06-28 / 2026-11-22 | `plu_reglement_extrait.millesime` max = 2026-08-05<br>`plu_reglement_extrait.fetched_at` max = 2026-11-26 11:28:15.63824+04<br>`spatial_layers kind=plu_gpu_zone` created_at min/max = 2026-09-14 / 2026-09-14<br>`spatial_layers kind=plu_gpu_prescription` created_at min/max = 2026-06-28 / 2026-11-26 |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : API Carto GPU v2.10.6, données GPU en flux continu (dernier document publié sur le GPU le 05/12/2026)  
Date/millésime publié : 2026-12-05 · Cadence du producteur : continue (publication au fil de l'eau par les collectivités), aucune fréquence annoncée  
Preuve : https://apicarto.ign.fr/api/doc/gpu.yml + https://www.geoportail-urbanisme.gouv.fr/  
Lu sur la page : Doc API Carto GPU : aucune version ni date des données , page d'accueil GPU : « La base du service contient actuellement » 12820 documents d'urbanisme, 49 PSMV, 88963 actes de SUP, 323 SCOT et « Le PLU de la commune KEMBS a été publié le Samedi 05 Décembre 2026 à 09h45 »

**Mécanisme de mise à jour** : job du registre `sync-gpu` (`src/labuse/jobs.py`) — prod : dernier succès 2026-11-15 04:00, dernier échec — (2 ok / 0 échecs dans `job_runs`) ; local : jamais exécuté (`job_runs` vide pour ce job) ; job du registre `plu-veille-nuit` (`src/labuse/jobs.py`) — prod : dernier succès 2026-12-06 08:10, dernier échec — (17 ok / 0 échecs dans `job_runs`) ; local : jamais exécuté (`job_runs` vide pour ce job) ; sentinelle `source_veille` (méthode `temoin`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 0 », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `ok`.
`sync-gpu` (le 15) n'ingère RIEN : il évalue les veilles PLU (diff), la réingestion d'une zone changée reste un geste manuel (`labuse ingest-…`).

**Verdict fraîcheur — LOCAL : À JOUR (flux en direct) — le stock `plu_gpu_zone`/`plu_reglement_extrait` dépend de chaque PLU : contrôlé par `plu-veille-nuit`, pas réingéré par `sync-gpu` (qui ne fait que `veilles_mod.evaluer_toutes`, `jobs_impl.py`)**  
**Verdict fraîcheur — PROD : À JOUR (flux en direct ; last_sync 26/11/2026 ; stock contrôlé par plu-veille-nuit)**  
Bandeau GPU du 06/12/2026 : « Un incident est en cours sur l'alimentation » — flux potentiellement partiel chez le producteur aujourd'hui.
**Écart local ↔ prod** : last_sync : local « — » ≠ prod « 2026-11-26 23:24:27.811359+04 »; kind `plu_gpu_prescription` : 10498 lignes local / 10502 prod.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : couche `plu_gpu_zone` → `src/labuse/ingestion/layers_ingest.py` KIND_SOURCE (source déclarée « Urbanisme PLU/GPU (API Carto) »); couche `plu_gpu_prescription` → `src/labuse/ingestion/layers_ingest.py` KIND_SOURCE (source déclarée « Urbanisme PLU/GPU (API Carto) »); `plu_reglement_extrait` écrite par `src/labuse/ingestion/plu_ingest.py:1248` (INSERT INTO).
URL/fichier appelé : https://apicarto.ign.fr/api/gpu/zone-urba. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `plu_reglement_extrait` | 3378 | 3378 | maille commune (`insee`), pas de rattachement parcelle |
| `spatial_layers kind=plu_gpu_zone` | 5841 | 5841 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=3 |
| `spatial_layers kind=plu_gpu_prescription` | 10498 | 10502 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=3 |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=3) : **communes_a_plu**
- `kind:plu_gpu_prescription` (clé : géométrie ∩ contour communal) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 108 | 108 | | Bras-Panon | 428 | 428 |
  | Entre-Deux | 514 | 514 | | L'Étang-Salé | 150 | 150 |
  | Petite-Île *faible* | 16 | 16 | | La Plaine-des-Palmistes | 896 | 896 |
  | Le Port | 197 | 197 | | La Possession | 106 | 106 |
  | Saint-André *faible* | 25 | 30 | | Saint-Benoît | 574 | 574 |
  | Saint-Denis | 2916 | 2916 | | Saint-Joseph | 457 | 456 |
  | Saint-Leu *faible* | 24 | 24 | | Saint-Louis | 529 | 529 |
  | Saint-Paul | 429 | 429 | | Saint-Pierre | 727 | 727 |
  | Saint-Philippe *faible* | 6 | 6 | | Sainte-Marie | 712 | 712 |
  | Sainte-Rose | 65 | 64 | | Sainte-Suzanne | 139 | 139 |
  | Salazie | 813 | 813 | | Le Tampon | 622 | 622 |
  | Les Trois-Bassins | 264 | 264 | | Cilaos | 222 | 222 |

- `kind:plu_gpu_zone` (clé : géométrie ∩ contour communal) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 171 | 171 | | Bras-Panon | 145 | 145 |
  | Entre-Deux | 197 | 197 | | L'Étang-Salé | 101 | 101 |
  | Petite-Île | 349 | 349 | | La Plaine-des-Palmistes | 279 | 279 |
  | Le Port | 126 | 126 | | La Possession | 259 | 259 |
  | Saint-André | 168 | 168 | | Saint-Benoît | 318 | 318 |
  | Saint-Denis | 265 | 265 | | Saint-Joseph | 357 | 357 |
  | Saint-Leu | 389 | 389 | | Saint-Louis | 262 | 262 |
  | Saint-Paul | 779 | 779 | | Saint-Pierre | 342 | 342 |
  | Saint-Philippe *faible* | 3 | 3 | | Sainte-Marie | 282 | 282 |
  | Sainte-Rose | 140 | 140 | | Sainte-Suzanne | 215 | 215 |
  | Salazie | 335 | 335 | | Le Tampon | 416 | 416 |
  | Les Trois-Bassins | 178 | 178 | | Cilaos | 164 | 164 |

- `plu_reglement_extrait` (clé : commune) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 111 | 111 | | Bras-Panon | 145 | 145 |
  | Entre-Deux | 61 | 61 | | L'Étang-Salé | 130 | 130 |
  | Petite-Île | 272 | 272 | | La Plaine-des-Palmistes | 176 | 176 |
  | Le Port | 260 | 260 | | La Possession | 154 | 154 |
  | Saint-André **0** | 0 | 0 | | Saint-Benoît | 132 | 132 |
  | Saint-Denis | 271 | 271 | | Saint-Joseph | 177 | 177 |
  | Saint-Leu **0** | 0 | 0 | | Saint-Louis | 170 | 170 |
  | Saint-Paul | 346 | 346 | | Saint-Pierre | 134 | 134 |
  | Saint-Philippe **0** | 0 | 0 | | Sainte-Marie | 79 | 79 |
  | Sainte-Rose | 139 | 139 | | Sainte-Suzanne | 99 | 99 |
  | Salazie | 90 | 90 | | Le Tampon | 127 | 127 |
  | Les Trois-Bassins | 156 | 156 | | Cilaos | 149 | 149 |
  Communes à 0 (3) : Saint-André, Saint-Leu, Saint-Philippe — aucune attente par commune déclarée pour cette couche dans FAMILLES : pour information, pas un défaut retenu.


**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/api/servitudes.py:98` (plu_reglement_extrait) ; `src/labuse/api/servitudes.py:657` (plu_reglement_extrait) ; `src/labuse/api/servitudes.py:661` (plu_reglement_extrait) … (+18) |
| fiche commune | NON | aucun lecteur trouvé |
| couches de la carte | **OUI** | `src/labuse/couche_intersection.py:38` (plu_gpu_zone) ; `src/labuse/couche_intersection.py:65` (plu_gpu_zone) ; `src/labuse/couche_intersection.py:105` (plu_gpu_zone) … (+10) |
| filtres | **OUI** | `src/labuse/filtres/sources.py:105` (plu_reglement_extrait) ; `src/labuse/filtres/sources.py:108` (plu_gpu_zone) ; `src/labuse/filtres/cadre.py:142` (plu_gpu_zone) … (+5) |
| outils (menu Outils) | **OUI** (5 outil(s)) | Assemblage — `src/labuse/assemblage.py:358` ; Gabarit réglementaire — `src/labuse/gabarit/builder.py:375` ; Projets — `src/labuse/api/projets.py:1631` ; api/moteurs.py (Assemblage / Communes) — `src/labuse/api/moteurs.py:81` ; api/modules.py (outils serveur) — `src/labuse/api/modules.py:136` |
| exports PDF/Excel | **OUI** | `src/labuse/exports/builder.py:1164` (plu_gpu_zone) ; `src/labuse/exports/builder.py:1170` (plu_gpu_zone) ; `src/labuse/flash/data.py:192` (plu_gpu_prescription) |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | **OUI** | `src/labuse/pige/api.py:2164` (plu_gpu_zone) |
| scoring | **OUI** | `src/labuse/cascade/layers/phase1.py:211` (plu_gpu_zone) ; `src/labuse/cascade/layers/phase1.py:613` (plu_gpu_zone) ; `src/labuse/scoring/p_model/sql.py:245` (plu_gpu_zone) … (+2) |
| moteur de faisabilité | **OUI** | `src/labuse/plu/destinations.py:841` (plu_reglement_extrait) ; `src/labuse/implantation/service.py:886` (plu_reglement_extrait) ; `src/labuse/implantation/service.py:899` (plu_reglement_extrait) … (+26) |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 33 donnée(s) déclarée(s) sur ce réservoir — `zone_plu_famille` (Zonage PLU (par type)) → robinets couche, fiche, pdf ; `gabarit_implantation_m2` (Zone d'implantation réglementaire) → robinets outil ; `gabarit_zone_libere_m2` (Zone d'implantation, terrain libéré) → robinets outil ; `gabarit_emprise_plafond_m2` (Plafond d'emprise) → robinets outil ; `gabarit_couverture_verdict` (Couverture réglementaire) → robinets outil ; `gabarit_hauteur_m` (Hauteur réglementaire (gabarit)) → robinets outil ; `gabarit_plan_2d` (Gabarit — plan 2D (zone d'implantation)) → robinets outil ; `capacite_logements` (Nombre de logements (renvoi)) → robinets fiche, outil ; `sdp_residuelle_m2` (SDP résiduelle) → robinets fiche, outil, pdf ; `potentiel_verdict` (Potentiel (verdict)) → robinets fiche, pdf ; `n_extraits_plu` (extraits (règlement)) → robinets outil ; `simulplu_resultat` (Simuler un changement (parcelles gagnées)) → robinets outil … (+21).
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : fiche_parcelle 8, fiche_commune 5, outil 33, filtre 1, couche_carte 5, export 17, copilote 8.

**Lue par** : 8 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « Urbanisme PLU/GPU (API Carto) » / « GPU/PLU par commune (révisions — détail en fiche) » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : PARTIEL — 9 lignes catalogue sur le même flux GPU (API Carto / WFS GPU) : 3, 44, 63, 67, 105, 106, 107, 108, 151 ; objets différents (zones, SUP, assainissement, ER, EBC, DPU, PEB, SCOT), pas la même donnée.

**C2. Doublon de branchement** : OUI — le zonage est servi par 3 chemins : API Carto en direct (fiche parcelle), stock `spatial_layers kind=plu_gpu_zone` (carte, moteurs), `plu_reglement_extrait` (outil PLU). Risque : une révision publiée au GPU est vue par l'API avant le stock (pas de réingestion automatique).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `plu_reglement_extrait` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.
- `spatial_layers kind=plu_gpu_zone` — identiques (géométrie+subtype+name+attrs) : local **0** / prod **0** ; même géométrie+subtype (attrs différents) : local 0 / prod 0 ; commune renseignée ≠ géométrie : local **4** / prod **4** ; commune NULL : local 0 / prod 0 ; data_source_id NULL : local 0 / prod 0.
- `spatial_layers kind=plu_gpu_prescription` — identiques (géométrie+subtype+name+attrs) : local **7** / prod **6** ; même géométrie+subtype (attrs différents) : local 7 / prod 6 ; commune renseignée ≠ géométrie : local **26** / prod **25** ; commune NULL : local 0 / prod 0 ; data_source_id NULL : local 0 / prod 0.

## Verdict de la fiche

**À CORRIGER**

- [propreté] le job `sync-gpu` porte un nom d'ingestion mais ne synchronise rien (diff seulement) : le stock des zones n'a aucun mécanisme automatique de rafraîchissement
- [propreté] kind=plu_gpu_zone : 4 (local) / 4 (prod) ligne(s) dont la colonne commune ne correspond pas à la géométrie — fausse les comptages par commune si cette colonne est lue ; cause vue sur échantillon (cimetières) : ingestion par bbox de commune, l'objet voisin est inséré sous la commune demandée
- [propreté] kind=plu_gpu_prescription : 7 ligne(s) strictement identique(s) en local / 6 en prod — effet client : aucun compteur client sommant ces lignes sans DISTINCT identifié — à confirmer (NON VÉRIFIÉ)
- [propreté] kind=plu_gpu_prescription : 26 (local) / 25 (prod) ligne(s) dont la colonne commune ne correspond pas à la géométrie — fausse les comptages par commune si cette colonne est lue ; cause vue sur échantillon (cimetières) : ingestion par bbox de commune, l'objet voisin est inséré sous la commune demandée

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
