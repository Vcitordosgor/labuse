# Fiche 117 — DEAL — cartes de bruit stratégiques (CBS)

**Statut** `connecte` · **slug réservoir** `deal_bruit_cartes` · **catégorie** risques · **producteur déclaré** DEAL Réunion (directive 2002/49/CE, échéance 4) · **accès** WFS/GML
URL documentation : https://www.reunion.developpement-durable.gouv.fr/8-consultation-des-donnees-a62.html  
URL endpoint : http://ws.carmen.developpement-durable.gouv.fr/WFS/29/Cartes_bruit_strategiques  
Nature registre : `propre` · tables déclarées : `spatial_layers` · couches (kind) : `bruit_carte`

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | CBS 2022 — 6 zones de dépassement Lden/Ln (RN/RD/VC) | 2022 — CBS 4e échéance, arrêté du 28 mars 2023 |
| horizon de la donnée (`source_horizon_at`) | 2022-01-01 | 2022-01-01 |
| dernière ingestion (`last_sync_at`) | — | 2026-11-26 22:33:31 |
| mode de remplissage / cadence prévue chez nous | job_sur_clic / — (365 j) | job_sur_clic / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `spatial_layers kind=bruit_carte` created_at min/max = 2026-09-14 / 2026-09-14 | `spatial_layers kind=bruit_carte` created_at min/max = 2026-11-26 / 2026-11-26 |

**Producteur, vérifié en ligne le 2026-12-06** (NON VÉRIFIÉ) : NON VÉRIFIÉ  
Date/millésime publié : NON VÉRIFIÉ · Cadence du producteur : NON VÉRIFIÉ  
Preuve : http://ws.carmen.developpement-durable.gouv.fr/WFS/29/Cartes_bruit_strategiques?SERVICE=WFS&REQUEST=GetCapabilities (connexion refusée) + https://www.reunion.developpement-durable.gouv.fr/8-consultation-des-donnees-a62.html (HTTP 403)  
Lu sur la page : Endpoint Carmen : connect ECONNREFUSED 217.108.210.58:443 , pages DEAL (consultation des données, bruit des transports routiers, accueil) : HTTP 403 , recherches API data.gouv « carte de bruit stratégique Réunion 974 », « bruit Réunion », « Cartes_bruit_strategiques carmen » : total 0 , le seul résultat web (rapport Cerema PlaMADE 974 validé 02/05/2022, PDF) n'a pas été ouvert

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `page`, actif=t) — prod : dernier passage 2026-12-06 07:00, vu « 2022 », statut `ok` ; local : dernier passage 2026-09-24 00:17, statut `nouvelle_version` ; injection « sur clic » (classe B : geste admin à la demande), aucune relance planifiée.

**Verdict fraîcheur — LOCAL : INVÉRIFIABLE (Carmen ECONNREFUSED, DEAL 403 ; 4e échéance 2022 = dernière connue)**  
**Verdict fraîcheur — PROD : INVÉRIFIABLE**  
**Écart local ↔ prod** : millésime : local « CBS 2022 — 6 zones de dépassement Lden/Ln (RN/RD/VC) » ≠ prod « 2022 — CBS 4e échéance, arrêté du 28 mars 2023 »; last_sync : local « — » ≠ prod « 2026-11-26 22:33:31.937404+04 »; kind `bruit_carte` : 6 lignes local / 1068 prod.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : aucune table ni couche déclarée (voir statut et note registre).
URL/fichier appelé : http://ws.carmen.developpement-durable.gouv.fr/WFS/29/Cartes_bruit_strategiques. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `spatial_layers kind=bruit_carte` | 6 | 1068 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=117 |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=117) : **certaines**
- `kind:bruit_carte` (clé : géométrie ∩ contour communal) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons | 3 | 4 | | Bras-Panon | 2 | 29 |
  | Entre-Deux **0** | 0 | 2 | | L'Étang-Salé | 4 | 44 |
  | Petite-Île | 2 | 18 | | La Plaine-des-Palmistes | 1 | 26 |
  | Le Port | 4 | 43 | | La Possession | 6 | 44 |
  | Saint-André | 4 | 39 | | Saint-Benoît | 2 | 78 |
  | Saint-Denis | 6 | 114 | | Saint-Joseph | 2 | 30 |
  | Saint-Leu | 5 | 81 | | Saint-Louis | 2 | 45 |
  | Saint-Paul | 6 | 221 | | Saint-Pierre | 6 | 151 |
  | Saint-Philippe **0** | 0 | 0 | | Sainte-Marie | 4 | 37 |
  | Sainte-Rose **0** | 0 | 0 | | Sainte-Suzanne | 3 | 47 |
  | Salazie **0** | 0 | 0 | | Le Tampon | 6 | 59 |
  | Les Trois-Bassins | 2 | 32 | | Cilaos **0** | 0 | 0 |

**À signaler** : `kind:bruit_carte` : 5 commune(s) à 0 — Entre-Deux, Saint-Philippe, Sainte-Rose, Salazie, Cilaos (famille `bruit_carte`, attendu certaines).

**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/api/served_cascade.py:178` (bruit_carte) |
| fiche commune | NON | aucun lecteur trouvé |
| couches de la carte | NON | aucun lecteur trouvé |
| filtres | **OUI** | `src/labuse/filtres/sources.py:774` (bruit_carte) |
| outils (menu Outils) | NON | aucun lecteur trouvé |
| exports PDF/Excel | NON | aucun lecteur trouvé |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | **OUI** | `src/labuse/cascade/layers/fiche_couches2.py:100` (bruit_carte) |
| moteur de faisabilité | NON | aucun lecteur trouvé |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 1 donnée(s) déclarée(s) sur ce réservoir — `bruit_carte_couche` (Cartes de bruit — dépassements (couche)) → robinets couche.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : filtre 1, couche_carte 2.

**Lue par** : 3 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « DEAL — cartes de bruit stratégiques (CBS) » / « 2022 — CBS 4e échéance, arrêté du 28 mars 2023 » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : NON (produit distinct de 46, même thème).

**C2. Doublon de branchement** : OUI — voir 46.

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `spatial_layers kind=bruit_carte` — identiques (géométrie+subtype+name+attrs) : local **0** / prod **0** ; même géométrie+subtype (attrs différents) : local 0 / prod 0 ; commune renseignée ≠ géométrie : local **0** / prod **0** ; commune NULL : local 6 / prod 1068 ; data_source_id NULL : local 0 / prod 0.

## Verdict de la fiche

**À CORRIGER**

- [propreté] couverture : `kind:bruit_carte` : 5 commune(s) à 0 — Entre-Deux, Saint-Philippe, Sainte-Rose, Salazie, Cilaos (famille `bruit_carte`, attendu certaines) — le client lit « rien à signaler » là où la donnée est absente

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
