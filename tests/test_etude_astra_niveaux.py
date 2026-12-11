from types import SimpleNamespace as NS
from xml.etree import ElementTree

import pytest
from shapely.geometry import box

from labuse.exports.etude_dxf import dxf
from labuse.implantation.niveaux import coupe, modele
from labuse.implantation.service import _feature


def coupe_test(trou=False):
    x, y = 330000, 7670000
    def cellule(n, a, b, d=0):
        return NS(kind="module", ref="B", niveau=n, geom_world=box(x+a, y-1+d, x+b, y+1+d),
                  geom_local=box(a, d-1, b, d+1), type_logement="T2", comble=False)
    sc = NS(scene=NS(objets=[cellule(0, 0, 6), cellule(1, 0, 4), cellule(1, 7, 9, 4)]),
            conventions=NS(hauteur_etage_m=3))
    ctx = NS(axe=dict(ox=x, oy=y, ux=1, uy=0, L=10),
             tn_section=[dict(d_m=0, alt_m=100), dict(d_m=5, alt_m=None if trou else 102), dict(d_m=10, alt_m=104)])
    return modele(sc, ctx, _feature)


def test_coupe_reelle_sans_projection_des_volumes_voisins():
    m = coupe_test()
    assert m["niveau_zero_estime_m"] == 101.2
    assert [(s["niveau"], s["a"]) for s in m["sections"]] == [(0, 6), (1, 4)]
    assert len([f for f in m["objets"] if f["properties"]["kind"] == "module"]) == 3
    ElementTree.fromstring(coupe(m))
    assert "profil altimétrique incomplet" in coupe(coupe_test(trou=True))


def test_dxf_fige_par_niveau():
    p = {"revision_id": "ER-" + "0"*32, "variantes": [
        {"ref": "votre_programme", "geojson": {"features": []}, "modele_niveaux": coupe_test()}]}
    data = dxf(p, "votre_programme")
    assert b"N01_MODULE_T2" in data and b"N00_MODULE_T2" in data
    assert b"330000.0000" in data and b"7670001.0000" in data
    assert data.count(b"POLYLINE") == 4 and data.endswith(b"EOF\r\n")
    with pytest.raises(ValueError):
        dxf(p, "optimisation")
