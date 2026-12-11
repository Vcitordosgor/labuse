"""Allocation conjointe des plateaux, sans modifier les règles ni les surfaces.

Les noyaux sont alignés verticalement ; chaque cellule desservie est bornée en
longueur et en nombre de logements. L'optimisation ne remplace jamais les contrôles
sur le plan : le moteur redessine ensuite le parking et évalue la scène complète.
"""

from __future__ import annotations

import math
from copy import copy
from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import lil_matrix
from shapely.geometry import box

from .geometrie import Objet


@dataclass
class Plateau:
    ref: str
    axe: str
    a0: float
    a1: float
    d0: float
    d1: float
    cours_min: bool

    def rectangle(self, a, b, d0, d1):
        return box(a, d0, b, d1) if self.axe == "x" else box(d0, a, d1, b)


def plateaux(scene, conv):
    """Reconnaît uniquement les ailes rectangulaires réellement dessinées."""
    out = []
    for emp in scene.of("batiment_emprise"):
        x0, y0, x1, y1 = emp.geom_local.bounds
        if abs(emp.geom_local.area - (x1 - x0) * (y1 - y0)) > 1e-5:
            return []
        cours = [
            o
            for o in scene.of("coursive")
            if o.niveau == 0 and o.ref == emp.ref and emp.geom_local.buffer(1e-7).covers(o.geom_local)
        ]
        if len(cours) != 1:
            return []
        c = cours[0].geom_local
        if abs(y1 - y0 - conv.profondeur_m) < 1e-5:
            p = Plateau(emp.ref, "x", x0, x1, y0, y1, c.centroid.y < (y0 + y1) / 2)
        elif abs(x1 - x0 - conv.profondeur_m) < 1e-5:
            p = Plateau(emp.ref, "y", y0, y1, x0, x1, c.centroid.x < (x0 + x1) / 2)
        else:
            return []
        out.append(p)
    return out


@lru_cache(maxsize=256)
def _allouer(longueurs, dimensions, quantites, niveaux, nw, lmax, kmax, plafond):
    """Deux enveloppes de mêmes longueurs portent le même problème entier.
    L'orientation et la position reprennent leur rôle lors du dessin et des contrôles.
    """
    types = tuple(t for t, _ in dimensions)
    widths = dict(dimensions)
    programme = dict(quantites)
    cells = []
    # Borné par les dimensions réelles et le programme (pas par un terrain connu).
    for i, longueur in enumerate(longueurs):
        nb = min(8, math.ceil((longueur) / (nw + kmax * min(widths.values()))))
        for k in range(nb):
            cells.append((i, k))
    ncell = len(cells)
    nx = ncell * niveaux * len(types)
    nv = nx + 2 * ncell
    if nv > 2500:
        return None

    def X(j, f, t):
        return (j * niveaux + f) * len(types) + t

    def Y(j):
        return nx + j

    def Z(j):
        return nx + ncell + j

    rows, lbs, ubs = [], [], []

    def constraint(row, lo=-np.inf, hi=np.inf):
        rows.append(row)
        lbs.append(lo)
        ubs.append(hi)

    # Chaque typologie est plafonnée par le programme, sans surplus compté comme gain.
    for ti, t in enumerate(types):
        constraint({X(j, f, ti): 1 for j in range(ncell) for f in range(niveaux)}, hi=programme[t])
    constraint({k: 1 for k in range(nx)}, hi=min(sum(programme.values()), plafond or sum(programme.values())))
    for j, (i, k) in enumerate(cells):
        constraint({Y(j): 1, Z(j): -lmax}, hi=0)
        for f in range(niveaux):
            constraint({**{X(j, f, ti): widths[t] for ti, t in enumerate(types)}, Y(j): -1}, hi=0)
            constraint({**{X(j, f, ti): 1 for ti in range(len(types))}, Z(j): -kmax}, hi=0)
        if k:
            constraint({Z(j): 1, Z(j - 1): -1}, hi=0)
            # Cellules interchangeables : supprimer la symétrie du modèle.
            constraint({Y(j): 1, Y(j - 1): -1}, hi=0)
    for i, longueur in enumerate(longueurs):
        constraint(
            {v: w for j, (ii, _) in enumerate(cells) if ii == i for v, w in ((Y(j), 1), (Z(j), nw))}, hi=longueur
        )
    a = lil_matrix((len(rows), nv))
    for r, row in enumerate(rows):
        for col, val in row.items():
            a[r, col] = val
    cost = np.zeros(nv)
    cost[:nx] = -1
    # Secondaires strictement inférieurs au gain d'un logement : compacité et noyaux.
    cost[nx : nx + ncell] = 1e-7
    cost[nx + ncell :] = 1e-5
    integrality = np.ones(nv)
    integrality[nx : nx + ncell] = 0
    upper = np.full(nv, np.inf)
    upper[nx : nx + ncell] = lmax
    upper[nx + ncell :] = 1
    result = milp(
        cost,
        integrality=integrality,
        bounds=Bounds(np.zeros(nv), upper),
        constraints=LinearConstraint(a.tocsr(), lbs, ubs),
        options={"node_limit": 500, "mip_rel_gap": 0.0},
    )
    if result.x is None:
        return None
    x = result.x.copy()
    integer = integrality.astype(bool)
    if np.max(abs(x[integer] - np.rint(x[integer]))) > 1e-5:
        return None
    x[integer] = np.rint(x[integer])
    ax = a @ x
    if np.any(ax < np.array(lbs) - 1e-6) or np.any(ax > np.array(ubs) + 1e-6):
        return None
    # Le cache contient uniquement les allocations entières vérifiées.
    cellules = tuple((i, tuple(tuple(int(x[X(j,f,ti)]) for ti in range(len(types)))
                               for f in range(niveaux))) for j,(i,_) in enumerate(cells) if x[Z(j)] > .5)
    return cellules, ncell, result.status == 0


