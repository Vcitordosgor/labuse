from collections import Counter

from shapely.ops import unary_union

from labuse.implantation.ailes import _dessiner
from labuse.implantation.conventions import charger


def test_deux_ailes_partagent_un_vrai_noyau_et_restent_dans_le_programme():
    c = charger()
    demande = {"T2": 7, "T3": 6, "T4": 4}
    objets = _dessiner(c, demande, [24,22], 3, 1)
    assert objets
    modules = [o for o in objets if o.kind == "module"]
    dessin = Counter(o.type_logement for o in modules)
    assert dessin <= Counter(demande)
    for n in {o.niveau for o in modules}:
        etage = [o for o in objets if o.niveau == n]
        noyaux = [o.geom_local for o in etage if o.kind == "noyau"]
        assert len(noyaux) == 1
        assert abs(noyaux[0].area-c.surface_noyau_m2) < 1e-6
        passage = unary_union([o.geom_local for o in etage if o.kind in {"coursive","noyau"}])
        assert passage.geom_type == "Polygon"
        portes = [o for o in etage if o.kind == "module"]
        assert len(portes) <= c.max_logements_par_noyau
        for o in portes:
            assert o.geom_local.intersection(passage).area < 1e-6
            assert o.geom_local.intersection(passage).length >= c.largeur_coursive_m
            assert abs(o.geom_local.area-c.empreinte_module_m2(o.type_logement)) < 1e-6
    assert _dessiner(c, demande, [0,22], 3, 1) is None
