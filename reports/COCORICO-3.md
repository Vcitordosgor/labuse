# COCORICO-3 — ERP, emplacements réservés, monuments historiques

Branche `feat/cocorico-3`. API :8930 (depuis ce dossier, code servi = le mien, vérifié),
front :6130, `frontend/node_modules` → `~/Desktop/labuse-main/frontend/node_modules`.
Trois lots, un commit par lot. Captures dans `reports/COCORICO-3/captures/`.

> Incident de session : à ~40 min, l'accès disque du processus a été révoqué (macOS TCC) en
> plein milieu — toutes les écritures/lectures/`git` en `EPERM`. Repris après rétablissement de
> l'accès (et réinstallation de Node). Aucun travail perdu (les fichiers étaient sur disque).

---

## Lot 1 — Outil « ERP · état des risques » (Géorisques / ERRIAL) — commit `3f6be9ba8`

**Ce qui est fait**
- **Nouvelle étude « ERP · état des risques »** dans la page Études (carte comme les autres,
  `outil: 'erp'`), écran à la DA de l'app : même saisie de parcelle (`ParcelInput`) que les
  autres outils.
- **Back** `src/labuse/api/erp.py` : centre de la parcelle en lon/lat → connecteur Géorisques
  **existant** `resultats_rapport_risque` (retry/throttle déjà en place). Sert la liste des
  risques naturels et technologiques, chacun **présent/absent** + statut commune/adresse,
  **libellés Géorisques tels quels** — aucun risque ajouté, aucun verdict déduit.