def optimiser_plateaux(scene, conv, programme, niveaux, *, plafond=None, ancre_fin=False):
    """MILP entier : quantités globales, types par étage, longueur des cellules et noyaux.

    Les emprises restent celles de la scène d'entrée. Les volumes devenus inutiles
    sont retirés, les surfaces non affectées à un logement deviennent circulation.
    Les duplex, combles et RDC d'activité gardent leur moteur spécialisé.
    """
    if scene.of("rdc_activite") or any(o.comble for o in scene.of("module")):
        return None
    types = sorted(t for t, n in programme.items() if n > 0)
    if not types or any(conv.modules[t].duplex for t in types):
        return None
    ps = plateaux(scene, conv)
    if not ps:
        return None
    widths = {t: conv.largeur_module(t) for t in types}
    nw = conv.largeur_noyau_m()
    lmax = conv.longueur_max_coursive_par_noyau_m
    kmax = conv.max_logements_par_noyau
    allocation = _allouer(tuple(p.a1-p.a0 for p in ps), tuple(widths.items()),
                         tuple((t,programme[t]) for t in types), niveaux, nw, lmax, kmax, plafond)
    if allocation is None:
        return None
    cellules, ncell, optimal = allocation
    out = copy(scene)
    out.objets = []
    out.sous_sol = None
    out.stationnement_note = None
    out.acces_ppr_rouge_m2 = 0
    for i, p in enumerate(ps):
        js = [quantites for ii, quantites in cellules if ii == i]
        if not js:
            continue
        out.ajouter(Objet("batiment_emprise", p.rectangle(p.a0, p.a1, p.d0, p.d1), ref=p.ref))
        c = conv.largeur_coursive_m
        cour = (p.d0, p.d0 + c) if p.cours_min else (p.d1 - c, p.d1)
        band = (p.d0 + c, p.d1) if p.cours_min else (p.d0, p.d1 - c)

        def R(a, b, dd):
            if ancre_fin:
                a, b = p.a1 - (b - p.a0), p.a1 - (a - p.a0)
            return p.rectangle(a, b, *dd)

        for f in range(niveaux):
            out.ajouter(Objet("coursive", p.rectangle(p.a0, p.a1, *cour), niveau=f, ref=p.ref))
        cur = p.a0
        for quantites in js:
            length = max(sum(q * widths[t] for q, t in zip(etage, types)) for etage in quantites)
            for f in range(niveaux):
                out.ajouter(Objet("noyau", R(cur, cur + nw, band), niveau=f, ref=p.ref))
                at = cur + nw
                for ti, t in enumerate(types):
                    for _ in range(quantites[f][ti]):
                        end = at + widths[t]
                        out.ajouter(Objet("module", R(at, end, band), niveau=f, type_logement=t, ref=p.ref))
                        at = end
                if cur + nw + length - at > 1e-6:
                    out.ajouter(Objet("coursive", R(at, cur + nw + length, band), niveau=f, ref=p.ref))
            cur += nw + length
        if p.a1 - cur > 1e-6:
            for f in range(niveaux):
                out.ajouter(Objet("coursive", R(cur, p.a1, band), niveau=f, ref=p.ref))
    out.optimisation_collectif = {
        "solveur_optimal": optimal,
        "cellules": ncell,
        "logements_alloues": len(out.of("module")),
    }
    return out


