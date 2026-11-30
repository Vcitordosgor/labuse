"""RETOUCHES-1129 (C, n° 53, accord Vic) — Étude de zone, structure d'âge « 20 % puis 0 % partout ».

Cause : `zone.age_structure_zone` convertissait une tranche MANQUANTE (colonnes `pop_1529`…`pop_75p` vides
dans `iris_rp`) en 0 (`int(v or 0)`) : des pourcentages FAUX servis sans avertissement.
Correction : une tranche sans donnée est servie « non renseignée » (n et pct à None) ; une tranche connue
sur une partie seulement des IRIS est rapportée à la population de CES IRIS et signalée ; la structure
porte `complete` + une note. Sur des données complètes, les pourcentages ne bougent pas (vérifié sur 80
zones réelles par le script de mesure, et ci-dessous par la formule).
"""
from __future__ import annotations

import pytest


def _ligne(**kw):
    base = {"n_iris": 3, "pop": 1000}
    for k in ("0014", "1529", "3044", "4559", "6074", "75p"):
        base[f"p{k}"] = kw.get(f"p{k}")
        base[f"pop{k}"] = kw.get(f"pop{k}", 1000 if kw.get(f"p{k}") is not None else None)
        base[f"null{k}"] = kw.get(f"null{k}", 0 if kw.get(f"p{k}") is not None else 3)
    return base


def test_donnees_completes_memes_pourcentages_qu_avant():
    from labuse import zone
    r = _ligne(p0014=200, p1529=150, p3044=220, p4559=210, p6074=150, p75p=70)
    out = zone._tranches_age(r)
    assert [t["pct"] for t in out["tranches"]] == [20, 15, 22, 21, 15, 7]
    assert [t["n"] for t in out["tranches"]] == [200, 150, 220, 210, 150, 70]
    assert out["complete"] is True and out["note"] is None


def test_tranches_absentes_jamais_zero_pourcent():
    """Le cas de la capture : 0-14 renseignée, les cinq autres vides → plus jamais « 0 % »."""
    from labuse import zone
    out = zone._tranches_age(_ligne(p0014=200))
    pct = [t["pct"] for t in out["tranches"]]
    assert pct[0] == 20
    assert pct[1:] == [None] * 5, "une tranche sans donnée n'est pas 0 %"
    assert out["complete"] is False and "non renseignée" in out["note"]


def test_tranche_partielle_rapportee_aux_iris_renseignes():
    from labuse import zone
    r = _ligne(p0014=200, p1529=60, p3044=220, p4559=210, p6074=150, p75p=70)
    r["pop1529"], r["null1529"] = 400, 1      # 15-29 connue sur 2 IRIS sur 3 (400 habitants)
    out = zone._tranches_age(r)
    t = out["tranches"][1]
    assert t["pct"] == 15 and t["partielle"] is True
    assert out["complete"] is False


@pytest.mark.db
@pytest.mark.reel
def test_base_reelle_complete_inchangee():
    """Sur la base locale (iris_rp complète) : une zone réelle garde exactement ses pourcentages."""
    import json
    from sqlalchemy import create_engine, text
    from sqlalchemy.orm import Session
    from labuse import zone
    eng = create_engine("postgresql+psycopg://openclaw@localhost:5432/labuse",
                        connect_args={"options": "-c default_transaction_read_only=on"})
    with Session(eng) as s:
        g = s.execute(text("SELECT ST_AsGeoJSON(ST_Buffer(ST_Centroid(geom)::geography, 500)::geometry) "
                           "FROM parcels WHERE idu='97415000CP0755'")).scalar()
        out = zone.age_structure_zone(s, json.loads(g))
    assert out["complete"] is True
    # RP 2023 chargé (écriture autorisée du 30/11/2026) : 8 tranches du millésime 2023 (avant : RP 2022,
    # 6 tranches [22, 17, 22, 21, 13, 5]).
    assert "RP 2023" in out["millesime"]
    assert [t["pct"] for t in out["tranches"]] == [21, 5, 9, 18, 25, 10, 11, 2]
