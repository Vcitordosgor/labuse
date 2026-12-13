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

---

## Ce que je n'ai pas pu faire / limites honnêtes
- **PDF ERP** : Géorisques sert actuellement un PDF **tronqué** (pas de `%%EOF`) — le repli lien
  se déclenche toujours. Le téléchargement direct re-marchera dès que Géorisques réparera son
  flux ; le code garde le PDF seulement s'il est complet (jamais un fichier corrompu au client).
- **SUP AC** : dépend de l'IGN apicarto, intermittent ce jour → run commune-par-commune avec
  réessais (résultat ci-dessus). Rien ne manque à la *commande* (`ingest-sup` fait les 24 en une
  commande ; je l'ai juste rejouée par commune pour encaisser les coupures, sans la réécrire).
  **Saint-Louis** reste à rejouer. Le rafraîchissement **baisse** le compte AC (18 → 12) : à
  arbitrer avec Vic (donnée GPU actuelle vs ancien ingest) — signalé, non masqué.
- **Fiche abords** : le nom du monument est ajouté **au service de la fiche** (live), pas dans le
  run figé (pour ne pas imposer un recalcul du classement). Même logique pour le rapport flash.
