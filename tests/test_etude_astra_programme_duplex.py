"""La demande porte sur des logements et le pavage sur leurs modules de plancher."""
from collections import Counter
from dataclasses import replace
from types import SimpleNamespace

import pytest
from shapely.geometry import Polygon, box

from labuse.implantation.capacite import paires_duplex
from labuse.implantation.conventions import charger
from labuse.implantation.geometrie import _tiler_modules
from labuse.implantation.service import _modules_retenus, _programme_vers_demande


def demi(niveau, geom, ref="B"):
    return SimpleNamespace(type_logement="T4 duplex", ref=ref, niveau=niveau, geom_local=geom)


def test_le_pavage_reserve_deux_demi_modules_pour_un_logement_en_duplex():
    conv = charger()
    # Même largeur par module pour isoler l'effet du nombre de planchers.
    simple = conv.modules["T2"]
    double = replace(simple, type="T4 duplex", base="T4", pieces=4, duplex=True,
                     surface_m2=2 * simple.surface_m2, varangue_m2=2 * simple.varangue_m2)
    conv = replace(conv, modules={"T2": simple, double.type: double}, max_logements_par_noyau=8,
                   longueur_max_coursive_par_noyau_m=150)
    longueur = conv.largeur_noyau_m() + 6 * conv.largeur_module("T2")
    demande, sequence, _ = _programme_vers_demande({"lignes": [
        {"type": "T2", "nombre": 1, "surface_m2": simple.surface_m2},
        {"type": "T4", "nombre": 1, "surface_m2": double.surface_m2, "duplex": True},
    ]})
    assert demande == {"T2": 1, double.type: 1}
    modules, noyaux = _tiler_modules(conv, 0, longueur, sequence)
    assert len(noyaux) == 1
    assert Counter(t for _, _, t in modules) == {"T2": 2, double.type: 4}


@pytest.mark.parametrize("niveau,ref", [(2, "B"), (1, "C")])
def test_la_reduction_ne_reunit_pas_deux_batiments_ou_deux_etages_distants(niveau, ref):
    contour = box(0, 0, 5, 10)
    assert not _modules_retenus([demi(0, contour), demi(niveau, contour, ref)], 1, True)


def test_la_reduction_ignore_les_fausses_superpositions_et_retient_la_paire_entiere():
    g = Polygon([(0, 0), (5, 0), (0, 10)])
    faux = Polygon([(0, 10), (5, 10), (5, 0)])
    pas_un_duplex = [demi(0, g), demi(1, faux)]
    bas, haut = demi(2, g), demi(3, g.reverse())
    modules = [haut, *pas_un_duplex, bas]
    assert paires_duplex(modules) == [(bas, haut)]
    assert _modules_retenus(modules, 1, True) == [bas, haut]


def test_deux_modules_sur_le_meme_contour_et_au_meme_etage_restent_ambigus():
    g = box(0, 0, 5, 10)
    assert not _modules_retenus([demi(0, g), demi(1, g), demi(1, g)], 1, True)



def test_le_retrait_pour_le_parking_compte_les_logements_perdus(monkeypatch):
    from labuse.implantation import capacite
    from labuse.implantation.moteur import retirer_pour_stationnement

    g = box(0, 0, 5, 10)
    niveaux = [demi(n, g) for n in (0, 1, 2)]  # un duplex et une moitié sans paire
    for o in niveaux:
        o.kind = "module"
    scene = SimpleNamespace(objets=niveaux.copy())
    scene.of = lambda kind: [o for o in scene.objets if o.kind == kind]
    conv = SimpleNamespace(modules={"T4 duplex": SimpleNamespace(duplex=True)})

    def imposer(scene, conv, regles, projet):
        nombre = sum(capacite._logements_par_type(scene.of("module"), conv).values())
        return 2 * nombre, {"T4 duplex": (nombre, 2)}, None

    monkeypatch.setattr(capacite, "_places_imposees", imposer)
    assert retirer_pour_stationnement(scene, conv, None, "collectif", 1) == 1
    assert scene.objets == niveaux[:1]
