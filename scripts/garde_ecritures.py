#!/usr/bin/env python3
"""Garde-fou des écritures autorisées (30/11/2026) : q_v20 + bilans de garde, en LECTURE SEULE.

  # photo de référence (avant le premier lot)
  PYTHONPATH=src python scripts/garde_ecritures.py photo --nom reference
  # après un lot : recalcul et comparaison à la référence
  PYTHONPATH=src python scripts/garde_ecritures.py compare --nom apres_bati --ref reference

Échantillon = celui du garde-fou CORRECTION-2 (3 témoins + 40 parcelles U/AU, graine « correction-2 »).
Sortie : docs/audit-2026-11/ecritures/<nom>.json ; code retour 4 si q_v20 ou un bilan bouge.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.orm import Session

sys.path.insert(0, "scripts")
from correction2_mesure import _ecarts_bilan, m_bilans, q_v20, ro_engine  # noqa: E402

Q_V20_REF = (433229, -444371845711)
SORTIE = Path("docs/audit-2026-11/ecritures")


def photo(n: int) -> dict:
    with Session(ro_engine()) as db:
        db.execute(text("SET statement_timeout = 0"))
        q = q_v20(db)
        b = m_bilans(db, n)
    return {"q_v20": [int(q[0]), int(q[1])], "bilans": b}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["photo", "compare"])
    ap.add_argument("--nom", required=True)
    ap.add_argument("--ref")
    ap.add_argument("--n", type=int, default=200)
    a = ap.parse_args()
    SORTIE.mkdir(parents=True, exist_ok=True)
    r = photo(a.n)
    q_ok = tuple(r["q_v20"]) == Q_V20_REF
    if a.action == "compare":
        ref = json.loads((SORTIE / f"{a.ref}.json").read_text(encoding="utf-8"))
        ec = {k: _ecarts_bilan(ref["bilans"][k], r["bilans"].get(k)) for k in ref["bilans"]}
        r["ecarts"] = {k: v for k, v in ec.items() if v}
    (SORTIE / f"{a.nom}.json").write_text(json.dumps(r, ensure_ascii=False, indent=1, sort_keys=True,
                                                     default=str), encoding="utf-8")
    err = sum(1 for v in r["bilans"].values() if isinstance(v, str))
    print(f"q_v20 {r['q_v20']} {'INCHANGÉ' if q_ok else 'BOUGE'} ; {len(r['bilans'])} bilans "
          f"({err} en erreur)" + (f" ; {len(r['ecarts'])} bilan(s) qui bougent" if "ecarts" in r else ""))
    return 0 if q_ok and not r.get("ecarts") else 4


if __name__ == "__main__":
    sys.exit(main())
