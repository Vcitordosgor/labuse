"""Maisons sur un seul terrain, sans division ni transformation en collectif."""
import pytest
from shapely.geometry import box
from shapely.ops import unary_union

from labuse.implantation.maisons import grille
from labuse.implantation.conventions import charger
from labuse.implantation.service import valider_entree_etude


@pytest.mark.parametrize("rang", [1, 2])
def test_trames_sur_assiette_evidee(rang):
    terrain = box(0, 0, 65, 50).difference(box(0, 0, 18, 30))
    c = charger()
    surface = c.empreinte_module_m2("T4")
    groupes = list(grille(terrain, surface, c.largeur_module("T4"), rang, 6, 0))
    assert max(map(len, groupes)) == rang
    blocs = [unary_union(g) for g in groupes]
    for i, bloc in enumerate(blocs):
        assert terrain.covers(bloc)
        assert bloc.area == pytest.approx(surface * len(groupes[i]))
        assert all(bloc.distance(autre) >= 6 - 1e-6 for autre in blocs[:i])


def test_maisons_programme_et_stationnement():
    q = dict(idus=["97411000ZZ0001"], type_projet="maisons", stationnement="aerien",
             programme=dict(mode="maximum", parts={"T4": 100}))
    valider_entree_etude(q)
    for modif in (dict(stationnement="sous_sol"), dict(programme=dict(mode="maximum", parts={"T2": 100}))):
        with pytest.raises(ValueError, match="plain-pied"):
            valider_entree_etude(q | modif)
