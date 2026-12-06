"""SOURCES-FIX-4 — MESURE (lecture seule, aucune écriture) : effet de l'application réelle du marchepied
DPF et des 50 pas géométriques dans la capacité servie.

Constat (06/12/2026) : `spatial_layers` kind dpf (281) et cinquante_pas (163) ont TOUTES leurs communes à
NULL ; la fiche (faisabilite/db.py, 10 lectures) et l'assemblage les filtrent par `commune = p.commune`,
toujours faux → ces contraintes n'ont jamais été soustraites. Décision Vic à part : ne pas corriger, mesurer.

Deux processus, même base, même code, sauf le filtre :
  --variante actuel     : code tel quel (contraintes jamais appliquées)
  --variante corrige    : filtre retiré à l'exécution (dpf / cinquante_pas lus par la géométrie seule)
puis --comparer actuel.json corrige.json → combien perdent de la capacité, de combien, 10 exemples.

Candidats : parcelles U/AU qui touchent les 50 pas ou sont à moins du tampon DPF d'un objet dpf.
  --echantillon N : N candidats (tirage stable md5) ; sans option : tous (≈ 30 000 → la nuit)."""
from __future__ import annotations

import argparse
import json
import re
import sys
import time

from sqlalchemy import text
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import TextClause

FILTRE = re.compile(r"(\b\w+)\.kind = '(dpf|cinquante_pas)' AND \1\.commune = p\.commune")


def retirer_filtre():
    from labuse.faisabilite import db as fdb
    n = 0
    for nom, v in list(vars(fdb).items()):
        if isinstance(v, TextClause) and FILTRE.search(v.text):
            setattr(fdb, nom, text(FILTRE.sub(r"\1.kind = '\2'", v.text)))
            n += 1
        elif isinstance(v, str) and FILTRE.search(v):
            setattr(fdb, nom, FILTRE.sub(r"\1.kind = '\2'", v))
            n += 1
    return n


def candidats(s, n):
    lim = f"LIMIT {int(n)}" if n else ""
    return [r[0] for r in s.execute(text(f"""
        SELECT DISTINCT p.idu FROM parcels p JOIN parcel_zone_plu z ON z.idu = p.idu
        JOIN spatial_layers g ON g.kind IN ('dpf', 'cinquante_pas')
         AND ST_DWithin(g.geom_2975, p.geom_2975, CASE WHEN g.kind = 'dpf' THEN 10 ELSE 0 END)
        WHERE z.zone_fam IN ('U', 'AU')
        ORDER BY 1 {lim}""" if not n else f"""
        SELECT idu FROM (SELECT DISTINCT p.idu FROM parcels p JOIN parcel_zone_plu z ON z.idu = p.idu
        JOIN spatial_layers g ON g.kind IN ('dpf', 'cinquante_pas')
         AND ST_DWithin(g.geom_2975, p.geom_2975, CASE WHEN g.kind = 'dpf' THEN 10 ELSE 0 END)
        WHERE z.zone_fam IN ('U', 'AU')) x ORDER BY md5(idu) {lim}"""))]


def mesurer(variante, n, sortie):
    from labuse.db import make_engine
    if variante == "corrige":
        print("requêtes réécrites :", retirer_filtre(), flush=True)
    from labuse.faisabilite.db import parcel_faisabilite
    eng = make_engine()
    with Session(eng) as s:
        s.execute(text("SET LOCAL statement_timeout='600s'"))
        idus = candidats(s, n)
    out, t0 = {}, time.time()
    for i, idu in enumerate(idus):
        with Session(eng) as s:
            s.execute(text("SET TRANSACTION READ ONLY"))
            s.execute(text("SET LOCAL statement_timeout='120s'"))
            pid = s.execute(text("SELECT id FROM parcels WHERE idu = :i"), {"i": idu}).scalar()
            try:
                r = parcel_faisabilite(s, pid)
                f = r[1] if r else None
                out[idu] = None if f is None else {
                    "sdp": (f.fourchette or {}).get("surface_plancher_m2"), "verdict": (f.verdict or "")[:90]}
            except Exception as e:  # noqa: BLE001
                out[idu] = {"erreur": f"{type(e).__name__}: {e}"[:200]}
            s.rollback()
        if i % 200 == 0:
            print(f"{i}/{len(idus)} ({time.time() - t0:.0f} s)", flush=True)
    json.dump(out, open(sortie, "w"), ensure_ascii=False)


def comparer(a, b):
    A, B = json.load(open(a)), json.load(open(b))
    pertes = []
    for k in A:
        sa = (A[k] or {}).get("sdp"); sb = (B.get(k) or {}).get("sdp")
        if sa and (sb or 0) < sa:
            pertes.append((k, sa, sb, (B.get(k) or {}).get("verdict", "")))
    pertes.sort(key=lambda x: (x[1] - (x[2] or 0)), reverse=True)
    servies = sum(1 for k in A if (A[k] or {}).get("sdp"))
    tot = sum(x[1] - (x[2] or 0) for x in pertes)
    print(f"candidats {len(A)} · avec capacité servie {servies} · perdent de la capacité {len(pertes)}"
          f" · dont passent à « à vérifier »/0 {sum(1 for x in pertes if not x[2])} · perte totale {tot:.0f} m²")
    if pertes:
        d = sorted(x[1] - (x[2] or 0) for x in pertes)
        print(f"perte médiane {d[len(d) // 2]:.0f} m² · max {d[-1]:.0f} m²")
    for k, sa, sb, v in pertes[:10]:
        print(f"  {k} : {sa} → {sb} m²  ({v})")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--variante", choices=["actuel", "corrige"])
    ap.add_argument("--echantillon", type=int)
    ap.add_argument("--sortie")
    ap.add_argument("--comparer", nargs=2)
    a = ap.parse_args()
    if a.comparer:
        comparer(*a.comparer)
    else:
        mesurer(a.variante, a.echantillon, a.sortie)
    sys.exit(0)
