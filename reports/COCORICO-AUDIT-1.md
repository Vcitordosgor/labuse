# COCORICO-AUDIT-1 — vérification des outils (lecture seule)

Branche `audit/cocorico-1` (depuis origin/main `3b2158b33`). Worktree `~/Desktop/labuse-cocorico-audit`.
API `:8910` (code servi = ce worktree, vérifié : `labuse.__file__` → `…/labuse-cocorico-audit/src/labuse/__init__.py`), front `:6110`, `LABUSE_API_DEV=http://localhost:8910`. Base partagée `postgresql:///labuse` en lecture seule.
Date : 2026-12-13. Captures dans `reports/COCORICO-AUDIT-1/captures/`.

## Étape 0 — présence des briques sur la branche
OK. Page « Études » (`App.tsx`, `Rail.tsx`), menu Outils 3 familles + « 14 outils », fiche v9 (`components/fiche/*`), Page acquéreur (`components/outils/PageAcquereur.tsx`), Gabarit + `GabaritViewer3D.tsx` : tous présents sur la branche (= origin/main). Rien à auditer sur un autre HEAD.

## Tableau des 14 lots

| Lot | Sujet | Verdict | En un mot |
|---|---|---|---|
| A | Gabarit — vue 3D admin | À corriger | Code intact, aucun commit n'a coupé l'accès ; garde admin + deps à rétablir |
| B | Étude de zone | OK | Recompte SQL identique à l'écran, déterministe |
| C | Pièges / Risques | OK | Outil ≡ fiche ; phrase « rattachement non certifié » à reformuler |
| D | Remonter le temps | À corriger | Flou = overzoom source z15→z17 ; étiquette sous la poignée |
| E | Comparaison | À corriger | Badge « sourcé » trompeur sur « Règle non renseignée » |
| F | Assemblage | À corriger | Démolition non chiffrée ; double « +380 m² » (bug d'affichage) |
| G | Taxe d'aménagement | OK | Deux relevés distincts (taux communal vs barème), pas un bug |
| H | Scan / Unités foncières / Successions | À corriger | Bandeau Scan patrimoine somme la gestion avec la propriété |
| I | Piscines | OK | Confirmées = FLAIR / 2 IA ; à confirmer = CoSIA seule ≥ 8 m² |
| J | Monuments historiques | À corriger | MH servis seulement en abords/SUP ; pas de couche dédiée, sites partiels |
| K | ERP (Géorisques) | OK | Faisable, API `resultats_rapport_risque` ~2 s/parcelle |
| L | Emplacements réservés | À corriger | Numéro (`txt`) non servi ; fiche générique, aucun bénéficiaire |
| M | Voiries | À corriger | Plancher donné à des voiries ; aucun test « parcelle = voirie » |
| N | Lotissements | À corriger | Aucun marqueur dédié ; seuls signaux indirects partiels |

---

## Lot A — Gabarit : vue 3D admin
**À corriger** (le code est intact ; l'accès est seulement conditionné)
- La vue 3D existe et **fonctionne** : testée en direct sur `97415000CM0169`, le bouton « Vue 3D du terrain réel » s'affiche et la visionneuse s'ouvre (canvas Three.js rendu, 0 erreur). Capture `captures/A-gabarit-3d-viewer.png`.
- Où : composant `frontend/src/components/outils/GabaritViewer3D.tsx`, importé en lazy (`Gabarit.tsx:10-11`), monté sous `<Suspense>` au clic (`Gabarit.tsx:609-612`).
- Accès : bouton `data-gabarit-viewer-3d` (`Gabarit.tsx:602-607`), gardé par `admin && target && res` ; `admin = moi.role==='admin' || (moi!=null && moi.mode!=='compte')` (`Gabarit.tsx:301`). Donc le bouton n'apparaît **que** pour un admin **et** une fois le gabarit calculé.
- Commit qui a coupé l'accès : **aucun**. `git log -S "GabaritViewer3D"` ne montre que des ajouts (588accb99, GABARIT-3D-1, 11/11) et un renommage/déplacement du bouton (PDF-RETOUCHES-1 n°22). Le fichier et le bouton sont à HEAD.
- Pourquoi « disparu » pour Vic : (1) la **garde admin** — un compte pilote a `mode==='compte'` sans `role==='admin'` → `admin=false` → bouton masqué ; (2) les deps `three` + `geographiclib-geodesic`, déclarées dans `frontend/package.json:17-22`, doivent être **installées dans le bundle déployé** (un `node_modules` périmé les perd — c'était le cas d'un des liens du poste).
- À faire pour la remettre : s'assurer que le compte de Vic porte `role='admin'` (ou ajuster la garde), et que le déploiement a bien `npm ci` avec `three`/`geographiclib-geodesic`. Aucune modification de logique nécessaire.

## Lot B — Étude de zone
**OK**
- Endpoint `POST /outils/etude-zone` (`src/labuse/api/app.py:8896`, calcul `src/labuse/zone.py:1130`). Témoin `97415000CM0169`, cercle 1 km exact (buffer géographique, `app.py:8973`), 312 ha.
- Recompte SQL sur la **même** géométrie renvoyée par l'API = **identique** sur les 7 sections : Population (hab. 3398 / ménages 1281 / niveau de vie 19 460 € ; `zone.py:161`), Économie (postes 364–708, 457 étab. ; `zone.py:248`), Immobilier (12 ventes 12 mois, médian bâti 2 820 €/m² via `percentile_cont` déterministe ; `zone.py:430`), Foncier (top PM Commune/SHLMR/EPFR ; `zone.py:830`), Contraintes (A 42 % / U6b 18 %… + PPR 17 % ; `zone.py:525/860`), Équipements (BPE), Dynamique (75 logements Sitadel ; `zone.py:585`).
- Déterminisme : 2 appels identiques. Nuance : l'endpoint mémoïse (`_ETUDE_ZONE_MEMO`, `app.py:8908`), donc le 2ᵉ appel sort du cache ; aucun échantillonnage aléatoire dans le SQL, tris stabilisés (`ORDER BY … , siret`, `zone.py:305`).
- Millésimes INSEE servis : Filosofi **2021** (carreaux 200 m), RP **2023** (IRIS, structure d'âge), BPE **2025**, SIRENE **2026-09**, DGFiP PM **2026**, DVF jusqu'au 30/06/2026, Sitadel jusqu'au 02/11/2026, Arcep 2026_T1.
- Populations de référence (fin déc. 2026) : **l'Étude de zone ne les utilise pas** (aucune `population_legale` dans `zone.py`). Le loader est `labuse population-legale-sync` (`cli.py:1573` → `ingestion/population_legale.py`), millésime N−3 ; derrière, il met à jour la table `population_legale` + `data_sources` → l'empreinte de fraîcheur → `labuse rebuild` régénère la **fiche commune** (pas l'Étude de zone).
- Améliorations (max 3) : (1) la note dit « Filosofi 2021 » en dur (`app.py:9024`) — le lire via `data_sources` pour éviter un futur mensonge daté ; (2) prévoir un bypass de cache pour la recette (sinon le test de déterminisme ne prouve que le cache) ; (3) RAS sur les calculs.

## Lot C — Pièges et risques
**OK** (outil ≡ fiche) ; la phrase « rattachement non certifié » est du jargon à reformuler
- Témoin `97415000CM0169`. L'outil « Pièges » (`POST /modules/duediligence`, `modules.py:2208`) appelle **exactement** la même fonction que la fiche : `servitudes.contraintes_parcelle` (`servitudes.py:645`). Comparaison item par item (curl des deux) : **identiques** — 5 contraintes, mêmes libellés/sources/dates : classement sonore cat. 3 (Cerema 12/2023), DPU (GPU), OAP 6.1 Pôle Lacroix, clause logements aidés L151-15, aléa mouvement de terrain faible 100 % (DEAL, PAC 17/02/2014). Aucun écart de données.
- Nuance d'affichage (pas une contradiction) : la fiche §Risques n'affiche pas DPU/OAP/clause (déplacés en §Urbanisme, filtre `risques.tsx:97` `l.layer !== 'sup'`) ; l'outil les montre tous. Même socle de faits.
- La mention « (rattachement à la révision générale non certifié) » vient de la valeur `piece_objet` stockée dans **`config/veille_plu.yaml:283`** (Saint-Paul ; idem Saint-Denis `:199`), émise via `fiche_commune.py:432/454` dans `source_citation` quand `procedure ∈ {revision_plu,…}`. Fait réel : le seul acte daté connu est la **publication GPU** du document (97415_PLU_20251217) ; LABUSE ne peut pas prouver que cette publication est un acte de la révision générale.
- Remplacement simple proposé : **« dernier document d'urbanisme publié au Géoportail (sa place dans la révision en cours n'est pas confirmée) »**.

## Lot D — Remonter le temps
**À corriger** (le clic fonctionne ; deux vrais défauts : flou et étiquette)
- Témoin `97415000CN0355`. Reproduction du clic parcelle (via l'instance exposée `window.__labuse_tm`, chemin réel `onPick`) : clic sur un voisin → re-désigne la parcelle (`setParcelPrefill`→ M08 `designer`, `ModulePanel.tsx:1333-1352`), le comparateur **suit et recentre** (z17), les 2 fonds restent **synchronisés**, **aucune erreur JS**. Ce n'est donc pas un crash. Effet de bord : `designer()` ouvre/garde la **fiche** de la parcelle (`select(c)`, `ModulePanel.tsx:1345`) et émet un `setFlyTo zoom:18` redondant sur la carte principale masquée (`ModulePanel.tsx:1346`) + double `getFiche`.
- **Flou 1950-1965 = oui, au-delà du zoom natif.** La source `bm-ortho-1950` a `maxzoom: 15` (`frontend/src/components/map/basemaps.ts:67`, commentaire « s'arrête ~z15 »), or le comparateur `jumpTo({zoom:17})` (`TimeMachine.tsx:172,181,238`) → sur-zoom ×4 (2^(17−15)). Rien à corriger côté données (résolution réelle de la source 1950) ; palliatif : plafonner le zoom du fond ancien à son `maxzoom` plutôt que forcer z17, ou l'indiquer. Capture `captures/D-temps-after-click.png` (gauche flou vs droite nette).
- **Étiquette sous la poignée = confirmé.** Le marqueur IDU a `z-index:auto` (`TimeMachine.tsx:220-235`) et la poignée du volet est `z-10` (`TimeMachine.tsx:271`) ; mesuré : chevauchement en X → la poignée passe **au-dessus** de l'étiquette. Correctif : donner au marqueur un `z-index` > 10 (ou ancrer l'étiquette hors de l'axe de la poignée).

## Lot E — Comparaison
**À corriger** (valeurs du tableau fidèles ; 1 badge trompeur)
- Témoins `97415000CP1277 / CP1179 / CP1278` (Saint-Paul, U3c). `GET /compare` comparé à `GET /parcels/{idu}` : aucune divergence — Surface 834/818/834 = contenance ; Bâti 12/32/14 % = emprise_bâtie/contenance ; Zone U3c ; Hauteur « 12 m faîtage · 9 m égout » = règle PLU (la fiche `hauteur_faitage_m` est le bâti **existant**, grandeur différente) ; Propriétaire « non déterminé » partout. Tableau fidèle.
- **Badge « sourcé » sur « Emprise au sol maximale : Règle non renseignée ».** Le badge n'est **pas** dérivé de la valeur : il est statique par ligne. `ComparePanel.tsx:85` définit la ligne Emprise avec `prov:'source'` en dur, et `ComparePanel.tsx:418` rend `<ProvBadge prov={row.prov}/>` une fois par ligne, jamais conditionné à la présence d'une valeur. Même quand l'API renvoie `emprise_ces_etat="non_renseigne"` + source `null` (`app.py:10730-10732`), le badge « sourcé » s'affiche. Correctif : passer `prov` par cellule, ou neutraliser le badge quand `emprise_ces_etat="non_renseigne"` (même défaut latent possible sur « Hauteur »).
- « Propriétaire : non déterminé » identique sur les 3 ? **Oui** — les 3 fiches servent `proprietaire_moral=null`, `/compare` renvoie `proprietaire="non_determine"`, et `parcelle_personne_morale` = 0 ligne pour les 3. Vrai « non déterminé » (aucune personne morale), cohérent fiche/tableau/DB.

## Lot F — Assemblage
**À corriger** (charge foncière = résultat vrai mais trompeur ; double « +380 » = bug)
- Témoins `97415000CN0479 + CN0480 + CN0397` (assiette 1 532 m², Usdu). Source `POST /moteurs/assemblage` (`moteurs.py:232`).
- Bilan à rebours : `charge_fonciere.central = 49 515 €`, `par_m2_terrain = 32` (= 49515/1532, `assemblage.py:581`). Formule `cf = ca·coef − (cc_bas+cc_haut)/2 − cout_vrd` (`bilan.py:1305`), `coef = 1 − (marge 9 % + frais 12 %) = 0,79`. Ce n'est **pas** un bug de calcul : 32 €/m² est faible parce que l'opération est petite/dense (construction + marge + VRD mangent presque tout le CA), **pas** parce que le foncier vaudrait 32 €/m². Mais c'est **trompeur** affiché à côté du terrain nu à 274 €/m² : la charge foncière est un **résiduel** (ce qui reste pour le foncier après travaux), pas un prix de terrain.
- Bâti existant / démolition : le bâti (297 m² = 141+51+105) est **mesuré** (`sdp_existante_totale_m2`), mais sa **démolition n'est jamais chiffrée** — `bilan.py:1304-1306` n'a aucun poste démolition. L'alerte existe sans montant (`reperes.py:253-254`). Donc 50 k€ est **optimiste** du coût de démolition.
- « Après démolition : +380 » = « Si conservé : +380 » alors que la table donne 276+32+0 : **bug confirmé**. Les deux « +380 » refont la **même** soustraction `677 − 297` — « après démolition » : `sdp_terrain_libere − sdp_existante` (`moteurs.tsx:465`) ; « si conservé » : `sdp_bati_conserve_m2 = max(0, 677−297)=380` (`assemblage.py:579`, servi `moteurs.py:453`, affiché `moteurs.tsx:375`). Or la colonne « Conservé » de la table somme les résiduels **par fiche** 276+32+0 = **308** (`moteurs.tsx:596`). L'écran devrait afficher « Si conservé : +308 m² » (et réconcilier les deux méthodes).

## Lot G — Taxe d'aménagement
**OK** (deux dates = deux relevés distincts, pas une incohérence)
- Témoin `97415000CN0489` : **introuvable au cadastre** dans cette base ; mécanisme vérifié sur `97415000CN0003` (même commune/taux).
- Les deux dates viennent de **deux sources distinctes** et mesurent deux choses :
  - **« relevé le … »** (frontend `TaxeAmenagement.tsx:423` = `taux_communal_maj_at`, servi `taxe_amenagement.py:132`) = colonne DB **`taxe_amenagement_taux.maj_at`** (`DEFAULT now()`, DDL `:56`) : horodatage d'**ingestion de notre relevé du TAUX communal** (DELTA/DGFiP). En base aujourd'hui `maj_at = 2026-12-05` pour 97415 ; la valeur « 26/09/2026 » vue à l'audit était le relevé DELTA de l'époque (`taxe_amenagement.py:71`).
  - **« vérifié le … »** (frontend `TaxeAmenagement.tsx:439` = `c.meta.releve_le`) = **`config/taxe_amenagement.yaml:12`** (`2026-11-26`) : date où nous avons vérifié le **BARÈME national** (valeurs forfaitaires au m², part départementale), pas le taux communal.
- « 13/12/2026 » = date du jour ; elle n'apparaît que si `maj_at`/`releve_le` valait aujourd'hui. Aucune date de relevé n'est dérivée de `today_reunion()` à l'affichage — ce sont deux horodatages stockés. Donc **pas un bug** : deux questions (quand a-t-on relevé le TAUX communal vs vérifié le BARÈME).
- Amélioration (clarté) : libeller « taux communal relevé le … » et « barème vérifié le … ».

## Lot H — Scan patrimoine · Unités foncières · Successions
**À corriger** (2 outils OK ; 1 défaut réel sur Scan patrimoine)
- **Scan patrimoine** (`GET /modules/patrimoine`, `modules.py:344`). Témoins CBO TERRITORIA (SIREN 452038805, gros) et 4C IMMOBILIER (750242364, petit). Tous les chiffres recomptés en SQL sont **exacts** (CBO : 1946 parcelles, propriété 1933 / gestion 13, 26 744 224 m², 1626 nus / 320 bâtis, 1027 en U/AU). **Défaut :** les tuiles « Chiffres clés » (surface totale, nus/bâtis, en U/AU, `n_actionnables`) somment **toutes** les parcelles, **gestion comprise** (`modules.py:492-549`), alors que le bloc par-droit sépare bien (`modules.py:531-548`). Preuve : 4C IMMOBILIER est **syndic (droit S), 0 propriété**, mais l'outil « ce qu'il possède » affiche « 3 parcelles · 3 bâtis · 3 en U/AU ». Correctif : exclure gestion/autres des agrégats de tête, comme le font déjà Successions (`modules.py:1619`) et Unités foncières (`modules.py:1811`). Boutons/textes : OK.
- **Unités foncières** (`GET /modules/blocs`, `modules.py:1747`) : CBO 208 blocs = recompte SQL 208 ; 4C (syndic) → 0 bloc (filtre propriétaire-seul correct) ; exclusion des publics + palier `n_min` OK. **OK.**
- **Successions à venir** (`GET /modules/successions`, `modules.py:1430`) : total 742, filtre radiées cohérent, dates signal/RNE servies, filtre propriétaire-seul exclut syndic/gérant (`modules.py:1619`). Boutons/pagination/textes OK. **OK.**

## Lot I — Piscines
**OK** (règle claire et sourcée)
- L'outil et la fiche lisent le point unique `src/labuse/piscines_servies.py` sur la table DB `piscines` (colonne `statut`). « Confirmées » = `statut='servie'` ; « à confirmer » = `statut='a_confirmer'` (`piscines_servies.py:18-20`).
- La séparation n'est **pas** un seuil sur un score unique : le `statut` est fixé à l'ingestion (`ingestion/piscines_fusion.py`) selon la classe/source de la détection :
  - **servie (confirmée)** : toute détection FLAIR (`:101`) + CoSIA sous-type `confirmee` (`:121`). FLAIR = détecteur mesuré (concordance FLAIR∪CoSIA ≈ 100 %).
  - **a_confirmer** : CoSIA seule sous-type `probable` **ET surface ≥ 8 m²** (`PROBABLE_FLOOR_M2 = 8.0`, `:123`) — précision mesurée 30–60 %.
  - **ecartee** (jamais servie) : CoSIA `rare`, ou `probable` < 8 m² (`:122-124`).
- En base : `servie` = 12 576, `a_confirmer` = 11 706, `ecartee` = 26 234.
- Phrase pour le « i » : **« Confirmées = piscines vues par la détection photo FLAIR (ou confirmées par les deux IA). À confirmer = vues par la seule IA CoSIA avec une surface d'au moins 8 m² ; détection probable à vérifier sur place. »**

## Lot J — Monuments historiques
**À corriger** (couches présentes mais indirectes / partielles)
- Couches de la carte (panneau « Couches », famille « Patrimoine ») qui portent du MH :
  - **« ABF / Monuments »** (`kind='abf'`, libellé `frontend/src/lib/layers.ts:39` ; couverture « Périmètres des monuments historiques », `couverture.py:131`) : **202** périmètres d'**abords** (tampons ~500 m autour des MH, base Mérimée, `ingestion/abf_merimee.py`). C'est ce qui montre les **abords ABF** ; le popup porte protection (classé/inscrit MH), dénomination, réf. Mérimée.
  - **« Servitudes (SUP) »** (`kind='sup'`, libellé `layers.ts:20`) : inclut les sous-types **AC1 « Monuments historiques »** (6), **AC2 « Sites inscrits et classés »** (11), **AC4 « Secteur sauvegardé / AVAP »** (1) — libellés `lib/format.ts:365` — mêlés aux PM1/PM2/EL10 (hors patrimoine).
- Ce qui **manque** : (1) aucune couche **dédiée** aux monuments eux-mêmes (les immeubles protégés en points) — ils ne sont servis que comme tampon 500 m et comme assiette SUP AC1 (6) ; (2) les **abords** sont des tampons ~500 m (« covisibilité à instruire »), pas les **périmètres délimités des abords** (PDA) réels ; (3) les **sites classés/inscrits** ne sont que 11 (SUP AC2), couverture partielle (SUP ingérée pour certaines communes seulement, cf. `seed_sources.py:391`).
- Sources pour La Réunion : base **POP / Mérimée** et **Atlas des patrimoines** (Ministère de la Culture) pour les monuments + PDA ; **GPU** (assiettes SUP AC1/AC2/AC4) pour une couverture complète des 24 communes (`ingestion/sup_gpu.py`) ; **DREAL OI / INPN** pour les sites classés et inscrits.

## Lot K — ERP (état des risques officiel)
**OK** (faisable)
- Géorisques est **déjà intégré** (connecteur `src/labuse/connectors/georisques.py:22`, base `https://www.georisques.gouv.fr/api/v1`, notes `NOTES_GEORISQUES.md`) ; `spatial_layers` stocke déjà aléas / sols pollués / cavités / ICPE. Mais l'**état des risques officiel (ERRIAL)** n'est pas encore produit.
- Endpoint clé (non utilisé) : `GET /api/v1/resultats_rapport_risque?latlon=<lon,lat>` → ERRIAL complet en **JSON structuré** (un seul paramètre : latlon OU code_insee OU adresse).
- Testé en direct sur les 3 témoins (centroïdes `parcels`), tous **HTTP 200**, commune bien résolue : `97407000AL1617` → Le Port ; `97415000CM0169` → Saint-Paul (JSON **2,1 s**) ; une parcelle Saint-Denis (JSON **2,0 s**). Réponse **par lat/lon** (le centroïde parcelle contourne le piège INSEE : 97407 = Le Port).
- Contenu : `risquesNaturels` (inondation, submersion, séisme, mouvement de terrain, recul trait de côte, retrait-gonflement argiles, volcan, cyclone, feu, radon) + `risquesTechnologiques` (ICPE, sols pollués, TMD, barrage, minier), chaque risque avec `present` + double statut `libelleStatutCommune`/`libelleStatutAdresse` — exactement la matière d'un état des risques.
- Le PDF officiel `GET /api/v1/rapport_pdf?latlon=…&code_insee=…` existe (≈2,4 Mo) mais **peu fiable** (connexions coupées, 404 au retry) → à traiter en async/streaming ou en lien, pas en téléchargement bloquant.
- Implémentation recommandée : `ST_Centroid(parcels.geom)` en 4326 → `latlon` → `resultats_rapport_risque` → composer l'état des risques ; réutiliser `GeorisquesConnector._get` (retry/throttle déjà en place, `georisques.py:36`). ~2 s/parcelle, sans clé API, compatible 974.

## Lot L — Emplacements réservés
**À corriger**
- **2 251 ER** en base (`spatial_layers`, `kind='plu_gpu_prescription'`, `subtype='05'`), sur **20/24 communes** (4 sans aucun ER). Par commune : Saint-Denis 493 · Saint-Pierre 346 · Entre-Deux 212 · Saint-Louis 164 · Saint-Joseph 158 · Le Tampon 158 · Saint-Paul 155 · Cilaos 98 · Salazie 90 · Saint-Benoît 62 · La Plaine 61 · La Possession 53 · Bras-Panon 50 · Trois-Bassins 41 · Sainte-Suzanne 27 · Les Avirons 25 · Le Port 24 · Sainte-Marie 15 · L'Étang-Salé 15 · Sainte-Rose 2.
- Label exploitable (n° + objet + bénéficiaire tous présents) : **0 %** — **aucun champ bénéficiaire** n'existe. Seuls `attrs->libelle` (objet, texte libre) et `attrs->txt` (= le numéro d'ER, ex. « 8 », « a ») ; or **`txt` n'est jamais lu**. Libellés portant n° + objet : **12,1 %** (273/2 249) ; dominants génériques « Emplacement réservé » ×741 (dont typo « Empalcement réservé » ×149).
- 5 exemples bruts (Les Avirons, `libelle | txt`) : « …installations d'intérêt général | 8 » · « …logements/mixité sociale | b » · « …logements/mixité sociale | a » · « …voies publiques | 2 » · « …voies publiques | 1 ».
- Fiche d'une parcelle touchée : `_dispositifs_block` sert `"er":[{libelle, part_pct}]` (`app.py:6361`, filtre `SEUIL_ER_PART_PCT=0,1 %`, `servitudes.py:84`) — **objet générique seul, sans n° ni bénéficiaire**. Vérifié : `97401000AM0323` → `[{"libelle":"Emplacement réservé pour logements/mixité sociale","part_pct":100}]`.
- Communes sans label — liste dans le règlement PLU ingéré ? **Non** : pour Saint-Denis, `plu_reglement_extrait` ne cite « emplacement réservé » que 4 fois, toutes génériques (la liste des ER est une **annexe** du PLU non ingérée).
- Correctifs : (1) servir `attrs->txt` comme numéro (donnée déjà présente, 2 250/2 251 non vides) ; (2) aligner la fiche sur le rescue/veto de la cascade (`phase1.py:429-460`) ; (3) ingérer l'annexe « liste des ER » pour l'objet + le bénéficiaire.

## Lot M — Voiries
**À corriger** (plancher constructible donné à des voiries)
- Les 7 parcelles de Le Port sont des voiries/parkings ; **4** reçoivent une enveloppe constructible (h 16 m), 3 sont « non calculable » par accident (bâti/raccordement manquant, pas par détection voirie). Les 3 signaux concordent :

| idu | gabarit (app) | (a) axe voirie ∈ parcelle | (b) ST_Crosses | (c) CoSIA imperm / bâti / forme P²/A |
|---|---|---|---|---|
| 97407000AS1279 | non calculable | 136 m | oui | 78 % / 3 % / 132 |
| 97407000BB0009 | **plancher** 1422 m², 16 m | 186 m | oui | 58 % / 0 % / 40 |
| 97407000BA0004 | **plancher** 1473 m², 16 m | 166 m | oui | 92 % / 0 % / 43 |
| 97407000AL1617 | non calculable | 0 m | non | 92 % / 2 % / 31 (parking) |
| 97407000BD0250 | **plancher** 470 m², 16 m | 321 m | oui | 82 % / 2 % / 237 |
| 97407000AK1043 | **plancher** 137 m², 16 m | 178 m | oui | 78 % / 7 % / 146 |
| 97407000AK1537 | non calculable | 108 m | oui | 62 % / 6 % / 167 |

- Faux positifs (plancher donné à une voirie) = **4/4** parmi celles que l'app calcule. Propriétaires : 4 Commune du Port, 2 Office HLM (signal secondaire). Sur 100 parcelles zone U (échantillon `ORDER BY md5(idu) LIMIT 100`) : axe >10 m = 8 ; ST_Crosses = 11 ; CoSIA imperm >50 % + bâti <10 % = 12 ; **règle combinée = 3-5**.
- Cause : `src/labuse/gabarit/builder.py:412` `build_gabarit_input()` calcule le gabarit **uniquement** d'après les règles de zone, **sans tester que la parcelle elle-même est une voirie**. La détection « parcelle-voirie » existe (`src/labuse/gabarit/limites.py:92` `is_private_road_parcel`, seuil axe interne 3 m, SQL `limites.py:518`) mais n'est appliquée qu'aux **voisins** (classer une arête en « voie »), jamais au sujet.
- Règle recommandée : flaguer inconstructible (motif « parcelle de voirie / domaine public ») si axe BD TOPO (`spatial_layers kind='voirie'`, hors Sentier/Escalier) ∩ parcelle **> 10 m** **ET** bâti CoSIA < 10 % **ET** imperméable CoSIA > 60 % ; brancher le cas parking sans axe (imperm > 85 % + 0 bâti + forme allongée).
- Catégories de propriétaire distinguables (`parcelle_personne_morale`, colonnes `groupe`/`groupe_label`/`forme_juridique`) : 1 État · 2 Région · 3 Département · **4 Commune** (25102) · **5 Office HLM** (7445, bailleur social) · 6 SEM · 9 Établissements publics · 0 société (via `forme_juridique` SA/SARL/SCI). **Le particulier n'est pas dans la table** (personnes physiques absentes) → parcelle sans ligne = particulier par défaut, non certifié.
- Ortho : les 3 « non calculable » (AS1279 / AL1617 / AK1537) sont des voiries/parkings d'après les signaux ; **non reconfirmés visuellement** (le viewport carte ne se montait pas dans le harnais d'audit) — à valider à l'œil avant toute règle automatique.

## Lot N — Lotissements
**À corriger** (aucun marqueur dédié ; seuls des signaux indirects, partiels, non recoupés)
- La base n'a **aucun champ « cette parcelle est dans un lotissement »** (ni colonne, ni table de rattachement). `src/labuse/implantation/lotissement.py` est un **outil d'étude** (dessine des lots sur une assiette), pas un détecteur d'appartenance. Les autres « lotiss » = parsing PLU / dico de voies / export.
- 3 signaux indirects, chacun limité : permis d'aménager `sitadel_permits type='PA'` (951, IDU = l'assiette déposée, souvent disparue au cadastre) ; `adresses.voie` BAN « lotissement » (texte libre, bruité) ; adresse DVF (marginal).
- Comptes flaggables (SQL exact) : PA → parcelles encore au cadastre = **659** ; voie BAN « lotiss » = **4 362** (distinct idu) ; recoupement PA ∩ voie-lotiss = **0** (les deux signaux ne se superposent pas → aucun fiable seul).
- Correctif : table dérivée `parcel_lotissement` par rattachement **spatial** des lots au périmètre géométrique du PA (pas aux `idu_codes` périmés) + appoint `adresses.voie ILIKE '%lotiss%'`, provenance par source. En l'état, le seul « lotissement » servi est une étude de faisabilité, pas un constat.
