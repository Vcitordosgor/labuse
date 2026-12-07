"""PLU-FIX-1 (décision Vic 07/12) — zone à hauteur NON RÉSOLUE qui porte une clause de mixité : la
capacité automatique n'est pas calculée, mais l'obligation reste servie.

- Bilan sur PROGRAMME SAISI : la clause est évaluée sur les logements entrés (déclenchée ≥ seuil,
  non déclenchée en dessous) — Saint-Denis Uavap.2 et Ud.2 (Udo), 15 % dès 30 logements.
- Comparatif : l'obligation de ZONE est citée (jamais un tiret muet), sans évaluation.
Les 2 zones à hauteur non résolue portant une clause chiffrée avec seuil sont Uavap et Udo (balayage
des 57 zones, reports/plu-fix-1) ; les 2AU de Bras-Panon / Saint-André ont une clause SANS seuil, jamais
évaluée par le moteur de bilan (ni avant ni après PLU-FIX-1).
"""
from __future__ import annotations

import os

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

DBURL = (os.environ.get("LABUSE_APP_DATABASE_URL")
         or os.environ.get("LABUSE_DATABASE_URL")
         or "postgresql+psycopg://openclaw@localhost:5432/labuse")
_ENGINE = create_engine(DBURL, future=True)

TEMOINS = [("97411000AB0006", "Uavap.2"), ("97411000AO0777", "Ud.2")]


@pytest.fixture()
def db():
    s = Session(_ENGINE)
    s.execute(text("SET default_transaction_read_only = on"))
    yield s
    s.rollback()
    s.close()


def _pid(db, idu):
    pid = db.execute(text("SELECT id FROM parcels WHERE idu=:i"), {"i": idu}).scalar()
    if pid is None:
        pytest.skip(f"{idu} absente de la base")
    return pid


@pytest.mark.parametrize("idu,article", TEMOINS)
def test_bilan_programme_saisi_evalue_la_mixite_sans_capacite(db, idu, article):
    from labuse.faisabilite.bilan import compute_bilan_servi, mixite_pour_programme
    pid = _pid(db, idu)
    b, _ = compute_bilan_servi(db, pid)
    assert b is None, "aucun bilan automatique sans capacité chiffrée"
    m60 = mixite_pour_programme(db, pid, 60, 4500.0)
    assert m60 and m60["declenchee"] and m60["quota_pct"] == 15 and article in (m60.get("article") or "")
    m5 = mixite_pour_programme(db, pid, 5, 400.0)
    assert m5 is not None and not m5["declenchee"]


@pytest.mark.parametrize("idu,article", TEMOINS)
def test_comparatif_cite_l_obligation_de_zone_sans_capacite(db, idu, article):
    from labuse.api.app import _compare_row
    from labuse.exports.blocs.comparatif import _mixite_txt
    from labuse.faisabilite.db import fiche_payload
    fa = fiche_payload(db, _pid(db, idu))
    assert not (fa.get("fourchette") or {}).get("surface_plancher_m2"), "aucune capacité chiffrée"
    txt = _mixite_txt(_compare_row({"idu": idu}, fa)) or ""
    assert "Obligation de mixité du règlement de zone" in txt and "15 %" in txt and article in txt
    assert "capacité non calculée" in txt and "accession sociale" not in txt.lower()
