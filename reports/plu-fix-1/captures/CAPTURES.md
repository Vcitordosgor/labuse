# PLU-FIX-1 — captures de fiche avant / après (08/12/2026)

Deux serveurs en LECTURE SEULE (`PGOPTIONS=-c default_transaction_read_only=on`), même base :
- **avant** = main `62743d9b7` (API 8666 / front 5866) ;
- **après** = fix/plu-fix-1 (API 8665 / front 5865), front corrigé (note de hauteur, voir plus bas).

Aucune table recalculée : `parcel_zone_plu`, `parcel_residuel_runs`, `fiche_cache`… restent ceux d'avant.

| Parcelle | Avant | Après | Fichiers |
|---|---|---|---|
| Saint-Benoît **97410000AK0795** (Ua, 1 343 m²) | Hauteur « 9 m — hauteur estimée » ; Potentiel « capacité R+2 » | Hauteur « 4 à 15 m · Art. U 4 · p. 9 » + note « fixée secteur par secteur… 4 à 15 m à l'égout selon le secteur — plan des hauteurs à consulter (Art. U 4 · p.9) ; capacité non calculée » ; Potentiel « capacité non chiffrée », gabarit « hauteur réglementaire à vérifier au règlement » | `AK0795_*` |
| Le Tampon **97422000BW1541** (192 m², Ua 48 % / Uav 52 %) | Fiche **Uav** (16 m égout) alors que la carte (`parcel_zone_plu`) dit **Ua** | Fiche **Ua** = carte (la ligne écran fait foi). Après recalcul de `parcel_zone_plu` : **Uav** partout (règle D2, mesure) | `BW1541_*` |
| Saint-Philippe **97417000BE0017** (77 134 m², commune au RNU) | Zone **Nli de Saint-Joseph** (97412), part 0,01 %, « Règlement PLU non outillé » | « Commune au règlement national d'urbanisme — pas de PLU local », zone « non publié au GPU » (règle D3) | `BE0017_*` |

## Ce qui reste visible tant que les tables ne sont pas recalculées
- **AK0795** : la fiche après garde « 1 244 m² de SDP constructible restante ». Ce chiffre vient du run résiduel
  servi (`parcel_residuel_runs`, calculé avec le 9 m générique). Il disparaît au recalcul (le moteur rend
  désormais `hauteur_indispo`).
- **BW1541** : Ua jusqu'au recalcul de `parcel_zone_plu`, puis Uav.

## Correctif front fait pendant les captures
La tuile Hauteur abrégeait la valeur servie en « 4 à 15 m » et la note de zone n'était affichée qu'en zone A/N :
« plan des hauteurs à consulter » et « capacité non calculée » n'apparaissaient pas. `blocks.tsx` affiche
désormais la note quand `hauteur_a_verifier` (test `HauteurAVerifier.test.tsx`).
