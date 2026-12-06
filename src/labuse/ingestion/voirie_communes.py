"""Rattachement communal d'un axe IGN. La bbox WFS sert uniquement à télécharger."""
from functools import lru_cache

import httpx
from pyproj import Transformer
from shapely.geometry import shape
from shapely.ops import transform
from shapely.strtree import STRtree


class ContoursCommunaux:
    def __init__(self, features):
        self.noms = [f["properties"]["nom"] for f in features]
        self.contours = [shape(f["geometry"]) for f in features]
        self.index = STRtree(self.contours)
        self.projeter = Transformer.from_crs(4326, 2975, always_xy=True).transform

    def commune(self, ligne):
        candidates = self.index.query(ligne, predicate="intersects")
        if len(candidates) == 1 and self.contours[candidates[0]].covers(ligne):
            return self.noms[candidates[0]]
        # Un tronçon est rattaché à une seule commune dans spatial_layers. On retient
        # la plus grande longueur en mètres ; à égalité, le nom départage de façon stable.
        longueurs = (
            (transform(self.projeter, ligne.intersection(self.contours[i])).length, self.noms[i])
            for i in candidates
        )
        longueur, nom = max(longueurs, default=(0, None))
        if longueur <= 0:
            # SOURCES-FIX-4 — tronçon entièrement en mer (viaduc de la Nouvelle Route du Littoral, jetée) :
            # aucun contour ne le contient. Il va à la commune la PLUS PROCHE (distance en mètres), au lieu
            # de faire échouer le remplacement de toute la voirie.
            ligne_m = transform(self.projeter, ligne)
            distances = [(transform(self.projeter, c).distance(ligne_m), n)
                         for c, n in zip(self.contours, self.noms)]
            distance, nom = min(distances)
            if distance > 5000:
                raise ValueError("Tronçon à plus de 5 km de toute commune de La Réunion")
        return nom


@lru_cache(maxsize=1)
def contours_reunion():
    reponse = httpx.get(
        "https://geo.api.gouv.fr/departements/974/communes",
        params={"fields": "nom,code", "format": "geojson", "geometry": "contour"},
        timeout=60, follow_redirects=True,
    )
    reponse.raise_for_status()
    features = reponse.json()["features"]
    if {f["properties"]["code"] for f in features} != {f"974{i:02}" for i in range(1, 25)}:
        raise ValueError("Référentiel communal de La Réunion incomplet")
    return ContoursCommunaux(features)


def commune_troncon(geometry):
    return contours_reunion().commune(shape(geometry))
