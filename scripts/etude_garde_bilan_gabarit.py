"""ETUDE-REPRISE-1 — GARDE : le Bilan et le Gabarit ne bougent pas quand l'Étude de faisabilité change.

Calcule, EN LECTURE SEULE (default_transaction_read_only sur toute connexion), le Bilan servi
(`faisabilite.bilan.compute_bilan_servi`) et l'entrée du Gabarit (`gabarit.builder.build_gabarit_input`)
sur 3 témoins fixes + un échantillon tiré au sort (graine fixe) de parcelles U/AU de 300 à 5 000 m², et
écrit le tout en JSON. On l'exécute deux fois — code de départ (export `git archive` du commit de départ
dans un dossier temporaire) et code courant — puis `--comparer A.json B.json` compte les différences.

    PYTHONPATH=src python scripts/etude_garde_bilan_gabarit.py --sortie /tmp/apres.json [--n 200]
    python scripts/etude_garde_bilan_gabarit.py --comparer /tmp/avant.json /tmp/apres.json
"""
from __future__ import annotations

import argparse
import json
import random
import sys

TEMOINS = ["97413000DE2314", "97414000HE0354", "97416000ER0425"]


def _serial(o):
    return json.loads(json.dumps(o, default=lambda x: getattr(x, "__dict__", str(x)), sort_keys=True))


def mesurer(n: int) -> dict:
    from sqlalchemy import event, text
    from sqlalchemy.engine import Engine

    @event.listens_for(Engine, "connect")
    def _ro(dbapi_conn, _rec):  # noqa: ANN001
        cur = dbapi_conn.cursor()
        cur.execute("SET default_transaction_read_only = on")
        cur.close()
        dbapi_conn.commit()

    from labuse.db import session_scope
    from labuse.faisabilite.bilan import compute_bilan_servi
    from labuse.gabarit.builder import build_gabarit_input
    out: dict = {}
    with session_scope() as db:
        pool = [r[0] for r in db.execute(text(
            "SELECT p.idu FROM parcels p JOIN parcel_zone_plu z ON z.idu = p.idu "
            "WHERE z.zone_fam IN ('U','AU') AND p.surface_m2 BETWEEN 300 AND 5000 ORDER BY p.idu"))]
        random.seed("etude-reprise-1")
        idus = TEMOINS + random.sample(pool, n)
        ids = dict(db.execute(text("SELECT idu, id FROM parcels WHERE idu = ANY(:i)"), {"i": idus}).all())
        for idu in idus:
            rec = {}
            try:
                b, info = compute_bilan_servi(db, ids[idu])
                rec["bilan"] = _serial({"bilan": b, "info": info})
            except Exception as exc:  # noqa: BLE001
                db.rollback()
                rec["bilan"] = f"erreur: {type(exc).__name__}: {exc}"
            try:
                rec["gabarit"] = _serial(build_gabarit_input(db, idu))
            except Exception as exc:  # noqa: BLE001
                db.rollback()
                rec["gabarit"] = f"erreur: {type(exc).__name__}: {exc}"
            out[idu] = rec
        db.rollback()
    return out


def ecarts(a, b, chemin="") -> list:
    if isinstance(a, dict) and isinstance(b, dict):
        r = []
        for k in sorted(set(a) | set(b)):
            r += ecarts(a.get(k), b.get(k), f"{chemin}.{k}")
        return r
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        r = []
        for i, (x, y) in enumerate(zip(a, b)):
            r += ecarts(x, y, f"{chemin}[{i}]")
        return r
    return [] if a == b else [(chemin, a, b)]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sortie")
    ap.add_argument("--n", type=int, default=200)
    ap.add_argument("--comparer", nargs=2)
    a = ap.parse_args(argv)
    if a.comparer:
        x, y = (json.load(open(p)) for p in a.comparer)
        diff = ecarts(x, y)
        for c, u, v in diff[:40]:
            print(c, "|", str(u)[:120], "→", str(v)[:120])
        print(f"{len(x)} parcelles, {len(diff)} différence(s)")
        return 1 if diff else 0
    res = mesurer(a.n)
    with open(a.sortie, "w") as f:
        json.dump(res, f, ensure_ascii=False, sort_keys=True)
    print(f"{len(res)} parcelles → {a.sortie}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
