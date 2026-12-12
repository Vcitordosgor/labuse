"""PERIMETRE-1 — gardes du filtre « Périmètre » côté serveur (sans base ni réseau : tournent dans le hook).

1. Avec un périmètre, la clause WHERE contient le ST_DWithin en mètres sur geom_2975, avec le point
   (lon/lat WGS84 transformé en 2975) et le rayon liés en paramètres.
2. Sans périmètre (ou périmètre incomplet), la clause est STRICTEMENT inchangée.
3. Le tri « distance » n'est accepté qu'avec un périmètre : sans lui, _q_v2_list retombe sur le tri
   « rang » et ne référence jamais les paramètres f_plon/f_plat (jamais un ORDER BY sur un paramètre non
   lié) ; avec lui, l'ORDER BY et la colonne distance_m lisent la distance au point.
"""
from __future__ import annotations

import pytest

from labuse.api import app as A

_BASE = dict(run_label="q_test", surface_min=None, surface_max=None, sdp_min=None,
             evenement=False, flags=None)
_PERIM = dict(perimetre_lon=55.4481, perimetre_lat=-20.8823, perimetre_rayon=1000)
_DWITHIN = ("ST_DWithin(p.geom_2975, "
            "ST_Transform(ST_SetSRID(ST_MakePoint(:f_plon, :f_plat), 4326), 2975), :f_pray)")


@pytest.fixture(autouse=True)
def _sans_base(monkeypatch):
    """_q_v2_where relit (cache 60 s) la présence de `droit_code` sur l'engine : on la fige, pour que ces
    gardes ne touchent aucune base (elles doivent passer dans le hook, base injoignable)."""
    from labuse import proprietaire_servi as ps
    monkeypatch.setattr(ps, "table_pm_proprietaire_global", lambda: "parcelle_personne_morale")


def test_clause_avec_perimetre_porte_point_et_rayon_en_metres():
    where, params = A._q_v2_where(**_BASE, **_PERIM)
    assert _DWITHIN in where
    assert params["f_plon"] == 55.4481
    assert params["f_plat"] == -20.8823
    assert params["f_pray"] == 1000          # mètres : geom_2975 est projetée (unité = m)


def test_clause_sans_perimetre_inchangee():
    sans, p_sans = A._q_v2_where(**_BASE)
    assert "ST_DWithin" not in sans
    assert not {"f_plon", "f_plat", "f_pray"} & set(p_sans)
    # périmètre incomplet (pas de rayon, ou pas de point) = aucun filtre, clause identique
    for partiel in ({"perimetre_lon": 55.4, "perimetre_lat": -20.9},
                    {"perimetre_rayon": 1000}):
        w, p = A._q_v2_where(**_BASE, **partiel)
        assert (w, p) == (sans, p_sans), partiel
    # le périmètre ajoute exactement sa condition, rien d'autre
    avec, p_avec = A._q_v2_where(**_BASE, **_PERIM)
    assert avec != sans
    assert {k: v for k, v in p_avec.items() if not k.startswith("f_p")} == p_sans


class _FakeResult:
    def mappings(self):
        return self

    def all(self):
        return []


class _FakeDb:
    """Session factice : capture le SQL de la liste, ne touche aucune base."""

    def __init__(self):
        self.sql: list[str] = []

    def execute(self, stmt, params=None):
        self.sql.append(str(stmt))
        return _FakeResult()


@pytest.fixture
def liste(monkeypatch):
    monkeypatch.setattr(A, "_cascade_run", lambda db, run_label=None: "q_test")
    for nom in ("_score_labuse_ready", "_zone_plu_ready", "_ban_ready", "_permits_ready"):
        monkeypatch.setattr(A, nom, lambda db: False)
    monkeypatch.setattr(A, "_score_v2_run_id", lambda db: 1)
    monkeypatch.setattr(A, "_sql_pmp", lambda db, alias: f"NULL::text AS pmp_{alias}")

    def run(sort, perimetre: bool) -> str:
        db = _FakeDb()
        where, params = A._q_v2_where(**_BASE, **(_PERIM if perimetre else {}))
        A._q_v2_list(db, None, 20, 0, extra_where=where, extra_params=params, sort=sort)
        assert len(db.sql) == 1
        return db.sql[0]
    return run


def test_tri_distance_refuse_sans_perimetre(liste):
    sql = liste("distance", perimetre=False)
    assert ":f_plon" not in sql and ":f_plat" not in sql     # aucun paramètre non lié
    assert "ST_Distance" not in sql
    assert "NULL::double precision AS distance_m" in sql
    # même SQL que le tri par défaut : le tri « distance » est tombé sur « rang »
    assert sql == liste("rang", perimetre=False)


def test_tri_distance_accepte_avec_perimetre(liste):
    sql = liste("distance", perimetre=True)
    assert A._PERIM_DIST_SQL + " AS distance_m" in sql
    assert f"ORDER BY {A._Q_V2_ORDERS['distance']}" in sql
    assert sql != liste("rang", perimetre=True)
