# CORRECTION-2 — Compte rendu (session autonome du 30/11/2026)

Branche `fix/corrections-2-6` (worktree `~/Desktop/labuse-corrections`). Commits : `2d7257485` (LOT 0,
filet rouge), `4305b45cc` + `c1faf65d9` (LOT 1, code), puis mesure et compte rendu.
**Aucune écriture dans `labuse`** : l'API de preuve tourne avec `default_transaction_read_only=on`.
q_v20 vérifié à chaque mesure : **433 229 / −444371845711, inchangé**.

## En bref

| Sujet | Fait (code) | Effet sur l'écran aujourd'hui | Effet une fois le lot d'écriture autorisé (mesuré sans écrire) |
|---|---|---|---|
| Bâti BD TOPO compté 2-3 fois | `parcel_bati_emprise` remplie par **union** (même règle que `bati.emprise_bati_bdtopo_m2`) ; pré-dossier idem ; test structurel | aucun tant que la table n'est pas reconstruite | dormants **862 → 893**, La Plaine **24 → 31** (dont AD0827 7,4 m², AV0879 8,5 m²) ; AL0157 329 → 110 m² ; EO0638 8,6 → 4,3 m² ; 14 662 parcelles baissent, 270 passent sous 10 m² |
| DVF par parcelle 2026-S1 | `labuse refresh-dvf --periode full-2026-s1` (version gravée après succès seulement) ; registre DVF = **plus ancien** max(date_mutation) des tables servies | **registre honnête dès maintenant** : « géo-DVF Etalab — ventes au 31/12/2025, 2026-S1 incomplet », horizon 31/12/2025 (avant : « millésime 2026-S1 · à jour ») | +4 834 lignes par parcelle (**2 351 mutations**, recomptées sur le fichier), +2 856 détails ; Estimer / séries : voir § DVF |
| SRU 2026 | `scripts/ingest_sru.py` : carte de colonnes par millésime (en-têtes réels du fichier du 11/08/2026) | aucun | Saint-Joseph **20 → 25 %, déficit 6,1 → 10,9 pts** (taux 14,13 %) ; cibles 25 % : Saint-Denis, Sainte-Marie, Saint-André, Sainte-Suzanne (+ Saint-Philippe, exemptée) ; déficits La Plaine 3,6 · Petite-Île 17,8 · Le Tampon 7,45 (affiché 7,5) ; 24 taux et 12 déficits changent |
| Conso ENAF Cerema 2011-2025 | nouveau chargeur `ingestion/conso_enaf.py` (aucun n'existait) | aucun | Saint-Denis 2021-2024 **82,4 → 43,2 ha**, Saint-Benoît 14,3 → 12,9, Bras-Panon 12,6 → 12,0 ; 23 communes changent ; 4 statuts ZAN changent (Saint-Leu, Saint-Paul, Saint-Pierre « tension forte » → « modérée » ; Cilaos « budget dépassé » → « modérée ») ; Saint-Louis reste « tension forte », horizon 2,0 → 1,4 an |
| RP 2023 IRIS | millésime **lu en base** (`iris_rp.millesime_iris_rp`) dans l'Étude de zone ; **tranches d'âge suivant le millésime chargé** | « RP 2022 » toujours affiché, mais lu en base (plus écrit en dur) | « RP 2023 » ; 332 IRIS sur 344 changent ; sans la correction des tranches, la pyramide aurait perdu 5 tranches sur 6 (mesuré) |
| Radar | `pige.marche.releve_stock` : « annonces relevées jusqu'au 29/10/2026 » servi à `/radar/marche` et à la fiche commune ; affiché dans le tableau Radar de Communes | **dès maintenant** (preuve `preuves/radar_marche.json`) | — |
| Sitadel 2026-11 | — (chaîne existante) | — | fichier relu : **305 permis nouveaux** (dernière autorisation 02/11/2026) |
| RNE, BODACC | — | — | bloqués (identifiants INPI + 2 h ; quota BODACC dépassé jusqu'au 01/12) → DECISIONS.md C2-D5 |

## § DVF 2026-S1 — effet mesuré (session ombre, `docs/audit-2026-11/correction-2/dvf.json`)

- Table par parcelle : 0 → **2 351 mutations 2026** ; registre : « ventes au 31/12/2025, 2026-S1 incomplet »
  → « millésime 2026-S1 », horizon 30/06/2026.
- **Estimer** (31 parcelles : HE0354 + 30 tirées parmi les parcelles vendues depuis 2024, graine
  « correction-2 » ; 200 demandées, réduit faute de temps machine) : **22 estimations changent**.
  HE0354 : « 30 ventes … · 2022–2025 » → « **33 ventes … · 2022–2026** », 2 444 → **2 564 €/m²**.
- **Communes, série terrain nu** : 25 séries sur 25 changent ; île 2026T1 = 295 ventes, 218 €/m² ;
  2026T2 = 119 ventes, 226 €/m² (avant : « — »).
- Repère « neuf » du baromètre : change dans 9 communes.
- **Bilans** (garde-fou avec TOUTES les données ombrées : bâti, DVF 2026-S1, SRU, ENAF, RP 2023 ; 43 parcelles = 3 témoins + 40 U/AU graine « correction-2 ») : **0 bilan ne bouge**. Garde-fou code seul (56 bilans, code d'avant la session contre code final) : 0. q_v20 inchangé.

## Preuves

- Tests : `tests/test_correction2_millesimes.py` (27 tests ; **27 rouges sur le code d'origine** ;
  après LOT 1 : 6 verts — registre DVF, millésime RP lu en base, plus de RP écrit en dur, union sur
  doublons superposés, 2 structurels — et 21 rouges qui portent sur la DONNÉE, attendus jusqu'aux
  écritures) ; `tests/test_correction2_chargeurs.py` (10 verts).
- Mesure sans écrire : `scripts/correction2_mesure.py` — session « ombre » (tables temporaires de
  session qui masquent les tables servies, remplies par le code corrigé et les fichiers officiels,
  puis session passée en lecture seule) ; on y appelle les fonctions des écrans
  (`modules.permis`, `estimer3.rapport3`, `moteurs._barometre_data`, `rarete.compute_rarete`,
  `zone.age_structure_zone`). Sorties : `docs/audit-2026-11/correction-2/{bati,sru,enaf,rp,dvf}.json`.
- Écritures prouvées sur `labuse_scanfix` (schéma `c2`) : `scripts/correction2_ecritures.py essai`,
  sauvegarde → application → retour arrière, empreinte après retour = empreinte avant pour **bâti,
  SRU, ENAF, RP, DVF** (`essai_<lot>.json`).
- Écran réel (API :7712 en lecture seule) : `preuves/faisabilite_HE0354.json` (registre DVF honnête),
  `preuves/radar_marche.json` (stock daté), `preuves/etude_zone_BH0104.json` (millésime RP lu en base).
  Le PDF de l'Étude de zone (`preuves/etude_zone_BH0104.pdf`, 5 pages) **n'imprime pas** de bloc RP :
  rien à corriger côté PDF.

## Ce qui reste (A-AUTORISER.md)

Lots `bati`, `sru`, `enaf`, `rp` (dont 9 colonnes RP 2023 ajoutées à `iris_rp`), `dvf`, puis Sitadel,
RNE, BODACC. Commande unique par lot, sauvegarde et retour arrière écrits et essayés.

## Décisions (DECISIONS.md)

C2-D1 bâti additionné ailleurs (dont le Bilan : 99 des 203 parcelles de garde) ; C2-D2 effet DVF sur
les bilans ; C2-D3 période ZAN ; C2-D4 collecte Radar arrêtée ; C2-D5 sources bloquées.

## Incidents

- Une première requête de mesure des dormants (sous-requête corrélée, lecture seule) a continué côté
  PostgreSQL après l'arrêt de son script (pid 28424, 3 processus parallèles). L'annuler
  (`pg_cancel_backend`) m'a été refusé par le garde-fou de l'outil ; elle ralentit les mesures
  suivantes (Estimer ≈ 90 s par parcelle). À annuler à la main si elle tourne encore :
  `SELECT pg_cancel_backend(28424);`
- Le téléchargement INSEE Melodi (RP 2023) est bridé : 47 Mo en ≈ 20 min, reprise automatique.
