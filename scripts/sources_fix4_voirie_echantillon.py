"""SOURCES-FIX-4 lot A — preuve voirie : 50 tronçons de l'ancien contenu absents du nouveau, comparés au
service IGN (WFS Géoplateforme BDTOPO_V3:troncon_de_route), lecture seule.

Tirage reproductible (setseed) parmi les anciennes géométries sans géométrie identique dans le nouveau
contenu ET couvertes à moins de 90 % (à 3 m) par lui — les cas les plus défavorables. Pour chacun, le
service est interrogé sur l'emprise du tronçon + 30 m : part de sa longueur couverte (à 3 m) par les
tronçons publiés aujourd'hui, et date de modification la plus récente rencontrée."""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

from pyproj import Transformer
from shapely import wkt
from shapely.geometry import shape
from shapely.ops import transform, unary_union
from sqlalchemy import text

from labuse.connectors.wfs import WfsConnector
from labuse.db import make_engine

OUT = Path(__file__).resolve().parents[1] / "docs/audit-2026-12/SOURCES-FIX-4/lot-a-nuit"
T = Transformer.from_crs(4326, 2975, always_xy=True).transform


def main() -> int:
    eng = make_engine()
    with eng.connect() as c:
        c.execute(text("SET statement_timeout='120s'"))
        c.execute(text("SELECT setseed(0.4)"))
        rows = c.execute(text("""
            SELECT h, subtype, name, ST_AsText(geom) g, couvert_pct,
                   (SELECT count(*) FROM spatial_layers s WHERE s.kind='voirie'
                      AND ST_DWithin(s.geom, d.geom, 0.0003)) AS nouveaux_a_30m
            FROM _sf4_voirie_disparus d WHERE coalesce(couvert_pct,0) < 90
            ORDER BY random() LIMIT 50""")).mappings().all()
    wfs = WfsConnector("geoplateforme_wfs")
    res = []
    for r in rows:
        g = wkt.loads(r["g"])
        x0, y0, x1, y1 = g.bounds
        m = 0.0003
        fc = wfs.fetch_layer("geoplateforme_wfs", "BDTOPO_V3:troncon_de_route",
                             bbox=(x0 - m, y0 - m, x1 + m, y1 + m), max_features=1000)
        feats = fc.get("features", [])
        g2 = transform(T, g)
        serv = [transform(T, shape(f["geometry"])) for f in feats if f.get("geometry")]
        cov = (g2.intersection(unary_union([s.buffer(3) for s in serv])).length / g2.length * 100
               if serv and g2.length else 0.0)
        proches = [f["properties"] for f in feats if f.get("geometry")
                   and transform(T, shape(f["geometry"])).distance(g2) < 3]
        res.append({
            "md5_geom": r["h"], "nature_ancienne": r["subtype"], "nom": r["name"] or "",
            "longueur_m": round(g2.length), "centre": f"{g.centroid.x:.5f} {g.centroid.y:.5f}",
            "couvert_nouveau_contenu_pct": float(r["couvert_pct"] or 0),
            "troncons_service_emprise": len(serv), "couvert_service_pct": round(cov, 1),
            "nature_service_proche": "|".join(sorted({p.get("nature") or "" for p in proches})),
            "modif_service_max": max((p.get("date_modification") or "" for p in proches), default=""),
            "verdict": ("service = nouveau contenu (retiré/redessiné par l'IGN)"
                        if abs(cov - float(r["couvert_pct"] or 0)) < 5 else "ÉCART service ≠ nouveau contenu"),
        })
        print(json.dumps(res[-1], ensure_ascii=False), flush=True)
    with open(OUT / "voirie-echantillon-50.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(res[0]))
        w.writeheader()
        w.writerows(res)
    ecarts = [x for x in res if x["verdict"].startswith("ÉCART")]
    print("ECARTS", len(ecarts))
    return 1 if ecarts else 0


if __name__ == "__main__":
    sys.exit(main())
