"""Comparer le plancher du sous-sol initial aux planchers au-dessus de son emprise."""
from collections import defaultdict
from math import isfinite

from shapely.ops import unary_union

from .manoeuvres import SOURCE
from .niveaux import ETAGE, _segments

# Renault Clio IV, plan coté H, hauteur à vide, page 3 de la brochure constructeur.
HAUTEUR_VEHICULE_M = 1.448


def comparer(scene, objets, plateformes, axe):
    liaison = (getattr(scene, "sous_sol", None) or {}).get("liaison") or {}
    z = liaison.get("plancher_m")
    if z is None or not isfinite(z):
        return None
    parking = unary_union([o.geom_local for o in scene.of("sous_sol_emprise") if o.niveau == -1])
    if parking.is_empty:
        return None
    rdcs = defaultdict(list)
    for o in objets:
        if o.niveau == 0 and o.kind in ETAGE:
            rdcs[o.ref].append(o.geom_local)
    intervalles = []
    zones_basses = []
    for ref, morceaux in rdcs.items():
        recoupe = unary_union(morceaux).intersection(parking)
        if recoupe.area < .01:
            continue
        ecart = plateformes[ref]["rdc_m"] - z
        intervalles.append(ecart)
        if ecart < HAUTEUR_VEHICULE_M:
            zones_basses.append(recoupe)
    if not intervalles:
        return None
    basse = unary_union(zones_basses)
    # Les contours du parking sont ramenés au micromètre par la composition des allées.
    contour = basse.buffer(1e-6, join_style=2)
    entieres = sum(contour.covers(o.geom_local) for o in scene.of("place_ss") if o.niveau == -1)
    segments = []
    for ligne in _segments(scene.frame.to_world(parking).intersection(axe)):
        de, a = sorted(axe.project(p) for p in ligne.boundary.geoms)
        if a-de > .01:
            segments.append([round(de, 3), round(a, 3)])
    return dict(plancher_m=z, minimum_m=round(min(intervalles), 3),
                sous_vehicule_m2=round(basse.area, 1), places_entieres=entieres,
                hauteur_vehicule_m=HAUTEUR_VEHICULE_M, source=SOURCE, segments=sorted(segments))
