# PDF-RETOUCHES-1 — remarques du PDF de Vic, lots A et B

Branche `fix/pdf-retouches-1` (partie d'origin/main `dcd51f294`). Référence : `TABLEAU.md` de `audit/verif-correc-1`.
Fichiers interdits respectés : rien dans `components/fiche/*`, ni dans la partie fiche de `styles/index.css`, ni dans `MapView.tsx`.
Base en lecture seule (`default_transaction_read_only=on` sur toutes les API et mesures). Pas d'accès à la prod. Pas de merge dans main.
Captures avant/après : `captures/` (avant = origin/main, après = la branche ; navigateur Chrome sans interface, 1440 × 900).

## LOT A — retouches d'affichage (commit `3514ad3a0`)

| N° | État | Ce qui change | Capture |
|---|---|---|---|
| 5 | corrigé | Outil PLU : le « i » est soudé au dernier mot du titre (`whitespace-nowrap`), il ne passe plus seul à la ligne. | `n05-*` |
| 13 | corrigé | « Nouveaux propriétaires (sociétés) » : le sous-titre n'est plus tronqué, il passe à la ligne. | `n13-*` |
| 27 | corrigé | Piscines : « N confirmées · » et « N détections à confirmer » sont deux blocs insécables qui passent à la ligne au lieu d'être coupés à droite. | `n27-*` |
| 29 | corrigé | « 5 911 propriétaires publics masqués ». ⚠ Le nombre compte des **blocs** de propriétaires publics (`count(*)` sur `parcel_blocs`), pas des propriétaires distincts. Le libellé suit la demande de Vic. Si besoin d'exactitude : « 5 911 blocs publics masqués ». | `n29-*` |
| 14 | corrigé | Scan patrimoine, onglet Possession : l'oiseau « Lecture du patrimoine… » remplace l'écran vide. | `n14-*` |
| 16 | corrigé | L'oiseau aux endroits listés par le tableau, sauf `Fiche.tsx` : Assemblage, Étude (×2), Programme (×2), PLU (×2), ModulePanel (×3), Gabarit, Comparatif, Header (×3). Les boutons passent par `loading` : vert plein non assombri, non cliquable. | `n16-*` (Assemblage) |

Hook du lot A : secrets OK · tsc OK · vitest 476/476 · unitaires Python 5 885 passés / 0 échec · cohérence 89 passés, aucun écart.

## LOT B — bugs

| N° | État | Détail |
|---|---|---|
| 22 | corrigé | Le bouton est aussi proposé sur une parcelle inconstructible, renommé « Vue 3D du terrain réel » (titre de la visionneuse aligné). Vérifié sur 97415000DS0407 : la scène répond (terrain + contour, sans zone d'implantation), la visionneuse s'ouvre avec ses coupes. La garde admin est inchangée. Capture `n22-*`. |
| 24 | corrigé (cause revue, voir « N° 24 — revérification » plus bas) | Avec le fond régional 5 m (présent en prod et dans labuse-main), le rendu est **correct** (`captures/n24-relief.png`). La tour venait d'un worktree sans `data/mnt5m/reunion.tif` (fichier ignoré par git) : la fenêtre LiDAR (≈ 120 m) était posée sur 0 m. C'est le cas du worktree `labuse-fiche-visuel-1`, d'où vient la capture de Vic, et de `labuse-verif` (capture d'audit r24). **Garde ajoutée** : sans fond régional, ni la route `/relief/{idu}` ni les tuiles ne servent de relief ; la vue 3D reste inclinée (45°) sur un sol plat, avec « Relief indisponible pour cette vue. ». Test `tests/test_pdf_retouches_relief.py`. Captures `n24-avant` (worktree sans fichier : la tour), `n24-apres` (garde), `n24-relief` (avec fichier). |
| 30 | **corrigé (piste B, décision du 07/12 : chauffe mémoire)** | Voir ci-dessous. |

### N° 30 — Successions à venir : cause, mesures, proposition

**Cause** (mesurée sur la base locale, en lecture seule) : la première page de l'île met **≈ 40-45 s**. Sur ce total, **41 s** sont passées dans `potentiel_batir_batch`, appliqué aux 5 550 parcelles éligibles avant la pagination (CORRECTION-3). Le coût réel est par parcelle : `verdict_ppr_partiel` sur 992 parcelles (géométrie PPR, fragment hors rouge, puis moteur de faisabilité complet), plus `parcel_faisabilite` sur les zones AU fermées. En plus, la mémoire est indexée **par page** : chaque page, commune, filtre « résiduel minimum » ou « radiées » refait tout le calcul. Référence avant : île p.1 40,7 s · île p.2 38,8 s · dernière page 41,8 s · Saint-Paul 14,3 s · résiduel ≥ 500 50,2 s · radiées 5,9 s.

**Ce qui a été essayé, sans changer les résultats** (diff `n30-proposition.diff`) :
1. un classement mémorisé par fraîcheur + commune, indépendant de la page et des filtres ;
2. `potentiel_batir_batch` lancé en parallèle par paquets, une session par paquet.

Parité **strictement identique** (JSON complet) sur les 6 requêtes ci-dessus. Mais le meilleur temps obtenu est **≈ 19-20 s**, avec 6 comme avec 8 paquets. Chaque paquet prend 12 à 18 s même avec 1/8 du travail : la partie Python du moteur est bridée par le verrou global de Python (GIL), donc les threads ne passent pas l'échelle. Réécrire `verdict_ppr_partiel` et le moteur en une seule requête groupée changerait la logique : le risque sur les résultats est réel.

**Proposition (à décider)** :
- **A (recommandé)** : précalculer le plancher servi (`sdp_servie` + libellé du potentiel) des parcelles du radar succession au moment du calcul Score V, dans `parcel_veille_succession` ou une table voisine. La liste devient une simple lecture (< 1 s). Cela demande une écriture en base et un recalcul : accord de Vic nécessaire.
- **B (sans écriture en base)** : garder le diff proposé (pages et filtres instantanés après le premier appel, premier appel ≈ 20 s) et chauffer le classement de l'île au démarrage de l'API. C'est un précalcul en mémoire : le premier client ne paie rien, mais un redémarrage coûte ≈ 20 s de calcul de fond.
- Dans les deux cas : un délai maximal et un message côté front (`lib/api.ts` n'a ni délai ni signal d'abandon), pour ne plus afficher un squelette pendant plusieurs minutes.

### N° 30 — suite : piste B appliquée (chauffe mémoire)

- Le diff proposé est appliqué : classement mémorisé par fraîcheur + commune, `potentiel_batir_batch` par paquets.
- Le réchauffage du worker (`_rechauffer_worker`) appelle `rechauffer_successions` : classement de l'île + 1re page.
- Un fil de **veille** (`veille_successions`, toutes les `LABUSE_SUCCESSIONS_VEILLE_S` secondes, 600 par défaut, 0 = coupé) recalcule ce classement dès que sa clé de fraîcheur change. Sans cette veille, la clé (qui porte `current_date`) faisait tout redevenir froid après minuit.
- La chauffe ne tourne que là où le réchauffage existe déjà (hors `env=local`, ou `LABUSE_WARM_ON_BOOT=1`).

Mesures (base locale, lecture seule) :
- **Route après chauffe**, comparée à la référence d'avant (JSON identique sur les 6 requêtes) : île p.1 0,02 s · p.2 0,49 s · dernière page 0,74 s · résiduel ≥ 500 0,29 s · radiées 0,32 s · Saint-Paul (commune non chauffée) 5,3 s.
- **API démarrée avec réchauffage**, journal : « Successions chaud en 17,9 s ». En HTTP : île 0,12 s · page 2 0,74 s · résiduel ≥ 500 0,81 s · radiées 0,39 s · Le Tampon 3,9 s.

Limite : une commune jamais demandée coûte ≈ 4-5 s au premier appel ; ensuite elle est en mémoire jusqu'au changement de clé. Pendant les ≈ 20 s qui suivent un redémarrage (ou minuit), un appel île paie le calcul en cours (≈ 20 s, contre ≈ 45 s avant). Non fait : un délai maximal côté front.

### N° 24 — revérification avec le fond régional présent (07/12, après remarque)

Ma première cause (« fond régional absent ») était juste **pour les worktrees**, mais fausse pour la prod. `data/mnt5m/reunion.tif` existe en prod et dans `labuse-main`. Il manquait seulement dans les worktrees, car `data/*` est ignoré par git : c'est le cas de `labuse-pdf-retouches`, `labuse-verif`, `labuse-fiche-visuel-1` et `labuse-fix-422`. Ma vérification initiale de `labuse-main` était mal lue.

- **Rejeu avec relief** (worktree pointé sur le fichier de labuse-main) : `captures/n24-relief.png`. Le rendu est **correct** : relief continu, la fenêtre LiDAR 0,5 m se raccorde au 5 m sans marche (tuiles z14 à z18 : 0 % de pixels à 0 m, altitudes 466-506 m autour de CP0637), le volume de 12 m est posé sur le terrain, aucune tour.
- **Ce qui produisait la tour chez Vic** : sa capture vient de la branche `fix/fiche-visuel-1` (établi au n° 3 de VERIF-CORREC-1 : fond `#0C1A12`, propre à cette branche). Cette branche tourne localement depuis `~/Desktop/labuse-fiche-visuel-1` (fv-front, port 5825), et ce worktree **n'a pas** `data/mnt5m/reunion.tif`. Les tuiles y posaient donc la fenêtre LiDAR (≈ 120 m) sur 0 m : la parcelle, à ≈ 480 m, devenait une tour. Même cause pour la capture d'audit r24 (`labuse-verif`, fichier absent aussi). La prod, qui a le fichier, ne produit pas ce rendu ; je ne l'ai pas regardée, consigne.
- **Conséquence** : la garde reste (sans fond régional, pas de relief, vue 3D inclinée à plat avec message). Un worktree sans le fichier n'affiche plus une tour. Pour avoir le relief dans un worktree : `ln -s ~/Desktop/labuse-main/data/mnt5m data/mnt5m` (non commité, `data/*` ignoré).

### N° 30 — suite prod : un seul worker calcule (07/12)

Constat prod (DEPLOY-1207) : les 5 workers uvicorn chauffaient le même classement en même temps, 109-112 s chacun au lieu de 46 s, avec une charge de 17 sur 6 cœurs au démarrage et vers 00:00.

1. **Un seul calcul par machine** (`src/labuse/cache_partage.py`, branché dans `modules._successions_classement_partage`). Fonctionnement :
   - Verrou exclusif `flock` par clé de fraîcheur : le premier worker calcule, les autres attendent puis relisent son résultat, un fichier pickle écrit de façon atomique dans `.local/cache/partage/` (`LABUSE_CACHE_PARTAGE_DIR`). **Rien n'est écrit en base.**
   - Si le worker qui calcule meurt, le système libère le verrou et le suivant reprend.
   - L'attente est bornée à 240 s : au-delà, ou si le disque est indisponible, le worker calcule lui-même.
   - Un verrou consultatif Postgres a été écarté : il aurait tenu une session ouverte, et le résultat devait de toute façon être partagé hors base.
2. **Délai maximal côté front** : 90 s (`SUCCESSIONS_TIMEOUT_MS`). Une fois dépassé, l'écran affiche « Le classement est en cours de calcul côté serveur (environ une minute après une mise à jour ou un redémarrage). Réessayez dans un instant. » avec un bouton Réessayer. Pas de relance automatique sur ce cas.
3. **Preuves** :
   - `tests/test_cache_partage.py`, sans base, joué dans le hook : 5 processus réels lancés ensemble font 1 seul calcul et rendent 5 résultats identiques ; la mort du worker qui calcule (`os._exit`) est suivie d'une reprise en moins de 5 s.
   - `Successions.test.tsx` : délai dépassé, message, puis Réessayer.
   - Parité : les 6 requêtes de référence sont identiques dans deux processus. Le 1ᵉʳ calcule (36 s), le 2ᵉ relit le fichier (0,7 s, 0 calcul).
4. **Mesure locale, 5 workers uvicorn** (`--workers 5`, réchauffage actif, base en lecture seule) :

| | Successions chaud | Calculs | Charge 1 min |
|---|---|---|---|
| Avant (partage rendu indisponible, ancien comportement) | 99,3-99,4 s × 5 | 5 | 26 |
| Après | 35,0-35,3 s × 5 | **1** (4 « relu du calcul partagé ») | 11 |

Après chauffe, l'île répond en HTTP en 0,05-0,16 s sur six appels répartis entre les workers. La charge mesurée inclut d'autres sessions actives sur le Mac.
