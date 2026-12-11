from types import SimpleNamespace

import numpy as np
import pytest
from affine import Affine
from shapely.affinity import affine_transform
from shapely.geometry import box

from labuse.implantation.relief_terrain import TerrainRaster
from labuse.implantation.terrassements import volumes


def dessiner(altitudes, dalle, *, transformation=Affine.identity(), rdc=10):
    fond = TerrainRaster(np.array(altitudes, float), transformation, (), "essai", 1, "essai")
    a = transformation
    monde = affine_transform(dalle, [a.a, a.b, a.d, a.e, a.c, a.f])
    objets = [SimpleNamespace(geom_world=monde, ref="A", niveau=n) for n in (0, 1, 2)]
    return volumes(fond, objets, {"A": {"rdc_m": rdc}})


@pytest.mark.parametrize("rotation", [0, 37])
def test_coupe_partielle_et_niveaux_superposes_comptes_une_fois(rotation):
    # Chaque cellule de 4 m² contribue sur 0,75 × 0,75 de sa surface.
    a = Affine.translation(1000, 1000) * Affine.rotation(rotation) * Affine.scale(2, -2)
    res = dessiner([[12, 9], [10, 8]], box(.25, .25, 1.75, 1.75), transformation=a)
    assert res == {"emprise_m2": 9., "au_dessus_m3": 4.5, "au_dessous_m3": 6.8, "maille_m": 1}


def test_trou_nodata_hors_surface_et_sol_exactement_a_la_cote():
    dalle = box(0, 0, 3, 3).difference(box(1, 1, 2, 2))
    z = np.full((3, 3), 10.)
    z[1, 1] = np.nan
    assert dessiner(z, dalle) == {"emprise_m2": 8., "au_dessus_m3": 0., "au_dessous_m3": 0., "maille_m": 1}
    z[1, 2] = np.nan
    assert dessiner(z, dalle) is None
    assert dessiner(z, box(-.1, 0, 1, 1)) is None


def test_un_recouvrement_de_plateformes_invalide_le_total():
    terrain = TerrainRaster(np.ones((4, 4)), Affine.identity(), (), "essai", 1, "essai")
    a = SimpleNamespace(geom_world=box(0, 0, 2, 2), ref="A", niveau=0)
    b = SimpleNamespace(geom_world=box(1, 0, 3, 2), ref="B", niveau=0)
    assert volumes(terrain, [a, b], {"A": {"rdc_m": 1}, "B": {"rdc_m": 2}}) is None
