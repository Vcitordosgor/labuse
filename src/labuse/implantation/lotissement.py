"""ETUDE-V6 (Lot D) — LOTISSEMENT : division foncière d'UNE assiette en lots à bâtir, à la demande
(jamais le batch île). On réutilise l'assiette constructible du moteur (terrain.charger : zone U/AU,
PPR rouge retiré) ; on en retire l'EBC ; on pave en lots le long d'une voirie centrale ; on en tire un
TABLEAU DES LOTS (nombre, surfaces, accès), l'emprise de voirie, la pleine terre, le stationnement des
futures constructions et le régime procédural « à qualifier ». Les logements T1–T4 saisis sont des
hypothèses de constructions futures, JAMAIS un nombre de lots garanti.

Déterministe, sans IA. Pas une règle du PLU : le découpage est un ESTIMÉ (pavage le long d'une voirie),
borné dans le temps comme l'Étude. Aucune promesse de constructibilité d'un lot particulier.
"""
from __future__ import annotations

import math
from typing import Optional

from shapely.geometry import Polygon
from shapely.geometry.base import BaseGeometry

from shapely.geometry import LineString, Point
from shapely.ops import unary_union

from . import terrain as terrain_mod

LOT_CIBLE_M2 = 450.0        # taille de lot visée (Estimé — pas de superficie minimale au PLU, loi ALUR)
VOIRIE_LARGEUR_M = 5.0      # chaussée (hypothèse : aucune règle de voirie au PLU Ud ; trottoir à prévoir)
LOT_PROFONDEUR_MAX_M = 24.0 # au-delà, on plafonne la profondeur et on élargit la façade
LOT_PROFONDEUR_MIN_M = 12.0 # en deçà, un lot n'est pas bâtissable (profondeur insuffisante)
LOT_FACADE_MIN_M = 12.0     # façade minimale d'un lot sur voirie
GARDE_INTERIEUR = 0.55      # un lot n'est retenu que si ≥ 55 % de sa surface tombe dans l'assiette nette
TOURNE_FACTEUR = 2.2        # côté de l'aire de retournement (palette) = 2,2 × largeur de voirie
# ETUDE-PRO-1 (essai 1) — un lot n'est retenu que s'il garde une EMPRISE CONSTRUCTIBLE après les reculs du PLU
# (séparatif sur ses limites, voie le long de la desserte, reculs de l'opération) d'au moins cette surface, et
# d'un seul tenant. Estimé · convention (une maison de plain-pied d'environ 8 × 7,5 m), jamais une règle du PLU.
EMPRISE_MIN_LOT_M2 = 60.0


def _emprise_constructible(lot, voirie, zone_bati, recul_lat: float, recul_voie: float):
    """Partie du lot où une construction peut se poser : lot − recul séparatif sur son pourtour − recul de voie
    le long de la desserte créée, dans la zone d'implantation de l'opération (reculs sur ses limites, PPR)."""
    core = lot.buffer(-recul_lat, join_style=2) if recul_lat > 0 else lot
    if voirie is not None and not voirie.is_empty and recul_voie > 0:
        core = core.difference(voirie.buffer(recul_voie))
    if zone_bati is not None and not zone_bati.is_empty:
        core = core.intersection(zone_bati)
    if core.is_empty:
        return core
    return max(getattr(core, "geoms", [core]), key=lambda g: g.area)


def nombre_atteignant_cible(lots, cible_m2):
    """Évite de rejeter 449,99999997 m² pour une cible de 450 (erreur GEOS).

    Tolérance numérique de 1 mm², sans arrondir les vraies surfaces sous cible.
    """
    return sum(g.area + 1e-6 >= cible_m2 for g in lots)


def _frame(poly: BaseGeometry):
    """Repère local (origine, axe long u, axe court v, longueurs L, W) du rectangle orienté minimal."""
    mrr = poly.minimum_rotated_rectangle
    c = list(mrr.exterior.coords)[:4]
    e0 = (c[1][0] - c[0][0], c[1][1] - c[0][1])
    e1 = (c[2][0] - c[1][0], c[2][1] - c[1][1])
    l0, l1 = math.hypot(*e0), math.hypot(*e1)
    if l0 >= l1:
        return c[0], (e0[0] / l0, e0[1] / l0), (e1[0] / l1, e1[1] / l1), l0, l1
    return c[1], (e1[0] / l1, e1[1] / l1), (e0[0] / l0, e0[1] / l0), l1, l0


def _rect(origin, u, v, u0, u1, v0, v1) -> Polygon:
    pts = [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]
    return Polygon([(origin[0] + a * u[0] + b * v[0], origin[1] + a * u[1] + b * v[1]) for a, b in pts])


def _pt(origin, u, v, a, b) -> Point:
    return Point(origin[0] + a * u[0] + b * v[0], origin[1] + a * u[1] + b * v[1])


