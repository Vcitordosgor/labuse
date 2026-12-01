#!/usr/bin/env python3
"""CORRECTION-4 LOT 2 — mesure AVANT / APRÈS des routes à IDU, base `labuse` en LECTURE SEULE.

Lancer HORS pytest (l'app lit LABUSE_DATABASE_URL), avec la lecture seule garantie par PostgreSQL :
  PGOPTIONS='-c default_transaction_read_only=on' LABUSE_DATABASE_URL=postgresql+psycopg://openclaw@localhost:5432/labuse \\
  LABUSE_SKIP_BOOT_HEAL=1 PYTHONPATH=<src> python scripts/correction4_mesure.py --temoins --sortie t.json
  … --routes 20 --sortie r.json        # toutes les routes GET à IDU × 20 parcelles réelles + 3 IDU faux
  … --comparer avant.json apres.json
`PYTHONPATH` = le code mesuré (code d'origine extrait par `git archive`, ou le code corrigé).
Les DDL idempotentes des routes sont neutralisées (scripts/api_lecture_seule.py) ; toute écriture réelle
reste refusée par PostgreSQL.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
from pathlib import Path

FAUX = ["97411000ZZ9999", "97401000ZZ9999"]
MAL_FORME = "9741100"
REELLE = "97413000DE2314"
SANS_SOLAIRE = "97411000AK0203"
GRAINE = "correction-4"


def client():
    sys.path.insert(0, str(Path(__file__).parent))
    import api_lecture_seule
    api_lecture_seule.installer()
    from fastapi.testclient import TestClient
    from labuse.api.app import app
    return TestClient(app, raise_server_exceptions=False), app


def _rep(r) -> dict:
    ct = r.headers.get("content-type", "")
    out = {"status": r.status_code, "type": ct.split(";")[0],
           "sha": hashlib.sha256(r.content).hexdigest()[:16]}
    if "json" in ct:
        try:
            j = r.json()
            d = j.get("detail") if isinstance(j, dict) else None
            out["code"] = d.get("code") if isinstance(d, dict) else None
            out["message"] = (d.get("message") if isinstance(d, dict) else (d if isinstance(d, str) else None))
            if isinstance(j, dict) and "message" in j and out["message"] is None:
                out["message"] = j["message"]
        except Exception:  # noqa: BLE001
            pass
    return out


def _courrier_comme_un_client_connecte() -> None:
    """COUVERTURE-24 (01/12/2026) — en production l'authentification est OBLIGATOIRE (fail-closed) : toute
    requête porte un compte, et tous les comptes ont un nom. Le banc tourne SANS session (TestClient) : sans
    compte, le Courrier refuse à juste titre de signer « au nom de rien » (EXPORTS-FIX-4 E13 → 422). Pour
    mesurer le chemin CLIENT, le Courrier reçoit la marque du premier compte dont le nom est UTILISABLE par
    `expediteur_du_compte` (raison sociale ou signataire qui n'est pas une adresse e-mail — 28 comptes sur 89
    n'ont que leur e-mail et reçoivent, eux, le refus voulu) ; lecture seule. Le refus anonyme est mesuré à
    part, AVANT cet appel (`courrier/pdf_anonyme`)."""
    from types import SimpleNamespace

    from sqlalchemy import text

    from labuse.api import courrier as co
    from labuse.courrier_compose import ExpediteurSansNom, expediteur_du_compte
    origine = co._marque_du_compte

    def _marque(db, request):
        for (cid,) in db.execute(text("SELECT id FROM comptes ORDER BY id")).all():
            m = origine(db, SimpleNamespace(state=SimpleNamespace(compte_id=cid)))
            try:
                expediteur_du_compte(m, None)
            except ExpediteurSansNom:
                continue
            return m
        return None
    co._marque_du_compte = _marque


def temoins() -> dict:
    c, _ = client()
    anonyme = _rep(c.post("/courrier/pdf", json={"idu": REELLE}))   # sans compte : refus attendu (422)
    _courrier_comme_un_client_connecte()
    reqs = {
        "parcelle-permis": lambda i: c.get(f"/modules/parcelle-permis?idu={i}"),
        "gabarit.pdf": lambda i: c.get(f"/gabarit/{i}.pdf"),
        "courrier/pdf": lambda i: c.post("/courrier/pdf", json={"idu": i}),
        "courrier/composer": lambda i: c.post("/courrier/composer", json={"idu": i}),
        "solaire": lambda i: c.get(f"/modules/prospection-solaire/parcelle/{i}"),
        "servitudes": lambda i: c.get(f"/servitudes-invisibles/{i}"),
        "taxe/prefill": lambda i: c.get(f"/outils/taxe-amenagement/prefill?idu={i}"),
        "estimation3": lambda i: c.post(f"/radar/annonce/estimation3/{i}", json={}),
        "fiche": lambda i: c.get(f"/parcels/{i}"),
        "parcelle-etat": lambda i: c.get(f"/parcelle-etat/{i}"),
    }
    out = {}
    for nom, f in reqs.items():
        out[nom] = {i: _rep(f(i)) for i in FAUX + [MAL_FORME, REELLE]}
    out["solaire_sans_calcul"] = _rep(c.get(f"/modules/prospection-solaire/parcelle/{SANS_SOLAIRE}"))
    out["courrier/pdf_anonyme"] = anonyme
    return out


def routes(n: int) -> dict:
    from fastapi.routing import APIRoute
    from sqlalchemy import text
    from labuse.db import session_scope
    c, app = client()
    with session_scope() as db:
        pool = [r[0] for r in db.execute(text(
            "SELECT p.idu FROM parcels p JOIN parcel_zone_plu z ON z.idu = p.idu "
            "WHERE z.zone_fam IN ('U','AU') AND p.surface_m2 BETWEEN 300 AND 5000 "
            "AND p.cadastre_disparue_le IS NULL ORDER BY p.idu"))]
    random.seed(GRAINE)
    reelles = random.sample(pool, n)
    cibles = []
    for r in app.routes:
        if not isinstance(r, APIRoute) or "GET" not in r.methods:
            continue
        path = any(p.name == "idu" for p in r.dependant.path_params)
        query = any(p.name == "idu" for p in r.dependant.query_params)
        autres = [p for p in r.dependant.path_params if p.name != "idu"]
        if (path or query) and not autres:
            cibles.append((r.path, path))
    out = {}
    for chemin, path in cibles:
        for i in FAUX + [MAL_FORME] + reelles:
            url = chemin.replace("{idu}", i) if path else f"{chemin}?idu={i}"
            try:
                out[f"{chemin} | {i}"] = _rep(c.get(url))
            except Exception as exc:  # noqa: BLE001
                out[f"{chemin} | {i}"] = {"status": "exception", "erreur": type(exc).__name__}
    return {"routes": [p for p, _ in cibles], "reelles": reelles, "reponses": out}


def comparer(a: str, b: str) -> dict:
    A, B = (json.loads(Path(x).read_text())["reponses"] for x in (a, b))
    faux = set(FAUX + [MAL_FORME])
    ch_reel = [k for k in A if k.split(" | ")[1] not in faux and A[k] != B.get(k)]
    ch_faux = [k for k in A if k.split(" | ")[1] in faux and A[k] != B.get(k)]
    return {"reponses": len(A), "reelles_changees": ch_reel, "n_reelles_changees": len(ch_reel),
            "fausses_changees": len(ch_faux),
            "statuts_faux_apres": sorted({str(B[k]["status"]) + " " + str(B[k].get("code")) for k in B
                                          if k.split(" | ")[1] in faux})}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--temoins", action="store_true")
    ap.add_argument("--routes", type=int)
    ap.add_argument("--comparer", nargs=2)
    ap.add_argument("--sortie")
    a = ap.parse_args()
    if a.comparer:
        r = comparer(*a.comparer)
    elif a.temoins:
        r = temoins()
    else:
        r = routes(a.routes or 20)
    txt = json.dumps(r, ensure_ascii=False, indent=1, default=str)
    if a.sortie:
        Path(a.sortie).write_text(txt, encoding="utf-8")
    print(txt if a.comparer or a.temoins else f"{len(r['reponses'])} réponses → {a.sortie}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
