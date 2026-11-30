#!/usr/bin/env python3
"""Lanceur d'API de PREUVE sur la base servie, en LECTURE SEULE garantie par PostgreSQL.

Lancer avec `PGOPTIONS='-c default_transaction_read_only=on'` : toute écriture (INSERT, UPDATE,
DELETE, CREATE de table absente…) est refusée par le serveur. Seules les DDL IDEMPOTENTES émises à la
volée par certaines routes (`CREATE TABLE IF NOT EXISTS`, `CREATE INDEX IF NOT EXISTS`,
`ALTER TABLE … ADD COLUMN IF NOT EXISTS`) sont neutralisées (remplacées par `SELECT 1`) : sur une base
déjà outillée elles sont sans effet, mais en lecture seule PostgreSQL les refuse et la transaction
de la requête est perdue — la fiche affichait alors des blocs « erreur technique » qui n'existent
pas en service (mesuré sur 97414000EN1148, CORRECTION-3). Outil de preuve uniquement, jamais en prod.

  PGOPTIONS='-c default_transaction_read_only=on' PYTHONPATH=src LABUSE_SKIP_BOOT_HEAL=1 \\
    python scripts/api_lecture_seule.py --port 7712
"""
from __future__ import annotations

import argparse
import re

from sqlalchemy import event
from sqlalchemy.engine import Engine

_DDL_IDEMPOTENTE = re.compile(
    r"^\s*(CREATE\s+(UNIQUE\s+)?(TABLE|INDEX)\s+(CONCURRENTLY\s+)?IF\s+NOT\s+EXISTS"
    r"|ALTER\s+TABLE\s+\S+\s+ADD\s+COLUMN\s+IF\s+NOT\s+EXISTS"
    r"|CREATE\s+OR\s+REPLACE\s+(FUNCTION|VIEW))", re.I)


def installer() -> None:
    @event.listens_for(Engine, "before_cursor_execute", retval=True)
    def _neutraliser(conn, cursor, statement, parameters, context, executemany):  # noqa: ARG001
        if _DDL_IDEMPOTENTE.match(statement or ""):
            return "SELECT 1", ({} if isinstance(parameters, dict) else ())
        return statement, parameters


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=7712)
    a = ap.parse_args()
    installer()
    import uvicorn
    uvicorn.run("labuse.api.app:app", host=a.host, port=a.port, reload=False)


if __name__ == "__main__":
    main()
