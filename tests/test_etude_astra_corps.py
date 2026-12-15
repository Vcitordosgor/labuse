"""Recherche conjointe de paliers. Terrains synthétiques, aucune connexion à la base."""
from collections import Counter
from dataclasses import replace

import pytest
from shapely.geometry import LineString, box
from shapely.ops import unary_union

from labuse.implantation import corps, refonte
from labuse.implantation.conventions import charger
from labuse.implantation.geometrie import Frame
from labuse.implantation.programme_maximum import ProgrammeMaximum
from labuse.implantation.terrain import Terrain


def unite():
    sol = box(0, 0, 60, 70)
    rue = LineString([(0, 0), (60, 0)])
    return Terrain("97411", "Saint-Denis", [], sol, sol.area, sol.area, sol, sol.area,
                   [rue], [LineString([(0, 0), (0, 70)]), LineString([(60, 0), (60, 70)])],
                   True, None, constructible=sol)


def commande():
    q = ProgrammeMaximum.lire(dict(commande=True, parts={"T2": 50, "T3": 50},
                                   surfaces={"T2": 49, "T3": 65}))
    return q, q.commande.conventions(charger())


@pytest.mark.parametrize("centre", [True, False])
def test_deux_corps_orientes_par_palier_et_sol_entier(centre):
    q, cv = commande()
    repere = Frame(0, 0, 0)
    plans = [[("T2", "T3", "T3"), ("T2", "T2", "T3")]]
    aff = [(repere, 3., 6., 24., 13., plans), (Frame(45, 28, 90), 0., 0., 24., 11., plans)]
    sc = corps.dessiner(unite(), repere, cv, aff, centre=centre)
    assert sc.profondeurs_ailes == {"P1": 13., "P2": 11.}
    assert q.commande.accepte(Counter(o.type_logement for o in sc.of("module")))
    for o in sc.of("module"):
        assert o.geom_local.area == pytest.approx(cv.empreinte_module_m2(o.type_logement))
        voie, = [g for g in sc.of("coursive") if (o.niveau, o.ref) == (g.niveau, g.ref)]
        assert voie.geom_local.buffer(1e-6).intersection(o.geom_local).length >= 2
    for mur in sc.of("batiment_emprise"):
        pieces = [o.geom_local for o in sc.objets if o.niveau == 0 and o.ref == mur.ref]
        assert unary_union(pieces).symmetric_difference(mur.geom_local).area < 1e-7
        assert sum(g.area for g in pieces) == pytest.approx(mur.geom_local.area)
        bas, haut = [o.geom_local for o in sc.of("noyau") if o.ref == mur.ref]
        assert bas.equals(haut)
        if centre:
            assert bas.bounds[0] > mur.geom_local.bounds[0] or bas.bounds[1] > mur.geom_local.bounds[1]


def test_programme_global_ne_force_pas_une_repetition_par_etage():
    q, cv = commande()
    groupe = [(3*max(cv.empreinte_module_m2(t) for t in q.parts),
               Frame(0, 0, 0), 0., 0., 24., 13., 1, None)]
    _, _, _, _, _, plans = next(corps.distribuer(groupe, cv, 2, q.commande))
    assert q.commande.accepte(Counter(t for niveau in plans[0] for t in niveau))
    assert len(plans[0]) == 2 and plans[0][0] != plans[0][1]
    assert not list(corps.distribuer([(1, *groupe[0][1:])], cv, 2, q.commande))


def test_traversee_retranchee_du_rez_de_chaussee_et_gabarit_entier():
    cv = charger()
    mx = ProgrammeMaximum.lire(dict(commande=True, parts={"T2": 75, "T4": 25}))
    p = [box(0, 0, 5, 10), box(5, 0, 10, 10), box(10, 0, 18, 10)]
    galerie = box(0, 10, 18, 12)
    types = ["T2", "T2", "T4"]
    choix = corps.passage_sur_cour(p, types, 3, galerie, box(5, 12, 9, 17), cv, mx)
    index, passage, reserve = choix
    assert index == 2 and reserve.equals(box(10, 0, 18, 12))
    assert passage.intersection(reserve).area == 0
    assert corps.passage_sur_cour(p, types, 3, galerie, box(12, 12, 16, 17), cv, mx) is None
    assert corps.passage_sur_cour(p, types, 3, galerie, box(5, 12, 9, 17),
                                  replace(cv, rampe_largeur_m=9), mx) is None


def test_secteurs_conservent_chacun_leur_propre_limite():
    avap = dict(capacites=[dict(secteur=k, logements=4, enveloppe={"haut": {"logements": h}})
                           for k, h in zip(("S1", "S2", "S3"), (6, 8, 10))])
    autres = dict(capacites=[dict(secteur=k, logements=8, places=p, minimum_places=8)
                             for k, p in zip(("S3", "S2", "S1"), (7, 8, 8))])
    bilan = refonte.choisir_secteurs(avap, autres)
    assert [a["logements"] for a in avap["capacites"]] == [4, 8, 4]
    assert [a["retenu"] for a in bilan["secteurs"]] == ["ancien", "nouveau", "ancien"]
    assert avap["capacites"][1]["enveloppe"]["haut"]["logements"] == 8


def test_commande_seule_et_sur_activation_expresse(monkeypatch):
    demande = dict(programme={"commande": True, "mode": "maximum"},
                   stationnement="sous_sol", type_projet="collectif")
    monkeypatch.setattr(refonte, "VERSION", None)
    assert not refonte.comparer_corps(demande)
    monkeypatch.setattr(refonte, "VERSION", "essai")
    assert refonte.comparer_corps(demande)
    assert not refonte.comparer_corps(dict(demande, type_projet="maisons"))
    assert not refonte.comparer_corps(dict(demande, programme={"mode": "maximum"}))


def test_encoche_dans_allee_on_continue_apres_la_place_aveugle():
    from labuse.implantation.geometrie import _pack_dir_grille, _pack_niveau
    from labuse.implantation.parking_secteur import controle_niveau

    cv = charger()
    w, p, a = cv.place_largeur_m, cv.place_longueur_m, cv.allee_largeur_m
    dalle = box(0, 0, 6*w, 2*p+a).difference(box(0, p, w/2, p+a))
    places, voies = _pack_dir_grille(dalle, cv, 10, fronts=True)
    assert len(places) == 10 and all(g.bounds[0] >= w for g in places)
    assert controle_niveau(places, voies, [dalle], cv)
    assert not controle_niveau([box(0, 0, w, p)], voies, [dalle], cv)
    avant = _pack_niveau(dalle, cv, 12)
    apres = _pack_niveau(dalle, cv, 12, fronts=True)
    assert len(avant[0]) > len(apres[0])
    assert _pack_niveau(dalle, cv, 12) == avant


def test_cage_decalee_ou_coursive_absente_refuse_le_dessin():
    from shapely.affinity import translate

    _, cv = commande()
    repere = Frame(0, 0, 0)
    plans = [[("T2", "T3"), ("T3", "T2")]]
    sc = corps.dessiner(unite(), repere, cv, [(repere, 3., 6., 18., 13., plans)])
    assert corps.desserte_etages(sc)
    cage = sc.of("noyau")[-1]
    initial = cage.geom_local
    cage.geom_local = translate(initial, xoff=.25)
    assert not corps.desserte_etages(sc)
    cage.geom_local = initial
    sc.objets.remove(sc.of("coursive")[-1])
    assert not corps.desserte_etages(sc)
