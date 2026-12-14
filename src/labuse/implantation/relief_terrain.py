"""Fenêtre de terrain native pour toute une étude. Altitudes REUN89, coordonnées EPSG:2975."""
from dataclasses import dataclass
from hashlib import sha256
from sqlalchemy import text
import logging

import numpy as np
from shapely.geometry import box, mapping


@dataclass
class TerrainRaster:
    valeurs: np.ndarray
    transform: object
    bounds: tuple
    source: str
    pas: float
    empreinte: str
    projection: object = None
    acquisition: dict | None = None

    def libelle(self):
        pas = f"{self.pas:g}".replace(".", ",")
        etiquette = f"{self.source} · maille {pas} m"
        if self.acquisition:
            debut, fin = self.acquisition["min"], self.acquisition["max"]
            etiquette += f" · acquisition {debut}" if debut == fin else f" · acquisitions {debut} à {fin}"
        return etiquette

    def lire(self, points):
        inverse = ~self.transform
        zs = []
        for p in points:
            xy = self.projection.transform(p.x, p.y) if self.projection is not None else (p.x, p.y)
            col, row = np.floor(inverse * xy).astype(int)
            if 0 <= row < self.valeurs.shape[0] and 0 <= col < self.valeurs.shape[1]:
                z = self.valeurs[row, col]
                zs.append(float(z) if np.isfinite(z) else None)
            else:
                zs.append(None)
        return zs

    def sous_emprise(self, geom):
        """Toutes les cellules touchées, y compris au bord. Toute lacune invalide l'extrême."""
        from rasterio.features import geometry_mask

        if self.projection is not None:
            from shapely.ops import transform
            geom = transform(self.projection.transform, geom)
        if geom.is_empty or not box(*self.bounds).covers(geom):
            return []
        selection = geometry_mask([mapping(geom)], self.valeurs.shape, self.transform,
                                  all_touched=True, invert=True)
        zs = self.valeurs[selection]
        return zs.tolist() if zs.size and np.isfinite(zs).all() else []


def _extraire(dataset, fenetre, source, pas, acquisition=None):
    from rasterio.windows import bounds

    a = dataset.read(1, window=fenetre, masked=True).astype('float32').filled(np.nan)
    a[(a <= -1000) | ~np.isfinite(a)] = np.nan
    empr = sha256(a.tobytes()).hexdigest()
    from pyproj import Transformer
    projection = Transformer.from_crs(2975, dataset.crs, always_xy=True) if dataset.crs.to_epsg() != 2975 else None
    return TerrainRaster(a, dataset.window_transform(fenetre), bounds(fenetre, dataset.transform),
                         source, pas, empr, projection, acquisition)


LIVRAISON_REGIONALE = "RGEALTI_2-0_5M_ASC_RGR92UTM40S-REUN89_D974_2023-09-05"


def _region(session, bbox):
    """Fenêtre bornée avant l’union des tuiles, sans interpolation entre les pixels."""
    from affine import Affine
    from rasterio.transform import array_bounds

    # Dans cette livraison, les centres sont sur les multiples de 5 m en EPSG:2975.
    # Découper au bord des cellules conserve aussi les cotes en lisière de la fenêtre.
    from math import ceil, floor
    x0, y0, x1, y1 = bbox
    bbox = (5 * floor((x0 - 2.5) / 5) + 2.5, 5 * floor((y0 - 2.5) / 5) + 2.5,
            5 * ceil((x1 - 2.5) / 5) + 2.5, 5 * ceil((y1 - 2.5) / 5) + 2.5)
    ligne = session.execute(text("""
        WITH cadre AS (SELECT ST_MakeEnvelope(:x0,:y0,:x1,:y1,2975) AS geom),
        extrait AS (
          SELECT ST_Union(ST_Clip(rast, geom)) AS r
          FROM public.etude_mnt_974_20230905, cadre WHERE ST_ConvexHull(rast) && geom)
        SELECT ST_UpperLeftX(r), ST_UpperLeftY(r), ST_DumpValues(r, 1)
        FROM extrait WHERE r IS NOT NULL
    """), dict(zip(("x0", "y0", "x1", "y1"), bbox))).first()
    if ligne is None:
        return None
    x, y, cellules = ligne
    valeurs = np.asarray(cellules, dtype="float32")
    transform = Affine(5, 0, x, 0, -5, y)
    return TerrainRaster(valeurs, transform, array_bounds(*valeurs.shape, transform),
                         LIVRAISON_REGIONALE, 5., sha256(valeurs.tobytes()).hexdigest())


def charger_projet(session, terrain):
    """Le prospect se mesure aux limites cadastrales, même hors assiette nette."""
    from shapely.ops import unary_union
    limites = list(getattr(terrain, "autres_edges", ())) + list(getattr(terrain, "voie_edges", ()))
    cadre = unary_union([terrain.assiette, *limites]).bounds
    return charger(session, terrain.assiette, cadre=cadre)


def charger(session, assiette, *, cadre=None):
    """Lire les livraisons de la base commune, sans consulter le disque ni le WMS du poste."""
    from rasterio.io import MemoryFile
    from sqlalchemy.exc import ProgrammingError
    from labuse.gabarit import sol

    if session is None or assiette is None or assiette.is_empty:
        return None
    bbox = sol._fenetre(*(cadre or assiette.bounds), 15)
    x0, y0, x1, y1 = bbox
    if (x1-x0)*(y1-y0) > 1024**2:
        return None
    for table in ("etude_fenetres_lidar", "etude_mnt_974_20230905"):
        try:
            with session.begin_nested():
                if table == "etude_fenetres_lidar":
                    ligne = session.execute(text("""
                        SELECT geotiff, acquisition FROM public.etude_fenetres_lidar
                        WHERE ouest <= :x0 AND sud <= :y0 AND est >= :x1 AND nord >= :y1
                        ORDER BY (est-ouest)*(nord-sud), ouest, sud, est, nord LIMIT 1
                    """), dict(zip(("x0", "y0", "x1", "y1"), bbox))).first()
                    if ligne is None:
                        continue
                    with MemoryFile(bytes(ligne.geotiff)) as mem, mem.open() as ds:
                        grille = _extraire(ds, sol._fenetre_native(ds, bbox),
                                           "IGN LiDAR HD MNT", .5, ligne.acquisition)
                else:
                    grille = _region(session, bbox)
            if grille and grille.sous_emprise(assiette):
                return grille
        except ProgrammingError as exc:
            if getattr(exc.orig, "sqlstate", None) != "42P01":
                raise
            logging.getLogger(__name__).info("Livraison de relief non installée : %s", table)
    return None
