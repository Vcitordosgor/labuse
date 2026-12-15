"""Charger une seule fois les contours officiels de La Réunion."""
import json

import httpx
from sqlalchemy import text

from labuse.db import session_factory
from labuse.ingestion.voirie_communes import valider_contours


def charger(db):
    db.execute(text("SELECT pg_advisory_xact_lock(hashtext('labuse.communes_contours'))"))
    db.execute(text("""
        CREATE TABLE IF NOT EXISTS communes_contours (
            code text PRIMARY KEY, nom text NOT NULL,
            geom geometry(MultiPolygon, 4326) NOT NULL CHECK (ST_IsValid(geom) AND NOT ST_IsEmpty(geom)),
            charge_le timestamptz NOT NULL DEFAULT now())
    """))
    codes = set(db.scalars(text("SELECT code FROM communes_contours")))
    if codes:
        if codes != {f"974{i:02}" for i in range(1, 25)}:
            raise RuntimeError("Chargement incomplet des contours communaux")
        return 0
    response = httpx.get("https://geo.api.gouv.fr/departements/974/communes",
                         params={"fields": "nom,code", "format": "geojson", "geometry": "contour"},
                         timeout=60, follow_redirects=True)
    response.raise_for_status()
    features = response.json()["features"]
    valider_contours(features)
    db.execute(text("""
        INSERT INTO communes_contours(code,nom,geom)
        VALUES (:code,:nom,ST_Multi(ST_GeomFromGeoJSON(:geometry)))
    """), [dict(code=f["properties"]["code"], nom=f["properties"]["nom"],
                geometry=json.dumps(f["geometry"])) for f in features])
    return len(features)


if __name__ == "__main__":
    with session_factory().begin() as db:
        print(charger(db), "contours chargés")