- **Bouton « Télécharger l'ERP officiel (PDF) »** : `/outils/erp/{idu}/pdf` proxifie le PDF
  officiel, **3 tentatives** (indicateur de chargement de l'app via `useOuvrirDocument`). En cas
  d'échec → le bouton devient le **lien « Ouvrir l'ERP sur Géorisques »** (page officielle de la
  parcelle, lon/lat/INSEE). **Jamais d'écran bloqué.**
  - Le connecteur `rapport_pdf` **streame** et tolère la coupure de fin du serveur (Géorisques
    ferme la connexion sans clore le corps — httpx/requests lèvent là où curl accepte), et ne
    garde le flux QUE s'il forme un PDF complet (`%PDF`…`%%EOF`). **Constat :** le PDF servi par
    Géorisques est actuellement **tronqué** (aucun `%%EOF`, ni trailer/xref — même via curl) →
    le repli lien se déclenche systématiquement pour l'instant (comportement mandaté).
- **Mention fixe** sous le bouton : « Document édité par Géorisques. Le vendeur ou le bailleur
  doit le compléter et le dater : il est valable 6 mois. »
- **Fiche parcelle** : le bouton ERP de la section Risques ouvre cet outil **sur la parcelle**
  (`setParcelPrefill(idu) + setModule('erp')`), au lieu de renvoyer au téléservice Errial.
- **Dossier PDF** : page « État des risques officiel (Géorisques) » (même liste). Si Géorisques
  ne répond pas à l'édition → page « indisponible » + lien, **le Dossier sort quand même**
  (vérifié : build complet 165 Ko, section présente).
- **Registre + Sources** : robinet `outil_erp` + chiffre `erp_etat_risques` (passe-plat, réservoir
  = hub `georisques_api`), mapping verrou `erp`. `registre.verifier() == []`.

**Témoins** (live, commune bien résolue par lat/lon — contourne le piège INSEE) :
`97407000AL1617` → **Le Port**, 9 présents / 12 naturels + 2/6 techno ;
`97415000CM0169` → **Saint-Paul** ; une parcelle **Saint-Denis** → 12 naturels / 6 techno.

**Captures** : `lot1-avant-etudes.png` (pas de carte ERP), `lot1-apres-etudes.png` (carte ERP),
`lot1-apres-outil-erp.png` (liste risques naturels), `lot1-apres-outil-erp-bas.png` (risques
technologiques + bouton PDF + mention), `lot1-apres-erp-fallback-lien.png` (repli « Ouvrir l'ERP
sur Géorisques » après échec PDF).

**Tests** : `test_cocorico3_erp.py` (5) + registre/circuit verts ; tsc + vitest
(EtudeDocs/popupXss/PageAcquereur 16) verts.

---

## Lot 2 — Emplacements réservés : le numéro — commit `a874f962a`

**Ce qui est fait**
- Nouveau module pur **`src/labuse/emplacement_reserve.py`** : lit le **numéro** d'ER dans
  `attrs->txt` (jamais lu avant). Robuste à TOUS les formats réels mesurés : `191`, lettre `b`,
  `ER282`→`282`, `ER 22`→`22`, libellé `7` + txt `ER`→`7`. Corrige la faute **« Empalcement »**
  à l'affichage, isole l'objet. **Aucun bénéficiaire inventé** (il n'existe pas en base).
- Format : « **Emplacement réservé n° 8 — installations d'intérêt général** · 12 % de la parcelle ».
  Quand le libellé est générique (« Emplacement réservé » sans objet) : « Emplacement réservé
  n° 8 — **objet à lire dans la liste annexée au PLU** » + lien **Annuaire PLU** de la commune
  (fiche). Les objets rangés sous « 05 » qui **ne sont pas** des ER (corridors écologiques,
  périmètre d'attente L.151-41) gardent leur libellé (pas forcés en « ER »).
- Servi **partout** : fiche (`_dispositifs_block` + `DispositifsBody`), **Pièges et risques**
  (`servitudes._detail`), **Dossier PDF** (via le miroir), **popup carte** (déclaration
  `famille_urbanisme.yaml` : « N° » au lieu de « Destination / bénéficiaire » inventé ; +
  composition dans `CouchesTuyau.popupNode`, miroir TS `dispositifs.ts`).

**Témoins** : `97401000AM0323` → « **Emplacement réservé n° b — logements/mixité sociale** · 100 % » ;
`97411000CP0097` (**Saint-Denis**) → n° **191** (Raidillon de Saint-François…) et n° **575**.

**Captures** : `lot2-avant-fiche-er.png` (« Emplacement réservé » générique), `lot2-apres-fiche-er.png`
(KPI « Emplacement réservé n° b »), `lot2-apres-dispositifs.png` (ligne « Emplacement réservé
n° b — logements/mixité sociale · 100 % de la parcelle »).

**Tests** : `test_cocorico3_er.py` (8) + fiche20/servitudes/oracle/sources4 = **78 passed** ;
popupXss vitest 4/4 ; tsc vert.

---

## Lot 3 — Couche « Monuments historiques et abords » — commit `2a389a7af`

**Ce qui est fait**
- Couche « ABF / Monuments » **renommée « Monuments historiques et abords »**
  (`couches_sans_toggle.yaml` + `layers.ts`).
- Montre **en plus le monument lui-même** (point Mérimée, teinte distincte **#B5452E**) à côté de
  ses **abords** (tampon 500 m, **#C9A227**) — couche **mixte** (comme TCSP), discriminée par
  `attrs->geo_kind`. **Légende « Monument · Abords (500 m) »**, teintes distinctes (vérifié à
  l'écran). **« i »** : « Monuments classés ou inscrits et leur périmètre de 500 m. Dans ce
  périmètre, l'avis de l'Architecte des Bâtiments de France est requis. » Popup : nom, protection
  (classé / inscrit), référence Mérimée.
- **Positions des monuments** : n'étaient pas en base (seuls les tampons). **Sans nouvelle
  source** : l'ingestion Mérimée (`abf_merimee.py`) stocke désormais le point `monument` à côté de
  l'abord `abf` ; `backfill_points` reconstruit les **202 points** depuis le CENTRE des tampons
  déjà ingérés (le tampon est un cercle de 500 m → son centre EST le point Mérimée) — joué, sans
  rejouer le réseau.
- **Fiche parcelle** : la ligne des abords **cite le monument concerné** (nom Mérimée du tampon,
  lu EN DIRECT au service de la fiche — `flash/data.py`, indépendant du run servi). Vérifié :
  `97411000AL0496` → « Abords MH ~500 m (tampon) — covisibilité à instruire. **Monument
  concerné : chapelle;maison, demeure, hôpital…** ».
- **Sites classés et inscrits** : restent dans « Servitudes (SUP) ». Ingestion GPU existante
  `ingestion/sup_gpu` jouée pour AC1/AC2/AC4 sur les 24 communes — voir ci-dessous.

**Captures** : `lot3-avant-couche-abf.png` (« Périmètres ABF / monuments »),
`lot3-apres-couche-renommee.png` (« Monuments historiques et abords »),
`lot3-apres-carte-monument.png` (points monuments rouges + abords ocre, Saint-Denis),
`lot3-apres-legende.png` (légende : Monument · Abords (500 m)),
`lot3-apres-fiche-abords-monument.png` (ligne fiche « …covisibilité à instruire. Monument
concerné : chapelle;maison, demeure, hôpital… »).

**Tests** : `test_abf_merimee` 4/4 ; tsc vert.

### SUP AC1/AC2/AC4 — avant / après (ingestion GPU `labuse ingest-sup`)

L'ingestion est **une seule commande** (`labuse ingest-sup`, défaut = les 24 communes ; une
commune = une unité committée, idempotente). **Je ne l'ai pas réécrite.** L'API externe **IGN
apicarto** est en ce moment **intermittente** (`RemoteProtocolError: Server disconnected`) : le
run « tout en un » s'interrompt sur une commune. Je l'ai donc **rejouée commune par commune, avec
réessais** (en invoquant la commande existante `ingest-sup --commune <X>`, sans la modifier).

**Résultat du run** : **23/24 communes rafraîchies** depuis le GPU ; **Saint-Louis** échoue les 3
réessais (`RemoteProtocolError: Server disconnected` — IGN apicarto ; la commune est en
transaction, donc **roll-back → son SUP d'origine est intact**, pas de perte). Total assiettes SUP
(toutes catégories) rafraîchies : Les Avirons 17 · Bras-Panon 17 · Entre-Deux 12 · L'Étang-Salé 16 ·
Petite-Île 15 · La Plaine-des-Palmistes 15 · Le Port 26 · La Possession 23 · Saint-André 17 ·
Saint-Benoît 24 · Saint-Denis 13 · Saint-Joseph 14 · Saint-Leu 19 · **Saint-Louis ÉCHEC** ·
Saint-Paul 35 · Saint-Pierre 26 · Saint-Philippe 7 · Sainte-Marie 17 · Sainte-Rose 9 ·
Sainte-Suzanne 19 · Salazie 13 · Le Tampon 30 · Les Trois-Bassins 13 · Cilaos 11.

**AC1 / AC2 / AC4 — avant → après** (seules les communes qui portent de l'AC ; les 14 autres
n'en avaient pas et n'en ont pas) :

| Commune | sous-type | avant | après |
|---|---|---:|---:|
| Bras-Panon | AC2 | 1 | 0 |
| Le Port | AC1 | 1 | 1 |
| Les Avirons | AC2 | 1 | 0 |
| Saint-Benoît | AC2 | 3 | 1 |
| Saint-Denis | AC4 | 1 | 1 |
| Saint-Leu | AC2 | 1 | 1 |
| Saint-Paul | AC2 | 3 | 3 |
| Sainte-Marie | AC1 | 3 | 1 |
| Sainte-Suzanne | AC1 | 2 | 2 |
| Salazie | AC2 | 2 | 2 |
| **Total** | | **AC1 6 · AC2 11 · AC4 1 (18)** | **AC1 4 · AC2 7 · AC4 1 (12)** |

> ⚠ **À signaler à Vic** : le rafraîchissement depuis le GPU d'aujourd'hui **fait BAISSER** le
> compte AC (18 → 12 ; sites inscrits/classés AC2 11 → 7). L'ingestion n'a pas changé — c'est la
> **donnée GPU servie** par l'IGN qui porte aujourd'hui moins d'assiettes AC pour ces communes que
> l'ancien ingest (snapshot antérieur, peut-être plus complet ou doublonné). Rien d'inventé ni de
> supprimé à la main : `ingest-sup` purge+réinsère la photo GPU actuelle, commune par commune.
> Saint-Louis reste sur sa photo précédente (fetch IGN KO), à rejouer quand l'apicarto sera stable :
> `labuse ingest-sup --commune "Saint-Louis"`.

> **⟹ Voir la REPRISE ci-dessous (14/12)** : enquête complète sur cette baisse — elle n'était PAS une
> perte (dédoublonnage), et les données « avant » ont été restaurées à l'identique.

---

## REPRISE (14/12) — deux points

### Point 1 — ERP : PDF LABUSE d'une page quand l'officiel échoue — commit `dac7c2815`

Quand le PDF **officiel** de Géorisques échoue après 3 essais, le bouton **produit maintenant un
PDF LABUSE d'une page** « État des risques — données Géorisques », **ouvert**, et le **lien direct**
« Ouvrir l'ERP sur Géorisques » reste affiché à côté.

- Le PDF LABUSE **réutilise la page du Dossier** (`miroir.erp_page`, étendue de la ligne
  parcelle + adresse + lien officiel) — **aucun second gabarit**. Même liste que l'écran
  (risque · présent/absent · statut), + parcelle, adresse, mention fixe (« valable 6 mois »), + lien.
- Back : `GET /outils/erp/{idu}/pdf-labuse` (Cartouche + `page_html` + `render_pdf`). Front
  `ERP.tsx` : 1er clic = officiel ; échec → bascule PDF LABUSE (ouvert) + affiche le lien.
- Vérifié : PDF 1 page valide (`%PDF`…`%%EOF`), 97407000AL1617 (Le Port) & 97415000CM0169 ;
  tsc vert ; `lecteurs_non_declares()==[]`.
- **Captures** : `lot1-pdf-labuse-97407000AL1617.pdf` (le PDF), `lot1-erp-pdf-labuse-fallback.png`
  (bouton PDF LABUSE + lien direct + mention), `lot1-erp-pdf-labuse-ouvert.png` (PDF ouvert).

### Point 2 — SUP : la « baisse » n'était pas une perte (dédoublonnage) ; avant-données restaurées — commit `0c73dc1fa`

**Données « avant » reconstituées** depuis le dump VPS `labuse-labuse-20261212-133004.dump`
(12/12) : **417 lignes SUP, AC1 6 / AC2 11 / AC4 1** — identiques à l'« avant » mesuré.

**La preuve décisive (par `idass` DISTINCT)** : **123 assiettes distinctes avant = 123 après mon
ingestion = 123 sur le GPU** → **AUCUNE assiette distincte perdue**. Vérifié en direct sur 4
communes : 100 % des « disparus » encore sur le GPU (Saint-Denis 12/12, Le Port 12/12,
Sainte-Marie 16/16, Bras-Panon 17/17).

**Ce qui s'est passé** : la baisse en **compte de LIGNES** (417→129) vient du trigger
`labuse_layers_rattacher`, qui **dédoublonne les copies cross-commune** — un site classé à cheval
sur N communes (ex. *La Rivière des Roches* sur Saint-Benoît + Bras-Panon) était stocké N fois
« avant », une seule fois après. **Le service d'une parcelle n'a jamais été affecté** : fiche,
dispositifs et tuiles SUP travaillent par **intersection géométrique** (pas par `commune`), et
dédoublonnent déjà en aval. Donc : pas de perte silencieuse — un changement de compte visible,
dû au dédoublonnage.

**Restauration** (« retour aux données d'avant ») : les 417 lignes du dump ont été réinsérées
telles quelles (dédoublonnage trigger contourné, `SET labuse.rattachement = off`). État actuel
vérifié : **417 SUP, AC 6 / 11 / 1**, `geom_2975` tous non-nuls. **Saint-Louis** : 1er ingest
échoué (roll-back) → données d'origine gardées, restaurées (17 assiettes) ; pas de ré-ingestion
forcée (elle re-déclencherait le même dédoublonnage).

**Tableau avant → après (par commune, par catégorie — compte de lignes)** ; `avant` = l'état
restauré (= avant mon ingestion), `après` = mon 1er ingest (dédoublonné). `·` = aucune, `N` =
inchangé, `a→b` = passé de a à b.

| Commune | PM1 | PM2 | PM3 | AC1 | AC2 | AC3 | AC4 | EL10 | Total |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Bras-Panon | 15→0 | · | · | · | 1→0 | · | · | 1→0 | 17→0 |
| Cilaos | 10→4 | · | · | · | · | · | · | 1→0 | 11→4 |
| Entre-Deux | 11→0 | · | · | · | · | · | · | 1→0 | 12→0 |
| L'Étang-Salé | 14→0 | · | · | · | · | 1→0 | · | 1→0 | 16→0 |
| La Plaine-des-Palmistes | 8→0 | · | 6 | · | · | · | · | 1→0 | 15→6 |
| La Possession | 13→0 | 7→3 | · | · | · | · | · | 1→0 | 21→3 |
| Le Port | 8→0 | 10→0 | 4 | 1 | · | · | · | · | 23→5 |
| Le Tampon | 16→9 | · | 13 | · | · | · | · | 1→0 | 30→22 |
| Les Avirons | 14→0 | · | · | · | 1→0 | 1→0 | · | 1→0 | 17→0 |
| Les Trois-Bassins | 11→7 | · | · | · | · | 1 | · | 1→0 | 13→8 |
| Petite-Île | 14→0 | · | · | · | · | · | · | 1→0 | 15→0 |
| Saint-André | 15→0 | 1→0 | · | · | · | · | · | 1→0 | 17→0 |
| Saint-Benoît | 20→4 | · | · | · | 3→1 | · | · | 1→0 | 24→5 |
| Saint-Denis | 11→0 | · | · | · | · | · | 1 | 1→0 | 13→1 |
| Saint-Joseph | 13→1 | · | · | · | · | · | · | 1→0 | 14→1 |
| Saint-Leu | 16→5 | · | · | · | 1 | 1→0 | · | 1→0 | 19→6 |
| Saint-Louis | 16 | · | · | · | · | · | · | 1 | 17 (inchangé) |
| Saint-Paul | 18→4 | 3→1 | 7 | · | 3 | 2→1 | · | 1→0 | 34→16 |
| Saint-Philippe | 6→3 | · | · | · | · | · | · | 1→0 | 7→3 |
| Saint-Pierre | 16→4 | 7→3 | · | · | · | · | · | 1→0 | 24→7 |
| Sainte-Marie | 13→0 | · | · | 3→1 | · | · | · | 1→0 | 17→1 |
| Sainte-Rose | 8→2 | · | · | · | · | · | · | 1→0 | 9→2 |
| Sainte-Suzanne | 15→10 | 1 | · | 2 | · | · | · | 1→0 | 19→13 |
| Salazie | 10→7 | · | · | · | 2 | · | · | 1→0 | 13→9 |
| **Total** | 311→76 | 29→8 | 30 | 6→4 | 11→7 | 6→2 | 1 | 23→1 | **417→129** |

> Lecture : les colonnes qui « tombent » (EL10 23→1 sur 22 communes, une grande part de PM1) sont
> des **assiettes cross-commune** rattachées à UNE commune par le trigger. Les `idass` distincts sont
> tous conservés (123 = 123). **Aucune disparition d'objet réel.**

**Objets « disparus » au sens compte-de-lignes (toutes catégories), vérifiés encore sur le GPU** —
ce sont des copies cross-commune, pas des objets uniques perdus ; exemples nommés : AC2
*La Rivière des Roches* (Bras-Panon↔Saint-Benoît), *Mare à Poule d'Eau* & *Le Voile de la Mariée*
(Saint-Benoît), *La Pointe au Sel* (Les Avirons) ; AC3 (L'Étang-Salé, Les Avirons, Saint-Leu,
Saint-Paul) ; EL10 (servitude littorale, 22 communes) ; PM1 (PPR, la majorité). Tous présents dans
le GPU et dans l'état restauré.

**Correctif d'ingestion** (`sup_gpu.py`, contre les VRAIES troncatures de l'apicarto, distinctes du
dédoublonnage) : `_assiettes_union` (chaque endpoint interrogé plusieurs fois, union par `idass`) ;
générateurs tolérants (jamais bloquants) ; collecte complète **avant** purge (atomicité) ; **garde
anti-perte** qui refuse de remplacer une commune par un fetch **plus pauvre** que l'existant.

---

## Ce que je n'ai pas pu faire / limites honnêtes
- **PDF ERP** : Géorisques sert toujours un PDF officiel **tronqué** (pas de `%%EOF`) → le repli
  se déclenche. RÉSOLU côté client (REPRISE point 1) : le repli n'est plus seulement un lien, c'est
  un **PDF LABUSE d'une page** (+ le lien à côté). Le téléchargement de l'officiel re-marchera dès
  que Géorisques réparera son flux (le code garde l'officiel seulement s'il est complet).
- **SUP** : la baisse de compte **n'était pas une perte** (dédoublonnage cross-commune — REPRISE
  point 2 : 123 assiettes distinctes avant = après = GPU). Données « avant » **restaurées** (417
  lignes, AC 6/11/1). Correctif d'ingestion posé contre les vraies troncatures apicarto. Limite
  résiduelle : l'apicarto 974 reste intermittent ; une ré-ingestion future re-déclenche le
  dédoublonnage du trigger (comportement voulu, sans perte d'objet distinct).
- **Fiche abords** : le nom du monument est ajouté **au service de la fiche** (live), pas dans le
  run figé (pour ne pas imposer un recalcul du classement). Même logique pour le rapport flash.
