#!/usr/bin/env python3
"""CORRECTION-3 LOT 3 — écritures (à autoriser) et leur ESSAI sur `labuse_scanfix`.

Lots :
  · `blocs`   : reconstruction `parcel_blocs` + `parcel_bloc_membres` (`blocs.build_blocs`, plancher servi) ;
  · `emprise` : création/remplissage de `parcel_emprise_bdtopo` (emprise BD TOPO union des parcelles
                solaires, tri « toiture » de la Prospection solaire) — table NOUVELLE, retour = DROP.

  PYTHONPATH=src python scripts/correction3_ecritures.py essai --lot blocs      # labuse_scanfix (public)
  PYTHONPATH=src python scripts/correction3_ecritures.py essai --lot emprise    # labuse_scanfix (schéma c2)
  PYTHONPATH=src python scripts/correction3_ecritures.py appliquer --lot blocs --db <labuse> --autorise
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

sys.path.insert(0, str(Path(__file__).parent))
from correction2_ecritures import empreinte, sauvegarder  # noqa: E402

ESSAI = "postgresql+psycopg://openclaw@localhost:5432/labuse_scanfix"
TABLES = {"blocs": ["parcel_blocs", "parcel_bloc_membres"], "emprise": ["parcel_emprise_bdtopo"]}


def appliquer(db, lot: str) -> dict:
    if lot == "blocs":
        from labuse.blocs import build_blocs
        return build_blocs(db)
    from labuse import bati
    return {"parcelles": bati.ensure_parcel_emprise_bdtopo(db)}


def essai(lot: str) -> dict:
    opts = "-c search_path=c2,public" if lot == "emprise" else ""
    eng = create_engine(ESSAI, poolclass=NullPool, connect_args={"options": opts} if opts else {})
    suffixe = time.strftime("%Y%m%d_%H%M%S")
    out = {"lot": lot, "base": "labuse_scanfix", "schema": "c2" if opts else "public", "tables": {}}
    with eng.connect() as conn, Session(bind=conn) as db:
        db.execute(text("SET statement_timeout = 0"))
        if lot == "emprise":
            # essai : parcelles « solaires » = le sous-ensemble de parcelles copié dans c2
            db.execute(text("CREATE TABLE IF NOT EXISTS c2.parcel_solar AS SELECT idu FROM c2.parcels"))
        existe = {t: bool(db.execute(text("SELECT to_regclass(:t) IS NOT NULL"), {"t": t}).scalar())
                  for t in TABLES[lot]}
        avant = {t: empreinte(db, t) for t in TABLES[lot] if existe[t]}
        baks = {t: sauvegarder(db, t, suffixe) for t in avant}
        db.commit()
        out["resultat"] = appliquer(db, lot)
        db.commit()
        apres = {t: empreinte(db, t) for t in TABLES[lot]}
        if lot == "emprise":
            out["temoins"] = dict(db.execute(text(
                "SELECT idu, round(emprise_m2::numeric,1) FROM parcel_emprise_bdtopo "
                "WHERE idu IN ('97401000AL0157','97414000EO0638','97401000AD0827')")).all())
        restaurees = [t for t in TABLES[lot] if existe[t]]
        if restaurees:
            # TRUNCATE COMMUN (clé étrangère membres → blocs), puis réinsertion dans l'ordre parent → enfant
            db.execute(text(f"TRUNCATE {', '.join(restaurees)}"))
            for t in restaurees:
                db.execute(text(f"INSERT INTO {t} SELECT * FROM {baks[t]}"))
        for t in TABLES[lot]:
            if not existe[t]:
                db.execute(text(f"DROP TABLE {t}"))       # table créée par le lot : retour = suppression
        db.commit()
        retour = {t: (empreinte(db, t) if existe[t] else
                      ("absente" if not db.execute(text("SELECT to_regclass(:t) IS NOT NULL"), {"t": t}).scalar()
                       else "présente")) for t in TABLES[lot]}
        for t in TABLES[lot]:
            out["tables"][t] = {"avant": avant.get(t, "absente"), "apres": apres[t], "apres_retour": retour[t],
                                "bak": baks.get(t), "retour_ok": retour[t] == avant.get(t, "absente")}
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["essai", "appliquer"])
    ap.add_argument("--lot", choices=sorted(TABLES), required=True)
    ap.add_argument("--db")
    ap.add_argument("--autorise", action="store_true")
    a = ap.parse_args()
    if a.action == "essai":
        r = essai(a.lot)
        Path("docs/audit-2026-11/correction-3").mkdir(parents=True, exist_ok=True)
        Path(f"docs/audit-2026-11/correction-3/essai_{a.lot}.json").write_text(
            json.dumps(r, ensure_ascii=False, indent=1, default=str))
        print(json.dumps(r, ensure_ascii=False, indent=1, default=str))
        return 0 if all(v["retour_ok"] for v in r["tables"].values()) else 3
    if not a.db or ("labuse_scanfix" not in a.db and not a.autorise):
        print("✗ --db requis ; hors base d'essai, --autorise exigé (autorisation écrite)")
        return 2
    suffixe = time.strftime("%Y%m%d_%H%M%S")
    with create_engine(a.db, poolclass=NullPool).connect() as conn, Session(bind=conn) as db:
        db.execute(text("SET statement_timeout = 0"))
        avant = {t: empreinte(db, t) for t in TABLES[a.lot]
                 if db.execute(text("SELECT to_regclass(:t) IS NOT NULL"), {"t": t}).scalar()}
        baks = {t: sauvegarder(db, t, suffixe) for t in avant}
        db.commit()
        r = appliquer(db, a.lot)
        db.commit()
        print(json.dumps({"bak_suffixe": suffixe, "baks": baks, "avant": avant,
                          "apres": {t: empreinte(db, t) for t in TABLES[a.lot]}, "resultat": r},
                         default=str, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