def _lots_u(origin, u, v, L, vc, w, depth, facade):
    """Lots de part et d'autre d'une voirie orientée selon u (à la cote v = vc)."""
    out = []
    for i in range(int(L // facade)):
        for side in (1, -1):
            v0 = vc + w / 2 if side > 0 else vc - w / 2 - depth
            out.append(_rect(origin, u, v, i * facade, (i + 1) * facade, v0, v0 + depth))
    return out


def _lots_v(origin, u, v, W, uc, w, depth, facade):
    """Lots de part et d'autre d'une voirie orientée selon v (à la cote u = uc)."""
    out = []
    for j in range(int(W // facade)):
        for side in (1, -1):
            u0 = uc + w / 2 if side > 0 else uc - w / 2 - depth
            out.append(_rect(origin, u, v, u0, u0 + depth, j * facade, (j + 1) * facade))
    return out


def _accepter(candidats, road, net):
    """Garde les lots dessinables : ≥ 55 % dans l'assiette, hors voirie, sans recouvrir un lot déjà retenu."""
    out = []
    for lot in candidats:
        inter = lot.intersection(net)
        if inter.is_empty or inter.area < GARDE_INTERIEUR * lot.area:
            continue
        if lot.intersection(road).area > 0.12 * lot.area:
            continue
        piece = inter if inter.geom_type == "Polygon" else max(inter.geoms, key=lambda g: g.area)
        if piece.area < 120.0:
            continue
        if any(piece.intersection(g).area > 0.20 * piece.area for g in out):
            continue
        out.append(piece)
    return out


def _bout(road_net, origin, u, v, proj_u: bool, sens: int) -> Optional[Point]:
    """Sommet extrême (dans l'assiette) d'un tronçon de voirie, selon l'axe u (proj_u) ou v, côté `sens`."""
    if road_net.is_empty:
        return None
    axe = u if proj_u else v
    geoms = road_net.geoms if road_net.geom_type == "MultiPolygon" else [road_net]
    pts = [c for g in geoms for c in g.exterior.coords]
    key = lambda c: sens * ((c[0] - origin[0]) * axe[0] + (c[1] - origin[1]) * axe[1])  # noqa: E731
    best = max(pts, key=key)
    return Point(best)


def _retournement(net, origin, u, v, L, W, w, config, u_spine, v_demi):
    """Aire de retournement (palette) au BOUT des voiries en impasse. Un réseau en croix débouche de
    part et d'autre (pas d'impasse) ; une voirie en I ou en T se termine en cul-de-sac → palette."""
    if config.startswith("croix"):
        return []
    cote = TOURNE_FACTEUR * w
    bouts = [_bout(u_spine.intersection(net), origin, u, v, True, +1)]   # bout du tronçon principal
    if config.startswith("T"):
        bouts.append(_bout(v_demi.intersection(net), origin, u, v, False, +1))   # bout de la branche
    heads = [p.buffer(cote / 2, cap_style=3).intersection(net) for p in bouts if p is not None]
    return [h for h in heads if not h.is_empty and h.area > 20.0]


def _dims(lot_cible):
    """Profondeur et façade VISÉES d'un lot (≈ lot_cible), indépendantes du nombre de voies — pour ne
    jamais sur-découper en micro-lots quand on ajoute des voies."""
    depth = min(LOT_PROFONDEUR_MAX_M, max(18.0, lot_cible / 18.0))
    facade = max(14.0, min(26.0, lot_cible / depth))
    return depth, facade


def _voie_laterale(origin, u, v, L, W, w, lot_cible, recul, axe_u: bool):
    """ETUDE-V6-6 (suite) — VOIE LATÉRALE le long d'une limite, lots d'UN SEUL côté. La profondeur des lots
    = largeur restante de l'assiette APRÈS la voirie et le recul (jamais plus que LOT_PROFONDEUR_MAX). Utile
    sur une parcelle ÉTROITE où un peigne (lots des deux côtés) ne tient pas. Renvoie (voirie, lots,
    profondeur_disponible) ; lots=[] si la profondeur disponible est inférieure au minimum bâtissable."""
    largeur = (W if axe_u else L)                       # dimension COURTE à partager : voirie + recul + lot
    depth_dispo = largeur - w - recul
    if depth_dispo < LOT_PROFONDEUR_MIN_M:
        return None, [], round(depth_dispo, 1)
    depth = min(LOT_PROFONDEUR_MAX_M, depth_dispo)
    facade = max(LOT_FACADE_MIN_M, min(26.0, lot_cible / depth))
    v0 = w + recul                                      # la voirie longe la limite (0..w), lot au-delà du recul
    if axe_u:
        road = _rect(origin, u, v, 0, L, 0, w)
        lots = [_rect(origin, u, v, i * facade, (i + 1) * facade, v0, v0 + depth) for i in range(int(L // facade))]
    else:
        road = _rect(origin, u, v, 0, w, 0, W)
        lots = [_rect(origin, u, v, v0, v0 + depth, j * facade, (j + 1) * facade) for j in range(int(W // facade))]
    return road, lots, round(depth_dispo, 1)


def _peigne(origin, u, v, L, W, w, lot_cible, n, axe_u: bool):
    """Réseau en PEIGNE : n voies parallèles couvrant toute la largeur, reliées par une épine centrale.
    Chaque voie dessert deux rangées de lots À PROFONDEUR FIXE (≈ lot_cible). Renvoie (voirie, lots)."""
    depth, facade = _dims(lot_cible)
    span = W if axe_u else L
    roads, lots = [], []
    for k in range(n):
        c = (k + 0.5) * span / n
        if axe_u:
            roads.append(_rect(origin, u, v, 0, L, c - w / 2, c + w / 2))
            lots += _lots_u(origin, u, v, L, c, w, depth, facade)
        else:
            roads.append(_rect(origin, u, v, c - w / 2, c + w / 2, 0, W))
            lots += _lots_v(origin, u, v, W, c, w, depth, facade)
    if axe_u:                                           # épine de liaison → réseau connexe
        roads.append(_rect(origin, u, v, (L - w) / 2, (L + w) / 2, 0, W))
    else:
        roads.append(_rect(origin, u, v, 0, L, (W - w) / 2, (W + w) / 2))
    return unary_union(roads), lots


def _pave_reseau(net: BaseGeometry, lot_cible: float, w: float, recul: float = 0.0):
    """Pave l'assiette : on essaie l'impasse simple, des réseaux en peigne (voies parallèles couvrant toute
    la largeur, + liaison, 1 à 3 voies, deux orientations) ET une VOIE LATÉRALE le long d'une limite (lots
    d'un seul côté — utile sur une parcelle étroite). On garde le tracé qui donne le PLUS de lots. Renvoie
    (lots, voirie, label, impasse, profondeur_laterale_dispo) ; la dernière valeur sert à EXPLIQUER un 0 lot."""
    origin, u, v, L, W = _frame(net)
    if L < 12 or W < w + 12:
        return [], None, "—", False, round(W - w - recul, 1)
    configs = {}
    depth, facade = _dims(lot_cible)
    configs["voirie en impasse"] = (_rect(origin, u, v, 0, L, (W - w) / 2, (W + w) / 2),
                                    _lots_u(origin, u, v, L, W / 2, w, depth, facade), True)
    # nombre de voies parallèles pour couvrir la largeur (bande utile ≈ 2·profondeur + voie) :
    bande = 2 * depth + w
    n_u = max(1, min(4, round(W / bande)))
    n_v = max(1, min(4, round(L / bande)))
    for n in {n_u, max(1, n_u - 1), n_u + 1}:
        road, lots = _peigne(origin, u, v, L, W, w, lot_cible, n, axe_u=True)
        configs[f"réseau en peigne ({n} voies)"] = (road, lots, False)
    for n in {n_v, max(1, n_v - 1)}:
        road, lots = _peigne(origin, u, v, L, W, w, lot_cible, n, axe_u=False)
        configs[f"réseau en peigne transversal ({n} voies)"] = (road, lots, False)
    # VOIE LATÉRALE le long d'une limite (lots d'un seul côté) — deux orientations.
    rl_u, ll_u, prof_u = _voie_laterale(origin, u, v, L, W, w, lot_cible, recul, axe_u=True)
    rl_v, ll_v, prof_v = _voie_laterale(origin, u, v, L, W, w, lot_cible, recul, axe_u=False)
    if rl_u is not None:
        configs["voie latérale (lots d'un seul côté)"] = (rl_u, ll_u, False)
    if rl_v is not None:
        configs["voie latérale transversale (lots d'un seul côté)"] = (rl_v, ll_v, False)
    # profondeur de la voie latérale NATURELLE (le long de la grande limite, lots dans la largeur restante) :
    # c'est « largeur − voirie − recul ». C'est elle qui explique un refus sur une parcelle étroite.
    prof_laterale = prof_u
    best = None
    for label, (road, cand, impasse) in configs.items():
        rn = road.intersection(net)
        if rn.is_empty:
            continue
        lots = _accepter(cand, rn, net)
        if best is None or len(lots) > len(best[1]):
            best = (label, lots, rn, impasse)
    if best is None:
        return [], None, "—", False, prof_laterale
    label, lots, rn, impasse = best
    heads = []
    if impasse:
        u_spine = _rect(origin, u, v, 0, L, (W - w) / 2, (W + w) / 2)
        heads = _retournement(net, origin, u, v, L, W, w, "I", u_spine, u_spine)
    voirie = unary_union([rn] + heads) if heads else rn
    # ETUDE-AUDIT-FIX-1 LOT 3 (défaut 3) — les lots sont DÉCOUPÉS hors de la voirie ET de l'aire de
    # retournement (différence géométrique), plus seulement filtrés par un seuil de chevauchement :
    # l'intersection lot/voirie devient NULLE par construction, et le bilan des surfaces se recalcule
    # sur ces lots découpés (plus de double comptabilisation de la desserte dans les lots vendables).
    decoupes = []
    for g in lots:
        d = g.difference(voirie)
        if d.is_empty:
            continue
        d = d if d.geom_type == "Polygon" else max(d.geoms, key=lambda x: x.area)
        if d.area >= 120.0:                      # même seuil « bâtissable » que _accepter
            decoupes.append(d)
    lots = decoupes
    config_label = label + (" + aire de retournement" if heads else "")
    return lots, voirie, config_label, bool(heads), prof_laterale


def _ebc(session, idus: list[str], assiette: BaseGeometry) -> tuple[Optional[BaseGeometry], float]:
    """EBC intersectant l'assiette (si la donnée existe). Donnée absente = non vérifié, pas « absent »."""
    from sqlalchemy import text
    from shapely import wkt as shp_wkt
    row = session.execute(text(
        "SELECT ST_AsText(ST_Union(geom_2975)) FROM spatial_layers WHERE kind = 'ebc' "
        "AND ST_Intersects(geom_2975, ST_GeomFromText(:g, 2975))"
    ), {"g": assiette.wkt}).scalar()
    if not row:
        return None, 0.0
    g = shp_wkt.loads(row).intersection(assiette)
    return (g, round(g.area, 1)) if not g.is_empty else (None, 0.0)


def _raccordements(session, idus: list[str]) -> list[dict]:
    """Distance au plus proche réseau lu des couches (électricité MT, assainissement). Sourcé, honnête."""
    from sqlalchemy import text
    out = []
    for kind, label in (("ligne_mt", "Électricité (ligne MT)"),
                        ("zonage_assainissement", "Assainissement (zonage collectif)")):
        d = session.execute(text(
            "SELECT min(round(ST_Distance(s.geom_2975, p.geom_2975))::int) FROM parcels p, spatial_layers s "
            "WHERE p.idu = ANY(:i) AND s.kind = :k AND s.geom_2975 IS NOT NULL"), {"i": idus, "k": kind}).scalar()
        out.append({"reseau": label, "distance_m": int(d) if d is not None else None,
                    "statut": "non vérifié" if d is None else ("adjacent" if d == 0 else "à raccorder")})
    return out


def _regles_division(insee, zone):
    """Valeurs utilisées par le pavage et ses contrôles, hors libellés de citation."""
    from .regles import charger
    r = charger(insee, zone)
    return (
        [(v.validee, v.valeur) for v in (r.recul_voie, r.recul_separatives, r.emprise_ces, r.pleine_terre)],
        r.recul_voie_par_largeur, r.voie_creation,
        r.stationnement.places_pour(pieces=4, sdp_m2=100, destination="individuel"),
        r.stationnement.validee, r.stationnement.visiteur_lotissement,
    )


def _lots_sur_axe(axe, route, net, largeur, profondeur, facade, cible):
    """Lots des deux côtés d'un axe de voie. ETUDE-PRO-1 (essai 1) — la façade de chaque lot S'ALLONGE le long de la
    voie (pas de 1 m, jusqu'à 2,5 façades types) tant que le lot n'atteint pas la taille visée : là où la limite
    rogne la profondeur, le lot s'élargit au lieu de rester sous la cible. Chaque côté est découpé séparément."""
    libre = net.difference(route)
    # ETUDE-PRO-1 (essai 1) — la façade sur la voie se mesure avec une tolérance de 10 cm : lot et chaussée
    # partagent un bord au flottant près, et l'intersection exacte de leurs contours valait souvent 0 m.
    bord_voie = route.boundary.buffer(0.10)
    lots = []
    L = axe.length
    for cote in (-1, 1):
        pos = 0.0
        while pos + facade * 0.5 <= L:
            fin = min(L, pos + facade)
            meilleur = None
            while True:
                seg = LineString([axe.interpolate(pos), axe.interpolate(fin)]) if fin - pos > 0.5 else None
                if seg is not None:
                    bande = seg.buffer(cote * (largeur / 2 + profondeur), single_sided=True)
                    morceau = libre.intersection(bande)
                    parts = [g for g in getattr(morceau, "geoms", [morceau]) if g.geom_type == "Polygon"]
                    g = max(parts, key=lambda x: x.area) if parts else None
                    if g is not None and g.boundary.intersection(bord_voie).length >= LOT_FACADE_MIN_M:
                        meilleur = g
                        if g.area + 1e-6 >= cible:
                            break
                if fin >= L or fin - pos >= 2.5 * facade:
                    break
                fin = min(L, fin + 1.0)
            if meilleur is not None and meilleur.area >= max(120, cible * GARDE_INTERIEUR):
                lots.append(meilleur)
                libre = libre.difference(meilleur)
                pos = fin
            else:
                pos += facade / 2
    return lots


def _voie_courbe(terrain, net, ebc, cible, largeur):
    """Tester des arcs quadratiques depuis une limite sur voie, avec une placette terminale."""
    disponible = terrain.assiette
    for obstacle in (terrain.ppr_rouge, ebc):
        if obstacle is not None:
            disponible = disponible.difference(obstacle)
    profondeur, facade = _dims(cible)
    xmin, ymin, xmax, ymax = net.bounds
    destinations = [Point(xmin + (xmax-xmin)*i/6, ymin + (ymax-ymin)*j/6)
                    for i in range(1, 6) for j in range(1, 6)]
    destinations = [p for p in destinations if net.contains(p)]
    meilleur, voie, axe_retenu = [], None, None
    for bord in sorted(terrain.voie_edges, key=lambda g: -g.length)[:4]:
        for fraction in (0.25, 0.5, 0.75):
            depart = bord.interpolate(fraction, normalized=True)
            if depart.distance(disponible) > 0.05:
                continue
            for fin in destinations:
                dx, dy = fin.x-depart.x, fin.y-depart.y
                if math.hypot(dx, dy) < 2*facade:
                    continue
                for courbure in (-0.3, 0.3):
                    points = []
                    for i in range(33):
                        t = i/32
                        fleche = 4*t*(1-t)*courbure
                        points.append((depart.x+t*dx-fleche*dy, depart.y+t*dy+fleche*dx))
                    axe = LineString(points)
                    chaussee = axe.buffer(largeur/2, cap_style=2)
                    # Seule la jonction à la voie existante peut déborder du contour.
                    if chaussee.difference(depart.buffer(largeur)).difference(disponible).area > 0.01:
                        continue
                    palette = fin.buffer(largeur*TOURNE_FACTEUR/2, cap_style=3)
                    if not disponible.covers(palette):
                        continue
                    # Prolonger la tangente jusqu’à la limite pour raccorder toute la chaussée.
                    vers_interieur = axe.interpolate(min(1.0, axe.length))
                    amont = (depart.x + largeur*(depart.x-vers_interieur.x),
                             depart.y + largeur*(depart.y-vers_interieur.y))
                    raccord = LineString([amont, points[1]]).buffer(largeur/2, cap_style=2)
                    route = chaussee.union(raccord).intersection(disponible).union(palette)
                    if route.geom_type != "Polygon" or route.intersection(bord).length < largeur - 0.05:
                        continue
                    lots = _lots_sur_axe(axe, route, net, largeur, profondeur, facade, cible)
                    if len(lots) > len(meilleur):
                        meilleur, voie, axe_retenu = lots, route, axe
    if axe_retenu is not None:
        # Chercher un second bras vers les parties encore éloignées de la première voie.
        initial = voie
        for position in (0.25, 0.5, 0.75, 1.0):
            depart = axe_retenu.interpolate(position, normalized=True)
            for fin in destinations:
                if fin.distance(initial) < facade:
                    continue
                dx, dy = fin.x-depart.x, fin.y-depart.y
                for courbure in (-0.2, 0.0, 0.2):
                    points = []
                    for i in range(25):
                        t = i / 24
                        fleche = 4*t*(1-t)*courbure
                        points.append((depart.x+t*dx-fleche*dy, depart.y+t*dy+fleche*dx))
                    bras = LineString(points)
                    ajout = bras.buffer(largeur/2).union(fin.buffer(largeur*TOURNE_FACTEUR/2, cap_style=3))
                    if not disponible.covers(ajout):
                        continue
                    reseau = initial.union(ajout)
                    lots = _lots_sur_axe(axe_retenu, reseau, net, largeur, profondeur, facade, cible)
                    restant = net.difference(unary_union(lots))
                    lots.extend(_lots_sur_axe(bras, reseau, restant, largeur, profondeur, facade, cible))
                    if len(lots) > len(meilleur):
                        meilleur, voie = lots, reseau
    return meilleur, voie


def _voie_boucle(terrain, net, cible, largeur):
    """ETUDE-PRO-1 (essai 1) — VOIE EN BOUCLE : la chaussée suit le contour du terrain divisible à UNE PROFONDEUR DE
    LOT de la limite (contour intérieur décalé de profondeur + demi-chaussée). Les lots se rangent entre la voie et
    la limite, et au cœur de la boucle quand il reste la place. La boucle est raccordée à la voie publique par le
    plus court tronçon qui reste dans le terrain. Recherche géométrique déterministe (Estimé), plusieurs
    profondeurs de lot essayées ; renvoie (lots, voirie) du tracé qui dessine le plus de lots, ou ([], None)."""
    if not terrain.voie_edges:
        return [], None
    acces = unary_union(terrain.voie_edges)
    profondeur0, facade = _dims(cible)
    meilleur, voie = [], None
    for k in (1.0, 0.85, 1.15):
        prof = max(LOT_PROFONDEUR_MIN_M, min(LOT_PROFONDEUR_MAX_M + 6.0, profondeur0 * k))
        fac = max(LOT_FACADE_MIN_M, cible / prof)
        coeur = net.buffer(-(prof + largeur / 2), join_style=2)
        coeur = coeur.buffer(-largeur, join_style=1).buffer(largeur, join_style=1)   # ouverture : ôte les isthmes
        if coeur.is_empty:
            continue
        coeur = max(getattr(coeur, "geoms", [coeur]), key=lambda g: g.area)
        if coeur.area < 50.0:
            continue
        anneau = LineString(coeur.exterior.simplify(1.0).coords)
        # raccord : du point de l'anneau le plus proche de la voie publique, droit vers elle.
        from shapely.ops import nearest_points
        pa, pv = nearest_points(anneau, acces)
        if pa.distance(pv) < 0.5:
            continue
        dx, dy = pv.x - pa.x, pv.y - pa.y
        n = math.hypot(dx, dy)
        bout = Point(pv.x + dx / n * largeur, pv.y + dy / n * largeur)   # déborde d'une chaussée sur la voie
        raccord = LineString([pa, bout]).buffer(largeur / 2, cap_style=2)
        route = anneau.buffer(largeur / 2, cap_style=2, join_style=2).union(raccord).intersection(net)
        if route.is_empty or route.geom_type != "Polygon":
            continue
        if route.intersection(acces.buffer(0.5)).is_empty:
            continue
        lots = _lots_sur_axe(anneau, route, net, largeur, prof, fac, cible)
        if len(lots) > len(meilleur):
            meilleur, voie = lots, route
    return meilleur, voie


def _squelette(net, degagement):
    """Axe médian approché du terrain : arêtes du diagramme de Voronoï des points du contour (pas de 2 m) qui
    restent à au moins `degagement` de la limite. Renvoie (sommets, voisins) d'un graphe non orienté."""
    import shapely
    from shapely.geometry import MultiPoint
    bords = [net.exterior] + list(net.interiors)
    pts = []
    for b in bords:
        n = max(8, int(b.length // 2.0))
        pts += [b.interpolate(i / n, normalized=True) for i in range(n)]
    vor = shapely.voronoi_polygons(MultiPoint(pts), only_edges=True)
    dedans = net.buffer(-degagement)
    if dedans.is_empty:
        return [], {}
    shapely.prepare(dedans)
    som, idx, vois = [], {}, {}

    def cle(c):
        k = (round(c[0], 2), round(c[1], 2))
        if k not in idx:
            idx[k] = len(som)
            som.append(k)
            vois[idx[k]] = []
        return idx[k]
    for e in getattr(vor, "geoms", [vor]):
        c = list(e.coords)
        if len(c) != 2 or not dedans.contains(e):
            continue
        a, b = cle(c[0]), cle(c[1])
        d = math.dist(c[0], c[1])
        vois[a].append((b, d))
        vois[b].append((a, d))
    return som, vois


def _plus_long_chemin(som, vois, depart):
    """Dijkstra depuis `depart` ; renvoie le chemin (liste d'indices) vers le sommet le plus éloigné."""
    import heapq
    dist, prev = {depart: 0.0}, {}
    tas = [(0.0, depart)]
    while tas:
        d, u = heapq.heappop(tas)
        if d > dist.get(u, 1e18):
            continue
        for v, w in vois.get(u, ()):
            if d + w < dist.get(v, 1e18):
                dist[v], prev[v] = d + w, u
                heapq.heappush(tas, (d + w, v))
    fin = max(dist, key=dist.get)
    chemin = [fin]
    while chemin[-1] != depart:
        chemin.append(prev[chemin[-1]])
    return chemin[::-1], dist


def _voie_mediane(terrain, net, cible, largeur):
    """ETUDE-PRO-1 (essai 1) — VOIE SUR L'AXE MÉDIAN du terrain divisible : depuis la voie publique, la chaussée suit
    le plus long chemin de l'axe médian (terrain en bande, coudé ou en U), avec une placette au bout ; puis une
    seconde branche vers la partie la plus éloignée encore non desservie. Lots des deux côtés, découpés à la limite.
    Recherche géométrique déterministe (Estimé) ; renvoie (lots, voirie) ou ([], None)."""
    if not terrain.voie_edges:
        return [], None
    from shapely.geometry import Polygon as _P
    acces = unary_union(terrain.voie_edges)
    profondeur, facade = _dims(cible)
    meilleur, voie = [], None
    for piece in sorted(getattr(net, "geoms", [net]), key=lambda g: -g.area)[:1]:
        if not isinstance(piece, _P):
            continue
        som, vois = _squelette(piece, LOT_PROFONDEUR_MIN_M * 0.75 + largeur / 2)
        if len(som) < 2:
            continue
        # plus grande composante connexe du squelette (le filtre de dégagement le fragmente aux étranglements)
        vus, comp = set(), []
        for i0 in range(len(som)):
            if i0 in vus:
                continue
            pile, c = [i0], []
            vus.add(i0)
            while pile:
                u = pile.pop()
                c.append(u)
                for v, _w in vois.get(u, ()):
                    if v not in vus:
                        vus.add(v)
                        pile.append(v)
            comp.append(c)
        grande = max(comp, key=lambda c: sum(w for u in c for _v, w in vois.get(u, ())))
        depart = min(grande, key=lambda i: Point(som[i]).distance(acces))
        chemin, dist = _plus_long_chemin(som, vois, depart)
        if len(chemin) < 2:
            continue
        axe = LineString([som[i] for i in chemin]).simplify(2.0)
        # raccord à la voie publique (prolongé d'une chaussée sur elle)
        from shapely.ops import nearest_points
        p0 = Point(axe.coords[0])
        _pa, pv = nearest_points(p0, acces)
        segs = [axe]
        if p0.distance(pv) > 0.3:
            dx, dy = pv.x - p0.x, pv.y - p0.y
            n = math.hypot(dx, dy)
            segs.insert(0, LineString([(pv.x + dx / n * largeur, pv.y + dy / n * largeur), p0.coords[0]]))
        palette = Point(axe.coords[-1]).buffer(largeur * TOURNE_FACTEUR / 2, cap_style=3)
        route = unary_union([g.buffer(largeur / 2, cap_style=2, join_style=1) for g in segs] + [palette])
        route = route.intersection(piece.union(acces.buffer(largeur)))
        if route.is_empty:
            continue
        route = max(getattr(route, "geoms", [route]), key=lambda g: g.area)
        if route.intersection(acces.buffer(0.5)).is_empty:
            continue
        lots = _lots_sur_axe(axe, route, piece, largeur, profondeur, facade, cible)
        if len(lots) > len(meilleur):
            meilleur, voie = lots, route
        # seconde branche : du chemin vers le sommet du squelette le plus éloigné de la première voie
        sur_axe = set(chemin)
        loin = max((i for i in range(len(som)) if i not in sur_axe),
                   key=lambda i: Point(som[i]).distance(route), default=None)
        if loin is None or Point(som[loin]).distance(route) < 2 * profondeur:
            continue
        ch2, _d = _plus_long_chemin(som, vois, loin)
        ch2 = ch2[::-1]   # de l'extrémité lointaine vers… on coupe au premier sommet sur le premier chemin
        _ch, _ = _plus_long_chemin(som, vois, loin)
        # chemin de `loin` jusqu'au premier chemin (Dijkstra multi-source simple)
        import heapq
        dist2, prev2 = {loin: 0.0}, {}
        tas, cible_atteinte = [(0.0, loin)], None
        while tas:
            d, u = heapq.heappop(tas)
            if u in sur_axe:
                cible_atteinte = u
                break
            if d > dist2.get(u, 1e18):
                continue
            for v, w in vois.get(u, ()):
                if d + w < dist2.get(v, 1e18):
                    dist2[v], prev2[v] = d + w, u
                    heapq.heappush(tas, (d + w, v))
        if cible_atteinte is None:
            continue
        br = [cible_atteinte]
        while br[-1] != loin:
            br.append(prev2[br[-1]])
        bras = LineString([som[i] for i in br]).simplify(2.0)
        if bras.length < 2 * facade:
            continue
        palette2 = Point(bras.coords[-1]).buffer(largeur * TOURNE_FACTEUR / 2, cap_style=3)
        reseau = unary_union([route, bras.buffer(largeur / 2, cap_style=2, join_style=1), palette2]).intersection(
            piece.union(acces.buffer(largeur)))
        if reseau.geom_type != "Polygon":
            continue
        lots2 = _lots_sur_axe(axe, reseau, piece, largeur, profondeur, facade, cible)
        reste = piece.difference(unary_union(lots2)) if lots2 else piece
        lots2 += _lots_sur_axe(bras, reseau, reste, largeur, profondeur, facade, cible)
        if len(lots2) > len(meilleur):
            meilleur, voie = lots2, reseau
    return meilleur, voie


def _perimetre_residentiel(session, idus):
    """Sélectionner sur toute l'assiette les portions relevant du même règlement résidentiel."""
    from sqlalchemy import text
    from shapely import wkt
    from labuse.faisabilite.au_ouverture import classify, OUVERTURE_CONDITIONNELLE
    from labuse.plu import destinations
    from .moteur import EtudeHorsPerimetre
    from .service import _logement_fonction_seulement

    insee = idus[0][:5]
    contour = session.execute(text(
        "SELECT ST_AsText(ST_Union(geom_2975)) FROM parcels WHERE idu = ANY(:i)"
    ), {"i": idus}).scalar()
    morceaux = {}
    for famille, zone, dessin in terrain_mod._intersections_plu(session, contour):
        if famille in ("U", "AU") and zone and dessin:
            geom = wkt.loads(dessin)
            if geom.area > 0:
                morceaux.setdefault((famille, zone), []).append(geom)
    groupes = {}
    mentions = []
    zones_doc = (destinations._doc(insee) or {}).get("zones", {})
    fiches = {k.casefold(): v for k, v in zones_doc.items()}
    for (famille, zone), parties in sorted(morceaux.items()):
        geom = unary_union(parties)
        ouverture = classify(insee, zone, geom.area) if famille == "AU" else None
        if famille == "AU" and (not ouverture or ouverture[0] != OUVERTURE_CONDITIONNELLE):
            mentions.append(f"{zone} : {ouverture[1] if ouverture else 'ouverture à vérifier'}")
            continue
        droit = destinations.verdict(insee, zone, "logement")
        if droit["statut_effectif"] not in ("autorise", "sous_condition") or _logement_fonction_seulement(insee, zone):
            mentions.append(f"{zone} : {droit['phrase']}")
            continue
        if droit.get("condition"):
            mentions.append(f"{zone} : {droit['condition']}")
        fiche = fiches.get(zone.casefold()) or {}
        reglement = (fiche.get("renvoi") or zone) if famille == "AU" else zone
        if reglement != zone and _regles_division(insee, reglement) != _regles_division(insee, zone):
            reglement = zone
        groupes.setdefault(reglement.casefold(), []).append((zone, geom))
        if ouverture:
            condition = (fiche.get("condition_generale") or {}).get("condition") or ouverture[1]
            mentions.append(f"{zone} : {condition}.")
    if not groupes:
        raise EtudeHorsPerimetre("zone_non_constructible", "Aucune portion retenue pour le logement. "
                                 + (" ".join(mentions) or "Zonage résidentiel à vérifier."))
    retenu = max(groupes.values(), key=lambda groupe: sum(g.area for _, g in groupe))
    for groupe in groupes.values():
        if groupe is not retenu:
            mentions.append("Règlement distinct à étudier séparément : " + ", ".join(z for z, _ in groupe) + ".")
    principale = max(retenu, key=lambda part: part[1].area)[0]
    return principale, [z for z, _ in retenu], unary_union([g for _, g in retenu]), mentions


def contour_operation(geojson, residentiel):
    """Polygone GeoJSON RFC 7946. Ne jamais fabriquer une limite à partir d'une aire."""
    from pyproj import Transformer
    from shapely.geometry import shape
    from shapely.ops import transform

    if not isinstance(geojson, dict) or geojson.get("type") != "Polygon" or geojson.get("crs"):
        raise ValueError("Importer un seul polygone GeoJSON en longitude et latitude WGS84.")
    try:
        anneaux = geojson["coordinates"]
        if not anneaux or sum(len(a) for a in anneaux) > 10000:
            raise ValueError
        for a in anneaux:
            if len(a) < 4 or a[0] != a[-1] or any(len(pt) != 2 or not all(
                isinstance(x, (int, float)) and math.isfinite(x) for x in pt) for pt in a):
                raise ValueError
        g = shape(geojson)
        if g.is_empty or not g.is_valid:
            raise ValueError
        op = transform(Transformer.from_crs(4326, 2975, always_xy=True).transform, g)
        if not op.is_valid or op.is_empty or not math.isfinite(op.area) or op.area <= 0:
            raise ValueError
    except (ValueError, KeyError, TypeError, IndexError, OverflowError) as exc:
        raise ValueError("Contour invalide. Vérifier les coordonnées, la fermeture et les intersections.") from exc
    if not residentiel.buffer(0.01).covers(op):
        raise ValueError("Le périmètre dépasse la zone résidentielle des parcelles choisies. Vérifier le tracé.")
    retenu = residentiel.intersection(op)
    if retenu.geom_type != "Polygon" or retenu.is_empty:
        raise ValueError("La division nécessite un périmètre résidentiel d’un seul tenant.")
    return retenu


def etudier_lotissement(session, idus: list[str], *, lot_cible_m2: float = LOT_CIBLE_M2,
                        voirie_largeur_m: float = VOIRIE_LARGEUR_M, perimetre_geojson=None) -> dict:
    """Plan de division d'UNE assiette. Renvoie tableau des lots, voirie, pleine terre, stationnement,
    EBC, raccordements, régime et GeoJSON (assiette/voirie/lots/PPR/EBC). ValueError si assiette vide."""
    from . import moteur as moteur_mod
    from .conventions import charger as charger_conv
    if session is None:
        from labuse.db import session_scope
        with session_scope() as db:
            return etudier_lotissement(db, idus, lot_cible_m2=lot_cible_m2, voirie_largeur_m=voirie_largeur_m,
                                       perimetre_geojson=perimetre_geojson)
    zone, zones, perimetre, mentions = _perimetre_residentiel(session, idus)
    disponible = perimetre.area
    if perimetre_geojson is not None:
        perimetre = contour_operation(perimetre_geojson, perimetre)
        mentions.append("Division limitée au contour importé. Raccordement à la voie publique à confirmer.")
    else:
        mentions.append("Division sur le périmètre résidentiel des parcelles. Aucun contour d’opération fourni.")
    terrain, regles, zone = moteur_mod._charger(session, idus, zone, charger_conv(), avec_pente=False,
                                               perimetre_projet=perimetre)
    assiette = terrain.assiette
    # ETUDE-PRO-1 (essai 1) — on DIVISE LE TERRAIN, pas la zone d'implantation des bâtiments. Les reculs des
    # articles 6 et 7 s'appliquent aux CONSTRUCTIONS posées dans chaque lot, jamais aux limites des lots : un lot
    # peut aller jusqu'à la limite de l'opération. Terrain divisible = assiette (portion résidentielle) − PPR rouge
    # − prescriptions du PLU (EBC, ER). La zone après reculs sert ensuite au CONTRÔLE « chaque lot garde une
    # emprise constructible » (`_emprise_constructible`), lot par lot, dessinée et chiffrée.
    net = assiette
    for _obst in (terrain.ppr_rouge, getattr(terrain, "prescriptions_geom", None)):
        if _obst is not None and not _obst.is_empty:
            net = net.difference(_obst)
    net = unary_union([g for g in getattr(net, "geoms", [net]) if g.geom_type == "Polygon" and g.area >= 120.0]) \
        if not net.is_empty else net
    # ETUDE-REPRISE-1 — prescriptions du PLU (EBC, ER) lues en base par le terrain (déjà retirées de la zone).
    ebc_geom = getattr(terrain, "prescriptions_geom", None)
    ebc_m2 = round(float(getattr(terrain, "prescriptions_retirees_m2", 0.0) or 0.0), 1)
    presc_chargees = not (terrain.contraintes or {}).get("prescriptions_non_chargees")
    if ebc_geom is None:   # repli : ancienne couche « ebc » si elle existait
        ebc_geom, ebc_m2 = _ebc(session, idus, assiette)
        if ebc_geom is not None:
            net = net.difference(ebc_geom)
    commune = terrain.commune
    contenance = terrain.contenance_totale_m2

    # ETUDE-V6-6 (item 1) — règles LUES du PLU de la commune ET de la zone de l'assiette (jamais Saint-Leu
    # Ud en dur). CES, pleine terre et stationnement par lot viennent de `regles` ; chacune porte sa source
    # (article) ou est marquée « non servie » (hypothèse assumée), jamais une valeur fabriquée silencieuse.
    ces_servie = regles.emprise_ces.validee and regles.emprise_ces.valeur
    ces_pct = regles.emprise_ces.valeur if ces_servie else 40.0
    pt_servie = regles.pleine_terre.validee and regles.pleine_terre.valeur
    pt_pct = regles.pleine_terre.valeur if pt_servie else 40.0
    pt_article = regles.pleine_terre.article if pt_servie else None
    # stationnement par LOT = barème « logement individuel » de la zone (une maison par lot).
    b = regles.stationnement
    _pl = b.places_pour(pieces=4, sdp_m2=100, destination="individuel")
    if _pl is None and b.mode == "par_logement":
        _pl = b.flat_places
    stat_servie = bool(b.validee and _pl is not None)
    places_par_lot = float(_pl) if stat_servie else 2.0
    stat_article = b.article if stat_servie else None
    stat_citation = b.citation if stat_servie else None

    # recul des lots sur la limite opposée (côté non desservi) — sépare le lot de la limite. Sert aussi au
    # calcul de la profondeur disponible pour une voie latérale (profondeur = largeur − voirie − recul).
    recul_lat = float(regles.recul_separatives.valeur or 0.0) if regles.recul_separatives.validee else 3.0

    # ETUDE-AUDIT-FIX-1 LOT 3 (défaut 8) — LARGEUR DE VOIRIE sous le minimum du PLU (voie à créer) de la
    # commune de l'assiette : on NE DÉCOUPE PAS, et on le DIT avec l'article. La valeur est LUE de la règle
    # calibrée (`regles.voie_creation.largeur_min_m`), jamais en dur ; zone non calibrée → pas de garde
    # (« non vérifié » : le découpage se fait, la source de largeur reste « hypothèse »).
    _vc = getattr(regles, "voie_creation", None)
    voirie_min_m = (float(_vc["largeur_min_m"]) if isinstance(_vc, dict)
                    and _vc.get("largeur_min_m") is not None else None)
    voirie_sous_minimum = voirie_min_m is not None and voirie_largeur_m < voirie_min_m - 1e-6

    # ETUDE-V6-6 (item 2) — on ne lève JAMAIS : si l'assiette est trop petite, ou si aucun lot n'est
    # dessinable après la voirie, on renvoie un résultat qui DIT pourquoi et ce qui le permettrait.
    _recul_voie = float(regles.recul_voie.valeur or 0.0) if regles.recul_voie.validee else 0.0
    _zone_bati = unary_union([g for g in (terrain.zone_implantation, *(terrain.zone_morceaux or ()))
                              if g is not None and not g.is_empty])
    trop_petit = net.is_empty or net.area < 400
    prof_laterale = None
    if voirie_sous_minimum:
        lots, voirie, voie_label, impasse = [], None, "aucune (voirie sous le minimum du PLU)", False
    elif trop_petit:
        lots, voirie, voie_label, impasse = [], None, "aucune (assiette trop petite)", False
    else:
        lots, voirie, voie_label, impasse, prof_laterale = _pave_reseau(
            net, lot_cible_m2, voirie_largeur_m, recul=recul_lat)
        # ETUDE-PRO-1 (essai 1) — la voie courbe et la voie en boucle sont essayées AUSSI quand le réseau droit
        # trouve des lots : on garde le tracé qui dessine le plus de lots VALIDES (emprise constructible après
        # reculs). Avant, la voie courbe n'était tentée qu'en l'absence de tout lot.
        if terrain.voie_edges and not terrain.voie_hypothese:
            def _n_valides(ls, vo):
                return sum(1 for g in ls if _emprise_constructible(g, vo, _zone_bati, recul_lat, _recul_voie).area
                           >= EMPRISE_MIN_LOT_M2)
            n_ref = _n_valides(lots, voirie)
            variantes, courbe = _voie_courbe(terrain, net, ebc_geom, lot_cible_m2, voirie_largeur_m)
            if variantes and _n_valides(variantes, courbe) > n_ref:
                lots, voirie, voie_label, impasse = variantes, courbe, "voie courbe avec placette", True
                n_ref = _n_valides(lots, voirie)
            med, route_m = _voie_mediane(terrain, net, lot_cible_m2, voirie_largeur_m)
            if med and _n_valides(med, route_m) > n_ref:
                lots, voirie, voie_label, impasse = med, route_m, "voie sur l'axe du terrain avec placette", True
                n_ref = _n_valides(lots, voirie)
            boucle, route_b = _voie_boucle(terrain, net, lot_cible_m2, voirie_largeur_m)
            if boucle and _n_valides(boucle, route_b) > n_ref:
                lots, voirie, voie_label, impasse = boucle, route_b, "voie en boucle raccordée à la voie publique", False
            if voie_label.startswith(("voie courbe", "voie en boucle", "voie sur l'axe")):
                mentions.append("Accès, pente et giration des véhicules à confirmer sur le tracé proposé.")
    # ETUDE-PRO-1 (essai 1) — contrôle lot par lot : emprise constructible après reculs (le lot est divisé dans
    # le terrain, les reculs s'appliquent aux constructions). Un lot sans emprise suffisante n'est pas un lot à bâtir.
    emprises, _ecartes = [], 0
    _gardes = []
    for g in lots:
        e = _emprise_constructible(g, voirie, _zone_bati, recul_lat, _recul_voie)
        if e.is_empty or e.area < EMPRISE_MIN_LOT_M2:
            _ecartes += 1
            continue
        _gardes.append(g)
        emprises.append(e)
    lots = _gardes
    if _ecartes:
        mentions.append(f"{_ecartes} découpe(s) écartée(s) : emprise constructible après reculs inférieure à "
                        f"{EMPRISE_MIN_LOT_M2:.0f} m² (Estimé · convention).")
    # ETUDE-AUDIT-FIX-1 LOT 3 (défaut 6) — les surfaces RESTENT dans l'ordre des polygones (= numéro du
    # plan), elles ne sont PLUS triées : le tableau n'affecte plus la surface d'un lot au numéro d'un autre.
    aires = [round(g.area, 1) for g in lots]
    nb = len(lots)
    voirie_m2 = round(voirie.area, 1) if voirie is not None else 0.0
    # ETUDE-AUDIT-FIX-1 LOT 3 (défaut 3) — contrôle : les lots découpés hors voirie n'empiètent plus dessus.
    lots_voirie_inter_m2 = (round(sum(g.intersection(voirie).area for g in lots), 2)
                            if (voirie is not None and lots) else 0.0)
    raison = remede = None
    verdict = "À compléter"
    if nb == 0:
        verdict = "Desserte à étudier"
        apres_voirie = round(max(0.0, net.area - voirie_m2), 1)
        if voirie_sous_minimum:
            verdict = "Largeur de voie insuffisante"
            _art = (_vc or {}).get("article")
            _lm = f"{voirie_min_m:.2f}".replace(".", ",")
            _lv = f"{voirie_largeur_m:.2f}".rstrip("0").rstrip(".").replace(".", ",")
            raison = (f"Largeur de voirie insuffisante : {_lv} m est inférieure au minimum du PLU pour une "
                      f"voie à créer ({_lm} m" + (f" — {_art}" if _art else "") + "). Aucun découpage n'est "
                      "proposé à cette largeur.")
            remede = (f"Portez la largeur de voirie à au moins {_lm} m"
                      + (f" ({_art})" if _art else "") + ", ou desservez les lots par un accès direct sur la "
                      "voie existante plutôt qu'une voirie interne à créer.")
        elif trop_petit:
            verdict = "Surface disponible insuffisante"
            raison = (f"Assiette constructible trop petite pour un lotissement : {net.area:.0f} m² nets "
                      f"(après zone, PPR, EBC) ne suffisent pas à des lots de {lot_cible_m2:.0f} m² plus une voirie.")
        elif prof_laterale is not None and prof_laterale < LOT_PROFONDEUR_MIN_M:
            # ETUDE-V6-6 (suite) — même avec une VOIE LATÉRALE (lots d'un seul côté), la profondeur
            # disponible après voirie + recul est inférieure au minimum bâtissable : la VRAIE raison chiffrée.
            raison = (f"Aucun lot n'est dessinable, même avec une voie latérale le long d'une limite : après "
                      f"la voirie ({voirie_largeur_m:.0f} m) et le recul ({recul_lat:.0f} m), il ne reste que "
                      f"{prof_laterale:.0f} m de profondeur — inférieur au minimum bâtissable d'un lot "
                      f"({LOT_PROFONDEUR_MIN_M:.0f} m). L'assiette est trop étroite.")
        elif voirie_m2 <= 0:
            # ETUDE-REPRISE-1 (parcours 9) — aucune voirie n'a pu être tracée : ce n'est PAS un manque de
            # surface (plus de « il reste X m² sur X m² — insuffisant ») mais une limite du découpage automatique.
            raison = (f"Aucun lot dessiné : la recherche automatique n'a "
                      f"trouvé aucune desserte sur cette forme d'assiette ({net.area:.0f} m² nets). Ce n'est pas "
                      f"un manque de surface établi. Un autre tracé ou un autre accès reste à étudier.")
        else:
            raison = (f"Aucun lot de {lot_cible_m2:.0f} m² n'est dessinable : après la voirie de desserte "
                      f"({voirie_m2:.0f} m²), il reste {apres_voirie:.0f} m² sur {net.area:.0f} m² nets — "
                      f"insuffisant pour la profondeur et la façade d'un lot à cette taille.")
        if not voirie_sous_minimum:   # le remède « voirie sous minimum » est déjà posé ci-dessus
            remede = ("Réduisez la taille de lot visée (hypothèse modifiable), ou desservez les lots par un accès "
                      "direct sur la voie existante plutôt qu'une voirie interne, ou étudiez une assiette plus grande.")
    # PLEINE TERRE = jardins privatifs (lot − future emprise au CES de la zone) + espaces verts communs.
    jardins_privatifs = round(sum(aires) * (1.0 - ces_pct / 100.0), 1)
    communs = round(max(0.0, net.area - sum(aires) - voirie_m2), 1)
    pt_totale = round(jardins_privatifs + communs, 1)
    pt_requis = round(contenance * pt_pct / 100.0, 1)
    pt_ok = pt_totale >= pt_requis
    _pt_src = f"{pt_pct:.0f} % de la contenance" + (f" · {pt_article}" if pt_article else " · règle non servie (hypothèse)")
    controle_pt = {
        "nom": "Perméabilité (pleine terre)",
        "regle": f"≥ {pt_requis:.0f} m² ({_pt_src})",
        "mesure": f"{pt_totale:.0f} m² (jardins privatifs {jardins_privatifs:.0f} + communs {communs:.0f})",
        "resultat": "Réussi" if pt_ok else "Échoué",
        "citation": pt_article, "detail": f"écart {pt_totale - pt_requis:+.0f} m²",
    }

    # ETUDE-V6-6 (item 1) — stationnement par lot LU du PLU de la zone (maison individuelle).
    places_lots = int(math.ceil(nb * places_par_lot))
    # ETUDE-STATIONNEMENT-FIX-2 (reliquat #4) — place visiteur par lot : si le RÈGLEMENT la FIXE (ex. « 0,5
    # place sur voie par lot » pour les lotissements de plus de 5 lots), on l'applique et on le DIT réglementé,
    # jamais un 0,8 inventé. Sinon seulement, convention « Estimé ».
    _vis_lot = regles.stationnement.visiteur_lotissement if regles.stationnement.validee else None
    if _vis_lot is not None:
        places_visiteurs = math.ceil(nb * _vis_lot)
        _vis_note = (f"Visiteurs = {_vis_lot:g} place / lot sur voie — règle servie du PLU "
                     f"(zone {zone}, art. {stat_article}).")
    else:
        places_visiteurs = math.ceil(nb * 0.5)   # convention prudente (Estimé), JAMAIS présentée comme la règle
        _vis_note = "Visiteurs = 0,5 place / lot — convention prudente (Estimé, le PLU n'en fixe pas)."
    _stat_note = ((f"{places_par_lot:g} place(s) / lot — barème « logement individuel » du PLU "
                   f"(zone {zone}, art. {stat_article}). "
                   if stat_servie else
                   f"{places_par_lot:g} place(s) / lot — HYPOTHÈSE (barème non servi pour la zone {zone}). ")
                  + _vis_note)
    regime = ("Permis d'aménager (lotissement de plus de 2 lots avec création de voirie/espaces communs) "
              "— à qualifier selon R.421-19 (voirie, équipements communs).")

    # ETUDE-V6-6 (item 1) — les règles SERVIES de la zone, chacune avec sa source (pour l'écran et le PDF).
    regles_sourcees = [
        {"nom": "Emprise au sol (CES)", "valeur": f"{ces_pct:.0f} %", "article": regles.emprise_ces.article,
         "servie": bool(ces_servie)},
        {"nom": "Pleine terre", "valeur": f"{pt_pct:.0f} %", "article": pt_article, "servie": bool(pt_servie)},
        {"nom": "Stationnement / lot", "valeur": f"{places_par_lot:g} pl.", "article": stat_article,
         "citation": stat_citation, "servie": stat_servie},
    ]
    from .ppr_diagnostic import diagnostic_lotissement
    diag_ppr = diagnostic_lotissement(terrain, lots, voirie)

    return {
        "commune": commune, "insee": terrain.insee, "zone": " + ".join(zones),
        "verdict": verdict, "mentions_zonage": mentions,
        "contour_importe": perimetre_geojson is not None,
        "residentiel_avant_decoupe_m2": round(disponible, 1),
        # ETUDE-V6-6 (item 2) — raison + remède quand aucun lot n'est dessinable (jamais muet).
        "raison": raison, "remede": remede,
        "regles_sourcees": regles_sourcees,
        "assiette_m2": round(assiette.area, 1),
        "contenance_m2": contenance,
        "net_constructible_m2": round(net.area, 1),
        "lot_cible_m2": lot_cible_m2,
        "tableau_lots": {
            "nombre": nb,
            "nombre_atteignant_cible": nombre_atteignant_cible(lots, lot_cible_m2),
            "surface_moyenne_m2": round(sum(aires) / nb, 1) if nb else None,
            "surface_min_m2": min(aires) if aires else None,
            "surface_max_m2": max(aires) if aires else None,
            "surfaces_m2": aires,
            # ETUDE-AUDIT-FIX-1 LOT 3 (défaut 6) — tableau PORTE le numéro du polygone du plan (écran+PDF+GeoJSON
            # lisent le MÊME couple numéro↔surface) ; le numéro est celui du GeoJSON (enumerate(lots, 1)).
            "lots": [{"numero": i, "surface_m2": a, "emprise_constructible_m2": round(e.area, 1)}
                     for i, (a, e) in enumerate(zip(aires, emprises), 1)],
            "acces": "sur voirie de desserte créée" if voirie is not None else "accès à préciser",
        },
        "voirie_m2": voirie_m2,
        "voirie_largeur_m": voirie_largeur_m,
        "voirie_config": voie_label,
        # ETUDE-AUDIT-FIX-1 LOT 3 (défaut 8) — si le PLU sert une largeur MINIMALE de voie à créer, on la DIT
        # (article), sinon on reste sur l'hypothèse « non vérifié ». La chaussée dessinée respecte ce minimum.
        "voirie_largeur_source": (
            (f"Largeur minimale de voie à créer servie au PLU : {f'{voirie_min_m:.2f}'.replace('.', ',')} m"
             + (f" ({(_vc or {}).get('article')})" if (_vc or {}).get('article') else "")
             + f" ; largeur demandée {voirie_largeur_m:.0f} m (trottoir à prévoir).")
            if voirie_min_m is not None else
            ("Largeur = hypothèse (aucune largeur de voirie n'est servie au PLU pour "
             f"cette zone) : chaussée {voirie_largeur_m:.0f} m, trottoir à prévoir (Estimé).")),
        "pleine_terre": {"exigee_pct": pt_pct, "exigee_m2": pt_requis, "estimee_m2": pt_totale,
                         "jardins_privatifs_m2": jardins_privatifs, "communs_m2": communs,
                         "ces_pct": ces_pct, "resultat": "Réussi" if pt_ok else "Échoué", "article": pt_article},
        "controles": [controle_pt] + ([{
            "nom": "Emprise constructible de chaque lot (après reculs)",
            "regle": (f"≥ {EMPRISE_MIN_LOT_M2:.0f} m² par lot (Estimé · convention) ; reculs : séparatif "
                      f"{recul_lat:g} m" + (f", voie {_recul_voie:g} m" if _recul_voie else "")),
            "mesure": f"de {min(e.area for e in emprises):.0f} à {max(e.area for e in emprises):.0f} m²",
            "resultat": "Réussi", "citation": None,
            "detail": "Les reculs s'appliquent aux constructions dans chaque lot ; l'emprise est dessinée sur le plan.",
        }] if emprises else []) + [
            {"nom": "PPR — instruction par zone", "regle": f"{d['plan']} {d['code']} ({d['approbation']})",
             "mesure": f"lots : {d['intersections_m2']['lots']:.2f} m² ; desserte : {d['intersections_m2']['desserte']:.2f} m²",
             "resultat": "À confirmer", "citation": None,
             "detail": d["etat"] + " — " + " ".join(d["a_obtenir"])
             + (" Source : " + d["source_url"] if d["source_url"] else "")}
            for d in diag_ppr],
        "diagnostic_ppr": diag_ppr,
        # BILAN SURFACIQUE (Lot E) : assiette = lots + voirie + communs + PPR rouge + EBC + hors-zone.
        # ETUDE-AUDIT-FIX-1 (relecture pt8) — l'écart AFFICHÉ est désormais celui des COMPOSANTS ARRONDIS
        # (ce que le lecteur additionne) vs l'assiette, et non « somme non arrondie − assiette » (qui vaut ≈ 0
        # par construction, les communs/hors-zone étant des résidus) : un reliquat d'arrondi (ex. −1,1 m²)
        # est désormais DIT, pas masqué par un « écart 0 » tautologique. « Clos » = reliquat ≤ 0,5 m².
        "bilan_surfacique": (lambda al, vo, co, pr, eb, hz: (lambda somme, assi: {
            "assiette_m2": assi, "lots_m2": al, "voirie_m2": vo, "communs_m2": co,
            "ppr_rouge_m2": pr, "ebc_m2": eb, "hors_zone_m2": hz, "somme_m2": somme,
            "ecart_m2": round(somme - assi, 1), "clos": abs(somme - assi) <= 0.5,
            # VERROU (défaut 3) : aire d'intersection lots × voirie — 0 par découpe (shapely difference).
            "lots_voirie_intersection_m2": lots_voirie_inter_m2,
        })(round(al + vo + co + pr + eb + hz, 1), round(assiette.area, 1)))(
            round(sum(aires), 1), voirie_m2, communs, round(terrain.ppr_rouge_m2, 1), ebc_m2,
            round(max(0.0, assiette.area - net.area - terrain.ppr_rouge_m2 - ebc_m2), 1)),
        "stationnement": {"par_lot": places_par_lot, "article": stat_article, "servie": stat_servie,
                          "total_lots": places_lots, "visiteurs_estimes": places_visiteurs,
                          "note": _stat_note},
        "ebc": {"m2": ebc_m2, "statut": ("présent (retiré des lots)" if ebc_m2 > 0 else
                                          "aucun sur le terrain (prescriptions du PLU lues)" if presc_chargees else
                                          "prescriptions du PLU (EBC, ER) non chargées pour cette commune — à vérifier")},
        "ppr_rouge_m2": terrain.ppr_rouge_m2,
        "raccordements": _raccordements(session, idus),
        "regime_procedural": regime if lots else "Sans objet en l’absence de division.",
        # ETUDE-V6-6 (item 1) — superficie minimale de lot : non modélisée au PLU (l'article 5 « superficie
        # minimale » a été supprimé par la loi ALUR de 2014) ; formulé pour la commune/zone courante.
        "min_lot_plu": {"existe": False,
                        "note": f"Zone {zone} de {commune} : aucune superficie minimale de lot n'est servie "
                                "au PLU (article 5 supprimé par la loi ALUR, 2014). Le découpage est géométrique "
                                "(Estimé), pas une règle opposable."},
        "geojson": _geojson(terrain, net, voirie, lots, ebc_geom, emprises),
        "note": "Pré-lotissement indicatif (pavage déterministe le long d'une voirie). Ni plan de géomètre, "
                "ni droit à diviser : le découpage réel dépend du projet, des accès et de l'instruction.",
    }


def _geojson(terrain, net, voirie, lots, ebc_geom, emprises=()) -> dict:
    """GeoJSON WGS84 pour le plan (assiette, voirie, lots, PPR rouge, EBC) — rendu par PlanMasseSvg."""
    from .service import _feature  # réutilise la projection 2975→4326 du service
    feats = []
    f = _feature(terrain.assiette, {"kind": "assiette"})
    if f:
        feats.append(f)
    if terrain.ppr_rouge is not None and not terrain.ppr_rouge.is_empty:
        g = _feature(terrain.ppr_rouge, {"kind": "ppr_rouge"})
        if g:
            feats.append(g)
    if ebc_geom is not None:
        g = _feature(ebc_geom, {"kind": "ebc"})
        if g:
            feats.append(g)
    if voirie is not None:
        g = _feature(voirie, {"kind": "allee"})
        if g:
            feats.append(g)
    # ETUDE-PRO-1 (D1) — le tracé exporté d'un lot s'arrête à 1 mm de la voie : la reprojection 2975→4326
    # laissait un recouvrement résiduel (≈ 1e-4 m²) entre lot et voie. La surface affichée reste celle du lot.
    _voie_mm = voirie.buffer(0.001) if voirie is not None and not voirie.is_empty else None
    for i, lot in enumerate(lots, 1):
        trace = lot.difference(_voie_mm) if _voie_mm is not None else lot
        g = _feature(trace, {"kind": "lot", "numero": i, "surface_m2": round(lot.area, 1)})
        if g:
            feats.append(g)
    for i, e in enumerate(emprises or (), 1):
        g = _feature(e, {"kind": "emprise_constructible", "numero": i, "surface_m2": round(e.area, 1)})
        if g:
            feats.append(g)
    return {"type": "FeatureCollection", "features": feats}
