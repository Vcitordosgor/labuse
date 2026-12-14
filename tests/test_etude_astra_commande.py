"""Contrats de composition, sans session, parcelle ou règlement particulier."""
from itertools import product
from types import SimpleNamespace

import pytest
from shapely.geometry import box
from labuse.implantation.commande import Commande
from labuse.implantation.conventions import charger
from labuse.implantation.geometrie import Frame, Scene, Objet
from labuse.implantation.programme_maximum import ProgrammeMaximum
from labuse.implantation.service import _study_id


def test_repartition_decimale_et_tolerance_inclusive():
    m = ProgrammeMaximum.lire(dict(commande=True, parts={"T1": 37.5, "T2": 62.5}))
    assert m.cible(8) == {"T1": 3, "T2": 5}
    assert m.commande.accepte({"T1": 13, "T2": 27})
    assert m.commande.accepte({"T1": 17, "T2": 23})
    assert not m.commande.accepte({"T1": 12, "T2": 28})
    assert not m.commande.accepte({"T1": 15, "T2": 24, "T4": 1})


def test_chaque_type_demande_doit_exister():
    c = Commande.lire(dict(parts={"T1": 95, "T5": 5}))
    assert not c.accepte({"T1": 20})
    assert c.quantites({"T1": 20}) is None
    assert c.accepte({"T1": 19, "T5": 1})


def test_maximum_entier_compare_a_toutes_les_combinaisons():
    c = Commande.lire(dict(parts={"T1": 25, "T2": 35, "T3": 40}))
    for dispo in product(range(7), repeat=3):
        q = c.quantites(dict(zip(c.parts, dispo)))
        brut = [sum(x) for x in product(*(range(v+1) for v in dispo)) if c.accepte(dict(zip(c.parts,x)))]
        assert sum((q or {}).values()) == max(brut, default=0)
        if q:
            assert c.accepte(q)


@pytest.mark.parametrize("p",[
    dict(parts={"T2": 33, "T3": 66}),
    dict(parts={"T2": 100}, surfaces={"T1": 44}),
    dict(parts={"T2": 100}, surfaces={"T2": float("nan")}),
    dict(parts={"T2": 100}, surfaces={"T2": 19}),
    dict(parts={"T2": 100}, surfaces={"T2": 165}),
    dict(parts={"T2": 100}, fixes={"T4": 2}),
    dict(parts={"T2": 100}, part_villas=100),
    dict(parts={"T2": 100}, part_villas=20, type_villa="T6"),
    dict(parts={"T2": 50.01, "T3": 49.99}),
])
def test_saisie_invalide_sans_repli_sur_le_catalogue(p):
    with pytest.raises(ValueError):
        Commande.lire(p)


def test_villa_et_appartement_meme_type_deux_surfaces_distinctes():
    c = Commande.lire(dict(parts={"T5":100}, surfaces={"T5": 97, "Villa": 112.5},
                           interieur=True, part_villas=20, type_villa="T5"))
    cv = c.conventions(charger())
    assert cv.modules["Villa"].pieces == 5
    assert cv.modules["Villa"].surface_m2 == 112.5
    assert cv.modules["T5"].surface_m2 == 97
    assert cv.modules["Villa"].varangue_m2 == 0
    assert c.accepte({"T5": 8, "Villa duplex": 2}, final=True)
    assert not c.accepte({"T5": 10}, final=True)
    assert not c.accepte({"T5": 7, "Villa": 3}, final=True)


def test_surface_non_precisee_inchangee_et_revision_distincte():
    p = dict(parts={"Studio": 50, "T1": 50}, surfaces={"Studio": 26}, commande=True)
    c = Commande.lire(p)
    ref = charger()
    cv = c.conventions(ref)
    assert cv.modules["T1"].surface_m2 == ref.modules["T1"].surface_m2
    assert cv.modules["Studio"].surface_m2 == 26
    assert _study_id(dict(programme=p)) != _study_id(dict(programme=dict(p,surfaces={"Studio":25})))


def test_repartition_apres_parking_et_surface_reelle():
    c = Commande.lire(dict(parts={"T2": 50, "T3": 50}, surfaces={"T2": 40}))
    cv = c.conventions(charger())
    g = box(0,0,30,30)
    s = Scene(Frame(0,0,0), g, g, True, [])
    for i, t in enumerate(("T2","T3","T2")):
        s.ajouter(Objet("module",box(0,0,cv.largeur_module(t),cv.profondeur_logement_m()),i,t,"B"))
    assert c.ajuster(s) and len(s.of("module")) == 2
    cap = SimpleNamespace(par_type={"T2":1,"T3":1})
    assert c.conforme(cap,s,cv)
    s.of("module")[0].geom_local = box(0,0,3,7)
    assert not c.conforme(cap,s,cv)


