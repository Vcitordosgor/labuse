# Fiche 68 — Office de l'eau Réunion — Chroniques de l'eau

**Statut** `retiree` · **slug réservoir** `office_eau_chroniques` · **catégorie** assainissement · **producteur déclaré** Office de l'eau Réunion · **accès** seed CSV (PDF) · **retirée le** 2026-09-13 (SOURCES-3 lot 0.2 (arbitrage Vic) : anc_service rebranché sur INSEE RP2022 EGOUL (anc_maille_taux) ; branche source_commune supprimée. Prouvé sur 12 témoins (Salazie « intégralement ANC » → « 100 % non raccordés (INSEE RP2022, IRIS) », 11 autres inchangés). Table anc_office_eau_commune conservée, plus aucun lecteur.)
URL documentation : https://eaureunion.fr/fileadmin/user_upload/Chroniques/2025/25.12.17_CHRONIQUES_de_L_EAU_149.pdf  
URL endpoint : —  
Note registre (`registre/tables.py`) : RETIRÉ le 2026-09-13 (SOURCES-3 lot 0.2) — l'ANC à l'échelle commune est porté par l'INSEE RP2022 EGOUL (anc_maille_taux) ; la table anc_office_eau_commune est CONSERVÉE (données non effacées), plus aucun lecteur du code.
Nature registre : `propre` · tables déclarées : `anc_office_eau_commune` · couches (kind) : aucune

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | Chronique n°149 — données 2023 | Chronique n°149 — données 2023 |
| horizon de la donnée (`source_horizon_at`) | — | — |
| dernière ingestion (`last_sync_at`) | — | — |
| mode de remplissage / cadence prévue chez nous | depot_manuel / — (365 j) | depot_manuel / — (365 j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | `anc_office_eau_commune.millesime` max = Chronique n°149 — données 2023<br>`anc_office_eau_commune.updated_at` max = 2026-08-15 23:52:49.220865+04 | `anc_office_eau_commune.millesime` max = Chronique n°149 — données 2023<br>`anc_office_eau_commune.updated_at` max = 2026-08-15 23:52:49.220865+04 |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : Chroniques de l'eau n° 156 du 28 septembre 2026 (dernier numéro), le n° 149 en base = 17 décembre 2025, données 2023  
Date/millésime publié : 2026-09-28 · Cadence du producteur : irrégulière (8 numéros entre le 17/12/2025 et le 28/09/2026, environ 1 à 2 par trimestre)  
Preuve : http://donnees.eaureunion.fr/les-chroniques-de-l-eau  
Lu sur la page : La page liste « n° 156 - 28 septembre 2026 : Des eaux littorales majoritairement en bon état… » puis n° 155 (24/07/2026), 154 et 153 (03/07/2026), 152 (10/04/2026), 151 (24/03/2026), 150 (23/02/2026), « n° 149 - 17 décembre 2025 », le PDF n°149 (ouvert) porte « N°149 – Décembre 2025 » et « L'assainissement à la Réunion en 2023 »

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `rappel`, actif=t) — prod : dernier passage —, vu « — », statut `—` ; local : dernier passage —, statut `—` ; rappel manuel tous les 365 j ; la sentinelle « rappel » ne sonde rien : elle rappelle un geste manuel à échéance ; dépôt manuel.
→ **AUCUN MÉCANISME automatique** : ni job d'ingestion, ni sonde amont (au mieux un rappel).

**Verdict fraîcheur — LOCAL : SANS OBJET (aucune donnée stockée) (retirée 13/09/2026 ; table conservée)**  
**Verdict fraîcheur — PROD : SANS OBJET (aucune donnée stockée)**  
Office de l'eau : Chronique n° 156 (28/09/2026) en ligne ; base figée au n° 149 (données 2023) — sans effet client tant que la source reste retirée.
**Écart local ↔ prod** : aucun sur les colonnes `data_sources` comparées ni sur les comptes.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : `anc_office_eau_commune` écrite par `src/labuse/ingestion/anc.py:354` (INSERT INTO).
URL/fichier appelé : —. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| `anc_office_eau_commune` | 6 | 6 | maille commune (`insee`), pas de rattachement parcelle |

