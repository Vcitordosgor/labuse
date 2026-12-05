"""Actualisation des couches de Saint-Paul et reprise ciblée de la voirie du 05/12.

--reattribuer-voirie ne télécharge que les contours communaux. Les ID, géométries
et attributs IGN restent en place, y compris pour les lignes rattachées à un voisin.
"""
import argparse
import gzip
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from shapely import from_wkb
from sqlalchemy import text

from labuse.connectors.wfs import WfsConnector
from labuse.db import session_factory
from labuse.ingestion import layers_ingest as layers
from labuse.ingestion.run_all import _commune_bbox
from labuse.ingestion.voirie_communes import contours_reunion

OUT = Path("artifacts/audit-versions-fiche-20261205")
# Instant de transaction relevé dans spatial_layers (journal du lot : 24 202 axes).
LOT = """kind='voirie' AND data_source_id=(SELECT id FROM data_sources WHERE name='BD TOPO IGN')
         AND created_at=TIMESTAMPTZ '2026-12-05 11:09:08.811934+04'"""


def reattribuer_voirie(db):
    contours = contours_reunion(db)
    rows = db.execute(text(f"SELECT id, commune, ST_AsBinary(geom) FROM spatial_layers "
                           f"WHERE {LOT} ORDER BY id FOR UPDATE")).all()
    changements = {}
    for ident, ancien, wkb in rows:
        commune = contours.commune(from_wkb(bytes(wkb)))
        if commune != ancien:
            changements[ident] = commune
    if changements:
        rs = db.execute(text(f"""
            UPDATE spatial_layers AS s SET commune = v.nom
            FROM unnest(CAST(:ids AS integer[]), CAST(:noms AS text[])) AS v(id, nom)
            WHERE s.id = v.id AND {LOT}
        """), {"ids": list(changements), "noms": list(changements.values())})
        if rs.rowcount != len(changements):
            raise RuntimeError("Le lot de voirie a changé pendant la reprise")
    return {"lues": len(rows), "reattribuees": len(changements),
            "par_destination": dict(Counter(changements.values()))}


class CompleteWfs(WfsConnector):
    def fetch_layer(self, *args, **kwargs):
        fc = super().fetch_layer(*args, **kwargs)
        if kwargs.get("sort_by") or kwargs.get("start_index"):
            return fc  # ingest_bdtopo pagine déjà par cleabs.
        features = list(fc.get("features", []))
        matched = fc.get("numberMatched", len(features))
        if not str(matched).isdigit():
            return fc
        seen = {f.get("id") for f in features}
        while len(features) < int(matched):
            more = super().fetch_layer(*args, **{**kwargs, "start_index": len(features)})["features"]
            ids = {f.get("id") for f in more}
            if not more or len(ids) != len(more) or ids & seen:
                raise RuntimeError("Pagination WFS incomplète ou dupliquée")
            seen.update(ids)
            features.extend(more)
        if len(features) != int(matched):
            raise RuntimeError("Compte WFS incohérent")
        return {**fc, "features": features}


def actualiser(db, kind, ingest, bbox):
    db.execute(text("SET LOCAL statement_timeout='240s'"))
    db.execute(text("SET LOCAL lock_timeout='10s'"))
    sids = layers._source_ids(db)
    where = "kind=:k AND commune='Saint-Paul'"
    params = {"k": kind}
    if kind == "ens":
        where += " AND data_source_id=:sid"
        params["sid"] = sids["INPN / patrinat — espaces protégés"]

    def snapshot():
        return [dict(row) for row in db.execute(text(
            f"SELECT subtype,name,attrs,data_source_id,ST_AsEWKB(geom)::text geom_wkb "
            f"FROM spatial_layers WHERE {where}"), params).mappings()]

    before = snapshot()
    with gzip.open(OUT / f"{kind}-avant.json.gz", "wt") as backup:
        json.dump(before, backup, ensure_ascii=False)
    db.execute(text(f"DELETE FROM spatial_layers WHERE {where}"), params)
    resultat = ingest(db, bbox, "Saint-Paul", None, sids)
    after = snapshot()
    if before and len(after) < len(before) * .8:
        raise RuntimeError("Baisse de volume supérieure à 20 %")

    def canon(rows):
        return sorted(json.dumps(r, sort_keys=True, ensure_ascii=False) for r in rows)

    change = canon(before) != canon(after)
    if change:
        db.commit()
    else:
        db.rollback()
    # La date de lecture du service avance même lorsque son contenu est identique.
    if kind not in ("batiment", "water", "voirie"):
        sid = next((r["data_source_id"] for r in after if r["data_source_id"]), None)
        if sid is not None:
            db.execute(text("UPDATE data_sources SET last_sync_at=now(),updated_at=now() WHERE id=:i"),
                       {"i": sid})
            db.commit()
    return {"avant": len(before), "apres": len(after), "resultat": resultat,
            "contenu_modifie": change, "statut": "actualisé" if change else "identique au service courant"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reattribuer-voirie", action="store_true")
    args = parser.parse_args()
    with session_factory()() as db:
        if args.reattribuer_voirie:
            resultat = reattribuer_voirie(db)
            db.commit()
            print(json.dumps(resultat, ensure_ascii=False))
            return
        bbox = _commune_bbox(db, "Saint-Paul")
        if not bbox:
            raise RuntimeError("Emprise de Saint-Paul indisponible")
        # Préserver les lignes des communes voisines avant le remplacement communal.
        reattribuer_voirie(db)
        db.commit()

    jobs = [
        ("foret_publique", layers.ingest_foret_publique), ("ocs_ge", layers.ingest_ocsge),
        ("safer", layers.ingest_rpg_agricole), ("ens", layers.ingest_espaces_proteges),
        ("water", lambda *a: layers.ingest_bdtopo(*a, "water", "BDTOPO_V3:surface_hydrographique")),
        ("voirie", lambda *a: layers.ingest_bdtopo(*a, "voirie", "BDTOPO_V3:troncon_de_route")),
        ("batiment", layers.ingest_batiments),
    ]
    OUT.mkdir(exist_ok=True, parents=True)
    report = []
    with patch.object(layers, "WfsConnector", CompleteWfs):
        for kind, ingest in jobs:
            row = {"couche": kind, "perimetre": "Saint-Paul",
                   "debut": datetime.now(timezone.utc).isoformat()}
            with session_factory()() as db:
                try:
                    row.update(actualiser(db, kind, ingest, bbox))
                except Exception as exc:
                    db.rollback()
                    row.update(statut="non remplacé — ancien contenu conservé", erreur=str(exc)[:700])
            row["fin"] = datetime.now(timezone.utc).isoformat()
            report.append(row)
            (OUT / "imports-couches.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
            print(kind, row["statut"], flush=True)


if __name__ == "__main__":
    main()
