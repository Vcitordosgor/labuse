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
