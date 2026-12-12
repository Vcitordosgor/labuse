from types import SimpleNamespace

from shapely.geometry import LineString, box

from labuse.implantation.conventions import charger
from labuse.implantation.geometrie import _raccorder_bande
from labuse.implantation.moteur import _conventions_desserte


def test_seuil_reglementaire_et_stationnement():
    conv = charger()
    regles = SimpleNamespace(desserte={"largeur_min_m": 5, "seuil_logements": 7})
    assert _conventions_desserte(conv, regles, {"T2": 6}, "aerien") is conv
    assert _conventions_desserte(conv, regles, {"T2": 7}, "sous_sol") is conv
    assert _conventions_desserte(conv, SimpleNamespace(desserte=None), {"T2": 7}, "aerien") is conv
    dessin = _conventions_desserte(conv, regles, {"T2": 4, "T3": 3}, "aerien")
    assert dessin.acces_largeur_m >= 5 and dessin.passage_desserte_m == 5


def test_la_derniere_place_garde_un_passage_entier_dans_l_allee():
    regles = SimpleNamespace(desserte={"largeur_min_m": 5, "seuil_logements": 7})
    conv = _conventions_desserte(charger(), regles, {"T2": 8}, "aerien")
    voie = LineString([(10, 0), (25, 0)])
    scene = SimpleNamespace(assiette_local=box(0, 0, 40, 30), voie_local=[voie], ppr_rouge_local=None)
    allee = box(0, 12, 40, 17)
    # La première et la dernière place n'ont que leur demi-largeur jusqu'au bord.
    cands = [(x, 17, "haut") for x in (0, 10, 15, 20, 37.5)]
    total, passage, _, places, _ = _raccorder_bande(scene, conv, None, voie, 5, allee, cands, 0, 30)
    assert total == 3
    assert [p.bounds[0] for p in places] == [10, 15, 20]
    assert passage.bounds[2] >= 20 + conv.place_largeur_m / 2 + conv.passage_desserte_m / 2
    assert allee.covers(passage)
