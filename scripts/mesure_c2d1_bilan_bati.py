#!/usr/bin/env python3
"""Décision C2-D1 — MESURE SEULEMENT (rien n'est appliqué) : les 203 bilans de garde, à l'euro, avec le
bâti retranché par le Bilan (`faisabilite/residuel._BATI_ASSIETTE`) compté tel qu'aujourd'hui (SOMME des
empreintes BD TOPO, doublons compris) puis compté en UNION (même règle que `bati.emprise_bati_bdtopo_m2`).
La règle « union » n'est injectée que dans ce processus ; base en lecture seule.

  PYTHONPATH=src python scripts/mesure_c2d1_bilan_bati.py
Sortie : docs/audit-2026-11/decisions/c2d1_bilans.json + .md (tableau à l'euro).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.orm import Session

sys.path.insert(0, "scripts")
from correction2_mesure import m_bilans, q_v20, ro_engine  # noqa: E402

from labuse.faisabilite import residuel  # noqa: E402

SORTIE = Path("docs/audit-2026-11/decisions")
UNION = text(str(residuel._BATI_ASSIETTE).replace(
    "SELECT COALESCE(SUM(ST_Area(ST_Intersection(ST_MakeValid(b.geom_2975), a.a))), 0.0)",
    "SELECT COALESCE(ST_Area(ST_Union(ST_Intersection(ST_MakeValid(b.geom_2975), a.a))), 0.0)"))
assert str(UNION) != str(residuel._BATI_ASSIETTE), "motif SUM introuvable"


def _cf(b) -> dict:
    if isinstance(b, str):
        return {"erreur": b}
    bl = b.get("bilan") or {}
    cf = bl.get("charge_fonciere") or {}
    calc = bl.get("calc") or {}
    return {"charge_fonciere": cf.get("central") if isinstance(cf, dict) else cf,
            "cf_bas": cf.get("bas") if isinstance(cf, dict) else None,
            "cf_haut": cf.get("haut") if isinstance(cf, dict) else None,
            "ca": (bl.get("ca") or {}).get("central") if isinstance(bl.get("ca"), dict) else bl.get("ca"),
            "sdp": calc.get("sdp"),
            "verdict": bl.get("verdict") if isinstance(bl.get("verdict"), str) else json.dumps(bl.get("verdict"))}


def _bati(db, idu) -> tuple[float, float]:
    pid = db.execute(text("SELECT id FROM parcels WHERE idu=:i"), {"i": idu}).scalar()
    from labuse.faisabilite.db import _layer_params
    z = _layer_params("zonage_plu_gpu")
    p = {"pid": pid, "zkind": z.get("spatial_kind", "plu_gpu_zone"),
         "uau_fams": list(z.get("positive_prefixes", ["U", "AU"]))}
    return (float(db.execute(residuel._BATI_ASSIETTE, p).scalar() or 0),
            float(db.execute(UNION, p).scalar() or 0))


def main() -> int:
    SORTIE.mkdir(parents=True, exist_ok=True)
    with Session(ro_engine()) as db:
        db.execute(text("SET statement_timeout = 0"))
        q0 = q_v20(db)
        avant = m_bilans(db, 200)
        bati = {i: _bati(db, i) for i in avant}
    orig = residuel._BATI_ASSIETTE
    residuel._BATI_ASSIETTE = UNION
    try:
        with Session(ro_engine()) as db:
            db.execute(text("SET statement_timeout = 0"))
            apres = m_bilans(db, 200)
            q1 = q_v20(db)
    finally:
        residuel._BATI_ASSIETTE = orig
    lignes = []
    for i in avant:
        a, b = _cf(avant[i]), _cf(apres[i])
        lignes.append({"idu": i, "bati_somme_m2": round(bati[i][0], 1), "bati_union_m2": round(bati[i][1], 1),
                       "avant": a, "apres": b, "change": a != b})
    out = {"q_v20": [list(map(int, q0)), list(map(int, q1))], "n": len(lignes),
           "n_bati_double": sum(1 for l in lignes if l["bati_somme_m2"] - l["bati_union_m2"] > 0.5),
           "n_bilans_changent": sum(1 for l in lignes if l["change"]), "lignes": lignes}
    (SORTIE / "c2d1_bilans.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str),
                                             encoding="utf-8")
    md = ["| Parcelle | bâti compté (somme) m² | bâti réel (union) m² | charge foncière avant € | après € | écart € | verdict |",
          "|---|---:|---:|---:|---:|---:|---|"]
    for l in sorted(lignes, key=lambda l: -abs((l["apres"].get("charge_fonciere") or 0)
                                                 - (l["avant"].get("charge_fonciere") or 0))):
        ca, cb = l["avant"].get("charge_fonciere"), l["apres"].get("charge_fonciere")
        ec = (cb - ca) if isinstance(ca, (int, float)) and isinstance(cb, (int, float)) else None
        md.append(f"| {l['idu']} | {l['bati_somme_m2']} | {l['bati_union_m2']} | {ca} | {cb} | "
                  f"{ec if ec is not None else '—'} | {'identique' if l['avant'].get('verdict') == l['apres'].get('verdict') else 'change'} |")
    (SORTIE / "c2d1_bilans.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"q_v20 {q0} → {q1} ; {out['n']} bilans ; bâti en double sur {out['n_bati_double']} ; "
          f"{out['n_bilans_changent']} bilans changent")
    return 0


if __name__ == "__main__":
    sys.exit(main())
