"""Composition réelle : exclusions, distances, noyaux et déterminisme."""
from shapely.geometry import box
from shapely.ops import unary_union
from labuse.implantation.conventions import charger
from labuse.implantation.geometrie import Frame, Scene
from labuse.implantation.moteur import _composer_fragments


def test_composer_conserve_exclusions_distances_et_modules():
    zone = box(0, 0, 90, 60).difference(box(35, 20, 55, 40))
    morceau = box(110, 0, 150, 25)
    def run():
        scene = Scene(Frame(0, 0, 0), box(0, 0, 150, 60), zone, True, [],
                      morceaux_local=[morceau])
        n = _composer_fragments(scene, charger(), niveaux=3,
                                repartition=['T2', 'T3', 'T4'], ecart_m=6, maximum=5)
        return n, scene
    n, scene = run()
    batiments = scene.of('batiment_emprise')
    assert len(batiments) >= 3
    assert any(morceau.covers(b.geom_local) for b in batiments)
    for i, b in enumerate(batiments):
        assert unary_union([zone, morceau]).buffer(1e-7).covers(b.geom_local)
        assert all(b.geom_local.distance(a.geom_local) >= 6 - 1e-6 for a in batiments[:i] if a.ref != b.ref)
        assert any(o.ref == b.ref for o in scene.of('noyau'))
        assert any(o.ref == b.ref for o in scene.of('coursive'))
    assert len(scene.of('module')) == 3 * n
    n2, scene2 = run()
    assert n == n2
    assert [o.geom_local.wkb for o in scene.objets] == [o.geom_local.wkb for o in scene2.objets]


def test_composer_ne_force_pas_un_volume_dans_une_bande_trop_etroite():
    zone = box(0, 0, 80, 2)
    scene = Scene(Frame(0, 0, 0), zone, zone, True, [])
    assert _composer_fragments(scene, charger(), niveaux=3,
                               repartition=['T3'], ecart_m=6, maximum=5) == 0
    assert scene.objets == []
