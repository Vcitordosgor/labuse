# CORRECTION-4 — Compte rendu (session autonome du 30/11/2026)

Branche `fix/corrections-2-6`. Commits : `b7ef5960b` (LOT 0, filet), `140f13cba` (LOT 1, code).
**Aucune écriture en base** (le mandat n'en demande pas) ; API de preuve en lecture seule. q_v20 inchangé.

## Ce qui est fait

- **Un verdict** : `src/labuse/parcelle_existe.py` — `etat_parcelle(db, idu)` → existe / disparue / inconnue /
  mal_formee ; `exiger_parcelle` → 404 `{"code":"parcelle_inconnue","message":"Parcelle introuvable au
  cadastre : vérifiez la référence."}`, 422 `reference_mal_formee`, 410 `parcelle_disparue` (sur demande).
- **Une garde** : un middleware de l'API applique ce verdict à **toutes les routes à IDU** (78, chemin ou
  paramètre `idu`), avant tout calcul ; plus le Courrier (`/courrier/composer`, `/courrier/pdf`, IDU dans le
  corps). La parcelle **disparue** passe : chaque route la refuse déjà (convention B-F1, 422
  `erreur=parcelle_disparue`). Liste d'exemptions nommées : `GARDE_IDU_EXEMPTEES` (vide à ce jour).
- **31** `HTTPException(404, "Parcelle inconnue")` écrits à la main remplacés par le détail normalisé.
- Nouvelle route légère `GET /parcelle-etat/{idu}` pour la saisie des puces.
- **Front** : `lib/parcelleIntrouvable.ts` (lit le `code`, jamais le texte) + composant `ParcelleIntrouvable`
  (même texte partout, sans « Réessayer ») branché sur Pièges (blocB), Estimer (AnalyserAnnonce), Taxe
  d'aménagement (plus de note d'exonération « pour cette parcelle »), Scan patrimoine (plus
  « pas de propriétaire PM »), fiche (au lieu de « pas dans le périmètre analysé »), Permis mode parcelle
  (plus « 0 permis »), Remonter le temps (ni comparateur ni phrase sur le contour) ; puces **Assemblage** et
  **Comparer** refusées à la saisie, en rouge (« ZZ9999 — Parcelle introuvable… »).
- **Solaire**, parcelle réelle sans calcul : « Pas de calcul solaire pour cette parcelle : elle est entrée
  au cadastre le 11/10/2026, après le calcul du 23/08/2026. » (97411000AK0203 ; plus « V1 gelée »).
- **Ajout RETOUCHES-1129** traité : `test_nu5_fix_1::test_bf1_garde_disparue_sur_toutes_les_routes` vert —
  l'Apporteur refuse la parcelle disparue AVANT de demander le nom de la société ; `/financier/{idu}.pdf`
  (route supprimée) retiré de la liste du test.

## Preuves (ce que le client reçoit)

`scripts/correction4_mesure.py --temoins` (app réelle sur `labuse`, lecture seule) :
`docs/audit-2026-11/correction-4/temoins_avant.json` (code d'origine) et `temoins_apres.json`.

| Route | 97411000ZZ9999 / 97401000ZZ9999 avant | après | 9741100 après | 97413000DE2314 |
|---|---|---|---|---|
| `/modules/parcelle-permis` | 200 (0 permis) | **404 parcelle_inconnue** | 422 reference_mal_formee | 200, réponse identique |
| `/gabarit/{idu}.pdf` | **200, PDF** | **404**, aucun PDF | 422 | 200, **texte PDF identique** (fitz) |
| `POST /courrier/pdf` | 200 | **404** | 422 | 200, texte identique |
| `POST /courrier/composer` | 200 | **404** | 422 | identique |
| `/modules/prospection-solaire/parcelle` | 200 « hors couverture V1 gelée » | **404** | 422 | identique |
| `/servitudes-invisibles`, `/outils/taxe-amenagement/prefill`, `/radar/annonce/estimation3`, `/parcels/{idu}` | 404 texte libre | **404 + code** | 422 | identiques |

Tests : `tests/test_correction4_parcelle_introuvable.py` — **32 rouges / 9 verts sur le code d'origine,
41/41 verts après** ; `frontend/src/lib/parcelleIntrouvable.test.tsx` (helper, composant, saisie,
Pièges) + ProspectionSolaire, blocB O5, Assemblage : 39/39 verts. `tsc` propre.
Les tests front qui importent la carte (Scan, Permis, Temps, NoteClassement…) ne se chargent pas dans ce
worktree (« Denied ID … maplibre-gl-worker » : `node_modules` est un lien vers labuse-main) — environnement,
pas le code.

## Non fait / limites

- Mesure « toutes routes × 200 parcelles réelles » : faite sur un échantillon réduit (voir la section
  ajoutée en fin de session si elle a pu tourner) — machine chargée par une requête orpheline (CORRECTION-2).
- Copilote : il appelle les mêmes routes ; le relais du message n'a pas été vérifié à part.
- Captures d'écran navigateur non faites : preuves par l'API (JSON/PDF) et les tests de composants.
