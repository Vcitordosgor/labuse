# Fiche 25 — INPN / patrinat — espaces protégés

**Statut** `connecte` · **slug réservoir** `inpn_espaces_proteges` · **catégorie** environnement · **producteur déclaré** INPN/MNHN (espaces protégés) · ENS dép. non public · **accès** WFS
URL documentation : https://inpn.mnhn.fr/  
URL endpoint : https://data.geopf.fr/wfs/ows  
Nature registre : `propre` · tables déclarées : `spatial_layers` · couches (kind) : `ens`

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | INPN/Patrinat — dates par espace ; Saint-Paul | PatriNat, 8 couches WFS 974 au 26/11/2026 |
| horizon de la donnée (`source_horizon_at`) | 2026-12-31 | — |
| dernière ingestion (`last_sync_at`) | 2026-12-05 11:30:10 | 2026-11-26 22:30:55 |
| mode de remplissage / cadence prévue chez nous | one_shot / — (365 j) | one_shot / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `spatial_layers kind=ens` created_at min/max = 2026-09-14 / 2026-12-05 | `spatial_layers kind=ens` created_at min/max = 2026-09-14 / 2026-10-27 |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : Jeu data.gouv INPN espaces protégés : last_update 2026-12-06T04:53, ressource la plus récente RNR Métropole 2026-12-06, lot précédent 2026-10-08  
Date/millésime publié : 2026-12-06 · Cadence du producteur : semestrielle (frequency = semiannual)  
Preuve : https://www.data.gouv.fr/api/1/datasets/inpn-donnees-du-programme-espaces-proteges/  
Lu sur la page : MNHN, frequency semiannual, last_modified 2025-08-28, last_update 2026-12-06T04:53:11, description avertit « certains des sites du MNHN sont inaccessibles pour une durée indéterminée » - inpn.mnhn.fr HTTP 403 (téléchargement et page programme), dates des couches Réunion non lues (liste tronquée), WFS geopf non interrogé

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `temoin`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 2:1e18b2f3e9045064 », statut `ok` ; local : dernier passage —, statut `—` ; ingestion ONE-SHOT à la main (`labuse ingest-…`), aucune relance planifiée.

**Verdict fraîcheur — LOCAL : INVÉRIFIABLE — « dates par espace ; Saint-Paul », pas de version globale**  
**Verdict fraîcheur — PROD : À JOUR (8 couches WFS du 26/11/2026 ; jeu semestriel)**  
**Écart local ↔ prod** : millésime : local « INPN/Patrinat — dates par espace ; Saint-Paul » ≠ prod « PatriNat, 8 couches WFS 974 au 26/11/2026 »; horizon : local « 2026-12-31 » ≠ prod « — »; last_sync : local « 2026-12-05 11:30:10.950424+04 » ≠ prod « 2026-11-26 22:30:55.634669+04 ».

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : aucune table ni couche déclarée (voir statut et note registre).
URL/fichier appelé : https://data.geopf.fr/wfs/ows. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `spatial_layers kind=ens` | 411 | 411 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=113,25 |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=25) : **certaines**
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

**À signaler** : `kind:ens` : 2 commune(s) à 0 — Le Port, Sainte-Marie (famille `ens`, attendu certaines).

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
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : outil 2.

**Lue par** : 6 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « INPN / patrinat — espaces protégés » / « PatriNat, 8 couches WFS 974 au 26/11/2026 » (prod) — le millésime LOCAL dit « Saint-Paul » alors que la couche couvre l'île (comptes par commune ci-dessus) — étiquette fausse en local ; prod correcte.

## C. Doublons

**C1. Doublon de source** : PARTIEL — fiche 113 (compléments DEAL : RN 152, ENS 178) et fiche 7 (Parc national, aussi dans les espaces protégés INPN) recouvrent des périmètres déjà présents ici ; fiche 139 (ENS Département, chantier) vise la même donnée ENS.

**C2. Doublon de branchement** : OUI — réserves naturelles et ENS lus à la fois via kind `ens` (25) et via 113 : un même périmètre peut être compté deux fois dans « espaces protégés » de la fiche parcelle.

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `spatial_layers kind=ens` — identiques (géométrie+subtype+name+attrs) : local **34** / prod **39** ; même géométrie+subtype (attrs différents) : local 38 / prod 39 ; commune renseignée ≠ géométrie : local **17** / prod **17** ; commune NULL : local 338 / prod 338 ; data_source_id NULL : local 0 / prod 0.

## Verdict de la fiche

**À CORRIGER**

- [propreté] local : « Saint-Paul » dans le millésime
- [propreté] kind=ens : 34 ligne(s) strictement identique(s) en local / 39 en prod — effet client : aucun compteur client sommant ces lignes sans DISTINCT identifié — à confirmer (NON VÉRIFIÉ)
- [propreté] kind=ens : 17 (local) / 17 (prod) ligne(s) dont la colonne commune ne correspond pas à la géométrie — fausse les comptages par commune si cette colonne est lue ; cause vue sur échantillon (cimetières) : ingestion par bbox de commune, l'objet voisin est inséré sous la commune demandée
- [propreté] couverture : `kind:ens` : 2 commune(s) à 0 — Le Port, Sainte-Marie (famille `ens`, attendu certaines) — le client lit « rien à signaler » là où la donnée est absente

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
