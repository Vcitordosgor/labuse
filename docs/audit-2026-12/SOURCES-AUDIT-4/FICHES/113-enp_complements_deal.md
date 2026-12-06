# Fiche 113 — Espaces protégés complémentaires — Ramsar, sites classés/inscrits (DEAL Carmen)

**Statut** `connecte` · **slug réservoir** `enp_complements_deal` · **catégorie** environnement · **producteur déclaré** DEAL Réunion (Lizmap — deal974.lizmap.com) · **accès** WFS/GeoJSON
URL documentation : https://www.reunion.developpement-durable.gouv.fr/informations-geographiques-r104.html  
URL endpoint : https://deal974.lizmap.com/cartes/index.php/lizmap/service?repository=00cartogenerale&project=deal_reunion  
Note registre (`registre/tables.py`) : complète le kind ens de l'INPN (subtypes ramsar/site_classe/site_inscrit/reserve_naturelle — purge par subtype)
Nature registre : `propre` · tables déclarées : `spatial_layers` · couches (kind) : `ens`

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | Ramsar 1 · sites 7 · RN 152 · ENS Dépt 178 (13/09/2026) | Ramsar 1 · sites 7 · RN 152 · ENS Dépt 178 (13/09/2026) |
| horizon de la donnée (`source_horizon_at`) | 2026-12-31 | 2026-12-31 |
| dernière ingestion (`last_sync_at`) | — | — |
| mode de remplissage / cadence prévue chez nous | job_sur_clic / — (365 j) | job_sur_clic / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `spatial_layers kind=ens` created_at min/max = 2026-09-14 / 2026-12-05 | `spatial_layers kind=ens` created_at min/max = 2026-09-14 / 2026-10-27 |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : service Lizmap DEAL : couches ramsar (site désigné 15 juillet 2019), Sites_Classes_-_Inscrits (loi 2 mai 1930), Reserve_naturelle_Etang_de_Saint-Paul (décret 2 janvier 2008), Reserve_Naturelle_Marine_Regionale__RNMR, Espace_Naturel_Sensible , aucun compte ni date de mise à jour publiés  
Date/millésime publié : NON VÉRIFIÉ (aucune date de màj dans le GetCapabilities) · Cadence du producteur : NON VÉRIFIÉ (GetCapabilities sans date, page DEAL 403)  
Preuve : https://deal974.lizmap.com/cartes/index.php/lizmap/service?repository=00cartogenerale&project=deal_reunion&SERVICE=WMS&REQUEST=GetCapabilities  
Lu sur la page : GetCapabilities : « RAMSAR (convention zones humides) » périmètre du site Ramsar de l'Etang de Saint-Paul désigné le 15 juillet 2019, « Sites Classés - Inscrits » délimitation des sites protégés loi du 2 mai 1930, RNNSEP décret du 2 janvier 2008, « Espace Naturel Sensible » espaces acquis ou gérés par le Conseil Général , les comptes locaux (1/7/152/178) ne sont pas vérifiables sur la page , page doc DEAL HTTP 403

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `entete`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 52-8ab5b0e699b930d5b6ac4158dde30eb11b298a58 », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `ok` ; injection « sur clic » (classe B : geste admin à la demande), aucune relance planifiée.

