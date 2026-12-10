# ETUDE-PRO-1 — carnet des essais

**Garde-fou de consommation (Vic, 08/12 21:48).** Usage hebdomadaire du compte NON lisible localement (aucune source sur disque ; rien installé ni configuré). Règle appliquée : horloge. **Départ : 08/12/2026 21:14** (premier lancement du mandat). Relecture de `date` au début de chaque essai ; après 12 h depuis le départ ou depuis le dernier « continue » (soit **09/12 09:14**), l'essai en cours est terminé, commité, bilan écrit, puis attente du « continue ».

**Plage horaire réduite (Vic, 08/12 22:00) : 6 h → arrêt au plus tard le 09/12 à 04:00** (prime sur les 12 h ci-dessus).

**Recalcul lourd de la session sources cette nuit (Vic, 08/12 22:00)** : avant d'annuler un essai pour un terrain qui recule, vérifier si le calcul a touché son plafond de temps ; si oui, rejouer ce terrain seul. Durée de chaque banc notée.

| Essai | Début (date) | Temps écoulé |
|---|---|---|
| 1 lotissement | 08/12 21:35 | 0 h 21 |
| 2 fin de bande | 08/12 21:40 | 0 h 26 |
| (programmes réels 13 terrains) | 08/12 22:31 | 1 h 17 |
| 3 votre programme = le plus de tenus | 08/12 22:48 | 1 h 34 |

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

### Essai 2 — revu avec les programmes réels (08/12 22:45)

Les lignes « programme réel » (ajoutées après P0) mesurées sur le code de départ (`banc-P0-reel`, `banc-P0-reel2`) : T01 29, T02 41, T03 22, T05 30, T06 18, T07 20, T08 24, T09 28 / 25, T10 20, T11b 67. Avec l'essai 2 seul (`banc-E2-reel`, 11 min) : **T06 18 → 15, T07 20 → 19** (reculs), T08 24 → 26. Cause : quand aucun plan ne tient la demande, « votre programme » prenait le plus grand TOTAL ; le repli de fin de bande produit des plans plus gros en T2 qui remplaçaient les T4 demandés. Essai 2 seul = à annuler, sauf si l'essai 3 rattrape.

## Essai 3 — « votre programme » = le plan qui tient le plus de la demande (08/12 22:48, GARDÉ avec l'essai 2)

Changement général (`moteur._roles`, `_tenus`) : sans plan qui couvre toute la demande, « votre programme » est celui qui tient le plus de logements demandés, type par type (min(demandé, dessiné)), puis le plus de logements ; le plus grand total reste offert en « optimisation ». Banc complet `banc-E3-tenus` (12 min, aucun plafond) contre le départ, toutes lignes : T02 programme 41 → **43**, maximum 42 → 43, réel 41 → **42** ; T07 maximum 23 → 28 ; T08 réel 24 → **26** ; tout le reste identique (T06 réel 18, T07 réel 20). Aucune régression → essais 2 + 3 gardés ensemble.

## Palier 1 (08/12 23:50) — essais 1 à 3

- **30 parcelles U** tirées à graine fixe (`md5(idu‖'etude-pro-1')`, U, 600-8 000 m², liste `~/Desktop/etude-reprise/pro/tirage30.txt`), collectif « maximum » + programme 6 T2 / 4 T3 : **0 plantage** au départ comme après ; 4 études gagnent 1 à 2 logements (CI0094, HV0689 ×2, IM0690), **aucune ne recule**, aucun résultat absurde relevé (statuts : 22 ne tient pas, 21 à compléter, 9 exploitables, 8 refus).
- T07 maximum 28 vérifié sur le plan : 2 barres parallèles R+1 + combles sur parking enterré, tous contrôles passés.
- **Trois reproches d'architecte** au résultat de ce palier :
  1. T02 : « vous mettez le parking le long de la limite nord et le bâti au milieu ; moi je mets le bâti en périphérie, le jardin au centre, et le parking en deux poches près de l'entrée ». → À traiter : variante « bâti en limite, parking en poche » (phase 1 suite / phase 4 « position du parking »).
  2. T06 / T05 : « mes T4 sont en tête de barre, plus profonds ; votre barre a une profondeur unique, donc vos grands logements mangent de la façade ». → À traiter : module de tête plus profond au pignon (convention à afficher « Estimé »).
  3. T07 maximum : « 28 logements en deux barres R+1 + combles, c'est loin de mon U en gradins sur la rue ; la planche ne dit pas pourquoi vous ne suivez pas la forme du site ». → Phase 3 (planches comparées) : dire la forme choisie et la forme de l'architecte côte à côte.

