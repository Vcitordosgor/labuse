# Fiche 46 — Classement sonore ITT (Cerema)

**Statut** `connecte` · **slug réservoir** `bruit_itt_cerema` · **catégorie** reglement · **producteur déclaré** Cerema (Cartagène) · **accès** REST/GeoJSON
URL documentation : https://cartagene.cerema.fr  
URL endpoint : https://cartagene.cerema.fr/server/rest/services/Hosted/Routes_classement_sonore_La_Reunion_V2/FeatureServer/0/query  
Nature registre : `propre` · tables déclarées : `spatial_layers` · couches (kind) : `bruit_route`

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | arrêtés déc. 2023 | arrêtés déc. 2023 |
| horizon de la donnée (`source_horizon_at`) | 2023-12-01 | 2023-12-01 |
| dernière ingestion (`last_sync_at`) | 2026-09-14 22:04:44 | 2026-09-14 22:04:44 |
| mode de remplissage / cadence prévue chez nous | one_shot / — (365 j) | one_shot / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `spatial_layers kind=bruit_route` created_at min/max = 2026-09-14 / 2026-09-14 | `spatial_layers kind=bruit_route` created_at min/max = 2026-09-14 / 2026-09-14 |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : Item Cartagène Routes classement sonore La Reunion V2 créé 2023-05-16 et modifié 2023-05-16, attribut tmjatv_an=2016  
Date/millésime publié : 2023-05-16 · Cadence du producteur : non indiquée (aucune fréquence ni date d'arrêté publiée)  
Preuve : https://cartagene.cerema.fr/portal/sharing/rest/search?q=classement_sonore_La_Reunion&f=pjson&num=10  
Lu sur la page : Portail Cartagène : Feature Service owner romain.bouzige created/modified 2023-05-16 14:46 UTC snippet Classement sonore des routes à La Reunion, FeatureServer sans editingInfo ni champ date, aucune mention des arrêtés déc. 2023 lue

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `api`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 1004 », statut `ok` ; local : dernier passage 2026-10-21 00:07, statut `ok` ; ingestion ONE-SHOT à la main (`labuse ingest-…`), aucune relance planifiée.

**Verdict fraîcheur — LOCAL : À JOUR (service Cartagène inchangé depuis 2023-05-16)**  
**Verdict fraîcheur — PROD : À JOUR**  
**Écart local ↔ prod** : aucun sur les colonnes `data_sources` comparées ni sur les comptes.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : aucune table ni couche déclarée (voir statut et note registre).
URL/fichier appelé : https://cartagene.cerema.fr/server/rest/services/Hosted/Routes_classement_sonore_La_Reunion_V2/FeatureServer/0/query. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `spatial_layers kind=bruit_route` | 1004 | 1004 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=46 |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=46) : **certaines**
- `kind:bruit_route` (clé : géométrie ∩ contour communal) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 11 | 11 | | Bras-Panon | 15 | 15 |
  | Entre-Deux | 10 | 10 | | L'Étang-Salé | 26 | 26 |
  | Petite-Île | 34 | 34 | | La Plaine-des-Palmistes | 21 | 21 |
  | Le Port | 49 | 49 | | La Possession | 37 | 37 |
  | Saint-André | 45 | 45 | | Saint-Benoît | 73 | 73 |
  | Saint-Denis | 182 | 182 | | Saint-Joseph | 48 | 48 |
  | Saint-Leu | 53 | 53 | | Saint-Louis | 65 | 65 |
  | Saint-Paul | 143 | 143 | | Saint-Pierre | 115 | 115 |
  | Saint-Philippe | 12 | 12 | | Sainte-Marie | 45 | 45 |
  | Sainte-Rose | 24 | 24 | | Sainte-Suzanne | 39 | 39 |
  | Salazie | 4 | 4 | | Le Tampon | 76 | 76 |
  | Les Trois-Bassins | 13 | 13 | | Cilaos **0** | 0 | 0 |

**À signaler** : `kind:bruit_route` : 1 commune(s) à 0 — Cilaos (famille `bruit_route`, attendu certaines).

**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/api/servitudes.py:40` (bruit_route) ; `src/labuse/api/servitudes.py:193` (bruit_route) ; `src/labuse/api/servitudes.py:276` (bruit_route) … (+1) |
| fiche commune | NON | aucun lecteur trouvé |
| couches de la carte | NON | aucun lecteur trouvé |
| filtres | **OUI** | `src/labuse/filtres/sources.py:751` (bruit_route) |
| outils (menu Outils) | NON | aucun lecteur trouvé |
| exports PDF/Excel | **OUI** | `src/labuse/flash/data.py:67` (bruit_route) ; `src/labuse/flash/data.py:444` (bruit_route) ; `src/labuse/api/pdf_premium.py:615` (bruit_route) |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | **OUI** | `src/labuse/cascade/layers/etage1.py:221` (bruit_route) |
| moteur de faisabilité | NON | aucun lecteur trouvé |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 1 donnée(s) déclarée(s) sur ce réservoir — `bruit_couche` (Classement sonore (couche)) → robinets couche.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : outil 1, filtre 1.

**Lue par** : 4 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « Classement sonore ITT (Cerema) » / « arrêtés déc. 2023 » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : NON (produit distinct de la fiche 117 CBS, même thème bruit).

**C2. Doublon de branchement** : OUI — « bruit » de la fiche parcelle : classement sonore ITT (46, bandes matérialisées) ET cartes de bruit stratégiques (117, dépassements) — deux verdicts possibles pour une même parcelle.

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `spatial_layers kind=bruit_route` — identiques (géométrie+subtype+name+attrs) : local **0** / prod **0** ; même géométrie+subtype (attrs différents) : local 0 / prod 0 ; commune renseignée ≠ géométrie : local **0** / prod **0** ; commune NULL : local 0 / prod 0 ; data_source_id NULL : local 0 / prod 0.

## Verdict de la fiche

**À CORRIGER**

- [propreté] couverture : `kind:bruit_route` : 1 commune(s) à 0 — Cilaos (famille `bruit_route`, attendu certaines) — le client lit « rien à signaler » là où la donnée est absente

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
