from shapely.geometry import Polygon, box
from shapely.ops import unary_union
from labuse.implantation.urbain import travees
from labuse.implantation.conventions import charger


def test_plateau_oblique_trois_logements_et_noyau_sans_recouvrement():
    cv = charger()
    plateau = Polygon([(0, 0), (26, .8), (26, 10), (0, 10)])
    parts = travees(plateau, cv, ["T2", "T3", "T2"])
    assert sum(t is not None for t, _ in parts) == 3
    assert sum(t is None for t, _ in parts) == 1
    assert unary_union([g for _, g in parts]).symmetric_difference(plateau).area < 1e-7
    assert abs(sum(g.area for _, g in parts)-plateau.area) < 1e-7
    for t, g in parts:
        assert g.area >= (cv.empreinte_module_m2(t) if t else cv.surface_noyau_m2)-.01


def test_un_noyau_seul_ne_fait_pas_un_logement():
    assert not travees(box(0,0,6,9), charger(), ["T2", "T3"])


def test_parking_mixte_sans_empieter_sur_la_rampe_ni_le_noyau():
    from shapely.geometry import LineString
    from labuse.implantation.geometrie import Frame, Scene, Objet, poser_stationnement
    from labuse.implantation.urbain import hall_pied_de_cage

    terrain = box(0, 0, 24, 24)
    bati = box(0, 6, 22, 21)
    s = Scene(Frame(0, 0, 0), terrain, bati, True, [LineString([(0, 0), (24, 0)])])
    s.parking_rdc = s.plateau_urbain = True
    s.ajouter(Objet("batiment_emprise", bati))
    s.ajouter(Objet("noyau", box(10, 12, 13, 19), niveau=0))
    coursive = box(0, 19, 22, 21)
    for n in (0, 1):
        s.ajouter(Objet("coursive", coursive, niveau=n))
    hall_pied_de_cage(s)
    assert s.of("coursive")[0].geom_local.equals(box(10, 19, 13, 21))
    assert s.of("coursive")[1].geom_local.equals(coursive)
    rampe = box(18, 0, 22, 16)
    s.ajouter(Objet("rampe", rampe, niveau=-1))
    assert poser_stationnement(s, charger(), cible=2) == 2
    assert any(bati.covers(p.geom_local) for p in s.of("place"))
    obstacles = unary_union([rampe] + [o.geom_local for o in s.obstacles_sol()])
    for obj in s.of("place") + s.of("allee") + s.of("acces"):
        assert obstacles.intersection(obj.geom_local).area < 1e-6
