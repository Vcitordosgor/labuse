# Maquette v9 — fiche parcelle, fiche commune, menu Outils, page Études

Validée par Vic le 10/12/2026, section par section. Ce dossier fait foi pour la construction.

- `planches/` : les 24 planches (fichiers `.dc.html`, le balisage est du HTML simple entre `<x-dc>` et `</x-dc>`).
- `captures/` : une image par planche, même nom. C'est le rendu attendu.
- Largeur du panneau : 384 px utiles (planches de 432 px avec 24 px de marge).

Les valeurs des planches sont celles d'exemples (97415000CP1578 à Saint-Paul, Cilaos). **Aucune ne doit être écrite en dur.** Une donnée que l'API ne renvoie pas n'est pas affichée.

## 1. Règles communes aux deux fiches

1. **Un fait, une seule place.** Aucune valeur répétée dans la même fiche (titre de section, bandeau, case, ligne). Les bandeaux verts de résumé en tête de section sont supprimés.
2. **Aucune information perdue.** Ce qui sort d'une section va dans une autre (liste au §2) ou dans un repli.
3. **Aucun texte tronqué.** Section fermée = titre sur une ligne, une seule information courte dessous (planche `Sections-fermees`).
4. **Liens vers un outil : une seule forme.** Titre « Aller plus loin », puis une case entourée de vert par outil, pleine largeur : nom, une ligne d'explication, flèche. Jamais de grille grise, jamais d'autre style.
5. **Sources** : une seule ligne discrète en bas de section, pas une source sous chaque case. Aucun identifiant de run, aucune date de mise à jour des données (les dates des documents officiels restent).
6. **Sigles écrits en entier** suivis du sigle (ZFANG, FRR, ORT, PVD…).
7. **« Sans objet »** : regroupé dans un repli « N vérifications sans objet » en bas de section.
8. **« Non vérifié »** : bloc hachuré orange, une ligne par sujet avec sa raison.
9. DA existante de l'app et composants partagés. Aucune couleur nouvelle.

## 2. Fiche parcelle

Ordre : en-tête, 9 sections, pied.

### En-tête (planche `En-tete`)
- Inchangé : logos, identifiant, adresse, secteur, cloche, loupe, croix, icônes de copie.
- Six cases, dans cet ordre : Surface (au cadastre) · Zone · **Bâti** (surface bâtie + nombre de bâtiments, ou « Nu ») · Pente · Pièges et risques · SDP restante. **Exposition quitte l'en-tête.**
- Plus de « i » dans les cases. Plus de nom de source dans les cases. Plus de texte coupé.
- Boutons : « Analyse LABUSE » prend la place restante, « Copilote » à la largeur de son mot, **nouveau bouton « 3D »** en contour vert. Il ouvre le même menu que le bouton 3D de la carte (Aucun 2D / Relief seul / Relief + bâtiments).

### Sections (une planche chacune)
1. **Identité** (`Main` = propriétaire non identifié, `Identite-connu` = société). La ligne « Groupe : Personne morale — fichier DGFiP » n'apparaît que s'il y a un vrai nom de groupe. La phrase orange sur le classement est retirée. Outils : Scan patrimoine, Courrier (propriétaire connu) ; demande au service de la publicité foncière (non identifié).
2. **Terrain et bâti** (`Terrain`) : fusion de Terrain et de Bâti. Surface du cadastre en grand ; surface mesurée dessous avec l'écart, en orange seulement au-dessus de 5 %. Exposition avec boussole. Deux pentes nommées (surface, et « sur cet axe »). Couverture de la parcelle en barre, îlot sur une ligne à part. Bâtiment : coupe avec faîtage et égout. Outil : Remonter le temps.
3. **Réseaux et desserte** (`Reseaux`) : quatre lignes d'état (eau et électricité, assainissement, fibre, voie publique), transports, solaire, contacts.
4. **Urbanisme** (`Urbanisme`) : carte de zone, bloc orange si PLU en révision, règles sur deux colonnes avec l'article sous chacune, destinations en barre, mixité en une phrase, préemption. Outils : Certificat d'urbanisme (voir §6), Annuaire PLU.
5. **Risques et environnement** (`Risques`) : aléa en carte orange, bassin versant, catastrophes naturelles en repli, bloc « Non vérifié ». Outil : État des risques (ERP), en plus de l'icône de l'en-tête.
6. **Fiscalité et dispositifs** (`Fiscalite`) : dispositifs en liste, « Non concernée » sur une ligne, taxes et taux en un bloc. FRR en partie : « position de la parcelle non déterminée ». Outil : Taxe d'aménagement.
7. **Marché** (`Marche`) : prix autour de la parcelle, valeur du terrain, écart avec la commune, bloc commune, **permis de construire** (venus de Quartier). Outils : Marché de la commune, Permis de la commune, Estimer.
8. **Quartier** (`Quartier`) : distances, carreau de 200 m, parc social. **Plus de bloc « dans un rayon de X km »** : la fiche ne lance plus ce calcul, elle renvoie vers l'outil. Outils : Étude de zone, Fiche commune.
9. **Potentiel** (`Potentiel`) : SDP restante et part consommée, marge en hauteur, gabarit (schéma, zone d'implantation, légende), prix de sortie, repli « Comment c'est calculé ». Outils : Étude de faisabilité, Gabarit réglementaire, Densifier l'existant, Calculette foncière, Assemblage.

### Déplacements entre sections
| Information | Avant | Après |
|---|---|---|
| Surface de la parcelle | Urbanisme, Potentiel | Terrain et bâti |
| Zones humides | Urbanisme | Risques (« Non vérifié ») |
| SDP consommée | Urbanisme | Potentiel |
| Droit de préemption, clause de logements sociaux | Risques | Urbanisme |
| Friche « sans objet » | Risques | repli sans objet |
| Fibre | Transports | Raccordements |
| Permis de construire | Quartier | Marché |
| Potentiel foncier Région, zone d'activité « hors » | Marché | repli sans objet |
| Hauteur 12 m, emprise | Potentiel (Gabarit) | Urbanisme seulement |

### Pied (planche `Pied`)
« + CRM », « + Projet », « Dossier de la parcelle » (PDF) en case verte, l'avertissement une seule fois (retiré d'Urbanisme), « Signaler une erreur » en lien discret. Les cinq autres outils du pied partent dans les sections.

