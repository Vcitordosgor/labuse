# Témoins après lot B / F-10 / G5 (07/12/2026 ~03:00, lecture seule)

Comparaison `lot-c/temoins-apres-egoul.json` (06/12 23:30) → instantané du 07/12 : **3 valeurs sur 46 710**,
toutes sur 97408000AB0327 `pm_voisines.acquereurs[5]` (ANDY IMMOBILIER, mutation du **06/12/2023**) qui disparaît.

Cause : la fenêtre glissante de `fiche_blocs3.pm_voisines` (`date_mutation >= CURRENT_DATE - 36 mois`).
Le 07/12/2026, la borne passe au 07/12/2023 : la mutation du 06/12/2023 sort. **Effet calendrier**, ni code
ni donnée de la branche (le catalogue `data_sources` n'est pas lu par ce bloc). 0 valeur due au lot B.
