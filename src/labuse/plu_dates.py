"""FICHE-20-FIX-1 A2 — date d'APPROBATION du PLU, lecture UNIQUE pour la fiche et le Dossier.

Source : Sudocuh (`sudocuh_procedures.approbation_opp`, approbation du document d'urbanisme
opposable). Jamais la date de couverture du règlement (souvent une modification : Saint-Denis
« février 2024 » = modification simplifiée n°8) ni la date de mise en ligne au Géoportail.
None si Sudocuh ne connaît pas l'approbation (commune au RNU, table absente) : on n'invente rien.
"""
from __future__ import annotations

import datetime as dt

from sqlalchemy import text

_CACHE: dict[str, tuple[dt.date | None, dt.date | None]] = {}


def _ligne(db, insee: str) -> tuple[dt.date | None, dt.date | None]:
    if db is None:
        return (None, None)
    if insee in _CACHE:
        return _CACHE[insee]
    appro = exe = None
    try:
        row = db.execute(text("SELECT approbation_opp, executoire_du_vigueur FROM sudocuh_procedures "
                              "WHERE insee = :i LIMIT 1"), {"i": insee}).mappings().first()
        if row:
            appro, exe = row["approbation_opp"], row["executoire_du_vigueur"]
    except Exception:  # noqa: BLE001 — table absente / base ou session de test : pas de date, jamais un 500
        getattr(db, "rollback", lambda: None)()
        return (None, None)
    _CACHE[insee] = (appro, exe)
    return _CACHE[insee]


def approbation_plu(db, insee: str) -> dt.date | None:
    """Date d'approbation du PLU opposable (Sudocuh), ou None."""
    return _ligne(db, (insee or "")[:5])[0]


def executoire_plu(db, insee: str) -> dt.date | None:
    """Date d'exécutoire du document en vigueur (Sudocuh), ou None."""
    return _ligne(db, (insee or "")[:5])[1]


def fr(d: dt.date | None) -> str | None:
    return d.strftime("%d/%m/%Y") if d else None
