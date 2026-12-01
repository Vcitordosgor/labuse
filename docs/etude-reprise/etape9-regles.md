# ETUDE-REPRISE-4 — étape 9 : écarts du collectif, causes mesurées et règles générales

Méthode (celle de l'étape 5, devenue la règle) : le plan de l'architecte est extrait des vecteurs du PDF (logements
par couleur, contour de parcelle), calé sur le cadastre (recouvrement 0,98 à 1,00 pour Saint-André et HB 208), puis
superposé au plan LABUSE ; les écarts sont mesurés (emprise, profondeur, largeur des logements, distances aux
limites), puis chaque cause est isolée par un essai de sensibilité. Les chiffres des architectes restent hors dépôt.

## Causes mesurées

| Terrain | Cause principale mesurée | Règle générale |
|---|---|---|
| Saint-André AX 255-256, HB 208, AW 8 | Le logement CLOS de LABUSE était (habitable varangue comprise) ÷ 0,80 : un T2 de 56 m² devenait un module clos de 70 m². Chez les architectes, le logement clos ≈ sa surface intérieure, la varangue est ouverte (HB 208 : « SP unitaire » T2 47,15 m² pour 57,71 m² habitables varangue comprise). Saint-André : 103 m² d'emprise par logement contre 54. | (1) La varangue (mêmes défauts que l'écran : 6 / 9 / 12 / 14 m², modifiables) sort du plancher clos et du coefficient murs/cloisons : module = (surface − varangue) ÷ coef + varangue ; SDP sans varangue (comme la coursive, R111-22). (2) Coefficient du module = 1 / 1,15 = 0,87, la valeur du Bilan (`hypotheses_ile.coef_plancher_habitable`, murs, gaines ET circulations) : un fait, une valeur ; les circulations de l'Étude restent dessinées en plus. |
| BV 220 (résidence étudiante) | La ligne du règlement « Foyers et résidences (… pour étudiants …) : 1 place par tranche de 3 logements » (Saint-Paul, art. 12.2, p. 31) n'était pas lue : la règle générale (2 / logement, plafond L151-35 à 0,5) s'appliquait. Le sous-sol (un seul niveau) plafonnait à 39 studios. | Ligne citée mot pour mot pour toutes les zones de Saint-Paul dont le chapitre la porte (U1 p. 31, U2 p. 81, U3 p. 121, Usdu p. 140, U4 p. 182, U5 p. 228, U6 p. 288), destinations étudiante et senior ; arrondi à l'entier inférieur (p. 32). |
| Étang-Salé (maximum, régression mesurée) | Un plan qui manquait d'une place était jeté ; le pas de grille (paliers de 4 logements sur une barre R+3) faisait retomber à 32. | Quand le stationnement DESSINÉ ne sert pas tous les logements, on retire des logements aux étages (combles d'abord), du type le plus en surplus par rapport à la répartition demandée, jamais au rez-de-chaussée ; le nombre retiré est dit au client. |
| Saint-André (mode programme) | Le programme ne tient pas (31 des 48) alors que le maximum en porte 33 avec une autre répartition ; rien ne le disait. | Phrase unique (écran + PDF) : « Votre programme tient (N). Ce terrain peut en porter davantage : jusqu'à K… » ou « M des N logements demandés tiennent tels que demandés ; le terrain en porte jusqu'à K avec une autre répartition (…) ». |

## Ce qui reste (causes mesurées, non corrigées)

- **Distribution sans coursive** (Saint-André : cages d'escalier desservant 2 à 4 logements par palier, logements de
  8 m de profondeur) : LABUSE dessine toujours une coursive de 1,40 m.
- **Studios desservis par une seule cage** (BV 220 : une cage pour 18 studios le long des coursives) : la convention
  « 6 logements par noyau » ajoute deux noyaux par niveau.
- **Logement de bout de barre plus profond** (AW 8 : T4 de 10,35 × 12,5 m en tête de barre).
