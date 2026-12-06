# Témoins après EGOUL RP2023 (lot C, fiche 66) — 06/12/2026 ~23:40

`sources_fix4_temoins.py --comparer temoins-avant.json temoins-apres-egoul.json` :
**57 valeurs changent sur 46 710**, toutes dans le bloc `anc.*` (assainissement non collectif) :
millésime RP2022 → RP2023, taux recalculés (ex. IN0347 81 → 79 %, AO0753 7 → 6 %). Détail : `temoins-diff-egoul.txt`.

Ce n'est pas une régression : c'est la mise à jour demandée au lot C. Preuve que le Mac sert maintenant
**exactement** ce que la prod sert déjà : empreinte md5 de `anc_maille_taux` (maille, code, insee, taux,
logements, millésime ; 351 lignes) **identique Mac = prod** (`a73ce4010b4d93b9c34639eafcce81b9`, prod lue en READ ONLY).
Aucun autre bloc de fiche ne bouge (INEC annulé, DPE/IRIS/Arcep/ENAF : 0 valeur changée sur `temoins-apres.json`).
