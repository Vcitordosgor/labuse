"""ETUDE-REPRISE-2 — MESURE SEULEMENT (rien n'est appliqué) : recul sur voie de la zone Ud de Saint-Denis.

Le YAML partagé sert 3 m (« voies de moins de 3,50 m ») ; l'article Ud.6 (p. 40) dit 4 m pour les voies de
moins de 12 m. Ce script calcule, EN LECTURE SEULE (default_transaction_read_only sur toute connexion),
le Gabarit (`build_gabarit_input`) et le Bilan servi (`compute_bilan_servi`) de parcelles Ud, tels quels
(`--variante actuel`) ou avec le recul sur voie Ud porté à 4 m EN MÉMOIRE (`--variante ud6_4m`, le fichier
YAML n'est pas modifié). `--comparer A B` résume les écarts.

    PYTHONPATH=src python scripts/etude_mesure_ud6.py --variante actuel --sortie /tmp/a.json [--toutes]
    PYTHONPATH=src python scripts/etude_mesure_ud6.py --variante ud6_4m --sortie /tmp/b.json [--toutes]
    python scripts/etude_mesure_ud6.py --comparer /tmp/a.json /tmp/b.json
"""
from __future__ import annotations

import argparse
import json
import random
import sys
import time


def _serial(o):
    return json.loads(json.dumps(o, default=lambda x: getattr(x, "__dict__", str(x)), sort_keys=True))


def _patch_ud_4m() -> None:
    from labuse.plu import destinations as d
    doc = d._doc("97411")
    voie = doc["zones"]["Ud"]["regles"]["retraits"]["voie"]
    assert voie["min_m"] == 3, voie
    voie["min_m"] = 4
    voie["citation"] = ("Voies et emprises publiques de moins de 12 m : les constructions seront implantées à "
                        "4 m minimum de l'alignement.")


def mesurer(variante: str, toutes: bool, n: int, garde_seule: bool) -> dict:
    from sqlalchemy import event, text
    from sqlalchemy.engine import Engine

    @event.listens_for(Engine, "connect")
    def _ro(dbapi_conn, _rec):  # noqa: ANN001
        cur = dbapi_conn.cursor()
        cur.execute("SET default_transaction_read_only = on")
        cur.close()
        dbapi_conn.commit()

    if variante == "ud6_4m":
        _patch_ud_4m()
    from labuse.db import session_scope
    from labuse.faisabilite.bilan import compute_bilan_servi
    from labuse.gabarit.builder import build_gabarit_input
    out: dict = {"variante": variante, "parcelles": {}}
    with session_scope() as db:
        ud = [r[0] for r in db.execute(text(
            "SELECT z.idu FROM parcel_zone_plu z WHERE z.idu LIKE '97411%' AND z.zone_lib = 'Ud' ORDER BY 1"))]
        out["ud_total"] = len(ud)
        # bilans de garde (même tirage que scripts/etude_garde_bilan_gabarit.py) : lesquels sont en Ud ?
        pool = [r[0] for r in db.execute(text(
            "SELECT p.idu FROM parcels p JOIN parcel_zone_plu z ON z.idu = p.idu "
            "WHERE z.zone_fam IN ('U','AU') AND p.surface_m2 BETWEEN 300 AND 5000 ORDER BY p.idu"))]
        random.seed("etude-reprise-1")
        garde = ["97413000DE2314", "97414000HE0354", "97416000ER0425"] + random.sample(pool, 200)
        sud = set(ud)
        out["garde_ud"] = [i for i in garde if i in sud]
        if garde_seule:
            idus = out["garde_ud"]
        elif toutes:
            idus = ud
        else:
            random.seed("etude-reprise-2-ud")
            idus = sorted(set(out["garde_ud"]) | set(random.sample(ud, min(n, len(ud)))))
        ids = dict(db.execute(text("SELECT idu, id FROM parcels WHERE idu = ANY(:i)"), {"i": idus}).all())
        t0 = time.time()
        for k, idu in enumerate(idus):
            rec = {}
            try:
                rec["gabarit"] = _serial(build_gabarit_input(db, idu))
            except Exception as exc:  # noqa: BLE001
                db.rollback()
                rec["gabarit"] = f"erreur: {type(exc).__name__}: {exc}"
            if idu in out["garde_ud"] or not toutes:
                try:
                    b, info = compute_bilan_servi(db, ids[idu])
                    rec["bilan"] = _serial({"bilan": b, "info": info})
                except Exception as exc:  # noqa: BLE001
                    db.rollback()
                    rec["bilan"] = f"erreur: {type(exc).__name__}: {exc}"
            out["parcelles"][idu] = rec
            if k % 100 == 0:
                print(f"{k}/{len(idus)} {time.time() - t0:.0f}s", file=sys.stderr, flush=True)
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


def comparer(pa: str, pb: str) -> dict:
    A, B = json.load(open(pa)), json.load(open(pb))
    res = {"ud_total": A["ud_total"], "garde_ud": A["garde_ud"], "mesurees": len(A["parcelles"]),
           "gabarit_change": 0, "bilan_change": 0, "champs": {}, "exemples": {}}
    for idu, ra in A["parcelles"].items():
        rb = B["parcelles"].get(idu) or {}
        for cle in ("gabarit", "bilan"):
            if cle not in ra:
                continue
            e = ecarts(ra.get(cle), rb.get(cle))
            if e:
                res[f"{cle}_change"] += 1
                for ch, x, y in e:
                    c = f"{cle}{ch}"
                    res["champs"][c] = res["champs"].get(c, 0) + 1
                    res["exemples"].setdefault(c, []).append((idu, x, y)) if len(res["exemples"].get(c, [])) < 3 else None
    res["champs"] = dict(sorted(res["champs"].items(), key=lambda kv: -kv[1])[:60])
    return res


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--variante", choices=["actuel", "ud6_4m"])
    ap.add_argument("--sortie")
    ap.add_argument("--toutes", action="store_true")
    ap.add_argument("--garde-seule", action="store_true")
    ap.add_argument("--n", type=int, default=200)
    ap.add_argument("--comparer", nargs=2)
    a = ap.parse_args(argv)
    if a.comparer:
        print(json.dumps(comparer(*a.comparer), ensure_ascii=False, indent=1, default=str))
        return 0
    res = mesurer(a.variante, a.toutes, a.n, a.garde_seule)
    json.dump(res, open(a.sortie, "w"), ensure_ascii=False)
    print(f"{len(res['parcelles'])} parcelles, garde Ud = {len(res['garde_ud'])}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