**Verdict fraîcheur — LOCAL : INVÉRIFIABLE (GetCapabilities sans date ; comptes du 13/09/2026)**  
**Verdict fraîcheur — PROD : INVÉRIFIABLE**  
**Écart local ↔ prod** : aucun sur les colonnes `data_sources` comparées ni sur les comptes.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : aucune table ni couche déclarée (voir statut et note registre).
URL/fichier appelé : https://deal974.lizmap.com/cartes/index.php/lizmap/service?repository=00cartogenerale&project=deal_reunion. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `spatial_layers kind=ens` | 411 | 411 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=113,25 |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=113) : **non déclarée au registre labuse.couverture**
- `kind:ens` (clé : géométrie ∩ contour communal) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 10 | 10 | | Bras-Panon | 15 | 15 |
  | Entre-Deux | 30 | 30 | | L'Étang-Salé | 17 | 17 |
  | Petite-Île | 6 | 6 | | La Plaine-des-Palmistes | 14 | 14 |
  | Le Port **0** | 0 | 0 | | La Possession | 10 | 10 |
  | Saint-André | 8 | 8 | | Saint-Benoît | 40 | 40 |
  | Saint-Denis | 9 | 9 | | Saint-Joseph | 17 | 17 |
  | Saint-Leu | 56 | 56 | | Saint-Louis | 13 | 13 |
  | Saint-Paul | 82 | 82 | | Saint-Pierre | 12 | 12 |
  | Saint-Philippe | 10 | 10 | | Sainte-Marie **0** | 0 | 0 |
  | Sainte-Rose | 31 | 31 | | Sainte-Suzanne *faible* | 1 | 1 |
  | Salazie | 23 | 23 | | Le Tampon | 24 | 24 |
  | Les Trois-Bassins | 16 | 16 | | Cilaos | 37 | 37 |
  Communes à 0 (2) : Le Port, Sainte-Marie — aucune attente par commune déclarée pour cette couche dans FAMILLES : pour information, pas un défaut retenu.


**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/api/resume.py:49` (ens) ; `src/labuse/api/servitudes.py:53` (ens) ; `src/labuse/api/servitudes.py:310` (ens) … (+3) |
| fiche commune | NON | aucun lecteur trouvé |
| couches de la carte | **OUI** | `src/labuse/api/couches_tuyau.py:58` (ens) |
| filtres | **OUI** | `src/labuse/filtres/sources.py:657` (ens) ; `src/labuse/filtres/sources.py:666` (ens) ; `src/labuse/filtres/sources.py:668` (ens) |
| outils (menu Outils) | NON | aucun lecteur trouvé |
| exports PDF/Excel | **OUI** | `src/labuse/flash/data.py:70` (ens) ; `src/labuse/flash/data.py:489` (ens) ; `src/labuse/api/export_commun.py:126` (ens) … (+1) |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | **OUI** | `src/labuse/cascade/layers/phase1.py:1014` (ens) |
| moteur de faisabilité | **OUI** | `src/labuse/faisabilite/db.py:1290` (ens) ; `src/labuse/faisabilite/db.py:1299` (ens) |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 1 donnée(s) déclarée(s) sur ce réservoir — `enp_couche` (Espaces naturels protégés (couche)) → robinets couche.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : outil 1, filtre 1, couche_carte 1.

**Lue par** : 6 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « Espaces protégés complémentaires — Ramsar, sites classés/inscrits (DEAL Carmen) » / « Ramsar 1 · sites 7 · RN 152 · ENS Dépt 178 (13/09/2026) » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : PARTIEL — recouvre 25 (RN, ENS) ; voir aussi 139.

**C2. Doublon de branchement** : OUI — voir 25.

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `spatial_layers kind=ens` — identiques (géométrie+subtype+name+attrs) : local **34** / prod **39** ; même géométrie+subtype (attrs différents) : local 38 / prod 39 ; commune renseignée ≠ géométrie : local **17** / prod **17** ; commune NULL : local 338 / prod 338 ; data_source_id NULL : local 0 / prod 0.

## Verdict de la fiche

**À CORRIGER**

- [propreté] kind=ens : 34 ligne(s) strictement identique(s) en local / 39 en prod — effet client : aucun compteur client sommant ces lignes sans DISTINCT identifié — à confirmer (NON VÉRIFIÉ)
- [propreté] kind=ens : 17 (local) / 17 (prod) ligne(s) dont la colonne commune ne correspond pas à la géométrie — fausse les comptages par commune si cette colonne est lue ; cause vue sur échantillon (cimetières) : ingestion par bbox de commune, l'objet voisin est inséré sous la commune demandée

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