**Palier 1 poussé** le 09/12 à 01:49 (`origin/feat/etude-pro-1`), hook complet vert, sans --no-verify : Python 5 905 passés, front 107 fichiers / 477 tests, cohérence des témoins 0 écart. Deux refus avant, sans rapport avec l'Étude : (1) `test_ops_nuit_2` rouge aussi sur main — incident vieux de 11 j dans labuse_test dont l'escalade produit une clé de dédup > 96 caractères → corrigé dans `events.creer_notification` (préfixe + empreinte sha1 stable), rien effacé en base ; (2) front non vérifiable : `node_modules` absent du worktree ; un lien symbolique est refusé par Vite (« Denied ID ») → copie en clones APFS (`cp -c`, 0 octet consommé), supprimée après le push.

## Bilan de la session du 08/12 (arrêt 09/12 ~02:00, plage de 6 h jusqu'à 04:00)

- Essais : **3** (1 lotissement mis de côté sur `feat/etude-pro-1-lotissement`, D1 ; 2 fin de bande ; 3 « votre programme » = le plus de tenus). Temps écoulé : 4 h 45 depuis 21:14.
- Arrêt avant 04:00 : un essai complet (banc 12 min + tests ≈ 45 min + push ≈ 40 min) ne tient plus dans la plage.
- Prochains essais prévus : (a) T02 bâti en périphérie / parking en poches ; (b) module de tête plus profond (T4 au pignon, T05/T06) ; (c) phase 3 planches comparées. D0, D1 attendent Vic.

## Plage 2 — ouverte le 09/12 06:30 (+04), arrêt au plus tard 12:30

merge origin/main : déjà à jour. Disque libre 7,4 Gio.

### Essai 4 (06:31–06:48) — T02 : parking en poches côté rue — ANNULÉ (sondes, pas de banc)

Constat d'avant : le parking de T02 traverse le terrain (bande nord + bande centrale), le bâti est au milieu.
Le contrefactuel du moteur dit que le stationnement n'est pas ce qui limite (43 sans places comme avec).
- 4a : poches de parking dans une fenêtre de 25/35/45 m le long de la voie (enveloppes_parking). Les poches
  portent bien les 48 places, mais le bâti composé dans le reste plafonne à 12 logements/niveau (13 avant).
  T02 réel 42 → 42, maximum 43 → 43.
- 4b : en plus, volumes collés aux bords des morceaux (« périmètre ») : 4 à 6 logements/niveau, pire.
Cause : la composition par fragments est gloutonne (la plus longue bande d'abord) ; elle ne sait pas tenir un
L le long de deux limites autour d'un jardin. Il faudrait une vraie composition en L/U sur les limites du
fond avec parking ramassé : c'est une refonte (10 lignes à écrire avant, consigne Vic). Code remis à l'état
de ae42c0e2c. Rien de commité.

### Essai 5 (06:50–07:17, banc 13 min, plus long calcul 88 s) — sous-sol complété au sol — GARDÉ

Constat : T06 (sous-sol choisi) perdait 2 logements « retirés faute de places » : le moteur ne dessinait que
le sous-sol (21 places). L'architecte loge 14 places en sous-sol + 8 au sol (T07 21 + 3, T09/T10 + 6 aussi).
Ce n'était pas la profondeur du T4 de tête (reproche 2 du palier 1 corrigé par la mesure).
Changement : en sous-sol, si les places imposées dépassent ce que le sous-sol loge, le reste est DESSINÉ au
sol (allée, accès, places ; hors bâti et hors rampe) ; le plan est essayé avec et sans ce complément, le
faisable qui loge le plus est gardé ; capacité et contrôle « nb annoncé = nb dessiné » comptent sous-sol + sol.
Banc E5-complement : T06 réel 18 → 19 (= architecte, 27 places dont 6 au sol), T11 programme et maximum
27 → 28. Aucune ligne ne recule, aucun plafond de temps touché.
Tests : 7 rouges lancés sur labuse_test (base de test sans les terrains réels) ; les 3 premiers repassés sur
labuse en lecture seule : verts. Le hook complet tranchera au push.

### Palier 2 (07:40) — 30 parcelles U : 60 études identiques à E3, 0 plantage. Push avec hook complet.
Reproches d'architecte restants : (1) T02 bâti en L sur les limites du fond + parking en poches (refonte de
la composition, essai 4 annulé) ; (2) T05 −2 ; (3) la planche ne dit pas pourquoi la forme diffère.

