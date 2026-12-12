"""Une case assez haute peut perdre son seul accès sous le plancher voisin."""
import pytest
from shapely.geometry import Polygon, box

from labuse.exports.coupes_parking import _trajets_sous_gradins, coupes_par_place


def test_zone_basse_qui_coupe_l_allee_et_place_non_numerotee_un():
    rampe = Polygon([(0, 2), (0, -2), (10, -2), (10, 2)])
    allee = box(10, -2, 20, 2)
    places = [(7, box(20, -1.25, 25, 1.25))]
    vide = Polygon()
    assert _trajets_sous_gradins(rampe, allee, places, {7}, vide, []) == {7}

    obstacle = box(15, -2, 16, 2)
    assert _trajets_sous_gradins(rampe, allee, places, {7}, obstacle, [(1.4, obstacle)]) == set()
    assert _trajets_sous_gradins(rampe, allee, places, {7}, vide, [(3, rampe)]) == set()
    with pytest.raises(ValueError, match="témoin"):
        _trajets_sous_gradins(rampe, allee, places, set(), vide, [])


def test_archive_sans_gradins_reste_indisponible():
    with pytest.raises(ValueError, match="indisponible"):
        coupes_par_place({"variantes": [{"ref": "plan"}]}, "plan")
