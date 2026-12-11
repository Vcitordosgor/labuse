import pytest
from shapely.affinity import rotate, translate
from shapely.geometry import Polygon, box

from labuse.implantation import manoeuvres as m


@pytest.mark.parametrize('angle', [0, 37, 90, 171])
def test_descente_rectiligne_dans_une_case_qui_prolonge_un_palier_court(angle):
    def orienter(g):
        return translate(rotate(g, angle, origin=(0, 0)), 330000, 7670000)
    rampe = orienter(Polygon([(0,2),(0,-2),(10,-2),(10,2)]))
    allee = orienter(box(10,-2,11,2))
    case = orienter(box(11,-1.25,16,1.25))
    suite = m.tester_places(rampe, allee, [case], virages_a_plat=True)
    assert suite['numeros'] == [1] and suite['changements_de_sens'] == [0]


def test_une_place_atteinte_en_braquant_sur_la_pente_ne_compte_pas():
    rampe = Polygon([(0,1.75),(0,-1.75),(30,-1.75),(30,1.75)])
    allee = box(30,-2.5,35,10).union(box(6,7,37,12))
    cases = [box(x,12,x+2.5,17) for x in (10,15,20,25,30)]
    assert m.tester_places(rampe, allee, cases)['places_avec_trajectoire'] == 5
    strict = m.tester_places(rampe, allee, cases, virages_a_plat=True)
    assert strict['virages_a_plat'] and strict['places_avec_trajectoire'] < 5
    assert len(strict['numeros']) == len(strict['changements_de_sens'])


def test_chaque_place_atteinte_dispose_de_son_trajet_dans_le_schema():
    from xml.etree import ElementTree
    rampe = Polygon([(0,2),(0,-2),(10,-2),(10,2)])
    allee = box(10,-10,28,10)
    r = m.tester_places(rampe, allee, [box(28,-1.25,33,1.25),box(28,1.5,33,4),box(46,8,51,10.5)], virages_a_plat=True)
    racine = ElementTree.fromstring(r['schema_svg'])
    groupes = [el for el in racine if el.get('id','').startswith('g-trajet-')]
    assert r['numeros'] == [1,2]
    assert [g.get('id') for g in groupes] == ['g-trajet-1','g-trajet-2']
    assert all(g[0].get('points') for g in groupes)
    assert groupes[0].get('style') is None and groupes[1].get('style') == 'display:none'


@pytest.mark.parametrize("sens", [1, -1])
def test_le_dessin_interpole_le_meme_arc_en_marche_avant_et_arriere(sens):
    from math import cos, dist, pi, sin
    cap = sens * pi / 6
    poses = [(0, 0, 0), (m.RAYON*sin(cap), m.RAYON*(1-cos(cap)), cap)]
    points = m._points_du_trajet(poses)
    assert len(points) > 2 and points[-1] == poses[-1][:2]
    assert all(dist(xy, (0, m.RAYON)) == pytest.approx(m.RAYON) for xy in points)
