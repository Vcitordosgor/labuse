from math import pi

import pytest
from shapely.geometry import Polygon, box
from shapely.prepared import prep

from labuse.implantation import manoeuvres as m


def test_raccords_de_niveau_et_marges_du_gabarit():
    assert m.profil_vertical(20, 3, 15) is None
    p = m.profil_vertical(25, 3, 15)
    assert p["profil"][0] == [0., 0.] and p["profil"][-1] == [25., -3.]
    assert 0 < p["garde_residuelle_mm"] < 120
    assert 12 < p["pente_pct"] < 15
    assert m.profil_vertical(2, 1, 15) is None


def test_enveloppe_tient_compte_des_retroviseurs_et_surplombs():
    depart, arrivee = (2,1,0), (12,1,0)
    assert m._passe([depart,arrivee], prep(box(0,0,16,2)))
    assert not m._passe([depart,arrivee], prep(box(0,0,15,2)))
    assert not m._passe([depart,arrivee], prep(box(0,.1,16,2)))


def test_tangentes_rejoignent_la_pose_dans_les_deux_sens_de_rotation():
    for sens in (-1,1):
        depart, arrivee = (0,0,0), (12,sens*9,sens*pi/2)
        chemins = m._tangentes(depart,arrivee)
        assert chemins
        for poses in chemins:
            assert poses[-1][:2] == pytest.approx(arrivee[:2])
            assert Polygon(m._coins(*poses[-1])).hausdorff_distance(Polygon(m._coins(*arrivee))) < 1e-8


def test_place_alignee_avec_la_rampe_et_place_isolee():
    rampe = Polygon([(0,2),(0,-2),(10,-2),(10,2)])
    allee = box(10,-2,16,2)
    resultat = m.tester_places(rampe, allee, [box(16,-1.25,21,1.25),box(30,-1.25,35,1.25)])
    assert resultat["numeros"] == [1] and resultat["places_avec_trajectoire"] == 1
    assert resultat["places_testees"] == 2 and resultat["exemple"]


def test_retour_en_epingle_et_cases_voisines_occupees():
    # Deux files derrière une rampe droite. Le bas de rampe laisse la place
    # pour reprendre la manœuvre dans une traverse de cinq mètres.
    rampe = Polygon([(0,1.75),(0,-1.75),(30,-1.75),(30,1.75)])
    allee = box(30,-2.5,35,10).union(box(6,7,37,12))
    cases = [box(x,12,x+2.5,17) for x in (10,15,20,25,30)]
    resultat = m.tester_places(rampe,allee,cases)
    assert resultat["numeros"] == [1,2,3,4,5]
    assert resultat["exemple"] and "<polyline" in resultat["schema_svg"]
    assert len(resultat["changements_de_sens"]) == len(cases)
    assert min(resultat["changements_de_sens"]) >= 0


def test_changement_de_sens_ignore_les_poses_d_arret():
    poses = [(0,0,0),(2,0,0),(2,0,0),(1,0,0),(3,0,0)]
    assert m._changements_de_sens(poses) == 2
