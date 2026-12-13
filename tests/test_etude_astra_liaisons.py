from types import SimpleNamespace as NS

import pytest
from shapely.geometry import box


def test_rampe_complete_reliee_et_place_accessible_par_le_petit_cote():
    from shapely.geometry import LineString
    from labuse.implantation.liaisons import rampe_droite
    scene = NS(voie_local=[LineString([(0, 0), (12, 0)])], assiette_local=box(0, 0, 12, 40),
               objets=[], ppr_rouge_local=None)
    def essai():
        return rampe_droite(scene, 20, 3.5, [box(2, 30, 4.5, 35)], [box(0, 24, 12, 30)], 2.5)
    rampe, n = essai()
    assert n == 1 and rampe.area == pytest.approx(24 * 3.5)
    scene.ppr_rouge_local = box(0, 8, 12, 11)
    assert essai() == (None, 0)
    scene.ppr_rouge_local = None
    scene.objets = [NS(kind="batiment_emprise", geom_local=box(0, 1, 12, 12))]
    assert essai() == (None, 0)
    scene.objets = []
    scene.voie_local = []
    assert essai() == (None, 0)


def test_composition_depuis_la_voie_sans_place_fantome():
    from shapely.geometry import LineString
    from shapely.ops import unary_union
    from labuse.implantation.geometrie import Frame, Scene
    from labuse.implantation.liaisons import _composer, _places_reliees
    scene = Scene(Frame(0, 0, 0), box(0, 0, 40, 50), box(3, 5, 37, 46), True, [LineString([(0, 0), (40, 0)])])
    conv = NS(rampe_largeur_m=3.5, allee_largeur_m=5, place_largeur_m=2.5, place_longueur_m=5)
    rampe, emprise, allee, places = _composer(scene, conv, 17, 26)
    assert len(places) == _places_reliees(places, [allee], 2.5) == 26
    assert emprise.area == pytest.approx(allee.area + 26 * 12.5)
    assert emprise.covers(unary_union(places))
    assert rampe.intersection(emprise).area == 0
    assert rampe.intersection(allee).length == pytest.approx(3.5)
    assert scene.zone_local.covers(emprise)
    scene.ppr_rouge_local = box(0, 5, 40, 10)
    assert _composer(scene, conv, 17, 26) is None


def test_surface_libre_sur_dalle_est_une_intersection():
    from labuse.implantation.capacite import _sol_sur_dalle
    from labuse.implantation.geometrie import Frame, Scene, Objet
    s = Scene(Frame(0, 0, 0), box(0, 0, 30, 30), box(1, 1, 29, 29), True, [])
    s.ajouter(Objet("espace_libre", box(0, 0, 10, 30)))
    s.ajouter(Objet("sous_sol_emprise", box(5, 0, 20, 20), niveau=-1))
    s.ajouter(Objet("sous_sol_emprise", box(6, 0, 20, 22), niveau=-2))
    assert _sol_sur_dalle(s) == 108


def test_rampe_laterale_sur_rue_oblique_et_palier_entier(monkeypatch):
    from shapely.geometry import LineString, Polygon
    from shapely.ops import unary_union
    from labuse.implantation import plateformes
    from labuse.implantation.geometrie import Frame, Scene, Objet
    from labuse.implantation.liaisons import _places_reliees
    from labuse.implantation.rampe_laterale import laterale

    sol = Polygon([(0, 0), (12, 1), (12, 4), (35, 4), (35, 55), (0, 55)])
    rue = LineString([(0, -0.02), (12, 0.98)])
    scene = Scene(Frame(0, 0, 0), sol, box(1, 5, 33, 54), True, [rue])
    scene.sous_sol = {"rampe_pente_pct": 18}
    scene.ajouter(Objet("batiment_emprise", box(10, 5, 34, 50)))
    c = NS(rampe_largeur_m=3.5, allee_largeur_m=5, place_largeur_m=2.5, place_longueur_m=5)
    monkeypatch.setattr(plateformes, "_lire", lambda db, ps: [105]*len(ps))
    rampe, emprise, allees, places = laterale(scene, c, 16.67, 18, object(), 100)
    assert len(places) == _places_reliees(places, [allees], 2.5) == 18
    assert rampe.difference(sol).area < 1e-6
    assert rampe.intersection(scene.of("batiment_emprise")[0].geom_local).area == 0
    assert rampe.intersection(emprise).area < 1e-5
    assert emprise.area == pytest.approx(allees.area + unary_union(places).area)
    p, q, r, s = rampe.exterior.coords[:4]
    assert LineString([p, q]).distance(rue) <= 0.05
    assert LineString([r, s]).length == pytest.approx(3.5)
    assert allees.buffer(1e-5).covers(LineString([r, s]))
    assert min(LineString([p, s]).length, LineString([q, r]).length) == pytest.approx(2+5/0.18)
    rallongee = laterale(scene, c, 16.67, 18, object(), 100, prolongement_m=c.place_largeur_m)
    assert rallongee is not None
    rampe_longue, emprise_longue, allee_longue, places_longues = rallongee
    assert rampe_longue.area / c.rampe_largeur_m == pytest.approx(rampe.area / c.rampe_largeur_m + 2.5)
    assert scene.zone_local.covers(emprise_longue)
    assert _places_reliees(places_longues, [allee_longue], c.place_largeur_m) == 18
    scene.ppr_rouge_local = box(0, 7, 35, 9)
    assert laterale(scene, c, 16.67, 18, object(), 100) is None
    scene.ppr_rouge_local = None
    scene.voie_local = [LineString([(0, -0.15), (12, 0.85)])]
    assert laterale(scene, c, 16.67, 18, object(), 100) is None