## 3. Fiche commune (planches `C-…`)

- **En-tête** : nom, intercommunalité et code dessous. Six cases : Habitants · Surface (parcelles dessous) · Prix ancien · Permis par an · PLU (court) · Part en PPR. Pas de case vide : la tendance sur 12 mois s'affiche sous le prix quand elle existe.
- **Huit sections** : Mairie et intercommunalité · Population et logement · **Marché** (fusion de Prix et d'Activité) · Permis de construire · Foncier et rareté · Urbanisme · Fiscalité et dispositifs · Risques et contraintes.
- Les quatre raccourcis du haut partent en « Aller plus loin » : Étude de zone (Population), Outil Communes (Marché), Permis de la commune (Permis), Annuaire PLU (Urbanisme).
- La vacance par quartier va dans Population. La ligne « Neuf inféré sur la parcelle » est retirée.
- Sections fermées : même règle que la fiche parcelle.

## 4. Menu Outils et page Études (planches `N-Outils`, `N-Etudes`)

Règle : **chaque chose à un seul endroit.**

- **Études** remplace « Docs » dans le menu de gauche. On part d'une parcelle, on repart avec un document.
  - En tête : Étude de faisabilité, Gabarit réglementaire.
  - Puis : Estimer un bien, Bilan promoteur, Dossier de la parcelle, Certificat d'urbanisme, Brief apporteur, Pré-dossier PC.
  - En bas : « Mes documents », la liste des documents déjà produits.
- **Outils** : 14 outils en trois familles, dans cet ordre.
  - Le secteur : Annuaire PLU, Permis, Communes, Étude de zone.
  - Sur une parcelle : Pièges et risques, Remonter le temps, Comparer des parcelles, Assemblage, Taxe d'aménagement, Courrier propriétaire.
  - Prospecter : Scan patrimoine, Unités foncières, Successions à venir, Solaire et piscines.
- Renommages, partout dans l'app : Blocs fonciers → **Unités foncières** · Prospection solaire → **Solaire et piscines** · PLU → **Annuaire PLU** · Bilan → **Bilan promoteur** · Apporteur → **Brief apporteur**. Les autres noms ne changent pas.
- Un outil garde son bouton « Exporter en PDF », mais n'a pas de carte dans Études.

## 5. Points à vérifier dans les données (à lister dans le rapport, sans les corriger sauf si trivial)

1. Identité : société « propriétaire depuis 2019 » mais « créée en 2020 ».
2. Emprise : « non précisée au règlement » (Urbanisme) et « Non réglementé » (Gabarit) : un seul libellé.
3. Prix du neuf : 4 730 €/m² (Potentiel) et ≈ 4 745 €/m² (Marché) : dire le périmètre de chacun.
4. Valeur du terrain « ≈ 75 000 – 150 000 € » pour 378 m² à 287 €/m² : d'où vient la largeur ?
5. Commune : SRU « 3 % » en en-tête et « 2,95 % » en section ; 65 logements sociaux (inventaire) et 62 (répertoire) ; 8 240 ha et 8 241 ha.
6. Outil Pièges et risques : montre-t-il plus que la section Risques ? Si oui, proposer de l'ajouter en « Aller plus loin ».
7. « 1 terrain classé opportunité » dans la fiche commune : laissé, Vic tranchera.

## 6. Hors de cette construction

- **Certificat d'urbanisme** : la case et la carte sont dessinées, mais l'étude elle-même (formulaire officiel pré-rempli) est un mandat à part. D'ici là, ne pas afficher de case qui ne mène nulle part.
- Mentions « bâtiment postérieur au survol » et « hauteur possiblement périmée » dans Bâti : en attente d'une vérification des sources.
- Canalisations de matières dangereuses et préemption des espaces naturels : en attente d'une vérification des sources.
