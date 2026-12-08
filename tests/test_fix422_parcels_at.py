"""FIX-422 — la garde « parcelle introuvable » (CORRECTION-4, 140f13cba) prenait « at » de
`GET /parcels/at?lon=…&lat=…` pour un IDU : elle testait le motif `/parcels/{idu}` sans regarder que
FastAPI sert d'abord la route fixe `/parcels/at` (déclarée avant) → 422 `reference_mal_formee` sur le
clic carte (Remonter le temps, Scan patrimoine, Étude de zone, Dépôt agence) et le repli adresse.

Sans base : `get_db` est remplacé par une fausse session (aucune écriture, aucun Postgres)."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient


class _Res:
    def __init__(self, row):
        self._row = row

    def first(self):
        return self._row

    def scalar(self):
        return self._row[0] if self._row else None


class _FausseSession:
    """Cadastre présent, une seule parcelle 97411000AB0001 ; « at » et 9741100 n'y sont pas."""

    def execute(self, sql, params=None, **_k):
        q = str(sql)
        if "to_regclass" in q:
            return _Res((True,))
        if "ST_Contains" in q:
            return _Res(("97411000AB0001",))
        if "FROM parcels WHERE idu" in q:
            return _Res(("97411000AB0001",) if (params or {}).get("i") == "97411000AB0001" else None)
        return _Res(None)


@pytest.fixture()
def client():
    from labuse.api import app as A
    yield A, TestClient(A.app, raise_server_exceptions=False)
    A.app.dependency_overrides.pop(A.get_db, None)


def test_parcels_at_n_est_pas_pris_pour_un_idu(client):
    A, c = client
    A.app.dependency_overrides[A.get_db] = lambda: _FausseSession()
    r = c.get("/parcels/at", params={"lon": 55.45, "lat": -20.88})
    assert r.status_code == 200, (r.status_code, r.text)
    assert r.json() == {"idu": "97411000AB0001", "distance_m": 0.0}


def test_la_garde_reste_active_sur_parcels_idu(client):
    A, c = client
    A.app.dependency_overrides[A.get_db] = lambda: _FausseSession()
    r = c.get("/parcels/9741100")
    assert r.status_code == 422 and r.json()["detail"]["code"] == "reference_mal_formee", r.text
