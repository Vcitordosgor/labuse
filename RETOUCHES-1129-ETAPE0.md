# RETOUCHES-1129 — Étape 0 : classement des remarques du PDF « MINICORRECTIONS » (43 p.)

Dossier : `~/Desktop/labuse-retouches-1129`, branche `fix/retouches-1129` (depuis main `852ef58be`). Aucun code modifié.
Chemins relatifs à `frontend/src/` sauf mention `src/labuse/` (API).

Familles : **A** retouche · **B** question (réponse, pas de code) · **C** bug · **D** vérification de données (rapport) · **E** refonte (maquette d'abord) · **F** texte d'avertissement/source à enlever (2 versions proposées si précision de vérité ; enlevé si décoratif).

| N° | p. | Remarque | Fam. | Fichier(s) |
|---|---|---|---|---|
| 1 | 1 | Un seul indicateur de chargement partout : l'oiseau (aujourd'hui ronds verts, rond barré + case grise, « sur la carte… » à 3 points, ou rien) | A (T1) | `components/States.tsx`, `components/Loading.tsx` + tous les écrans qui chargent |
| 2 | 1 | Pourquoi « révision » partout ? Nouvelle version ? Révision vs modification | B | `components/outils/PluAnnuaire.tsx`, `src/labuse/api/fiche_commune.py` |
| 3 | 1 | Badge « révision » faux (Le Tampon, Saint-Benoît) : doit dire la même chose que la fiche et la vérification de procédure ; explication dans un « i » sur la puce | C | `PluAnnuaire.tsx` + source du badge (API annuaire PLU / radar procédure) |
| 4 | 2 | Au survol / sélection, la pastille « révision » passe au vert ; elle doit rester jaune | A | `PluAnnuaire.tsx` |
| 5 | 2 | Sous-textes des cartes « Télécharger le PLU intégral (.zip) » et « Rechercher dans le PLU » à réécrire | A | `PluAnnuaire.tsx` |
| 6 | 2 | Enlever « lot du 17/09/2025 » de la carte « Rechercher dans le PLU » | F (date de source) | `PluAnnuaire.tsx` |
| 7 | 3 | Bloc dépôt / approbation / modification / « opposabilité SOUS RÉSERVE… » : mieux écrit, déplacé dans un « i » sur la puce révision/modification de la liste | F (vérité : opposabilité sous réserve) | `PluAnnuaire.tsx` l.225-240 |
| 8 | 3 | C'est quoi « GPU » ? « Lot GPU du xxx » est-il utile au client ? | B | `PluAnnuaire.tsx` l.162 |
| 9 | 3 | Enlever « ⚠ Recherche communale… ne vérifie pas, à la parcelle, les prescriptions graphiques, SUP, PPR… » | F (vérité : périmètre de la recherche) | `PluAnnuaire.tsx` l.276 |
| 10 | 3 | Ajouter des exemples cliquables sous la recherche PLU (comme Scan patrimoine) — « qu'en penses-tu ? » | A (+ avis) | `PluAnnuaire.tsx` |
| 11 | 4 | Recherche « cloture » → « Erreur de recherche » | C | `PluAnnuaire.tsx` + route de recherche PLU (API) |
| 12 | 4 | Même espace entre le bouton Retour et le titre de chaque outil | A (T4) | `components/ui/Retour.tsx` + en-tête des outils (`outils/ModulePanel.tsx`…) |
| 13 | 4 | Enlever « Un badge « révision » signale une procédure connue du radar ; son absence ne garantit pas… » | F (vérité : absence ≠ garantie) | `PluAnnuaire.tsx` l.148 |
| 14 | 5 | Permis : enlever « permis autorisés · dernière autorisation intégrée le 30/09/2026 · ⓘ · 695 sans point sur la carte · 1 sans date » | F (fraîcheur + périmètre) | `outils/ModulePanel.tsx` |
| 15 | 5 | « Permis dormants : 0 » (la base en compte 855) | C | `ModulePanel.tsx` + route permis/promesses (API) |
| 16 | 6 | Le segment « Non géocodés » passe sur 2 lignes une fois actif | A | `ModulePanel.tsx` l.1054 |
| 17 | 6 | « Voir les permis » : enlever « dernière autorisation intégrée le 30/09/2026 » | F (fraîcheur) | `ModulePanel.tsx` |
| 18 | 6 | Tableau « Les 24 communes » : pourquoi des « — » ? | B | `outils/Communes.tsx` |
| 19 | 6 | Vérifier que les « i » de colonnes et la légende du tableau sont vrais | D | `Communes.tsx` + API communes |
| 20 | 7 | Sélecteur de commune « Évolution du marché » = liste grise système | A (T2) | `Communes.tsx`, `components/ui/Select.tsx` |
| 21 | 7 | « Évolution du marché » : sous-titre et ligne Périmètre disent presque la même chose → une seule ligne | A | `Communes.tsx` |
| 22 | 7 | Incohérence « 8 trimestres » (sous-titre) / « 9 trimestres affichés » (périmètre, 2024T3→2026T3 = 9 lignes) | C (libellé faux) | `Communes.tsx` |
| 23 | 8 | Marché des annonces (Radar) : le tableau est-il à jour avec les vraies données du Radar ? | D | `outils/RadarMarche.tsx` + API radar |
| 24 | 8 | Enlever « — jamais de fausse précision. » | F (décoratif → enlevé ; le seuil « 5 biens » reste) | `RadarMarche.tsx` l.62, `Communes.tsx` l.361 |
| 25 | 8-9 | Changements de propriétaires (« COMMUNE DU TAMPON → SEDRE » répété) : mieux présenter, sur le modèle des cartes de Scan patrimoine | E | `Communes.tsx` (liste acquisitions) |
| 26 | 10-11 | 5 cas : des noms différents qui mènent à la même société — explique | B | `Communes.tsx` + API acquisitions |
| 27 | 12 | Tuile « Changements de propriétaires (personnes … » : refaire le titre et le sous-texte (tronqués) | A | `Communes.tsx` l.265 |
| 28 | 12 | Scan patrimoine : placeholder « …adresse ou ID » coupé | A | `outils/ScanPatrimoine.tsx` |
| 29 | 13 | Pied du bloc Possession (« ce qu'il possède, pas ce qu'il construit · Périmètre : ce SIREN seul · DGFiP situation 2026 · dépôt de comptes 2025 publié le… ») | F (SIREN seul + fraîcheur) | `ModulePanel.tsx` |
| 30 | 14 | Enlever « Opérations bâties et programmes (Sitadel + sites promoteurs) — indépendant du nombre de parcelles possédées. » | F (redondant → enlevé) | `ScanPatrimoine.tsx` |
| 31 | 14 | Réduire « Opérations sur les parcelles dont ce propriétaire est le PROPRIÉTAIRE FONCIER… pas nécessairement déposées par lui… » | F (vérité : propriétaire ≠ demandeur) | `outils/VeillePromoteurs.tsx` |
| 32 | 14 | Enlever le bouton « ADMIN · COLLECTER SES PROGRAMMES DEPUIS SON SITE » | A | `VeillePromoteurs.tsx` l.236 |
| 33 | 14 | Enlever « — construit ou en cours · Sitadel au 30/09/2026 » | F (fraîcheur) | `VeillePromoteurs.tsx` |
| 34 | 14, 18 | Enlever ou simplifier « Opérations regroupées par PROPRIÉTAIRE FONCIER… Le PÉTITIONNAIRE est celui que Sitadel nomme… » | F (vérité : propriétaire ≠ demandeur) | `src/labuse/api/veille_promoteurs.py` l.46 (texte servi) |
| 35 | 15 | « Programmes publiés sur leur site » : mieux présenter | E | `VeillePromoteurs.tsx` |
| 36 | 15 | Ces programmes sont-ils mis à jour à chaque fois ? | B | `VeillePromoteurs.tsx` + collecte programmes (API) |
| 37 | 16-17 | Filtre « Opérations déposées depuis 12/10/2020 » → 0 opération (3 237 sans filtre) | C | `VeillePromoteurs.tsx` l.100-129 + `veille_promoteurs.py` |
| 38 | 17 | Filtre de date : l'année seulement, pas jour/mois | A | `VeillePromoteurs.tsx` l.285 |
| 39 | 18 | Liste « Commune » de Veille promoteurs grise ; vérifier toutes les listes de l'app | A (T2) | `components/ui/Select.tsx` + 5 `<select>` bruts (TaxeAmenagement, Kanban, DepotAgence, Communes) |
| 40 | 19 | Veille promoteurs : trop d'espace, visuellement pas top | E | `VeillePromoteurs.tsx` |
| 41 | 20 | Scan patrimoine : après une recherche puis retour, les exemples disparaissent | C | `ScanPatrimoine.tsx` l.247 |
| 42 | 21 | « Voir sa frise » sert à quelque chose ? | B | `VeillePromoteurs.tsx` l.387 |
| 43 | 21 | Enlever la frise, garder « Voir son patrimoine », boutons sur une ligne | A (après la réponse 42) | `VeillePromoteurs.tsx` |
| 44 | 22-23 | Assemblage : écran à refaire + ajouter un export (style des exports) | E | `outils/moteurs.tsx` (Assemblage) |
| 45 | 24 | Comparateur : informations utiles ? doublons ? simplifications ? | D | `compare/ComparePanel.tsx` |
| 46 | 24 | Enlever « sourcé : donnée publique · estimé : calcul de LABUSE. Un clic sur une contrainte en affiche le détail. » | F (vérité : provenance des valeurs) | `ComparePanel.tsx` |
| 47 | 24 | Case la plus favorable entièrement teintée de vert au lieu de la puce | A | `ComparePanel.tsx` |
| 48 | 25 | Pièges et risques : pourquoi tant de « Couverture inconnue » ? Ça veut dire quoi ? | B | `outils/blocB.tsx`, `lib/contraintesParcelle.ts` |
| 49 | 25 | Texte « La couche n'est pas démontrée ingérée… l'absence d'alerte ne vaut pas absence réelle. Le certificat d'urbanisme fait foi. » utile ? | F (vérité, protégé) | `blocB.tsx` |
| 50 | 25 | Vérifier le contenu du « i » de Pièges et risques | D | `blocB.tsx` |
| 51 | 26 | « Voir la zone sur la carte » : utile ? montre la bonne zone ou toute la parcelle ? | D | `blocB.tsx` l.72 |
| 52 | 27 | Étude de zone : refaire le visuel des sections (ex. Population) | E | `outils/EtudeZone.tsx` |
| 53 | 27 | Structure d'âge : 20 % puis 0 % partout | C | `EtudeZone.tsx` l.292 + `src/labuse/zone.py` |
| 54 | 28 | Remonter le temps : placeholder « (BW091 » coupé | A | `ModulePanel.tsx` / `ParcelInput.tsx` |
| 55 | 29 | Taxe d'aménagement : vérifier erreurs / doublons | D | `outils/TaxeAmenagement.tsx` |
| 56 | 30 | Tuiles Piscines / Ensoleillement : marge haute ≠ basse | A | `outils/ProspectionSolaire.tsx` |
| 57 | 30 | Mettre Ensoleillement avant Piscines | A | `ProspectionSolaire.tsx` |
| 58 | 30 | Enlever « Toute l'île ou une commune — le compte est à côté. » | F (décoratif → enlevé) | `ProspectionSolaire.tsx` l.167 |
| 59 | 30 | Liste des parcelles : enlever « Fiche », garder la flèche | A | `ProspectionSolaire.tsx` |
| 60 | 30 | Enlever « Source unique fusionnée FLAIR ∪ CoSIA (IGN 20 cm…) · propriétaire DGFiP » | F (source) | `ProspectionSolaire.tsx` |
| 61 | 30 | Sous-titre « Les toits bien exposés, les piscines à équiper. » à reformuler (piscines existantes) | A | `outils/registry.ts` |
| 62 | 31 | Ensoleillement : titres de tuiles sur une ligne si la place le permet | A | `ProspectionSolaire.tsx` |
| 63 | 32 | Blocs : enlever « 4 864 blocs publics masqués · dernier millésime DGFiP 2026 · blocs calculés le 07/09/2026 » | F (blocs publics masqués + fraîcheur, protégés) | `outils/Blocs.tsx` l.284 |
| 64 | 32 | Blocs : « Parcelles reliées à 0,5 m… droits des cotitulaires restent à vérifier » dans un « i » | F (vérité) | `Blocs.tsx` |
| 65 | 33 | Liste commune de Blocs grise | A (T2) | `Blocs.tsx`, `ui/Select.tsx` |
| 66 | 34 | Blocs : certaines parcelles ne sont pas cochables | C | `Blocs.tsx` l.77 |
| 67 | 34 | Ligne de parcelle sur 2 lignes (IDU · terrain / plancher restant) peu claire | A | `Blocs.tsx` |
| 68 | 34 | Les puces de zones (Acu, Ncu, U4b) disent-elles vrai ? | D | `Blocs.tsx` + API blocs |
| 69 | 35 | « Inclure les propriétaires publics et parapublics » intégré aux filtres, sur une ligne, avec un fond | A | `Blocs.tsx` |
| 70 | 36 | Successions à venir : liste grise | A (T2) | `outils/Successions.tsx` |
| 71 | 36 | Un seul libellé « Toute l'île » (aujourd'hui aussi « Île entière », « Toutes les communes », « Toutes ») | A (T3) | `Communes.tsx`, `moteurs.tsx`, `ModulePanel.tsx`, `FiltreLabuse.tsx`, `RadarEcran.tsx`, `VeillePromoteurs.tsx`, `ParcoursProjet.tsx`, `lib/strings.ts`… |
| 72 | 37 | Successions : texte d'en-tête trop long, à simplifier | F (fraîcheur RNE + « ne permettent de confirmer ni une succession… ») | `Successions.tsx` l.65-90, `src/labuse/api/modules.py` l.1522 |
| 73 | 37 | Filtres de l'Analyse (Communes, Le terrain, Affiner, Le propriétaire) : enlever les « i » | F (je relis chaque « i » : décoratif → enlevé) | `panel/FiltreLabuse.tsx`, `panel/FiltreFacettes.tsx` |
| 74 | 38 | Enlever les champs Dénomination et SIREN | A | `FiltreLabuse.tsx` l.606-700 |
| 75 | 38 | Enlever « Tri factuel — sans analyse » | F (dit que la liste n'est pas notée) | `panel/LeftPanel.tsx` l.254 |
| 76 | 38 | Bouton « Trier par surface » trop gros | A | `panel/ResultsSection.tsx` |
| 77 | 39 | Analyse LABUSE : « 0 parcelles analysées · mise à jour… » longtemps — pourquoi ? | C | `analyse/AnalyseScenario.tsx` l.350 + route de comptage (API) |
| 78 | 40 | Parcours Analyse : voir directement les parcelles, Bonne / À étudier en bouton de filtre, garder la bande de répartition | E | `AnalyseScenario.tsx`, `ResultsSection.tsx` |
| 79 | 41 | Remonter le temps : ordre 2025 en haut → 1950 en bas | A | `map/basemaps.ts`, `map/MapToolbar.tsx` |
| 80 | 41 | Relief : « Terrain IGN · LiDAR HD selon couverture · bâtiments BD TOPO visibles à partir du zoom 15 » → simplifier ou « i » | F (source) | `MapToolbar.tsx` |
| 81 | 42 | Altitude : « 1 020 m » (sans NGR ni décimale) + « i » « altitude officielle, Nivellement Général de La Réunion » | A | `map/MapView.tsx` l.2053 |
| 82 | 42 | Altitude : supprimer l'étiquette en double en bas de la carte | A | `MapView.tsx` |
| 83 | 43 | Copilote : « Écrivez comme à un collègue… » → « Comment puis-je vous aider aujourd'hui ? » | A | `copilote/CopiloteView.tsx` l.269 |
| 84 | 43 | Copilote : centrer le texte verticalement dans la case | A | `CopiloteView.tsx` |
| 85 | 43 | CRM : chevron du menu « Déplacer » coupé | A | `crm/DeplacerMenu.tsx`, `crm/Kanban.tsx` |
| 86 | 43 | « COMPTE » → « Mail » | A | `header/Header.tsx` l.681 |

## Constat hors remarque (vu sur une capture, non signalé)

| N° | p. | Constat | Fam. proposée | Fichier |
|---|---|---|---|---|
| O1 | 25 | Le bloc « Procédure PLU en cours » de Pièges et risques affiche du texte interne au client : « FIX-13 LOT 2 : débat sur les orientations du PADD NON TROUVÉ… LABUSE ne certifie PAS… » | A/F (retirer la référence interne, garder le fait daté) | `blocB.tsx` + texte servi par l'API radar procédure |

## Totaux

86 remarques : A 35 (dont les 4 chantiers transverses T1-T4 et l'altitude) · B 7 · C 9 · D 7 · E 6 · F 22 · plus 1 constat.

## Points où je ne suis pas sûr du classement

- **43** (enlever la frise) : la frise porte « Permis qu'elle a déposés (pétitionnaire) : 0 », ce qui distingue le propriétaire du demandeur. Je propose de garder cette ligne sur la carte et d'enlever le reste.
- **74** (champs Dénomination / SIREN) : c'est un retrait de filtres, pas seulement un retrait de texte. Je l'ai classé A parce que tu le demandes explicitement.
- **38** (filtre à l'année) : changement de contrôle (année → 1er janvier) ; aucun calcul, classé A.
- **53, 77** (structure d'âge, Analyse à 0) : si la cause est dans un calcul (pondération IRIS, moteur d'analyse), ARRÊT sur ce point avec l'explication, comme demandé.
