#!/usr/bin/env python3
"""Décision C6-D1 — MESURE SEULEMENT (rien n'est appliqué) : bilans des parcelles U5 de Saint-Joseph
(zones U5, U5cv, U5cvd, U5ma, U5ru, U5vi) AVANT / APRÈS l'ajout de Saint-Joseph (97412) à la liste fermée
`gabarit.builder.EGOUT_NIVEAU_COMMUNES` (recul H/2 mesuré à l'égout, niveau par niveau). L'ajout n'est
fait que dans le processus de mesure ; base en lecture seule.

  PYTHONPATH=src python scripts/mesure_c6d1_u5.py calcul --mode avant   # et --mode apres (en parallèle)
  PYTHONPATH=src python scripts/mesure_c6d1_u5.py compare
Sortie : docs/audit-2026-11/decisions/c6d1_u5_{avant,apres}.json, c6d1_u5.json, c6d1_u5.md.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.orm import Session

sys.path.insert(0, "scripts")
from correction2_mesure import q_v20, ro_engine  # noqa: E402

SORTIE = Path("docs/audit-2026-11/decisions")
TEMOIN = "97412000AM0852"


def _resume(b, info) -> dict:
    bl = b or {}
    cf = bl.get("charge_fonciere") or {}
    calc = bl.get("calc") or {}
    return {"cf_central": cf.get("central") if isinstance(cf, dict) else None,
            "cf_bas": cf.get("bas") if isinstance(cf, dict) else None,
            "cf_haut": cf.get("haut") if isinstance(cf, dict) else None,
            "ca": (bl.get("ca") or {}).get("central") if isinstance(bl.get("ca"), dict) else None,
            "sdp": calc.get("sdp"), "verdict": bl.get("verdict") if isinstance(bl.get("verdict"), str) else None}


def calcul(mode: str) -> None:
    from labuse.faisabilite.bilan import compute_bilan_servi
    if mode == "apres":
        from labuse.gabarit import builder
        builder.EGOUT_NIVEAU_COMMUNES.add("97412")
    out = {}
    with Session(ro_engine()) as db:
        db.execute(text("SET statement_timeout = 0"))
        q = q_v20(db)
        rows = db.execute(text(
            "SELECT p.idu, p.id, z.zone_lib FROM parcels p JOIN parcel_zone_plu z ON z.idu = p.idu "
            "WHERE p.idu LIKE '97412%' AND z.zone_lib LIKE 'U5%' ORDER BY p.idu")).all()
        for k, (idu, pid, zone) in enumerate(rows, 1):
            try:
                b, info = compute_bilan_servi(db, pid)
                b = json.loads(json.dumps(b, default=lambda o: getattr(o, "__dict__", str(o))))
                out[idu] = {"zone": zone, **_resume(b, info)}
            except Exception as exc:  # noqa: BLE001
                db.rollback()
                out[idu] = {"zone": zone, "erreur": f"{type(exc).__name__}: {exc}"}
            if k % 500 == 0:
                print(f"  {mode} {k}/{len(rows)}", flush=True)
    SORTIE.mkdir(parents=True, exist_ok=True)
    (SORTIE / f"c6d1_u5_{mode}.json").write_text(json.dumps(
        {"q_v20": [int(q[0]), int(q[1])], "bilans": out}, ensure_ascii=False, default=str), encoding="utf-8")
    print(f"✓ {mode} : {len(out)} parcelles U5")


def compare() -> None:
    a = json.loads((SORTIE / "c6d1_u5_avant.json").read_text())["bilans"]
    b = json.loads((SORTIE / "c6d1_u5_apres.json").read_text())["bilans"]
    lignes, par_zone = [], {}
    for idu in a:
        x, y = a[idu], b.get(idu, {})
        ch = {k: (x.get(k), y.get(k)) for k in ("cf_central", "cf_bas", "cf_haut", "ca", "sdp", "verdict")
              if x.get(k) != y.get(k)}
        z = par_zone.setdefault(x["zone"], {"n": 0, "changent": 0, "hausse_cf": 0, "baisse_cf": 0,
                                            "somme_ecart_cf": 0})
        z["n"] += 1
        if ch:
            z["changent"] += 1
            d = (y.get("cf_central") or 0) - (x.get("cf_central") or 0)
            z["hausse_cf" if d > 0 else "baisse_cf"] += 1 if d else 0
            z["somme_ecart_cf"] += d
            lignes.append({"idu": idu, "zone": x["zone"], "avant": x, "apres": y, "ecart_cf_central": d})
    lignes.sort(key=lambda l: -abs(l["ecart_cf_central"]))
    (SORTIE / "c6d1_u5.json").write_text(json.dumps({"par_zone": par_zone, "n_changent": len(lignes),
                                                     "lignes": lignes, "temoin": {"avant": a.get(TEMOIN),
                                                                                  "apres": b.get(TEMOIN)}},
                                                    ensure_ascii=False, indent=1, default=str))
    md = ["| Zone | parcelles | bilans qui changent | charge foncière en hausse | en baisse | somme des écarts (€, central) |",
          "|---|---:|---:|---:|---:|---:|"]
    for zn, z in sorted(par_zone.items()):
        md.append(f"| {zn} | {z['n']} | {z['changent']} | {z['hausse_cf']} | {z['baisse_cf']} | {z['somme_ecart_cf']:,} |")
    md += ["", "Les 20 plus grands écarts :", "",
           "| Parcelle | zone | SDP avant → après (m²) | charge foncière centrale avant → après (€) | écart (€) |",
           "|---|---|---|---|---:|"]
    for l in lignes[:20]:
        md.append(f"| {l['idu']} | {l['zone']} | {l['avant'].get('sdp')} → {l['apres'].get('sdp')} | "
                  f"{l['avant'].get('cf_central')} → {l['apres'].get('cf_central')} | {l['ecart_cf_central']:,} |")
    (SORTIE / "c6d1_u5.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md[:10]))
    print(f"témoin {TEMOIN} : {a.get(TEMOIN)} → {b.get(TEMOIN)}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["calcul", "compare"])
    ap.add_argument("--mode", choices=["avant", "apres"])
    x = ap.parse_args()
    calcul(x.mode) if x.action == "calcul" else compare()
