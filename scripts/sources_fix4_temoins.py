"""SOURCES-FIX-4 — instantané (lecture seule) des fiches servies des 20 témoins du lot A, puis comparaison.

  --instantane SORTIE.json       : fiche `_q_v2_fiche` aplatie de chaque témoin
  --comparer AVANT.json APRES.json : liste des valeurs qui changent (code de sortie 1 s'il y en a)"""
from __future__ import annotations

import argparse
import json
import sys

from sqlalchemy import text
from sqlalchemy.orm import Session

TEMOINS = ["97411000IN0347", "97411000IE0241", "97411000HC0139", "97424000AE0050", "97424000AM0893",
           "97421000AB0133", "97411000AO0753", "97411000EY0173", "97417000BI0076", "97411000AB0785",
           "97411000HN0074", "97411000DR0042", "97408000AP0762", "97403000AH0244", "97408000AB0327",
           "97422000AD1249", "97401000AD0875", "97411000AV0466", "97419000AD0229", "97421000AB0368"]
#: horodatages et durées : changent à chaque appel, sans rapport avec la donnée
VOLATILES = ("genere_le", "calcule_le", "_at", "duree", "elapsed", "timestamp", "now")


def instantane(sortie):
    from labuse.db import make_engine
    sys.path.insert(0, "scripts")
    from sources_fix4_mesure_lot_a import fiches
    with Session(make_engine()) as s:
        s.execute(text("SET TRANSACTION READ ONLY"))
        s.execute(text("SET LOCAL statement_timeout = '300s'"))
        out = fiches(s, TEMOINS)
        s.rollback()
    json.dump(out, open(sortie, "w"), ensure_ascii=False, indent=0, default=str)
    print(f"{len(out)} témoins, {sum(len(v) for v in out.values())} valeurs → {sortie}")


def comparer(a, b):
    A, B = json.load(open(a)), json.load(open(b))
    ecarts = []
    for idu in TEMOINS:
        fa, fb = A.get(idu, {}), B.get(idu, {})
        for k in sorted(set(fa) | set(fb)):
            if any(v in k.lower() for v in VOLATILES):
                continue
            if fa.get(k) != fb.get(k):
                ecarts.append((idu, k, fa.get(k), fb.get(k)))
    print(f"{len(ecarts)} valeur(s) changent sur {sum(len(v) for v in A.values())}")
    for e in ecarts[:80]:
        print("  ", e[0], e[1], repr(e[2])[:80], "→", repr(e[3])[:80])
    return 1 if ecarts else 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--instantane")
    ap.add_argument("--comparer", nargs=2)
    a = ap.parse_args()
    sys.exit(comparer(*a.comparer) if a.comparer else instantane(a.instantane) or 0)
