"""ETUDE-REPRISE-3, étape 6 — deux barres sur deux limites face à face autour d'une cour, aux distances du
règlement ; condition « construction riveraine contiguë » modélisée. Rouges d'abord, sans base."""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from shapely.geometry import LineString, box


def _scene(zone):
    from labuse.implantation.geometrie import Frame, scene_depuis
    t = SimpleNamespace(assiette=box(-5, -5, 45, 50), zone_implantation=zone, zone_morceaux=(),
                        voie_edges=[LineString([(45, -5), (45, 50)])], ppr_rouge=None)
    return scene_depuis(t, Frame(ox=0.0, oy=0.0, angle_deg=0.0))


def test_deux_barres_chacune_sur_sa_limite_autour_d_une_cour():
    from labuse.implantation.conventions import charger
    from labuse.implantation.moteur import _construire
    conv = charger()
    sc = _scene(box(0, 0, 40, 45))              # limites face à face en y = 0 et y = 45
    n = _construire("deux_barres_limites", sc, conv, niveaux=3, fraction=1.0, distance_min_m=11.2)
    assert n > 0
    b1, b2 = sorted((o.geom_local for o in sc.of("batiment_emprise")), key=lambda g: g.bounds[1])
    assert b1.bounds[1] == pytest.approx(0.0, abs=0.1) and b2.bounds[3] == pytest.approx(45.0, abs=0.1)
    assert b1.distance(b2) >= 11.2 - 1e-6        # cour ≥ distance entre bâtiments du règlement


def test_deux_barres_limites_refusees_si_la_cour_est_trop_etroite():
    from labuse.implantation.conventions import charger
    from labuse.implantation.moteur import _construire
    sc = _scene(box(0, 0, 40, 33))
    assert _construire("deux_barres_limites", sc, charger(), niveaux=3, fraction=1.0, distance_min_m=11.2) == 0


def test_construction_riveraine_contigue_seule_limite_eligible():
    from labuse.implantation.moteur import variantes_mitoyennes
    t = SimpleNamespace(voie_edges=[LineString([(0, 0), (30, 0)])], voie_hypothese=False,
                        autres_edges=[LineString([(0, 0), (0, 40)]), LineString([(30, 0), (30, 40)]),
                                      LineString([(0, 40), (30, 40)])],
                        autres_types=["side", "side", "rear"], autres_cadastrales=[True] * 3,
                        limites_riveraines=(False, True, False))
    v = variantes_mitoyennes(t, {"limites_max": 1, "cotes": "toutes", "riveraine_contigue": True})
    assert v == [(1,)]
    t.limites_riveraines = ()
    assert variantes_mitoyennes(t, {"limites_max": 1, "cotes": "toutes", "riveraine_contigue": True}) == []


def test_saint_paul_u1f_une_limite_riveraine_citee():
    from labuse.implantation.regles import charger
    il = charger("97415", "U1f").implantation_limite
    assert il and il["limites_max"] == 1 and il["riveraine_contigue"] and il["hauteur_max_m"] == 9.0
    assert il["article"] == "U1 7.2" and "construction riveraine contiguë" in il["citation"]
