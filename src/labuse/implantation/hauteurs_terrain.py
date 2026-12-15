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


def relever(scene, fond, regles, conv=None):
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
        if (regles.insee == "97411" and regles.zone.upper() in {"UM","UH","UI","UD"}
                and getattr(conv, "toiture", None) == "pente" and hasattr(conv, "toiture_pente_m")):
            profil = toit_sur_mnt(g, fond)
            if profil is None:
                return {}
            resultat[ref]["_profil"] = profil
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
    if regles.insee == "97411" and regles.zone.upper() in ("UI", "UD"):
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
        origine = mesures.get("toit_origine_m", min(z["min_m"], base)) if nom == "sommet" else base
        aval = ceil((cote + hauteur - origine)*100 - 1e-7)/100
        valeurs.append(dict(point=nom, hauteur_bati_m=hauteur, hauteur_aval_m=aval, plafond_m=plafond, origine_m=origine,
                            article=getattr(regle, "article", None), page=getattr(regle, "page_pdf", None), conforme=aval <= plafond))
    return valeurs


def plafond_limite(bati, bord, fond, cache):
    """Minimum de Z(limite) + 2 L sur le bord, en retenant la maille touchée.

    Chaque morceau de 50 cm au plus reçoit la cote la plus basse des
    cellules qu'il touche et la distance minimale au bâti. Cette enveloppe
    couvre aussi une rupture entre deux sommets de la limite.
    """
    from shapely import distance
    import numpy as np

    cle = ("limite", bord.wkb)
    if cle not in cache:
        troncons, altitudes = [], []
        for a, b in zip(bord.coords, list(bord.coords)[1:]):
            segment = LineString([a, b])
            n = max(1, ceil(segment.length / .5))
            pts = [segment.interpolate(i/n, normalized=True) for i in range(n+1)]
            for p, q in zip(pts, pts[1:]):
                ligne = LineString([p, q])
                valeurs = fond.sous_emprise(ligne.buffer(1e-5))
                if not valeurs:
                    cache[cle] = None
                    return None
                troncons.append(ligne)
                altitudes.append(floor(min(valeurs)*100)/100)
        cache[cle] = (np.array(troncons, dtype=object), np.array(altitudes)) if troncons else None
    if cache[cle] is None:
        return None
    lignes, cotes = cache[cle]
    distances = distance(bati, lignes)
    valeurs = cotes + 2 * distances
    i = int(valeurs.argmin())
    return dict(plafond_altim_m=floor(float(valeurs[i])*100)/100, limite_altim_m=float(cotes[i]),
                distance_m=floor(float(distances[i])*100)/100)


def toit_sur_mnt(g, fond):
    """Deux pans symétriques. Fraction de montée maximale sur chaque maille du toit.

    Le faîtage suit l'axe long du rectangle enveloppant. Sur un pan, la
    hauteur est affine. L'extrême se trouve au plus près de la ligne de
    faîtage, y compris si celle-ci traverse l'intérieur de la maille.
    """
    import numpy as np
    import shapely
    from shapely.ops import transform
    from .geometrie import Frame

    with np.errstate(invalid="ignore"):
        repere = Frame.depuis(g)
    x0, y0, x1, y1 = repere.to_local(g).bounds
    demi = (y1-y0)/2
    if demi <= 0:
        return None
    y = (y0+y1)/2
    axe = repere.to_world(LineString([(x0-1, y), (x1+1, y)]))
    native = transform(fond.projection.transform, g) if fond.projection else g
    x0, y0, x1, y1 = native.bounds
    t = fond.transform
    c0, r0 = ~t * (x0, y1)
    c1, r1 = ~t * (x1, y0)
    if c0 < 0 or r0 < 0 or c1 > fond.valeurs.shape[1] or r1 > fond.valeurs.shape[0]:
        return None
    r, c = np.mgrid[floor(r0):ceil(r1), floor(c0):ceil(c1)]
    x, y = t * (c.ravel(), r.ravel())
    cellules = shapely.box(x, y+t.e, x+t.a, y)
    masque = shapely.intersects(cellules, native)
    if not masque.any():
        return None
    z = fond.valeurs[r.ravel()[masque], c.ravel()[masque]].astype(float)
    if not np.isfinite(z).all():
        return None
    morceaux = shapely.intersection(cellules[masque], native)
    if fond.projection:
        morceaux = shapely.transform(morceaux, lambda x,y: fond.projection.transform(x,y,direction="INVERSE"),
                                     interleaved=False)
    fractions = np.clip(1 - shapely.distance(morceaux, axe)/demi, 0, 1)
    return demi, fractions, z, axe


