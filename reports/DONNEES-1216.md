# DONNEES-1216 — quatre ajouts de données (suite de DONNEES-CANDIDATES-1)

16/12/2026 · branche `feat/donnees-1216` (depuis origin/main 8df1cdce3), 5 commits, **aucun merge, aucun push**.
Écritures en **base locale `labuse` uniquement** (rien en prod). Captures avant/après : `~/Desktop/donnees-1216/`.

## 1. Noms des ravines — fait
- **Fiche, ligne ravine de Risques :** elle affichait « Ravine du domaine public fluvial à 0 m ». Elle affiche maintenant le nom, par exemple « Ravine Montauban (domaine public fluvial) à 0 m » (`couverture._ligne_ravine_dpf`). Le nom vient de `attrs.toponyme` de la ravine DPF la plus proche (DEAL). Les 281 tronçons sont tous nommés.
- **Carte :** quand « Ravines et reculs (DPF) » est cochée, le nom s'écrit le long du tracé dès le zoom 13.
  - Ce qu'il a fallu corriger pour que l'étiquette apparaisse :
    1. la couche passait par la table découpée `tuyau_subdivise`, dont les morceaux sont trop courts pour porter un nom ; une couche linéaire étiquetée est désormais servie depuis `spatial_layers` ;
    2. les ravines sont très sinueuses : avec l'angle maximal par défaut (35°), aucune étiquette n'était rendue (mesuré) ; il est passé à 100°.
  - Limite : sur les portions les plus tortueuses, le nom ne trouve pas toujours sa place.
- Captures : `avant/apres-1-fiche-ravine.png`, `avant/apres-1-carte-ravines.png`.

## 2. Noms des routes — fait
- **Source :** IGN **BD TOPO® v3**, classe `troncon_de_route`, WFS Géoplateforme (`data.geopf.fr/wfs/ows`, `BDTOPO_V3:troncon_de_route`), **Licence Ouverte Etalab 2.0**.
  - Nom retenu : le nom de voie BAN (`nom_voie_ban_gauche`, sinon `_droite`), sinon le toponyme de route nommée, sinon le numéro de route.
  - Les noms « collaboratifs » (abrégés, en majuscules) ne sont pas utilisés.
- **Commande :** `labuse voirie-noms` (module `ingestion/voirie_noms.py`).
  - La moisson remplit `voirie_nom_bdtopo` : 149 724 tronçons lus, 87 344 nommés, 0 rejet hors 974.
  - Le rattachement pose `attrs.nom_voie` sur la voirie, à géométrie égale (distance de Hausdorff < 2 m). Résultat : **87 341 sur 87 344**.
  - Au total, **58 %** des 149 708 tronçons ont un nom : de 27 % à Sainte-Rose à 71 % à Saint-Denis. Les autres n'ont pas de nom dans la BD TOPO, et rien n'est inventé.
- **Carte :** nouvelle couche « Noms des voies » (famille Transport et mobilité), visible dès le zoom 14, étiquettes dès le zoom 15.
- **Fiche, ligne Voie publique de Réseaux :** elle affiche maintenant le nom de la voie nommée la plus proche, à 15 m au plus. Exemples : « Route de la Montagne (C.D. 41) · Accès voirie. », « Rue Amiral Bosse · … ». Le champ API est `voie_desserte`.
  - Limite : c'est la voie la plus proche, pas forcément celle de l'accès réel.
- Captures : `avant/apres-2-fiche-voie.png`, `avant-2-3-carte-voies-velo.png`, `apres-2-carte-noms-voies.png`.

## 3. Pistes cyclables — fait
- **Source au registre :** « Aménagements cyclables Île de la Réunion (Geovelo / OSM) ».
  - Statut connecté, mode mensuel ; licence **ODbL** (« © les contributeurs OpenStreetMap, Geovelo ») inscrite dans `legal_notes`.
  - Déclarée dans le pont `NOM_VERS_SLUG` et dans la carte des réservoirs (`pistes_cyclables_geovelo`).
- **Commande :** `labuse ingest-pistes-cyclables`. Elle prend la dernière ressource Parquet de data.gouv.fr et la lit avec duckdb, déjà dépendance du projet.
  - **Garde-fou 974 :** code commune 974xx **et** géométrie dans l'emprise de l'île.
  - Résultat : 2 076 tronçons lus, 2 076 insérés, 0 rejet, 23 communes (aucun aménagement à Salazie dans OSM).
  - Fichier : `la-reunion-20261201.parquet`.
- **Carte :** couche « Aménagements cyclables », dans la famille transport renommée « **Transport et mobilité** ».
  - Couleurs par type : piste, voie verte, bande, couloir bus + vélo, autre.
  - L'ODbL figure dans la légende, le « i » et le popup.
- Capture : `apres-3-carte-pistes-cyclables.png`.

## 4. Zonages d'assainissement — mesuré, branché là où c'est complet
**Mesure :** part des parcelles U/AU du PLU calibré dont le centroïde tombe dans un zonage GPU. Script : `scripts/donnees_1216_couverture_assainissement.sql`.

