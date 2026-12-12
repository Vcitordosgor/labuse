"""Importer une fenêtre LiDAR native de l’Étude pour un groupe de parcelles contiguës.

Utilisation : python -m scripts.etude_importer_lidar IDU [IDU ...]
Le calcul de faisabilité ne réalise aucun téléchargement ni écriture de relief.
"""
import argparse
import json

from rasterio.io import MemoryFile
from sqlalchemy import text

from labuse.db import session_scope
from labuse.gabarit import sol


def importer(idus):
    with session_scope() as session:
        n, *bounds = session.execute(text("""
            SELECT count(*), ST_XMin(ST_Extent(geom_2975)), ST_YMin(ST_Extent(geom_2975)),
                   ST_XMax(ST_Extent(geom_2975)), ST_YMax(ST_Extent(geom_2975))
            FROM parcels WHERE idu = ANY(:idus)
        """), {"idus": list(set(idus))}).one()
        if n != len(set(idus)) or n == 0:
            raise ValueError("Groupe cadastral incomplet")
        bbox = sol._fenetre(*bounds, 15)
        x0, y0, x1, y1 = bbox
        if (x1-x0)*(y1-y0) > 1024**2:
            raise ValueError("Fenêtre LiDAR trop étendue")
        session.execute(text("""CREATE TABLE IF NOT EXISTS public.etude_fenetres_lidar (
            ouest int, sud int, est int, nord int, geotiff bytea NOT NULL, acquisition jsonb,
            PRIMARY KEY (ouest, sud, est, nord))"""))
        params = dict(zip(("x0", "y0", "x1", "y1"), bbox))
        if session.execute(text("""SELECT 1 FROM public.etude_fenetres_lidar
              WHERE (ouest,sud,est,nord)=(:x0,:y0,:x1,:y1)"""), params).first():
            return
        brut = sol._fetch_wms(*bbox)
        with MemoryFile(brut) as mem, mem.open() as ds:
            fenetre = sol._fenetre_native(ds, bbox)
            if ds.count != 1 or ds.read(1, window=fenetre, masked=True).count() == 0:
                raise ValueError("Aucune maille altimétrique utilisable")
        session.execute(text("""INSERT INTO public.etude_fenetres_lidar VALUES
            (:x0,:y0,:x1,:y1,:brut,CAST(:acquisition AS jsonb)) ON CONFLICT DO NOTHING"""),
            {**params, "brut": brut, "acquisition": json.dumps(sol.acquisition(session, *bbox))})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("idus", nargs="+")
    importer(parser.parse_args().idus)
