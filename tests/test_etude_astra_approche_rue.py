from contextlib import nullcontext

import pytest
from shapely.geometry import Polygon

from labuse.implantation.raccord_voirie import lire_approche


RAMPE = Polygon([(0, 2), (0, -2), (10, -2), (10, 2)])


class Resultat:
    def __init__(self, lignes):
        self.lignes = lignes

    def mappings(self):
        return self

    def all(self):
        return self.lignes


class Base:
    def __init__(self, axes, parcelles=()):
        self.axes = axes
        self.parcelles = parcelles

    def begin_nested(self):
        return nullcontext()

    def execute(self, requete, params):
        if "idus" in params:
            assert params["idus"] == ["terrain"]
            return Resultat(self.parcelles)
        return Resultat([{"ligne": wkt, "largeur": largeur, "edition": "édition témoin",
                          "nature": "Route à 1 chaussée"} for wkt, largeur in self.axes])


@pytest.mark.parametrize(("axes", "etat"), [
    ([], "aucun axe recoupé"),
    ([("LINESTRING (-12 0,-1 0)", 3)], "axes confondus"),
    ([("LINESTRING (-5 -1,-5 1)", 5), ("LINESTRING (-5 0,-8 4)", 5)], "intersection ambiguë"),
    ([("LINESTRING (0 -2,0 2)", 4)], "intersection ambiguë"),
])
def test_intersection_absente_ou_ambigue(axes, etat):
    r = lire_approche(Base(axes), None, RAMPE)
    assert r == {"etat": etat, "portee_m": 25}


class Relief:
    pas = 1

    def __init__(self, manque=False):
        self.manque = manque

    def lire(self, points):
        return [None if self.manque and abs(p.x + 2) < 0.01 else p.x + 50 for p in points]

    def libelle(self):
        return "grille témoin"


@pytest.mark.parametrize("largeur", [None, "n.c.", "NaN", "inf", "0", "-1"])
def test_seul_le_premier_axe_compte_et_le_trou_de_relief_reste_inconnu(largeur):
    axes = [("LINESTRING (-6 -3,-6 4)", 2), ("LINESTRING (-4 -1,-4 1)", largeur)]
    r = lire_approche(Base(axes), Relief(manque=True), RAMPE)
    assert r["distance_m"] == 4 and r["largeur_m"] is None
    assert "denivele_m" not in r and "autres_parcelles" not in r


def test_le_segment_expose_ses_parcelles_et_les_deux_cotes_sans_en_deduire_un_droit():
    db = Base([("LINESTRING (-4 -1,-4 1)", 3.5)], [{"idu": "voisin", "longueur": 2.25}])
    r = lire_approche(db, Relief(), RAMPE, ["terrain"])
    assert (r["terrain_axe_m"], r["terrain_seuil_m"], r["denivele_m"]) == (46, 50, 4)
    assert r["source_relief"] == "grille témoin" and r["largeur_m"] == 3.5
    assert r["autres_parcelles"] == [{"idu": "voisin", "longueur_m": 2.25}]
    assert "voisin sur 2,25 m" in r["lecture"]



@pytest.mark.parametrize("virages,attendu", [(True, "entièrement sur le plancher"), (False, "Virages sur la pente non vérifiés")])
def test_le_dossier_distingue_la_portee_de_l_essai_et_conserve_sa_revision(virages, attendu):
    from labuse.exports.etude_decision import rendu_decision
    v = {"ref": "plan", "programme": {"par_type": {"T2": 1}}, "resume": {"logements": 1, "sdp_m2": 40},
         "stationnement": {"liaison": {"motif": "Essai de trajet.", "reliees": 2, "total": 2,
                                       "raccord": {"pente_pct": 12}, "manoeuvre": {"virages_a_plat": virages}}}}
    if virages:
        v["stationnement"]["liaison"].update(approche_voie={"lecture": "Axe routier témoin."},
                                             autre_palier={"profondeur_m": 8, "places_au_plan": 1, "atteintes": 1})
    dossier = {"revision_id": "ER-temoin", "entrees": {"idus": []}, "variantes": [v]}
    html = rendu_decision(dossier, "plan", "12/12/2026")["html"]
    assert attendu in html and "ER-temoin" in html
    assert ("Axe routier témoin." in html) == virages
    assert ("atteintes après la descente droite" in html) == virages
