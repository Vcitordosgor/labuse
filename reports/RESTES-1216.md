# RESTES-1216 — ce qui reste des mandats COCORICO-1 à RETOURS-1216

Audit en lecture seule du 16/12/2026, sans aucune correction. La prod sert **8df1cdce3** (readyz
`deploy:8df1cdce3a67`). Un point est « en prod » si son commit est ancêtre de 8df1cdce3, si son effet
est encore dans ce code, et si les données dont il a besoin existent **en prod**. Ces données ont été
vérifiées par requêtes SELECT, en lecture seule, avec un délai maximal de 60 s.

Les empreintes de plusieurs fichiers ont été comparées entre 8df1cdce3 et `/opt/labuse/app` : elles
sont identiques (app.py, projets.py, gabarit.py, sup_gpu.py, erp.py, abf_merimee.py, Fiche.tsx,
Gabarit.tsx…).

Statuts utilisés : **pas fait** · **fait mais pas en prod** · **fait et en prod** · **abandonné**.

---

## 1. Pas fait, ou sans effet réel en prod

| Mandat | Point | Statut | Preuve |
|---|---|---|---|
| RETOURS-1216 / CASCADE-SPH | Ligne « ravine » des fiches de Saint-Philippe (AO0455 affiche « hors voisinage ») | **Pas fait : arrêté avant écriture, à la demande de Vic** | Saint-Philippe passerait à 20,4 %, contre 3,5 % pour Saint-Joseph et 4,8 % pour Sainte-Rose, soit plus du double. Les tronçons chargés ne sont pas de la même nature : voir § 6. |
| COCORICO-2 pt 1 | Vue 3D du Gabarit ouverte à tout compte | **Sans effet pour un client** | Le bouton s'affiche pour tous (54f1d3b6f, `Gabarit.tsx:623`). Mais en prod, `/outils/gabarit/scene/{idu}` et les autres routes de la vue 3D appellent toujours `_exiger_admin` (`/opt/labuse/app/src/labuse/api/gabarit.py:232,241,263,288,315,338`). Un compte client reçoit donc un 403 et voit « Scène indisponible. ». COCORICO-AUDIT-1 constat A est dans le même cas. |
| COCORICO-2 pt 5 | Scan patrimoine : chiffres clés sur la propriété seule (4C IMMOBILIER → 0, CBO → 1 933) | **Fait mais pas en prod (donnée absente)** | Le code est en prod (409bb09d9, `modules.py:378-379,488-504`). Il ne distingue la propriété de la gestion que si la table `parcelle_pm_droit` existe. Or en prod `to_regclass('parcelle_pm_droit')` est vide (en local : 178 224 lignes). Résultat en prod : 4C IMMOBILIER → 3 parcelles, CBO TERRITORIA → 1 941. COCORICO-AUDIT-1 constat H est dans le même cas. |
| COCORICO-3 L3c | Monument montré avec sa protection (classé / inscrit) | **Fait mais pas en prod (donnée absente)** | Le code est en prod (`abf_merimee.py:64`, popup `couches_sans_toggle.yaml:120`). Mais en prod, `attrs ? 'protection'` vaut **0/202** pour `monument` et 0/202 pour `abf` (en local : 202/202 et 202/202). Les points prod ont été créés le 15/12 à partir des tampons, qui n'avaient pas la protection. La ligne « Protection » de la popup est donc vide en prod. |
| COCORICO-1 pt 10 / R1 | Export Excel sans colonne vide | **Fait, sauf pour l'export Retenues** | Les 3 exports n'ont plus la colonne pièges (`listes_xlsx.py:45-50`). Mais l'export **Retenues** écrit `zone_plu`, `sdp_restante_m2` et `proprietaire_pm` à `None` (`projets.py:1375`) : il reste 3 colonnes vides dans le fichier client. |
| COCORICO-1 pt 9 | 5 liens externes de l'en-tête : l'adresse si elle existe, sinon le centre de la parcelle | **Testé, aucune correction** | Aucun commit. `fiche/liensExternes.ts:12-66` : Pages Jaunes et Errial se replient sur la **commune** ; Géoportail, Maps et Earth prennent **toujours** le centroïde, même quand l'adresse existe. Le rapport disait « 15/15 bons ». |
| COCORICO-AUDIT-1 J-2 | Abords MH : vrais périmètres délimités (PDA) au lieu de tampons de 500 m | **Pas fait** (aucun mandat) | Prod : `abf` = 202 tampons, aucune couche PDA. La SUP ac1 (6 objets) sert seulement à masquer une ligne (`servitudes.py:705-708`). |
| COCORICO-AUDIT-1 L-2 | Fiche ER alignée sur le rattrapage / veto de la cascade | **Pas fait** | `app.py:6359-6361` filtre encore seulement sur `SEUIL_ER_PART_PCT` (la cascade : `phase1.py:429-460`). |
| COCORICO-AUDIT-1 L-3 | Bénéficiaire des ER, annexe « liste des ER » | **Pas fait** (renvoyé à un mandat à part) | `emplacement_reserve.py:9` « Aucun bénéficiaire ». Prod : 5 ER sur 2 256 ont `attrs.beneficiaire`, et aucun code ne le lit. |
| COCORICO-AUDIT-1 N | Marqueur « parcelle en lotissement » | **Pas fait** (aucun mandat) | Prod : `to_regclass('parcel_lotissement')` est vide ; aucun code. |
| COCORICO-AUDIT-1 B (2) | Contournement du cache de l'Étude de zone pour la recette | **Pas fait** (non retenu) | `app.py:9015,9041` : `_ETUDE_ZONE_MEMO` sans paramètre de contournement. |
| FUSION-1215 étape 8 | Données nécessaires en prod : `scripts/reattribuer_voirie_169.py`, recalcul plu-fix-1 | **Pas fait** (consigne Vic du 16/12 : ne rien lancer) | Liste préparée en lecture seule : `~/Desktop/deploiement-1215/voirie/` (11 tronçons isolés). |
| MENAGE-1215 E | 11 fichiers non suivis de sources-fix-4 | **Pas fait** (consigne : n'en ajouter aucun) | 8 sont des doublons des .gz déjà commités. Restent uniques : zone_avant_apres.csv (23 Mo) et 2 téléchargements SUP bruts. À décider. |

## 2. Fait mais pas en prod (hors cas ci-dessus)

| Mandat | Point | Statut | Preuve |
|---|---|---|---|
| FUSION-1215 | feat/estimer-maisons-calibration-2 (contient feat/estimer-astra-1) | **Écartée (pas en prod)** | Conflits avec le rendez-vous vendeur de main. `git cherry 8df1cdce3 origin/feat/estimer-maisons-calibration-2` : 8 commits absents. Branche sur GitHub (3cd0e067d). |
| FUSION-1215 | verification/backend-collecte | **Écartée (pas en prod)** | Elle touche l'Étude, exclue d'office. 4 commits absents. Branche sur GitHub (e458587bb). |
| COCORICO-3 L3g | SUP AC1/AC2/AC4 rejouée sur 24 communes | **Fait en local seulement**, sans conséquence | La prod n'a jamais reçu l'ingestion. Elle garde les données d'origine, identiques au local restauré : 417 SUP, empreinte `81ff441d…` des deux côtés. |
| RETOURS-1216 | Table de sauvegarde `spatial_layers_bak_retours1216_sph` | Gardée volontairement jusqu'au ~23/12 (Vic) | — |

## 3. Abandonné (décision)

| Mandat | Point | Preuve |
|---|---|---|
| COCORICO-AUDIT-1 M (cause) | `build_gabarit_input` ne teste pas « parcelle = voirie » ; plancher dans le scoring et le résiduel | COCORICO-4 imposait « aucune modification du scoring, du résiduel ni des runs servis ». `builder.py:418` est inchangé ; seul l'affichage est corrigé. |
| COCORICO-AUDIT-1 G | Libellés « relevé le » / « vérifié le » des dates de la Taxe | Sans objet : les dates ont été retirées (1057d9c47, `TaxeAmenagement.tsx:216,424`). |

## 4. Fait et en prod

### COCORICO-1 (fusion 0979a1b42, 27 commits COCORICO tous ancêtres de 8df1cdce3)
| Point | Preuve |
|---|---|
| 1 Cartes Outils de hauteur égale | ff1458b9d `Rail.tsx:131` |
| 2 Titre Annuaire PLU | afb504e61 `PluAnnuaire.tsx:160` |
| 3 « Lien vérifié » retiré | ea3e99407 ; chaîne absente du bundle prod |
| 4 Alignement des « i » et badges | c77adb824 `PluAnnuaire.tsx:201,204` |
| 5 Icône des Études au survol | ccecc656f `DocumentsView.tsx:76,98` |
| 6 Projets triés par création | dba295e5b `ProjetsPanel.tsx:147,197` |
| 7 L'œil ouvre la fiche sur le projet | 2d5b1bb2f `ProjetKanban.tsx:499` |
| 8 Pied de fiche à 4 boutons | e7e0303b8 `Fiche.tsx:2781-2797` ; `data-pied-acquereur` dans le bundle prod |
| 11 Nouveaux propriétaires → Scan patrimoine | f2516eea3 `ScanPatrimoine.tsx:22,201` |
| 12 Dates de mise à jour retirées, JJ/MM/AAAA | 1057d9c47 `blocB.tsx:89-102` |
| R2 Plafond 3 000 annoncé | 87fc7b195 ; libellé dans le bundle prod |
| R3 Export Analyse = nombre affiché | db41d06c3 `app.py:3988-4050` (comptes non relancés) |
| R4 « état et aléas DEAL » retiré | 1b5dc53da `blocB.tsx:25-28` : filtre défensif, chaîne jamais reproduite ; à voir à l'écran sur CM0169 |
| 14/12 Date de l'export au fuseau Réunion | dd992c0ea `listes_xlsx.py:34` |

### COCORICO-2 (fusion 284079af2)
| Point | Preuve |
|---|---|
| 2 Remonter le temps (zoom natif, étiquette, clic sans fiche) | c6db181fc `TimeMachine.tsx:70,235`, `ModulePanel.tsx:1343-1347` |
| 3 Pas de badge si règle non renseignée | 988dc1421 `ComparePanel.tsx:85,93` |
| 4 Assemblage « Si conservé » + démolition | 7c96144cf `moteurs.py:468`, `moteurs.tsx:546-553` ; textes dans le bundle prod |
| 6 Phrases Pièges Saint-Paul / Saint-Denis | a3e5a7a97 `veille_plu.yaml:199,283` (identique en prod) |
| 7 « i » des piscines | 02666b5a2 `ProspectionSolaire.tsx:35` |
| 8 Millésime Filosofi lu en base | 480a1e204 `app.py:9158` ; prod « millésime 2021 ». « Filosofi 2021 » reste écrit en dur ailleurs, `app.py:8952,5865`. |

### COCORICO-3
| Point | Preuve |
|---|---|
| L1 Outil ERP Géorisques (étude, serveur, liste, PDF en tâche de fond, mention 6 mois, bouton fiche, page Dossier, registre) | 3f6be9ba8, a6fca7592 : `erp.py`, `georisques.py:130-176`, `ERP.tsx`, `risques.tsx:110`, `miroir.py:2152` |
| R1 Repli PDF LABUSE d'une page | dac7c2815 `erp.py:119` ; « PDF LABUSE » dans le bundle prod |
| L2 Numéro d'ER partout, faute corrigée, renvoi à l'annexe, sans bénéficiaire inventé | a874f962a `emplacement_reserve.py`, `app.py:6220,6366`, `servitudes.py:384`. Le Dossier n'affiche que le **1er** ER (`_r_er_ebc` lit `v[0]`) : CP0097 a 2 ER (191 et 575) et un seul est montré. |
| L3 Couche « Monuments historiques et abords », 2 teintes, légende, « i », 202 points, fiche qui cite le monument | b9711709a ; prod `monument` 202 / `abf` 202 (geo_kind abords 202) ; protection manquante, voir § 1 |
| R2 SUP : garde anti-troncature, restauration | 0c73dc1fa `sup_gpu.py` (même empreinte en prod) ; 417 SUP en prod = local |

### COCORICO-4
| Point | Preuve |
|---|---|
| T1 Table `parcel_voirie` + `labuse voirie-compute`, règles A/B, 7 témoins, CM0169 non marquée, planche 80 vignettes | df3673c8c ; prod **15 415 lignes (A 12 572 / B 2 843)** calculées le 15/12 22:30 (le chiffre de 14 879 est celui du Mac) ; témoins AS1279, BB0009, BA0004, AL1617 (B), BD0250, AK1043, AK1537 marqués |
| T2 Badge fiche, message Gabarit/Étude + « Calculer quand même », listes masquées + case + hash, filtre Propriétaire 6 catégories, filet | 89b245697, 2cc9bdbff, 8a4823113, bebf7310e, 3d92c0dab |
| R1 Retenues/Écartées jamais masquées dans Projets | `projets.py:1238,1242` |
| R2 Fusion avec COCORICO-1/2 sans perte | a083dda7b |

### COCORICO-AUDIT-1 : constats corrigés
C (phrase révision PLU) · D-1/D-2/D-3 (Remonter le temps) · E (badge « sourcé ») · F-1/F-2/F-3
(Assemblage) · I (piscines) · B-1 (Filosofi) · J-1 (couche monuments) · J-3 (SUP : couverture
24 communes, volume = ce que publie le Géoportail) · K (ERP) · L-1 (n° d'ER) · M-2 (plancher affiché
sur les voiries). Les commits sont ceux des tableaux COCORICO-1 à 4 ci-dessus. **A** et **H** sont
classés au § 1 : leur code est en prod, mais ils sont sans effet réel.

### MATIN-1 (texte du mandat introuvable : points reconstitués d'après les commits, fusion 79c5249f0)
| Point | Preuve |
|---|---|
| Un seul résumé par jour à 7 h 30, sources comptées unifiées | c7ff4276a ; cron `30 7 * * * … resume-matin` ; job_runs 15/12 et 16/12 `ok`, `sources: 94`, `accepte: true` |
| Preuves archivées (reçus du matin) | table `matin_recus` : 94/94 finalisés le 15/12 et le 16/12 ; `matin_ingestions` (2 acquittements) |
| Témoin externe seulement après acceptation de l'envoi | `jobs.py` (c7ff4276a) |
| Dashboard sur le compteur canonique | d99932ada |
| Témoins insuffisants écartés, publications 974 comparées à la base servie (MATIN-1b) | 9f49de851 `matin_producteurs.py` |
| Lectures déclarées au registre | aaec43415 `registre/lectures.py` |

### GABARIT-OUTIL-1
| Point | Preuve |
|---|---|
| « Gabarit réglementaire » revient au menu Outils (14 → 15, famille « Sur une parcelle ») | ee5042350 ; `registry.ts:101` sans `hidden` |
| Bouton « Vue 3D du terrain réel » à la bonne hauteur | 844a61955 ; `Gabarit.tsx:626` `shrink-0` |
| Verrou V5f à 15 outils | test `test_lot5_concepts.py` (dans ee5042350) |
| Vue 3D en 500 après l'envoi groupé → corrigée | 978b9b9db (déployé le 14/12, ancêtre de la prod) |

### MENAGE-1215
| Point | Preuve |
|---|---|
| A /tmp de novembre, deploy-1127-filet, app/venv-477130e40, anciennes copies supprimés | Prod : seuls restent en /tmp de novembre les `labuse-run-q_v2x.json` gardés exprès (lus par run_progress) ; `deploy-1127-filet`, `app-477130e40` et `venv-477130e40` absents ; copies restantes `app/venv-avant-1216` et `-1216b` (1214b supprimées aujourd'hui, accord Vic) |
| B 202 points de monuments + marquage des abords | prod `monument` 202, `abf` 202 (protection manquante, § 1) |
| C `voirie-compute` en prod | `parcel_voirie` 15 415 |
| D Worktrees labuse-envoi-2 / matin / vue3d retirés | absents de `git worktree list` |
| E Branches envoyées sur GitHub | `git ls-remote` : estimer-astra-1, estimer-maisons-calibration-2, etude-astra-1, etude-refonte-1, libelle-pfr-1, voirie-169, niveaux-ap0762, sauvegarde/fiche-v8-0512, sources-fix-4 présentes |

### FUSION-1215
| Point | Preuve |
|---|---|
| fix/libelle-pfr-1, fix/voirie-169, fix/niveaux-ap0762, fix/plu-fix-1 en prod | tous ancêtres de 8df1cdce3 |
| sources-fix-4 : ses 2 derniers commits | 3c87ef166, 2ad7901d8 ancêtres de 8df1cdce3 |
| Correctif des alertes (clé de 96 caractères) | 421f27049, ancêtre de la prod |
| Déploiement, contrôles et captures | captures `~/Desktop/deploiement-1215/prod/` |
| Liste des tronçons voirie depuis la prod | `~/Desktop/deploiement-1215/voirie/voirie_prod_isoles_1216.csv` |
| (reste) worktree `~/Desktop/labuse-fusion-1215` toujours présent | `git worktree list` ; non demandé, à supprimer sur accord |

### RETOURS-1216
| Point | Preuve |
|---|---|
| a. Avertissement « hauteur à vérifier » dans le Potentiel | 45b83484b ; capture `deploiement-1216/prod/1-AP0762-potentiel-hauteur-a-verifier.jpg` |
| b. Permis dormants « — » | `parcel_bati_emprise` en prod (37 437) ; écran Permis : **622** (capture 2) |
| c. couverture-nuit | dpf justifié (45b83484b + 8df1cdce3) + ravines de Saint-Philippe chargées (536) ; job_runs 28296 `ok · []` |
| Suppression du worktree labuse-retours-1216 | absent |

---

## 5. Permis de l'étude Billan et Smith

**Adresse.** L'annuaire des notaires indique « SELARL Mathieu SMITH et Grégory BILLON » (et non
« Billan »), 16 rue Labourdonnais, 97400 Saint-Denis. En prod, SIRENE recense bien deux
établissements d'activité juridique (6910Z) au 16 rue Labourdonnais à Saint-Denis : SIRET
85154608500016 et 88964822600013.

**Recherche en prod (`sitadel_permits`) :**
- Aucun permis ne porte BILLON, BILLAN, SMITH ou NOTAIRE comme pétitionnaire. Le seul permis
  « notaires » de la base date de 2023 et se trouve à Saint-Louis.
- Aucun permis au 16 rue Labourdonnais. Le plus récent de la rue est le PC 97441125A0091, au 13,
  autorisé le 22/08/2025.

**La source :**
- Sitadel ne recense que des **autorisations**, jamais des dépôts.
- La base contient les autorisations jusqu'à **fin octobre 2026** : 294 en octobre, 1 seule le
  02/11.
- La dernière ingestion a eu lieu le **14/12** (job `ingest-sitadel` ok).
- Un permis déposé vers la mi-septembre est encore en instruction (2 à 3 mois pour un PC), ou bien
  il a été autorisé après le 31/10. Dans les deux cas, il n'est pas encore publié.

**Verdict : retard (et nature) de la source, pas un défaut de rattachement.** Aucune ligne
correspondante n'existe, même parmi les permis non rattachés (26 sans parcelle et 64 sans position
depuis août, aucun à ce nom ni à cette adresse).

