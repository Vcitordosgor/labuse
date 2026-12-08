# ETUDE-PRO-1 — carnet des essais

**Garde-fou de consommation (Vic, 08/12 21:48).** Usage hebdomadaire du compte NON lisible localement (aucune source sur disque ; rien installé ni configuré). Règle appliquée : horloge. **Départ : 08/12/2026 21:14** (premier lancement du mandat). Relecture de `date` au début de chaque essai ; après 12 h depuis le départ ou depuis le dernier « continue » (soit **09/12 09:14**), l'essai en cours est terminé, commité, bilan écrit, puis attente du « continue ».

**Plage horaire réduite (Vic, 08/12 22:00) : 6 h → arrêt au plus tard le 09/12 à 04:00** (prime sur les 12 h ci-dessus).

**Recalcul lourd de la session sources cette nuit (Vic, 08/12 22:00)** : avant d'annuler un essai pour un terrain qui recule, vérifier si le calcul a touché son plafond de temps ; si oui, rejouer ce terrain seul. Durée de chaque banc notée.

| Essai | Début (date) | Temps écoulé |
|---|---|---|
| 1 lotissement | 08/12 21:35 | 0 h 21 |
| 2 fin de bande | 08/12 21:40 | 0 h 26 |
| (programmes réels 13 terrains) | 08/12 22:31 | 1 h 17 |

Une entrée par essai : hypothèse, changement, avant/après (banc complet), décision. Chiffres des architectes hors dépôt (banc complet dans `~/Desktop/etude-reprise/pro/`) ; ici seulement les écarts.

## Départ (banc P0, 08/12, origin/main 62743d9b7)

Écarts au programme de l'architecte : T11b −10, T02 −7, T05 −4, T13 −2, T04a −1, T06 −1 ; exacts : T01, T03, T04b, T07, T08, T09 (et bis), T10. T12 refus (AUs fermée), T11 non comparable. Le départ diffère de celui du mandat : T13 est à 18 lots (et non 0 : voie courbe arrivée le 05/12), T10 est exact, T05 à 28, T11b recule de 60 à 57.

## Essai 1 — lotissement (T13, T04a) — EN ATTENTE (témoins)

- **Hypothèse.** Les lots sont découpés dans la zone d'implantation des BÂTIMENTS (assiette − reculs art. 6/7, plus grand morceau seulement). Or les reculs s'appliquent aux constructions posées dans chaque lot, pas aux limites des lots. Et la voie courbe ne dessert qu'une partie des terrains en bande.
- **Changement** (branche locale `feat/etude-pro-1-lotissement`, commit `5bb522f79`) :
  1. terrain divisible = assiette résidentielle − PPR rouge − EBC/ER ;
  2. contrôle par lot : emprise constructible après reculs (séparatif sur le pourtour, voie le long de la desserte, reculs de l'opération) ≥ 60 m² (Estimé · convention), dessinée, ligne de contrôle chiffrée ;
  3. tracés essayés en plus du réseau droit : voie courbe (toujours, plus seulement quand rien ne tient), voie sur l'axe médian (squelette du terrain, plus long chemin depuis l'accès, seconde branche), voie en boucle ; on garde le plus de lots valides ;
  4. façade sur voie mesurée à 10 cm près (bug : l'intersection exacte de deux contours jointifs valait 0 m) ;
  5. façade allongée le long de la voie jusqu'à la taille de lot visée.
- **Avant / après** (programme / maximum) : T13 18/21 → **24/28** (21 lots sur 24 ≥ 400 m²) ; T04a 15/21 → **16/25** ; T04b 14/19 → 14/23. Collectif : non touché.
- **Lecture de T13.** L'architecte divise une opération de 13 246 m² ; LABUSE divise toute la portion résidentielle de la parcelle (18 295 m² nets). À densité égale, 20 lots sur 13 246 m² font ≈ 28 sur 18 295 m² : 24 n'est pas un dépassement des règles mais un périmètre plus grand. À écrire dans le rapport T13.
- **Décision : ARRÊT sur ce point** — 3 tests témoins changeraient (`test_perimetre_residentiel_lotissement` : EP 865 19 → 20 lots à 450 m², AI 1002 1 → 2 lots, CX 2347 « surface insuffisante » → « desserte à étudier »). Non intégré à `feat/etude-pro-1` ; décision de Vic dans DECISIONS.md (D1).


## Essai 2 — fin de bande (08/12 21:40, GARDÉ)

Hypothèse (T02) : en pavage cyclique, quand le type suivant ne tient plus en bout de bande, la bande s'arrête et laisse un reliquat ; un type plus étroit de la répartition pouvait encore y tenir. Changement général (`geometrie._tile_seq`) : repli sur le plus étroit des types de la séquence qui tient encore (mêmes bornes cage / coursive) ; `_tiler_modules` garde la passe 1 si la passe au prorata pose moins de modules. Aucune constante, aucun terrain visé.

Banc complet `banc-E2-finbande` (durée 14 min, aucun plafond de temps atteint) contre P0 : T02 programme 41 → **43**, maximum 42 → 43 ; T07 maximum 23 → 28 ; tous les autres identiques. Aucune régression → gardé.
Tests : 137 verts ; `test_implantation2::test_limite_capacite_servie` échoue AUSSI sur main 62743d9b7 (préexistant, hors essai).
