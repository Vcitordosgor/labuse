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


def test_parking_compact_partage_allee_sans_perdre_de_place(monkeypatch):
    from types import SimpleNamespace
    from shapely.geometry import box
    from labuse.implantation import geometrie as geo

    scene = SimpleNamespace(objets=[], parking_compact=False)
    conv = SimpleNamespace(place_longueur_m=5, place_largeur_m=2.5, allee_largeur_m=5)
    candidats = [(x, y, cote) for y, cote in [(0, "bas"), (10, "haut")] for x in (0, 2.5, 5, 7.5)]
    monkeypatch.setattr(geo, "_bandes_stationnement", lambda *_: [(None, box(0, 5, 10, 10), candidats)])

    def raccorder(_sc, _cv, _bati, _reseau, n, _allee, ordre, *_):
        places = [box(x, y, x + 2.5, y + 5) for x, y, _ in ordre[:n]]
        gauche = min(p.bounds[0] for p in places)
        droite = max(p.bounds[2] for p in places)
        return len(places), box(gauche, 5, droite, 10), box(-3, 5, 0, 10), places, set()

    monkeypatch.setattr(geo, "_raccorder_bande", raccorder)
    args = (scene, conv, None, None, None, 4, (0, 0, 10, 15))
    avant = geo._poser_une_bande(*args)
    scene.parking_compact = True
    apres = geo._poser_une_bande(*args)
    assert avant[0] == apres[0] == 4
    assert apres[1].area == avant[1].area / 2


def test_decompte_net_prescriptions_hors_rouge():
    from labuse.implantation.decision import bilan_assiette
    lignes = bilan_assiette(dict(aire_dessin_m2=800, aire_nette_m2=560,
                                 ppr_rouge_m2=100, prescriptions_retirees_m2=150))
    assert [l['surface_m2'] for l in lignes] == [-100, -140, 560]
    assert '10 m² déjà retirés' in lignes[1]['libelle']
    assert bilan_assiette({}) == []


def test_naturel_prioritaire_en_cas_de_superposition(monkeypatch):
    from shapely.geometry import box
    from labuse.implantation import terrain

    monkeypatch.setattr(terrain, "_intersections_plu", lambda *_: [
        ("U", "UB", box(0, 0, 50, 20).wkt),
        ("A", "A", box(0, 0, 4, 20).wkt),
        ("N", "N", box(3, 0, 5, 20).wkt)])
    retenu, zonee = terrain._zone_constructible(None, "", "UB")
    assert zonee and retenu.equals(box(5, 0, 50, 20))


@pytest.mark.parametrize("champ", ["emprise_ces", "pleine_terre"])
def test_regle_inconnue_interdit_le_prix(champ):
    from dataclasses import replace
    from labuse.implantation.regles import charger, Regle
    from labuse.implantation.decision import reserve_sol
    from labuse.implantation.economie_etude import chiffrer

    regles = charger("97418", "UA")
    assert regles.emprise_ces.absent and regles.emprise_ces.article == "U7.2"
    assert reserve_sol(regles, 1000) is None
    inconnue = Regle("inconnue", None, "%", False)
    for r in (inconnue, replace(inconnue, absent=True)):
        reserve = reserve_sol(replace(regles, espaces_libres=None, **{champ: r}), 1000)
        assert reserve and "incomplète" in reserve["message"]
        with pytest.raises(ValueError, match="base de prix"):
            chiffrer({"reserve_sol": reserve}, {}, {})


def test_seuils_cites_et_prospect_en_retrait():
    from types import SimpleNamespace
    from labuse.implantation.regles import charger
    from labuse.implantation.moteur import reculs_pour_hauteur

    for zone, taux in [("Uj", 35), ("Um", 35), ("Uh", 50)]:
        sol = charger("97411", zone).pleine_terre
        assert sol.validee and sol.valeur == taux and sol.citation
    regles = charger("97418", "UA")
    terrain = SimpleNamespace(autres_edges=[1, 2], mitoyennes=(0,))
    assert reculs_pour_hauteur(terrain, regles, 14)[1] == [0, 7]
    assert reculs_pour_hauteur(terrain, regles, 4)[1] == [0, 3]


def test_ppr_intersection_mixte_et_objets_absents():
    from types import SimpleNamespace
    from shapely.geometry import GeometryCollection, LineString, box
    from labuse.implantation.ppr_diagnostic import diagnostic

    zone = GeometryCollection([box(0, 0, 5, 5), LineString([(10, 0), (12, 0)])])
    objets = [SimpleNamespace(kind="batiment_emprise", geom_world=box(3, 0, 8, 3))]
    resultat, = diagnostic(SimpleNamespace(objets=objets),
                           [{"attrs": {}, "geom": zone, "id": 1, "subtype": "R1"}])
    assert resultat["surface_zone_m2"] == 25
    assert resultat["intersections_m2"]["batiment"] == 6
    assert resultat["intersections_m2"]["sous_sol"] == 0
    assert not resultat["objets_presents"]["sous_sol"]


