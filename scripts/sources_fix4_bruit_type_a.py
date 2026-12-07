"""SOURCES-FIX-4 (décision Vic 07/12/2026, point 3) — recharge les cartes de bruit stratégiques sur la base du
MAC : type C 2022 (aligné sur la prod) + type A Lden (nouveau, seule couche CBS qui atteint l'Entre-Deux).

Une transaction : sauvegarde de la couche, `ingest_bruit_cartes` (code de la branche), comptes par
sous-type et communes couvertes (kind entier, contour réel) avant/après. Les sous-types 2017 (rn/rd/vc ×
lden/ln, WFS Carmen) disparaissent par construction : la garde par sous-type est donc levée pour CETTE
transaction (geste couvert par la décision), mais le script refuse lui-même si le kind entier perd une
commune. --essai : tout est annulé à la fin."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys

from sqlalchemy import text
from sqlalchemy.orm import Session

COMMUNES_KIND = """SELECT c.commune FROM (SELECT commune, ST_Transform(ST_BuildArea(geom_3857), 2975) g
  FROM mvt_communes) c WHERE EXISTS (SELECT 1 FROM spatial_layers s WHERE s.kind = 'bruit_carte'
  AND ST_Intersects(s.geom_2975, c.g)) ORDER BY 1"""


def etat(s):
    return {"sous_types": dict(s.execute(text(
                "SELECT subtype, count(*) FROM spatial_layers WHERE kind='bruit_carte' GROUP BY 1")).all()),
            "communes": [r[0] for r in s.execute(text(COMMUNES_KIND))]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--essai", action="store_true")
    ap.add_argument("--sortie", required=True)
    a = ap.parse_args()
    from labuse.db import make_engine
    from labuse.ingestion import bruit_cartes
    eng = make_engine()
    if "localhost" not in str(eng.url):
        sys.exit("refusé : base non locale")
    rapport = {}
    with Session(eng) as s:
        s.execute(text("SET LOCAL statement_timeout = '1800s'"))
        s.execute(text("SET LOCAL lock_timeout = '30s'"))
        s.connection().info["couverture_baisse_autorisee"] = True
        rapport["avant"] = etat(s)
        if not a.essai:
            bak = "spatial_layers_bak_sourcesfix4_bruit__" + dt.datetime.now().strftime("%Y%m%d_%H%M%S")
            s.execute(text(f"CREATE TABLE {bak} AS SELECT * FROM spatial_layers WHERE kind='bruit_carte'"))
            rapport["sauvegarde"] = bak
        rapport["charge"] = bruit_cartes.ingest_bruit_cartes(s)
        rapport["apres"] = etat(s)
        perdues = sorted(set(rapport["avant"]["communes"]) - set(rapport["apres"]["communes"]))
        rapport["communes_perdues"] = perdues
        rapport["communes_gagnees"] = sorted(set(rapport["apres"]["communes"]) - set(rapport["avant"]["communes"]))
        if a.essai or perdues:
            s.rollback()
        else:
            s.execute(text("UPDATE data_sources SET source_millesime = 'CBS 2022 (types A Lden et C) · data.gouv Cerema', "
                           "last_sync_at = now() WHERE name = :n"), {"n": bruit_cartes.SOURCE_NAME})
            s.commit()
    json.dump(rapport, open(a.sortie, "w"), ensure_ascii=False, indent=1, default=str)
    etat_final = "essai annulé" if a.essai else ("REFUSÉ (commune perdue)" if perdues else "APPLIQUÉ")
    print(f"{etat_final} · {rapport['charge']} · communes {len(rapport['avant']['communes'])} → "
          f"{len(rapport['apres']['communes'])} · gagnées {rapport['communes_gagnees']} · perdues {perdues}")


if __name__ == "__main__":
    main()
