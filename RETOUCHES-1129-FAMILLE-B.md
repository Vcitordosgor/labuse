# RETOUCHES-1129 — Famille B (questions) — réponses

Aucun code modifié. Base `labuse` lue en lecture seule (API :7700 lancée en `default_transaction_read_only`).
Chaque réponse porte sa preuve : la commande qui permet de la refaire et ce qu'elle a rendu le 29/11/2026.

---

## n° 2 (p. 1) — Pourquoi « révision » partout ? Il y a une nouvelle version ?

**Non, il n'y a pas de nouvelle version.** Une révision est une procédure en cours en mairie. Tant
qu'elle n'est pas approuvée, **le PLU actuel reste celui qui s'applique**. Le badge dit « ça va bouger »,
pas « ce PLU est périmé ».

- **Révision générale** : réécriture complète du PLU, y compris le projet de la commune (PADD). Elle dure
  plusieurs années, de la prescription à l'approbation.
- **Révision allégée** : changement ciblé (une protection, une zone) sans toucher au projet de la commune.
- **Modification** : ajustement du règlement ou du zonage, sans toucher au projet de la commune. C'est plus
  court (Saint-Pierre : enquête publique close le 30/10/2026).

**Pourquoi autant de badges : deux sources mélangées dans la même pastille** (`PluAnnuaire.tsx:142`).

| Source | Communes | Ce qui est prouvé |
|---|---|---|
| Radar PLU (`veille_plu`, pièce datée et ouverte) | **8** : L'Étang-Salé (prescrite 28/04/2022), La Plaine (24/09/2015), Saint-André (arrêtée 22/06/2022), Saint-Denis (27/09/2024), Saint-Leu (avis commission), Saint-Louis (25/02/2022), Saint-Paul (16/12/2021), Les Trois-Bassins (02/06/2022) | une révision générale **en cours** |
| Inventaire du contre-audit (`config/plu_dates_gpu.yaml`, 22/11/2026) | **4 de plus** : La Possession (révision allégée), **Saint-Benoît** (révision générale), **Le Tampon** (révision générale), Saint-Pierre (modification n° 1) | un relevé, parfois **sans date ni pièce** |

Pour Saint-Benoît et Le Tampon, le radar dit « aucune procédure PLU lourde » alors que l'annuaire affiche
« révision ». C'est le bug n° 3, **couvert par CORRECTION-6 A2** (une seule source : le radar).

**Ma proposition** (pas faite, c'est E/F) : un « i » sur la pastille, qui dit en une phrase le type, le
stade et la date, et « le PLU en vigueur reste opposable ».

Preuve :

```bash
curl -s http://127.0.0.1:7700/modules/plu-annuaire/communes
```

Regarder `procedure_active` / `procedures_inventaire` par commune.

---

## n° 8 (p. 3) — C'est quoi « GPU » ? « Lot GPU du xxx » sert au client ?

- **GPU = Géoportail de l'Urbanisme** (geoportail-urbanisme.gouv.fr), le site de l'État où chaque commune
  dépose son PLU. C'est là que LABUSE lit le règlement et le zonage.
- **« Lot GPU du 17/09/2025 » n'est pas utile au client, et il peut tromper.** C'est la date écrite dans
  l'identifiant du dépôt (`97404_PLU_20250917`). Ce n'est **ni** la date d'approbation du PLU (L'Étang-Salé :
  22/06/2017), **ni** celle de sa dernière modification (04/12/2024), **ni** celle de sa mise en ligne
  (08/12/2025). Selon la commune, elle tombe sur l'une ou l'autre (Cilaos : c'est l'approbation, voir
  CORRECTION-6 A5).
- **Ce qui compte pour le client** : « PLU approuvé le 22/06/2017 · modifié le 04/12/2024 ». Ces deux
  dates sont déjà servies (`date_approbation`, `derniere_modification_couverture`).

**Ma proposition** : remplacer « Lot GPU du … » (`PluAnnuaire.tsx:175`, et « lot du … » l. 217) par ces
deux dates, et garder l'identifiant du dépôt dans le « i ». C'est un texte qui porte une date de source
(famille F), donc deux versions te seront montrées avant de toucher.

