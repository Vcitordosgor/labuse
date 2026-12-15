"""Chercher des rangées dans plusieurs directions sans modifier l'assiette ni les plafonds."""
from dataclasses import replace
from math import atan2, degrees

import numpy as np
from shapely.geometry import Point

from .geometrie import Frame


def axes(zone, fond):
    """Le plan de régression sert à orienter les essais, jamais à mesurer une hauteur."""
    frame = Frame.depuis(zone)
    x, y, u, v = zone.bounds
    points = [Point(a,b) for a in np.linspace(x,u,11) for b in np.linspace(y,v,11)
              if zone.covers(Point(a,b))]
    mesures = [(p.x-x,p.y-y,z) for p,z in zip(points, fond.lire(points)) if z is not None]
    angles = []
    if len(mesures) >= 3:
        a,b,z = np.asarray(mesures).T
        (dx,dy,_), _, rang, _ = np.linalg.lstsq(np.c_[a,b,np.ones_like(a)],z,rcond=None)
        if rang == 3 and np.hypot(dx,dy) > .01:
            angles.append(degrees(atan2(dx,-dy)))
    angles.extend([frame.angle_deg,frame.angle_deg+90])
    coords = list(zone.convex_hull.simplify(.25).exterior.coords)
    cotes = sorted(((u-x,v-y) for (x,y),(u,v) in zip(coords,coords[1:])),
                   key=lambda ab:-np.hypot(*ab))
    angles.extend(degrees(atan2(dy,dx)) for dx,dy in cotes[:4])
    retenus = []
    for angle in angles:
        if all(abs((angle-a+90)%180-90) > 2 for a in retenus):
            retenus.append(angle)
            yield replace(frame, angle_deg=angle)
