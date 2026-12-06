# Fiche 32 — Géorisques — sites et sols pollués

**Statut** `connecte` · **slug réservoir** `georisques_ssp` · **catégorie** risques · **producteur déclaré** BRGM / Géorisques · **accès** REST
URL documentation : https://www.georisques.gouv.fr/doc-api  
URL endpoint : https://www.georisques.gouv.fr/api/v1/ssp  
Nature registre : `propre` · tables déclarées : `spatial_layers` · couches (kind) : `sol_pollue`

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | — | Géorisques SSP — extrait 974 du 26/11/2026 |
| horizon de la donnée (`source_horizon_at`) | — | — |
| dernière ingestion (`last_sync_at`) | 2026-12-05 09:58:45 | 2026-11-26 22:20:36 |
| mode de remplissage / cadence prévue chez nous | one_shot / — (365 j) | one_shot / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `spatial_layers kind=sol_pollue` created_at min/max = 2026-09-14 / 2026-12-05 | `spatial_layers kind=sol_pollue` created_at min/max = 2026-09-14 / 2026-11-26 |

**Producteur, vérifié en ligne le 2026-12-06** (NON VÉRIFIÉ) : aucune date globale publiée lisible - API répond 200 avec date_maj par fiche  
Date/millésime publié : NON VÉRIFIÉ · Cadence du producteur : non énoncée  
Preuve : https://www.georisques.gouv.fr/api/v1/ssp/casias?code_insee=97415&page=1&page_size=1  
Lu sur la page : API v1 ssp/casias HTTP 200 (fiche SSP4037996 Sucrerie Domaine de Clermont, date_maj 2014-12-04, statut En arrêt) mais pages georisques.gouv.fr doc-api ECONNRESET, donnees/bases-de-donnees HTTP 406, pages SSP HTTP 404/500, api-docs 404 - aucune date de base ni cadence publiée accessible aujourd'hui

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `temoin`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 2:d8fa9dc18e01c137 », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `ok` ; ingestion ONE-SHOT à la main (`labuse ingest-…`), aucune relance planifiée.

**Verdict fraîcheur — LOCAL : INVÉRIFIABLE (producteur sans date globale) — millésime local vide**  
**Verdict fraîcheur — PROD : INVÉRIFIABLE — extrait du 26/11/2026**  
**Écart local ↔ prod** : millésime : local « — » ≠ prod « Géorisques SSP — extrait 974 du 26/11/2026 »; last_sync : local « 2026-12-05 09:58:45.33352+04 » ≠ prod « 2026-11-26 22:20:36.322531+04 »; kind `sol_pollue` : 600 lignes local / 517 prod.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : couche `sol_pollue` → `src/labuse/ingestion/georisques_layers.py` KIND_SOURCE (source déclarée « Géorisques — sites et sols pollués »).
URL/fichier appelé : https://www.georisques.gouv.fr/api/v1/ssp. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `spatial_layers kind=sol_pollue` | 600 | 517 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=32 |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=32) : **certaines**
- `kind:sol_pollue` (clé : géométrie ∩ contour communal) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons *faible* | 1 | 1 | | Bras-Panon | 8 | 8 |
  | Entre-Deux **0** | 0 | 0 | | L'Étang-Salé | 5 | 6 |
  | Petite-Île | 7 | 7 | | La Plaine-des-Palmistes | 10 | 10 |
  | Le Port | 50 | 49 | | La Possession | 12 | 12 |
  | Saint-André | 27 | 29 | | Saint-Benoît | 23 | 23 |
  | Saint-Denis | 68 | 68 | | Saint-Joseph | 14 | 15 |
  | Saint-Leu | 22 | 22 | | Saint-Louis | 18 | 18 |
  | Saint-Paul | 129 | 60 | | Saint-Pierre | 66 | 72 |
  | Saint-Philippe | 4 | 4 | | Sainte-Marie | 28 | 28 |
  | Sainte-Rose | 14 | 14 | | Sainte-Suzanne | 29 | 29 |
  | Salazie | 7 | 8 | | Le Tampon | 22 | 22 |
  | Les Trois-Bassins | 7 | 7 | | Cilaos | 5 | 5 |

**À signaler** : `kind:sol_pollue` : 1 commune(s) à 0 — Entre-Deux (famille `sol_pollue`, attendu certaines).

**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/api/servitudes.py:41` (sol_pollue) ; `src/labuse/api/servitudes.py:199` (sol_pollue) ; `src/labuse/api/servitudes.py:205` (sol_pollue) … (+5) |
| fiche commune | NON | aucun lecteur trouvé |
| couches de la carte | **OUI** | `src/labuse/api/couches_tuyau.py:61` (sol_pollue) ; `src/labuse/api/couches_tuyau.py:62` (sol_pollue) |
| filtres | **OUI** | `src/labuse/filtres/sources.py:215` (sol_pollue) ; `src/labuse/filtres/sources.py:709` (sol_pollue) ; `src/labuse/filtres/sources.py:730` (sol_pollue) … (+1) |
| outils (menu Outils) | NON | aucun lecteur trouvé |
| exports PDF/Excel | **OUI** | `src/labuse/exports/builder.py:403` (sol_pollue) ; `src/labuse/flash/data.py:59` (sol_pollue) ; `src/labuse/flash/data.py:443` (sol_pollue) … (+1) |
| Copilote | **OUI** | `src/labuse/api/ia.py:110` (sol_pollue) ; `src/labuse/api/ia.py:112` (sol_pollue) ; `src/labuse/api/ia.py:248` (sol_pollue) |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | **OUI** | `src/labuse/cascade/layers/etage1.py:90` (sol_pollue) ; `src/labuse/cascade/context.py:261` (sol_pollue) |
| moteur de faisabilité | NON | aucun lecteur trouvé |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 1 donnée(s) déclarée(s) sur ce réservoir — `n_vigilances` (Vigilances) → robinets fiche, outil.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : fiche_parcelle 1, outil 1.

**Lue par** : 6 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « Géorisques — sites et sols pollués » / « Géorisques SSP — extrait 974 du 26/11/2026 » (prod) — local : millésime vide.

## C. Doublons

**C1. Doublon de source** : OUI — même canal /ssp que 116 (CASIAS) et 115 (SIS) : les trois écrivent le kind `sol_pollue`.

**C2. Doublon de branchement** : OUI — 32, 115, 116 écrivent le MÊME kind `sol_pollue` avec des subtypes : la fiche compte les sites pollués une fois par subtype, un site présent en casias ET instruction est compté deux fois.

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `spatial_layers kind=sol_pollue` — identiques (géométrie+subtype+name+attrs) : local **0** / prod **0** ; même géométrie+subtype (attrs différents) : local 86 / prod 37 ; commune renseignée ≠ géométrie : local **36** / prod **12** ; commune NULL : local 0 / prod 0 ; data_source_id NULL : local 0 / prod 0.

## Verdict de la fiche

**À CORRIGER**

- [propreté] millésime vide en local
- [propreté] kind=sol_pollue : 36 (local) / 12 (prod) ligne(s) dont la colonne commune ne correspond pas à la géométrie — fausse les comptages par commune si cette colonne est lue ; cause vue sur échantillon (cimetières) : ingestion par bbox de commune, l'objet voisin est inséré sous la commune demandée
- [propreté] couverture : `kind:sol_pollue` : 1 commune(s) à 0 — Entre-Deux (famille `sol_pollue`, attendu certaines) — le client lit « rien à signaler » là où la donnée est absente

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
