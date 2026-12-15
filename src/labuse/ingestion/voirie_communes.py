"""Rattachement communal d'un axe IGN. La bbox WFS sert uniquement à télécharger."""
import json
import logging

from sqlalchemy import text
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
            raise ValueError("Aucune portion de ce tronçon dans les contours communaux de La Réunion")
        return nom


def valider_contours(features):
    codes = {f["properties"]["code"] for f in features}
    if len(features) != 24 or codes != {f"974{i:02}" for i in range(1, 25)}:
        raise ValueError("Référentiel communal de La Réunion incomplet")


def contours_reunion(db):
    rows = []
    if db.scalar(text("SELECT to_regclass('communes_contours') IS NOT NULL")):
        rows = db.execute(text("SELECT code, nom, ST_AsGeoJSON(geom, 15) FROM communes_contours")).all()
    if not rows:
        logging.getLogger(__name__).warning(
            "communes_contours absente ou vide : repli sur les limites locales mvt_communes")
        rows = db.execute(text("""
            SELECT code, commune, ST_AsGeoJSON(ST_Transform(ST_BuildArea(geom_3857), 4326), 15)
            FROM mvt_communes
        """)).all()
    features = [{"properties": {"code": code, "nom": nom}, "geometry": json.loads(geom)}
                for code, nom, geom in rows]
    valider_contours(features)
    return ContoursCommunaux(features)
