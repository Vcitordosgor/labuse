import numpy as np
import pytest
from affine import Affine
from shapely.geometry import Point, box

from labuse.implantation.relief_terrain import TerrainRaster


def grille():
    valeurs = np.full((30, 30), 100., dtype=np.float32)
    return TerrainRaster(valeurs, Affine(.5, 0, 0, 0, -.5, 15), (0, 0, 15, 15),
                         "grille de test", .5, "test")


def test_extreme_interieur_et_trou_sont_mesures_sur_les_cellules_natives():
    fond = grille()
    fond.valeurs[13, 11] = 92.
    trou = box(5, 7.5, 6.5, 9.5)
    emprise = box(1, 1, 14, 14)
    assert min(fond.sous_emprise(emprise)) == 92
    assert min(fond.sous_emprise(emprise.difference(trou))) == 100
    assert fond.lire([Point(5.75, 8.25), Point(-.25, 4)]) == [92., None]


def test_nodata_sous_plateforme_ou_bord_hors_fenetre_laisse_lextreme_inconnu():
    fond = grille()
    fond.valeurs[5, 5] = np.nan
    assert fond.sous_emprise(box(1, 1, 14, 14)) == []
    assert fond.sous_emprise(box(-.1, 0, 2, 2)) == []
    assert fond.lire([Point(2.75, 12.25)]) == [None]


@pytest.mark.parametrize("datum,attendu", [("REUN89", True), ("inconnu", False)])
def test_sans_lidar_lire_seulement_un_fond_regional_identifie(tmp_path, monkeypatch, datum, attendu):
    from types import SimpleNamespace
    import rasterio
    from labuse import config
    from labuse.gabarit import sol
    from labuse.implantation.relief_terrain import charger

    chemin = tmp_path / "reunion.tif"
    with rasterio.open(chemin, "w", driver="GTiff", count=1, width=20, height=20, dtype="float32",
                       crs="EPSG:2975", transform=Affine(5,0,0,0,-5,100), nodata=-99999.) as ds:
        ds.write(np.full((20,20), 125., dtype=np.float32), 1)
        ds.update_tags(SOURCE="IGN RGE ALTI", LIVRAISON="RGEALTI_2-0_5M_ASC_RGR92UTM40S-REUN89_D974_TEST",
                       VERTICAL_DATUM=datum)

    def hors_ligne(*args):
        raise OSError("pas de réseau")

    monkeypatch.setattr(sol, "_fetch_wms", hors_ligne)
    monkeypatch.setattr(config, "get_settings", lambda: SimpleNamespace(mnt5m_file=chemin))
    fond = charger(object(), box(40,40,60,60))
    assert (fond is not None) == attendu
    if attendu:
        assert fond.pas == 5 and fond.lire([Point(50,50)]) == [125.]
        assert "D974_TEST" in fond.libelle()

