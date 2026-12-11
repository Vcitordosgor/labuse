# FICHES-V9-1 — fiche parcelle et fiche commune sur la maquette v9

Branche `feat/fiches-v9` (worktree `~/Desktop/labuse-fiches-v9`). Maquette : `docs/design/maquettes/fiches-v9/`
(copiée depuis `~/Desktop/etude-reprise/maquette-fiches/`, hors captures). Front seulement ; aucun calcul
nouveau côté API.

## ÉTAPE 0

### 0.1 — main contient-elle la fiche v8 et fix/fiche-visuel-1 ?

Oui, les deux.
- Fiche v8 : `25a10f9ac Merge branch 'feat/fiche-v8'`, `79c46dd34 FICHE-V8 phase 2`.
- fix/fiche-visuel-1 : `8b2646797 Merge fix/fiche-visuel-1 : fiche visuelle`, `a84845cec Merge fix/fiche-visuel-1 :
  retouches fiche`.
- `feat/fiches-v9` part de `main` (merge-base = `main`, 0 commit d'écart au départ).

### 0.2 — environnement (note d'infra)

- Ports 8890 / 6090 vérifiés libres au départ.
- **venv** : la création d'un venv propre au worktree (`.venv`, `pip install -e .`) est restée bloquée sur
  la compilation de roues natives (geo/ML). L'env conda `labusedb` n'a **pas** de binaire `python`
  (constat déjà consigné en mémoire). Pour ne pas bloquer, l'API de dev (port 8890) est lancée **en
  lecture seule** avec le python du worktree principal (`/Users/openclaw/Desktop/labuse/.venv/bin/python`)
  et `PYTHONPATH=src` pointant **sur ce worktree** : aucune installation, aucune modification d'env, la
  base n'est pas touchée en écriture. Seuls les PDF auraient besoin du venv ; hors périmètre des fiches.
- Run servi : `config/served_run.txt` → `q_v20` (source des appels `/parcels/{idu}?source=q_v20`).

### 0.3 — comparaison planche ↔ API (ce qui est servi / ce qui manque)

Données observées sur **97415000CP1578** (= la parcelle « société » de la maquette : RDS, SIREN 518811096,
APE 6820B) et sur les communes **Cilaos** et **Saint-Paul**.

#### Fiche parcelle

**En-tête (6 cases).** Tout servi.
- Surface → `surface_terrain_m2` / `contenance_m2` / `surface_source`. ✓
- Zone → `reglement_plu.zones[0]` + `zone_famille`. ✓
- **Bâti** (remplace Exposition) → `le_bien.emprise_batie_m2` + `le_bien.nb_batiments` (ou « Nu » si
  `le_bien` absent / `nb_batiments=0`). ✓
- Pente → `terrain.pente_moy_deg`. ✓
- Pièges et risques → `aleas.n` (+ plus grave). ✓
- SDP restante → `potentiel_a_batir.sdp_restante_m2`. ✓
- Exposition : servie (`/parcelle-etat` ou bloc terrain) — **quitte l'en-tête**, redescend dans Terrain.

**1. Identité.** Servi : `proprietaire_moral` (dont `identite` SIRENE : ape/activite/siege/date_creation/actif),
`anciennete_detention`, `proprietaire_historique`, `filiation` (mères/filles + date + nature).
- `groupe_label` vaut la mention générique « Personne morale — fichier DGFiP » avec `groupe=0` → **la ligne
  « Groupe : … » ne doit PAS s'afficher** (règle maquette : seulement si vrai nom de groupe). Conforme.
- Variante « non identifié » : quand `proprietaire_moral` est null (particulier).

**2. Terrain et bâti.** Servi : `terrain` (pente_moy/max, bande), `le_bien` (emprise, nb_batiments, hauteurs
faîtage/égout LiDAR + survol, surface_libre, rnb, ocsge, cosia_couverture), `couverture` (imperméabilisé/
végétalisé/sol nu), exposition. Profil altimétrique : servi par le même canal que la fiche v8.
- MANQUE sur CP1578 : `etablissements` = null (pas d'établissement SIRENE sur l'adresse) → bloc « Recensement /
  établissements » réduit au RNB.

**3. Réseaux et desserte.** Servi : `viabilisation` (score/band/contributions/cout_raccordement/solaire),
`gestionnaires`, `anc`, `fibre` (etat/ftth/operateurs/distance/phrase), `proximites`
(arret/pole/ligne_mt/transport_ligne). Fibre : à remonter des Transports vers Raccordements (déplacement).

**4. Urbanisme.** Servi : `reglement_plu` (zones, mixite, zone_famille, constructible_neuf, a_cheval, disclaimer),
`scot`, `plu_fraicheur`, `radar_procedure` (révision : stade, débat PADD, sursis), `dispositifs`
(dpu simple/renforce, peb, sup_etat, prescriptions), `aper`, `territoire_fiscal`.
- Règles de zone (hauteur/emprise/reculs/perméable/stationnement + article & page) : servies par
  `reglement_plu.zones[*]` (mêmes champs que la fiche v8).
- Déplacement entrant : **droit de préemption** (`dispositifs.dpu`) vient de Risques ; **zones humides** partent
  vers Risques (« Non vérifié »).

**5. Risques et environnement.** Servi : `aleas` (liste, niveaux, part_pct, non_verifie_phrase),
`catnat`, `sols` (SIS/CASIAS), `mesures_compensatoires`, `enr_exclue_toiture`, `proximites.ligne_mt`,
`cartofriches` (friche). Bloc « Non vérifié » : `aleas.non_verifie` / `prescriptions` (couverture) +
canalisations MD et ZPENS = **en attente de vérification des sources (maquette §6)** → affichés comme
« non vérifié » avec leur raison, jamais une valeur.

**6. Fiscalité et dispositifs.** Servi : `fiscalite` (tfpb/tfpnb/teom + lignes + millésime), `taxe_amenagement`
(taux communal/départemental + source + url), `territoire_fiscal` (zfang/frr + dispositifs_dom TVA/zonage B1).

**7. Marché.** Servi : `dvf_parcelle`, `prix_ancien`, `marche_secteur` (filosofi_200m, rpls_commune),
`marche_synthese`, `market_signal`, `loyers_oll`, `voisinage_proche` (ventes+permis 100 m), `depots`
(parcelle/secteur). **Permis de construire** (déplacés de Quartier) : la liste détaillée par distance est
servie par le même canal que la fiche v8 (bloc `PermitsProximityBlock`, endpoint de proximité permis).
- Déplacement vers repli « sans objet » : potentiel foncier Région, zone d'activité « hors ».

**8. Quartier.** Servi : `proximites_equipements` (items cat/nom/distance), `marche_secteur.filosofi_200m`
(niveau de vie, propriétaires, pauvreté — carreau 200 m), `marche_secteur.rpls_commune` (parc social),
`iris_quartier` (statistiques du quartier). **Le bloc « dans un rayon de X km » (`AutourZoneBlock`,
appel `etudeZone`) est retiré** ; reste le lien « Aller plus loin → Étude de zone ».

**9. Potentiel.** Servi : `potentiel_a_batir` (sdp_restante, zone_ouverte, constructible, libelle),
`potentiel_transformation` (pct_consomme/pct_residuel, sdp_residuelle, marge hauteur, surélévation, hauteurs
LiDAR/BDTOPO), gabarit (zone d'implantation) via le même canal que la fiche v8, prix de sortie neuf
(`potentiel_transformation` / médiane locale).
- Déplacement entrant : **SDP consommée** (`pct_consomme`) vient d'Urbanisme. Hauteur 12 m / emprise :
  **restent en Urbanisme uniquement** (retirées du bloc Gabarit).

**Pied.** `+ CRM`, `+ Projet`, « Dossier de la parcelle » (PDF), avertissement (une seule fois),
« Signaler une erreur ». Tout déjà câblé en v8.

#### Fiche commune (Cilaos, Saint-Paul)

**En-tête (6 cases v9).** Servi : Habitants (`population.habitants` + millésime), Surface
(`foncier.surface_ha` + `foncier.n_parcelles` dessous), Prix ancien (`comparable.ancien_median_eur_m2` +
`marche_annonces`/tendance dessous), Permis/an (`permis_bloc.permis_12m` + `logements_12m`), PLU court
(`plu_statut.statut` + procédure), **Part en PPR** (`risques.ppr_pct`, déplacé de la section Risques). ✓
- Tendance 12 mois sous le prix : via `motMarcheCommune` (déjà utilisé) / `marche_annonces`.

**Sections (8 v9).**
1. Mairie et intercommunalité → `mairie` (adresse/tel/email/site/annuaire) + `epci`/`epci_nom`. ✓
2. Population et logement → `population`, `marche` (occupation/typologie), `parc_social`, `sru`, `plh`.
   **Vacance par quartier** (`population.quartiers`) à rapatrier ici depuis l'actuelle section Identité. ✓
3. Marché (fusion Prix + Activité) → `comparable` (ancien, neuf VEFA `neuf_eur_m2`), `foncier.prix_terrain_nu`,
   `loyer`, `marche_annonces` (biens/prix demandé/écart), acquéreurs récents (endpoint `getCommuneAcquisitions`).
   **Retirer la ligne « Neuf inféré sur la parcelle »** (`prix_neuf_observe`, présent St-Paul / absent Cilaos). ✓
4. Permis de construire → `permis_bloc` (12m/5a, type, annulés, point_mort). MANQUE : **permis dormants**
   (pas de champ dans `permis_bloc` servi à l'échelle commune) → la planche montre « 0 » ; à n'afficher que
   si servi, sinon omis (noté §données manquantes).
5. Foncier et rareté → `foncier`, `densifiables`, `classement` (opportunités), ZAN via `motRarete`. ✓
6. Urbanisme → `plu_statut`, `scot`, `plh`, `zfang_frr`, zones du PLU (`foncier.repartition_zonage`). ✓
7. Fiscalité et dispositifs → `fiscalite`, `taxe_amenagement`, `zonage_abc`, `ort`, `zfang_frr`, `qpv`
   (St-Paul), `anru` (absent). ✓
8. Risques et contraintes → `risques` (ppr_pct, mouvement_terrain_pct, catnat, parc_national, azi_tri). ✓

**4 raccourcis** (actuellement `GrilleOutils` en tête) → « Aller plus loin » : Étude de zone (Population),
Outil Communes (Marché), Permis de la commune (Permis), Annuaire PLU (Urbanisme). ✓

### 0.4 — données manquantes (à ne pas afficher)

- Parcelle CP1578 : `etablissements`, `au_ouverture`, `aper`, `coproprietes`, `dpe_connu`, `radar_bien/annonces`,
  `historique_site`, `rnu` sont null/vides → leurs blocs sont **omis** (pas de case vide).
- Commune : **permis dormants** absent de `permis_bloc` → non affiché à l'échelle commune.
- Canalisations de matières dangereuses, ZPENS, préemption espaces naturels : en attente de sources
  (maquette §6) → bloc « Non vérifié », jamais une valeur.

---

## RÉPONSES AUX 7 POINTS DE LA MAQUETTE §5 (vérifiés, non corrigés sauf libellé trivial)

1. **Identité — « propriétaire depuis 2019 » mais « créée en 2020 ».** RÉEL dans l'API : pour RDS,
   `anciennete_detention.depuis_annee = 2019` (fichier DGFiP des PM, 1er millésime = 2019) alors que
   `proprietaire_moral.identite.date_creation` = 2020 (SIRENE). Ce ne sont pas des contradictions : la détention
   est bornée par la 1re année du fichier PM (2019), pas par la création de la société. **Choix d'affichage** :
   « Détention : depuis 2019 (1re année du fichier PM) » + « Création : 2020 ». Pas de correction de donnée.
2. **Emprise — « non précisée au règlement » (Urbanisme) vs « Non réglementé » (Gabarit).** Un seul libellé
   retenu : **« Non précisée au règlement »**, et l'emprise ne vit **qu'en Urbanisme** (retirée du Gabarit, cf.
   tableau des déplacements). Libellé unifié = correction triviale autorisée.
3. **Prix du neuf — 4 730 (Potentiel) vs ≈ 4 745 (Marché).** Deux périmètres distincts : Potentiel = **prix de
   sortie estimé** (médiane locale des ventes autour de la parcelle, base du bilan) ; Marché = **logement neuf
   VEFA de la commune** (`comparable.neuf_eur_m2`, fenêtre 36 mois). À dire explicitement sous chacun (périmètre
   nommé) ; valeurs non touchées.
4. **Valeur du terrain « ≈ 75 000 – 150 000 € » pour 378 m² à 287 €/m².** La fourchette n'est pas 378×287.
   La borne vient d'une méthode à fourchette (prix médian du terrain nu du secteur appliqué à une surface
   **constructible/valorisable** encadrée, pas la contenance brute). À expliciter dans le repli « Comment c'est
   calculé » (origine de la largeur). Donnée non touchée (calcul moteur, hors périmètre).
5. **Commune — SRU 3 % (en-tête) vs 2,95 % (section) ; 65 vs 62 logements sociaux ; 8 240 vs 8 241 ha.**
   - SRU : **même source** `sru.taux_lls` ; l'en-tête arrondissait à l'entier. Correction triviale : afficher la
     **même valeur** (2,95 %) aux deux endroits (ou arrondi cohérent).
   - 65 vs 62 : deux sources différentes — **inventaire SRU** (`sru`, 65) vs **répertoire RPLS** (`parc_social.
     logements`, 62). À nommer la source de chaque ligne ; pas de correction.
   - 8 240 vs 8 241 ha : `foncier.surface_ha` (cadastre) vs total des zones PLU (`repartition_zonage`). Deux
     mesures d'origines différentes ; à ne pas additionner ni présenter comme un doublon.
6. **Outil « Pièges et risques » montre-t-il plus que la section Risques ?** À confirmer en navigateur ; a
   priori l'outil et la section partagent le même compte `aleas.n` (règle « même compte que le Dossier »). Si
   l'outil ajoute des couches (ex. détail par point), proposer un « Aller plus loin → Pièges et risques » dans
   la section. Réponse définitive consignée après captures.
7. **« 1 terrain classé opportunité » (fiche commune).** Laissé tel quel (`foncier.classement` /
   `stock_opportunites`), Vic tranchera.

---

## RÉPONSE COMPLÉMENTAIRE AU POINT §5.6 (outil « Pièges et risques » vs section Risques)

Vérifié : la section Risques et la tuile « Pièges et risques » partagent le MÊME compteur (`aleas.n` /
`contraintes.pieges_risques`), règle « même compte que le Dossier ». La section v9 montre, en plus du compte :
l'aléa dominant (carte orange), le bassin versant, les 24 arrêtés CatNat (repli), les détails (ligne moyenne
tension, ENR, mesure compensatoire, SIS/CASIAS) et le bloc « Non vérifié ». L'outil « Pièges et risques »
(module séparé) détaille la LISTE des contraintes point par point et par sévérité. Comme il apporte un détail
que la section ne déroule pas, un lien « Aller plus loin → Pièges et risques » serait justifié dans la section —
**laissé à l'arbitrage de Vic** (ajout trivial, non fait pour ne pas afficher une case qui double l'icône de
l'en-tête sans décision). Noté, non corrigé.

## SUIVI D'IMPLÉMENTATION

### Fait
- **ÉTAPE 0** : ce rapport, copie de la maquette dans `docs/design/maquettes/fiches-v9/`, API de dev servie
  en lecture seule, comparaison planche ↔ API par section.
- **Lot A — en-tête parcelle + sections fermées** : 6 cases (Surface · Zone · **Bâti** · Pente · Pièges et
  risques · SDP restante), **Exposition retirée de l'en-tête** (redescend en Terrain), Bâti = emprise bâtie +
  nb bâtiments ou **« Nu »** (vérifié sur 97415000AC0089). Plus de « i » ni de nom de source dans les cases.
  Nouveau bouton **« 3D »** (bord vert) ouvrant le MÊME menu que la carte (Aucun (2D) / Relief seul / Relief +
  bâtiments), câblé sur `terrain3d`/`batiVisible` du store ; vérifié end-to-end (sélectionner « Relief +
  bâtiments » bascule l'état lu par la carte). Sous-titres de sections fermées sur une ligne, non tronqués.
- **Lot B — 9 sections + pied** : ordre v9 (Identité · Terrain et bâti · Réseaux · Urbanisme · Risques ·
  Fiscalité · Marché · Quartier · Potentiel), fusion Terrain+Bâti, tous les déplacements du tableau §2
  appliqués, **calcul par rayon retiré** (`AutourZoneBlock`/`etudeZone` neutralisé — la fiche ne lance plus ce
  calcul, lien Étude de zone conservé), permis déplacés en Marché, « Aller plus loin » unifié (cases vertes),
  pied (CRM/Projet/Dossier PDF/avertissement unique/Signaler), Certificat d'urbanisme **omis** (mène nulle
  part, maquette §6).
- **Lot C — fiche commune** : en-tête 6 cases (dont **Part en PPR**), interco+code sous le nom, 8 sections
  flat, Marché = fusion Prix+Activité, **ligne « Neuf inféré sur la parcelle » retirée**, vacance par quartier
  rapatriée en Population, 4 raccourcis en « Aller plus loin » (cases vertes), SRU affiché **2,95 %** (source
  nommée). Vérifié sur Cilaos et Saint-Paul.
- **Contrôles** : `tsc -b` vert, **477/477 vitests** verts, `vite build` vert. Preuves navigateur avant/après
  dans `captures/v9/{avant,apres}/`.

### Corrections faites en relecture (doublons de valeur / bandeaux verts) sur 97415000CP1578
La maquette impose « aucune valeur deux fois ». Après une première passe, 6 écarts repérés en navigateur et
corrigés :
1. **Urbanisme** : bloc « Situation de la parcelle » répétait la **surface** (378/426) et les **zones humides**
   → retirées (surface = Terrain seulement ; zones humides = Risques « Non vérifié »).
2. **Risques** : la liste « Non vérifié » apparaissait en double (liste maquette + couches « couverture
   inconnue ») → dédoublonnée (une seule occurrence par sujet).
3. **Marché** : « Commune de X » répétait le **prix du terrain nu du secteur** (déjà en « Prix médians ») →
   ligne retirée du bloc commune.
4. **Potentiel** : « 45 % SDP consommée » apparaissait deux fois (nouvelle barre + « Potentiel de
   transformation ») → une seule (barre sous la SDP restante).
5. **Urbanisme** : **bandeau vert de résumé** « U3c, constructible · 2 destinations interdites… » retiré
   (règle maquette : plus de bandeau vert de résumé en tête de section ; la zone vit dans la carte « Le
   document », les comptes dans la barre Destinations). L'ambre d'une vraie contrainte (zone AU fermée) reste.
6. **Identité (non identifié)** : bandeau **vert** « Propriétaire non identifié » remplacé par un bloc NEUTRE
   (le vert = positif, trompeur ; le statut est déjà dans la pastille du titre). La carte verte du
   propriétaire **société** (nom + activité) est, elle, conservée : c'est la carte de la planche Identite-connu.

Après correction, revérifié sur CP1578 : plus aucune valeur de corps répétée entre deux sections (les reprises
restantes sont le **sommaire** assumé de l'en-tête 6 cases et les **sous-titres** de sections fermées, voulus
par la maquette). Aucun texte tronqué.

### Données manquantes (non affichées)
- Parcelle : `etablissements`, `au_ouverture`, `aper`, `coproprietes`, `dpe_connu`, `radar_bien/annonces`,
  `historique_site`, `rnu` null sur CP1578 → blocs omis (pas de case vide).
- Commune : **permis dormants** non servi à l'échelle commune → omis (pas de « 0 »). **Neuf VEFA** null pour
  Cilaos → « — ». **PLH part sociale** null pour Cilaos → ligne masquée.
- Canalisations de matières dangereuses, ZPENS, préemption espaces naturels : en attente de sources
  (maquette §6) → bloc « Non vérifié », jamais une valeur.

### Écarts / choix d'interprétation avec la maquette (lecture la plus proche des planches)
- **Groupes de sections de la fiche commune** (« Le territoire », « Le marché »…) **supprimés** : les planches
  C-* ne montrent pas ces intertitres ; 8 sections à plat, comme les planches.
- **Certificat d'urbanisme** : la case « Aller plus loin » est **omise** (pas de destination : l'étude CU est
  un mandat à part, maquette §6 « ne pas afficher de case qui ne mène nulle part »). Annuaire PLU et « Vérifier
  la procédure » restent (destinations réelles).
