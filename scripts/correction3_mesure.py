#!/usr/bin/env python3
"""CORRECTION-3 LOT 2 — mesure AVANT / APRÈS, lecture seule de `labuse`.

AVANT = la grandeur BRUTE que lisaient les écrans (p_model_ext_dataset / parcel_residuel / p_model_bati /
        somme des statuts piscines / sdp stockée des blocs) ; APRÈS = le producteur unique servi
        (potentiel_batir_batch, bati.classify, bati.emprise_bati_bdtopo_batch, piscines_servies).
Garde-fou bilans : `--bilans <fichier>` calcule compute_bilan_servi (200 U/AU graine « correction-3 » +
témoins) avec le code importé (PYTHONPATH) — à lancer une fois avec le code d'origine extrait
(`git archive bd880cd4a src`) et une fois avec le code corrigé, puis `--comparer A B`.

Sorties : docs/audit-2026-11/correction-3/
"""
from __future__ import annotations

import argparse
import json
import random
import statistics
import sys
from pathlib import Path

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

URL = "postgresql+psycopg://openclaw@localhost:5432/labuse"
SORTIE = Path("docs/audit-2026-11/correction-3")
TEMOINS = ["97414000EN1148", "97402000AH0273", "97422000CS1520", "97420000AC0643", "97402000AD1057",
           "97414000EN1142", "97414000EN1740", "97411000BL0098", "97413000DI0361", "97414000EK0341",
           "97410000BW0468", "97402000AK1910", "97416000HS0612",
           "97413000DE2314", "97414000HE0354", "97416000ER0425"]


def ro():
    eng = create_engine(URL, poolclass=NullPool,
                        connect_args={"options": "-c default_transaction_read_only=on -c statement_timeout=0"})
    sys.path.insert(0, str(Path(__file__).parent))
    from api_lecture_seule import _DDL_IDEMPOTENTE

    @event.listens_for(eng, "before_cursor_execute", retval=True)
    def _n(conn, cursor, statement, parameters, context, executemany):  # noqa: ARG001
        if _DDL_IDEMPOTENTE.match(statement or ""):
            return "SELECT 1", ({} if isinstance(parameters, dict) else ())
        return statement, parameters
    return Session(eng)


def q_v20(db):
    return list(db.execute(text(
        "SELECT count(*), sum(hashtext(row(parcelle_id,p_raw,percentile,rang,tier)::text)::bigint) "
        "FROM parcel_p_score_v2 WHERE run_id='q_v20'")).one())


def m_successions(db) -> dict:
    from labuse.api import modules
    from labuse.blocs import sdp_servie
    from labuse.faisabilite.potentiel_batir import potentiel_batir_batch
    annee = db.execute(text("SELECT max(annee) FROM p_model_ext_dataset")).scalar()
    apres = modules._calcul_successions(db, None, None, 100000, 0)["items"]
    idus = [i["idu"] for i in apres]
    brut = dict(db.execute(text(
        "SELECT idu, round(sdp_residuelle_m2)::int FROM p_model_ext_dataset WHERE annee=:a AND idu = ANY(:i)"),
        {"a": annee, "i": idus}).all())
    ordre_avant = sorted(idus, key=lambda i: (brut.get(i) is None, -(brut.get(i) or 0), i))
    pos_avant = {i: k for k, i in enumerate(ordre_avant)}
    servi = {i["idu"]: i["sdp_residuelle_m2"] for i in apres}
    change = [i for i in idus if brut.get(i) != servi[i]]
    return {"lignes": len(idus), "plancher_change": len(change),
            "a_zero_apres": sum(1 for i in idus if servi[i] == 0),
            "a_zero_avant": sum(1 for i in idus if brut.get(i) == 0),
            "top50_apres": [{"rang": k + 1, "idu": i, "avant_rang": pos_avant[i] + 1,
                             "avant_m2": brut.get(i), "apres_m2": servi[i]} for k, i in enumerate(idus[:50])],
            "premiere_avant": ordre_avant[0], "premiere_apres": idus[0]}


def m_blocs(db) -> dict:
    from labuse.blocs import sdp_servie
    from labuse.faisabilite.potentiel_batir import potentiel_batir_batch
    mem = db.execute(text("SELECT bloc_id, idu FROM parcel_bloc_membres")).all()
    pots = potentiel_batir_batch(db, sorted({m.idu for m in mem}))
    par = {}
    for m in mem:
        v = sdp_servie(pots.get(m.idu))
        par[m.bloc_id] = par.get(m.bloc_id, 0) + (v or 0)
    stock = dict(db.execute(text("SELECT id, sdp_residuelle_m2 FROM parcel_blocs")).all())
    ch = {b: (round(stock[b] or 0), round(par.get(b, 0))) for b in stock if round(stock[b] or 0) != round(par.get(b, 0))}
    cbo = db.execute(text("SELECT id FROM parcel_blocs WHERE denomination='CBO TERRITORIA' AND 'Saint-Paul' = ANY(communes) "
                          "ORDER BY n_parcelles DESC LIMIT 1")).scalar()
    return {"blocs": len(stock), "plancher_change": len(ch),
            "total_avant": round(sum((v or 0) for v in stock.values())), "total_apres": round(sum(par.values())),
            "cbo_saint_paul": {"bloc": cbo, "avant": round(stock.get(cbo) or 0), "apres": round(par.get(cbo, 0))}}


