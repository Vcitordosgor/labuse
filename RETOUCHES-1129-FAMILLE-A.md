# RETOUCHES-1129 — Famille A (retouches) + O1 — rapport

Branche `fix/retouches-1129` (main locale fusionnée d'abord : déjà à jour, aucun conflit). **Rien poussé, rien fusionné dans main.**
Base `labuse` en lecture seule (API lancée avec `default_transaction_read_only=on`). App : API :7700, front :10500.
Captures avant/après : `captures/retouches-1129/<n°>__avant.png`, `__apres.png`, `__compare.png` (dossier ignoré par git, règle MENAGE-1).
« Avant » = copie de main servie sur :10501 avec la même API.

## Résultat par remarque

| N° | Remarque | Fait | Commit | Capture |
|---|---|---|---|---|
| 1 | Un seul indicateur de chargement : l'oiseau | Oui. `Chargement` (≈150 appels) dessine l'oiseau qui bat des ailes (tracé de l'ouverture, `lib/oiseau.ts`) ; 7 « chargement… » écrits en texte + barre pulsée + bouton grisé de l'Analyse passent par lui ; animations réduites → oiseau fixe | `ee63ae430` | T1-chargement-plu |
| 4 | Pastille révision reste jaune au survol | Oui (`.pastille-fixe`) | `254d8449a` | A04-plu-pastille-survol |
| 5 | Sous-textes « Télécharger » / « Rechercher » | Oui (date du lot gardée en attendant n° 6, famille F) | `254d8449a` | A05-plu-cartes-choix |
| 10 | Exemples cliquables recherche PLU | Oui : hauteur, clôture, stationnement, emprise au sol, recul, espaces verts | `254d8449a` | A10-plu-recherche-exemples |
| 12 | Même espace Retour → titre | Oui, 12 px partout (`ESPACE_SOUS_RETOUR`) | `e1ce282eb` | T4-retour-titre-plu |
| 16 | « Non géocodés » sur une ligne | Oui | `b37237fba` | A16-permis-non-geocodes |
| 20, 39, 65, 70 | Listes grises du système | Oui : `ui/Select.tsx` réécrit (volet de l'app, combobox/listbox, clavier ↑↓ Début Fin Page Entrée Échap Tab + lettres) ; les 7 `<select>` bruts restants convertis ; 17 appelants inchangés | `9fcf28a47` | T2-liste-blocs-commune |
| 21 | Évolution du marché sur une ligne | Oui ; la mention en dur « 8 trimestres » disparaît, le nombre réellement affiché est dit (voir n° 22, famille C) | `af6822ec9` | A21-evolution-marche-entete |
| 27 | Tuile « Changements de propriétaires » tronquée | Oui : « Nouveaux propriétaires (sociétés) » / « D'un millésime DGFiP à l'autre — pas forcément un achat. » | `af6822ec9` | A27-communes-tuiles |
| 28 | Champ Scan patrimoine coupé | Oui : « Société, SIREN, adresse ou IDU » | `b59107ffa` | A28-scan-champ |
| 32 | Retirer « Admin · collecter ses programmes » | Oui (la collecte reste dans Admin › Programmes) | `67918ae05` | — (bloc visible en rôle admin seulement) |
| 38 | Filtre de date à l'année | Oui (liste d'années 2013 → aujourd'hui) | `67918ae05` | A38-veille-filtres |
| 43 | Frise retirée, ligne pétitionnaire gardée, bouton sur une ligne | Oui (décision Vic) ; le renvoi « Voir la frise » du mode propriétaire pointe désormais vers la carte | `67918ae05` | A43-veille-carte, A32-scan-construction |
| 47 | Case la plus favorable teintée en entier | Oui | `2a12a135d` | A47-comparer-tableau |
| 54 | Champ « (BW091 » coupé | Oui : « Adresse, IDU ou réf. BW0917 » dans les 8 champs concernés | `d2c8f9701` | A54-temps-champ |
| 56, 57 | Tuiles Piscines/Ensoleillement : marges, ordre | Oui | `0f9dee502` | A56-solaire-entree |
| 59 | Retirer « Fiche » de la liste | Oui (flèche gardée) | `0f9dee502` | A59-piscines-liste |
| 61 | « les piscines à équiper » | Oui : « Les toits bien exposés et les piscines déjà construites. » | `0f9dee502` | A56-solaire-entree |
| 62 | Titres des tuiles sur une ligne | **Essayé puis laissé tel quel** (ta consigne « si trop grand on garde ») : « Production annuelle théorique » ne tient pas, l'étiquette débordait | `0f9dee502` | A62-soleil-tuiles__compare-inchange |
| 67 | Ligne de parcelle sur 2 lignes (Blocs) | Oui : une ligne, colonnes référence · zone · terrain · plancher restant | `03e9e640b` | A67-blocs-parcelles |
| 69 | « Inclure les propriétaires publics » dans les filtres | Oui | `03e9e640b` | A69-blocs-filtres |
| 71 | Un seul libellé « Toute l'île » | Oui (6 endroits, dont le périmètre servi par /moteurs) | `a2ffb0dff` | T3-veille-commune |
| 74 | Retirer Dénomination et SIREN | Oui (décision Vic) | `e72183836` | A74-filtre-proprietaire |
| 76 | « Trier par surface » trop gros | Oui (variante compacte du tri) | `e72183836` | A76-liste-brute-tri |
| 79 | Remonter le temps : 2025 → 1950 | Oui (liste de la carte ; frise et comparateur restent chronologiques) | `d2c8f9701` | A79-temps-liste-carte |
| 81, 82 | Altitude « 1 020 m » + « i », plus de doublon en bas | Oui | `fa4b0d570` | A81-altitude-carte |
| 83, 84 | Copilote : invite et texte centré | Oui | `fdc626f86` | A83-copilote-saisie |
| 85 | Flèche de « Déplacer » coupée | Oui | `e014cc965` | A85-crm-carte |
| 86 | « Compte » → « Mail » | Oui (la session locale de dev, sans e-mail, garde « Compte ») | `ff36f80e8` | A86-entete-compte |
| O1 | Aucun nom de tour interne affiché | Oui. Front : 0 (texte rendu extrait par le compilateur TS). API + config servie : notes de procédure PLU (8 communes), mentions et justifications du Gabarit, libellés « (EXIGU-FIX-1) », descriptions, consigne du Copilote. **Sonde des réponses réelles : 121 routes, 15 communes, 0 occurrence.** Verrou : `tests/test_retouches_1129_noms_internes.py` | `dedab53a7` | O1-pieges-procedure-plu (avant = capture p.25 du PDF) |

## Vérifications

- `tsc` vert ; vitest ciblé **29 fichiers, 149 tests verts** ; tests Python ciblés (veille PLU, destinations PLU, Gabarit, servitudes, communes) verts sauf **8 échecs identiques sur main** (`test_exigu_fix_1` ×5, `test_simulplu` ×3 — base de test déjà salie), donc préexistants.
- Pas de lint : le front n'a pas de configuration ESLint.
- Aucun calcul ni chiffre servi touché. Seuls changements côté serveur : textes (O1, « Toute l'île »).

## Points à savoir

- **n° 22** (8/9 trimestres) : la fusion des lignes (n° 21) retire la mention en dur « 8 » ; la cause de l'écart reste à examiner en famille C.
- **n° 3** (badge révision Le Tampon / Saint-Benoît) : couvert par **CORRECTION-6 A2**.
- **O1** recouvre en partie **CORRECTION-6 G3** : le texte brut est propre ; la bascule de Pièges et risques vers `source_citation` reste au mandat.
- Les fiches déjà en cache dans la base peuvent garder l'ancien libellé « (EXIGU-FIX-1) » jusqu'à leur prochain recalcul (base en lecture seule, je n'ai rien purgé). La sonde n'en a trouvé aucun sur les 15 fiches lues.