---

## n° 18 (p. 6) — « Les 24 communes » : pourquoi des « — » ?

**« — » veut dire : pas assez de ventes pour donner une médiane fiable. Ce n'est pas une donnée oubliée.**

- **€/m² VEFA** : « — » sous **8 ventes VEFA** (sur 5 ans). Base locale : Saint-Louis 5, Saint-Benoît 6,
  Saint-André 1, Sainte-Suzanne 1, Saint-Joseph 0 → « — ». Ce sont exactement les communes à « — » de ta
  capture.
- **€/m² terrain nu** : « — » sous **10 ventes** de terrain nu. Pour Saint-Philippe, « — » parce que la
  commune est au RNU (pas de zone U/AU à comparer).
- **€/m² ancien** : « — » sous 100 ventes. Aucune commune n'est concernée aujourd'hui (la plus petite,
  Salazie, en a 112).
- **Ces deux seuils viennent de la config** : `config/dvf_profils.yaml`, `seuil_effectif: 8` et
  `terrain_cellule_commune: 10`.
- **Le motif est déjà affiché** au survol de chaque « — » (« — : moins de 8 ventes VEFA (n = 5) ») et dans
  la Légende.

Preuve :

```bash
curl -s http://127.0.0.1:7700/comparateur-communes
```

Regarder `prix_neuf_n`, `prix_terrain_nu_n` et `plu_rnu`. La vérification des « i » est au n° 19
(famille D).

---

## n° 26 (p. 10-11) — Des noms différents qui mènent à la même société ?

**Ce ne sont pas des noms de la même société : ce sont des vendeurs différents vers un même acheteur.**

- Chaque ligne se lit **ancien propriétaire (gris) → nouveau propriétaire (blanc)**. Entre deux
  millésimes du fichier DGFiP des parcelles de personnes morales, le titulaire de la parcelle a changé.
- Le titre de l'accordéon, c'est **l'acquéreur** (le blanc). Ses parcelles sont regroupées dessous, chacune
  avec son ancien propriétaire (`Communes.tsx:174-191`, regroupement par SIREN du nouveau titulaire).
- **Tes 5 cas** :
  - **COMMUNE DU TAMPON → SEDRE** (70 parcelles) : la SEDRE (aménageur public) reprend 70 parcelles de la
    commune.
  - **PIANO → SOMABIR et MEZZO → SOMABIR** : trois SIREN **différents** (PIANO 424 937 704, MEZZO
    485 225 486, SOMABIR 397 960 725). Deux sociétés passent leurs parcelles à une troisième. C'est souvent
    une absorption au sein d'un groupe, ou une vente ; **le fichier DGFiP ne dit pas laquelle**.
  - **ETS PUBLIC FONCIER, SARL DORIQUE 7 → SEMAC** : deux vendeurs différents vers la même SEM.
  - **SCI RD-M, GFA HOAREAU → IRSOL 3** : deux propriétaires vers le même acquéreur.
  - **SUCCESSION DAUPIARD MARIE EDITH → SUCCESSION DAUPIARD JOSEPH CELESTIN** : pas une vente. Le titulaire
    inscrit passe d'une succession à une autre dans la même famille.
- L'écran le dit déjà dans sa note d'API : « N'affirme pas une vente ». Ce qui manque à l'écran, c'est une
  ligne qui explique comment lire « gris → blanc ». C'est une retouche A ; je peux l'ajouter si tu veux.

Preuve :

```bash
curl -s "http://127.0.0.1:7700/communes/Saint-Joseph/acquisitions-pm?limit=2000"
```

Lignes `PIANO → SOMABIR` (BK0560, BS0396) et `MEZZO → SOMABIR` (BS0438, BS0440), 2023→2024.

---

## n° 36 (p. 15) — Les programmes publiés sont-ils mis à jour à chaque fois ?

**Non. Rien n'est automatique.**

- La liste « Programmes publiés sur leur site » vient d'une **collecte manuelle par l'admin**
  (`src/labuse/promo/collecte.py`). Il colle l'adresse de la page « nos programmes » du promoteur, LABUSE en
  tire nom, commune, lien et année, puis l'admin **valide ligne par ligne**.