def toit_projet(scene, ref, face, limites, conv, regles, n):
    """Point réellement dimensionnant du toit, avec la hauteur utilisée pour les combles."""
    if regles.insee == "97411" and regles.zone.upper() == "UD":
        from .regles import Regle
        # Ud.10 : borne basse de la distance à la ligne opposée. Aucun bonus
        # de carrefour ou de largeur de voie sans alignement opposé matérialisé.
        terrain = scene.terrain_etude
        distances = [o.geom_world.distance(bord) for o in scene.of("batiment_emprise")
                     if o.ref == ref for bord in terrain.voie_edges]
        if not distances:
            return []
        hauteur = 10 + floor(100 * min(distances) + 1e-7) / 100
        citation = "L ≥ H depuis l’alignement opposé ou la ligne à 10 m. Borne retenue à 10 m."
        if terrain.voie_hypothese:
            citation += " Alignement à confirmer."
        r = Regle("prospect sur voie", hauteur, "m", True, "Ud.10", 44, citation)
        limites = [("sommet", conv.hauteur_sommet_m(n), hauteur, r)]
    profil = face.get("_profil")
    if profil is None:
        return limites
    demi, fractions, zs, axe = profil
    egout = conv.hauteur_egout_m(n)
    comble = any(o.ref == ref and o.comble for o in scene.objets)
    if comble and not regles.hauteur_faitage.valeur:
        return []
    montee = regles.hauteur_faitage.valeur - egout if comble else max(conv.toiture_pente_m, .30*demi)
    if comble and getattr(scene, "combles_mesures", False):
        from .controles import HAUTEUR_HABITABLE_M, PLANCHER_COMBLES_M
        from shapely.geometry import Point
        montee = scene.montees_combles.get(ref, montee)
        # Vérification indépendante en coordonnées projetées avec l’axe du contrôle sur MNT.
        objets = [o for o in scene.objets if o.ref == ref and o.comble]
        libre = min(montee * (1 - axe.distance(Point(x, y))/demi) - PLANCHER_COMBLES_M
                    for o in objets for x, y in o.geom_world.exterior.coords)
        # XVI p. 17. L'axe du toit est prolongé d'un mètre aux deux
        # extrémités par toit_sur_mnt. Aux pignons, croupes de pente 1:1.
        # Le contrôle sur MNT conserve le majorant à deux pans.
        (x0, y0), (x1, y1) = axe.coords
        if abs(y1-y0) > abs(x1-x0):
            face["croupes"] = True
            if montee*2 > axe.length-2+1e-6:
                return []
            for o in objets:
                for x,y in o.geom_world.exterior.coords:
                    d = axe.project(Point(x,y))
                    libre = min(libre,min(d,axe.length-d)-1-PLANCHER_COMBLES_M)
        if libre < HAUTEUR_HABITABLE_M:
            return []
        face["hauteur_utile_min_m"] = floor(libre*100)/100
        face["logements_combles"] = sum(o.kind == "module" for o in objets)
    if montee <= 0:
        return []
    hauteurs = egout + montee * fractions
    i = int((hauteurs - zs).argmax())
    face.update(toit_origine_m=float(zs[i]), toit_local_m=float(hauteurs[i]),
                faitage_m=round(egout+montee, 4), pente_toit_pct=round(100*montee/demi, 2),
                pente_toit_valide=.30*demi-1e-6 <= montee <= demi+1e-6)
    return [(nom, float(hauteurs[i]) if nom == "sommet" else h, plafond, r)
            for nom, h, plafond, r in limites]
