"""Entrée oblique sur rue, rampe droite le long du bâti, retour vers une allée double.

La pente commence après le seuil oblique. En bas, une traverse de la largeur
d'allée rejoint la file dans les deux sens. Aucun arc de giration n'est présumé.
"""
import math

from shapely import set_precision
from shapely.geometry import Polygon, LineString, box
from shapely.ops import unary_union
from shapely.prepared import prep

from .geometrie import Frame, _footprint_sous_sol


def _travees(fond, rampe, x, y, axe, conv, cible, profondeur_palier=None):
    a = conv.allee_largeur_m
    pw, pl = conv.place_largeur_m, conv.place_longueur_m
    g, d = axe-a/2, axe+a/2
    palier = box(min(g, x-a/2), y, max(d, x+a/2), y+(profondeur_palier or a))
    if not fond.covers(palier):
        return None
    libre = prep(fond.context.difference(rampe.buffer(-1e-6)))
    allees, places = [palier], []
    for sens in (1, -1):
        # Sur l'extrémité de l'allée, la bande de retournement peut elle aussi
        # desservir le côté extérieur. La traverse reste intégralement libre.
        bord = y
        while len(places) < cible:
            bas, haut = sorted((bord, bord+sens*pw))
            trav = box(g, bas, d, haut)
            if not libre.covers(trav):
                break
            allees.append(trav)
            for x0 in (g-pl, d):
                place = box(x0, bas, x0+pl, haut)
                if (len(places) < cible and libre.covers(place)
                        and place.intersection(palier).area < 1e-6):
                    places.append(place)
            bord += sens*pw
    return allees, places


def _facades(scene):
    """Prendre le bord cadastral exact. Le trait de voie a été simplifié de quelques cm."""
    if not scene.voie_local:
        return []
    proche = unary_union(scene.voie_local).buffer(0.05, cap_style=2)
    bord = list(scene.assiette_local.exterior.coords)
    segments = []
    for p, q in zip(bord, bord[1:]):
        ligne = LineString([p, q]).intersection(proche)
        for g in getattr(ligne, "geoms", [ligne]):
            if g.geom_type == "LineString" and not g.is_empty:
                segments.append(g)
    if len(segments) < 2:
        return segments
    # Une subdivision cadastrale colinéaire ne coupe pas la largeur disponible.
    # Ne franchir aucun intervalle et garder chaque changement de direction.
    from shapely.ops import linemerge
    lignes = linemerge(segments)
    return [g.simplify(1e-8) for g in getattr(lignes, "geoms", [lignes])]


def _entrees(scene, conv, longueur):
    w, a = conv.rampe_largeur_m, conv.allee_largeur_m
    pl, pw = conv.place_longueur_m, conv.place_largeur_m
    if min(w, a, pl, pw, longueur) <= 0 or w > a:
        return None
    obstacles = [o.geom_local for o in scene.objets
                 if o.kind in {"batiment_emprise", "place", "acces", "allee"}]
    if scene.ppr_rouge_local is not None:
        obstacles.append(scene.ppr_rouge_local)
    if getattr(scene, "interdit_ss", None) is not None:
        obstacles.append(scene.interdit_ss)
    libre = scene.assiette_local.difference(unary_union(obstacles))
    zone = _footprint_sous_sol(scene).intersection(scene.assiette_local)
    if zone.is_empty:
        return None
    facades = _facades(scene)
    for angle in (0, 90, 180, 270):
        cadre = Frame(0, 0, angle)
        sol = prep(cadre.to_local(libre).buffer(1e-6))
        fond = prep(cadre.to_local(zone).buffer(1e-6))
        xmin, _, xmax, ymax = fond.context.bounds
        for voie in facades:
            bord = list(cadre.to_local(voie).coords)
            for (u, v), (r, s) in zip(bord, bord[1:]):
                largeur = abs(r-u)
                if largeur < w or abs(s-v) > largeur:
                    continue
                pas = max(1, min(80, math.ceil((largeur-w)/0.6)))
                for i in range(pas+1):
                    x = min(u, r)+w/2 + i*(largeur-w)/pas
                    p, q = [(t, v+(s-v)*(t-u)/(r-u)) for t in (x-w/2, x+w/2)]
                    y = max(p[1], q[1])+longueur
                    if y+a > ymax:
                        continue
                    rampe = Polygon([p, q, (q[0], y), (p[0], y)])
                    if not sol.covers(rampe):
                        continue
                    yield cadre, sol, fond, x, p, q


def laterale(scene, conv, longueur, cible, session=None, plancher=None, *, raccord_m=0.0, prolongement_m=0.0, profondeur_palier=None):
    """Plan de repli distinct si le nombre demandé n'est pas atteint."""
    from .plateformes import _lire

    a, pl = conv.allee_largeur_m, conv.place_longueur_m
    meilleur, record = None, 0
    entrees = list(_entrees(scene, conv, longueur))
    if not entrees or cible <= 0:
        return None
    mesures = []
    if session is not None and plancher is not None:
        mesures = _lire(session, [scene.frame.to_world(cadre.to_world(LineString([p, q]).centroid))
                                  for cadre, _, _, _, p, q in entrees])
    for i, (cadre, sol, fond, x, p, q) in enumerate(entrees):
        xmin, _, xmax, ymax = fond.context.bounds
        z = mesures[i] if len(mesures) == len(entrees) else None
        if plancher is not None and z is None and session is not None:
            continue
        if z is not None and z <= plancher:
            continue  # une remontée ou une entrée de plain-pied exige un autre tracé
        pente = scene.sous_sol["rampe_pente_pct"] if z is not None else None
        utile = max(longueur, 100*(round(z, 2)-plancher)/pente + raccord_m, 2*raccord_m) if pente else longueur
        # Après le biais de la rue, réserver un seuil horizontal de deux mètres
        # (hypothèse de dessin, pas un minimum réglementaire) avant la descente.
        y = max(p[1], q[1])+2+utile+prolongement_m
        if y+a > ymax:
            continue
        rampe = Polygon([p, q, (q[0], y), (p[0], y)])
        if not sol.covers(rampe):
            continue
        axes = [xmin+a/2+pl+j for j in range(max(0, math.ceil(xmax-xmin-a-2*pl)))]
        axes.extend([x, (xmin+xmax)/2, xmax-a/2-pl])
        for axe in sorted(axes, key=lambda t: abs(x-t)):
            resultat = _travees(fond, rampe, x, y, axe, conv, cible, profondeur_palier)
            if not resultat or len(resultat[1]) <= record:
                continue
            allees, places = resultat
            allee = unary_union([set_precision(g, 1e-6) for g in allees])
            emprise = unary_union([allee, *(set_precision(g, 1e-6) for g in places)])
            if not isinstance(allee, Polygon) or not isinstance(emprise, Polygon):
                continue
            pied = LineString([(q[0], y), (p[0], y)])
            if not allee.buffer(1e-5).covers(pied):
                continue
            record = len(places)
            meilleur = (cadre.to_world(rampe), cadre.to_world(emprise),
                        cadre.to_world(allee), [cadre.to_world(g) for g in places])
            if record == cible:
                return meilleur
    return meilleur
