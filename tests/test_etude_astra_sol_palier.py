"""La rampe dessinée et la projection du parking consomment la même assiette que le bâti."""
from types import SimpleNamespace
from unittest.mock import patch

from shapely.geometry import box
from labuse.implantation.liaisons import _agrandir_palier, _sol_disponible


def scene_et_traces():
    scene = SimpleNamespace(assiette_local=box(0, 0, 20, 10), objets=[
        SimpleNamespace(kind="batiment_emprise", geom_local=box(0, 0, 5, 10)),
        SimpleNamespace(kind="acces", geom_local=box(15, 0, 16, 10)),
        # Cette ancienne rampe sera remplacée par la solution essayée.
        SimpleNamespace(kind="rampe", geom_local=box(1, 0, 18, 8)),
    ])
    projet = (box(9, 0, 11, 5), box(2, 0, 10, 10), box(6, 2, 7, 7), [])
    return scene, projet


def test_sol_libre_apres_recoupement_de_la_rampe_du_sous_sol_du_bati_et_de_lacces():
    scene, projet = scene_et_traces()
    assert _sol_disponible(scene, projet) == 85


def test_ne_pas_accepter_un_palier_si_le_sol_disponible_est_insuffisant():
    scene, projet = scene_et_traces()
    with patch("labuse.implantation.rampe_laterale.laterale", return_value=projet):
        assert _agrandir_palier(scene, None, None, None, 15, 4, 18, 6, minimum_sol=86) is None