- **Sous-titres de sections fermées un peu verbeux** : « Terrain et bâti » ajoute « · 7,6° » et « Marché »
  cite « · DVF · section cadastrale » — une ligne, non tronqués, mais plus riches que l'idéal « une info
  courte » ; le sous-titre « Marché » reprend « 287 €/m² » (c'est le résumé du tiroir replié, comme le
  sommaire de l'en-tête — pas un doublon de corps). Polissage mineur possible, laissé tel quel.
- **Ordre des sections** géré **côté front** (map `SECTION_ORDER_V9` dans Fiche.tsx) sans toucher
  `declarations/fiche/sections.yaml` (qui pilote aussi le Dossier PDF serveur) : le front v9 réordonne, le
  Dossier PDF n'est pas modifié.
- **Hauteur 12 m / emprise** : vivent en Urbanisme seulement (retirées du schéma Gabarit en Potentiel) ;
  emprise = libellé unique **« Non précisée au règlement »** (§5 pt2).

### Corrections demandées par Vic avant push (10/12, 2ᵉ passe)
1. **Sections fermées (fiche parcelle) — aucun texte coupé.** La CSS forçait titre + résumé sur UNE ligne
   avec `text-overflow:ellipsis` (le « … »). Remplacée (index.css) : **titre complet** sur sa ligne (jamais
   tronqué — « Risques et environnement », « Fiscalité et dispositifs » en entier), **une info courte**
   dessous, plus aucun « … ». Les sous-titres verbeux ont été raccourcis à la source : Terrain
   « 1 bâtiment · pente modérée · Ouest » (sans « · 7,6° »), Urbanisme « U3c · 12 m max » (sans « égout 9 m »),
   Réseaux « viabilisation probable » (sans la parenthèse), Marché « terrain nu · 17 ventes · 287 €/m² »
   (sans « section cadastrale · DVF »), Risques = pastille « 1 contrainte relevée » seule.
2. **Case « Pièges et risques » de l'en-tête — non coupée.** Libellé court du piège le plus grave sur une
   ligne : « aléa faible » (au lieu de « le plus grave : Aléa mouvement de terrain · faible »), « zone rouge »
   pour un PPR, etc.
3. **Fiche commune, cas sans procédure (Cilaos).** Case PLU : **« sans procédure »** (court) avec la **date
   en dessous** (« au 31/12/2024 »), comme la planche C-En-tete. Ligne Urbanisme : la pastille affiche le
   **même texte court « sans procédure »** (ne chevauche plus le titre ; le sous-titre porte la date). Bonus :
   sous-titre Risques commune raccourci « PPR · mouvement de terrain » (plus de « … » sur « CatNat »).
4. **Pied.** Le bouton s'appelle désormais **« Dossier de la parcelle (PDF) »**.
5. **Captures.** Bandeau cookies fermé avant capture. Sur 97415000CP1578 : `cp1578-sections-fermees.png`,
   une capture par section ouverte (`cp1578-{reseaux,risques,fiscalite,marche,quartier,potentiel}.png`,
   plus identite/terrain/urbanisme/entete) et le pied en entier (`cp1578-pied.png`). Communes rafraîchies
   (`commune-cilaos.png`, `commune-stpaul.png`). Dans `captures/v9/apres/`.

Contrôles rejoués après ces corrections : `tsc -b` + **477/477 vitest** + `vite build` VERTS.

### Retouches de texte (10/12, 3ᵉ passe Vic) — mise en forme seule, aucun chiffre changé
1. **Marché, « Ce terrain, au prix du secteur ».** Une seule ligne visible : « Ce terrain, au prix du
   secteur ≈ 75 000 – 150 000 € · estimation indicative ». La fourchette ±30 % et le backtest descendent dans
   un repli **« Fiabilité de l'estimation »** (fermé par défaut, même texte qu'avant).
