# Fiche 40 — NPNRU (DEAL Réunion / ANCT)

**Statut** `connecte` · **slug réservoir** `npnru` · **catégorie** logement · **producteur déclaré** DEAL Réunion (WFS Carmen) · ANCT (liste) · **accès** wfs
URL documentation : https://www.data.gouv.fr/datasets/le-nouveau-programe-national-de-renouvellement-urbain  
URL endpoint : http://ws.carmen.developpement-durable.gouv.fr/WFS/29/DEAL_REUNION_2020?typename=NPNRU  
Nature registre : `propre` · tables déclarées : `anru_quartiers`, `spatial_layers` · couches (kind) : `anru`

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | — | — |
| horizon de la donnée (`source_horizon_at`) | — | — |
| dernière ingestion (`last_sync_at`) | 2026-07-08 01:36:06 | 2026-07-08 01:36:06 |
| mode de remplissage / cadence prévue chez nous | one_shot / — (365 j) | one_shot / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `anru_quartiers.importe_le` max = 2026-07-08 01:32:27.535572+04<br>`spatial_layers kind=anru` created_at min/max = 2026-07-08 / 2026-07-08 | `anru_quartiers.importe_le` max = 2026-07-08 01:32:27.535572+04<br>`spatial_layers kind=anru` created_at min/max = 2026-07-08 / 2026-07-08 |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : Liste ANCT NPNRU communes COG 2022 (ressource 2022-11-16), dataset last_modified 2022-11-25  
Date/millésime publié : 2022-11-25 · Cadence du producteur : ponctuelle (frequency=punctual)  
Preuve : https://www.data.gouv.fr/api/1/datasets/le-nouveau-programe-national-de-renouvellement-urbain/  
Lu sur la page : data.gouv ANCT : 3 ressources (liste communes 2022-11-16, suivi zonage 2022-11-16, métadonnées 2022-11-25), aucune version plus récente, WFS Carmen ws.carmen.developpement-durable.gouv.fr injoignable (connexion refusée sur 443, http non testable par l'outil) et carmen.developpement-durable.gouv.fr aussi refusé

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `rappel`, actif=t) — prod : dernier passage —, vu « — », statut `—` ; local : dernier passage —, statut `—` ; rappel manuel tous les 365 j ; la sentinelle « rappel » ne sonde rien : elle rappelle un geste manuel à échéance ; ingestion ONE-SHOT à la main (`labuse ingest-…`), aucune relance planifiée.
→ **AUCUN MÉCANISME automatique** : ni job d'ingestion, ni sonde amont (au mieux un rappel).

**Verdict fraîcheur — LOCAL : À JOUR (liste ANCT 2022, aucune version plus récente)**  
**Verdict fraîcheur — PROD : À JOUR**  
**Écart local ↔ prod** : aucun sur les colonnes `data_sources` comparées ni sur les comptes.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : `anru_quartiers` écrite par `scripts/ingest_npnru.py:86` (INSERT INTO).
URL/fichier appelé : http://ws.carmen.developpement-durable.gouv.fr/WFS/29/DEAL_REUNION_2020?typename=NPNRU. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `anru_quartiers` | 8 | 8 | maille commune (`insee`), pas de rattachement parcelle |
| `spatial_layers kind=anru` | 8 | 8 | geom / geom_2975 (intersection parcelle à la lecture) ; data_source_id=40 |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=40) : **non déclarée au registre labuse.couverture**
- `anru_quartiers` (clé : commune) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons **0** | 0 | 0 | | Bras-Panon **0** | 0 | 0 |
  | Entre-Deux **0** | 0 | 0 | | L'Étang-Salé **0** | 0 | 0 |
  | Petite-Île **0** | 0 | 0 | | La Plaine-des-Palmistes **0** | 0 | 0 |
  | Le Port | 1 | 1 | | La Possession **0** | 0 | 0 |
  | Saint-André | 1 | 1 | | Saint-Benoît | 1 | 1 |
  | Saint-Denis | 3 | 3 | | Saint-Joseph **0** | 0 | 0 |
  | Saint-Leu **0** | 0 | 0 | | Saint-Louis | 1 | 1 |
  | Saint-Paul **0** | 0 | 0 | | Saint-Pierre | 1 | 1 |
  | Saint-Philippe **0** | 0 | 0 | | Sainte-Marie **0** | 0 | 0 |
  | Sainte-Rose **0** | 0 | 0 | | Sainte-Suzanne **0** | 0 | 0 |
  | Salazie **0** | 0 | 0 | | Le Tampon **0** | 0 | 0 |
  | Les Trois-Bassins **0** | 0 | 0 | | Cilaos **0** | 0 | 0 |
  Communes à 0 (18) : Les Avirons, Bras-Panon, Entre-Deux, L'Étang-Salé, Petite-Île, La Plaine-des-Palmistes, La Possession, Saint-Joseph, Saint-Leu, Saint-Paul, Saint-Philippe, Sainte-Marie, Sainte-Rose, Sainte-Suzanne, Salazie, Le Tampon, Les Trois-Bassins, Cilaos — aucune attente par commune déclarée pour cette couche dans FAMILLES : pour information, pas un défaut retenu.