def variantes_enveloppes(scene, conv, ecart_m):
    """Étire les ailes dans leur bande libre, puis ménage des variantes pour le parking.

    La profondeur ne change pas. Les autres bâtiments gardent leur distance ;
    aucune extension ne traverse une exclusion ou une aile déjà dessinée.
    """
    from shapely.affinity import rotate
    from shapely.ops import unary_union

    from .geometrie import _meilleure_bande

    ps = plateaux(scene, conv)
    if not ps or scene.of("rdc_activite") or any(o.comble for o in scene.of("module")):
        return
    zone = unary_union([scene.zone_local, *scene.morceaux_local])
    emp = scene.of("batiment_emprise")
    # Deux extrémités d'ancrage : dégager l'accès peut compter plus qu'une longueur bâtie.
    for fraction, fin in ((1.0, False), (0.9, False), (0.9, True)):
        out = copy(scene)
        out.objets = []
        poses = []
        for i, p in enumerate(ps):
            autres = [
                (poses[j] if j < len(poses) else emp[j].geom_local, emp[j].ref) for j in range(len(emp)) if j != i
            ]
            interdit = unary_union([g.buffer(ecart_m) if ref != p.ref else g for g, ref in autres])
            libre = zone.difference(interdit)
            poly = libre if p.axe == "x" else rotate(libre, -90, origin=(0, 0))
            lo, hi = (p.d0, p.d1) if p.axe == "x" else (-p.d1, -p.d0)
            b = (
                _meilleure_bande(poly, lo, hi, conv.profondeur_m, poly.bounds[0], poly.bounds[2], plaquer_bas=True)
                if not poly.is_empty
                else None
            )
            a0, a1 = (b[0], b[1]) if b else (p.a0, p.a1)
            length = (a1 - a0) * fraction
            if fin:
                a0 = a1 - length
            else:
                a1 = a0 + length
            g = p.rectangle(a0, a1, p.d0, p.d1)
            poses.append(g)
            out.ajouter(Objet("batiment_emprise", g, ref=p.ref))
            c = conv.largeur_coursive_m
            dd = (p.d0, p.d0 + c) if p.cours_min else (p.d1 - c, p.d1)
            out.ajouter(Objet("coursive", p.rectangle(a0, a1, *dd), niveau=0, ref=p.ref))
        yield out


def enveloppes_parking(scene, conv, niveaux, repartition, ecart_m, cible):
    """Co-conception : réserver plusieurs positions du parking avant de composer le bâti."""
    from shapely.ops import unary_union

    from .geometrie import poser_stationnement, raccorder_acces_voie
    from .moteur import _composer_fragments

    y0, y1 = scene.assiette_local.bounds[1::2]
    for frac in (0.2, 0.4, 0.6, 0.8):
        parking = copy(scene)
        parking.objets = []
        parking.acces_ppr_rouge_m2 = 0
        poser_stationnement(parking, conv, cible=cible, premiere_bande_y=y0 + (y1 - y0) * frac)
        raccorder_acces_voie(parking, conv)
        nettoyer_stationnement(parking, conv)
        if not parking.of("place"):
            continue
        zone = unary_union([scene.zone_local, *scene.morceaux_local])
        libre = zone.difference(unary_union([o.geom_local for o in parking.objets]).buffer(0.1))
        parts = sorted(
            (g for g in getattr(libre, "geoms", [libre]) if g.geom_type == "Polygon" and g.area >= 60),
            key=lambda g: -g.area,
        )
        if not parts:
            continue
        bati = copy(scene)
        bati.objets = []
        bati.zone_local = parts[0]
        bati.morceaux_local = parts[1:]
        _composer_fragments(bati, conv, niveaux=niveaux, repartition=repartition, ecart_m=ecart_m, maximum=5)
        if not bati.of("module"):
            continue
        # Allonger les ailes dans le libre restant, tout en préservant les places réservées.
        for env in [bati, *list(variantes_enveloppes(bati, conv, ecart_m))[:1]]:
            yield env, parking


def nettoyer_stationnement(scene, conv):
    """Retire réellement les places sans dégagement et les bouts d'allée inutiles.

    Ne change aucun seuil de contrôle. Les places supprimées ne comptent plus et
    la scène entière sera recontrôlée, raccordements et largeur compris.
    """
    from shapely.ops import unary_union

    from .controles import _pincement_allee

    allees = [o.geom_local for o in scene.of("allee")]
    acces = [o.geom_local for o in scene.of("acces")]
    voie = unary_union(scene.voie_local) if scene.voie_local else None
    kwargs = {"voie": voie, "assiette": scene.assiette_local}
    places = scene.of("place")
    if _pincement_allee(allees, [o.geom_local for o in places], conv.allee_largeur_m, acces, **kwargs) > 1e-6:
        retirer = {
            id(o)
            for o in places
            if _pincement_allee(allees, [o.geom_local], conv.allee_largeur_m, acces, **kwargs) > 1e-6
        }
        scene.objets = [o for o in scene.objets if id(o) not in retirer]
    places = scene.of("place")
    couvert = unary_union([o.geom_local for o in places] + acces).buffer(conv.place_longueur_m)
    nouveaux = []
    for o in scene.objets:
        if o.kind != "allee":
            nouveaux.append(o)
            continue
        g = o.geom_local.intersection(couvert)
        for part in getattr(g, "geoms", [g]):
            if part.geom_type == "Polygon" and part.area > 1e-6:
                nouveaux.append(Objet("allee", part))
    scene.objets = nouveaux
