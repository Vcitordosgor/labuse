# Noter les signatures postérieures au gel du 12 décembre 2026

Deux contrôles partagent la fenêtre du 13 décembre 2026 au 12 décembre 2027 inclus.

* Le registre contient 6 041 prix effectivement calculés, avec la surface du dernier acte résidentiel admissible de l’archive. Chaque nouvelle vente simple de cette cohorte peut être comparée au montant gelé.
* Le contrôle à surface fournie couvre aussi les maisons sans revente connue. La fonction de prix, sa date de valeur, ses fourchettes, les fichiers de données et les versions logicielles ont été figés. Avant chaque notation, 107 cas témoins doivent produire exactement les mêmes montants. La surface réelle bâtie de l’acte sert d’approximation de la surface que l’utilisateur aurait fournie. Cela mesure la précision conditionnelle à cette information. La qualité d’un métrage effectué en visite reste à évaluer.

Le dossier de livraison conserve le registre, les résultats de calibration et les deux manifestes. Leurs empreintes de référence sont versionnées dans ce répertoire. Les fichiers de ventes restent locaux. Pour une notation, reprendre le venv du projet, le dossier du banc et l’extrait réunionnais de l’archive d’octobre 2024.

```sh
export PYTHONPATH=src
python scripts/estimation/calibration_maisons.py noter "$DOSSIER_BANC"
python scripts/estimation/controle_maisons_surface.py noter "$DOSSIER_BANC" --archive "$ARCHIVE_974"
```

Publier le nombre de signatures disponibles, les ventes simples, les ventes chiffrées, les abstentions, le biais et les taux de couverture des bandes. Vérifier la période effectivement livrée par DVF avant de conclure sur l’année. Les signatures du premier semestre 2026 ont déjà été étudiées. Les attributs physiques du rejeu proviennent du cadastre disponible au gel. La calibration du rejeu emploie les ventes de toute l’année 2025 et leur disponibilité avant chaque signature du S1 2026 n’est pas établie.