def test_repartir_les_grands_logements_sur_des_plateaux_distincts():
    from labuse.implantation.repartition_etages import affectations
    from collections import Counter
    # 3 plateaux de 140 m². Les deux grands doivent se répartir sur deux niveaux.
    r = affectations((667,333), (500000,900000), ((1400000,2),)*3, 0)
    assert Counter(i for g in r for i in g) == {0:4, 1:2}
    assert all(sum((50,90)[i] for i in g) <= 140 for g in r)
    assert not affectations((667,333), (500000,900000), ((1400000,2),)*3, 6)


def test_trois_petits_planchers_ne_sont_pas_un_grand_plateau():
    from labuse.implantation.repartition_etages import affectations
    assert not affectations((500,500), (500000,850000), ((800000,1),)*3, 0)


def test_deux_denominateurs_pour_une_operation_mixte():
    c = Commande.lire(dict(parts={"T2":50, "T3":50}, part_villas=20, type_villa="T5",
                           surfaces={"Villa":101}))
    appartements = {"T2":4,"T3":4}
    lignes = c.bilan({**appartements, "Villa duplex":2},
                      {"T2":200,"T3":272,"Villa duplex":202})
    assert [l["base"] for l in lignes] == [8,8,10]
    assert [l["obtenu_pct"] for l in lignes] == [50,50,20]
    assert [l["vise_m2"] for l in lignes] == [None,None,101]
    assert [l["moyenne_m2"] for l in lignes] == [50,68,101]


def test_decoupe_sur_facade_oblique_verifie_surface_et_desserte():
    from shapely.geometry import Polygon
    from labuse.implantation.repartition_etages import decoupe_oblique
    g = Polygon([(0,0), (17,1), (17,11), (0,11)])
    c = box(0,11,17,13)
    a,b = decoupe_oblique(g,[56,80],c)
    assert a.area == pytest.approx(56, abs=.001)
    assert b.area == pytest.approx(80, abs=.001)
    assert a.intersection(b).area < 1e-6
    assert a.touches(c) and b.touches(c)
    assert decoupe_oblique(g,[56,80],box(0,11,4,13)) == []
    assert decoupe_oblique(g,[56,180],c) == []


def test_reliquat_reel_du_rez_de_chaussee_reste_couvert_sans_masquer_les_trous():
    from labuse.implantation.commande import conserver_sol_couvert
    from labuse.implantation.controles import _ground_tiles
    from labuse.implantation.geometrie import poser_espaces_libres
    g = box(0,0,20,20)
    s = Scene(Frame(0,0,0), g, g, True, [])
    s.ajouter(Objet("batiment_emprise", box(0,0,12,10),ref="B"))
    s.ajouter(Objet("module",box(0,0,7,10),0,"T2","B"))
    conserver_sol_couvert(s,[box(0,0,10,10)])
    poser_espaces_libres(s)
    assert s.of("sol_couvert")[0].ref == "B"
    assert s.of("sol_couvert")[0].geom_local.equals(box(7,0,10,10))
    assert sum(o.geom_local.area for o in s.of("espace_libre")) == 280
    # Le trou de 20 m² déjà présent avant la commande reste détectable.
    assert sum(o.geom_local.area for o in _ground_tiles(s)) == 380


def test_reserver_le_sol_des_villas_en_retirant_le_moins_de_logements():
    from labuse.implantation.maisons import _reserver_villas
    c = Commande.lire(dict(parts={"T2": 100}, part_villas=25))
    objets = []
    for ref, x, n in (("grand", 0, 8), ("petit", 100, 2)):
        objets.append(Objet("batiment_emprise", box(x,0,x+5*n,10),ref=ref))
        for i in range(n):
            objets.append(Objet("module",box(x+5*i,0,x+5*i+5,10),0,"T2",ref))
    # Il reste la place d’une villa, mais il en faut trois pour dix appartements.
    plans = list(_reserver_villas(objets,c,600,100))
    assert {o.ref for o in plans[0]} == {"grand"}
    assert len(objets) == 12
    assert next(_reserver_villas(objets,c,800,100)) == objets
