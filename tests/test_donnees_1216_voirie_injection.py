"""DONNEES-1216 (2) — la moisson `voirie_nom_bdtopo` passe par `injection_sure.remplacer_servie`
(garde INJECTION-SOLIDE) : staging contrôlée puis swap ; moisson vide / coupure réseau → refus,
table servie intacte. Base de TEST (`labuse_test`), transaction toujours ANNULÉE."""
from __future__ import annotations

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from labuse.ingestion import injection_sure as ijs
from labuse.ingestion import voirie_noms


class _Resp:
    def __init__(self, p):
        self._p = p

    def raise_for_status(self):
        return None

    def json(self):
        return self._p


class _Client:
    def __init__(self, pages=None, boom=None):
        self._pages, self._boom, self._i = pages or [], boom, 0

    def close(self):
        pass

    def get(self, *a, **k):
        if self._boom:
            raise self._boom
        p = self._pages[min(self._i, len(self._pages) - 1)]
        self._i += 1
        return _Resp(p)


def _troncon(cleabs, nom, x):
    return {"type": "Feature",
            "geometry": {"type": "LineString", "coordinates": [[55.50 + x, -21.10], [55.51 + x, -21.11]]},
            "properties": {"cleabs": cleabs, "nom_voie_ban_gauche": nom, "insee_commune_gauche": "97415"}}


@pytest.fixture()
def session(engine, monkeypatch):
    monkeypatch.setattr(ijs, "alerte_injection", lambda *a, **k: None)   # pas d'incident ops en test
    s = Session(engine)
    try:
        if s.execute(text("SELECT to_regclass('spatial_layers')")).scalar() is None:
            pytest.skip("base de test sans schéma")
        yield s
    finally:
        s.rollback()
        s.close()


def test_moisson_nominale_remplit_la_servie(session):
    page = {"features": [_troncon("TRONROUT1", "Rue de Paris", 0), _troncon("TRONROUT2", "RN1", 0.02),
                         _troncon("TRONROUT3", "", 0.04)]}          # sans nom → ignoré
    st = voirie_noms.moissonner(session, log=lambda *_: None, client=_Client(pages=[page]))
    assert st["nommes"] == 2
    noms = session.execute(text("SELECT nom FROM voirie_nom_bdtopo ORDER BY cleabs")).scalars().all()
    assert noms == ["Rue de Paris", "RN1"]


@pytest.mark.parametrize("client,attendu", [
    (_Client(pages=[{"features": []}]), "vide"),
    (_Client(boom=ConnectionError("WFS coupé")), "ConnectionError"),
])
def test_moisson_cassee_refusee_servie_intacte(session, client, attendu):
    voirie_noms.moissonner(session, log=lambda *_: None,
                           client=_Client(pages=[{"features": [_troncon("TRONROUT9", "Rue A", 0)]}]))
    session.execute(text("SAVEPOINT avant_casse"))
    with pytest.raises(ijs.InjectionRefusee) as ei:
        voirie_noms.moissonner(session, log=lambda *_: None, client=client)
    assert attendu in ei.value.verdict.resume()
    session.execute(text("ROLLBACK TO SAVEPOINT avant_casse"))
    assert session.execute(text("SELECT count(*) FROM voirie_nom_bdtopo")).scalar() == 1
