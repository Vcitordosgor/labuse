"""Reprise atomique du manifeste du contrôle VOIRIE-169 (validation avant écriture)."""
import csv
from pathlib import Path

from shapely import from_wkb
from sqlalchemy import text

from labuse.db import session_factory
from labuse.ingestion.voirie_communes import contours_reunion


def reprendre(db):
    with Path(__file__).with_name("voirie_169.csv").open() as fichier:
        manifeste = {int(r["id"]): r for r in csv.DictReader(fichier)}
    if len(manifeste) != 169:
        raise ValueError("Manifeste VOIRIE-169 incomplet")
    contours = contours_reunion(db)
    rows = db.execute(text("""
        SELECT id, commune, ST_AsBinary(geom), md5(ST_AsBinary(geom))
        FROM spatial_layers WHERE id = ANY(:ids) AND kind='voirie'
          AND data_source_id=(SELECT id FROM data_sources WHERE name='BD TOPO IGN')
        ORDER BY id FOR UPDATE
    """), {"ids": list(manifeste)}).all()
    if len(rows) != len(manifeste):
        raise ValueError("Tronçon du manifeste absent")
    changements = []
    for ident, commune, wkb, empreinte in rows:
        fiche = manifeste[ident]
        destination = fiche["nouvelle"]
        if empreinte != fiche["md5_wkb"] or contours.commune(from_wkb(bytes(wkb))) != destination:
            raise ValueError(f"{ident} : géométrie ou destination différente du contrôle")
        if commune == destination:
            continue
        if commune != fiche["ancienne"]:
            raise ValueError(f"{ident} : commune différente du contrôle")
        changements.append({"id": ident, "nom": destination})
    for row in changements:
        doublon = db.scalar(text("""
            SELECT EXISTS (SELECT FROM spatial_layers a JOIN spatial_layers b
              ON b.kind='voirie' AND b.commune=:nom AND b.geom && a.geom AND ST_Equals(a.geom,b.geom)
              WHERE a.id=:id)
        """), row)
        if doublon:
            raise ValueError(f"{row['id']} : doublon déjà correctement rattaché")
    if changements:
        db.execute(text("UPDATE spatial_layers SET commune=:nom WHERE id=:id"), changements)
    return len(changements)


if __name__ == "__main__":
    with session_factory().begin() as db:
        print(reprendre(db), "tronçons réattribués")
