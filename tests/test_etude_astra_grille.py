import pytest
from shapely.geometry import LineString, box

from labuse.implantation.geometrie import _bande_x


@pytest.mark.parametrize("fin",[7,12,16,19,21,24,28,30])
def test_la_meme_ligne_de_grille_respecte_la_fraction_et_le_trou(fin):
    zone = box(0,0,30,10).difference(box(11,2,17,8))
    abscisses = [i*.25 for i in range(4*fin+1)]
    libres = [x for x in abscisses if zone.covers(LineString([(x,1),(x,9)]))]
    intervalles = []
    for x in libres:
        if intervalles and x == intervalles[-1][1]+.25:
            intervalles[-1][1] = x
        else:
            intervalles.append([x,x])
    admissibles = [ab for ab in intervalles if ab[1]-ab[0]>=8]
    attendu = max(admissibles,key=lambda ab:ab[1]-ab[0]) if admissibles else None
    assert _bande_x(zone,1,9,0,fin) == (tuple(attendu) if attendu else None)


def test_pavage_ne_partage_pas_les_objets_entre_variantes_ni_les_exclusions():
    from labuse.implantation.conventions import charger
    from labuse.implantation.geometrie import Frame, Scene, poser_stationnement
    conv = charger()
    terrain = box(0,0,45,38)
    repere = Frame(0,0,0)
    def scene():
        return Scene(repere,terrain,terrain,True,[LineString([(0,0),(45,0)])])
    a,b = scene(),scene()
    na = poser_stationnement(a,conv,cible=8)
    assert na == 8
    a.stationnement_note["cotes"].append("altérée")
    assert poser_stationnement(b,conv,cible=8) == na
    assert b.stationnement_note["cotes"] != a.stationnement_note["cotes"]
    assert a.of("place")[0] is not b.of("place")[0]
    assert [o.geom_local.wkb for o in a.objets] == [o.geom_local.wkb for o in b.objets]
    ferme = scene()
    ferme.ppr_rouge_local = terrain
    assert poser_stationnement(ferme,conv,cible=8) == 0
