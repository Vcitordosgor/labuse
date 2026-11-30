# RETOUCHES-1129 — bilan des 86 retours + O1

Branche `fix/retouches-1129` (commits locaux, rien poussé, rien fusionné dans main). Base `labuse` en lecture seule.
Rapports : [étape 0](RETOUCHES-1129-ETAPE0.md) · [A](RETOUCHES-1129-FAMILLE-A.md) · [B](RETOUCHES-1129-FAMILLE-B.md) · [C](RETOUCHES-1129-FAMILLE-C.md) · [D](RETOUCHES-1129-FAMILLE-D.md) · [E](RETOUCHES-1129-FAMILLE-E.md) · [F](RETOUCHES-1129-FAMILLE-F.md).

| N° | Famille | Retour | État |
|---|---|---|---|
| 1 | A | Un seul indicateur de chargement partout : l'oiseau (aujourd'hui ronds verts, rond barré + case grise, « sur la carte… » à 3 points, ou rien) | Fait (A) |
| 2 | B | Pourquoi « révision » partout ? Nouvelle version ? Révision vs modification | Répondu avec preuve (B) |
| 3 | C | Badge « révision » faux (Le Tampon, Saint-Benoît) : doit dire la même chose que la fiche et la vérification de procédure ; explication dans un « i » sur la puce | Couvert par CORRECTION-6 A2 (une seule source : le radar) |
| 4 | A | Au survol / sélection, la pastille « révision » passe au vert ; elle doit rester jaune | Fait (A) |
| 5 | A | Sous-textes des cartes « Télécharger le PLU intégral (.zip) » et « Rechercher dans le PLU » à réécrire | Fait (A) |
| 6 | F | Enlever « lot du 17/09/2025 » de la carte « Rechercher dans le PLU » | Fait (F) |
| 7 | F | Bloc dépôt / approbation / modification / « opposabilité SOUS RÉSERVE… » : mieux écrit, déplacé dans un « i » sur la puce révision/modification de la liste | Fait (F, version B : « i » sur la pastille et dans l’en-tête) |
| 8 | B | C'est quoi « GPU » ? « Lot GPU du xxx » est-il utile au client ? | Répondu avec preuve (B) |
| 9 | F | Enlever « ⚠ Recherche communale… ne vérifie pas, à la parcelle, les prescriptions graphiques, SUP, PPR… » | Fait (F) |
| 10 | A | Ajouter des exemples cliquables sous la recherche PLU (comme Scan patrimoine) — « qu'en penses-tu ? » | Fait (A) |
| 11 | C | Recherche « cloture » → « Erreur de recherche » | Corrigé (C) |
| 12 | A | Même espace entre le bouton Retour et le titre de chaque outil | Fait (A) |
| 13 | F | Enlever « Un badge « révision » signale une procédure connue du radar ; son absence ne garantit pas… » | Fait (F) |
| 14 | F | Permis : enlever « permis autorisés · dernière autorisation intégrée le 30/09/2026 · ⓘ · 695 sans point sur la carte · 1 sans date » | Fait (F) |
| 15 | C | « Permis dormants : 0 » (la base en compte 855) | Corrigé (C) |
| 16 | A | Le segment « Non géocodés » passe sur 2 lignes une fois actif | Fait (A) |
| 17 | F | « Voir les permis » : enlever « dernière autorisation intégrée le 30/09/2026 » | Fait (F) |
| 18 | B | Tableau « Les 24 communes » : pourquoi des « — » ? | Répondu avec preuve (B) |
| 19 | D | Vérifier que les « i » de colonnes et la légende du tableau sont vrais | Vérifié ; « i » et légende complétés — chiffre gardé (pèse dans le classement composite) |
| 20 | A | Sélecteur de commune « Évolution du marché » = liste grise système | Fait (A) |
| 21 | A | « Évolution du marché » : sous-titre et ligne Périmètre disent presque la même chose → une seule ligne | Fait (A) |
| 22 | C | Incohérence « 8 trimestres » (sous-titre) / « 9 trimestres affichés » (périmètre, 2024T3→2026T3 = 9 lignes) | Corrigé (C) |
| 23 | D | Marché des annonces (Radar) : le tableau est-il à jour avec les vraies données du Radar ? | Vérifié puis corrigé : Actives 164 → 200, €/m² sur annonces en vente (mesuré) |
| 24 | F | Enlever « — jamais de fausse précision. » | Fait (F) |
| 25 | E | Changements de propriétaires (« COMMUNE DU TAMPON → SEDRE » répété) : mieux présenter, sur le modèle des cartes de Scan patrimoine | Refondu (E) : maquette + code |
| 26 | B | 5 cas : des noms différents qui mènent à la même société — explique | Répondu avec preuve (B) |
| 27 | A | Tuile « Changements de propriétaires (personnes … » : refaire le titre et le sous-texte (tronqués) | Fait (A) |
| 28 | A | Scan patrimoine : placeholder « …adresse ou ID » coupé | Fait (A) |
| 29 | F | Pied du bloc Possession (« ce qu'il possède, pas ce qu'il construit · Périmètre : ce SIREN seul · DGFiP situation 2026 · dépôt de comptes 2025 publié le… ») | Fait (F) |
| 30 | F | Enlever « Opérations bâties et programmes (Sitadel + sites promoteurs) — indépendant du nombre de parcelles possédées. » | Fait (F) |
| 31 | F | Réduire « Opérations sur les parcelles dont ce propriétaire est le PROPRIÉTAIRE FONCIER… pas nécessairement déposées par lui… » | Fait (F) |
| 32 | A | Enlever le bouton « ADMIN · COLLECTER SES PROGRAMMES DEPUIS SON SITE » | Fait (A) |
| 33 | F | Enlever « — construit ou en cours · Sitadel au 30/09/2026 » | Fait (F) |
| 34 | F | Enlever ou simplifier « Opérations regroupées par PROPRIÉTAIRE FONCIER… Le PÉTITIONNAIRE est celui que Sitadel nomme… » | Fait (F) |
| 35 | E | « Programmes publiés sur leur site » : mieux présenter | Refondu (E) : maquette + code |
| 36 | B | Ces programmes sont-ils mis à jour à chaque fois ? | Répondu avec preuve (B) |
| 37 | C | Filtre « Opérations déposées depuis 12/10/2020 » → 0 opération (3 237 sans filtre) | Corrigé (C) |
| 38 | A | Filtre de date : l'année seulement, pas jour/mois | Fait (A) |
| 39 | A | Liste « Commune » de Veille promoteurs grise ; vérifier toutes les listes de l'app | Fait (A) |
| 40 | E | Veille promoteurs : trop d'espace, visuellement pas top | Refondu (E) : maquette + code |
| 41 | C | Scan patrimoine : après une recherche puis retour, les exemples disparaissent | Corrigé (C) |
| 42 | B | « Voir sa frise » sert à quelque chose ? | Répondu avec preuve (B) |
| 43 | A | Enlever la frise, garder « Voir son patrimoine », boutons sur une ligne | Fait (A) |
| 44 | E | Assemblage : écran à refaire + ajouter un export (style des exports) | Refondu (E) : maquette + code |
| 45 | D | Comparateur : informations utiles ? doublons ? simplifications ? | Vérifié (D) puis refondu (E) |
| 46 | F | Enlever « sourcé : donnée publique · estimé : calcul de LABUSE. Un clic sur une contrainte en affiche le détail. » | Fait (F) |
| 47 | A | Case la plus favorable entièrement teintée de vert au lieu de la puce | Fait (A) |
| 48 | B | Pièges et risques : pourquoi tant de « Couverture inconnue » ? Ça veut dire quoi ? | Répondu (B) puis corrigé (C, avec ton accord) |
| 49 | F | Texte « La couche n'est pas démontrée ingérée… l'absence d'alerte ne vaut pas absence réelle. Le certificat d'urbanisme fait foi. » utile ? | Fait (F) |
| 50 | D | Vérifier le contenu du « i » de Pièges et risques | Vérifié et appliqué (D) |
| 51 | D | « Voir la zone sur la carte » : utile ? montre la bonne zone ou toute la parcelle ? | Vérifié et appliqué (D) |
| 52 | E | Étude de zone : refaire le visuel des sections (ex. Population) | Refondu (E) : maquette + code |
| 53 | C | Structure d'âge : 20 % puis 0 % partout | Corrigé après ton accord (ARRÊT levé) |
| 54 | A | Remonter le temps : placeholder « (BW091 » coupé | Fait (A) |
| 55 | D | Taxe d'aménagement : vérifier erreurs / doublons | Vérifié et appliqué (D) |
| 56 | A | Tuiles Piscines / Ensoleillement : marge haute ≠ basse | Fait (A) |
| 57 | A | Mettre Ensoleillement avant Piscines | Fait (A) |
| 58 | F | Enlever « Toute l'île ou une commune — le compte est à côté. » | Fait (F) |
| 59 | A | Liste des parcelles : enlever « Fiche », garder la flèche | Fait (A) |
| 60 | F | Enlever « Source unique fusionnée FLAIR ∪ CoSIA (IGN 20 cm…) · propriétaire DGFiP » | Fait (F) |
| 61 | A | Sous-titre « Les toits bien exposés, les piscines à équiper. » à reformuler (piscines existantes) | Fait (A) |
| 62 | A | Ensoleillement : titres de tuiles sur une ligne si la place le permet | Essayé puis laissé tel quel (ta consigne : « si trop grand on garde ») |
| 63 | F | Blocs : enlever « 4 864 blocs publics masqués · dernier millésime DGFiP 2026 · blocs calculés le 07/09/2026 » | Fait (F) |
| 64 | F | Blocs : « Parcelles reliées à 0,5 m… droits des cotitulaires restent à vérifier » dans un « i » | Fait (F) |
| 65 | A | Liste commune de Blocs grise | Fait (A) |
| 66 | C | Blocs : certaines parcelles ne sont pas cochables | Corrigé (C) |
| 67 | A | Ligne de parcelle sur 2 lignes (IDU · terrain / plancher restant) peu claire | Fait (A) |
| 68 | D | Les puces de zones (Acu, Ncu, U4b) disent-elles vrai ? | Vérifié et appliqué (D) |
| 69 | A | « Inclure les propriétaires publics et parapublics » intégré aux filtres, sur une ligne, avec un fond | Fait (A) |
| 70 | A | Successions à venir : liste grise | Fait (A) |
| 71 | A | Un seul libellé « Toute l'île » (aujourd'hui aussi « Île entière », « Toutes les communes », « Toutes ») | Fait (A) |
| 72 | F | Successions : texte d'en-tête trop long, à simplifier | Fait (F) |
| 73 | F | Filtres de l'Analyse (Communes, Le terrain, Affiner, Le propriétaire) : enlever les « i » | Fait (F) |
| 74 | A | Enlever les champs Dénomination et SIREN | Fait (A) |
| 75 | F | Enlever « Tri factuel — sans analyse » | Fait (F) |
| 76 | A | Bouton « Trier par surface » trop gros | Fait (A) |
| 77 | C | Analyse LABUSE : « 0 parcelles analysées · mise à jour… » longtemps — pourquoi ? | Corrigé (C) |
| 78 | E | Parcours Analyse : voir directement les parcelles, Bonne / À étudier en bouton de filtre, garder la bande de répartition | Refondu (E) : maquette + code |
| 79 | A | Remonter le temps : ordre 2025 en haut → 1950 en bas | Fait (A) |
| 80 | F | Relief : « Terrain IGN · LiDAR HD selon couverture · bâtiments BD TOPO visibles à partir du zoom 15 » → simplifier ou « i » | Fait (F) |
| 81 | A | Altitude : « 1 020 m » (sans NGR ni décimale) + « i » « altitude officielle, Nivellement Général de La Réunion » | Fait (A) |
| 82 | A | Altitude : supprimer l'étiquette en double en bas de la carte | Fait (A) |
| 83 | A | Copilote : « Écrivez comme à un collègue… » → « Comment puis-je vous aider aujourd'hui ? » | Fait (A) |
| 84 | A | Copilote : centrer le texte verticalement dans la case | Fait (A) |
| 85 | A | CRM : chevron du menu « Déplacer » coupé | Fait (A) |
| 86 | A | « COMPTE » → « Mail » | Fait (A) |
| O1 | A/F | Le bloc « Procédure PLU en cours » de Pièges et risques affiche du texte interne au client : « FIX-13 LOT 2 : débat sur les orientations du PADD NON TROUVÉ… LABUSE ne certifie PAS… » | Fait (A) |

**Ouvert, à ta décision** : rien n'est en attente de code. Un seul choix reste possible : retirer les permis
annulés du compte « Permis (5 ans) » (n° 19). Cela changerait le classement composite des communes, donc je ne l'ai pas fait.

**Préexistant, non touché** : `test_nu5_fix_1::test_bf1_garde_disparue_sur_toutes_les_routes` (Apporteur : nom de société ; Financier : 404),
ainsi que `test_exigu_fix_1` ×5 et `test_simulplu` ×3, rouges sur main.
