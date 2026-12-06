"""SOURCES-FIX-4 lot B — applique le catalogue (seed) sur la base du MAC, avec preuve avant/après.

  --essai     : seed dans une transaction ANNULÉE, écrit le diff colonne par colonne (aucune écriture)
  --appliquer : sauvegarde data_sources (data_sources_bak_sourcesfix4_lotb__AAAAMMJJ_HHMMSS), seed, commit,
                écrit le même diff.
Jamais en prod (la prod passe par la PAUSE finale)."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys

from sqlalchemy import text
from sqlalchemy.orm import Session

COLS_EXCLUES = {"updated_at"}


def instantane(s):
    rows = s.execute(text("SELECT * FROM data_sources ORDER BY id")).mappings().all()
    return {r["id"]: {k: (str(v) if v is not None else None) for k, v in r.items() if k not in COLS_EXCLUES}
            for r in rows}


def diff(a, b):
    out = []
    for i in sorted(set(a) | set(b)):
        ra, rb = a.get(i), b.get(i)
        if ra is None or rb is None:
            out.append({"id": i, "nom": (ra or rb).get("name"), "colonne": "*",
                        "avant": "absente" if ra is None else "présente",
                        "apres": "absente" if rb is None else "présente"})
            continue
        for k in sorted(set(ra) | set(rb)):
            if ra.get(k) != rb.get(k):
                out.append({"id": i, "nom": rb.get("name"), "colonne": k, "avant": ra.get(k), "apres": rb.get(k)})
    return out


def main():
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--essai", action="store_true")
    g.add_argument("--appliquer", action="store_true")
    ap.add_argument("--sortie", required=True)
    a = ap.parse_args()
    from labuse.db import make_engine
    from labuse.ingestion import seed_sources
    eng = make_engine()
    if "localhost" not in str(eng.url) and "127.0.0.1" not in str(eng.url):
        sys.exit("refusé : base non locale")
    with Session(eng) as s:
        s.execute(text("SET LOCAL statement_timeout = '120s'"))
        s.execute(text("SET LOCAL lock_timeout = '10s'"))
        avant = instantane(s)
        bak = None
        if a.appliquer:
            bak = "data_sources_bak_sourcesfix4_lotb__" + dt.datetime.now().strftime("%Y%m%d_%H%M%S")
            s.execute(text(f"CREATE TABLE {bak} AS TABLE data_sources"))
        n = seed_sources.seed(s)
        s.flush()
        apres = instantane(s)
        d = diff(avant, apres)
        if a.appliquer:
            s.commit()
        else:
            s.rollback()
    json.dump({"mode": "appliquer" if a.appliquer else "essai", "sauvegarde": bak, "sources": n,
               "changements": d}, open(a.sortie, "w"), ensure_ascii=False, indent=1)
    print(f"{'APPLIQUÉ' if a.appliquer else 'essai annulé'} · {n} sources · {len(d)} changements · "
          f"{len({x['id'] for x in d})} lignes · sauvegarde {bak}")


if __name__ == "__main__":
    main()
