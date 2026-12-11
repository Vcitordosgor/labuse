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
