"""Contrôle vertical du plan réellement dessiné, en coordonnées métriques.

Le terrain est un modèle discret. On ne déduit pas la hauteur aval de la
pente moyenne. Toutes les mailles touchées sont prises en compte, même
si le point bas est entre deux sommets de la façade.
"""
from math import ceil, floor

from shapely.geometry import LineString
from shapely.ops import unary_union

# Définitions relues dans les règlements utilisés par l'Étude.
# Les hauteurs numériques restent celles des articles de la zone.
_REFERENCES = {
    "97401": ({"UA", "UB", "UC", "UD"}, "travaux", "U 10.1 p. 12"),
    "97403": ({"UA", "UB", "UB1", "UB2", "UE"}, "bas", "U7.1 p. 21"),
    "97404": ({"UA"}, "deblai", "UA 2.5.1 et 2.5.2 p. 19-20"),
    "97405": ({"UC"}, "sections", "UC.10 et définition de la hauteur p. 10"),
    "97406": ({"UB"}, "initial", "Ub 10.1 p. 30"),
    "97409": ({"UC"}, "bas", "UC 10.1 p. 40"),
    "97411": ({"UD", "UI", "UH", "UJ", "UM"}, "initial", "Dispositions générales XV p. 16"),
    "97414": ({"UC"}, "initial", "UC 10.1 p. 49"),
    "97415": ({"U1F", "U3C", "AU3C"}, "travaux", "Art. 10.1 p. 23 ou 114, renvoi p. 158"),
    "97418": ({"UA", "UAB", "UAZ", "UB", "UC", "UC1", "UC2", "UD", "UD1"},
              "deblai", "U8.1 et U8.2 p. 21-22"),
    "97424": ({"UB"}, "initial", "Ub 10.1 et 10.2 p. 37 du PDF"),
}
_LIBELLES = {
    "travaux": "Terrain naturel au droit de la façade, déblais et remblais inclus",
    "bas": "Point bas naturel de l’emprise, contrôle sur toute la pente",
    "deblai": "Terrain naturel en remblai, terrain affouillé en déblai",
    "initial": "Terrain initial avant travaux au droit du bâtiment",
    "sections": "Terrain naturel au milieu de sections de 15 m au plus, avec contrôle aval conservateur",
}


def reference(regles):
    zones, mode, texte = _REFERENCES.get(regles.insee, ((), None, None))
    if regles.zone.upper() not in zones:
        return None
    return mode, texte


def sections(g, fond):
    """Milieu de chaque section, en plus de la vérification continue sur le MNT."""
    points = []
    for p in getattr(g, "geoms", [g]):
        for anneau in [p.exterior, *p.interiors]:
            coords = list(anneau.coords)
            for a, b in zip(coords, coords[1:]):
                face = LineString([a, b])
                n = ceil(face.length / 15)
                points.extend(face.interpolate((i + .5)/n, normalized=True) for i in range(n))
    return fond.lire(points)


def relever(scene, fond, regles):
    """Minima de façade, en incluant les murs de raccord et les cours intérieures."""
    definition = reference(regles)
    if not definition or fond is None:
        return {}
    mode, texte = definition
    resultat = {}
    objets = scene.of("batiment_emprise")
    for ref in {o.ref for o in objets}:
        g = unary_union([o.geom_world for o in objets if o.ref == ref])
        zs = fond.sous_emprise(g.boundary.buffer(1e-6))
        if not zs or None in zs:
            return {}
        milieu = sections(g, fond) if mode == "sections" else []
        if None in milieu or (mode == "sections" and not milieu):
            return {}
        resultat[ref] = dict(mode=mode, definition=_LIBELLES[mode], source=texte,
                             facade_min_m=floor(min(zs)*100)/100, cellules=len(zs),
                             sections=len(milieu), milieu_min_m=floor(min(milieu)*100)/100 if milieu else None)
    return resultat


def plafonds(regles, conv, niveaux):
    """Distinguer égout, sommet et acrotère. Aucune dérogation implicite."""
    terrasse = conv.toiture == "terrasse"
    egout, sommet = regles.hauteur_egout, regles.hauteur_faitage
    zone = regles.zone.upper()
    if terrasse and regles.insee in ("97418", "97404"):
        limites = {"UA": 16, "UAB": 19, "UAZ": 28, "UB": 13, "UC": 11,
                   "UC1": 11, "UC2": 11, "UD": 10, "UD1": 10}
        plafond = 13 if regles.insee == "97404" else limites.get(zone)
        return [("acrotère", conv.hauteur_sommet_m(niveaux), plafond, egout)] if plafond else []
    valeurs = []
    if egout.validee and egout.valeur is not None:
        valeurs.append(("acrotère" if terrasse else "égout", conv.hauteur_egout_m(niveaux), egout.valeur, egout))
    if sommet.validee and sommet.valeur is not None:
        valeurs.append(("sommet", conv.hauteur_sommet_m(niveaux), sommet.valeur, sommet))
    return valeurs


def complet(regles, conv, limites):
    """Un plafond de sommet seul est explicite en Ui. Ailleurs vérifier les deux."""
    if not limites or any(not getattr(r, "citation_complete", r.citation) for _, _, _, r in limites):
        return False
    if regles.insee == "97411" and regles.zone.upper() == "UI":
        return any(nom == "sommet" for nom, *_ in limites)
    if conv.toiture == "terrasse" and regles.insee in ("97418", "97404"):
        return limites[0][0] == "acrotère"
    return len(limites) == 2


def verifier(mesures, z, cote, limites):
    """Le point haut du toit est borné sur toute l'emprise. Pas de crédit lié au déblai."""
    base = mesures["facade_min_m"]
    if mesures["mode"] == "sections":
        base = min(base, mesures["milieu_min_m"])
    if mesures["mode"] == "bas":
        base = min(base, z["min_m"])
    if mesures["mode"] in ("travaux", "deblai"):
        base = min(base, cote)
    valeurs = []
    for nom, hauteur, plafond, regle in limites:
        origine = min(z["min_m"], base) if nom == "sommet" else base
        aval = ceil((cote + hauteur - origine)*100 - 1e-7)/100
        valeurs.append(dict(point=nom, hauteur_bati_m=hauteur, hauteur_aval_m=aval, plafond_m=plafond, origine_m=origine,
                            article=getattr(regle, "article", None), page=getattr(regle, "page_pdf", None), conforme=aval <= plafond))
    return valeurs
