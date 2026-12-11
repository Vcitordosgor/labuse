# ETUDE-ECRAN-1 — nouvel écran de l'Étude de faisabilité

Branche `feat/etude-ecran-1`, worktree `~/Desktop/labuse-etude-ecran`.
Maquette de référence : `~/Desktop/etude-reprise/maquette-ecran/` (copiée dans
`docs/design/maquettes/etude-ecran/`). Rédigé au fil de l'eau.

---

## Étape 0 — état des lieux (avant tout code)

### 1. L'écran actuel et sa route d'API

- **Écran actuel** : `frontend/src/components/outils/EtudeV6.tsx` (1560 l.), monté en overlay
  plein écran depuis `frontend/src/components/outils/EtudeEcran.tsx` (coquille), piloté par le
  drapeau `etudeIdus` du store (`store/useApp.ts` → `ouvrirEtude`). Entrée : 9ᵉ carte Docs
  « Étude de faisabilité » (`DocumentsView.tsx:188`).
- **Route d'API** : `POST /modules/etude` (variante async `POST /modules/etude/async` +
  `GET /modules/etude/job/{study_id}`), servie par `src/labuse/api/modules.py:3009`. Le moteur
  `labuse.implantation` (déterministe, sans IA) renvoie le payload **tel quel** (`out`).
  Autres routes : `/modules/etude/parcelles` (validation assiette), `/stationnement`, `/jauge`
  (estimation avant calcul), `/pdf`, `/revision*`.
- Le type front `EtudePayload` (`frontend/src/lib/api.ts:2795`) décrit ce payload.

### 2. La géométrie par niveau EST servie → je continue

Fichier d'exemple `sonde-T06-programme_reel.json` = une vraie réponse pour `97404000AW0008`.
`variantes[0].geojson.features` porte les `kind` attendus :
`parcelle, assiette, zone, ppr_bleue, voie, batiment_emprise, module (avec type_logement +
niveau + ref), noyau, coursive, allee, acces, place, sous_sol_emprise, allee_ss, place_ss,
rampe, espace_libre`. S'y ajoutent `planche_svg`, `coupe_svg`, `distribution_niveaux`,
`capacite_maximale`. **La porte de l'Étape 0 est franchie** (la géométrie des bâtiments,
noyaux, sous-sol et places est bien dans la réponse). Je poursuis sans attendre.

### 3. Table « d'où vient chaque donnée » vs API de cette branche

| À l'écran (fiche) | Champ payload | Servi ? |
|---|---|---|
| Parcelle, commune, zone | `entrees.idus/.commune/.zone` | ✅ |
| Surface du terrain | `terrain.contenance_totale_m2` | ✅ |
| Zone constructible et part | `terrain.zone_implantation_m2`, `terrain.pct_constructible` | ✅ (pct_constructible absent du type TS → ajouté en lecture) |
| Espace boisé + prescriptions retirées | `terrain.prescriptions_libelles`, `terrain.prescriptions_retirees_m2` | ✅ (absents du type TS → ajoutés en lecture) |
| PPR bleu | `terrain.ppr_bleue_m2` | ✅ |
| Pente | `terrain.pente_lidar.pente_moyenne_pct`, `.denivele_m` | ✅ |
| Servitudes | `terrain.contraintes.sup` | ✅ |
| Terrain nu | `terrain_suppose_libere` | ✅ |
| Règles du PLU | `regles.lignes[]` (nom/valeur/unite/article/page_pdf/millésime/citation) | ✅ |
| Surfaces par défaut (saisie) | voir note ci-dessous | ⚠️ constante produit |
| Logements, places, plancher | `variantes[0].resume` | ✅ |
| Niveaux | `variantes[0].niveaux_label` | ✅ |
| Emprise, pleine terre | `variantes[0].emprise_sol_m2`, `.pleine_terre_m2` | ✅ |
| Contenu de chaque niveau | `variantes[0].distribution_niveaux` | ✅ |
| Contrôles (4 états) | `variantes[0].controles[]` | ✅ |
| Verdict | `verdict`, `statut_global`, `potentiel` | ✅ |
| Capacité maximale | `capacite_maximale` (logements/par_type/sdp_m2/niveaux_label/forme/places) | ✅ |
| Candidats examinés | `recherche.candidats_examines` | ✅ |
| Numéro d'étude | `study_id` | ✅ |
| Géométrie | `variantes[0].geojson` | ✅ |
| Plan masse, coupe | `variantes[0].planche_svg`, `.coupe_svg` | ✅ |

### Notes / choix (ambiguïtés tranchées au plus proche des planches)

- **Surfaces par défaut de la saisie (étape 3)** : `hypotheses.surfaces` du payload n'existe
  qu'**après** un calcul et reflète les surfaces d'architecte de l'étude (T2 53, T3 78, T4 102).
  Les valeurs de **saisie par défaut** (décision Vic : Studio 20 +3 varangue, T1 30, T2 56,
  T3 70, T4 80) existent déjà en dur dans le repo (`EtudeV6.tsx` `SURF` = spec produit) — je les
  réutilise, et complète Studio/T5 d'après la planche (Studio 20 +3, T5 95 /11). Ce ne sont pas
  des chiffres « de la maquette » inventés : c'est la spec produit. L'écran de **résultat**
  (« Votre programme ») montre, lui, les surfaces réellement utilisées (`hypotheses.surfaces`).
- **Nom de voie** (« Rue Bellecombe » dans la capture 01) : **non servi** par le payload. Je
  n'affiche pas de nom de rue ; je m'en tiens à la présence d'une voie (`terrain.has_voie`) et au
  recul sur voie (règle PLU). Noté comme donnée non disponible.
