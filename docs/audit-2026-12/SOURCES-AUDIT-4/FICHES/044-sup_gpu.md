# Fiche 44 — SUP — assiettes GPU (API Carto)

**Statut** `connecte` · **slug réservoir** `sup_gpu` · **catégorie** reglement · **producteur déclaré** IGN (Géoportail de l'urbanisme) · **accès** REST
URL documentation : https://apicarto.ign.fr/api/doc/gpu  
URL endpoint : https://apicarto.ign.fr/api/gpu/assiette-sup-s  
Nature registre : `propre` · tables déclarées : `spatial_layers` · couches (kind) : `sup`

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | Publications GPU 974 : 17/11/2017–01/09/2026 (actes variables) | — |
| horizon de la donnée (`source_horizon_at`) | — | — |
| dernière ingestion (`last_sync_at`) | 2026-12-05 09:59:28 | 2026-11-16 01:09:07 |
| mode de remplissage / cadence prévue chez nous | cron_mensuel / — (35 j) | cron_mensuel / — (35 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `spatial_layers kind=sup` created_at min/max = 2026-09-14 / 2026-12-05 | `spatial_layers kind=sup` created_at min/max = 2026-11-16 / 2026-11-16 |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : GPU : 88963 actes de SUP en base, dernière publication affichée le 05/12/2026 (PLU Kembs 09h45)  
Date/millésime publié : 2026-12-05 · Cadence du producteur : continue (publications quotidiennes par les autorités compétentes)  
Preuve : https://www.geoportail-urbanisme.gouv.fr/  
Lu sur la page : Accueil GPU : La base du service contient actuellement 12820 documents d'urbanisme, 49 PSMV, 88963 actes de SUP, 323 SCOT, dernières publications 05/12/2026 et 04/12/2026, apicarto assiette-sup-s répond (GeoJSON) mais sans métadonnée de date lue et doc /api/doc/gpu sans date

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `temoin`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 20:cd320ef17c9a4f44 », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `nouvelle_version` ; déclaré `cron_mensuel` MAIS aucun job du registre ne le porte.
mode `cron_mensuel` DÉCLARÉ mais aucun job du registre `jobs.py` ne porte les SUP : la relance est manuelle.

**Verdict fraîcheur — LOCAL : INVÉRIFIABLE (flux GPU continu, pas de millésime producteur ; sync 05/12/2026)**  
**Verdict fraîcheur — PROD : INVÉRIFIABLE (sync 16/11/2026) — millésime VIDE**  
**Écart local ↔ prod** : millésime : local « Publications GPU 974 : 17/11/2017–01/09/2026 (actes variable » ≠ prod « — »; last_sync : local « 2026-12-05 09:59:28.731893+04 » ≠ prod « 2026-11-16 01:09:07.336454+04 »; kind `sup` : 418 lignes local / 417 prod.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : aucune table ni couche déclarée (voir statut et note registre).
URL/fichier appelé : https://apicarto.ign.fr/api/gpu/assiette-sup-s. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `spatial_layers kind=sup` | 418 | 417 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=44 |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=44) : **ile**
- `kind:sup` (clé : géométrie ∩ contour communal) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 70 | 70 | | Bras-Panon | 78 | 78 |
  | Entre-Deux | 73 | 73 | | L'Étang-Salé | 57 | 57 |
  | Petite-Île | 59 | 59 | | La Plaine-des-Palmistes | 54 | 54 |
  | Le Port | 20 | 20 | | La Possession | 82 | 82 |
  | Saint-André | 68 | 68 | | Saint-Benoît | 100 | 100 |
  | Saint-Denis | 55 | 55 | | Saint-Joseph | 69 | 69 |
  | Saint-Leu | 76 | 76 | | Saint-Louis | 86 | 86 |
  | Saint-Paul | 92 | 91 | | Saint-Pierre | 93 | 93 |
  | Saint-Philippe | 42 | 42 | | Sainte-Marie | 69 | 69 |
  | Sainte-Rose | 65 | 65 | | Sainte-Suzanne | 70 | 70 |
  | Salazie | 91 | 91 | | Le Tampon | 100 | 100 |
  | Les Trois-Bassins | 69 | 69 | | Cilaos | 86 | 86 |


**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/api/servitudes.py:38` (sup) ; `src/labuse/api/servitudes.py:268` (sup) ; `src/labuse/api/servitudes.py:684` (sup) … (+11) |
| fiche commune | NON | aucun lecteur trouvé |
| couches de la carte | **OUI** | `src/labuse/couche_intersection.py:36` (sup) ; `src/labuse/couche_intersection.py:39` (sup) ; `src/labuse/api/couches_tuyau.py:218` (sup) … (+3) |
| filtres | **OUI** | `src/labuse/filtres/sources.py:604` (sup) ; `src/labuse/filtres/sources.py:618` (sup) |
| outils (menu Outils) | **OUI** (1 outil(s)) | Gabarit réglementaire — `src/labuse/gabarit/builder.py:785` |
| exports PDF/Excel | **OUI** | `src/labuse/exports/etude_faisabilite.py:874` (sup) ; `src/labuse/exports/robinet_fiche.py:280` (sup) ; `src/labuse/api/pre_dossier.py:1061` (sup) … (+2) |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | **OUI** | `src/labuse/cascade/layers/etage1.py:153` (sup) |
| moteur de faisabilité | **OUI** | `src/labuse/implantation/terrain.py:23` (sup) ; `src/labuse/implantation/controles.py:1577` (sup) ; `src/labuse/implantation/controles.py:1586` (sup) |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 2 donnée(s) déclarée(s) sur ce réservoir — `sup_couche` (Servitudes d'utilité publique (couche)) → robinets couche ; `dispositifs_parcelle` (Dispositifs et périmètres (parcelle)) → robinets fiche.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : fiche_parcelle 1, outil 1, filtre 1, couche_carte 1.

**Lue par** : 7 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « SUP — assiettes GPU (API Carto) » / « — » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : PARTIEL — même flux GPU que 3 (voir fiche 3).

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `spatial_layers kind=sup` — identiques (géométrie+subtype+name+attrs) : local **289** / prod **288** ; même géométrie+subtype (attrs différents) : local 295 / prod 294 ; commune renseignée ≠ géométrie : local **124** / prod **124** ; commune NULL : local 0 / prod 0 ; data_source_id NULL : local 0 / prod 0.

## Verdict de la fiche

**À CORRIGER**

- [propreté] mode_remplissage cron_mensuel sans job (mécanisme déclaré inexistant) ; millésime vide en prod
- [propreté] kind=sup : 289 ligne(s) strictement identique(s) en local / 288 en prod — effet client : aucun compteur client sommant ces lignes sans DISTINCT identifié — à confirmer (NON VÉRIFIÉ)
- [propreté] kind=sup : 124 (local) / 124 (prod) ligne(s) dont la colonne commune ne correspond pas à la géométrie — fausse les comptages par commune si cette colonne est lue ; cause vue sur échantillon (cimetières) : ingestion par bbox de commune, l'objet voisin est inséré sous la commune demandée

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
