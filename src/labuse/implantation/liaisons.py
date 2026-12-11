"""Liaisons géométriques du parking retenu. Ne certifie ni giration ni sécurité incendie."""
from __future__ import annotations

import math

from shapely.geometry import LineString, Polygon
from shapely.ops import unary_union
from shapely.prepared import prep

from .geometrie import Objet


def _reseau(allees, depart, largeur):
    """Composantes d'allées joignables à pleine largeur, pas par un simple angle."""
    accessibles = []
    restant = list(allees)
    front = [depart]
    while front:
        g = front.pop().buffer(0.005, join_style=2)
        for i in reversed(range(len(restant))):
            a = restant[i]
            if not g.intersects(a):
                continue
            contact = g.intersection(a)
            if contact.area < largeur**2 and a.boundary.intersection(g).length < largeur - 0.01:
                continue
            accessibles.append(restant.pop(i))
            front.append(a)
    return accessibles


def _places_reliees(places, allees, largeur):
    if not allees:
        return 0
    utile = unary_union(allees).buffer(0.005, join_style=2)
    return sum(any(abs(bord.length - largeur) <= 0.02 and utile.covers(bord)
                   for bord in (LineString([a, b]) for a, b in zip(p.exterior.coords, list(p.exterior.coords)[1:])))
               for p in places)


def rampe_droite(scene, longueur, largeur, places, allees, largeur_place):
    """Balayer les entrées sur les bords de voie. Ne jamais découper le rectangle requis.
    La tête est sur la voie. Le pied doit toucher une allée sur toute sa largeur.
    """
    if not (longueur > 0 and largeur > 0 and allees and places):
        return None, 0
    obstacles = [o.geom_local for o in scene.objets if o.kind in {"batiment_emprise", "place", "acces", "allee"}]
    if scene.ppr_rouge_local is not None:
        obstacles.append(scene.ppr_rouge_local)
    libre = prep(scene.assiette_local.difference(unary_union(obstacles + places)).buffer(1e-5))
    reseau = unary_union(allees)
    arrivee = prep(reseau.buffer(0.005))
    x0, y0, x1, y1 = scene.assiette_local.bounds
    portee = math.hypot(x1-x0, y1-y0)
    best, total = None, 0
    for voie in sorted(scene.voie_local, key=lambda g: -g.length):
        for a, b in zip(voie.coords, list(voie.coords)[1:]):
            route = LineString([a, b])
            if route.length < largeur:
                continue
            nx, ny = (a[1] - b[1]) / route.length, (b[0] - a[0]) / route.length
            n = max(1, min(80, math.ceil((route.length - largeur) / 0.5)))
            for i in sorted(range(n + 1), key=lambda j: abs(j - n / 2)):
                d = (route.length - largeur) * i / n
                p, q = (route.interpolate(t).coords[0] for t in (d, d + largeur))
                for signe in (-1, 1):
                    milieu = ((p[0] + q[0])/2, (p[1] + q[1])/2)
                    axe = LineString([milieu, (milieu[0] + signe*nx*portee, milieu[1] + signe*ny*portee)])
                    if not arrivee.intersects(axe):
                        continue
                    intersection = reseau.intersection(axe)
                    if intersection.is_empty:
                        continue
                    distance = axe.interpolate(0).distance(intersection)
                    if distance + 1e-6 < longueur:
                        continue
                    r, s = [(x + signe * nx * distance, y + signe * ny * distance) for x, y in (p, q)]
                    pied = LineString([r, s])
                    if not arrivee.covers(pied):
                        continue
                    rampe = Polygon([p, q, s, r])
                    if not libre.covers(rampe):
                        continue
                    acces = [g for g in allees if g.buffer(0.005).covers(pied)]
                    if not acces:
                        continue
                    # La projection verticale de la rampe ne doit pas recouvrir l'allée.
                    if any(g.intersection(rampe).area > 0.01 for g in allees):
                        continue
                    desservies = _places_reliees(places, acces + _reseau(allees, acces[0], largeur), largeur_place)
                    if desservies > total:
                        best, total = rampe, desservies
                    if total == len(places):
                        return best, total
    return best, total


def liaison(scene, conv):
    """Diagnostic sur les géométries retenues. Une simple proximité ne prouve pas une liaison."""
    ss = scene.sous_sol or {}
    if not ss.get("places"):
        return None
    places = [o.geom_local for o in scene.of("place_ss") if o.niveau == -1]
    allees = [o.geom_local for o in scene.of("allee_ss") if o.niveau == -1]
    h = ss.get("rampe_profondeur_m")
    w = ss.get("rampe_largeur_m")
    pente = ss.get("rampe_pente_pct")
    if not (h and w and pente):
        return None
    longueur = 100 * h / pente
    rampe, n = rampe_droite(scene, longueur, w, places, allees, conv.place_largeur_m)
    if rampe is None:
        return {"reliees": None, "total": len(places), "longueur_m": round(longueur, 2),
                "motif": "Aucune rampe droite complète reliant la voie aux allées n’a été démontrée."}
    return {"reliees": n, "total": len(places), "longueur_m": round(rampe.area / w, 2),
            "rampe": Objet("rampe", rampe, niveau=-1),
            "motif": "Continuité géométrique au niveau −1. Paliers, giration et pente réelle restent à valider."}
