# Fiche 33 — Géorisques — cavités souterraines

**Statut** `connecte` · **slug réservoir** `georisques_cavites` · **catégorie** risques · **producteur déclaré** BRGM / Géorisques · **accès** REST
URL documentation : https://www.georisques.gouv.fr/doc-api  
URL endpoint : https://www.georisques.gouv.fr/api/v1/cavites  
Nature registre : `propre` · tables déclarées : `spatial_layers` · couches (kind) : `cavite`

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | — | — |
| horizon de la donnée (`source_horizon_at`) | — | — |
| dernière ingestion (`last_sync_at`) | 2026-12-05 09:58:40 | 2026-11-07 22:23:44 |
| mode de remplissage / cadence prévue chez nous | one_shot / — (365 j) | one_shot / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `spatial_layers kind=cavite` created_at min/max = 2026-09-14 / 2026-12-05 | `spatial_layers kind=cavite` created_at min/max = 2026-09-14 / 2026-11-07 |

**Producteur, vérifié en ligne le 2026-12-06** (NON VÉRIFIÉ) : aucune date publiée lisible - API répond 200 sans champ date  
Date/millésime publié : NON VÉRIFIÉ · Cadence du producteur : non énoncée (data.gouv BRGM frequency = unknown)  
Preuve : https://www.data.gouv.fr/api/1/datasets/inventaire-des-cavites-souterraines/  
Lu sur la page : API v1 cavites HTTP 200 pour 97415 mais enregistrement sans aucun champ date, pages georisques.gouv.fr cavités HTTP 404/406, doc-api injoignable - fiche data.gouv BRGM « Inventaire des cavités souterraines » last_update 2024-11-28, frequency unknown, ressource CAVITE_LOCALISEE en erreur 400

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `temoin`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 2:bd0a0651ccfbeba3 », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `ok` ; ingestion ONE-SHOT à la main (`labuse ingest-…`), aucune relance planifiée.

**Verdict fraîcheur — LOCAL : INVÉRIFIABLE (API sans aucune date)**  
**Verdict fraîcheur — PROD : INVÉRIFIABLE**  
**Écart local ↔ prod** : last_sync : local « 2026-12-05 09:58:40.665043+04 » ≠ prod « 2026-11-07 22:23:44.803645+04 ».

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : couche `cavite` → `src/labuse/ingestion/georisques_layers.py` KIND_SOURCE (source déclarée « Géorisques — cavités souterraines »).
URL/fichier appelé : https://www.georisques.gouv.fr/api/v1/cavites. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `spatial_layers kind=cavite` | 151 | 151 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=33 |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=33) : **certaines**
- `kind:cavite` (clé : géométrie ∩ contour communal) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 1 | 1 | | Bras-Panon **0** | 0 | 0 |
  | Entre-Deux | 10 | 10 | | L'Étang-Salé | 2 | 2 |
  | Petite-Île **0** | 0 | 0 | | La Plaine-des-Palmistes | 10 | 10 |
  | Le Port **0** | 0 | 0 | | La Possession **0** | 0 | 0 |
  | Saint-André **0** | 0 | 0 | | Saint-Benoît | 6 | 6 |
  | Saint-Denis | 4 | 4 | | Saint-Joseph | 7 | 7 |
  | Saint-Leu | 5 | 5 | | Saint-Louis **0** | 0 | 0 |
  | Saint-Paul | 18 | 18 | | Saint-Pierre **0** | 0 | 0 |
  | Saint-Philippe | 9 | 9 | | Sainte-Marie **0** | 0 | 0 |
  | Sainte-Rose | 4 | 4 | | Sainte-Suzanne **0** | 0 | 0 |
  | Salazie | 1 | 1 | | Le Tampon | 10 | 10 |
  | Les Trois-Bassins | 3 | 3 | | Cilaos **0** | 0 | 0 |

**À signaler** : `kind:cavite` : 10 commune(s) à 0 — Bras-Panon, Petite-Île, Le Port, La Possession, Saint-André, Saint-Louis, Saint-Pierre, Sainte-Marie, Sainte-Suzanne, Cilaos (famille `cavite`, attendu certaines).

**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/api/served_cascade.py:175` (cavite) |
| fiche commune | NON | aucun lecteur trouvé |
| couches de la carte | NON | aucun lecteur trouvé |
| filtres | **OUI** | `src/labuse/filtres/sources.py:215` (cavite) |
| outils (menu Outils) | NON | aucun lecteur trouvé |
| exports PDF/Excel | **OUI** | `src/labuse/exports/miroir.py:255` (cavite) ; `src/labuse/flash/data.py:60` (cavite) ; `src/labuse/flash/data.py:443` (cavite) … (+1) |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | **OUI** | `src/labuse/cascade/layers/etage1.py:243` (cavite) ; `src/labuse/cascade/context.py:261` (cavite) |
| moteur de faisabilité | NON | aucun lecteur trouvé |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 1 donnée(s) déclarée(s) sur ce réservoir — `n_vigilances` (Vigilances) → robinets fiche, outil.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : couche_carte 1.

**Lue par** : 4 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « Géorisques — cavités souterraines » / « — » (prod) — millésime VIDE sur la page Sources & fraîcheur : le client ne voit aucune date (propreté).

## C. Doublons

**C1. Doublon de source** : PARTIEL — API Géorisques (fiche 4).

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `spatial_layers kind=cavite` — identiques (géométrie+subtype+name+attrs) : local **0** / prod **0** ; même géométrie+subtype (attrs différents) : local 8 / prod 8 ; commune renseignée ≠ géométrie : local **65** / prod **65** ; commune NULL : local 0 / prod 0 ; data_source_id NULL : local 0 / prod 0.

## Verdict de la fiche

**À CORRIGER**

- [propreté] millésime vide local et prod
- [propreté] kind=cavite : 65 (local) / 65 (prod) ligne(s) dont la colonne commune ne correspond pas à la géométrie — fausse les comptages par commune si cette colonne est lue ; cause vue sur échantillon (cimetières) : ingestion par bbox de commune, l'objet voisin est inséré sous la commune demandée
- [propreté] couverture : `kind:cavite` : 10 commune(s) à 0 — Bras-Panon, Petite-Île, Le Port, La Possession, Saint-André, Saint-Louis, Saint-Pierre, Sainte-Marie, Sainte-Suzanne, Cilaos (famille `cavite`, attendu certaines) — le client lit « rien à signaler » là où la donnée est absente

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