- `kind:anru` (clé : géométrie ∩ contour communal) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons **0** | 0 | 0 | | Bras-Panon **0** | 0 | 0 |
  | Entre-Deux **0** | 0 | 0 | | L'Étang-Salé **0** | 0 | 0 |
  | Petite-Île **0** | 0 | 0 | | La Plaine-des-Palmistes **0** | 0 | 0 |
  | Le Port | 1 | 1 | | La Possession **0** | 0 | 0 |
  | Saint-André | 1 | 1 | | Saint-Benoît | 1 | 1 |
  | Saint-Denis | 3 | 3 | | Saint-Joseph **0** | 0 | 0 |
  | Saint-Leu **0** | 0 | 0 | | Saint-Louis | 1 | 1 |
  | Saint-Paul **0** | 0 | 0 | | Saint-Pierre | 1 | 1 |
  | Saint-Philippe **0** | 0 | 0 | | Sainte-Marie **0** | 0 | 0 |
  | Sainte-Rose **0** | 0 | 0 | | Sainte-Suzanne **0** | 0 | 0 |
  | Salazie **0** | 0 | 0 | | Le Tampon **0** | 0 | 0 |
  | Les Trois-Bassins **0** | 0 | 0 | | Cilaos **0** | 0 | 0 |
  Communes à 0 (18) : Les Avirons, Bras-Panon, Entre-Deux, L'Étang-Salé, Petite-Île, La Plaine-des-Palmistes, La Possession, Saint-Joseph, Saint-Leu, Saint-Paul, Saint-Philippe, Sainte-Marie, Sainte-Rose, Sainte-Suzanne, Salazie, Le Tampon, Les Trois-Bassins, Cilaos — aucune attente par commune déclarée pour cette couche dans FAMILLES : pour information, pas un défaut retenu.


**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | **OUI** | `src/labuse/api/app.py:2400` (anru_quartiers) ; `src/labuse/api/app.py:3174` (anru_quartiers) ; `src/labuse/api/app.py:3256` (anru) … (+3) |
| fiche commune | NON | aucun lecteur trouvé |
| couches de la carte | NON | aucun lecteur trouvé |
| filtres | NON | aucun lecteur trouvé |
| outils (menu Outils) | NON | aucun lecteur trouvé |
| exports PDF/Excel | **OUI** | `src/labuse/api/pdf_premium.py:538` (anru) ; `src/labuse/api/pdf_premium.py:543` (anru) |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | NON | aucun lecteur trouvé |
| moteur de faisabilité | NON | aucun lecteur trouvé |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : 2 donnée(s) déclarée(s) sur ce réservoir — `dispositifs_couche` (Dispositifs et périmètres (couche)) → robinets couche ; `perimetres_dispositifs_liste` (Périmètres et dispositifs (parcelle)) → robinets fiche.
Point de départ SOURCES-AUDIT-3 (BRANCHEMENT.csv, 2026-09, non preuve) : fiche_parcelle 2, fiche_commune 1, couche_carte 1.

**Lue par** : 2 consommateur(s) sur 11 (tableau ci-dessus).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « NPNRU (DEAL Réunion / ANCT) » / « — » (prod) — millésime VIDE sur la page Sources & fraîcheur : le client ne voit aucune date (propreté).

## C. Doublons

**C1. Doublon de source** : PARTIEL — voir 38.

**C2. Doublon de branchement** : OUI — voir 38.

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `anru_quartiers` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.
- `spatial_layers kind=anru` — identiques (géométrie+subtype+name+attrs) : local **0** / prod **0** ; même géométrie+subtype (attrs différents) : local 0 / prod 0 ; commune renseignée ≠ géométrie : local **0** / prod **0** ; commune NULL : local 0 / prod 0 ; data_source_id NULL : local 0 / prod 0.

## Verdict de la fiche

**À CORRIGER**

- [propreté] millésime vide local et prod

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