### PAUSE demandée (08:25)
Essai 6 (pavage du sous-sol avec décalages de grille) appliqué NON commité ; sonde T05 réel 30 → 32. Banc
E6-sous-sol interrompu avant la fin : rien n'est jugé. Copie du diff : ~/Desktop/etude-reprise/pro/essai6.patch.
Reprise : relancer le banc E6-sous-sol, comparer à E5-complement, puis 30 parcelles.

## Plage 3 — ouverte le 09/12 18:29, arrêt au plus tard 00:30 (recalcul sources en cours : plafond de temps surveillé)

### Essai 6 (08:10 et 18:29–18:52) — pavage du sous-sol avec décalages de grille — ANNULÉ
Sonde : T05 programme réel 30 → 32 (= architecte). Banc E6 (arrêté à T06) : T05 maximum 28 → 26, pas le
plafond (55 s). Cause : avec plus de places, un plan R+4 devient faisable (26) ; la recherche à budget
fixe s'oriente sur lui et ne retrouve plus le R+3 à 28 (vérifié : code E5 → 28 ; pavage nouveau seul ou
combiné aux deux pavages, rangée simple réservée au nouveau → toujours 26). Trois corrections sans
succès : essai annulé, code remis à e7df6c20a (diff gardé : ~/Desktop/etude-reprise/pro/essai6-final.patch).
Piste : rendre la recherche en mode maximum indépendante de l'ordre de découverte (rejouer chaque hauteur).

### ARRÊT (18:54) — intégration du lotissement : un 4ᵉ changement de témoin, hors accord
feat/etude-pro-1-lotissement fusionnée en local (49b3ac351, sans conflit). Test des témoins
(test_etude_v6_lotissement.py, lecture seule) : les 3 valeurs accordées sont exactement obtenues
(EP 865 19 → 20 lots ; AI 1002 1 → 2 lots, 362 et 334 m² ; CX 2347 « Desserte à étudier », 0 lot, raison :
« Aucun lot de 450 m² n'est dessinable : après la voirie de desserte (206 m²), il reste 418 m² sur 624 m²
nets… »). MAIS sur EP 865 la forme de voirie change aussi : « voie courbe avec placette » → « voie sur
l'axe du terrain avec placette ». Non couvert par l'accord → arrêt, question à Vic. Test modifié pour les
3 valeurs (non commité) ; banc et 30 parcelles non rejoués ; rien poussé.
Reprise : Vic accepte la nouvelle voirie d'EP 865 (« voie sur l'axe du terrain avec placette »). Test mis à
jour (accord Vic 09/12/2026, ancienne valeur notée). Banc + 30 parcelles rejoués ensuite.

### Palier 3 (19:25) — D1 lotissement intégré
Banc D1-lotissement (plus long calcul 76 s, aucun plafond) comparé à E5 : seules les lignes lotissement
bougent, toutes en hausse — T04a programme 15 → 16 (= architecte), T04a maximum 21 → 25, T04b maximum
19 → 23, T13 programme 18 → 24 (architecte 20), T13 maximum 21 → 28. Aucune ligne ne recule.
30 parcelles U : 60 études identiques à E5, 0 plantage. Témoins : seuls les 4 changements accordés par Vic.
À vérifier sur planche : T13 programme 24 lots pour 20 chez l'architecte (lots plus petits ? visiteurs ?).
Reproches d'architecte : (1) T02 L sur les limites + parking en poches ; (2) T13 dépasse l'architecte de
4 lots, à expliquer ; (3) la planche ne dit pas pourquoi la forme diffère.

Push palier 3 (20:15) : 43f0b6e50, hook complet vert (Python 5905, front 477, réel 89, cohérence 0 écart).
T13 : écart de +4 lots expliqué — LABUSE divise toute EP 865 (18 587 m²) ; l'opération de l'architecte
couvre 13 246 m² (aire de jeux 286 m², lot 8 de 2 491 m²) ; les lots LABUSE font ≈ 400 m² comme les siens.

