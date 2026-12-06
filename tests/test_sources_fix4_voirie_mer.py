"""SOURCES-FIX-4 — un tronçon entièrement en mer (viaduc NRL) ne fait plus échouer la voirie entière."""
from shapely.geometry import LineString, Polygon, mapping

from labuse.ingestion.voirie_communes import ContoursCommunaux


def _contours():
    # deux « communes » carrées côte à côte (degrés, autour de Saint-Denis)
    a = Polygon([(55.40, -20.90), (55.45, -20.90), (55.45, -20.95), (55.40, -20.95)])
    b = Polygon([(55.45, -20.90), (55.50, -20.90), (55.50, -20.95), (55.45, -20.95)])
    return ContoursCommunaux([{"properties": {"nom": "A"}, "geometry": mapping(a)},
                              {"properties": {"nom": "B"}, "geometry": mapping(b)}])


def test_troncon_en_mer_va_a_la_commune_la_plus_proche():
    c = _contours()
    en_mer = LineString([(55.41, -20.895), (55.42, -20.895)])   # ~550 m au nord de A, hors contours
    assert c.commune(en_mer) == "A"


def test_troncon_tres_loin_refuse():
    import pytest
    c = _contours()
    with pytest.raises(ValueError):
        c.commune(LineString([(56.0, -20.0), (56.1, -20.0)]))


def test_troncon_a_cheval_plus_grande_longueur():
    c = _contours()
    assert c.commune(LineString([(55.44, -20.92), (55.47, -20.92)])) == "B"
