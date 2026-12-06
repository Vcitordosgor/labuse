# Fiche 27 — Fichiers fonciers (Cerema)

**Statut** `partenariat_requis` · **slug réservoir** `fichiers_fonciers_cerema` · **catégorie** proprietaire · **producteur déclaré** DGFiP / Cerema · **accès** import
URL documentation : https://datafoncier.cerema.fr  
URL endpoint : —  
Note registre (`registre/tables.py`) : SOUS CONVENTION (SOURCES-1 lot 7) — une demande Cerema couvre FF + LOVAC + DV3F ; aucune table tant qu'elle n'est pas instruite (geste Vic : collectivité mandante)
Nature registre : `propre` · tables déclarées : aucune · couches (kind) : aucune

## A. Fraîcheur

| | LOCALE | PROD |
|---|---|---|
| millésime (`data_sources.source_millesime`) | convention non instruite (FF 2024 au portail Cerema) | convention non instruite (FF 2024 au portail Cerema) |
| horizon de la donnée (`source_horizon_at`) | — | — |
| dernière ingestion (`last_sync_at`) | — | — |
| mode de remplissage / cadence prévue chez nous | absente / — (— j) | absente / — (— j) |
| statut fraîcheur calculé (`fraicheur_statut`) | sans_echeance | sans_echeance |
| date réelle des données (max des colonnes date des tables alimentées) | aucune table datée | aucune table datée |

**Producteur, vérifié en ligne le 2026-12-06** (VÉRIFIÉ) : Fichiers fonciers « Dernier millésime disponible : 2025 »  
Date/millésime publié : non datée sur la page · Cadence du producteur : non énoncée en texte (calendrier de sortie publié sous forme d'image Frise 2026.5.png)  
Preuve : https://datafoncier.cerema.fr/fichiers-fonciers  
Lu sur la page : Page Fichiers fonciers : « Dernier millésime disponible : 2025 » - l'accueil annonce CoproFF 2025, FUSAC 2025 et DVF+ open-data 2026.2 sans dates - la base locale cite FF 2024 : un millésime de retard, accès sous convention non instruite

**Mécanisme de mise à jour** : sentinelle `source_veille` (méthode `rappel`, actif=t) — prod : dernier passage —, vu « — », statut `—` ; local : dernier passage —, statut `—` ; rappel manuel tous les 365 j ; la sentinelle « rappel » ne sonde rien : elle rappelle un geste manuel à échéance ; aucune donnée (chantier / hub / retirée).
→ **AUCUN MÉCANISME automatique** : ni job d'ingestion, ni sonde amont (au mieux un rappel).

**Verdict fraîcheur — LOCAL : SANS OBJET (aucune donnée stockée) (convention non instruite)**  
**Verdict fraîcheur — PROD : SANS OBJET (aucune donnée stockée)**  
**Écart local ↔ prod** : aucun sur les colonnes `data_sources` comparées ni sur les comptes.

## B. Injection

**Entrée (script/fonction d'ingestion, fichier:ligne)** : aucune table ni couche déclarée (voir statut et note registre).
URL/fichier appelé : —. Filtre d'emprise/commune/974 : NON VÉRIFIÉ dans le détail du module (le garde-fou commun `ingestion/garde_974.py` n'est importé que par dpe.py, annuaire_services.py et seed_sources.py ; les autres modules filtrent par commune/INSEE/bbox dans leur propre code).

**Tables alimentées** (comptes `count(*)` exacts du jour, lecture seule) :

| table / couche | lignes local | lignes prod | clé de rattachement à la parcelle |
|---|---:|---:|---|
| (aucune) | — | — | — |

**Couverture par commune (24)**

Aucune table ni couche à compter pour cette source (voir B2).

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

**Étiquette affichée au client** (nom `data_sources.name` + millésime `source_millesime` sur la page Sources & fraîcheur et dans la provenance des exports) : « Fichiers fonciers (Cerema) » / « convention non instruite (FF 2024 au portail Cerema) » (prod) — texte « FF 2024 au portail Cerema » PÉRIMÉ : le Cerema affiche « Dernier millésime disponible : 2025 ».

## C. Doublons

**C1. Doublon de source** : PARTIEL — 141 (LOVAC) et 142 (DV3F) relèvent de la même convention Cerema.

**C2. Doublon de branchement** : aucune autre table ou source ne sert la même information au client (d'après la carte des lecteurs et le registre).

**C3. Doublons de lignes et rattachement communal** (comptes exacts du jour, lecture seule) :
- aucune table ni couche propre à compter.

## Verdict de la fiche

**À CORRIGER**

- [propreté] libellé millésime périmé (2024 → 2025 disponible)

_Preuves : `data_sources`, `source_veille`, `job_runs`, `ingestion_runs` lus le 2026-12-06 (local : postgresql://openclaw@localhost:5432/labuse ; prod : ssh labuse-vps, SELECT seulement, `statement_timeout=120s`). Requêtes : `scratch/sql/pack_*.sql`, `ds_veille_us.sql` (jointes au dossier). Code lu sur `origin/main` ab914ab45._