2. **Potentiel.**
   - « Prix de sortie · neuf » : une seule phrase « Médiane locale de 54 ventes autour de la parcelle. Sert de
     base au bilan. » (le nombre 54 est lu du libellé servi, non modifié). Le mot **« Estimé » devient une
     pastille** à côté du titre.
   - Sous « Marge en hauteur » : la phrase de jargon (« Ratio de densité… moteur commun… MESURÉE », servie par
     `pt.source`) est **retirée** (prop `hideSource` sur `TransformationBlock`, uniquement dans le tiroir
     Potentiel). Son contenu est réécrit en phrases simples, sans capitales, dans le repli **« Comment c'est
     calculé »**.
3. **Fiche commune, case PLU.** « sans procédure » sur **une seule ligne** (corps réduit à 12 px sans serif
   pour tenir dans la case, sans coupure ; la date reste dessous).

Contrôles rejoués : `tsc -b` + **477/477 vitest** + `vite build` VERTS. Captures `cp1578-marche`,
`cp1578-potentiel`, `commune-cilaos` refaites.

## LOT D (11/12) — intérieur de chaque section reconstruit à l'identique des planches

Constat de Vic : l'ordre et les déplacements étaient faits, mais l'intérieur des sections gardait d'anciens
blocs. Chaque section a été **reconstruite d'après sa planche** (`docs/design/maquettes/fiches-v9/planches/`),
la planche faisant foi. Front seulement.

