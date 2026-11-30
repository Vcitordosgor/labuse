"""CORRECTION-4 — la garde « parcelle introuvable » répond 404 AVANT tout calcul pour une référence absente
du cadastre. Les tests qui exercent une route à IDU sur la base de test (`labuse_test`, cadastre vide ou
partiel) doivent donc d'abord y poser leur parcelle : `parcelles_test(...)` l'insère si elle manque et ne
retire, à la sortie, que celles qu'il a lui-même insérées."""
from __future__ import annotations

from contextlib import contextmanager

from sqlalchemy import text

_WKT = "POLYGON((55.46 -20.9,55.461 -20.9,55.461 -20.901,55.46 -20.901,55.46 -20.9))"


@contextmanager
def parcelles_test(*idus: str, commune: str = "X"):
    from labuse.db import session_scope
    posees: list[str] = []
    with session_scope() as s:
        for idu in idus:
            if s.execute(text("SELECT 1 FROM parcels WHERE idu = :i"), {"i": idu}).first():
                continue
            s.execute(text(
                "INSERT INTO parcels (idu, commune, section, numero, geom, geom_2975, surface_m2, centroid, bbox) "
                "VALUES (:i, :c, :sec, :num, ST_GeomFromText(:w,4326), ST_Transform(ST_GeomFromText(:w,4326),2975),"
                " 800, ST_Centroid(ST_GeomFromText(:w,4326)), ST_Envelope(ST_GeomFromText(:w,4326)))"),
                {"i": idu, "c": commune, "sec": idu[8:10], "num": idu[10:14], "w": _WKT})
            posees.append(idu)
        s.commit()
    try:
        yield
    finally:
        if posees:
            with session_scope() as s:
                s.execute(text("DELETE FROM parcels WHERE idu = ANY(:i)"), {"i": posees})
                s.commit()
