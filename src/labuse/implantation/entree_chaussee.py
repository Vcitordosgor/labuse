"""Enveloppe d'un virage direct depuis la chaussée modélisée jusqu'au haut de la rampe."""
from math import atan2, cos, dist, hypot, pi, sin, tau

from shapely import get_coordinates, multipoints
from shapely.geometry import LineString, Polygon, box, mapping
from shapely.ops import unary_union
from shapely.prepared import prep

from labuse.geo import to_4326
from labuse.implantation.manoeuvres import (
    ARRIERE, AVANT, EMPATTEMENT, LARGEUR, RAYON, _coins, _points_du_trajet, _tangentes,
)


def _origine(ligne, distance, sens, largeur):
    point = ligne.interpolate(distance)
    avant = ligne.interpolate(max(0, distance - .5))
    apres = ligne.interpolate(min(ligne.length, distance + .5))
    if avant.distance(apres) < .75:
        return None
    cap = atan2(sens * (apres.y - avant.y), sens * (apres.x - avant.x))
    return point.x + largeur * sin(cap) / 4, point.y - largeur * cos(cap) / 4, cap


def _balayage(poses):
    morceaux = []
    for p, q in zip(poses, poses[1:]):
        angle = abs((q[2] - p[2] + pi) % tau - pi)
        bande = multipoints(_coins(*p) + _coins(*q)).convex_hull
        if angle > 1e-8:
            rayon_exterieur = RAYON + hypot(EMPATTEMENT + AVANT, LARGEUR / 2)
            bande = bande.buffer(rayon_exterieur * (1 - cos(angle / 2)), join_style=2)
        morceaux.append(bande)
    return unary_union(morceaux)


def _dessin(chaussee, assiette, rampe, trajet, balayage, hors):
    xmin, ymin, xmax, ymax = balayage.bounds
    fenetre = box(xmin - 3, ymin - 3, xmax + 3, ymax + 3)
    xmin, ymin, xmax, ymax = fenetre.bounds
    largeur, hauteur = xmax - xmin, ymax - ymin
    def point(p):
        return f"{p[0] - xmin:.3f},{ymax - p[1]:.3f}"

    def surface(g, couleur, trait):
        parties = getattr(g, "geoms", (g,))
        chemins = []
        for polygone in parties:
            if polygone.geom_type == "Polygon" and not polygone.is_empty:
                chemins.extend("M" + " L".join(point(p) for p in ring.coords) + " Z"
                               for ring in [polygone.exterior, *polygone.interiors])
        return (f'<path d="{" ".join(chemins)}" fill="{couleur}" stroke="{trait}" '
                'stroke-width=".08" fill-rule="evenodd"/>') if chemins else ""

    axe = " ".join(point(xy) for xy in _points_du_trajet(trajet))
    return "".join([
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {largeur:.3f} {hauteur:.3f}" '
        'role="img" aria-label="Virage au seuil, nord en haut">',
        f'<rect width="{largeur:.3f}" height="{hauteur:.3f}" fill="#f3f4ef"/>',
        surface(assiette.intersection(fenetre), "#e8f1e7", "#517768"),
        surface(chaussee.intersection(fenetre), "#dadfe3", "#89969e"),
        surface(rampe.intersection(fenetre), "#cbdedb", "#456266"),
        surface(balayage, "#b2ccc8", "#526d71"),
        surface(hors, "#f2bc71", "#946331"),
        f'<polyline points="{axe}" fill="none" stroke="#194c92" stroke-width=".15"/></svg>',
    ])


def virage_au_seuil(ligne, axe, largeur, rampe, assiette, palier_haut):
    """La surface hors chaussée et rampe doit être levée. Aucun droit de passage n'est inféré."""
    if ligne.geom_type != "LineString" or not largeur or largeur <= 0 or assiette is None or not palier_haut:
        return None
    p, q, r, s = list(rampe.exterior.coords)[:4]
    seuil, pied = LineString([p, q]).centroid, LineString([r, s]).centroid
    if seuil.distance(pied) < .01:
        return None
    cap = atan2(pied.y - seuil.y, pied.x - seuil.x)
    u, v = cos(cap), sin(cap)
    biais = abs((q[0] - p[0]) * u + (q[1] - p[1]) * v) / 2
    # Finir de braquer avant que le nez du véhicule n'entre en pente.
    aligne = biais + palier_haut - (EMPATTEMENT + AVANT) - .02
    fin_arc = (seuil.x + aligne * u, seuil.y + aligne * v, cap)
    interieur = biais + ARRIERE + .01
    if interieur < aligne:
        return None
    fin = (seuil.x + interieur * u, seuil.y + interieur * v, cap)
    abscisse = ligne.project(axe)
    chaussee = ligne.buffer(largeur / 2, cap_style=2)
    couverte = prep(chaussee.buffer(1e-6))
    modelise = chaussee.union(rampe)
    resultats = []
    for sens in (1, -1):
        meilleur = None
        for recul in (6, 8, 10, 12, 16, 20, 24):
            d = abscisse - recul * sens
            if not 0 < d < ligne.length:
                continue
            depart = _origine(ligne, d, sens, largeur)
            if depart is None or not couverte.covers(Polygon(_coins(*depart))):
                continue
            for poses in _tangentes(depart, fin_arc):
                trajet = [*poses, fin]
                longueur = sum(dist(a[:2], b[:2]) for a, b in zip(trajet, trajet[1:]))
                if longueur > recul + seuil.distance(axe) + 15:
                    continue
                avant_descente = _balayage(poses)
                if max((x-seuil.x)*u + (y-seuil.y)*v for x, y in get_coordinates(avant_descente)) > biais + palier_haut:
                    continue
                enveloppe = avant_descente.union(_balayage(trajet[-2:]))
                hors = enveloppe.difference(modelise)
                chez = hors.intersection(assiette).area
                # Priorité aux essais qui empiètent le moins hors de la rampe dans
                # l'assiette. Une comparaison au cm² évite de classer du bruit numérique.
                rang = (round(chez, 4), round(hors.area, 4), longueur)
                if meilleur is None or rang < meilleur[0]:
                    meilleur = rang, trajet, enveloppe, hors, chez
        if meilleur is not None:
            _, trajet, enveloppe, hors, chez = meilleur
            origine = trajet[0]
            orient = atan2(origine[0] - seuil.x, origine[1] - seuil.y)
            direction = ("nord", "nord-est", "est", "sud-est", "sud", "sud-ouest", "ouest", "nord-ouest")[round(orient * 4 / pi) % 8]
            resultats.append(dict(depuis=direction, hors_m2=round(hors.area, 2),
                                  dans_assiette_hors_rampe_m2=round(chez, 2),
                                  trace=mapping(to_4326(LineString(_points_du_trajet(trajet)))),
                                  emprise_a_lever=mapping(to_4326(hors)) if not hors.is_empty else None,
                                  schema_svg=_dessin(chaussee, assiette, rampe, trajet, enveloppe, hors)))
    return {"sens_testes": 2, "essais": resultats}