**Couverture par commune (24)**

Couverture attendue (registre `src/labuse/couverture.py`, FAMILLES source_id=68) : **non déclarée au registre labuse.couverture**
- `anc_office_eau_commune` (clé : commune) — lignes par commune, local / prod :

  | Commune | local | prod |  | Commune | local | prod |
  |---|---:|---:|---|---|---:|---:|
  | Les Avirons **0** | 0 | 0 | | Bras-Panon **0** | 0 | 0 |
  | Entre-Deux **0** | 0 | 0 | | L'Étang-Salé **0** | 0 | 0 |
  | Petite-Île | 1 | 1 | | La Plaine-des-Palmistes | 1 | 1 |
  | Le Port | 1 | 1 | | La Possession **0** | 0 | 0 |
  | Saint-André **0** | 0 | 0 | | Saint-Benoît **0** | 0 | 0 |
  | Saint-Denis | 1 | 1 | | Saint-Joseph **0** | 0 | 0 |
  | Saint-Leu **0** | 0 | 0 | | Saint-Louis **0** | 0 | 0 |
  | Saint-Paul **0** | 0 | 0 | | Saint-Pierre **0** | 0 | 0 |
  | Saint-Philippe | 1 | 1 | | Sainte-Marie **0** | 0 | 0 |
  | Sainte-Rose **0** | 0 | 0 | | Sainte-Suzanne **0** | 0 | 0 |
  | Salazie | 1 | 1 | | Le Tampon **0** | 0 | 0 |
  | Les Trois-Bassins **0** | 0 | 0 | | Cilaos **0** | 0 | 0 |
  Communes à 0 (18) : Les Avirons, Bras-Panon, Entre-Deux, L'Étang-Salé, La Possession, Saint-André, Saint-Benoît, Saint-Joseph, Saint-Leu, Saint-Louis, Saint-Paul, Saint-Pierre, Sainte-Marie, Sainte-Rose, Sainte-Suzanne, Le Tampon, Les Trois-Bassins, Cilaos — aucune attente par commune déclarée pour cette couche dans FAMILLES : pour information, pas un défaut retenu.


**Sorties** — OUI (fichier:ligne du lecteur) / NON. Preuve : grep du nom de table ou du kind dans `src/labuse` et `frontend/src` (hors tests, hors ingestion), classé par consommateur ; les robinets du registre (`registre/donnees.py` → `robinets.py`) sont rappelés en croisement.

| consommateur | verdict | preuve |
|---|---|---|
| fiche parcelle | NON | aucun lecteur trouvé |
| fiche commune | NON | aucun lecteur trouvé |
| couches de la carte | NON | aucun lecteur trouvé |
| filtres | NON | aucun lecteur trouvé |
| outils (menu Outils) | NON | aucun lecteur trouvé |
| exports PDF/Excel | NON | aucun lecteur trouvé |
| Copilote | NON | aucun lecteur trouvé |
| Radar / Veille | NON | aucun lecteur trouvé |
| scoring | NON | aucun lecteur trouvé |
| moteur de faisabilité | NON | aucun lecteur trouvé |
| dashboard admin | NON | aucun lecteur trouvé |

Registre des données : **aucune donnée déclarée sur ce réservoir** (`registre/donnees.py`).

**Lue par PERSONNE** : aucun consommateur client ne lit ses tables/couches (hors ingestion, registre et tests).

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « Office de l'eau Réunion — Chroniques de l'eau » / « Chronique n°149 — données 2023 » (prod) — conforme (nom et millésime désignent bien le jeu réellement servi).

## C. Doublons

**C1. Doublon de source** : PARTIEL — remplacée par 66 (EGOUL) pour l'ANC commune.

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- `anc_office_eau_commune` — lignes strictement identiques (md5 de la ligne hors id/created_at/updated_at/ingestion_run_id) : local **0** / prod **0**.

## Verdict de la fiche

**SAINE**

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
