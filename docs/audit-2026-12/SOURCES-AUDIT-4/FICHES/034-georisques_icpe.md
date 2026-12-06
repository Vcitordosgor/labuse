# Fiche 34 — Géorisques — ICPE

**Statut** `connecte` · **slug réservoir** `georisques_icpe` · **catégorie** risques · **producteur déclaré** BRGM / Géorisques · **accès** REST
URL documentation : https://www.georisques.gouv.fr/doc-api  
URL endpoint : https://www.georisques.gouv.fr/api/v1/installations_classees  
Nature registre : `propre` · tables déclarées : `spatial_layers` · couches (kind) : `icpe`

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | Base ICPE au 03/12/2026 (dates par établissement) | Géorisques ICPE — extrait 974 du 26/11/2026 |
| horizon de la donnée (`source_horizon_at`) | 2026-12-03 | — |
| dernière ingestion (`last_sync_at`) | 2026-12-05 09:58:36 | 2026-11-26 22:20:36 |
| mode de remplissage / cadence prévue chez nous | one_shot / — (365 j) | one_shot / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `spatial_layers kind=icpe` created_at min/max = 2026-09-14 / 2026-12-05 | `spatial_layers kind=icpe` created_at min/max = 2026-09-14 / 2026-11-26 |

**Producteur, vérifié en ligne le 2026-12-06** (NON VÉRIFIÉ) : aucune date globale publiée lisible - API répond 200 avec date_maj par établissement (ex. 2026-03-30)  
Date/millésime publié : NON VÉRIFIÉ · Cadence du producteur : non énoncée  
Preuve : https://www.georisques.gouv.fr/api/v1/installations_classees?code_insee=97415&page=1&page_size=1  
Lu sur la page : API v1 installations_classees HTTP 200 pour 97415 : date_maj « 2026-03-30/06-35-32 », inspections 2023-07-28 et 2022-08-02 - page georisques.gouv.fr/risques/installations/donnees HTTP 406, doc-api ECONNRESET - la « base au 03/12/2026 » locale n'est pas confirmable chez le producteur aujourd'hui

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `api`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 2026-11-15T01:55:46.034000+00:00 », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `ok` ; ingestion ONE-SHOT à la main (`labuse ingest-…`), aucune relance planifiée.

**Verdict fraîcheur — LOCAL : INVÉRIFIABLE (date_maj par établissement seulement) — base au 03/12/2026**  
**Verdict fraîcheur — PROD : INVÉRIFIABLE — extrait du 26/11/2026**  
**Écart local ↔ prod** : millésime : local « Base ICPE au 03/12/2026 (dates par établissement) » ≠ prod « Géorisques ICPE — extrait 974 du 26/11/2026 »; horizon : local « 2026-12-03 » ≠ prod « — »; last_sync : local « 2026-12-05 09:58:36.004682+04 » ≠ prod « 2026-11-26 22:20:36.322531+04 »; kind `icpe` : 1277 lignes local / 1300 prod.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : couche `icpe` → `src/labuse/ingestion/georisques_layers.py` KIND_SOURCE (source déclarée « Géorisques — ICPE »).
URL/fichier appelé : https://www.georisques.gouv.fr/api/v1/installations_classees. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `spatial_layers kind=icpe` | 1277 | 1300 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=34 |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=34) : **certaines**
- `kind:icpe` (clé : géométrie ∩ contour communal) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 7 | 8 | | Bras-Panon | 34 | 34 |
  | Entre-Deux **0** | 0 | 0 | | L'Étang-Salé | 23 | 24 |
  | Petite-Île | 11 | 11 | | La Plaine-des-Palmistes | 12 | 12 |
  | Le Port | 179 | 181 | | La Possession | 31 | 31 |
  | Saint-André | 80 | 81 | | Saint-Benoît | 49 | 51 |
  | Saint-Denis | 116 | 119 | | Saint-Joseph | 53 | 55 |
  | Saint-Leu | 34 | 34 | | Saint-Louis | 69 | 70 |
  | Saint-Paul | 170 | 167 | | Saint-Pierre | 182 | 189 |
  | Saint-Philippe *faible* | 1 | 1 | | Sainte-Marie | 74 | 75 |
  | Sainte-Rose | 7 | 7 | | Sainte-Suzanne | 45 | 47 |
  | Salazie | 25 | 27 | | Le Tampon | 63 | 64 |
  | Les Trois-Bassins | 7 | 7 | | Cilaos | 3 | 3 |

**À signaler** : `kind:icpe` : 1 commune(s) à 0 — Entre-Deux (famille `icpe`, attendu certaines).

**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/api/servitudes.py:946` (icpe) ; `src/labuse/api/served_cascade.py:114` (icpe) ; `src/labuse/api/served_cascade.py:126` (icpe) … (+2) |
| fiche commune | NON | aucun lecteur trouvé |
| couches de la carte | **OUI** | `src/labuse/api/couches_tuyau.py:222` (icpe) ; `src/labuse/api/couches_tuyau.py:223` (icpe) ; `src/labuse/api/couches_tuyau.py:479` (icpe) … (+4) |
| filtres | **OUI** | `src/labuse/filtres/sources.py:215` (icpe) ; `src/labuse/api/nl_semantics.py:43` (icpe) |
| outils (menu Outils) | NON | aucun lecteur trouvé |
| exports PDF/Excel | **OUI** | `src/labuse/exports/builder.py:375` (icpe) ; `src/labuse/exports/miroir.py:254` (icpe) ; `src/labuse/flash/data.py:61` (icpe) … (+5) |
| Copilote | **OUI** | `src/labuse/api/ia.py:110` (icpe) ; `src/labuse/api/ia.py:112` (icpe) ; `src/labuse/api/ia.py:254` (icpe) … (+1) |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | **OUI** | `src/labuse/cascade/layers/etage1.py:261` (icpe) ; `src/labuse/cascade/context.py:261` (icpe) |
| moteur de faisabilité | NON | aucun lecteur trouvé |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 1 donnée(s) déclarée(s) sur ce réservoir — `n_vigilances` (Vigilances) → robinets fiche, outil.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : couche_carte 1.

**Lue par** : 6 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « Géorisques — ICPE » / « Géorisques ICPE — extrait 974 du 26/11/2026 » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : PARTIEL — API Géorisques (fiche 4).

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `spatial_layers kind=icpe` — identiques (géométrie+subtype+name+attrs) : local **0** / prod **0** ; même géométrie+subtype (attrs différents) : local 393 / prod 378 ; commune renseignée ≠ géométrie : local **3** / prod **3** ; commune NULL : local 0 / prod 0 ; data_source_id NULL : local 0 / prod 0.

## Verdict de la fiche

**À CORRIGER**

- [propreté] kind=icpe : 3 (local) / 3 (prod) ligne(s) dont la colonne commune ne correspond pas à la géométrie — fausse les comptages par commune si cette colonne est lue ; cause vue sur échantillon (cimetières) : ingestion par bbox de commune, l'objet voisin est inséré sous la commune demandée
- [propreté] couverture : `kind:icpe` : 1 commune(s) à 0 — Entre-Deux (famille `icpe`, attendu certaines) — le client lit « rien à signaler » là où la donnée est absente

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
