# PLU-FIX-1 — mesure avant/après (06/12/2026, lecture seule)

**Avant** : `parcel_zone_plu` actuelle (plus grand polygone) et code `e4f16b8b6`.
**Après** : règle `zone_servie.sql_zone_servie` calculée au vol (même commune, somme par code, part ≥ 5 % ET (≥ 10 m² OU ≥ 50 % de la parcelle)) et code de la branche.

Méthode :
- requêtes par commune et par section (936), `statement_timeout` 60 s, transaction en lecture seule, 0 échec ;
- capacité = `estimate_capacity` en modèle parcelle carrée, sans la géométrie réelle ;
- aucune table recalculée.

Fichiers :
- `zone_avant_apres.csv.xz` : 434 582 parcelles ;
- `parcelles_qui_changent.csv.gz` : 19 988 parcelles ;
- `comptes_par_commune.json`, `tableau_brut.md` ;
- scripts `mesure_zone.py`, `regles.py` (lancé une fois avec l'ancien code, une fois avec le nouveau) et `analyse.py`.

## Synthèse (seuil final, décision Vic du 06/12)
- **19 988 parcelles changent sur 434 582.** Avec le 1er seuil (5 % ET 10 m²), il y en avait 24 841, dont 5 110 micro-parcelles qui perdaient leur zone. Avec « 10 m² OU 50 % », **plus aucune micro-parcelle n'est sans zone**.
- **Hauteur : 19 824 parcelles perdent un 9 m générique, qui ne sort plus comme un chiffre.**
  - Saint-Benoît : 14 898 parcelles. Leur fiche affiche désormais « 4 à 15 m à l'égout selon le secteur — plan des hauteurs à consulter » (Art. U 4, p. 9) pour Ua/Ub/Ue/Ut. Pour Uap et les AU indicées, sans table au règlement, elle affiche « hauteur à vérifier au règlement ».
  - Saint-Denis : 3 771 (Uavap 3 462…).
  - La Possession : 512.
  - Saint-Leu : 161.
  - Saint-André : 140.
  - Le Port : 116.
  - La Plaine-des-Palmistes : 91.
- **Zone remplacée par une autre (D2) : 152 parcelles.** L'audit en avait relevé 148.
- **Zone perdue : 38 parcelles.**
  - 9 à Saint-Philippe, au RNU : la zone venait de Saint-Joseph (D3).
  - 25 à Saint-Leu et 4 à Salazie : la zone de la commune couvre moins de 5 % de la parcelle. Exemple : Saint-Leu CN0116, 14 475 m², classée UD avant, se trouve dans le trou du zonage AGORAH.

## Par commune
| commune | parcelles | change | zone | zone_perdue | zone_autre | famille | hauteur | chiffre_retire | calibre | capacite |
|---|---|---|---|---|---|---|---|---|---|---|
| Bras-Panon | 6066 | 31 | 1 | 0 | 1 | 1 | 30 | 30 | 0 | 30 |
| Cilaos | 6591 | 1 | 1 | 0 | 1 | 0 | 0 | 0 | 0 | 0 |
| Entre-Deux | 6361 | 19 | 3 | 0 | 3 | 2 | 17 | 16 | 1 | 16 |
| L'Étang-Salé | 9167 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| La Plaine-des-Palmistes | 6475 | 100 | 9 | 0 | 9 | 8 | 94 | 91 | 3 | 91 |
| La Possession | 13450 | 513 | 2 | 0 | 2 | 1 | 513 | 512 | 513 | 471 |
| Le Port | 10277 | 117 | 1 | 0 | 1 | 0 | 117 | 116 | 0 | 91 |
| Le Tampon | 42974 | 16 | 16 | 0 | 16 | 15 | 11 | 1 | 10 | 10 |
| Les Avirons | 8655 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Les Trois-Bassins | 5358 | 17 | 1 | 0 | 1 | 1 | 16 | 16 | 0 | 15 |
| Petite-Île | 13246 | 24 | 24 | 0 | 24 | 19 | 1 | 0 | 1 | 1 |
| Saint-André | 22759 | 144 | 4 | 0 | 4 | 1 | 140 | 140 | 0 | 140 |
| Saint-Benoît | 21804 | 14898 | 0 | 0 | 0 | 0 | 14898 | 14898 | 14346 | 14370 |
| Saint-Denis | 38557 | 3776 | 6 | 0 | 6 | 1 | 3771 | 3771 | 48 | 3490 |
| Saint-Joseph | 29081 | 12 | 3 | 0 | 3 | 3 | 9 | 9 | 0 | 9 |
| Saint-Leu | 23114 | 189 | 48 | 25 | 23 | 45 | 165 | 161 | 29 | 154 |
| Saint-Louis | 29342 | 5 | 5 | 0 | 5 | 3 | 0 | 0 | 0 | 0 |
| Saint-Paul | 51597 | 36 | 36 | 0 | 36 | 32 | 1 | 1 | 1 | 1 |
| Saint-Philippe | 4180 | 9 | 9 | 9 | 0 | 9 | 0 | 0 | 9 | 9 |
| Saint-Pierre | 42654 | 65 | 5 | 0 | 5 | 5 | 62 | 60 | 2 | 61 |
| Sainte-Marie | 16832 | 2 | 2 | 0 | 2 | 1 | 0 | 0 | 0 | 0 |
| Sainte-Rose | 6302 | 2 | 2 | 0 | 2 | 2 | 1 | 1 | 1 | 1 |
| Sainte-Suzanne | 12677 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Salazie | 7063 | 12 | 12 | 4 | 8 | 12 | 1 | 1 | 5 | 5 |
| **Total** | **434582** | **19988** | **190** | **38** | **152** | **161** | **19847** | **19824** | **14969** | **18965** |

## 10 exemples
| parcelle | avant | après |
|---|---|---|
| Saint-Benoît AR0187 | Ub, 9 m, 4-5 logements | Ub, « 4 à 15 m à l'égout selon le secteur », non calibrée, capacité non calculée |
| Saint-Denis AM0398 | Uavap, 9 m, 0-1 logement | Uavap, hauteur à vérifier, capacité non calculée |
| La Possession BO0606 | UAv, 9 m | UAv, hauteur à vérifier, non calibrée |
| Le Tampon BW1541 | Ua, 21 m, 1-3 logements | Uav (zone de la fiche), 16 m, 1-2 logements |
| Le Port AK0802 | Uv, 0 logement | Uc (zone de la fiche), 16 m, 156-157 logements |
| Saint-Denis HM0129 | Uvac, 59-60 logements | Ui (zone de la fiche), 130-131 logements |
| Saint-Philippe BE0017 | Nli (zone de Saint-Joseph) | aucune zone (RNU) |
| Saint-Leu CN0116 | UD, 26-33 logements | aucune zone (UD de la commune < 5 % de la parcelle) |
| Saint-Paul AI0330 (12 m²) | N | N (micro-parcelle : garde sa zone avec le seuil final) |
| La Possession, 165 parcelles en UAv | 9 m | « hauteur à vérifier au règlement » (de même pour AUAv et AUBm) |

## Saint-Benoît : hauteur par secteur
Aucune donnée n'est chargée pour la hauteur par secteur :
- les 458 prescriptions de 97410 portent sur les EBC, le patrimoine, les ER, le L111-6, les corridors, P2/P3 et les loupes 1-2, jamais sur une hauteur ;
- aucune autre couche de 97410 n'en porte non plus.

La fiche affiche donc la fourchette du règlement, avec l'article et la page, et aucune capacité chiffrée. Lire le secteur exact demanderait d'ingérer le plan des hauteurs.

## Tables calculées devenues périmées
Aucune n'est recalculée : le recalcul se fera une seule fois, avec celui des sources.

| table | lignes | pourquoi |
|---|---|---|
| parcel_zone_plu (+ _version) | 430 320 | la signature change (REGLE_ZONE_VERSION) ; la zone servie diffère sur 190 parcelles |
| mvt_parcels / mvt_tile_cache | 432 591 / 303 | zone_lib/zone_fam des tuiles (carte, filtres) |
| parcel_viabilisation | 434 582 | zone_fam lue dans parcel_zone_plu |
| parcel_residuel_runs | 866 458 | résiduel calculé avec la hauteur 9 m (Saint-Benoît, Saint-Denis, La Possession…) |
| parcel_bloc_membres | 60 640 | colonne zone |
| parcel_renouvellement | 55 991 | colonne zone_plu |
| fiche_cache / commune_contexte_cache | 167 / 24 | fiches figées avec l'ancienne zone ou l'ancienne hauteur |
| vides en local, à refaire en prod | 0 | p_model_* (zone au centroïde → parcel_zone_plu), score_labuse, parcel_au_statut, parcel_filtre_bati |