### Essai 7 (19:40–20:10, copie à part) — rendre l'essai 6 sans recul — ANNULÉ
(a) rejouer les 3 meilleurs faisables un niveau plus bas, à la profondeur de leur scène : T05 maximum reste
26. (b) vérifié que l'essai 5 n'est pas un artefact d'objets partagés (copies indépendantes : T05 max 28,
T06 réel 19, T11 max 28, inchangés). (c) pavage décalé désactivé → 28 : l'ajout des versions décalées change
le sort d'un autre plan par un chemin non trouvé (cache ou filtre aval en mode maximum). Troisième essai sans
succès sur ce point : piste close pour cette plage.

### Essai 8 (20:16–20:22) — réaffecter les cases en surplus vers les types manquants — ANNULÉ
T07 réel : aucun plan ne tient le mélange (le meilleur à 27 a 3 T2 pour 5 ; le retenu tient tout sauf le
T5 duplex). Essai : sur les plans dont le total suffit, colonnes d'un type en surplus plus large → type
manquant plus étroit, reliquat en circulation, plan recontrôlé. Un plan à 27 devient faisable, mais le
scénario affiché pour « votre programme » ne correspond pas au plan contrôlé (20 logements, demi-duplex
orphelin, niveaux amputés). Cause non trouvée → annulé, pas de banc. Diff : pro/essai8.patch.

### Écarts restants expliqués (pour la GRILLE)
- T09 réel bis −3 : la saisie compte 25 logements (dont 3 studios) et LABUSE les tient tous ; les 28 de la
  référence ajoutent 3 studios « en sus » non saisis. Écart de référence, pas du moteur.
- T13 +4 : terrain divisé entier (18 587 m²) contre 13 246 m² pour l'opération de l'architecte.
- T02 −5/−6 : règles appliquées par LABUSE et non citées par l'architecte : 8 m entre façades à ouvertures,
  3 m aux limites, 40 % d'espaces libres, PPR rouge retiré de la zone (399 m²). L'architecte compose 5
  volumes (dont 2 à un logement par niveau) ; à vérifier sur son plan si ces distances sont tenues.

### Essai 9 (20:25–21:55) — sous-sol pavé avec décalages + rejeu de profondeur par hauteur — GARDÉ
Cause du recul de l'essai 6 trouvée (trace candidat par candidat, copie à part) : le R+3 à 28 de T05
maximum naît du rejeu des 3 meilleurs plans à d'autres profondeurs (barre R+3 en 14 m). Avec le pavage
décalé, un R+4 à 26 devient le meilleur : seul du R+4 était rejoué en 14 m. Correction : le rejeu de
profondeur prend aussi le meilleur plan de chacune des 2 meilleures hauteurs. + pavage du sous-sol de
l'essai 6 (essayé avec et sans décalage, avec et sans complément au sol ; le faisable qui loge le plus).
Correction de vérité trouvée en route : un duplex n'est compté que si ses deux demi-modules sont
SUPERPOSÉS (même bâtiment, même emprise, niveaux consécutifs). Avant, deux demi-modules n'importe où
faisaient un duplex : T08 réel « 26 » du palier 3 comptait des duplex non dessinés ; mesuré sur le code du
palier 3 avec le seul comptage corrigé : 25.
Banc E9b-duplex (plus long calcul 107 s, recalcul sources en parallèle, aucun plafond) contre D1 :
T05 réel 30 → 32 (= architecte), T06 programme 18 → 19 (= architecte), T06 maximum 18 → 26, T01 maximum
36 → 44, T08 maximum 28 → 32, T09 maximum 34 → 39 ; T08 réel 26 → 25 = valeur honnête (voir ci-dessus).
Aucun autre changement. 30 parcelles : 60 études identiques, 0 plantage. Tests duplex (6) verts.
T06 maximum 26 vérifié : L R+3 + combles, 31 places en sous-sol (778 m²), contrôles géométriques OK,
aucun échec ; à confirmer : implantation en 3 gradins (relief 4,6 m), pleine terre. Avant : bridé à 18
par un sous-sol de 21 places.

### Palier 4 — poussé c085ef85b (22:40), hook complet vert
Python 5905, front 477, réel 89, cohérence 0 écart. origin/main déjà intégrée.
Maxima vérifiés sur plan (aucun duplex, aucun contrôle échoué, gain = sous-sol mieux pavé) :
T01 44 barre R+3+combles 48 pl. ; T08 32 barre R+2 71 pl. ; T09 39 barres parallèles R+2 86 pl. ;
T06 26 L R+3+combles 31 pl. (gradins + pleine terre à confirmer).