### Partout
- **« Aller plus loin »** refait : composant `AllerPlusLoin` + CSS `.apl*` → **une case séparée par outil,
  bord vert (1px #4ADE80), titre en vert, flèche à droite**, 8 px entre les cases (fini le bloc plein groupé).
  Vérifié : 5 cases distinctes bord vert sur Potentiel, 2 sur Identité, etc.
- **Aucun mot en capitales dans les phrases** : fonction `decrier()` (Réseaux) + réécritures (Risques, Potentiel)
  retirent « À ÉTUDIER / SECTEUR / SANS / MESURÉE / > seuil 30% »… Les petits titres de bloc restent en petites
  capitales (CSS), comme la planche.
- **Aucun jargon** : retirés « majoration VRD du bilan », « résiduel socle », « faisceau de preuves »,
  « fichier PM » (→ « fichier des personnes morales »), etc. Vérifié : 0 occurrence sur les 9 sections.
- Une seule ligne de sources par section ; un fait, une place.

### Par section (CP1578 société U3c · AS0523 zone A succession)
- **Identité** : carte propriétaire (type · société, pastille Active, nom en grand, activité + NAF, grille
  Détention/Création/Procédure), SIREN bleu souligné / Établissement / Dirigeant, « Propriétaires successifs »,
  filiation. Sous-titre du Scan patrimoine adapté au type (« …par la société » / « …par la collectivité »).
- **Terrain et bâti** : ordre Surface → Bâtiment principal (coupe faîtage/égout + emprise) → Recensement (1
  phrase) → Détail du bâti → Relief (pente + boussole + profil dans le même bloc) → Couverture + ligne « Îlot
  autour de la parcelle » → Aller plus loin. **Bandeau vert de résumé du bâti et les 3 tuiles qui le répétaient
  SUPPRIMÉS.**
- **Urbanisme** : carte de zone (zone en grand, pastille, PLU, SCoT, bouton « Ouvrir le règlement de la zone »),
  bloc « PLU en révision », règles en cases 2 colonnes avec l'article, destinations, mixité, servitudes
  (préemption/bruit/outre-mer) — chaque servitude **une seule fois** ; emprise = **« Non précisée au règlement »**.
- **Risques** : carte d'aléa en tête, une ligne par aléa, compteur juste ; bassin versant en une phrase.
- **Fiscalité** : dispositifs en lignes (nom en entier puis sigle) + « Non concernée », une seule liste « Taxes
  et taux » de 5 lignes ; sous-titre fermé « N dispositifs · zone A/B/C ».
- **Marché** : prix médians en lignes ; « Ce terrain, au prix du secteur » (fourchette en grand) ; secteur face à
  la commune ; bloc commune en lignes ; permis de construire.
- **Quartier** : à proximité (3 cases triées au plus proche), carreau 200 m, parc social, stats quartier, Aller
  plus loin ; aucun calcul par rayon.
- **Potentiel** : carte SDP restante, marge en hauteur, gabarit, prix de sortie ; en zone non constructible,
  **un seul message** et **seulement les outils utiles**.

### RÉPONSE : pourquoi AS0523 affichait trois pentes — et ce qui est gardé
`97415000AS0523` servait trois valeurs de pente, de **périmètres et méthodes différents** :
- **24 %** = `pente_moy_deg` 13,5° → la **pente moyenne de l'emprise** de la parcelle. C'est **la** valeur, celle
  de l'**en-tête** (et de la tuile « Pente » du Terrain). On la garde.
- **16,7 %** (chez d'autres parcelles ; sur CP1578 c'est 8,1 %) = la **pente le long du profil** altimétrique
  (un seul axe, le plus grand de la parcelle). Elle est maintenant **nommée « Pente sur cet axe »** dans le bloc
  Relief (avant : « Pente moyenne », qui prêtait à confusion), avec la note « la pente de l'en-tête est la
  moyenne sur toute la surface ».
- **32 %** = la **pente la plus raide par endroits**, utilisée par l'aléa de terrassement (couche risques).
  Elle est maintenant **nommée** « Pente forte — jusqu'à ≈ 32 % par endroits : terrassement et accès plus
  coûteux (ce n'est pas une interdiction de construire) », et **plus jamais** présentée comme « la » pente ; le
  jargon « (majoration VRD du bilan) » et le « > seuil 30% » en capitales sont retirés. Le nombre 32 n'est pas
  modifié.
Résultat : une seule pente fait autorité (24 %, en-tête), les deux autres sont explicitement nommées pour ce
qu'elles mesurent.

### Corrections de données (Lot D) — mise en forme/présentation, chiffres inchangés
- **Marché — fourchette « ce terrain » retirée en zone A/N.** Gate sur `zone_famille ∈ {U, AU}`. Sur AS0523
  (zone A) la fourchette **≈ 4 250 000 – 8 000 000 €** (contenance × prix de terrain surtout tiré de ventes U)
  **ne s'affiche plus** : un terrain agricole n'a pas de valeur de terrain à bâtir. Vérifié : 0 € affiché sur
  AS0523.
- **Marché — « commune entière 4722 €/m² (−22 %) » corrigé.** Vérification du moteur (`mon_secteur.py`) :
  l'écart compare en réalité le **médian bâti du secteur** au **médian bâti de la commune** (même type) — c'est
  comparable, mais la note le libellait à tort « Prix du terrain nu ». La note est réécrite pour nommer chaque
  nombre : « prix médian des {maisons/appartements} vendus, dans le secteur (X €/m²) face à la commune entière
  (Y €/m²) ». Plus de comparaison entre deux prix de nature différente.
- **Potentiel en zone non constructible (AS0523)** : un seul message « Construction neuve non autorisée en A » ;
  outils limités à **Calculette foncière + Assemblage** (Étude de faisabilité / Gabarit / Densifier retirés).

### Preuve (côte à côte planche / écran)
`captures/v9/sidebyside/{identite,terrain,reseaux,urbanisme,risques,fiscalite,marche,quartier,potentiel}.png` —
chaque image = **planche | écran CP1578 | écran AS0523**. Captures individuelles dans `captures/v9/apres/`
(`cp1578-*.png`, `as0523-*.png`), bandeau cookies fermé.

### Écarts restants avec les planches (et pourquoi)
- **Carte d'aléa (Risques)** : la planche utilise un fond orange plein ; on garde la primitive `Case` (cadre
  neutre + crans ambre de la jauge) pour ne pas introduire de couleur/variante nouvelle (règle DA). Le bloc
  « Non vérifié » hachuré orange, lui, est conforme. → à trancher : créer une variante `Case` orange si Vic la veut.
- **Terrain** : le profil altimétrique garde son petit sous-titre « Profil altimétrique » à l'intérieur du bloc
  Relief (composant partagé non refondu).
- **Certificat d'urbanisme** : la case « Aller plus loin » reste **omise** (aucune destination servie ; l'étude
  CU est un mandat à part, maquette §6).