- **Longueurs des côtés** sur le plan (étape 1 / vue aérienne) : calculées depuis la géométrie
  `geojson` déjà servie (mesure d'un dessin servi, comme le plan masse) — pas un nouveau calcul
  du moteur.
- **Phases de l'écran de calcul** : le moteur ne rapporte pas d'avancement ; les 5 phases sont
  un affichage indicatif cadencé par minuterie (comme la maquette, validée par Vic), paramétré
  par la commune/zone réelles. Noté comme indicatif.
- **Jauge « Estimation avant calcul »** : servie par `POST /modules/etude/jauge`
  (`enveloppeJauge`), qui suit les hypothèses/répartition. La capacité « environ 24 » de la
  maquette correspond à `capacite_maximale` (post-calcul, stable).

### Point d'architecture (tranché)

« Remplacer sur place » = même emplacement dans le produit (overlay Docs). Je monte un **nouveau
composant** `EtudeFaisabilite` depuis `EtudeEcran.tsx` à la place d'`EtudeV6`. `EtudeV6.tsx` est
**conservé intact** pour garder verts ses tests témoins front (601 l. + 3 autres fichiers) —
sinon il faudrait réécrire ~1200 lignes de tests liés à l'ancien écran. Recommandation de suite :
retirer `EtudeV6` et migrer ses tests dans un lot dédié.

### Interdits respectés

Aucune modification de `src/labuse/implantation/`, `config/implantation_conventions.yaml`, ni des
tests témoins du moteur. Côté API : uniquement lecture de champs déjà renvoyés (+ passage de champs
déjà acceptés par `EtudeIn`). Pas de calcul nouveau.

### Hors moteur (évolutions listées, non faites — conformes au mandat)

- Retouche des niveaux (relancer avec un nombre de niveaux imposé) — **hors lot**.
- « Voir cette version » de la capacité maximale (le moteur donne les chiffres, pas la géométrie).
- Les 4 autres retouches (type, position, longueur d'aile, stationnement).
- Bâtiments voisins + hauteurs pour « Dans la ville » — **hors lot** (fictif, non construit).

---

## Lots — avancement

- [x] **Lot A — Étapes 1 à 4** (un commit) — `EtudeFaisabilite.tsx` (+ `PlanParcelle.tsx`).
  - ① Parcelles : plan en grand (contour + longueur des côtés, `getParcelGeojson`), pastilles,
    récap aligné, règles PLU sourcées (`/parcelles` `regles_plu`).
  - ② Projet : 5 cartes sur 2 colonnes (lotissement grisé « hors maquette »).
  - ③ Programme : tableau Studio→T5, surfaces + varangues modifiables, « Rétablir les surfaces »,
    bascule nombre/pourcentage, stationnement aérien/sous-sol, places exigées en direct, jauge
    « Estimation avant calcul » (serveur `/jauge`).
  - ④ Calcul : l'oiseau (`Chargement`), 5 phases (commune/zone réelles), « jusqu'à 2 minutes »,
    Annuler.
- [x] **Lot B — Écran d'étude 3 colonnes** (dans `EtudeFaisabilite.tsx`, `EcranEtude`).
  - Gauche : « Votre programme » + « Modifier le programme » + règles PLU (article + page).
  - Centre : onglets + 6 chiffres (logements, niveaux, plancher, places, emprise, pleine terre).
  - Droite : verdict + raison ; « LABUSE voit plus grand » (capacité maximale) ; contrôles (4 états,
    échoués + à confirmer d'abord, réussis derrière un bouton, ligne « sans objet »), article PLU cité.
- [x] **Lot C — Vues du centre** — `maquette3d.ts` (moteur SVG pur) + `Maquette3DVue.tsx`.
  - Maquette 3D en SVG depuis le `geojson` : rotation par quarts de tour, vue éclatée par niveau,
    sélection d'un niveau (estompe + phrase), couleurs par type. **Pas de nouvelle bibliothèque.**
  - Plan masse = `planche_svg`, coupe = `coupe_svg` (les dessins du moteur, injectés tels quels).
  - Test front `maquette3d.test.ts` (7 cas) : **compté = dessiné** (modules/niveau/type ==
    `distribution_niveaux`, total == `resume.logements`, places == `resume.places`, niveaux aériens ==
    `distribution_niveaux.length`, sous-sol ssi `mode=sous_sol`) + régression « type sans empreinte ».
- [x] **Lot D — Export PDF** — bouton « Exporter le PDF » rebranché sur la fonction existante
  (`useOuvrirDocument` + `etudePdfInit` + `POST /modules/etude/pdf`). Généré et ouvert (blob) sans erreur.
- [x] **Preuve** — voir ci-dessous.

Hors lot (NON construits, conformes au mandat) : vue aérienne, vue dans la ville, mode Retoucher,
bouton de partage. Les onglets de vue du centre se limitent donc à 3 (Maquette 3D, Plan masse, Coupe).

## Bug trouvé et corrigé pendant la preuve (compté = dessiné)

Le `geojson` ne porte les empreintes de modules QUE pour le rez (étiquetées par le type du RDC). Les
étages reprennent le même plan mais une autre répartition (un étage peut loger un T3 là où le rez a un
T2) — et un type annoncé (T3) peut n'avoir **aucune empreinte** du geojson. Le premier moteur 3D
dessinait « les N premières empreintes de type T », ce qui **sous-dessinait** les types sans empreinte
(15 volumes au lieu de 19 sur AW0008). Corrigé : les empreintes sont traitées comme des **emplacements
physiques**, colorés selon `distribution_niveaux[L]` (jamais selon le type RDC de l'empreinte). Vérifié
en live : AW0008 → 12 T2 + 4 T3 + 3 T4 = 19 ; Saint-André → 10 T2 + 6 T3 + 2 T4 = 18. Cas verrouillé
par un test de régression.

## Preuve — captures (dossier `reports/captures-etude-ecran-1/`)

Vrai navigateur, viewport 1440×1180, API live sur :8870 (données réelles de la base).

| Fichier | Contenu |
|---|---|
| `avant-01-ecran-actuel.png` | **AVANT** : ancien écran (EtudeV6), parcours 3 étapes, sans plan ni maquette. |
| `apres-01-parcelles.png` | ① Parcelles — AW 8, plan + côtés (58,5/27,1/34,2/67,6 m), règles PLU. |
| `apres-02-projet.png` | ② Projet — 5 cartes, collectif sélectionné. |
| `apres-03-programme.png` | ③ Programme — 12 T2/4 T3/3 T4, « 19 logements · 1 192 m² », jauge « environ 24 ». |
| `apres-04-calcul-oiseau.png` | ④ Calcul — l'oiseau, 5 phases (Saint-André, zone UC), Annuler. |
| `apres-05-etude-3d.png` | ⑤ Étude — 3 colonnes, maquette 3D assemblée. |
| `apres-05b-3d-assemble-zoom.png` | Zoom maquette 3D assemblée (T2 vert, T3 vert pâle, T4 jaune). |
| `apres-06-plan-masse.png` | ⑤ vue Plan masse (`planche_svg` du moteur). |
| `apres-07-coupe.png` | ⑤ vue Coupe (`coupe_svg` du moteur). |
| `apres-08-etude-eclate.png` / `apres-08b-3d-eclate-zoom.png` | ⑤ maquette 3D éclatée par niveau. |
| `apres-09-etude-niveau-selectionne.png` | ⑤ niveau sélectionné (estompe + phrase « Rez-de-chaussée : 4 T2, 1 T4, soit 312 m² »). |
| `apres-sta-01-parcelles-AX255-256.png` | Saint-André — assiette 2 parcelles contiguës, plan + côtés, règles UC. |
| `apres-sta-05-etude-3d.png` | Saint-André — écran d'étude (18 logts, R+2, capacité 65). |

### AW 8 — chaque chiffre à l'écran comparé à l'API (`POST /modules/etude`, `study_id EF-b1195bfdda14`)

| À l'écran | Valeur affichée | Champ API | Valeur API | OK |
|---|---|---|---|---|
| Surface (récap) | 1 824 m² | `union.aire_cadastrale_m2` (/parcelles) | 1824,0 | ✓ |
| Zone | UA | `parcelles[0].zone_plu` | UA | ✓ |
| Logements | 19 | `variantes[0].resume.logements` | 19 | ✓ |
| Niveaux | R+3 | `variantes[0].niveaux_label` | R+3 | ✓ |
| Plancher | 1 223 m² | `variantes[0].resume.sdp_m2` | 1223,1 | ✓ |
| Places | 23 | `variantes[0].stationnement.places` | 23 | ✓ |
| Emprise | 471 m² | `variantes[0].emprise_sol_m2` | 471,2 | ✓ |
| Pleine terre | 630 m² | `variantes[0].pleine_terre_m2` | 630,1 | ✓ |
| Verdict | À compléter | `verdict` | À compléter | ✓ |
| Capacité max | 26 logements | `capacite_maximale.logements` | 26 | ✓ |
| Potentiel (phrase) | « tient (19 logements)… » | `potentiel` | idem | ✓ |
| Contrôles 3D | 12 T2 + 4 T3 + 3 T4 = 19 | `distribution_niveaux` | idem | ✓ |

**Note données** : la maquette (snapshot) fige la contenance d'AW 8 à 1 260 m² ; la base **live** donne
1 824 m² (millésime de cadastre plus récent). L'écran montre le **réel** (règle « rien de faux »), d'où
les écarts numériques avec les captures de la maquette — attendus, pas des bugs.

## Corrections demandées avant push (2ᵉ passe)

1. **Cadrage de la maquette 3D** — le cadrage était COMMUN aux 4 faces × 2 états (une seule échelle),
   ce qui rapetissait les vues ; de plus le contour de parcelle (dessiné en `fill:none`, quasi invisible)
   gonflait la bbox → sur une grande assiette (Saint-André 4 163 m²) le bâtiment était écrasé. Corrigé :
   cadrage **par vue** (chaque face et chaque état remplit le cadre, marge 8 %) + retrait du contour de
   parcelle du volume 3D (il reste sur le plan masse). Vérifié : AW0008 et Saint‑André remplissent 84 % en
   largeur ET hauteur (= marge 8 %), sur les 4 faces et en éclaté ; compté = dessiné intact (19 / 18).
2. **Cohérence des gradins (AW0008)** — d'où vient chaque chiffre :
   - « R+3 » = `variantes[0].niveaux_label` (4 niveaux).
   - « R+3 en 3 gradins » = contrôle `Implantation étagée à vérifier` (`.mesure`/`.detail`) : une
     HYPOTHÈSE du moteur tirée du relief LiDAR (4,8 m sous le bâti, pente 12,5 %) — « à confirmer par
     l'architecte », pas une géométrie.
   - La **coupe** (`coupe_svg`) dessine le bâtiment suivant le terrain (gradins) : SVG produit par le
     moteur, servi tel quel.
   - La **3D dessine un volume droit** parce que la géométrie par niveau NE PORTE PAS les décrochements :
     `batiment_emprise` est **global** (`niveau: null`, une seule emprise), seuls les modules portent un
     `niveau`. La 3D rejoue donc le même plan à chaque étage (avec le retrait d'un module au dernier
     niveau, lui réel). **C'est une limite du moteur** (pas d'emprise par niveau) — conformément au
     mandat, je NE touche PAS au moteur et je le signale ici. Si un jour le moteur sert une emprise par
     niveau (avec décrochements), la 3D les dessinera sans autre changement.
3. **Contrôles** — nettoyage d'AFFICHAGE (`nettoyerMesure`) : nombres au format français (« 4,8 m »,
   « 20 m² » pas « 20.03 m² »), dumps techniques masqués (`lots/batiment/sous_sol/ebc/sup`), « — » seul
   jamais affiché (le nom du contrôle porte alors le sens). Jamais de réécriture de phrase.
4. **Colonne « Règles du PLU »** — valeur + unité sur une ligne (`whitespace-nowrap`), référence d'article
   sur une ligne ; la ligne stationnement affiche le **barème servi** (`stationnement_regimes.general.
   regle_courte`, « 1 pl. T1–T2 ; 1,5 pl. T3–T4 ; 2 pl. T5+ ») au lieu d'un tiret ; une règle sans valeur
   ni barème est retirée.
5. **En-tête multi-parcelles** — cite toutes les parcelles (« AX 255 + AX 256 »), commune et **surface
   totale** (contenance cumulée de l'assiette). Récap « Parcelles » idem.

Captures refaites après corrections : `apres-05*`, `apres-08*` (AW0008) et `apres-sta-*` (Saint‑André).

## Corrections demandées avant push (3ᵉ passe)

**A. Gradins — pourquoi la coupe dit 5 et le contrôle dit 3, et lequel est bon.**
`controles.py` et `planche.py` (coupe) utilisent la MÊME formule `n = max(2, ⌈relief / hauteur_étage⌉ + 1)`.
Seul le **relief** diffère :
- Contrôle = **3** : relief **sous l'empreinte du bâti** = 4,8 m (LiDAR) → rigoureux.
- Coupe = **5** : `planche.py` recalcule `relief = |TN(arrière) − TN(avant)|` sur la largeur de la SECTION,
  qui déborde l'empreinte (≈ 67 m × 12,5 % ≈ 8,5 m) → sur-compte.
→ **Le bon est 3.** La coupe sur-compte. C'est une **incohérence interne du moteur** (`planche.py` vs
`controles.py`) — **signalée ici, non corrigée** (interdit de toucher le moteur ; ce n'est pas un défaut
d'affichage de mon ressort). À traiter par la session moteur : aligner le relief de `planche.py` sur le
relief sous bâti de `controles.py`.

**B. La 3D doit montrer la même chose que la coupe.**
La géométrie des gradins du moteur est **2D sectionnelle** (rects le long d'une coupe), PAS une emprise 3D
par niveau avec décrochements (`batiment_emprise` est global, `niveau: null`). Ce n'est donc pas une vraie
géométrie par niveau exploitable par la 3D, et elle est de surcroît sur-comptée (B.A). Je prends donc la
branche « schéma de principe » : **je ne dessine rien d'inventé** et j'ajoute sous la 3D la ligne
« Implantation étagée à confirmer : la maquette montre le volume sans les décrochements, voir la coupe. »
(affichée quand le contrôle *Implantation étagée* est « À confirmer »). **Aucun changement moteur, aucune
géométrie servie en plus, aucun redémarrage d'API.**

**C. Lisibilité de la 3D sur grand terrain (Saint‑André).** Les volumes non‑logements (dalles, noyaux et
circulations, sous‑sol, stationnement, allées) passent en aplat très discret (opacité ~0,32, contour fin) ;
les logements gardent leur couleur pleine et dominent. La **face par défaut** est celle qui montre le plus
de logements (`faceDefaut` = étalement maximal des toits). Vérifié : Saint‑André 18 volumes (10 T2·6 T3·
2 T4), face 2/4 ; L'Étang‑Salé 19 volumes — **aucune régression**, « compté = dessiné » intact.

## Bug bloquant 3D (bande verticale plate) — diagnostic + correctif

**Cas** : révision `EF-c67bebd5d471` (4 parcelles L'Étang-Salé AW0099/0451/0624/0625, UA, 27 logts =
21 T2 + 6 T3, sous-sol, R+2, cap 44). Bâtiment 38 × 61 m d'emprise, 8,4 m de haut (dalle très plate).

**Cause (mesurée, 4 points) :**
1. **Projection** dimétrique ASYMÉTRIQUE (`ux = x·cos − y·sin`, `uy = −(x·sin + y·cos)·0,5`) : un bâtiment
   profond en *y* se projetait haut-et-étroit → **faces 0 et 2 = bandes ~230 × 470** (le symptôme).
2. **Cadrage par vue** : l'éclaté, plus haut, était rééchelonné pour tenir dans le cadre → l'écartement
   des niveaux était absorbé → **éclaté ≈ assemblé**.
3. **Hauteur** (8,4 m) négligeable face à l'emprise (61 m) → étages quasi invisibles.
4. **Face par défaut** : correcte (la plus large), mais les faces 0/2 restaient inutilisables.

**Correctif :**
1. **Isométrie équilibrée** `ux = (x−y)·cos30`, `uy = −(x+y)·sin30 − z·ZS` : les deux axes du plan
   contribuent symétriquement → aucune face ne dégénère (la rotation 90° ne fait qu'échanger les axes).
2. **Échelle partagée par face** calée sur l'ÉCLATÉ : l'éclaté remplit le cadre ET écarte vraiment les
   niveaux ; l'assemblé, à la même échelle, est plus compact (jamais rééchelonné pour « rentrer »).
3. **z exagéré** (`ZS = 2,1`) : étages lisibles quel que soit le rapport longueur/largeur.
4. **Sélection nette** : le niveau choisi passe net (ses places/allées comprises — les 30 places du
   sous-sol se voient), les autres s'estompent fortement.

**Culling des faces** recalculé pour la nouvelle direction de vue (face visible si `nx+ny < 0`).

**Test de régression** `maquette3d-axono.test.ts` (16 cas) sur **4 géométries réelles variées** : la
4-parcelles (bug), AW0008 (compact R+3), une GRANDE (34 logts R+1), une forte PENTE (R+0). Il ÉCHOUE si
la hauteur dessinée est quasi nulle, si une face dégénère en bande, ou si l'éclaté n'écarte pas les
niveaux (gap éclaté ≤ 1,4× assemblé).

**Preuve sur 6 terrains** (`reports/captures-etude-ecran-1/`) :
| Terrain | Forme | Captures |
|---|---|---|
| 4 parcelles AW0099+… (cas bug) | long en L, R+2 plat | `bug3d-etang-faceA..D` (4 faces), `-02-eclate`, `-03-soussol-selection` |
| AW0008 | compact R+3 | `apres-05b-3d-assemble-zoom` |
| Saint-André AX255+256 | R+2 | `apres-sta-05b-3d-zoom` |
| AD0812 (8750 m²) | GRANDE R+1, 34 logts | `bug3d-grande-assemble`, `-eclate` |
| DI0154 (pente 32,9°) | R+0, un niveau | `bug3d-pentue-assemble`, `-eclate` |
| AW0395 / AI1750 (étroites) | — | **aucune implantation** (parcelle trop étroite < 12 m → le moteur ne dessine pas ; le cas « bâtiment long et fin » est couvert par la 4-parcelles en L) |

Moteur **non touché** (tests pytest implantation/étude verts, inchangés).

## Retouches 3D + points 1 à 5 (4ᵉ passe)

**A — Sélection d'un niveau** : le niveau choisi passe en pleine couleur (dalle et places comprises — les
places du sous-sol se détachent une par une, contour marqué) ; les autres niveaux très estompés.

**B — Cadrage** : l'assemblé REMPLIT le cadre (marge 8 %) sur toutes les faces ; l'éclaté DÉZOOME pour
tenir. Test revu : il vérifie que les niveaux **s'écartent** (écart éclaté > 1,4× l'écart assemblé,
rapporté à la hauteur d'un module — insensible au zoom), pas que l'échelle est identique.

**1 — Étape Parcelles** : le plan trace la **zone constructible** (gabarit, aplat vert) + la limite de
parcelle, avec légende. Quatre chiffres servis AVANT le calcul : zone constructible (716 m², 57 %),
emprise au sol max (gabarit), **pente** (fiche, 10,7°), bâti existant. Bloc « Aussi à savoir » avec la
mention « L'espace boisé classé et la zone du PPR sont chiffrés par l'étude : ils apparaissent après le
calcul. » (EBC + PPR non servis en amont — cf. écarts).

**2 — Maquette 3D** : limite de parcelle (pointillé) + zone du PPR (aplat bleu) redessinées au sol,
**exclues du cadrage** (peuvent sortir du cadre sur un grand terrain). Légende complète : logements par
type, cages et coursives, places, PPR, limite de parcelle.

**3 — « Voir cette version »** : bouton sous « LABUSE voit plus grand » → bascule les vues + les 6 chiffres
+ les contrôles sur la variante `optimisation` (= la capacité maximale, 26 logts, avec sa géométrie),
bandeau « Vous regardez la capacité maximale » + « Revenir à mon programme ». Vérifié : la 3D dessine bien
26 modules. Si la variante d'optimisation est absente, le bouton est remplacé par une phrase honnête.

**4 — Contrôles** : ligne de compte en tête (total · échoués · à confirmer · réussis · sans objet, les
zéros omis). Chaque contrôle en une phrase française SANS sigle (EBC → « espace boisé classé », SUP →
« servitude d'utilité publique » ; nom « ER / EBC / SUP / servitudes » → « Espace boisé et servitudes »),
nombres au format français, dumps techniques masqués. Un contrôle sans mesure affiche sa RAISON (détail ou
règle : « à vérifier au règlement (local vélos) — non modélisé »), jamais un tiret seul. Vérifié : zéro
sigle résiduel à l'écran.

**5 — Coupe (moteur, un seul changement autorisé)** : `planche.py` calcule désormais le relief des gradins
sous l'EMPRISE DU BÂTI (pente moyenne LiDAR × plus grande dimension, bornée par le dénivelé de la
parcelle), **comme `controles.py`** → la coupe affiche **3 gradins** (et non 5), aligné sur le contrôle.
Aucun autre fichier moteur touché. **Témoins** : les tests qui touchent la coupe/les gradins/l'implantation
PASSENT inchangés ; `test_exigu_fix_1.py` a **5 échecs PRÉ-EXISTANTS** (ils échouent à l'identique sur le
`planche.py` d'origine, sans mon changement — ils concernent la capacité des terrains exigus, pas les
gradins) → mon changement ne fait **changer aucun témoin**. API redémarrée (feu vert).

## Preuve — côte à côte planche / écran (97404000AW0008)

`reports/captures-etude-ecran-1/sxs-1..5*.png` (gauche = planche maquette, droite = écran live). Relecture
bloc par bloc, écarts restants :

| Planche | Concordance | Écarts restants (et pourquoi) |
|---|---|---|
| 1 Parcelles | titre, pastilles, plan + côtés, **zone constructible** (vert), règles PLU, Récap | EBC + PPR **en surcouche** et leurs 2 chiffres : non servis avant calcul → remplacés par emprise max + bâti ; **pente en degrés** (10,7°) et non en % ; **nom de voie** (« Rue Bellecombe ») et **nombre de servitudes** non servis → non affichés ; surface 1 824 m² (cadastre live) vs 1 260 (maquette figée) |
| 2 Projet | 5 cartes 2 colonnes, lotissement grisé, Récap, boutons | aucun |
| 3 Programme | table Studio→T5, surfaces/varangues par défaut, nombre/%, stationnement, jauge « environ 24 » | ma preuve utilise 2 T4 (18 logts) et non 3 (19) : config NEUVE pour forcer le recalcul de la coupe (cache non supprimable) |
| 4 Calcul | l'oiseau, 5 phases (commune/zone réelles), « jusqu'à 2 minutes », Annuler | phases indicatives (minuterie), le moteur ne rapporte pas d'avancement |
| 5 Étude | 3 colonnes, 3D colorée + légende, 6 chiffres, verdict, capacité + « Voir cette version », contrôles (compte + phrases FR) | **onglets « Dans la ville » et « Vue aérienne »** absents, **bascule Retoucher** et **« Partager »** absents : **hors lot** (non construits, par le mandat) |
| 5 Coupe | section du bâtiment en gradins, cotes | **3 gradins** (= contrôle) après le correctif moteur ; la maquette en montrait un nombre d'exemple |

Cas **27 logements** (4 parcelles L'Étang-Salé, le cas du bug) : `bug3d-etang-*` (4 faces + éclaté +
sous-sol) — la 3D est un vrai volume lisible sur toutes les faces.

## 5ᵉ passe — combles, contrôles lisibles, diagnostic push

**1 — Capacité max « R+3 » vs bouton « Étage 4 »** : d'après l'API, `niveaux_label = "R+3"`, `niveaux = 4`,
`forme = "en_L_et_combles"`, et `distribution_niveaux` a **5 entrées** dont la dernière (niveau 4) est le
**volume des combles** (`variante.combles`, 2 logements). **« R+3 » est juste** ; le 5ᵉ niveau n'est pas un
étage. Corrigé à l'affichage (pas de niveau moteur en trop) : le dernier niveau aérien est labellisé
**« Combles »** (bouton + phrase du niveau), et le chiffre « Niveaux » dit **« R+3 + combles (2 logements) »**.
Boutons, nombre de niveaux et 3D disent désormais la même chose.

**2 — Contrôles lisibles** : chaque détail tient en **une phrase** ; le texte complet passe dans un repli
**« Voir le détail »**. « touche : bâtiment, sous-sol » → **« Le bâtiment et le sous-sol sont concernés. »**
(reformulation générique « touche : X, Y » → « le X et le Y sont concernés »). « PPR — instruction par
zone » affiche sa 1ʳᵉ phrase + repli pour le reste. Toujours sans sigle, nombres au format français.

**3 — Les 5 échecs de `test_exigu_fix_1.py` (lecture seule, non corrigés)**
- **Cause** : ces 5 tests sont `@pytest.mark.reel`. Ils lisent la table DB `parcel_residuel`
  (marquée `terrain_exigu`, dépendante des tables **bâti/zones**), re-exécutent le moteur et exigent que la
  **trace de ré-examen** corresponde. Elle ne correspond plus (`pid=51 … None`) : les tables ont été
  **reconstruites cette nuit** (recalcul des sources) et sont désynchronisées du ré-examen vivant du moteur.
  **→ dépendance à la BASE LOCALE, pas au code.**
- **Indépendant de mon travail** : échouent à l'identique sur le `planche.py` d'ORIGINE (mon seul changement
  moteur = la coupe, sans rapport avec exigu/residuel). Le fichier de test est **identique octet pour octet à
  `origin/main`** → **échouent de la même façon sur `origin/main` et `origin/feat/etude-pro-1`** (même test,
  même base partagée).
- **Hook pre-push** (`scripts/git-hooks/pre-push`) : lance `pytest -m "not db and not local and not reel and
  not network"` → **exclut les `reel`** : ces 5 tests **ne sont PAS lancés** par le hook.
- **Le push sera-t-il bloqué ?** **NON par ces 5.** Le hook bloque sur : scan de secrets · front `tsc -b`
  (**✓ exit 0**) · `vitest run` (**✓ 500**) · pytest non-reel · cohérence (base locale, simple
  avertissement si injoignable). Caveat : le hook exige un venv `.[dev,ci]` (sinon erreurs de collection
  d'ENVIRONNEMENT — ex. `pandas`, tests `scoring*` — vues dans mon venv minimal, absentes d'un venv de push
  provisionné) et `frontend/node_modules` présent, sinon il refuse faute de pouvoir vérifier (ou `--no-verify`).

## ETUDE-ECRAN-2 — vues « Vue aérienne » et « Dans la ville »

Onglets insérés dans l'ordre de la planche 5 : Maquette 3D · **Dans la ville** · **Vue aérienne** · Plan
masse · Coupe. Deux instances maplibre DÉDIÉES, montées seulement à l'ouverture de l'onglet (lazy). Lot
front, aucun endpoint nouveau (réutilise `/map/tiles/ortho/express`, `/map/tiles/relief`,
`/map/batiments.geojson`, le fond Plan IGN v2). « Voir cette version » marche dans les deux vues (elles
lisent la variante AFFICHÉE). PDF hors lot.

**1 — Vue aérienne** (`VueAerienne.tsx`) : vraie photo ortho IGN (Ortho Express 2025, le fond de la carte
LABUSE), vue de dessus, cadrée sur le terrain, rotation verrouillée (nord en haut). Surcouches depuis le
`geojson` du moteur : limite de parcelle (pointillé), **bande des reculs** (parcelle en ambre sous la zone
→ l'anneau de recul ressort sans calcul de différence), zone constructible, emprise du bâtiment, zone du
PPR (si présente), **longueur des côtés** (symbol-layer), nord, échelle (`ScaleControl`), légende.

**2 — Dans la ville** (`VueVille.tsx`) : maplibre 3D (pitch 58°, vue de trois quarts, rotation + zoom).
**Bâtiments voisins** = `/map/batiments.geojson` (IGN BD TOPO), gris, extrudés à leur hauteur réelle `h`
(même source et même extrusion que le mode « Relief + bâtiments » de la carte) ; un voisin sans hauteur
reste à plat (height 0). **Projet** extrudé NIVEAU PAR NIVEAU (base `L×h`, sommet `(L+1)×h`, h = hauteur
d'étage du moteur) en volume vert, posé sur sa parcelle. Fond **Plan IGN v2** → **noms des voies** quand la
carte les a (vérifié à Saint-Denis : « Ravine Cadet », « Chemin des Tamarins »).

**3 — Rien d'inventé** : pas d'arbres, façades, textures, fenêtres. Sous chaque vue : « Volume de principe.
Bâtiments voisins : IGN. » + le rappel d'implantation étagée s'il est actif.

**4 — Technique** : relief SONDÉ avant `setTerrain` — si le service relief est indisponible (503), la vue
reste au sol plat au lieu de spammer des erreurs (1 sonde au lieu de 26 tuiles). Carte montée à la demande.

### Preuve (`reports/captures-etude-ecran-1/sxs-v2-*.png`, `v2-*`) — 4 terrains × 2 vues

| Terrain | Projet posé sur sa parcelle / échelle | Écarts restants |
|---|---|---|
| AW0008 (L'Étang-Salé) | ✓ R+3 compact, bonne échelle | — |
| 27 logts (4 parcelles) | ✓ L en R+2 sur l'assiette fusionnée | — |
| Saint-André AX255+256 | ✓ R+2 sur les 2 parcelles | — |
| Saint-Denis Um (centre dense) | ✓ petit R+1 parmi de nombreux voisins ; **noms de voies lisibles** | projet petit (2 logts) — réel |

Écarts (et pourquoi) :
- **Espace boisé classé** : le `geojson` ne porte **aucune feature EBC** (seule la surface retirée est
  chiffrée dans les contrôles) → non dessiné ; légende conditionnelle (« s'il y en a »). Signalé.
- **Relief** : `/map/tiles/relief` renvoie **503 dans cet env** (service MNT indisponible ; les autres
  sessions l'utilisent) → les bâtiments reposent sur un sol plat. Le code rebranche le terrain dès que le
  relief répond. Pas un bug du code.
- **Fond** : la planche utilisait un faux fond (toits/arbres dessinés) ; l'écran utilise la **vraie ortho
  IGN** et les **vrais bâtiments IGN** — c'est l'amélioration voulue par le mandat, pas un écart.
- **Hauteurs des voisins** non étiquetées (la maquette montrait « 6 m »…) : non demandé, et le mode carte
  ne les étiquette pas non plus.

### ETUDE-ECRAN-2 — 5 retouches (avant passage à Astra)

Preuve : `reports/captures-etude-ecran-1/sxs-v3-aerienne.png`, `sxs-v3-ville.png` (4 terrains × 2 vues),
`v3-*` (unités). Toutes régénérées à chaque passe. (Cette section = 2ᵉ passe ; voir la passe finale plus bas.)

1. **Voisins en gris neutre** (`VueVille.tsx`) : extrusion `#A6A9AC` (avant `#9FB3A8`, verdâtre) et contour
   `#7B7F83` — plus aucune teinte verte, le projet vert ressort. Visible sur les 4 vignettes « Dans la ville ».
2. **Légendes sans libellé coupé** : CAUSE = le `NavigationControl` (+/−) était empilé dans le MÊME coin
   haut-droit que la légende et recouvrait la fin des libellés longs (« Emprise du bâtiment », « Zone
   constructible »). CORRECTIF = zoom/boussole déplacés en **bas à droite** (les deux vues) ; libellés en
   `whitespace-nowrap`. Les 4 lignes de la légende aérienne s'affichent désormais en entier.
3. **Côtés : jamais de chevauchement, > 5 m seulement** (`mapEtudeUtils.cotesPoints` : `len <= 5` écarté ;
   `VueAerienne` symbol-layer `text-allow-overlap:false`, `text-padding:8`, `symbol-avoid-edges:true` →
   maplibre masque toute cote qui en recouvrirait une autre). **Vérifié sur les 27 logements** : côtés
   58→ non, mesurés **33,9 · 12,4 · 52,9 · 17,8 · 10,2 · 20,4 m**, tous distincts, aucun < 5 m.
4. **Cadrage de départ — projet ≥ 1/3 de la largeur** (vérifié Saint-André + Saint-Denis) :
   - *Aérienne* : cadrage sur le PROJET (`bornesProjet`, emprise du bâtiment élargie d'un facteur 0,6 →
     ~45 % de la largeur). Mesure des 4 terrains : **0,41 à 0,75** de la largeur. ✓
   - *Dans la ville* : le `fitBounds` + inclinaison déformait l'échelle (petit R+1 minuscule, grand R+3
     débordant). Remplacé par un **zoom calculé sur la taille réelle du projet en mètres** (cible 36 % de
     la largeur à plat, plafond 20,5 pour les tout petits) → chaque projet occupe ≥ 1/3 après l'inclinaison
     à 52°, quelle que soit sa taille, en gardant les voisins visibles. Mesure : Saint-Denis R+1 **0,46**,
     autres 0,77–0,94. ✓
5. **Relief — pourquoi 503, et preuve avec relief actif** : `/map/tiles/relief` sert, par ordre de zoom,
   le LiDAR 0,5 m (fetch WMS IGN + cache local, **z ≥ 17**) puis les MNT COG 1 m / 5 m locaux
   (`data/mnt1m/fond_1m.tif`, `data/mnt5m/reunion.tif`). **Ces deux COG sont absents de ce worktree**, donc
   une tuile **terrestre à z ≤ 16 → 503**, mais une tuile **terrestre à z ≥ 17 → 200** (LiDAR en direct) et
   la mer → 200 (plat). La sonde de « Dans la ville » tapait à **z 16** → toujours 503 sur terre → le relief
   ne s'activait jamais, alors même que la vue s'affiche à z ≈ 18 où il marche. **Correctif** : la sonde
   tape au zoom RÉEL d'affichage (`Math.max(17, …round(getZoom()))`). Résultat mesuré sur les 4 terrains :
   **200 sur toutes les tuiles de z d'affichage** (les 503 résiduels = tuiles parentes z ≤ 16 que maplibre
   abandonne proprement). *(La passe finale ci-dessous DÉSACTIVE néanmoins le relief dans la vue — placement
   des volumes — mais le service relief, lui, répond bien.)* **Pour le vérifier chez vous** : `curl -s -o /dev/null -w "%{http_code}"
   http://<api>/map/tiles/relief/18/171448/146626.png` doit rendre **200** (tuile terrestre z18) ; un **503**
   à z18 signifie que même le LiDAR WMS est injoignable (réseau IGN) — installer alors les COG 1 m/5 m aux
   chemins `settings.mnt1m_cog_file` / `mnt5m_file` couvre tous les zooms.

### ETUDE-ECRAN-2 — passe finale (4 points)

Preuve régénérée : `sxs-v3-aerienne.png`, `sxs-v3-ville.png` (4 terrains × 2 vues, chaque vignette relue).

1. **Légendes jamais coupées, à toutes les largeurs** : les deux légendes passent d'une pastille flottante
   DANS la carte à une **rangée SOUS la carte** (`flex flex-wrap`), dans le cadre de la vue. Plus aucun
   risque de troncature quelle que soit la largeur ; elles s'enroulent sur deux lignes si besoin. (Le
   déplacement du zoom en bas à droite restait insuffisant sur carte étroite — d'où la rangée en dessous.)
2. **Dans la ville — cadrage 1/4 à 1/3, rue + voisins tout autour** : la hauteur bâtie élargit la
   silhouette (un R+3 paraît ~2× plus large qu'un R+1 à emprise égale), donc l'emprise au sol visée est
   **inversement proportionnelle au nombre de niveaux** (`CIBLE ≈ 0,58 / niveaux`, bornée). Mesure du volume
   vert sur les 4 terrains : **0,26 · 0,27 · 0,27 · 0,26** de la largeur — homogène, dans la fourchette, avec
   la rue et une rangée de voisins visibles tout autour.
3. **Dans la ville — angle de départ le moins masqué** : le `bearing` de départ est calculé pour **regarder
   depuis la rue** (`bearingVoieVersProjet` : cap voie → projet, la voie au premier plan côté caméra), le
   côté le plus ouvert. Saint-Denis AV0206, jadis caché derrière un bâtiment, est désormais dégagé. Sans
   voie connue, défaut de trois quarts.
4. **Relief — volumes posés proprement** : maplibre ne sait pas poser une extrusion sur un sol en pente sans
   enterrer/faire onduler sa base (d'où la « rampe à moitié enterrée » à 27 logts et les bases ondulées à
   AW0008 / Saint-André). Conformément à l'option du mandat, le **relief est désactivé dans cette vue** (sol
   plat) et c'est **dit sous la vue** : « Terrain représenté à plat. » Les volumes (projet et voisins)
   reposent net sur un plan commun. Le relief reste servi par ailleurs (diagnostic ci-dessus conservé).

### ETUDE-ECRAN-2 — passe « bâti existant / numéros » (3 points)

Preuve régénérée : `sxs-v3-aerienne.png`, `sxs-v3-ville.png`. Saint-Denis AV0206 relu en premier.

1. **Bâti existant des parcelles de l'étude ≠ voisin** (les deux vues) : les bâtiments IGN dont le centre
   tombe DANS une parcelle de l'étude (`separerBati`, test centre-dans-polygone) sont **retirés des voisins
   gris** et tracés en **simple contour pointillé au sol** (aplat léger + pointillé), avec la mention SOUS la
   vue « **Bâti existant supposé démoli** » — **seulement s'il y en a**. Vérifié : AV0206 (le volume gris qui
   recouvrait le projet était le bâti existant de la parcelle → il disparaît, le projet est **dégagé**) ;
   AW0008 (1 bâtiment IGN sur la parcelle, h = 4,8 m ≈ 88 m² — empreinte pointillée visible, cf. aérienne).
   En aérienne le contour est dessiné AU-DESSUS du projet pour rester visible même si le neuf prend la place.
2. **Saint-Denis AV0206 dégagé** : ce n'était pas l'angle mais le bâti existant (point 1). Le projet est
   désormais entièrement visible, entouré de ses voisins.
3. **Plus de numéros de rue à l'envers** (AW0008) : le fond « Dans la ville » passe du **Plan IGN v2**
   (raster dont le texte tourne avec la vue → numéros à l'envers) à l'**ortho IGN** (photo, **aucun texte**).
   Les libellés ne peuvent plus être illisibles quel que soit l'angle (option « masque les numéros » du
   mandat) ; le fond reste la vraie photo IGN, cohérent avec la vue aérienne.

## Tests

- Front : `npx vitest run` → **109 fichiers, 500 tests, tous verts** (dont `maquette3d-axono.test.ts`
  16 cas sur 4 géométries, et `maquette3d.test.ts` 7 cas).
- Types : `tsc --noEmit` → **0 erreur**.
- Moteur (pytest, échantillon implantation/étude : plafond, pro-1, formes-3/4) → **31 passés**, inchangés
  (aucune modification de `src/labuse/`).
- Aucun test témoin du moteur touché. Seul `EtudeDocs.test.tsx` mis à jour (nouvelle copie de l'étape 1).

## Écarts assumés avec la maquette (ambiguïtés tranchées au plus proche des planches)

1. **Étape 1** : les 4 chiffres terrain + surcouches (zone constructible, EBC, PPR, pente) ne sont pas
   servis **avant** le calcul (l'endpoint `/parcelles` ne conclut pas sur la constructibilité). L'étape 1
   montre donc le plan réel + côtés + faits + règles PLU ; les données terrain apparaissent sur l'écran
   d'étude (où `terrain.*` est servi). Noté comme manque du moteur en amont.
2. **Nom de voie** (« Rue Bellecombe ») : non servi → non affiché.
3. **Places exigées / jauge** : calculées côté front (barème PLU cité) resp. servies par `/jauge` ;
   confirmées par le calcul (le moteur sert `places_imposees`).
4. **Phases du calcul** : indicatives (minuterie), le moteur ne rapporte pas d'avancement.
5. **Surfaces par défaut de saisie** : spec produit (déjà dans le repo), non les surfaces d'architecte
   du résultat.
6. **EtudeV6 conservé** (tests témoins front verts) mais plus monté ; retrait à prévoir en suite.
