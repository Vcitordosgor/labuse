from types import SimpleNamespace

from shapely.geometry import LineString, Polygon, box
from shapely.ops import unary_union

from labuse.implantation.geometrie import Frame, Scene, Objet, alignement_brise, adapter_plateaux
from labuse.implantation.controles import controle_implantation_limite, ECHOUE, REUSSI


def test_repartir_le_decrochement_a_chaque_etage():
    limite = LineString([(0, 0), (5, 0), (5.2, .4), (10, 0)])
    zone = Polygon([*limite.coords, (10, 12), (0, 12)])
    scene = Scene(Frame(0, 0, 0), zone, zone, False, [], plaquer_bas_force=True)
    scene.ajouter(Objet("batiment_emprise", box(1, .45, 9, 10), ref="B"))
    for n in range(3):
        scene.ajouter(Objet("noyau", box(1, .45, 3, 10), n, ref="B"))
        scene.ajouter(Objet("module", box(3, .45, 9, 10), n, ref="B"))
    adapter_plateaux(scene, limite)
    bati = scene.of("batiment_emprise")[0].geom_local
    assert bati.area > 8 * 9.55 and bati.difference(zone).area < 1e-8
    for n in range(3):
        pieces = [o.geom_local for o in scene.objets if o.niveau == n]
        assert unary_union(pieces).equals(bati)
        assert not pieces[0].intersection(pieces[1]).area


def test_un_sommet_ne_double_pas_le_lineaire():
    a, b = LineString([(0, 0), (10, 0)]), LineString([(10, 0), (20, 0)])
    assert alignement_brise(a, LineString([(10, 0), (10, 8)])) is None
    assert alignement_brise(a, LineString([(11, 0), (20, 0)])) is None
    t = SimpleNamespace(autres_edges=[a, b], mitoyennes=(0, 1), autres_types=["rear", "rear"])
    def controle(longueur):
        return controle_implantation_limite([box(0, 0, longueur, 8)], t,
            dict(limites_max=2, longueur_max_m=18), hauteur_m=5, recul_m=4).resultat
    assert controle(19) == ECHOUE
    assert controle(18) == REUSSI
