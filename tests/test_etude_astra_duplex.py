from types import SimpleNamespace
import pytest
from shapely.geometry import Polygon, box

from labuse.implantation.capacite import _affecter_duplex, _logements_par_type


CONV = SimpleNamespace(modules={"T4 duplex": SimpleNamespace(duplex=True)})


def demi(n, ref="A", g=None):
    return SimpleNamespace(type_logement="T4 duplex", ref=ref, niveau=n,
                           geom_local=box(0, 0, 3, 5) if g is None else g)


@pytest.mark.parametrize(("etages", "attendu"), [
    ([0, 1, 2], ["bas", "haut", "sans_paire"]),
    ([3, 1, 2, 0], ["haut", "haut", "bas", "bas"]),
    ([0, 2], ["sans_paire", "sans_paire"]),
    ([1, 1, 0], ["sans_paire", "sans_paire", "sans_paire"]),
    ([None, 1], ["sans_paire", "sans_paire"]),
])
def test_un_duplex_a_deux_niveaux_attribues_une_seule_fois(etages, attendu):
    modules = [demi(n) for n in etages]
    plan = _affecter_duplex(modules, CONV)
    assert [plan[id(m)] for m in modules] == attendu
    assert _logements_par_type(modules, CONV) == {"T4 duplex": attendu.count("bas")}


def test_deux_triangles_dans_la_meme_boite_ne_font_pas_un_duplex():
    a = demi(0, g=Polygon([(0, 0), (3, 0), (0, 5)]))
    b = demi(1, g=Polygon([(0, 5), (3, 5), (3, 0)]))
    assert a.geom_local.bounds == b.geom_local.bounds
    assert _logements_par_type([a, b], CONV)["T4 duplex"] == 0


def test_on_ne_compte_pas_de_paire_entre_batiments_et_le_sens_du_contour_est_indifferent():
    bas, haut = demi(1), demi(2, "B")
    assert _logements_par_type([bas, haut], CONV)["T4 duplex"] == 0
    haut.ref = bas.ref
    haut.geom_local = haut.geom_local.reverse()
    assert _logements_par_type([bas, haut], CONV)["T4 duplex"] == 1



def test_une_varangue_construite_sans_duplex_reste_dans_la_surface_totale_du_dessin():
    from labuse.implantation.decision import surfaces_plan
    p = {"hypotheses": {"varangues": {"T4 duplex": 12}}}
    v = {"programme": {"par_type": {"T4 duplex": 1},
                       "duplex": {"demi_modules_sans_paire": 1, "varangues_sans_paire_m2": 6}},
         "resume": {"sdp_m2": 100}, "distribution_niveaux": [{"coursive_m2": 5}]}
    s = surfaces_plan(p, v)
    assert s["varangues"] == 18 and s["avec_ouverts"] == 123 and s["clos_estime"] == 100
    del v["programme"]["duplex"]["varangues_sans_paire_m2"]
    assert surfaces_plan(p, v)["avec_ouverts"] is None
