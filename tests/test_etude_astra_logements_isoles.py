"""Nombre de logements d’un plan complet séparés des allées par le risque."""
import pytest
from shapely.geometry import box
from labuse.implantation.decision import lecture_du_plan
from labuse.implantation.service import _feature


def rectangle(kind, x, y, largeur, profondeur, **props):
    g = box(330000 + x, 7670000 + y, 330000 + x + largeur, 7670000 + y + profondeur)
    return _feature(g, {"kind": kind, **props})


@pytest.mark.parametrize(("y", "total", "par_type", "compter"), [
    (3, 2, {"T2": 1, "T3": 1}, True),
    (18, 2, {"T2": 1, "T3": 1}, False),
    (3, 3, {"T2": 1, "T3": 1}, False),
    (3, 2, {"T4": 2}, False),
])
def test_decompte_reserve_aux_modules_complets_et_entierement_attribuables(y, total, par_type, compter):
    objets = [rectangle("assiette", 0, 0, 50, 50), rectangle("ppr_rouge", 0, 20, 50, 5),
              rectangle("batiment_emprise", 4, 3, 8, 8), rectangle("allee", 1, 25, 10, 20)]
    modules = [rectangle("module", 4, y, 8, 8, type_logement="T2"),
               rectangle("module", 5, 28, 8, 8, type_logement="T3")]
    v = {"geojson": {"features": objets}, "resume": {"logements": total},
         "programme": {"par_type": par_type}, "modele_niveaux": {"objets": modules}}
    texte = lecture_du_plan(v)["acces_isole"]
    assert "64 m²" in texte
    assert ("1 logement dessiné se trouve" in texte) == compter
