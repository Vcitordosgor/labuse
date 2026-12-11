from types import SimpleNamespace as NS

import pytest
from shapely.geometry import box


def test_rampe_complete_reliee_et_place_accessible_par_le_petit_cote():
    from shapely.geometry import LineString
    from labuse.implantation.liaisons import rampe_droite
    scene = NS(voie_local=[LineString([(0, 0), (12, 0)])], assiette_local=box(0, 0, 12, 40),
               objets=[], ppr_rouge_local=None)
    def essai():
        return rampe_droite(scene, 20, 3.5, [box(2, 30, 4.5, 35)], [box(0, 24, 12, 30)], 2.5)
    rampe, n = essai()
    assert n == 1 and rampe.area == pytest.approx(24 * 3.5)
    scene.ppr_rouge_local = box(0, 8, 12, 11)
    assert essai() == (None, 0)
    scene.ppr_rouge_local = None
    scene.objets = [NS(kind="batiment_emprise", geom_local=box(0, 1, 12, 12))]
    assert essai() == (None, 0)
    scene.objets = []
    scene.voie_local = []
    assert essai() == (None, 0)


def test_composition_depuis_la_voie_sans_place_fantome():
    from shapely.geometry import LineString
    from shapely.ops import unary_union
    from labuse.implantation.geometrie import Frame, Scene
    from labuse.implantation.liaisons import _composer, _places_reliees
    scene = Scene(Frame(0, 0, 0), box(0, 0, 40, 50), box(3, 5, 37, 46), True, [LineString([(0, 0), (40, 0)])])
    conv = NS(rampe_largeur_m=3.5, allee_largeur_m=5, place_largeur_m=2.5, place_longueur_m=5)
    rampe, emprise, allee, places = _composer(scene, conv, 17, 26)
    assert len(places) == _places_reliees(places, [allee], 2.5) == 26
    assert emprise.area == pytest.approx(allee.area + 26 * 12.5)
    assert emprise.covers(unary_union(places))
    assert rampe.intersection(emprise).area == 0
    assert rampe.intersection(allee).length == pytest.approx(3.5)
    assert scene.zone_local.covers(emprise)
    scene.ppr_rouge_local = box(0, 5, 40, 10)
    assert _composer(scene, conv, 17, 26) is None


def test_surface_libre_sur_dalle_est_une_intersection():
    from labuse.implantation.capacite import _sol_sur_dalle
    from labuse.implantation.geometrie import Frame, Scene, Objet
    s = Scene(Frame(0, 0, 0), box(0, 0, 30, 30), box(1, 1, 29, 29), True, [])
    s.ajouter(Objet("espace_libre", box(0, 0, 10, 30)))
    s.ajouter(Objet("sous_sol_emprise", box(5, 0, 20, 20), niveau=-1))
    s.ajouter(Objet("sous_sol_emprise", box(6, 0, 20, 22), niveau=-2))
    assert _sol_sur_dalle(s) == 108
