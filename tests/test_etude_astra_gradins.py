from dataclasses import replace
from types import SimpleNamespace
from xml.etree import ElementTree

import pytest
from shapely.geometry import box

from labuse.implantation.conventions import charger as charger_conventions
from labuse.implantation.geometrie import Frame, Objet, Scene
from labuse.implantation.gradins import proposer
from labuse.implantation.moteur import Scenario


def exemple():
    conv = replace(charger_conventions(), hauteur_etage_m=3.)
    terrain = box(-2,-2,32,12)
    scene = Scene(Frame(0,0,0), terrain, terrain, True, [])
    for niveau in range(3):
        for i in range(6):
            rect = box(5*i,0,5*i+5,10)
            scene.ajouter(Objet("module", rect, niveau, "T2", "B", rect))
    scene.plateformes = {"B": {"min_m": 100., "max_m": 109., "rdc_m": 104.5}}
    regle = SimpleNamespace(validee=True, valeur=9, article="essai", page_pdf=1)
    regles = SimpleNamespace(hauteur_egout=regle, hauteur_faitage=SimpleNamespace(validee=False))
    return Scenario(SimpleNamespace(assiette=terrain),conv,regles,scene,None,[],[],"essai","barre",3,"essai")


def feature(g, prop):
    return {"properties": prop, "bounds": g.bounds}


def test_coupe_gradins_garde_les_logements_entiers_et_le_plafond():
    class Relief:
        def lire(self, pts):
            return [100.+.3*p.x for p in pts]

    sc = exemple()
    g = proposer(Relief(), sc, feature)
    assert g and 0 < g["logements"] < 18
    assert g["egout_aval_m"] <= 9
    assert g["par_type"] == {"T2": g["logements"]}
    cellules = [f["properties"] for f in g["modele"]["objets"] if f["properties"]["kind"] == "module"]
    assert all(f["surface_dessinee_m2"] == 50 for f in cellules)
    assert len(cellules) == g["logements"]
    assert len({c["rdc_m"] for c in g["plateformes"].values()}) > 1
    assert g["modele"]["profil_complet"]
    ElementTree.fromstring(g["coupe_svg"])
    assert len(sc.scene.objets) == 18


@pytest.mark.parametrize("lecture", [lambda pts:[None]*len(pts), lambda pts:[], lambda pts:[102.]*len(pts)])
def test_lacune_ou_terrain_plat_sans_proposition(lecture):
    assert proposer(SimpleNamespace(lire=lecture), exemple(), feature) is None


def test_un_etage_ne_reapparait_pas_au_dessus_d_un_vide():
    sc = exemple()
    sc.scene.objets = [o for o in sc.scene.objets if o.niveau != 1 or o.geom_local.bounds[0]>=10]
    g = proposer(SimpleNamespace(lire=lambda pts:[100.+.1*p.x for p in pts]),sc,feature)
    assert g
    cellules = {(f["properties"]["ref"], f["properties"]["niveau"], f["bounds"])
                for f in g["modele"]["objets"] if f["properties"]["kind"] == "module"}
    assert cellules
    for ref, niveau, bounds in cellules:
        if niveau > 0:
            assert (ref,niveau-1,bounds) in cellules


def test_le_local_d_activite_du_rdc_n_est_pas_replique_en_etage():
    sc = exemple()
    sc.scene.objets[0] = replace(sc.scene.objets[0], kind="rdc_activite", type_logement=None)
    cotes = SimpleNamespace(lire=lambda pts: [100.+.3*p.x for p in pts])
    assert proposer(cotes, sc, feature) is None


def test_paliers_alignent_les_coursives_sans_depasser_le_plafond():
    from labuse.implantation.paliers import ajuster

    conv = replace(charger_conventions(), hauteur_etage_m=3.)
    objets = []
    for n in range(2):
        objets.extend([
            Objet("noyau", box(0, 0, 4, 5), n, ref="B.1"),
            Objet("coursive", box(4, 0, 10, conv.largeur_coursive_m), n, ref="B.1"),
            Objet("coursive", box(10, 0, 16, conv.largeur_coursive_m), n, ref="B.2"),
            Objet("module", box(10, conv.largeur_coursive_m, 16, 8), n, "T2", "B.2"),
        ])
    objets.append(Objet("module", box(30, 0, 36, 8), 0, "T2", "B.3"))
    cotes = {ref: dict(rdc_m=z, min_m=bas, max_m=haut) for ref, z, bas, haut in
             [("B.1", 10., 9., 10.1), ("B.2", 10.1, 9.2, 10.3), ("B.3", 14., 13., 15.)]}
    resultat = ajuster(objets, cotes, conv, 8., None)
    assert resultat["modules_etage"] == resultat["relies_a_une_cage"] == 1
    assert cotes["B.1"]["rdc_m"] == cotes["B.2"]["rdc_m"]
    for p in cotes.values():
        assert p["egout_aval_m"] <= 8 and p["max_m"]-p["rdc_m"] <= 1.5


@pytest.mark.parametrize("largeur,cage_basse,attendu", [(1.4, True, 1), (.8, True, 0), (1.4, False, 0)])
def test_passage_et_cage_superposee_sont_indispensables(largeur, cage_basse, attendu):
    from labuse.implantation.paliers import _compter

    conv = replace(charger_conventions(), largeur_coursive_m=1.4)
    objets = [Objet("module", box(8, 0, 13, 5), 1, "T2", "B.1"),
              Objet("coursive", box(4, 0, 8, largeur), 1, ref="B.1"),
              Objet("noyau", box(0, 0, 4, 5), 1, ref="B.1")]
    if cage_basse:
        objets.append(Objet("noyau", box(0, 0, 4, 5), 0, ref="B.1"))
    assert _compter(objets, {"B.1": 10.}, conv) == (1, attendu)