def m_scan(db) -> dict:
    from labuse.api import modules
    sirens = [r[0] for r in db.execute(text(
        "SELECT siren FROM parcelle_personne_morale WHERE siren ~ '^[0-9]{9}$' GROUP BY siren "
        "ORDER BY count(*) DESC LIMIT 50"))]
    etat_ch = sdp_ch = n = 0
    for s in sirens:
        r = modules.patrimoine(siren=s, fmt="json", limit=5000, offset=0, blocs_limit=12, request=None, db=db)
        idus = [i["idu"] for i in r["items"]]
        if not idus:
            continue
        brut = {x.idu: (x.e or 0) > 0 for x in db.execute(text(
            "SELECT p.idu, pb.emprise_bati_m2 e FROM parcels p LEFT JOIN p_model_bati pb ON pb.idu=p.idu "
            "WHERE p.idu = ANY(:i)"), {"i": idus})}
        res = dict(db.execute(text(
            "SELECT p.idu, r.sdp_residuelle_m2 FROM parcels p LEFT JOIN parcel_residuel r ON r.parcel_id=p.id "
            "WHERE p.idu = ANY(:i)"), {"i": idus}).all())
        for i in r["items"]:
            n += 1
            bati_apres = bool(i["etat_bati"]) and i["etat_bati"]["code"] != "vacant"
            etat_ch += int(brut.get(i["idu"], False) != bati_apres)
            sdp_ch += int((round(res.get(i["idu"]) or 0)) != (i["sdp"] or 0))
    return {"sirens": len(sirens), "parcelles": n, "etat_bati_change": etat_ch, "plancher_change": sdp_ch}


def m_solaire(db, n=2000) -> dict:
    from labuse import bati
    pool = [r[0] for r in db.execute(text("SELECT idu FROM parcel_solar WHERE prod_spec_kwh_kwc IS NOT NULL ORDER BY idu"))]
    random.seed("correction-3")
    ech = random.sample(pool, min(n, len(pool)))
    brut = dict(db.execute(text("SELECT idu, emprise_bati_m2 FROM p_model_bati WHERE idu = ANY(:i)"), {"i": ech}).all())
    apres = bati.emprise_bati_bdtopo_batch(db, ech)
    ec = [round((apres.get(i, 0) or 0) - (brut.get(i) or 0)) for i in ech]
    ch = [e for e in ec if e != 0]
    return {"population": len(pool), "echantillon": len(ech), "toit_change": len(ch),
            "ecart_m2": {"min": min(ec), "q1": statistics.quantiles(ec, n=4)[0], "mediane": statistics.median(ec),
                         "q3": statistics.quantiles(ec, n=4)[2], "max": max(ec)},
            "baisse": sum(1 for e in ec if e < 0), "hausse": sum(1 for e in ec if e > 0)}


def m_piscines(db) -> dict:
    from labuse import piscines_servies
    communes = [r[0] for r in db.execute(text("SELECT DISTINCT commune FROM parcels WHERE commune IS NOT NULL ORDER BY 1"))]
    ile = piscines_servies.comptes(db, None)
    return {"ile_avant_un_nombre": ile["confirmees"] + ile["a_confirmer"], "ile_apres": ile,
            "communes": {c: piscines_servies.comptes(db, c) for c in communes}}


def m_bilans(db, n=200) -> dict:
    from labuse.faisabilite.bilan import compute_bilan_servi
    pool = [r[0] for r in db.execute(text(
        "SELECT p.idu FROM parcels p JOIN parcel_zone_plu z ON z.idu = p.idu "
        "WHERE z.zone_fam IN ('U','AU') AND p.surface_m2 BETWEEN 300 AND 5000 ORDER BY p.idu"))]
    random.seed("correction-3")
    idus = TEMOINS + random.sample(pool, n)
    ids = dict(db.execute(text("SELECT idu, id FROM parcels WHERE idu = ANY(:i)"), {"i": idus}).all())
    out = {}
    for idu in idus:
        try:
            b, info = compute_bilan_servi(db, ids[idu])
            out[idu] = json.loads(json.dumps({"bilan": b, "info": info},
                                             default=lambda o: getattr(o, "__dict__", str(o))))
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            out[idu] = f"erreur: {type(exc).__name__}: {exc}"
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mesure", action="store_true")
    ap.add_argument("--bilans")
    ap.add_argument("--comparer", nargs=2)
    ap.add_argument("--n", type=int, default=200)
    a = ap.parse_args()
    SORTIE.mkdir(parents=True, exist_ok=True)
    if a.comparer:
        A, B = (json.loads(Path(x).read_text()) for x in a.comparer)
        diff = sorted(k for k in set(A) | set(B) if A.get(k) != B.get(k))
        print(f"{len(set(A) | set(B))} bilans comparés ; {len(diff)} différent(s)", diff[:20])
        return 3 if diff else 0
    with ro() as db:
        q0 = q_v20(db)
        if a.mesure:
            out = {"q_v20_avant": q0}
            for nom, f in (("successions", m_successions), ("blocs", m_blocs), ("scan", m_scan),
                           ("solaire", m_solaire), ("piscines", m_piscines)):
                out[nom] = f(db)
                db.rollback()
                print("✓", nom, json.dumps({k: v for k, v in out[nom].items() if not isinstance(v, (list, dict))}, ensure_ascii=False))
            out["q_v20_apres"] = q_v20(db)
            (SORTIE / "mesure.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str))
        if a.bilans:
            r = m_bilans(db, a.n)
            Path(a.bilans).write_text(json.dumps(r, ensure_ascii=False, sort_keys=True, indent=1))
            print(f"{len(r)} bilans → {a.bilans}")
        q1 = q_v20(db)
    print("q_v20", q0, "→", q1, "INCHANGÉ" if q0 == q1 else "⚠ A BOUGÉ")
    return 0 if q0 == q1 else 3


if __name__ == "__main__":
    sys.exit(main())
