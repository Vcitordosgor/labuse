"""Décision du 30/11/2026 — MESURE avant/après de la correction « recul sur voie selon la largeur réelle »
(calibration partagée Gabarit/Bilan/Étude), Saint-Denis. Lecture SEULE (default_transaction_read_only).

On l'exécute sur le code AVANT (export `git archive` du commit précédent) et sur le code APRÈS, puis
`--comparer A B`. Mesure : Gabarit d'un échantillon tiré au sort (graine fixe) de `--n-gabarit` parcelles par zone touchée (zone
entière si plus petite), Bilan servi des `--n-bilan` premières de chaque échantillon.

    PYTHONPATH=src python scripts/etude_mesure_recul_voie_largeur.py --sortie /tmp/avant.json
    python scripts/etude_mesure_recul_voie_largeur.py --comparer /tmp/avant.json /tmp/apres.json
"""
from __future__ import annotations

import argparse
import json
import random
import statistics as st
import sys

ZONES = ("Ud", "Ui", "Uj", "Um", "Uh", "AUj", "AUm", "AUh", "Udop", "Udp")


def _serial(o):
    return json.loads(json.dumps(o, default=lambda x: getattr(x, "__dict__", str(x)), sort_keys=True))


def mesurer(n_bilan: int, n_gabarit: int) -> dict:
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
    out: dict = {"parcelles": {}}
    with session_scope() as db:
        rows = db.execute(text(
            "SELECT z.idu, z.zone_lib, p.id FROM parcel_zone_plu z JOIN parcels p ON p.idu = z.idu "
            "WHERE z.idu LIKE '97411%' AND z.zone_lib = ANY(:z) ORDER BY z.idu"), {"z": list(ZONES)}).all()
        random.seed("recul-voie-largeur")
        par_zone: dict = {}
        for idu, z, pid in rows:
            par_zone.setdefault(z, []).append((idu, pid))
        bilan, garde = set(), set()
        for z, lst in par_zone.items():
            ech = random.sample(lst, min(n_gabarit, len(lst)))     # échantillon Gabarit par zone (graine fixe)
            garde |= {i for i, _ in ech}
            bilan |= {i for i, _ in ech[:n_bilan]}
        rows = [r for r in rows if r[0] in garde]
        out["population"] = {z: len(lst) for z, lst in par_zone.items()}
        for k, (idu, z, pid) in enumerate(rows):
            rec = {"zone": z}
            try:
                g = build_gabarit_input(db, idu)
                rec["setbacks_route"] = [sb.setbackM for sb in g.input.setbacks if sb.type == "road"] if g else None
                rec["voies_largeur"] = (g.raccordement or {}).get("voies_largeur") if g else None
                rec["gabarit"] = _serial(g) if g else None
            except Exception as exc:  # noqa: BLE001
                db.rollback()
                rec["gabarit"] = f"erreur: {type(exc).__name__}: {exc}"
            if idu in bilan:
                try:
                    b, info = compute_bilan_servi(db, pid)
                    rec["bilan"] = _serial({"bilan": b, "info": info})
                except Exception as exc:  # noqa: BLE001
                    db.rollback()
                    rec["bilan"] = f"erreur: {type(exc).__name__}: {exc}"
            out["parcelles"][idu] = rec
            if k % 500 == 0:
                print(f"{k}/{len(rows)}", file=sys.stderr, flush=True)
        db.rollback()
    return out


def comparer(pa: str, pb: str) -> dict:
    A, B = json.load(open(pa)), json.load(open(pb))
    res: dict = {"population": A.get("population"), "zones": {}}
    for idu, ra in A["parcelles"].items():
        rb = B["parcelles"].get(idu) or {}
        z = res["zones"].setdefault(ra["zone"], {"parcelles": 0, "gabarit_change": 0, "setbacks_route_change": 0,
                                                 "reculs_apres": {}, "largeur_connue": 0, "bilans": 0,
                                                 "bilans_change": 0, "ca_rel": [], "verdict_cat_change": 0})
        z["parcelles"] += 1
        if ra.get("gabarit") != rb.get("gabarit"):
            z["gabarit_change"] += 1
        if ra.get("setbacks_route") != rb.get("setbacks_route"):
            z["setbacks_route_change"] += 1
        for r in rb.get("setbacks_route") or []:
            z["reculs_apres"][str(r)] = z["reculs_apres"].get(str(r), 0) + 1
        z["largeur_connue"] += sum(1 for v in rb.get("voies_largeur") or [] if v.get("largeur_m") is not None)
        ba, bb = ra.get("bilan"), rb.get("bilan")
        if isinstance(ba, dict) and isinstance(bb, dict) and isinstance(ba.get("bilan"), dict):
            z["bilans"] += 1
            if ba != bb:
                z["bilans_change"] += 1
                a = (ba["bilan"].get("ca") or {}).get("central")
                b = ((bb.get("bilan") or {}).get("ca") or {}).get("central")
                if isinstance(a, (int, float)) and isinstance(b, (int, float)) and a:
                    z["ca_rel"].append(round((b - a) / a * 100, 1))
                va = str(ba["bilan"].get("verdict")).split("—")[0]
                vb = str((bb.get("bilan") or {}).get("verdict")).split("—")[0]
                z["verdict_cat_change"] += va != vb
    for z in res["zones"].values():
        c = z.pop("ca_rel")
        z["ca_central_median_pct"] = st.median(c) if c else None
        z["ca_central_min_max_pct"] = [min(c), max(c)] if c else None
    return res


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sortie")
    ap.add_argument("--n-bilan", type=int, default=40)
    ap.add_argument("--n-gabarit", type=int, default=250)
    ap.add_argument("--comparer", nargs=2)
    a = ap.parse_args(argv)
    if a.comparer:
        print(json.dumps(comparer(*a.comparer), ensure_ascii=False, indent=1))
        return 0
    json.dump(mesurer(a.n_bilan, a.n_gabarit), open(a.sortie, "w"), ensure_ascii=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
