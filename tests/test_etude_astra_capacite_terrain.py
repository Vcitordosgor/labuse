"""Contrôles des cotes de projet avant classement des plans."""
from types import SimpleNamespace as NS

import pytest

from labuse.implantation.capacite_terrain import bornes, bandes, choisir, limite_terrassement


def test_seuil_par_batiment_et_arrondi_vers_interieur():
    assert bornes(100, 104.2, 102, 1.4, 2.8) == 101.4
    assert bornes(100, 104.21, 102, 1.4, 2.8) is None
    assert bornes(100, 105, 101, 3, 2.8) == 102.2
    assert bornes(100, 105.61, 102, 20, 2.8) is None
    assert bornes(100, 100, 100, -0.01, 2.8) is None


def test_cote_limitee_meme_si_la_hauteur_d_etage_est_surchargee():
    assert limite_terrassement(NS(insee="97411"), NS(hauteur_etage_m=4)) < 3
    assert limite_terrassement(NS(insee="97418"), NS(hauteur_etage_m=2.8)) == 1.4


def test_bandes_ne_traversent_ni_trou_ni_lacune_du_mnt():
    import numpy as np
    from affine import Affine
    from shapely.geometry import box
    from labuse.implantation.relief_terrain import TerrainRaster

    z = np.repeat(np.array([[100., 101., 111., 112.]]), 6, axis=0)
    z[1, 0] = np.nan
    raster = TerrainRaster(z, Affine(5, 0, 0, 0, -5, 30), (0, 0, 20, 30), "test", 5, "test")
    zone = box(0, 0, 20, 30).difference(box(6, 12, 8, 18))
    parts = bandes(raster, zone, 4, 0)
    assert len(parts) == 3  # 112 m ouvre la tranche suivante, même si 111 m est proche.
    for part in parts:
        assert zone.covers(part)
        assert not part.intersects(box(0, 20, 5, 25))
        valeurs = raster.sous_emprise(part)
        assert max(valeurs) - min(valeurs) <= 1


def test_absence_de_relief_ne_vaut_pas_terrain_plat():
    scene = NS(of=lambda _: [object()])
    retenus, bilan = choisir([(None, (scene, NS(logements=12)), "", 3)],
                             NS(fond=None), NS(insee="97411"), None)
    assert not retenus and bilan["maximum_reglementaire"] == 12
    assert bilan["capacite_terrain"] is None
    assert "insuffisantes" in bilan["motif"]


def test_deux_sens_des_replats(monkeypatch):
    from labuse.implantation import capacite_terrain as ct
    monkeypatch.setattr(ct, "bandes", lambda *a: ["bas", "haut"])
    essais = ct.decoupages(None, None, 4)
    assert next(essais) == ("parallele", ["bas", "haut"])
    assert next(essais) == ("parallele", ["haut", "bas"])


def test_comptage_seul_ne_valide_pas_la_rampe():
    from labuse.implantation.service import _reserver_acces
    from labuse.implantation.controles import ControleReg, REUSSI, ECHOUE, A_CONFIRMER
    lignes = [ControleReg("Stationnement", "3 places", "3", REUSSI),
              ControleReg("Stationnement", "3 places", "2", ECHOUE)]
    _reserver_acces(lignes, {"motif": "Raccord non démontré."})
    assert [l.resultat for l in lignes] == [A_CONFIRMER, ECHOUE]
    assert "Raccord non démontré" in lignes[0].detail
