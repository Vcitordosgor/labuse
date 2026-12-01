"""ETUDE-REPRISE-3, étape 5 — une barre d'une limite séparative à l'autre (cause mesurée sur le banc : l'architecte
pose son bâtiment entre deux limites latérales face à face ; LABUSE n'essayait jamais cette paire, et ne savait
pas faire toucher les deux bouts). Règle générale, rouges d'abord, sans base.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from shapely.geometry import LineString, box


def _terrain():
    """Assiette 20 × 32 m ; voie à l'est ; latérales nord et sud (face à face, 32 m d'écart) ; fond à l'ouest
    long de 40 m (plus long que les latérales)."""
    assiette = box(0, 0, 20, 32)
    voie = LineString([(20, 0), (20, 32)])
    sud, nord, fond = LineString([(0, 0), (20, 0)]), LineString([(0, 32), (20, 32)]), LineString([(0, 0), (0, 32)])
    return SimpleNamespace(assiette=assiette, voie_edges=[voie], autres_edges=[fond, nord, sud],
                           autres_types=["rear", "side", "side"], autres_cadastrales=[True] * 3,
                           voie_hypothese=False, mitoyennes=())


def test_paire_face_a_face():
    from labuse.implantation.moteur import paire_face_a_face
    t = _terrain()
    assert set(paire_face_a_face(t, [0, 1, 2])) == {1, 2}


def test_variantes_mitoyennes_essaient_les_deux_limites_face_a_face():
    from labuse.implantation.moteur import variantes_mitoyennes
    t = _terrain()
    v = variantes_mitoyennes(t, {"limites_max": 2, "cotes": "toutes"})
    assert any(set(x) == {1, 2} for x in v)
    assert not any(set(x) == {1, 2} for x in variantes_mitoyennes(t, {"limites_max": 1, "cotes": "toutes"}))


def test_barre_traversante_touche_les_deux_bouts_et_le_reliquat_n_est_pas_du_logement():
    from labuse.implantation.conventions import charger
    from labuse.implantation.geometrie import Frame, scene_depuis
    from labuse.implantation.moteur import _construire
    conv = charger()
    zone = box(0, 0, 31.0, 18.0)            # repère local : les deux limites aux bouts x = 0 et x = 31
    t = SimpleNamespace(assiette=box(0, -5, 31, 23), zone_implantation=zone, zone_morceaux=(),
                        voie_edges=[LineString([(0, -5), (31, -5)])], ppr_rouge=None)
    sc = scene_depuis(t, Frame(ox=0.0, oy=0.0, angle_deg=0.0))
    n = _construire("traversante", sc, conv, niveaux=5, fraction=1.0)
    assert n >= 4
    emp = sc.of("batiment_emprise")
    assert len(emp) == 1
    x0, _y0, x1, _y1 = emp[0].geom_local.bounds
    assert x0 == pytest.approx(0.0, abs=0.3) and x1 == pytest.approx(31.0, abs=0.3)
    mods = [o for o in sc.of("module") if o.niveau == 0]
    noy = [o for o in sc.of("noyau") if o.niveau == 0]
    surf = sum(o.geom_local.area for o in mods + noy)
    assert surf == pytest.approx(31.0 * (conv.profondeur_m - conv.largeur_coursive_m), rel=0.02)


def test_traversante_refusee_si_la_bande_ne_va_pas_d_un_bout_a_l_autre():
    from labuse.implantation.conventions import charger
    from labuse.implantation.geometrie import Frame, scene_depuis
    from labuse.implantation.moteur import _construire
    from shapely.geometry import Polygon
    zone = Polygon([(0, 0), (31, 0), (31, 18), (20, 18), (20, 6), (0, 6)])     # bande pleine longueur trop mince
    t = SimpleNamespace(assiette=box(0, -5, 31, 23), zone_implantation=zone, zone_morceaux=(),
                        voie_edges=[LineString([(0, -5), (31, -5)])], ppr_rouge=None)
    sc = scene_depuis(t, Frame(ox=0.0, oy=0.0, angle_deg=0.0))
    assert _construire("traversante", sc, charger(), niveaux=3, fraction=1.0) == 0


def test_assemblage_les_cotes_de_toutes_les_parcelles_sont_cadastraux():
    """Assiette de deux parcelles : un côté porté par la SECONDE parcelle est un côté cadastral (posable en
    limite) quand la référence est l'union ; avec la seule première parcelle, il passait pour une coupe."""
    from labuse.gabarit.limites import Edge, _split_cotes
    p1, p2 = box(0, 0, 20, 15), box(0, 15, 20, 32)
    nord = Edge(LineString([(20, 32), (0, 32)]), "rear", 20.0)
    seul = _split_cotes([nord], p1.boundary)
    union = _split_cotes([nord], p1.union(p2).boundary)
    assert all(not e.cadastrale for e in seul)
    assert all(e.cadastrale for e in union)


def test_limite_decoupee_par_le_cadastre_est_une_seule_limite():
    """Segments alignés bout à bout, même voisin = une limite ; un coude franc, un autre voisin ou une autre
    nature séparent deux limites (MOTEUR-VERITE-FIX-4 : un voisin, une limite)."""
    from labuse.implantation.terrain import fusionner_limites
    segs = [LineString([(0, 0), (8, 0.5)]), LineString([(8, 0.5), (16, 0.8)]), LineString([(16, 0.8), (24, 1.0)]),
            LineString([(24, 1.0), (32, 1.2)]), LineString([(32, 1.2), (32, 20)])]
    e, _t, _c = fusionner_limites(segs, ["rear"] * 5, [True] * 5, ["V1"] * 5)
    assert len(e) == 2 and e[0].length == pytest.approx(32.0, abs=0.1)
    assert len(fusionner_limites(segs[:2], ["rear", "side"], [True, True], ["V1", "V1"])[0]) == 2
    assert len(fusionner_limites(segs[:2], ["rear", "rear"], [True, True], ["V1", "V2"])[0]) == 2
