# Fiche 112 — Zones humides — inventaires DEAL (Carmen)

**Statut** `connecte` · **slug réservoir** `deal_zones_humides` · **catégorie** environnement · **producteur déclaré** DEAL Réunion (Lizmap — deal974.lizmap.com) · **accès** WFS/GeoJSON
URL documentation : https://www.reunion.developpement-durable.gouv.fr/les-cartographies-d-habitats-a320.html  
URL endpoint : https://deal974.lizmap.com/cartes/index.php/lizmap/service?repository=00cartogenerale&project=deal_reunion  
Nature registre : `propre` · tables déclarées : `spatial_layers` · couches (kind) : `zone_humide`

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | inventaires 2003/2009/2011/2019 par secteurs (partiels) | inventaires 2003/2009/2011/2019 par secteurs (partiels) |
| horizon de la donnée (`source_horizon_at`) | 2019-01-01 | 2019-01-01 |
| dernière ingestion (`last_sync_at`) | — | — |
| mode de remplissage / cadence prévue chez nous | job_sur_clic / — (365 j) | job_sur_clic / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `spatial_layers kind=zone_humide` created_at min/max = 2026-10-27 / 2026-10-27 | `spatial_layers kind=zone_humide` created_at min/max = 2026-10-27 / 2026-10-27 |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : service Lizmap DEAL : couches Zones_humides_2003, Zones_humides_2009 (+ espace de fonctionnalité), Zones_Humides_2011, Zones_humides_basse_altitude__2019 et « Milieux humides et zones humides probables (carte prédictive) » sans année  
Date/millésime publié : 2019 (dernier inventaire daté dans les titres de couches) · Cadence du producteur : irrégulière (millésimes 2003, 2009, 2011, 2019 servis côte à côte)  
Preuve : https://deal974.lizmap.com/cartes/index.php/lizmap/service?repository=00cartogenerale&project=deal_reunion&SERVICE=WMS&REQUEST=GetCapabilities  
Lu sur la page : Groupe « Milieux humides » : « Zones humides 2009 » = inventaire issu de deux inventaires réalisés en 2003 et 2009, « Zones humides 2011 », « Zones humides basse altitude (2019) », carte prédictive non datée — cohérent avec le local , page doc DEAL HTTP 403 , aucune date de mise à jour de couche publiée

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `entete`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 52-8ab5b0e699b930d5b6ac4158dde30eb11b298a58 », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `ok` ; injection « sur clic » (classe B : geste admin à la demande), aucune relance planifiée.

**Verdict fraîcheur — LOCAL : À JOUR (inventaires 2003/2009/2011/2019, aucun plus récent au service)**  
**Verdict fraîcheur — PROD : À JOUR**  
**Écart local ↔ prod** : aucun sur les colonnes `data_sources` comparées ni sur les comptes.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : aucune table ni couche déclarée (voir statut et note registre).
URL/fichier appelé : https://deal974.lizmap.com/cartes/index.php/lizmap/service?repository=00cartogenerale&project=deal_reunion. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `spatial_layers kind=zone_humide` | 3122 | 3122 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=112 |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=112) : **certaines**
- `kind:zone_humide` (clé : géométrie ∩ contour communal) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons **0** | 0 | 0 | | Bras-Panon | 178 | 178 |
  | Entre-Deux | 34 | 34 | | L'Étang-Salé | 63 | 63 |
  | Petite-Île *faible* | 2 | 2 | | La Plaine-des-Palmistes | 187 | 187 |
  | Le Port | 8 | 8 | | La Possession | 22 | 22 |
  | Saint-André | 268 | 268 | | Saint-Benoît | 296 | 296 |
  | Saint-Denis | 186 | 186 | | Saint-Joseph | 48 | 48 |
  | Saint-Leu *faible* | 16 | 16 | | Saint-Louis | 379 | 379 |
  | Saint-Paul | 676 | 676 | | Saint-Pierre | 134 | 134 |
  | Saint-Philippe | 277 | 277 | | Sainte-Marie *faible* | 4 | 4 |
  | Sainte-Rose | 220 | 220 | | Sainte-Suzanne | 39 | 39 |
  | Salazie | 25 | 25 | | Le Tampon | 162 | 162 |
  | Les Trois-Bassins | 18 | 18 | | Cilaos | 23 | 23 |

**À signaler** : `kind:zone_humide` : 1 commune(s) à 0 — Les Avirons (famille `zone_humide`, attendu certaines).

**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/api/servitudes.py:52` (zone_humide) ; `src/labuse/api/servitudes.py:307` (zone_humide) ; `src/labuse/api/servitudes.py:899` (zone_humide) |
| fiche commune | NON | aucun lecteur trouvé |
| couches de la carte | NON | aucun lecteur trouvé |
| filtres | **OUI** | `src/labuse/filtres/sources.py:643` (zone_humide) |
| outils (menu Outils) | NON | aucun lecteur trouvé |
| exports PDF/Excel | **OUI** | `src/labuse/exports/builder.py:394` (zone_humide) |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | **OUI** | `src/labuse/cascade/layers/phase1.py:884` (zone_humide) ; `src/labuse/cascade/layers/phase1.py:891` (zone_humide) |
| moteur de faisabilité | **OUI** | `src/labuse/implantation/terrain.py:592` (zone_humide) |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 1 donnée(s) déclarée(s) sur ce réservoir — `zone_humide_couche` (Zones humides (couche)) → robinets couche.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : outil 1, filtre 1, couche_carte 1.

**Lue par** : 5 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « Zones humides — inventaires DEAL (Carmen) » / « inventaires 2003/2009/2011/2019 par secteurs (partiels) » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : aucune autre ligne `data_sources` avec le même producteur, la même URL ou le même jeu (vérifié sur les 130 lignes : URL endpoint/documentation, `alias_de`, nom du jeu).

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `spatial_layers kind=zone_humide` — identiques (géométrie+subtype+name+attrs) : local **3** / prod **3** ; même géométrie+subtype (attrs différents) : local 196 / prod 196 ; commune renseignée ≠ géométrie : local **0** / prod **0** ; commune NULL : local 3122 / prod 3122 ; data_source_id NULL : local 0 / prod 0.

## Verdict de la fiche

**À CORRIGER**

- [propreté] kind=zone_humide : 3 ligne(s) strictement identique(s) en local / 3 en prod — effet client : aucun compteur client sommant ces lignes sans DISTINCT identifié — à confirmer (NON VÉRIFIÉ)
- [propreté] couverture : `kind:zone_humide` : 1 commune(s) à 0 — Les Avirons (famille `zone_humide`, attendu certaines) — le client lit « rien à signaler » là où la donnée est absente

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