Réserve : si le permis porte sur l'adresse d'un client plutôt que sur celle de l'étude, il faut le
numéro ou l'adresse du terrain pour conclure. Le nom du pétitionnaire n'est renseigné que pour
environ 30 % des permis récents.

Sources : [annuaire notaires.fr — Mathieu Smith](https://www.notaires.fr/index%2ephp/fr/notaire/mathieu-smith),
[Grégory Billon](https://www.notaires.fr/fr/notaire/gregory-billon).

## 6. Pourquoi CASCADE-SPH n'a pas été lancé

Part des parcelles en « proximité d'une ravine » dans la cascade servie (q_v19_sources) :
Saint-Joseph 3,5 %, Sainte-Rose 4,8 %. Saint-Philippe passerait de 0,8 % à 20,4 % (851/4 173),
donc plus du double : arrêt, comme demandé.

| Commune | Tronçons chargés | Longueur | Dont sans nom |
|---|---|---|---|
| Saint-Joseph | nature « Ravine » (485) | 130 km | 11 km |
| Sainte-Rose | nature « Ravine » (467) | 149 km | 24 km |
| Saint-Philippe | « Écoulement naturel » (521) + « Ravine » (15) | 289 km | **203 km** |

Les 536 tronçons de Saint-Philippe sont tout le réseau d'écoulement BD TOPO, petits ruisseaux sans
nom compris. Ailleurs, seuls les tronçons « Ravine » ont été chargés. En ne gardant que les cours d'eau
nommés, Saint-Philippe tomberait à 485 parcelles (11,6 %), encore au-dessus du double ; AO0455 reste
concernée (Ravine Ango, nommée, à 0 m). Il faut choisir le périmètre avant toute écriture :
- tous les écoulements ;
- seulement les cours d'eau nommés ;
- ou recharger aussi les « Écoulements naturels » des autres communes pour comparer à l'identique.
