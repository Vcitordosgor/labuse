"""Lecture du calcul déjà servi à l'écran et au PDF, sans inférence supplémentaire."""


def montant(n):
    return f"{n:,.0f}".replace(",", " ")


def expliquer(rapport: dict) -> list[str]:
    e = rapport["estimation"]
    total, surface, median = (e.get(cle) for cle in ("valeur_eur", "surface_utilisee_m2", "eur_m2"))
    if not (total and surface and median):
        return []

    if e.get("modele_version") == "maison-quartier-2025-v1":
        return [
            f"Le modèle LABUSE estime cette maison à {montant(total)} €. Il utilise la localisation, "
            "les surfaces de la maison et du terrain, la date, le relief et les emprises cadastrales des bâtiments.",
            f"Il est entraîné sur {montant(e['modele_apprentissage'])} ventes historiques jusqu’à fin 2025. "
            f"{e['n_comparables']} ventes voisines servent à sa correction de quartier. "
            "Les ventes écartées sont retirées de l’apprentissage et de cette correction.",
            f"Sur les 684 maisons de validation, l’erreur médiane était de {e['ecart_median_pct']:.2f} %. "
            "Les fourchettes sont issues des erreurs de ce test. Leur couverture après exclusion reste à vérifier.",
            "Le relief et les emprises cadastrales proviennent des archives utilisées pour le modèle. "
            "L’état intérieur et la vue restent à confirmer."
        ]

    n = e["n_comparables"]
    lieu = f"dans un rayon de {montant(e['radius_m'])} m" if e.get("radius_m") else "dans la commune"
    annees = e.get("periode") or []
    periode = ""
    if annees:
        periode = f" en {annees[0]}" if annees[0] == annees[-1] else f" entre {annees[0]} et {annees[-1]}"
    methode = "médiane pondérée par ressemblance" if e["methode_prix"] == "semblable" else "médiane"
    lignes = [
        f"LABUSE retient {montant(n)} ventes signées {lieu}{periode}. "
        f"Leur {methode} est de {montant(median)} €/m². "
        f"Appliquée aux {montant(surface)} m² du bien, elle donne environ {montant(total)} €."
    ]
    if rapport["type_bien"] == "terrain":
        bas, haut = e.get("eur_m2_bas"), e.get("eur_m2_haut")
        if bas is not None and haut is not None:
            lignes.append(
                f"La moitié centrale des prix au m² retenus se situe entre {montant(bas)} et "
                f"{montant(haut)} €/m². Les deux bornes affichées appliquent ces tarifs "
                "à votre surface. Elles décrivent la dispersion des ventes du secteur. "
                "La probabilité que votre terrain se vende dans cet intervalle reste inconnue."
            )
        gamme = e.get("surface_gamme") or {}
        if gamme.get("min_m2") and gamme.get("max_m2") and gamme["min_m2"] < gamme["max_m2"]:
            lignes.append(
                f"Le secteur rassemble des terrains de {montant(gamme['min_m2'])} à "
                f"{montant(gamme['max_m2'])} m², pour {montant(surface)} m² ici."
            )
        miroir = rapport.get("miroir") or {}
        if miroir.get("prix_scenario") is not None:
            refs = len(miroir["references_scenario"])
            lignes.append(
                f"Le miroir sélectionne {refs} ventes de terrains à bâtir par surface, distance et date. "
                f"Leur prix médian au m² donne une autre indication de {montant(miroir['prix_scenario'])} € "
                "pour votre terrain."
            )
    elif e.get("precision_source") == "mesure" and e.get("ecart_median_pct") is not None:
        lignes.append(
            f"Sur les ventes de calibration de ce profil, l’écart médian au prix signé est de "
            f"{montant(e['ecart_median_pct'])} %. La moitié des estimations avait un écart inférieur "
            "ou égal à ce seuil. Les bandes en euros sont calculées à partir des erreurs historiques."
        )
    elif e.get("precision_source") == "bande":
        lignes.append(
            "Les bandes utilisent le barème de repli. La couverture de ce barème reste à mesurer pour ce profil."
        )
    top = (rapport.get("miroir") or {}).get("top") or []
    if top:
        vente = top[0]
        preuve = (
            f"La vente la plus ressemblante est celle de la parcelle {vente['idu']} "
            f"(acte {vente['mid']}). Le prix signé est de {montant(vente['prix'])} € "
            f"pour {montant(vente['surface'])} m²."
        )
        if rapport["type_bien"] == "terrain":
            pente = next((c for c in vente["criteres"] if c["cle"] == "pente"), None)
            if pente and pente["sujet"] is not None and pente["vente"] is not None:
                deg_sujet = str(pente["sujet"]).replace(".", ",")
                deg_vente = str(pente["vente"]).replace(".", ",")
                preuve += f" Sa pente moyenne mesurée est de {deg_vente}°, contre {deg_sujet}° pour votre terrain."
        lignes.append(preuve)
    return lignes
