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
| 24 | corrigé | **Cause** : les tuiles de relief de la carte (`gabarit/relief_carte.tuile`) posent la fenêtre fine (LiDAR 0,5 m, ≈ 120 m autour de la parcelle) sur le fond régional 5 m (`data/mnt5m/reunion.tif`). Partout où aucune source ne couvre, elles mettent **0 m**. Le fond régional est absent : la tuile z17 de CP0637 a 82 % de pixels à 0 m et 18 % à ≈ 484 m. La parcelle devenait donc une tour de 484 m aux parois de texture étirée, comme sur la capture de Vic p. 15. **Correction** : sans fond régional, ni la route `/relief/{idu}` ni les tuiles ne servent de relief. La vue 3D reste inclinée (45°) sur un sol plat, avec « Relief indisponible pour cette vue. ». Si le fichier 5 m est posé, le relief revient tel quel. Test `tests/test_pdf_retouches_relief.py`. Capture `n24-*`. ⚠ La prod n'a pas été regardée (consigne). Si elle a le fichier 5 m, elle n'avait pas ce défaut. Pour retrouver le relief sur le Mac, il faut ce fichier. |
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
