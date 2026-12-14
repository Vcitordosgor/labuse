"""Lecture documentaire. Le nom de la zone ne suffit jamais à choisir un secteur."""

PLU = "https://www.geoportail-urbanisme.gouv.fr/api/document/eee143f619882c020cfb0fbd52e178b7/files/97411_reglement_20260805.pdf#page=28"
AVAP = "https://habiter-la-reunion.re/wp-content/uploads/2014/06/Saint-Denis-Reunion-reglememt_AVAP_approuve_oct_2013.pdf#page=56"

# AVAP approuvée le 26 octobre 2013, art. 4 et 5, p. 61-63.
# Emprise ordinaire (%), égout, faîtage ou acrotère (m), étages droits au-dessus du RDC.
_SECTEURS = {
    "S1": (70, 9.5, 14, 2), "S2": (70, 9.5, 14, 2), "S3": (60, 9.5, 14, 2),
    "S4": (70, 12, 16, 3), "S5": (70, 6.5, 11, 1), "S6": (80, 16, 18, 5),
}


def lecture():
    lignes = []
    for secteur, (ces, he, h, etages) in _SECTEURS.items():
        voie = "alignement ou retrait de 4 à 5 m selon la hauteur"
        limites = "limite ou retrait de 4 à 5 m selon la hauteur"
        if secteur == "S2":
            limites = "continuité latérale sur les 8 premiers mètres, exception dès 20 m de façade sous conditions"
        if secteur == "S3":
            voie = "retrait de 4 à 5 m selon la hauteur"
        if secteur == "S5":
            voie, limites = "alignement ou retrait de 3 m", "limite ou retrait de 3 m"
        ligne = (f"{secteur} · Emprise {ces} %, R+{etages} hors combles ou attique, "
                 f"égout {he:g} m, hauteur totale {h} m. Rue — {voie}. Séparations — {limites}.")
        if secteur == "S4":
            ligne += " Au Bas de la Rivière, vérifier aussi la cote du rempart."
        lignes.append(ligne.replace("9.5", "9,5").replace("6.5", "6,5"))
    return {
        "lignes": lignes, "plu": PLU, "avap": AVAP,
        "precisions": (
            "Repères de 2013 à confronter au plan patrimonial et à la version annexée. "
            "Un retrait reste requis sur au moins une limite. Les retraits de 4 m passent à 5 m au-delà "
            "de R+1 avec comble ou attique. Sous 200 m², majoration possible de 10 points sauf en S6. "
            "Hauteurs depuis la voie au point défavorable, sous réserve des bâtiments de référence. "
            "Pas de places en front de rue. En collectif, prévoir 5 m² d’espace libre commun pour "
            "100 m² de plancher. Uavap.12 dispense de places jusqu’à deux logements créés."),
    }


def secteur_declare(hypotheses):
    secteur = (hypotheses or {}).get("secteur_avap")
    if secteur is not None and (not isinstance(secteur, str) or secteur not in _SECTEURS):
        raise ValueError("Secteur AVAP inconnu. Choisissez un secteur de S1 à S6.")
    return secteur


def enveloppe(secteur, terrain):
    """Plafond ordinaire sur assiette nette, sans dérogation liée à la taille du fonds."""
    import math
    ces, egout, sommet, etages = _SECTEURS[secteur]
    fiche = lecture()
    fiche["lignes"] = [s for s in fiche["lignes"] if s.startswith(secteur + " ")]
    fiche.update(secteur=secteur, emprise_pct=ces, egout_m=egout, sommet_m=sommet, etages=etages)
    if terrain is not None and terrain.aire_nette_m2 > 0:
        aire = terrain.aire_nette_m2
        plafond = math.floor(aire * ces / 10) / 10
        fiche.update(assiette_m2=aire, emprise_m2=plafond)
        net = f"{aire:.1f}".replace(".", ",")
        maximum = f"{plafond:.1f}".replace(".", ",")
        fiche["lignes"].append(
            f"AVAP art. 4 · Sur {net} m² nets, plafond ordinaire de {maximum} m² "
            "avant retraits, sans majoration.")
    return fiche
