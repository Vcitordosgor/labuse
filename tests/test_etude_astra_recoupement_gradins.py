from types import SimpleNamespace
import pytest
from shapely.geometry import LineString, box
from labuse.implantation.geometrie import Frame, Objet
from labuse.implantation.recoupement_sous_sol import comparer


def objets(niveau_ss=97):
    parc = box(0,0,10,10)
    places = [Objet("sous_sol_emprise",parc,niveau=-1),
              Objet("place_ss",box(0,0,2,5),niveau=-1), Objet("place_ss",box(3,0,6,5),niveau=-1)]
    s=SimpleNamespace(sous_sol={"liaison":{"plancher_m":niveau_ss}},frame=Frame(0,0,0),
                      of=lambda kind:[o for o in places if o.kind==kind])
    return s,[Objet("module",box(0,0,4,10),ref="A",niveau=0),Objet("noyau",box(8,0,10,10),ref="B",niveau=0)]


def test_comparaison_sans_epaisseur_inventee_et_places_entieres():
    s,d= objets()
    axe=LineString([(-5,5),(15,5)])
    res=comparer(s,d,{"A":{"rdc_m":98.43},"B":{"rdc_m":100}},axe)
    assert res["plancher_m"]==97 and res["minimum_m"]==pytest.approx(1.43)
    assert res["sous_vehicule_m2"]==40 and res["places_entieres"]==1
    assert res["segments"]==[[5,15]]
    d[0].geom_local=box(0.0000001,0,4,10)
    assert comparer(s,d,{"A":{"rdc_m":98.43},"B":{"rdc_m":100}},axe)["places_entieres"]==1
    d[0].geom_local=box(.001,0,4,10)
    assert comparer(s,d,{"A":{"rdc_m":98.43},"B":{"rdc_m":100}},axe)["places_entieres"]==0
    d[0].niveau=1
    res=comparer(s,d,{"B":{"rdc_m":100}},axe)
    assert res["minimum_m"]==3 and res["sous_vehicule_m2"]==0


def test_absence_de_cote_ou_sans_contour_commun():
    s,d=objets(None)
    axe=LineString([(-5,-1),(15,-1)])
    assert comparer(s,d,{},axe) is None
    s,d=objets()
    assert comparer(s,[Objet("module",box(10,0,20,10),ref="X",niveau=0)],{"X":{"rdc_m":100}},axe) is None
    assert comparer(s,d,{"A":{"rdc_m":100},"B":{"rdc_m":100}},axe)["segments"]==[]