- Aucun passage automatique (pas de tâche de nuit) : c'est voulu, pour ne pas aspirer les sites.
- **Base locale** : 9 programmes, **1 seul promoteur**, tous relevés le **31/08/2026**, rien depuis.
- **Le « rattaché à Saint-Paul 2024 »**, lui, est recalculé à chaque affichage : c'est le lien entre le
  programme et une opération connue (permis). En revanche, la liste des programmes ne bouge que si l'admin
  relance la collecte (écran Admin → Programmes ; le bloc de collecte a quitté la Veille en famille A).
- **Présentation** (« pas top ») : c'est une refonte (famille E), maquette à faire.

Preuve :

```bash
psql -d labuse -c "SELECT count(*), count(DISTINCT promoteur_siren), min(created_at)::date, max(created_at)::date FROM programmes"
```

Résultat : `9 | 1 | 2026-08-31 | 2026-08-31`.

---

## n° 42 (p. 21) — « Voir sa frise » sert à quelque chose ?

Peu. Elle redisait les permis et les acquisitions déjà listés sur la carte du promoteur. **Retirée en
famille A** (commit `67918ae05`, ta décision). La seule ligne utile, « Permis qu'elle a déposés
(pétitionnaire) », est gardée sur la carte. Elle distingue le **demandeur** du permis du
**propriétaire** du terrain. Le bouton Scan patrimoine tient sur une ligne. Capture : `A43-veille-carte`.

---

## n° 48 (p. 25) — « Couverture inconnue » : pourquoi autant ? Ça veut dire quoi ?

**Tu as raison de douter.** Pour cinq familles, « Couverture inconnue » est **faux** : la couche a bien été
contrôlée, sur toute l'île, et rien n'a été trouvé.

- **La règle du code** (`servitudes.py:157-195`) : une famille muette n'est « sans intersection » que si la
  couche est enregistrée **pour la commune de la parcelle** (colonne `spatial_layers.commune`). Sinon elle
  est « Couverture inconnue ».
- **Le problème** : 5 couches sont chargées pour **toute l'île** sans commune rattachée (colonne vide sur
  100 % des lignes) :

  | Couche | Lignes | Avec commune |
  |---|---|---|
  | 50 pas géométriques | 163 | 0 |
  | ZNIEFF | 162 | 0 |
  | Ravines / domaine public fluvial | 281 | 0 |
  | Zones humides | 3 122 | 0 |
  | Mesures compensatoires (ERC) | 24 | 0 |

  Elles tombent donc en « Couverture inconnue » **sur toutes les parcelles de l'île**. Échantillon de 40
  parcelles (Saint-Paul, Saint-Denis, Saint-Pierre, Le Tampon, Saint-Leu) : **40/40** affichent ces 5 puces.
- **Les vrais « inconnus »** existent aussi. La préemption (DPU) n'est chargée que pour 4 communes,
  l'assainissement non collectif pour 4, le bruit aéroportuaire n'a de commune que pour 1 (12 lignes). Là,
  « Couverture inconnue » dit vrai.
- **Le texte « La couche n'est pas démontrée ingérée… l'absence d'alerte ne vaut pas absence réelle »**
  porte une précision de vérité : je le traiterai en famille F (deux versions courtes).

**C'est un défaut** (étiquette fausse). Pour le corriger, il faudrait dire au code que ces 5 couches
couvrent les 24 communes. **Aucun chiffre servi ne change** : seules des puces passeraient de « Couverture
inconnue » au « i » « contrôlé, rien trouvé ». **Corrigé ensuite en famille C, après ton accord** (voir RETOUCHES-1129-FAMILLE-C.md, n° 48).

Preuve :

```bash
psql -d labuse -c "SELECT kind, count(*), count(commune) FROM spatial_layers WHERE kind IN ('cinquante_pas','znieff','dpf','zone_humide','mesures_compensatoires') GROUP BY 1"
```

Échantillon des 40 parcelles : `ech51.txt` dans le scratchpad de la session.