def test_plateformes_separees_et_lacunes(monkeypatch):
    from labuse.implantation import plateformes
    def corps(ref, x):
        return NS(ref=ref, geom_world=box(x, 0, x+8, 8))
    scene = NS(of=lambda _: [corps("A", 0), corps("B", 8), corps("C", 25)])
    monkeypatch.setattr(plateformes, "_lire", lambda db, ps: [101 if p.x < 20 else 98 for p in ps])
    c = plateformes.caler(object(), scene)
    assert c["A"] == c["B"]
    assert c["A"]["rdc_m"] - c["C"]["rdc_m"] == 3
    monkeypatch.setattr(plateformes, "_lire", lambda db, ps: [None if p.x < 1 else 98 for p in ps])
    assert set(plateformes.caler(object(), scene)) == {"C"}


def test_cache_altitudes_local_a_une_etude_ne_fige_pas_les_lacunes(monkeypatch):
    from shapely.geometry import Point
    from labuse.implantation import plateformes
    appels = []
    def lire(db, points):
        appels.append(len(points))
        return [11, None] if len(appels) == 1 else [12] * len(points)
    monkeypatch.setattr(plateformes, "_lire_source", lire)
    cache = plateformes.CotesEtude(object())
    a, b = Point(0, 0), Point(5, 0)
    assert cache.lire([a, b, a]) == [11, None, 11]
    assert cache.lire([b, a]) == [12, 11]
    assert plateformes.CotesEtude(object()).lire([a]) == [12]
    assert appels == [2, 1, 1]


def test_liaison_en_plan_ne_suffit_pas_pour_declarer_le_dossier_exploitable():
    from labuse.implantation import controles as c
    attente = NS(nom="Accès au sous-sol", resultat=c.A_CONFIRMER)
    assert c.statut_etude([attente], True, scene=NS(), terrain=NS(), regles=NS()) == "à compléter"
    assert c.verdict_global([attente], statut_base="exploitable en pré-faisabilité",
                            terrain=NS(has_voie=True)) == c.VERDICT_A_COMPLETER


def test_connexion_altimetrique_reutilisee_et_fermee_apres_une_etude():
    from contextlib import ExitStack
    from labuse.implantation.plateformes import CotesEtude

    with ExitStack() as ressources:
        cotes = CotesEtude(None, ressources)
        with cotes.connexion_ign() as premier:
            assert not premier.is_closed
        with cotes.connexion_ign() as suivant:
            assert suivant is premier and not premier.is_closed
    assert premier.is_closed


def test_seuil_aval_sur_parcelle_courte(monkeypatch):
    from shapely.geometry import LineString
    from labuse.implantation import plateformes
    from labuse.implantation.geometrie import Frame, Scene
    from labuse.implantation.liaisons import _depuis_aval
    from labuse.implantation.rampe_laterale import laterale
    from labuse.implantation.manoeuvres import RACCORD

    sol = box(0, 0, 25, 21)
    scene = Scene(Frame(0, 0, 0), sol, sol, True, [LineString([(0, 0), (25, 0)])])
    scene.sous_sol = {"rampe_pente_pct": 18}
    c = NS(rampe_largeur_m=3.5, allee_largeur_m=5, place_largeur_m=2.5, place_longueur_m=5)
    z = 101
    monkeypatch.setattr(plateformes, "_lire", lambda db, ps: [z] * len(ps))
    assert laterale(scene, c, 3 / .18, 2, object(), 100, raccord_m=RACCORD) is None
    rampe, _, _, places = _depuis_aval(scene, c, object(), 100, 2)
    assert len(places) == 2
    assert rampe.area / 3.5 == pytest.approx(2 + 1 / .18 + RACCORD)
    for z in (None, 99, 103):
        assert _depuis_aval(scene, c, object(), 100, 2) is None


def test_seuil_sur_segments_contigus_uniquement():
    from shapely.geometry import LineString, Polygon
    from labuse.implantation.rampe_laterale import _facades
    sol = Polygon([(0, 0), (2, 0), (4, 0), (6, 0), (6, 9), (0, 9)])
    scene = NS(assiette_local=sol, voie_local=[LineString([(0, 0), (6, 0)])])
    def largeurs():
        return sorted(abs(b[0]-a[0]) for g in _facades(scene)
                      for a, b in zip(g.coords, list(g.coords)[1:]) if b[0] != a[0])
    assert largeurs() == [6]
    scene.voie_local = [LineString([(0, 0), (2, 0)]), LineString([(4, 0), (6, 0)])]
    assert largeurs() == [2, 2]