def test_zone_introuvable_ne_recupere_pas_les_droits_voisins(monkeypatch):
    from shapely.geometry import box
    from labuse.implantation import terrain

    monkeypatch.setattr(terrain, "_intersections_plu", lambda *_: [
        ("U", "UB", box(0, 0, 6, 10).wkt), ("U", "UC", box(6, 0, 10, 10).wkt)])
    assert terrain._zone_constructible(None, "", "UA") == (None, True)


@pytest.mark.parametrize("distance", [0.0, 0.001, 0.10, 0.175, 0.2, 2.98, 3.0])
def test_contact_reel_ou_retrait_complet(distance):
    from types import SimpleNamespace
    from shapely.geometry import LineString, box
    from labuse.implantation.controles import controle_implantation_limite, ECHOUE
    from labuse.implantation.moteur import batiment_en_limite

    terrain = SimpleNamespace(autres_edges=[LineString([(0, 0), (0, 20)])],
                              autres_types=["side"], mitoyennes=(0,))
    batiments = [box(distance, 2, 10, 15)]
    il = {"limites_max": 1, "article": "7", "citation": "en limite ou à 3 m"}
    assert batiment_en_limite(batiments, terrain) == (distance == 0)
    controle = controle_implantation_limite(batiments, terrain, il, hauteur_m=6, recul_m=3)
    assert (controle.resultat == ECHOUE) == (0 < distance < 3)


def test_contact_d_un_batiment_ne_dispense_pas_le_voisin_du_prospect():
    from types import SimpleNamespace
    from shapely.geometry import LineString, box
    from labuse.implantation.controles import controle_prospect, ECHOUE

    terrain = SimpleNamespace(autres_edges=[LineString([(0, 0), (0, 40)])], mitoyennes=(0,))
    pc = {"separatives": {"min_m": 3, "fraction": 0.5}}
    controle = controle_prospect([box(0, 0, 8, 10), box(4, 20, 12, 30)], terrain, pc, hauteur_m=12)
    assert controle.resultat == ECHOUE


def test_mur_en_limite_dessine_et_compte_sans_empieter_sur_une_exclusion():
    from types import SimpleNamespace
    from shapely.geometry import LineString, box
    from labuse.implantation.geometrie import Objet, ajuster_facades
    from labuse.implantation.controles import contact_limite_m

    bord = LineString([(0, 0), (0, 20)])
    terrain = SimpleNamespace(autres_edges=[bord], mitoyennes=(0,))
    initial = box(0.15, 2, 10, 12)
    obj = Objet("batiment_emprise", initial)
    murs = []
    scene = SimpleNamespace(of=lambda kind: [obj], ajouter=murs.append, frame=SimpleNamespace(to_local=lambda g: g),
                            zone_local=box(0, 0, 20, 20).difference(box(0, 4, .1, 6)))
    ajuster_facades(scene, terrain)
    assert obj.geom_local.equals(initial)
    scene.zone_local = box(0, 0, 20, 20)
    ajuster_facades(scene, terrain)
    assert murs[0].geom_local.area == pytest.approx(1.5)
    assert obj.geom_local.area == pytest.approx(initial.area + 1.5)
    assert contact_limite_m(obj.geom_local, bord) == pytest.approx(10)
    assert scene.zone_local.covers(obj.geom_local)


def test_axe_traversant_independant_du_sens_des_limites():
    from shapely.geometry import LineString
    from labuse.implantation.moteur import axe_traversant

    a = LineString([(0, 0), (0, 40)])
    b = LineString([(20, 0), (21, 40)])
    angle = axe_traversant(a, b, 13)
    assert 179 < angle < 180
    assert axe_traversant(b.reverse(), a.reverse(), 13) == pytest.approx(angle)
    assert axe_traversant(a, b, 30) is None
    assert axe_traversant(a, LineString([(10, 0), (10, 40)]), 13) is None


def test_ppr_b3_pieces_par_ouvrage_sans_lever_la_reserve():
    from labuse.implantation.ppr_diagnostic import instructions
    attrs = dict(code_insee="97411", document="PPR", approbation="2012-10-17", code_degre="B3")
    mesures = dict(batiment=100, sous_sol=0, places_surface=30, places_enterrees=0, desserte=12)
    d = instructions(attrs, mesures)
    texte = " ".join(d["a_obtenir"])
    assert "Sous-sol" not in texte and "fermeture" in texte and "non-aggravation" in texte
    assert "cote de référence" in texte and not d["reserve_levee"]
    d = instructions(attrs, dict(mesures, places_surface=0, sous_sol=100))
    texte = " ".join(d["a_obtenir"])
    assert "Sous-sol" in texte and "fermeture" not in texte and not d["reserve_levee"]
    assert "§ 9.2" not in instructions(dict(attrs, approbation="inconnue"), mesures)["etat"]
