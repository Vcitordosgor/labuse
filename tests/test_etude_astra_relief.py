import numpy as np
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


def test_region_commune_sans_lidar_independante_du_fichier_local(tmp_path, monkeypatch):
    from contextlib import nullcontext
    from unittest.mock import Mock
    from labuse.implantation.relief_terrain import charger, LIVRAISON_REGIONALE

    session = Mock()
    session.begin_nested.side_effect = lambda: nullcontext()
    region = (0, 100, [[125.] * 20 for _ in range(20)])
    session.execute.return_value.first.side_effect = [None, region, None, region, None, None]
    chemin = tmp_path / "reunion.tif"
    monkeypatch.setenv("LABUSE_MNT5M_PATH", str(chemin))
    a = charger(session, box(40,40,60,60))
    chemin.write_bytes(b"fichier divergent sur un second poste")
    b = charger(session, box(40,40,60,60))
    assert session.execute.call_args_list[1].args[1] == {
        "x0": 22.5, "y0": 22.5, "x1": 77.5, "y1": 77.5,
    }
    assert a.empreinte == b.empreinte and a.pas == b.pas == 5
    assert a.source == b.source == LIVRAISON_REGIONALE
    assert a.lire([Point(50,50)]) == b.lire([Point(50,50)]) == [125.]
    assert charger(session, box(40,40,60,60)) is None


def test_import_regional_refuse_un_fichier_non_identifie_avant_connexion(tmp_path):
    import subprocess
    from pathlib import Path

    chemin = tmp_path / "reunion.tif"
    chemin.write_bytes(b"datum inconnu")
    script = Path(__file__).resolve().parents[1] / "scripts" / "etude_importer_relief.sh"
    p = subprocess.run(["bash", script, chemin, "sans_connexion"], capture_output=True, text=True)
    assert p.returncode != 0 and "Livraison régionale non reconnue" in p.stderr
