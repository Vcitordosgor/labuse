from xml.etree import ElementTree

import pytest
from shapely.geometry import LineString, Point, Polygon, box, shape

from labuse.implantation.entree_chaussee import virage_au_seuil


def essai(x, y, largeur=5, longueur=60):
    axe = Point(x, y)
    ligne = LineString([(x-longueur, y), (x+longueur, y)])
    rampe = Polygon([(x-2,y+5), (x+2,y+5), (x+2,y+35), (x-2,y+35)])
    return virage_au_seuil(ligne, axe, largeur, rampe, box(x-20,y+5,x+20,y+50), 3)


def test_trace_georeference_distinct_de_la_surface_a_lever():
    a = essai(330000, 7650000)
    assert a["sens_testes"] == 2 and a["essais"]
    for e in a["essais"]:
        assert e["hors_m2"] > 0
        assert e["dans_assiette_hors_rampe_m2"] <= e["hors_m2"]
        assert shape(e["trace"]).geom_type == "LineString"
        assert shape(e["emprise_a_lever"]).area > 0
        assert "viewBox" in ElementTree.fromstring(e["schema_svg"]).attrib


def test_reperes_translates_conservent_les_surfaces():
    a = essai(330000, 7650000)
    b = essai(347000, 7663000)
    assert [t["depuis"] for t in a["essais"]] == [t["depuis"] for t in b["essais"]]
    for e, f in zip(a["essais"], b["essais"], strict=True):
        assert e["hors_m2"] == pytest.approx(f["hors_m2"], abs=.01)


def test_absence_de_largeur_ou_de_recul():
    assert essai(330000, 7650000, largeur=None) is None
    assert essai(330000, 7650000, longueur=2)["essais"] == []
