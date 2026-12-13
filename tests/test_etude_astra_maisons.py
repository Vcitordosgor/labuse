"""Maisons sur un seul terrain, sans division ni transformation en collectif."""
import pytest
from shapely.geometry import box
from shapely.ops import unary_union

from labuse.implantation.maisons import grille
from labuse.implantation.conventions import charger
from labuse.implantation.service import valider_entree_etude


@pytest.mark.parametrize("rang", [1, 2])
def test_trames_sur_assiette_evidee(rang):
    terrain = box(0, 0, 65, 50).difference(box(0, 0, 18, 30))
    c = charger()
    surface = c.empreinte_module_m2("T4")
    groupes = list(grille(terrain, surface, c.largeur_module("T4"), rang, 6, 0))
    assert max(map(len, groupes)) == rang
    blocs = [unary_union(g) for g in groupes]
    for i, bloc in enumerate(blocs):
        assert terrain.covers(bloc)
        assert bloc.area == pytest.approx(surface * len(groupes[i]))
        assert all(bloc.distance(autre) >= 6 - 1e-6 for autre in blocs[:i])


def test_maisons_programme_et_stationnement():
    q = dict(idus=["97411000ZZ0001"], type_projet="maisons", stationnement="aerien",
             programme=dict(mode="maximum", parts={"T4": 100}))
    valider_entree_etude(q)
    for modif in (dict(stationnement="sous_sol"), dict(programme=dict(mode="maximum", parts={"T2": 100}))):
        with pytest.raises(ValueError, match="plain-pied"):
            valider_entree_etude(q | modif)


def test_cour_compte_des_places_entieres_et_ne_traverse_pas_le_rouge():
    from types import SimpleNamespace
    from shapely.geometry import LineString
    from labuse.implantation.maisons import cour

    scene = SimpleNamespace(assiette_local=box(0, 0, 40, 45),
                            voie_local=[LineString([(0, 0), (40, 0)])], ppr_rouge_local=None)
    objets = next(cour(scene, charger(), 7))
    assert len([o for o in objets if o.kind == "place"]) == 7
    plan = unary_union([o.geom_local for o in objets])
    assert scene.assiette_local.covers(plan)
    assert plan.area == pytest.approx(sum(o.geom_local.area for o in objets))
    assert objets[0].geom_local.intersection(scene.voie_local[0]).length >= charger().acces_largeur_m
    scene.ppr_rouge_local = box(0, 1, 40, 2)
    assert not list(cour(scene, charger(), 7))


def test_collectif_et_villas_exige_un_bareme_commun_et_pas_de_rdc_parking():
    q = dict(idus=["97411000ZZ0001"], type_projet="collectif_villas", stationnement="sous_sol",
             programme=dict(mode="maximum", parts={"T2": 30, "T3": 40, "T4": 30}))
    valider_entree_etude(q)
    with pytest.raises(ValueError, match="barème commun"):
        valider_entree_etude(dict(q, idus=["97404000ZZ0001"]))
    with pytest.raises(ValueError, match="stationnement"):
        valider_entree_etude(dict(q, stationnement="rdc"))
    with pytest.raises(ValueError, match="capacité maximale"):
        valider_entree_etude(dict(q, programme={"mode": "saisi"}))


def test_villa_etage_un_t4_une_seule_fois():
    from types import SimpleNamespace
    from dataclasses import replace
    from labuse.implantation.capacite import _logements_par_type
    from labuse.implantation.geometrie import Frame
    from labuse.implantation.maisons import dessiner
    c = charger()
    cv = replace(c, modules={**c.modules, "T4": replace(c.modules["T4"], duplex=True)})
    zone = box(0, 0, 40, 40)
    terrain = SimpleNamespace(assiette=zone, zone_implantation=zone, voie_edges=[])
    dalle = box(0, 0, 6, cv.empreinte_module_m2("T4") / 6)
    plan = dessiner(terrain, Frame.depuis(zone), [(0, dalle, [dalle])], 2)
    assert _logements_par_type(plan.of("module"), cv) == {"T4": 1}
    assert [o.niveau for o in plan.of("module")] == [0, 1]
    assert sum(o.geom_local.area for o in plan.of("module")) == pytest.approx(c.empreinte_module_m2("T4"))
    assert len(plan.of("batiment_emprise")) == 1


def test_trame_etroite_ne_supprime_pas_le_noyau():
    from labuse.implantation.geometrie import _meilleure_bande
    zone = box(0, 0, 7, 14)
    assert _meilleure_bande(zone, 0, 14, 14, 0, 7, False) is None
    assert _meilleure_bande(zone, 0, 14, 14, 0, 7, False, largeur_min=6.9)
    assert not _meilleure_bande(zone, 0, 14, 14, 0, 7, False, largeur_min=7.1)
