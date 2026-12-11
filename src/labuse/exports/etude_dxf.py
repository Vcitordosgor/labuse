"""Fichier de travail 2D DXF R12. Une polyligne par anneau, un calque par objet et niveau."""
from __future__ import annotations

import re
from math import isfinite

from shapely.geometry import shape

from labuse.gabarit._geom import to_metric
from labuse.implantation.niveaux import ETAGE


def _lignes(g):
    if g.is_empty:
        return
    if g.geom_type == "Polygon":
        yield g.exterior, True
        for ring in g.interiors:
            yield ring, True
    elif g.geom_type in {"LineString", "LinearRing"}:
        yield g, g.is_ring
    else:
        for part in getattr(g, "geoms", ()):
            yield from _lignes(part)


def dxf(payload: dict, ref: str) -> bytes:
    revision = payload.get("revision_id") or ""
    if not re.fullmatch(r"ER-[a-f0-9]{32}", revision):
        raise ValueError("Révision figée requise.")
    v = next((v for v in payload.get("variantes") or [] if not v.get("absente") and v["ref"] == ref), None)
    if not v or not v.get("modele_niveaux"):
        raise ValueError("Cette version ne possède pas de plans par niveau.")
    objets = []
    site = [f for f in v["geojson"]["features"] if f["properties"]["kind"] not in ETAGE]
    for f in site + v["modele_niveaux"]["objets"]:
        props = f.get("properties") or {}
        k = props.get("kind")
        if not k or k == "dalle":
            continue
        niveau = props.get("niveau")
        niveau = "SITE" if niveau is None else ("SS" + str(-niveau) if niveau < 0 else f"N{niveau:02d}")
        nom = "_".join(filter(None, (niveau, k, props.get("type_logement"))))
        calque = re.sub("[^A-Z0-9_-]", "_", nom.upper())[:31]
        for ligne, ferme in _lignes(to_metric(shape(f["geometry"]))):
            pts = list(ligne.coords)
            if ferme and pts[0] == pts[-1]:
                pts.pop()
            if len(pts) < (3 if ferme else 2) or not all(isfinite(q) for xy in pts for q in xy):
                raise ValueError("Contour invalide dans cette révision.")
            objets.append((calque, pts, ferme))
    if not objets:
        raise ValueError("Aucune géométrie à transmettre.")
    seq = []

    def pair(code, value):
        seq.extend((str(code), str(value)))

    pair(999, f"LABUSE {revision} {ref} / RGR92 UTM 40S EPSG:2975 / metres / esquisse 2D")
    pair(0, "SECTION")
    pair(2, "HEADER")
    pair(9, "$ACADVER")
    pair(1, "AC1009")
    pair(0, "ENDSEC")
    pair(0, "SECTION")
    pair(2, "TABLES")
    pair(0, "TABLE")
    pair(2, "LAYER")
    calques = sorted({"0"} | {c for c, _, _ in objets})
    pair(70, len(calques))
    for c in calques:
        pair(0, "LAYER")
        pair(2, c)
        pair(70, 0)
        pair(62, 1 if "PPR_ROUGE" in c else 3 if "MODULE" in c else 7)
        pair(6, "CONTINUOUS")
    pair(0, "ENDTAB")
    pair(0, "ENDSEC")
    pair(0, "SECTION")
    pair(2, "ENTITIES")
    for c, pts, ferme in objets:
        pair(0, "POLYLINE")
        pair(8, c)
        pair(66, 1)
        for code in (10, 20, 30):
            pair(code, 0)
        pair(70, int(ferme))
        for x, y, *_ in pts:
            pair(0, "VERTEX")
            pair(8, c)
            pair(10, f"{x:.4f}")
            pair(20, f"{y:.4f}")
            pair(30, 0)
        pair(0, "SEQEND")
        pair(8, c)
    pair(0, "ENDSEC")
    pair(0, "EOF")
    return ("\r\n".join(seq) + "\r\n").encode("ascii")
