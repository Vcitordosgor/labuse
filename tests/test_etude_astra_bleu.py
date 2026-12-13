"""Ne jamais traiter une zone bleue comme une exclusion de toute l'assiette."""
from types import SimpleNamespace as NS

from shapely.geometry import box
from labuse.implantation.ppr_bleu import appliquer, plancher_minimal
from labuse.implantation.geometrie import _footprint_sous_sol


def zone(code="B2", risque=(), commune="97411", date="2012-10-17"):
    return appliquer(dict(document="PPR", approbation=date, code_insee=commune, code_degre=code),
                     box(0, 0, 10, 10), [(commune, d, g) for d, g in risque])


def test_b2_stationnement_et_plancher_sont_distincts():
    z = zone()
    scene = NS(interdit_ss=z["interdit_ss"], zone_local=box(0, 0, 20, 10), ppr_rouge_local=None)
    assert _footprint_sous_sol(scene).area == 100
    assert scene.zone_local.area == 200
    terrain = NS(ppr_zones=[z])
    objets = [NS(ref="A", geom_world=box(1, 1, 5, 5)), NS(ref="B", geom_world=box(11, 0, 14, 5))]
    fond = NS(sous_emprise=lambda g: [54, 54.20])
    assert plancher_minimal(terrain, objets, "A", fond) == 55.21
    assert plancher_minimal(terrain, objets, "B", fond) is None
    assert plancher_minimal(terrain, objets, "A", NS(sous_emprise=lambda g: [])) == float("inf")


def test_b2u_communes_et_alea():
    risque = [("MOYEN", box(0, 0, 3, 10)), ("FAIBLE", box(3, 0, 5, 10))]
    assert zone("B2u", risque)["interdit_ss"].area == 30
    for com, date in (("97405", "2017-12-29"), ("97404", "2016-01-26"), ("97424", "2023-08-10")):
        assert zone("B2U", risque, com, date)["interdit_ss"].area == 50
    assert zone("B3", risque)["interdit_ss"].is_empty
    assert zone("B3", risque, "97409", "2026-04-16")["interdit_ss"].area == 100
    assert not zone("B3")["planchers"]
    assert zone("rB3")["planchers"][0][1] == .5


def test_sous_sol_entierement_interdit_ne_genere_pas_de_place():
    from labuse.implantation.geometrie import _pack_niveau
    from labuse.implantation.conventions import charger
    scene = NS(interdit_ss=zone()["interdit_ss"], zone_local=box(0, 0, 10, 10), ppr_rouge_local=None)
    assert _pack_niveau(_footprint_sous_sol(scene), charger(), 10) == ([], [])


def test_foyers_uniquement_avec_services_et_bareme_lu():
    import pytest
    from labuse.implantation.service import valider_entree_etude
    from labuse.implantation.regles import DESTINATION_PAR_PROJET
    q = dict(idus=["97411000000000"], type_projet="foyers", stationnement="aerien",
             programme={"mode": "maximum", "parts": {"Studio": 100}})
    valider_entree_etude(q)
    assert DESTINATION_PAR_PROJET["foyers"] == "senior"
    for autre in (dict(stationnement="rdc"), dict(idus=["97402000000000"]),
                  dict(programme=dict(mode="maximum", parts={"T2": 100}))):
        with pytest.raises(ValueError):
            valider_entree_etude(q | autre)


def test_ud_hauteur_prospect_sans_bonus_de_voie():
    from shapely.geometry import LineString
    from labuse.implantation.hauteurs_terrain import toit_projet, complet
    voie = LineString([(0, 0), (25, 0)])
    scene = NS(terrain_etude=NS(voie_edges=[voie], voie_hypothese=True),
               of=lambda kind: [NS(ref="A", geom_world=box(0, 4.357, 10, 14))])
    regles = NS(insee="97411", zone="Ud")
    conv = NS(hauteur_sommet_m=lambda n: 12)
    limites = toit_projet(scene, "A", {}, [], conv, regles, 4)
    assert complet(regles, conv, limites)
    assert limites[0][2] == 14.35 and "confirmer" in limites[0][3].citation
    scene.terrain_etude.voie_edges = []
    assert not toit_projet(scene, "A", {}, [], conv, regles, 4)
