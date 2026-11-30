# CORRECTION-6 — Compte rendu (session autonome du 30/11/2026)

Branche `fix/corrections-2-6`. Commits : `d40c2d0bb` (LOT 0, 12 rouges sur le code d'avant),
`2bdce3a25` (LOT 1), puis mesure. Base `labuse` en lecture seule ; q_v20 inchangé.
Sous-lots traités dans l'ordre conseillé tant que le temps le permettait ; le reste est listé plus bas.

## Fait (test vert, chiffre mesuré)

| Sous-lot | Témoin | Avant | Après | Mesure |
|---|---|---|---|---|
| 6.G G2 | 97407000AS0029 (Le Port) | « 0 contrainte » | contrainte « 100 % logements libres et intermédiaires » | **7 913 parcelles** de l'île gagnent cette contrainte (prescription 37 à programme chiffré) |
| 6.G G3 | 97414000EL0444 (Saint-Louis) | « FIX-13 LOT 2 (pièce OUVERTE) … » | citation propre `plu_statut.source_citation` (même champ que la Vérif procédure) | — |
| 6.G G5 | idem | « 1 contrainte relevée », 2 cartes | compteur = cartes affichées (`n_contraintes`, front) | — |
| 6.E E3 | CK0451 + BD0329 | capacité, surface, 2,8 M€ | **422** `parcelles_non_reliees`, les deux parcelles nommées, aucun chiffre | — |
| 6.B B1 | La Plaine / Saint-Benoît / Le Tampon | outil `>=` (65/176/279) contre fiche `>` (64/174/276) | une fonction `permis_classe.fenetre_permis_sql` : outil = fiche = chaîne du marché communal | **8 communes sur 24** voient le compteur de l'outil baisser d'1 à 3 permis (borne alignée sur celle qui nourrit le Bilan : aucun bilan ne bouge) |
| 6.C C1 | Cilaos et 4 autres exemptées | déficit SRU compté favorable (Cilaos 22,1 pts) | non compté (neutre) | 5 communes : Saint-Philippe 10,4 · Sainte-Rose 3,1 · Salazie 17,2 · Trois-Bassins 14,1 · Cilaos 22,1 sortent du critère ; **purge `comparateur_raw_cache` à autoriser** (cache en base, 5 lignes) |
| 6.H H1 | zone Saint-Louis EO0955, 1 km | annulé compté (137 relevé à l'audit) | compteur 36 mois = somme de la ventilation (test), annulés à part | — |
| 6.K K1 | frise / sélecteur de fond | « 2016-2020 »… | 2003, 2008, 2013, 2017, 2022 (1950-1965 inchangé, non vérifié) | libellés seulement |
| 6.L L2, L3 | 97413000DI0361 | pente « Sourcé » sous le seuil ; hypothèse muette | pente « Estimé » + confiance ; « Potentiel PVGIS calculé pour un toit incliné à 15° orienté plein nord … » | — |
| 6.A A5 | PLU, recherche | « lot GPU du … » | « approbation de la dernière évolution : … » | — |

Tests : `tests/test_correction6.py` 12 rouges → 12 verts. Tests existants : `test_assemblage` (vide au-delà
de la tolérance → 422 désormais), `TempsMillesimes`, `basemaps` alignés. Trois échecs existants
(`test_outil_permis_fix10::…usage_du_depot`, `test_registre::test_un_chiffre_une_definition`,
`test_circuit2_lot2::…a_jour_du_registre`) sont **antérieurs** à la session (rouges sur `ce2bc7ff4`).

## Non fait (temps) — à reprendre

6.A A1 (réserve « acte postérieur »), A2 (procédure Annuaire contre Vérif), A6 (sentinelle AUINDICEE) ;
6.B B2 (fenêtres 36 mois sur now() dans la fiche/PDF), B3 (149 permis hors publication), B4 (état du permis
au Dossier) ; 6.C C2 (date de prescription de révision) ; 6.D D1 (frise avant création de la société) ;
6.E E1 (emplacement réservé avant « exigu »), E2 (surface constructible > assiette) ; 6.F F1-F3 (Comparer :
un verdict, contraintes dédupliquées) ; 6.G G1 (prescription 02 face à l'aléa) ; 6.H H2 (« retenues » écran
contre PDF) ; 6.I I2-I4 (Gabarit) ; 6.J J1 (taux sectoriels à la fiche commune) ; 6.K K2 (couche du plan de
situation PDF) ; 6.L L1 (bâtiment du voisin), L4 (piscines en double), L5 (Courrier : bouton et champ).

## À autoriser (A-AUTORISER.md) / à décider (DECISIONS.md)

Écritures : `plu_couverture` (A3), `tsv` de `plu_reglement_extrait` (A4), état des PPR GASPAR (G4), 1 171 lignes
« taux non publié » (J2), purge `toiture_lidar` (L1), purge `comparateur_raw_cache` (C1), caches fiche/commune.
Décisions : I1 (recul H/2 à l'égout à Saint-Joseph U5 : la correction AUGMENTE la zone d'implantation),
J2 (1 171 parcelles code 99 : le Bilan lit ce taux).
