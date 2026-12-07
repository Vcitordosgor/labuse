"""Relief de quartier sur une grille HGT de 1 seconde d'arc, au point intérieur de la parcelle."""

import gzip
import math

import numpy as np


class ReliefArchive:
    def __init__(self, dossier):
        self.tuiles = {}
        for sud in (-21, -22):
            with gzip.open(dossier / f"S{-sud}E055.hgt.gz", "rb") as fichier:
                self.tuiles[sud] = np.frombuffer(fichier.read(), dtype=">i2").reshape(3601, 3601)

    def profil(self, point):
        lon, lat = point.x, point.y
        sud = math.floor(lat)
        if sud not in self.tuiles or math.floor(lon) != 55:
            return {}
        col = round((lon - 55) * 3600)
        lig = round((sud + 1 - lat) * 3600)
        if not (0 < lig < 3600 and 0 < col < 3600):
            return {}
        tuile = self.tuiles[sud]
        z, e, o, n, s = map(
            int, (tuile[lig, col], tuile[lig, col + 1], tuile[lig, col - 1], tuile[lig - 1, col], tuile[lig + 1, col])
        )
        if min(z, e, o, n, s) <= -32768:
            return {}
        dy = 111132 / 3600
        dx = 111320 * math.cos(math.radians(lat)) / 3600
        est = (e - o) / (2 * dx)
        nord = (n - s) / (2 * dy)
        return dict(
            altitude=z,
            pente=math.degrees(math.atan(math.hypot(est, nord))),
            versant=math.degrees(math.atan2(-est, -nord)) % 360 if est or nord else None,
        )