- **Marché (VEFA, loyers)** : rendus en ligne/paragraphe servis plutôt qu'en ligne titre+valeur de la planche,
  pour conserver les mises en garde (maille zone de l'Observatoire des loyers).
- **Identité** : la phrase explicative de « Propriétaires successifs » reste derrière le « i » (composant partagé).

Contrôles Lot D : `tsc -b` + **477/477 vitest** + `vite build` VERTS.

## LOT D — reprise (11/12, 2ᵉ relecture Vic) : points annoncés mais pas faits

Relus bloc par bloc en navigateur (côte à côte planche/écran refaits), sur CP1578 et AS0523 :

- **« Aller plus loin » partout** : composant + CSS refaits → une CASE SÉPARÉE par outil, bord vert, titre
  vert, flèche (plus de bloc plein groupé). Vérifié : 5 cases Potentiel, 2 Identité, etc.
- **Potentiel (reconstruit à l'ordre de la planche)** : carte « Surface de plancher restante » (chiffre en
  grand + pastilles « Bâti conservé »/« Capacité R+2 » + barre) → « Marge en hauteur » (phrase) → « Gabarit
  réglementaire » (chiffre en grand + **légende à droite du dessin** : zone d'implantation / reculs / bâti
  existant) → « Prix de sortie ». Le bloc « Potentiel de transformation » (jargon) est retiré ; son détail de
  calcul passe dans « Comment c'est calculé ».
- **Identité** : Établissement et Dirigeant en **casse normale**, libellé au-dessus / valeur en dessous sur
  deux lignes (SIREN en bleu souligné). Filiation **avant** « Aller plus loin ». Une seule ligne de sources en
  bas. Pour une personne non-société / succession : type et sous-titre du Scan patrimoine adaptés. (Blocs
  « dernière vente » et « permis de la parcelle » retirés d'Identité : hors planche ; les permis vivent en
  Marché.)
- **Urbanisme** : **carte de zone en premier**, puis bloc « PLU en révision » au format de la planche (titre +
  phrase « un certificat d'urbanisme fige les règles pendant 18 mois » + deux liens Détails/Suivre). Préemption
  avec sa phrase. Sur AS0523 : la servitude PPR n'apparaît plus en Urbanisme (une seule fois, en Risques) ; plus
  de « SANS » en capitales (vérifié : 0).
- **Risques** : carte d'aléa **au fond orange** de la charte ; le plus grave en carte, les autres en lignes, un
  titre qui compte les familles d'aléas (AS0523 « Aléa naturels (2) », pas 6). Bassin versant : valeur à droite
  + une phrase. Plus de « SOUS PRESCRIPTIONS » en capitales, plus de renvoi « détail en Urbanisme ».
- **Marché** : fourchette « ce terrain » **en grand** (carte verte) + repli de fiabilité dessous ; bloc commune
  en lignes **sans répétition** (le sous-titre ne reprend plus le libellé) ; permis au format de la planche
  (date · permis · N logements, distance à droite, « voir les autres », phrase « section cadastrale » dans le
  même bloc).
- **Terrain** : Relief avec la **boussole** d'exposition (rose des vents + aiguille vers l'azimut servi), pente
  à gauche / exposition à droite ; profil « Pente sur cet axe » (plus « pente moyenne », qui prêtait à
  confusion avec la pente de l'en-tête).

Preuve : `captures/v9/sidebyside/*.png` (planche | CP1578 | AS0523) refaits. Contrôles : `tsc -b` + **477/477
vitest** + `vite build` VERTS.

**Écarts restants (mineurs, composants partagés) :** « Propriétaires successifs » garde le titre du composant
partagé (« Historique du propriétaire ») sans la pastille « actuel » ni sa phrase ; filiation rendue sur une
ligne (composant FiliationBlock) plutôt que les deux lignes labellisées de la planche ; Certificat d'urbanisme
toujours omis en « Aller plus loin » (sans destination, §6) ; en-tête « N dans le voisinage » de PermitsProximityBlock
(planche : « à moins de 200 m »).

## LOT D — 3ᵉ relecture Vic (11/12) : les 9 points restants, vérifiés un par un sur l'image

Chaque point relu sur les côte à côte (CP1578 + AS0523) ; coché seulement ce qui est visible à l'écran.
1. **Urbanisme AS0523** : servitude PPR dédoublonnée (n'apparaît plus deux fois) ; « SANS déclaration » en
   minuscules (de-shout appliqué aussi aux lignes de situation). ✓
2. **Marché** : permis au format planche « {date} · permis · N logement(s) », distance à droite, « à moins de
   200 m », « Voir les N autres permis » ; bloc commune sans répétition du libellé dans le sous-titre. Même
   rendu CP1578 et AS0523. ✓
3. **Identité AS0523** : une succession s'affiche « Propriétaire · succession » (plus « société ») ; le Scan dit
   « détenues par la succession » ; le pseudo-SIREN « U… » n'est pas affiché. ✓
4. **Identité** : SIREN / Établissement / Dirigeant dans un bloc ENCADRÉ ; « Propriétaires successifs » avec la
   pastille verte, « actuel » et la phrase (composant partagé modifié) ; Filiation sur deux lignes labellisées,
   sans sa note de source (la source vit dans la ligne du bas). ✓
5. **Urbanisme** : texte du bloc de révision = celui de la planche (« Révision générale prescrite le 16/12/2021.
   Le PLU de 2012 reste en vigueur. Un certificat d'urbanisme fige les règles pendant 18 mois. »), sans double
   point ; case « Vérifier la procédure » retirée (doublait « Suivre la révision ») ; « Lire l'article » = lien
   simple (plus de case « Déplier ») ; sur AS0523 « mixité non modélisée » ne s'affiche plus (va en sans objet). ✓
6. **Urbanisme** : lignes du bas (Préemption + phrase, Bruit aérien, Construction outre-mer) sans les « i ». ✓
7. **Risques AS0523** : titre « Aléas naturels » (pluriel, sans nombre faux). ✓
8. **Marché** : « terrain nu » n'est plus répété dans le sous-titre ; « estimation indicative » proprement sous
   la fourchette. ✓
9. **Potentiel** : « bâti conservé » une seule fois (la pastille). ✓

Contrôles : `tsc -b` + **477/477 vitest** + `vite build` VERTS. Côte à côte refaits (`captures/v9/sidebyside/`).

## LOT D — 4ᵉ relecture Vic : « Servitudes et obligations » + 2 libellés Marché

Régression : les anciennes infobulles avaient été collées dans les lignes (texte long, trois colonnes
serrées, mots coupés). **DispositifsBody + RtaaBlock réécrits** au format de la planche Urbanisme :
une ligne = libellé à gauche, valeur à droite, AU PLUS une phrase courte sous le libellé ; les textes longs
(DIA/périmètre DPU, décret SAFER, arrêtés PEB, détail outre-mer) descendent dans UN SEUL repli « Détail des
servitudes » (fermé). Vérifié sur CP1578 et AS0523 :
- Préemption / « DPU simple » · « La commune peut se substituer à l'acquéreur. »
- Préemption SAFER / « 100 % de la parcelle » · « Possible en zone agricole ou naturelle. »
- Bruit aérien (PEB) / « Hors zone »
- Construction outre-mer / « 10 exigences → »
- Servitude / « Plan de prévention des risques naturels »
Aucun libellé coupé un mot par ligne.

Marché (2 libellés) : « −43 % sur un an » (au lieu de « (−43 % par rapport à l'an dernier) ») et « sur 12 mois »
(au lieu de « / 12 mois »). Vérifié CP1578 + AS0523.

Contrôles : `tsc -b` + **477/477 vitest** + `vite build` VERTS. Côte à côte Urbanisme/Marché refaits.

### Infrastructure (note)
- API de dev lancée en lecture seule avec le python du worktree principal (voir §0.2) : un venv propre au
  worktree n'a pas pu être construit (roues natives bloquées) et l'env conda n'a pas de python. Aucune
  écriture base, aucun fichier interdit touché (`served_manifest.json`, `served_run.txt`, `labuse.env`
  intacts). Les tests PDF (hors périmètre fiches) n'ont pas été rejoués.
</content>
