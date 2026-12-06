"""Allocation entière et invariants physiques du collectif conjoint."""

from collections import Counter
from types import SimpleNamespace

import pytest
from shapely.geometry import box
from shapely.ops import unary_union

from labuse.implantation.collectif import optimiser_plateaux
from labuse.implantation.conventions import charger
from labuse.implantation.geometrie import Frame, Scene, poser_aile


def scene_test():
    conv = charger()
    s = Scene(Frame(0, 0, 0), box(-5, -5, 65, 40), box(0, 0, 60, 30), True, [])
    poser_aile(
        s,
        conv,
        rect_xy=(0, 0, 44, conv.profondeur_m),
        axe="x",
        coursive_min=True,
        repartition=["T2", "T3", "T4"],
        niveaux=3,
        ref="B",
        remplir=True,
    )
    return s, conv


def test_programme_global_non_multiple_des_etages_et_noyaux_alignes():
    scene, conv = scene_test()
    programme = {"T2": 13, "T3": 4, "T4": 2}
    out = optimiser_plateaux(scene, conv, programme, 3)
    assert out is not None
    assert Counter(o.type_logement for o in out.of("module")) == programme
    assert (
        len(
            {
                tuple(sorted(Counter(o.type_logement for o in out.of("module") if o.niveau == f).items()))
                for f in range(3)
            }
        )
        > 1
    )
    noyaux = [{o.geom_local.wkb for o in out.of("noyau") if o.niveau == f} for f in range(3)]
    assert noyaux[0] == noyaux[1] == noyaux[2]
    envelope = unary_union([o.geom_local for o in out.of("batiment_emprise")])
    for f in range(3):
        objets = [o for o in out.objets if o.niveau == f]
        assert abs(sum(o.geom_local.area for o in objets) - envelope.area) < 1e-5
        for i, o in enumerate(objets):
            assert envelope.buffer(1e-7).covers(o.geom_local)
            assert all(o.geom_local.intersection(a.geom_local).area < 1e-6 for a in objets[:i])
    for o in out.of("module"):
        assert o.geom_local.area == pytest.approx(conv.empreinte_module_m2(o.type_logement))
    for o in out.of("noyau"):
        assert o.geom_local.area == pytest.approx(conv.surface_noyau_m2)
    # L'entrée reste intacte pour conserver les variantes historiques.
    assert not hasattr(scene, "optimisation_collectif")


def test_plafond_reduit_realloue_sans_surplus_de_typologie():
    scene, conv = scene_test()
    cible = {"T2": 13, "T3": 4, "T4": 2}
    out = optimiser_plateaux(scene, conv, cible, 3, plafond=15)
    assert len(out.of("module")) == 15
    assert all(n <= cible[t] for t, n in Counter(o.type_logement for o in out.of("module")).items())


def test_cas_specialise_et_solveur_sans_solution_conservent_le_moteur_initial(monkeypatch):
    scene, conv = scene_test()
    scene.of("module")[0].comble = True
    assert optimiser_plateaux(scene, conv, {"T2": 10}, 3) is None
    scene.of("module")[0].comble = False
    monkeypatch.setattr("labuse.implantation.collectif.milp", lambda *a, **k: SimpleNamespace(x=None))
    assert optimiser_plateaux(scene, conv, {"T2": 10}, 3) is None


def test_solution_fractionnaire_ne_devient_pas_un_logement(monkeypatch):
    import labuse.implantation.collectif as c

    original = c.milp
    scene, conv = scene_test()

    def invalide(*a, **kw):
        r = original(*a, **kw)
        r.x[0] = 0.5
        return r

    monkeypatch.setattr(c, "milp", invalide)
    assert optimiser_plateaux(scene, conv, {"T2": 10}, 3) is None


def test_circulation_traverse_un_etage_sans_logement(monkeypatch):
    from labuse.implantation import moteur

    scene, conv = scene_test()
    scene.objets = [o for o in scene.objets if not (o.kind == "module" and o.niveau == 1)]
    monkeypatch.setattr(moteur.cap_mod, "_places_imposees", lambda *a: (0, {}, None))
    moteur.retirer_pour_stationnement(scene, conv, None, "collectif", 100)
    assert any(o.niveau == 1 for o in scene.of("noyau"))
    assert any(o.niveau == 1 for o in scene.of("coursive"))
    assert any(o.niveau == 2 for o in scene.of("module"))
