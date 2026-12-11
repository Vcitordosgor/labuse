"""Fenêtre de terrain native pour toute une étude. Altitudes REUN89, coordonnées EPSG:2975."""
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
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


def charger(session, assiette):
    """Privilégier la grille fine sur toute l'assiette. Aucun mélange de sources dans un plan."""
    import httpx
    import rasterio
    from rasterio.io import MemoryFile
    from rasterio.windows import Window, from_bounds
    from labuse.config import get_settings
    from labuse.gabarit import sol

    if session is None or assiette is None or assiette.is_empty:
        return None
    bbox = sol._fenetre(*assiette.bounds, 15)
    x0,y0,x1,y1=bbox
    if (x1-x0)*(y1-y0) > 1024**2:
        return None
    try:
        brut = sol._fetch_wms(*bbox)
        with MemoryFile(brut) as mem, mem.open() as ds:
            fenetre = sol._fenetre_native(ds,bbox)
            if ds.count != 1:
                raise ValueError("Grille altimétrique incompatible")
            grille = _extraire(ds, fenetre, "IGN LiDAR HD MNT", .5)
            if grille.sous_emprise(assiette):
                from sqlalchemy.exc import SQLAlchemyError
                try:
                    with session.begin_nested():
                        grille.acquisition = sol.acquisition(session, *bbox)
                except SQLAlchemyError:
                    grille.acquisition = None
                return grille
    except (OSError, ValueError, httpx.HTTPError):
        logging.getLogger(__name__).info("Fenêtre LiDAR HD indisponible")
    path = Path(get_settings().mnt5m_file)
    if not path.is_file():
        return None
    try:
        with rasterio.open(path) as ds:
            t=ds.tags()
            if (ds.count != 1 or ds.crs is None or ds.crs.to_epsg()!=2975 or ds.res!=(5.,5.)
                    or t.get('SOURCE')!='IGN RGE ALTI' or t.get('VERTICAL_DATUM')!='REUN89'
                    or not t.get('LIVRAISON','').startswith('RGEALTI_2-0_5M_ASC_RGR92UTM40S-REUN89_D974_')):
                return None
            w=from_bounds(*bbox,ds.transform)
            c,r=int(np.floor(w.col_off)),int(np.floor(w.row_off))
            fin_c,fin_r=int(np.ceil(w.col_off+w.width)),int(np.ceil(w.row_off+w.height))
            if c<0 or r<0 or fin_c>ds.width or fin_r>ds.height:
                return None
            grille=_extraire(ds,Window(c,r,fin_c-c,fin_r-r),t['LIVRAISON'],5.)
            return grille if grille.sous_emprise(assiette) else None
    except (OSError,ValueError):
        logging.getLogger(__name__).info("Fond régional indisponible")
        return None

