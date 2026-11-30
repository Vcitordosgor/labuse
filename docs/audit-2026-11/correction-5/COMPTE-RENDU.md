# CORRECTION-5 — Compte rendu (session autonome du 30/11/2026)

Branche `fix/corrections-2-6`. Commits : `fbc2a5750` (LOT 0), `f25037fef` (LOT 1), puis mesure et
rafraîchissement préparé. Base `labuse` en lecture seule ; **aucun courrier envoyé**. q_v20 inchangé.

## Fait

- **`src/labuse/societe_etat.py`** : `etat_societe` / `etat_societe_batch` / `libelle` / `resume`
  (active | cessee | inconnu — jamais « active » par défaut ; `siege_ferme`, dates, adresse, date du relevé).
  Seul lecteur de `payload.etat_administratif` hors scoring/connecteur (test structurel).
- **Fiche** : délègue à `societe_etat` ; libellé « société radiée le 02/10/2024 (état administratif C, mise à
  jour INSEE …) » (avant : « société cessée »).
- **Successions** : `societe_etat` par ligne, mention « Société radiée le … — encore propriétaire », filtre
  « Sociétés radiées encore propriétaires » avec compteur ; tri inchangé (plancher).
- **Courrier** : société radiée → bloqué `societe_radiee` (« Société radiée le 02/10/2024, siège fermé :
  écrire au liquidateur (annonce BODACC) ou passer par le Service de la publicité foncière ») ; siège fermé
  d'une société active → `siege_ferme` ; société jamais relevée → « siège social non relevé » au lieu de
  « ni siège déclaré » ; codes ajoutés au refus d'ajout du front.
- **Blocs** (tête de bloc) et **Scan patrimoine** (en-tête) : badge « société radiée le … ».
- **Copilote** (`fiche_parcelle`) : cite « état de la société ».
- **Rafraîchissement** : nouvelle fonction `rafraichir_owner_enrichment` + commande
  `labuse owner-enrichment-rafraichir` (la commande prévue `score-v-fetch` ne requête que les SIREN
  absents et n'aurait jamais corrigé SCI TECHER).

## Mesure (lecture seule) — `docs/audit-2026-11/correction-5/`

- Cache actuel (`cache_actuel.json`) : 10 162 SIREN propriétaires, 9 307 relevés, **499 radiés**, **626**
  sièges fermés (dont 127 sociétés actives), **1 424 parcelles** concernées ; 855 jamais relevés ;
  Successions : **386 lignes** (174 SIREN) marquées radiées sur 5 552 ; **190 blocs** à tête radiée.
- Courrier, 304 parcelles PM (graine « correction-5 » + 3 témoins), code d'avant vs code corrigé
  (`courrier_comparaison.json`) : **7 passent d'« adressé » à bloqué** (3 `societe_radiee`, 4
  `siege_ferme`), soit 2,3 % ; 107 changent seulement de motif (« siège non relevé »).
- Cache **simulé rafraîchi** (`cache_simule.json`, 303 SIREN relus à l'API, ≤ 7/s, sans écrire) : **36
  changent d'état (11,9 %)**, ≈ 1 200 extrapolés sur 10 162 ; dont 8 deviennent radiés. SCI TECHER →
  radiée le 15/07/2026 ; Département de la Réunion → actif, « 2 RUE DE LA SOURCE 97400 SAINT-DENIS ».
- Bilans : identiques (garde-fou commun, 56 bilans, voir CORRECTION-3).

Tests `tests/test_correction5_etat_societe.py` : **13 rouges sur le code d'avant ; 11 verts après** ;
n° 8 (SCI TECHER) et 9 (Département) restent rouges jusqu'au rafraîchissement du cache.

## À autoriser / à décider

A-AUTORISER : rafraîchissement `owner_enrichment` (≈ 25 min d'appels ; retour arrière par sauvegarde,
pas par DELETE : la table est en upsert). DECISIONS : C5-D1 siège fermé d'une société active.
