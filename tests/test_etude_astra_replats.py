from dataclasses import replace
from itertools import combinations

from shapely.geometry import box
from labuse.implantation.conventions import charger
from labuse.implantation.geometrie import Frame, Scene, Objet
from labuse.implantation.replats import collecter, groupes, assemblages


def test_deux_petites_ailes_plutot_qu_une_longue_et_distance_stricte():
    murs = [box(3, 0, 27, 8), box(0, 0, 11, 8), box(17, 0, 29, 8)]
    assert groupes(murs, [5, 3, 3], 6) == [(1, 2)]
    assert groupes(murs, [5, 3, 3], 6.01) == []


def test_tous_les_couples_y_compris_les_ailes_non_voisines():
    murs = [box(x, y, x+8, y+10) for x in (0, 14, 30) for y in (0, 10, 20)]
    choix = groupes(murs, [2] * len(murs), 6)
    assert max(map(len, choix)) == 6
    for g in choix:
        assert all(murs[a].distance(murs[b]) >= 6 for a,b in combinations(g, 2))


def test_reperes_distincts_et_profondeurs_independantes(monkeypatch):
    from labuse.implantation import replats
    cv = charger()
    zone = box(-50, -50, 80, 80)
    def vide(t, f):
        return Scene(f, zone, zone, True, [])
    monkeypatch.setattr(replats, "scene_depuis", vide)
    stock = {}
    for origine, profondeur in [(Frame(0,0,45), 11), (Frame(40,0,20), 14)]:
        sc = vide(None, origine)
        sc.objets = [Objet("batiment_emprise", box(0,0,10,profondeur), ref="B"),
                     Objet("module", box(0,0,8,profondeur-2), niveau=0, ref="B")]
        collecter(stock, sc, replace(cv, profondeur_m=profondeur))
    assert not list(assemblages(stock, None, 6, 2))
    (scene, convention), = assemblages(stock, None, 6, 1)
    assert scene.profondeurs_ailes == {"P1": 11, "P2": 14}
    assert convention.profondeur_m == 14
    for mur, (forme, *_) in zip(scene.of("batiment_emprise"), stock.values()):
        assert scene.frame.to_world(mur.geom_local).symmetric_difference(forme).area < 1e-6