### Plage prolongée par l'utilisateur (22:12) : arrêt au plus tard 06:30 le 10/12.

### Essai 10 (22:15) — prorata sur un module de moins pour garder le T5 duplex de T07 — ABANDONNÉ
Le duplex est posé mais il manque alors un T4 : 20/21 tenus comme avant. Aucun gain, pas de banc.

### T02 — mesures sur le plan de l'architecte (pro/T02-MESURES.md, échelle 1:500 tirée du contour 4 181 m²)
Non tenu par l'architecte : 8 m entre bâtiments (Sud–Est 3,3 m, Sud–Sud-Ouest 3,9 m, sauf pignons
aveugles) ; 3 m aux limites (Sud-Ouest à 0 m, Sud à 1,5 m) ; 4 m à la voie (Est 3,65 m, Nord 3,95 m).
Tenu : 40 % d'espaces libres (≈ 42 %), aucun bâtiment en zone rouge PPR.
→ L'écart −5/−6 de T02 vient de règles que l'architecte ne tient pas ; LABUSE ne le suit pas (règle :
ne pas suivre l'architecte au-delà des règles). Écart expliqué, pas de correction.

## Plage 4 — 10/12 07:13 → 13:13 (Vic : « Nouvelle plage de 6 heures »)
Surfaces par défaut vérifiées = hypothèses de Vic (T1 30 / T2 56 / T3 70 / T4 80 m², varangue comprise
6 / 9 / 12 / 14) : rien à trancher. Note palier 4 inscrite dans la GRILLE : 17,8 / 20 proposé.

### T05 « 30 places contre 32 » — pas un écart du moteur
Programme réel (24 T2 46,6 + 8 T3 58,2) : 32 logements, 32 places, = architecte. Les 28 de la ligne
« programme » viennent des surfaces par défaut (56/70), plus grandes que celles de l'architecte : sous-sol
de 27 places + 1 au sol pour 28 logements. Aucun essai moteur utile ici.
Défaut trouvé en route : la phrase « ce qui plafonne » disait « le stationnement aérien » alors que le
parking est en sous-sol → essai 11.

### Essai 11 (07:25) — « ce qui plafonne » nomme le bon stationnement
Avant (T05 programme) : « le stationnement aérien et la taille de la parcelle (monter plus haut n'ajoute
pas de logements) ». Après : « le stationnement (sous-sol de 27 places) et la taille de la parcelle (monter
plus haut n'ajoute pas de logements) ». Texte seul, aucun nombre ne bouge. Banc + 30 parcelles : voir suite.

### Essai 12 (07:35) — budget de duplex par scène (T07) — ANNULÉ (copie à part)
Constat : le pavage est recopié à l'identique sur chaque niveau et chaque bande arrondit sa part de duplex
pour elle-même (T07 : 2 colonnes de T5 duplex pour 1 demandé, un T4 perdu). Essai : budget de colonnes de
duplex pour toute la scène. Résultat : le duplex disparaît des plans retenus, T07 réel reste à 20 / 21.
Annulé. Avec les essais 8 et 10, troisième essai sans gain sur T07 → T07 arrêté (écart −1, capacité
notée 8 / 8 car ±1).
Banc E11-libelle : 43 lignes identiques à E9b ; 30 parcelles identiques, 0 plantage. GARDÉ.

### Essai 13 (08:20–09:05) — pavage du sous-sol mis en cache — GARDÉ
Trouvé : `test_sous_sol_etude_rapide` (borne 30 s, hors hook) : 32,4 s au palier 3 (déjà rouge), 84,7 s au
palier 4 — l'essai 9 (4 versions par plan en sous-sol) a multiplié le temps par 2,6. Profil : 84 s sur 125
dans `_pack_dir_grille` (même empreinte pavée à l'identique pour compter, dessiner, et chaque version).
1er essai (sauter le pavage décalé quand il ne loge pas plus) : 117 s, pire, annulé. Retenu : cache
du pavage (déterministe, résultat identique) + géométrie préparée pour le même test d'inclusion.
Test : 31,7 s (plus rapide qu'au palier 3, toujours > 30 s comme au palier 3 ; borne non touchée).
Banc E13-cache : 43 lignes identiques ; total 1 031 s (E9b 1 822 s, E11 2 595 s sous charge), plus long
84 s (E9b 107 s). 30 parcelles identiques, 0 plantage.
