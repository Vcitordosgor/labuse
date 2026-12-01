"""ETUDE-REPRISE-2, étape 4 — plusieurs morceaux et formes.

Utiliser TOUTES les parties constructibles du terrain (pas la seule plus grande), et dessiner deux barres ou
plus, des L, des U, des plots autour d'un cœur d'îlot, avec les distances entre bâtiments du règlement.
Rouges d'abord. Sans base : géométries synthétiques.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from shapely.geometry import LineString, box
from shapely.ops import unary_union


def _conv():
    from labuse.implantation.conventions import charger
    return charger()


def _terrain(assiette, zone, morceaux=()):
    return SimpleNamespace(assiette=assiette, zone_implantation=zone, zone_morceaux=tuple(morceaux),
                           voie_edges=[LineString([(assiette.bounds[0], assiette.bounds[1]),
                                                   (assiette.bounds[2], assiette.bounds[1])])],
                           ppr_rouge=None)


def _scene(zone, morceaux=()):
    from labuse.implantation.geometrie import Frame, scene_depuis
    assiette = box(*zone.bounds).union(unary_union(list(morceaux))) if morceaux else box(*zone.bounds)
    t = _terrain(box(*assiette.bounds), zone, morceaux)
    return scene_depuis(t, Frame(ox=0.0, oy=0.0, angle_deg=0.0)), t


def _batis(scene):
    return [o.geom_local for o in scene.of("batiment_emprise")]


def _par_ref(scene):
    d = {}
    for o in scene.of("batiment_emprise"):
        d.setdefault(o.ref, []).append(o.geom_local)
    return {k: unary_union(v) for k, v in d.items()}


# ---------------------------------------------------------------- morceaux
def test_terrain_garde_les_autres_morceaux_constructibles():
    """La zone d'implantation reste le plus grand morceau (chaîne inchangée), et les AUTRES morceaux
    utilisables sont gardés à part (au lieu d'être jetés)."""
    from labuse.implantation.terrain import morceaux_utiles
    grand, petit, eclat = box(0, 0, 40, 30), box(60, 0, 85, 20), box(100, 0, 102, 2)
    m = morceaux_utiles(unary_union([grand, petit, eclat]), largeur_min_m=8.0)
    assert len(m) == 1 and m[0].equals(petit)


def test_scene_porte_les_morceaux():
    sc, _t = _scene(box(0, 0, 40, 30), [box(60, 0, 85, 20)])
    assert len(sc.morceaux_local) == 1


def test_construire_utilise_les_morceaux():
    """Avec `morceaux`, un bâtiment est posé dans chaque autre morceau assez grand, à distance réglementaire des
    autres bâtiments ; sans, rien n'y est posé (comportement d'origine)."""
    from labuse.implantation.moteur import _construire
    conv = _conv()
    sc, _t = _scene(box(0, 0, 40, 30), [box(60, 0, 90, 25)])
    n0 = _construire("barre", sc, conv, niveaux=3, fraction=1.0)
    assert n0 > 0 and len(_batis(sc)) == 1
    sc2, _t = _scene(box(0, 0, 40, 30), [box(60, 0, 90, 25)])
    n1 = _construire("barre", sc2, conv, niveaux=3, fraction=1.0, morceaux=True, distance_min_m=10.0)
    assert n1 > n0
    batis = _batis(sc2)
    assert len(batis) == 2
    assert any(b.within(box(60, 0, 90, 25).buffer(1e-6)) for b in batis)
    assert batis[0].distance(batis[1]) >= 10.0 - 1e-6


# ---------------------------------------------------------------- formes
def test_forme_L_une_aile_contigue():
    from labuse.implantation.moteur import _construire
    conv = _conv()
    sc, _t = _scene(box(0, 0, 50, 45))
    n = _construire("en_L", sc, conv, niveaux=3, fraction=1.0)
    assert n > 0
    refs = _par_ref(sc)
    assert len(refs) == 1                                    # un seul bâtiment (ailes contiguës)
    b = next(iter(refs.values()))
    assert b.geom_type == "Polygon"                          # d'un seul tenant
    minx, miny, maxx, maxy = b.bounds
    assert b.area < (maxx - minx) * (maxy - miny) - 50       # pas un rectangle : un L
    assert all(o.geom_local.within(sc.zone_local.buffer(1e-6)) for o in sc.of("batiment_emprise"))


def test_forme_U_deux_ailes_et_coeur_d_ilot_a_distance():
    from labuse.implantation.moteur import _construire
    conv = _conv()
    sc, _t = _scene(box(0, 0, 60, 45))
    n = _construire("en_U", sc, conv, niveaux=3, fraction=1.0, distance_min_m=12.0)
    assert n > 0
    emprises = _batis(sc)
    assert len(emprises) == 3                                # barre + 2 ailes
    ailes = sorted(emprises, key=lambda g: g.area)[:2]
    assert ailes[0].distance(ailes[1]) >= 12.0 - 1e-6        # cœur d'îlot ≥ distance du règlement
    assert len(_par_ref(sc)) == 1


def test_forme_U_refusee_si_le_coeur_est_trop_etroit():
    from labuse.implantation.moteur import _construire
    sc, _t = _scene(box(0, 0, 32, 45))
    assert _construire("en_U", sc, _conv(), niveaux=3, fraction=1.0, distance_min_m=12.0) == 0


def test_plots_autour_d_un_coeur_d_ilot():
    from labuse.implantation.moteur import _construire
    sc, _t = _scene(box(0, 0, 70, 50))
    n = _construire("plots", sc, _conv(), niveaux=3, fraction=1.0, distance_min_m=8.0)
    assert n > 0
    refs = _par_ref(sc)
    assert len(refs) >= 3
    g = list(refs.values())
    assert min(g[i].distance(g[j]) for i in range(len(g)) for j in range(i + 1, len(g))) >= 8.0 - 1e-6


def test_trois_barres_paralleles_ou_plus():
    from labuse.implantation.moteur import _construire
    sc, _t = _scene(box(0, 0, 40, 70))
    n = _construire("barres_multiples", sc, _conv(), niveaux=2, fraction=1.0, distance_min_m=8.0)
    assert n > 0
    g = list(_par_ref(sc).values())
    assert len(g) >= 3
    assert min(g[i].distance(g[j]) for i in range(len(g)) for j in range(i + 1, len(g))) >= 8.0 - 1e-6


# ---------------------------------------------------------------- contrôles
def test_distance_entre_batiments_regroupe_les_ailes_d_un_meme_batiment():
    """Les ailes contiguës d'un L/U sont UN bâtiment : la distance entre constructions ne les compte pas."""
    from labuse.implantation.controles import _distance_min_batiments, _n_batiments
    from labuse.implantation.geometrie import Objet
    sc = SimpleNamespace(objets=[Objet("batiment_emprise", box(0, 0, 30, 12), ref="B"),
                                 Objet("batiment_emprise", box(0, 12, 12, 30), ref="B"),
                                 Objet("batiment_emprise", box(40, 0, 60, 12), ref="M1")])
    sc.of = lambda k: [o for o in sc.objets if o.kind == k]
    for o in sc.objets:
        o.geom_world = o.geom_local
    assert _n_batiments(sc) == 2
    assert _distance_min_batiments(sc) == pytest.approx(10.0)


def test_controle_bati_dans_la_zone_accepte_les_morceaux():
    from labuse.implantation.controles import zone_totale
    t = SimpleNamespace(zone_implantation=box(0, 0, 40, 30), zone_morceaux=(box(60, 0, 90, 25),))
    z = zone_totale(t)
    assert z.buffer(0.01).contains(box(65, 5, 85, 17))
    t2 = SimpleNamespace(zone_implantation=box(0, 0, 40, 30))
    assert zone_totale(t2).equals(box(0, 0, 40, 30))


# ---------------------------------------------------------------- recherche : la grille d'origine est intacte
def _terrain_reel(morceaux=()):
    from labuse.implantation.terrain import Terrain
    assiette = box(0, 0, 70, 50)
    voie = LineString([(0, 0), (70, 0)])
    autres = [LineString([(0, 0), (0, 50)]), LineString([(70, 0), (70, 50)]), LineString([(0, 50), (70, 50)])]
    zone = box(4, 4, 66, 46)
    return Terrain(insee="97409", commune="Saint-André", parcelles=[], assiette=assiette,
                   contenance_totale_m2=3500.0, aire_dessin_m2=3500.0, zone_implantation=zone,
                   aire_zone_m2=float(zone.area), voie_edges=[voie], autres_edges=autres, has_voie=True,
                   note_limites=None, autres_types=["side", "side", "rear"], autres_cadastrales=[True] * 3,
                   zone_morceaux=tuple(morceaux), contraintes={"prescriptions_non_chargees": 0})


def test_recherche_ajoute_les_compositions_sans_toucher_la_grille_d_origine():
    """Les compositions sont examinées APRÈS la grille d'origine, avec leur propre budget : le nombre de
    candidats d'origine examinés est inchangé ; des L/U/plots/barres multiples figurent dans la trace."""
    from labuse.implantation import moteur as m
    from labuse.implantation.regles import charger as charger_regles
    conv = _conv()
    regles = charger_regles("97409", "UC")
    t = _terrain_reel()
    _f, cands = m._rechercher(t, regles, conv, "plus_logements")
    assert t.grille_candidats_examines == t.grille_candidats_prevus
    formes = {c.forme for c in cands}
    assert {"en_L", "en_U", "plots", "barres_multiples"} & formes
    assert len(cands) > t.grille_candidats_examines


def test_dimensions_des_modules_quelle_que_soit_l_orientation():
    """Une aile en y (L, U, morceau orienté) porte des modules tournés : ils ne sont pas « trop petits »."""
    from labuse.implantation.controles import module_aux_dimensions
    assert module_aux_dimensions(box(0, 0, 6, 11.6), 6.0, 11.6)        # orientation d'origine
    assert module_aux_dimensions(box(0, 0, 11.6, 6), 6.0, 11.6)        # tourné d'un quart de tour
    assert not module_aux_dimensions(box(0, 0, 5, 11.6), 6.0, 11.6)


def test_le_plan_dessine_aussi_les_autres_morceaux():
    """Un bâtiment posé dans un autre morceau n'apparaît jamais hors de la zone dessinée (écran, PDF)."""
    from labuse.implantation.planche import _g_zone_limites
    vue = SimpleNamespace(pts=lambda r: " ".join(f"{x:.1f},{y:.1f}" for x, y in getattr(r, "coords", r)))
    t = SimpleNamespace(zone_implantation=box(0, 0, 40, 30), zone_morceaux=(box(60, 0, 90, 25),),
                        assiette=box(0, 0, 90, 30), parcelles=[])
    svg = _g_zone_limites(t, vue)
    zone_svg = svg.split('<g id="g-limites"')[0]
    assert zone_svg.count("<polygon") == 2 and "60.0,0.0" in zone_svg
