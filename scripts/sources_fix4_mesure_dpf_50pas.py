"""SOURCES-FIX-4 — MESURE (lecture seule, aucune écriture) : effet de l'application réelle du marchepied
DPF et des 50 pas géométriques dans la capacité servie.

Constat (06/12/2026) : `spatial_layers` kind dpf (281) et cinquante_pas (163) ont TOUTES leurs communes à
NULL ; la fiche (faisabilite/db.py, 10 lectures) et l'assemblage les filtrent par `commune = p.commune`,
toujours faux → ces contraintes n'ont jamais été soustraites. Décision Vic à part : ne pas corriger, mesurer.

Un processus par variante, même base, même code, sauf le filtre :
  --variante actuel        : code tel quel (contraintes jamais appliquées)
  --variante dpf           : filtre retiré pour le seul marchepied DPF (3,25 m, L2131-2 CGPPP)
  --variante cinquante_pas : filtre retiré pour le seul corridor des 50 pas (approximation 90 m)
  --variante corrige       : les deux
  --assemblage             : même chose sur une paire (candidat + voisin U/AU contigu), aggregate_assiette
puis --comparer actuel.json X.json → combien perdent de la capacité, de combien, 10 exemples.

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

KINDS = {"dpf": ("dpf",), "cinquante_pas": ("cinquante_pas",), "corrige": ("dpf", "cinquante_pas")}


def retirer_filtre(variante):
    """Réécrit les requêtes de la fiche ET de l'assemblage : `x.kind = 'k' AND x.commune = p.commune`
    (ou `= :commune`) → `x.kind = 'k'`, pour les seuls kinds de la variante."""
    import labuse.assemblage as asm
    from labuse.faisabilite import db as fdb
    ks = "|".join(KINDS[variante])
    filtre = re.compile(rf"(\b\w+)\.kind = '({ks})' AND \1\.commune = (?:p\.commune|:commune)")
    n = 0
    for mod in (fdb, asm):
        for nom, v in list(vars(mod).items()):
            if isinstance(v, TextClause) and filtre.search(v.text):
                setattr(mod, nom, text(filtre.sub(r"\1.kind = '\2'", v.text)))
                n += len(filtre.findall(v.text))
            elif isinstance(v, str) and filtre.search(v):
                setattr(mod, nom, filtre.sub(r"\1.kind = '\2'", v))
                n += len(filtre.findall(v))
    return n


def voisin(s, idu):
    """Un voisin contigu (< 0,5 m), U/AU, même commune — tirage stable md5."""
    return s.execute(text("""
        SELECT q.idu FROM parcels p JOIN parcels q ON q.commune = p.commune AND q.idu <> p.idu
          AND ST_DWithin(q.geom_2975, p.geom_2975, 0.5)
        JOIN parcel_zone_plu z ON z.idu = q.idu AND z.zone_fam IN ('U', 'AU')
        WHERE p.idu = :i ORDER BY md5(q.idu) LIMIT 1"""), {"i": idu}).scalar()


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


def mesurer(variante, n, sortie, assemblage=False, fichier_idus=None):
    from types import SimpleNamespace
    from labuse.db import make_engine
    if variante != "actuel":
        print("filtres retirés :", retirer_filtre(variante), flush=True)
    from labuse.assemblage import aggregate_assiette
    from labuse.faisabilite.db import parcel_faisabilite
    eng = make_engine()
    with Session(eng) as s:
        s.execute(text("SET TRANSACTION READ ONLY"))
        s.execute(text("SET LOCAL statement_timeout='600s'"))
        idus = (json.load(open(fichier_idus)) if fichier_idus else candidats(s, n))
        if fichier_idus and n:
            idus = idus[:n]
    out, t0 = {}, time.time()
    for i, idu in enumerate(idus):
        with Session(eng) as s:
            s.execute(text("SET TRANSACTION READ ONLY"))
            s.execute(text("SET LOCAL statement_timeout='120s'"))
            pid = s.execute(text("SELECT id FROM parcels WHERE idu = :i"), {"i": idu}).scalar()
            try:
                if assemblage:
                    v = voisin(s, idu)
                    if not v:
                        out[idu] = None
                        continue
                    ps = [SimpleNamespace(**dict(r)) for r in s.execute(text(
                        "SELECT id, surface_m2, idu, commune FROM parcels WHERE idu = ANY(:l) ORDER BY idu"),
                        {"l": [idu, v]}).mappings()]
                    a = aggregate_assiette(s, ps) or {}
                    out[idu] = {"voisin": v, "sdp": a.get("sdp_m2"),
                                "verdict": str(a.get("statut") or a.get("lecture_capacite") or "")[:90]}
                    continue
                r = parcel_faisabilite(s, pid)
                f = r[1] if r else None
                out[idu] = None if f is None else {
                    "sdp": (f.fourchette or {}).get("surface_plancher_m2"), "verdict": (f.verdict or "")[:90]}
            except Exception as e:  # noqa: BLE001
                out[idu] = {"erreur": f"{type(e).__name__}: {e}"[:200]}
            finally:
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
    ap.add_argument("--variante", choices=["actuel", "dpf", "cinquante_pas", "corrige"])
    ap.add_argument("--assemblage", action="store_true")
    ap.add_argument("--idus", help="liste JSON des candidats (évite de recalculer la jointure)")
    ap.add_argument("--lister", help="écrit la liste JSON de tous les candidats (ordre md5) et s'arrête")
    ap.add_argument("--echantillon", type=int)
    ap.add_argument("--sortie")
    ap.add_argument("--comparer", nargs=2)
    a = ap.parse_args()
    if a.lister:
        from labuse.db import make_engine
        with Session(make_engine()) as s:
            s.execute(text("SET TRANSACTION READ ONLY"))
            s.execute(text("SET LOCAL statement_timeout='1800s'"))
            json.dump(candidats(s, 10 ** 7), open(a.lister, "w"))
    elif a.comparer:
        comparer(*a.comparer)
    else:
        mesurer(a.variante, a.echantillon, a.sortie, a.assemblage, a.idus)
    sys.exit(0)
