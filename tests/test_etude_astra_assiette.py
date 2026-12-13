import pytest

from labuse.api import app as api
from labuse.api.modules import _attach_garde_fiche
from labuse.faisabilite import potentiel_batir, surface_retenue
from labuse.implantation.service import valider_entree_etude


def installer(monkeypatch, valeurs, estimations):
    monkeypatch.setattr(potentiel_batir, 'potentiel_batir', lambda db, idu: {
        'sdp_restante_m2': valeurs[idu], 'motif': idu})
    monkeypatch.setattr(surface_retenue, 'estimation_rapide_m2', lambda db, idu: estimations[idu])
    monkeypatch.setattr(api, '_potentiel_transformation_block', lambda db, idu: {
        'calcul': dict(emprise_constructible_m2=70, niveaux_max=2, sdp_max_m2=0)})


def lire(idus):
    p = {}
    _attach_garde_fiche(None, p, idus)
    return p['_garde_fiche']


def test_doublon_refuse_avant_calcul():
    with pytest.raises(ValueError, match='plusieurs fois'):
        valider_entree_etude({'idus': ['97409000AX0255', '97409000AX0256', '97409000AX0255']})


def test_comparaison_sans_double_compte_ni_gabarit_emprunte(monkeypatch):
    installer(monkeypatch, {'A': 40, 'B': 0}, {'A': 50, 'B': 60})
    g = lire(['A', 'B', 'A'])
    assert g == lire(['B', 'A'])
    assert g == dict(sdp_fiche_m2=40, sdp_max_m2=110, motif_fiche=None,
                     occupation_supposee_pct=None, emprise_constructible_m2=None)
    assert lire(['A'])['occupation_supposee_pct'] == 0


@pytest.mark.parametrize('inconnue', [None, -1, True, float('nan'), float('inf')])
def test_valeur_partielle_ne_devient_pas_un_total(monkeypatch, inconnue):
    installer(monkeypatch, {'A': inconnue, 'B': 20}, {'A': 0, 'B': 30})
    g = lire(['A', 'B'])
    assert g['sdp_fiche_m2'] is None and g['sdp_max_m2'] == 30
    installer(monkeypatch, {'A': 0, 'B': 0}, {'A': 0, 'B': inconnue})
    g = lire(['B', 'A'])
    assert g['sdp_fiche_m2'] == 0 and g['sdp_max_m2'] is None


def test_union_zonee_puis_exclusions_superposees(monkeypatch):
    from shapely.geometry import box
    from labuse.implantation import terrain

    monkeypatch.setattr(terrain, "_intersections_plu", lambda *_: [
        ("U", "UA", box(0, 0, 10, 10).wkt),
        ("U", "UA", box(10, 0, 20, 10).wkt),
        ("U", "UB", box(20, 0, 22, 10).wkt),
        ("N", "N", box(22, 0, 30, 10).wkt)])
    assiette, zonee = terrain._zone_constructible(None, "", "UA")
    assert zonee and assiette.area == 200
    nette = terrain.assiette_nette(assiette, box(0, 0, 5, 10), box(4, 0, 7, 10),
                                   box(19, 0, 30, 10))
    assert nette.equals(box(7, 0, 19, 10))
    assert terrain.assiette_nette(assiette, assiette).is_empty