| Commune | Zonages | Parcelles urbaines couvertes | Verdict |
|---|---|---|---|
| Le Port | 92 | 97,6 % | **complète** |
| L'Étang-Salé | 20 | 95,8 % | **complète** |
| Saint-Denis | 119 | 91,2 % | partielle : existant gardé |
| Saint-Paul | 27 | 75,2 % | partielle : existant gardé |
| 20 autres communes | 0 | — | aucun zonage au GPU |

Seuil retenu : ≥ 95 %. Les 258 zonages sont tous dans ces 4 communes.

**Communes qui manquent :** Les Avirons, Bras-Panon, Entre-Deux, Petite-Île, La Plaine-des-Palmistes, La Possession, Saint-André, Saint-Benoît, Saint-Joseph, Saint-Leu, Saint-Louis, Saint-Pierre, Saint-Philippe, Sainte-Marie, Sainte-Rose, Sainte-Suzanne, Salazie, Le Tampon, Les Trois-Bassins, Cilaos (aucun zonage). Saint-Denis et Saint-Paul sont partielles.

- **Carte :** couche « Zonages d'assainissement » (famille Réseaux), collectif et non collectif, limitée au Port et à L'Étang-Salé.
- **Fiche :** problème trouvé : la table de job `parcel_anc` est incomplète. Au Port, 3 051 parcelles situées dans un zonage n'y figurent pas, et leur fiche affichait le taux INSEE du secteur.
  - Pour les deux communes complètes, la ligne Assainissement lit désormais le zonage **en direct** (`anc_service.COMMUNES_ZONAGE_COMPLET`).
  - Exemple : 97407000AE0050 passe de « 0 % du secteur IRIS… » à « Zonage réglementaire à Le Port : raccordement au tout-à-l'égout (collectif) ».
  - Ailleurs, rien ne change.
- Captures : `avant/apres-4-fiche-assainissement-le-port.png`, `apres-4-carte-zonages-assainissement.png`.

## Statut du SAR (source 118) — non modifié, volontairement
Mon audit DONNEES-CANDIDATES-1 se trompait. Les 2 453 objets `kind='sar'` viennent de la **source 15**, « data.regionreunion.com — Potentiel foncier », qui est connectée et sert d'approximation. Ils ne viennent pas de la source 118. La 118 est le SAR officiel : sa couche vectorielle n'est publiée nulle part (vérifié en septembre et rappelé dans ses notes). « Partenariat requis » est donc le bon statut. Le passer en « connecté » serait faux. Il n'y a pas d'incohérence à corriger.

## Tests
- `tsc` vert. Nouveau `tests/test_donnees_1216.py` : 6/6.
- Compteur de `test_registre` : 129 → 130 sources.
- Sur un lot ciblé (registre, sources, verrous, anc, couverture, tuyau…) : **232 verts, 13 rouges**. Les 13 rouges sont **identiques sur origin/main**, vérifié dans un worktree de base. Ce sont des verrous « sur la base réelle » : sonde arrêtée depuis 12 jours, orphelines, etc.
- vitest carte, fiche et lib : 201 verts. Les 2 rouges sont **identiques sur main** (`maplibre-gl` « Denied ID », dû au lien symbolique vers node_modules).

## À charger en prod ensuite (dans cet ordre, après merge et déploiement)
1. **Registre :** `labuse seed-sources`. Il ajoute la ligne « Aménagements cyclables Île de la Réunion (Geovelo / OSM) » avec son mode et sa cadence. En local, je n'ai inséré que cette ligne, pour ne pas réécrire les autres.
2. **Noms de voie :** `labuse voirie-noms`. Moisson WFS IGN d'environ 15 min, création de la table `voirie_nom_bdtopo`, pose de `attrs.nom_voie` et `attrs.numero_route` sur `spatial_layers` voirie, puis purge du cache des tuiles. À vérifier ensuite : environ 87 000 tronçons de voirie nommés.
3. **Pistes cyclables :** `labuse ingest-pistes-cyclables`. Téléchargement data.gouv.fr d'environ 320 Ko, 2 076 tronçons attendus, purge du cache des tuiles. Premier chargement, donc le garde « couverture en baisse » ne bloque pas. En local, la relance a demandé `LABUSE_COUVERTURE_BAISSE_AUTORISEE=1`, parce que les sous-types ont été renommés en libellés lisibles.
4. **Rien à charger** pour les ravines ni pour l'assainissement : ils lisent `dpf` et `zonage_assainissement`, déjà en base. **À vérifier en prod (lecture seule) :** `dpf` porte bien `attrs.toponyme`, et le script `scripts/donnees_1216_couverture_assainissement.sql` redonne Le Port et L'Étang-Salé ≥ 95 %. Sinon, il faut corriger la liste `COMMUNES_ZONAGE_COMPLET` et le filtre de la couche, qui sont codés en dur.
5. **Redémarrer l'API.** Le cache des fiches est indexé sur le commit, donc le déploiement le renouvelle.
