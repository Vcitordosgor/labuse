#!/usr/bin/env python3
"""Lot Sitadel 2026-11 (écriture AUTORISÉE dans labuse le 30/11/2026) — chaîne existante
`permits_sdes.run(refresh=True)` nourrie par les 4 fichiers SDES/Dido déjà téléchargés et relus
(`/tmp/correction2/sitadel/*.csv`, ceux de la mesure « 305 permis nouveaux »), puis reconstruction de
`pc_caducs` (`pc_caducs.build_pc_caducs`, swap refusé si vide).

  PYTHONPATH=src python scripts/ecriture_sitadel.py appliquer --autorise
  PYTHONPATH=src python scripts/ecriture_sitadel.py retour --autorise --bak <suffixe>

Sauvegardes `<table>_bak_correction2__<suffixe>` : sitadel_permits, pc_caducs, data_sources.
Retour : TRUNCATE + INSERT (sitadel_permits, pc_caducs : aucune clé étrangère entrante) ; data_sources
par UPDATE (8 clés étrangères entrantes). La ligne `ingestion_runs` ajoutée est laissée (journal).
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

sys.path.insert(0, "scripts")
from correction2_ecritures import empreinte, retour_arriere, sauvegarder  # noqa: E402

LABUSE = "postgresql+psycopg://openclaw@localhost:5432/labuse"
TABLES = ["sitadel_permits", "pc_caducs", "data_sources"]
LOCAL = Path("/tmp/correction2/sitadel")
FICHIERS = {"8b35affb-55fc-4c1f-915b-7750f974446a": "logements.csv",
            "f8f0700f-806c-40a7-83b1-f21cf507e7c4": "locaux.csv",
            "96883f50-538b-41f9-a059-c6eb97e6a23a": "pa.csv",
            "1a9a2f0c-56fe-4e69-84a7-fbbda2121f02": "pd.csv"}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["appliquer", "retour"])
    ap.add_argument("--autorise", action="store_true")
    ap.add_argument("--bak")
    ap.add_argument("--geocode", action="store_true", help="repli de géolocalisation (API Carto)")
    a = ap.parse_args()
    if not a.autorise:
        print("✗ --autorise exigé")
        return 2
    eng = create_engine(LABUSE, poolclass=NullPool)
    if a.action == "retour":
        with eng.connect() as conn, Session(bind=conn) as db:
            for t in TABLES:
                bak = f"{t}_bak_correction2__{a.bak}"[:63]
                retour_arriere(db, t, bak)
                print(t, "restaurée depuis", bak, empreinte(db, t))
            db.commit()
        return 0
    suffixe = time.strftime("%Y%m%d_%H%M%S")
    with eng.connect() as conn, Session(bind=conn) as db:
        db.execute(text("SET statement_timeout = 0"))
        avant = {t: empreinte(db, t) for t in TABLES}
        baks = {t: sauvegarder(db, t, suffixe) for t in TABLES}
        db.commit()
    from labuse.ingestion import pc_caducs, permits_sdes
    permits_sdes._fetch_csv = lambda rid, since=None, timeout=300.0, millesime=None: (
        LOCAL / FICHIERS[rid]).read_text(encoding="utf-8")
    stats = permits_sdes.run(refresh=True, geocode=a.geocode, log=print)
    with eng.connect() as conn, Session(bind=conn) as db:
        db.execute(text("SET statement_timeout = 0"))
        caducs = pc_caducs.build_pc_caducs(db, commit=True, log=print)
        apres = {t: empreinte(db, t) for t in TABLES}
        millesime = db.execute(text("SELECT source_millesime FROM data_sources WHERE name = :n"),
                               {"n": permits_sdes.SOURCE_NAME}).scalar()
    print(json.dumps({"bak_suffixe": suffixe, "baks": baks, "avant": avant, "apres": apres,
                      "stats": stats, "pc_caducs": caducs, "millesime_sitadel": millesime},
                     default=str, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
