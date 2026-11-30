# CORRECTION-3 — Compte rendu (session autonome du 30/11/2026)

Branche `fix/corrections-2-6`. Commits : `bd880cd4a` (LOT 0), `6b0566cba` (LOT 1), `c25f1a94e` (LOT 2-3).
Base `labuse` en lecture seule. q_v20 inchangé (433 229 / −444371845711). Score LABUSE non touché.

## Fait (une source par grandeur)

| Grandeur | Producteur unique | Lecteurs branchés |
|---|---|---|
| Plancher restant | `potentiel_batir_batch` (porte de constructibilité) ; `blocs.sdp_servie` = 0 si « rien à bâtir » | Successions (tri, filtre, valeur), Blocs (somme des membres, à la reconstruction), Scan patrimoine, fiche « Analyse LABUSE » (contribution réécrite **à l'affichage**, `score_labuse.py` inchangé) |
| Emprise / état bâti | `bati.emprise_bati_bdtopo_m2` (+ `emprise_bati_bdtopo_batch`), `bati.stats_batch` + `bati.classify` | Prospection solaire (toiture « Emprise bâtie au sol (BD TOPO) — Sourcé »), Scan patrimoine (état par parcelle, comptes nu/bâti) |
| Piscines | **nouveau** `piscines_servies.py` (`piscines_parcelle`, `compte(s)`, `sql_statuts`) | fiche (« Piscine à confirmer — N détection »), outil (deux nombres), fiche soleil, front (12 561 confirmées · 11 629 à confirmer) |
| Changements PM | `proprietaire_historique` | Étude de zone : déjà aligné par CORRECTION-1 (test n° 11 vert d'emblée) |
| Prix de secteur | bloc Marché de la fiche (`secteur_fiche`) | PDF Estimer : phrase « Deux méthodes … Périodes différentes : 2022–2025 pour l'estimation, 2022–2026 pour le secteur » |

## Mesure (lecture seule) — `docs/audit-2026-11/correction-3/mesure.json`

- **Successions** : 5 552 lignes ; **195** changent de plancher ; 1re ligne 97414000EN1148 (21 660 m²) →
  **97411000BL0098 (16 579 m², = fiche)** ; EN1148, AH0273, CS1520, AC0643, AD1057, EN1142, EN1740 → 0 m²
  « rien à bâtir », en queue.
- **Blocs** : 11 181 blocs, **350** changent ; total 34 426 882 → 32 239 739 m² (une fois reconstruits).
- **Scan patrimoine** (50 plus gros SIREN, 52 066 parcelles) : **12 296** états bâtis changent (le
  « bâti dès 0,1 m² » de l'emprise de scoring disparaît), 373 planchers.
- **Solaire** (2 000 parcelles tirées sur 431 663) : **1 207** toitures changent, 1 203 baissent
  (le doublon BD TOPO et CoSIA ne gonflent plus la toiture) ; DI0361 243 → 59 m², 11,8 kWc, 15 210 kWh/an.
- **Piscines** : île 24 190 (un nombre) → 12 561 confirmées + 11 629 à confirmer.
- **Bilans** : 56 bilans (graine « correction-3 » + 16 témoins) **identiques** entre le code d'avant
  CORRECTION-2 et le code actuel (`bilans_avant_code_pre_c2.json` / `bilans_apres_code_c2_c5.json`).
  Échantillon réduit de 200 à 40 + témoins : machine chargée (requête orpheline, voir CORRECTION-2).

## Preuves écran / PDF (API :7712 lecture seule, `docs/audit-2026-11/correction-3/preuves/`)

- `successions_top5.json` : BL0098 16 579 m² en tête ; `solaire_DI0361.json` : 59 m², 11,8 kWc, 15 210 ;
  `piscines_ile.json` : confirmées / à confirmer ; `fiche_EN1148.json` : « rien à bâtir — parcelle non
  constructible (surface ou reculs insuffisants) », plus de « 21660 m² … » ; `fiche_BL1161.json` :
  « Piscine à confirmer — 1 détection ».
- `estimer_HE0354.pdf` (fitz) : « Prix médian du secteur (fiche) : 2 685 €/m² · 39 ventes · rayon 500 m ·
  2022–2026 » puis « Deux méthodes : l'estimation pondère les comparables ressemblants (surface, terrain) ;
  la médiane de secteur prend toutes les ventes du rayon, sans tri de ressemblance. Périodes différentes :
  2022–2025 pour l'estimation, 2022–2026 pour le secteur. »
- `dossier_EN1148.pdf` (10 pages) : « Potentiel (verdict) Rien à bâtir — Parcelle non constructible… » ;
  « 21 660 » absent.

Tests : `tests/test_correction3_source_unique.py` — 24 rouges sur le code d'origine ; après : tous verts
sauf n° 13 (le plancher STOCKÉ du bloc CBO Territoria attend la reconstruction des blocs).
L'Étude de zone (prix « tous types ») n'a pas été retouchée : elle lit déjà le point de calcul du bloc
Marché de la fiche (`prix_par_type_zone`).

## Outil de preuve ajouté

`scripts/api_lecture_seule.py` : lance l'API en lecture seule PostgreSQL en neutralisant les seules DDL
idempotentes (`CREATE … IF NOT EXISTS`) émises par certaines routes ; sans lui, la fiche perdait sa
transaction (blocs « erreur technique » qui n'existent pas en service).

## À autoriser / à décider

A-AUTORISER : reconstruction des blocs (`blocs`), table `parcel_emprise_bdtopo` (`emprise`), purge caches.
DECISIONS : C3-D1 tri toiture, C3-D2 piscines (mandat contre RECETTE-PROD-1 #9), C3-D3 bug du dirigeant
jamais servi sur la fiche (requête cassée, question RGPD), C3-D4 place des « rien à bâtir » en Successions.
