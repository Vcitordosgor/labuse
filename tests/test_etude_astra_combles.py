"""Le comble est dessiné dans le toit, indépendamment du nombre de logements du bas."""
from types import SimpleNamespace
import pytest
from shapely.geometry import box, LineString
from shapely.affinity import rotate

from labuse.implantation.combles import ajouter, bande, applicable
from labuse.implantation.conventions import charger
from labuse.implantation.geometrie import Frame, Scene, Objet
from labuse.implantation.hauteurs_terrain import toit_projet


def test_plancher_horizontal_et_pente():
    assert bande(14, 4.2) == pytest.approx(7)
    assert bande(14, 2.1) == 0
    assert bande(14, 7.01) == 0
    assert bande(20, 2.99) == 0


def plan(angle=0, noyau=True):
    cadre = Frame(0,0,0)
    terrain = box(-50,-50,50,50)
    scene = Scene(cadre, terrain, terrain, True, [])
    scene.montees_combles = {}
    scene.combles_mesures = True
    def placer(kind, g, n=None, t=None):
        scene.ajouter(Objet(kind,rotate(g,angle,origin=(0,0)),n,t,"B"))
    placer("batiment_emprise", box(0,0,40,13))
    if noyau:
        placer("noyau", box(19,1.4,21,13),0)
    placer("module",box(0,1.4,6,13),0,"T2")
    r = SimpleNamespace(insee="97411", zone="Uh", hauteur_faitage=SimpleNamespace(valeur=7))
    return scene, charger(), r


@pytest.mark.parametrize("angle", [0, 27, 90])
def test_comble_deux_cotes_arrivee_directe(angle):
    s,cv,r = plan(angle)
    assert applicable(r)
    assert ajouter(s,cv,r,1) == 2
    palier, = [o.geom_local for o in s.of("noyau") if o.comble]
    logements = [o.geom_local for o in s.of("module") if o.comble]
    assert logements[0].intersection(logements[1]).area == 0
    for g in logements:
        assert g.distance(palier) < 1e-6
        assert g.intersection(palier).area < 1e-6
        assert g.area == pytest.approx(cv.empreinte_module_m2("T2"))
        assert rotate(g,-angle,origin=(0,0)).bounds[1] > 3.25


def test_refus_sans_palier_et_sans_profondeur():
    s,cv,r = plan(noyau=False)
    assert ajouter(s,cv,r,1) == 0
    s,cv,r = plan()
    s.montees_combles["B"] = 2.2
    assert ajouter(s,cv,r,1) == 0
    r.zone = "Uha"
    assert not applicable(r)


def test_toute_partie_trop_basse_est_refusee_par_le_controle_independant():
    s,cv,r = plan()
    assert ajouter(s,cv,r,1)
    s.finaliser_monde()
    face = {"_profil":(6.5,None,None,LineString([(0,6.5),(40,6.5)]))}
    s.of("module")[-1].geom_world = box(0,0,12,6)
    assert not toit_projet(s,"B",face,[("sommet",4.6,7,r)],cv,r,1)


def test_croupe_plafonne_la_coupe_et_le_palier():
    from labuse.implantation.niveaux import profil_toit
    axe = LineString([(0,0),(0,40)])
    ridge = LineString([(0,-1),(0,41)])
    points = profil_toit(axe,axe,ridge,6.5,4,True)
    assert points[0] == (0,0) and points[-1] == (40,0)
    assert (4,4) in points and (36,4) in points
    s,cv,r = plan(90)
    assert ajouter(s,cv,r,1)
    s.finaliser_monde()
    face = {"_profil":(6.5,None,None,LineString([(-6.5,-1),(-6.5,41)]))}
    s.of("module")[-1].geom_world = box(-7,1,-6,9)
    assert not toit_projet(s,"B",face,[("sommet",4.6,7,r)],cv,r,1)


def test_composition_des_etages_garde_surfaces_et_proportions():
    from labuse.implantation.repartition_etages import composer_etages
    from collections import Counter
    longueurs = (50,65,80)
    parts = (300,400,300)
    travees = ((150,3),(130,2),(130,2),(240,3))
    solution = composer_etages(parts,longueurs,travees,8)
    assert len(solution)==4
    for etage,(surface,nb) in zip(solution,travees):
        assert 0<len(etage)<=nb
        assert sum(longueurs[t] for t in etage)<=surface
    assert Counter(t for etage in solution for t in etage)=={0:3,1:4,2:3}
    assert not composer_etages(parts,longueurs,travees,10)


def test_retrait_du_parking_conserve_le_toit_mesure_sans_egout_reglementaire():
    from dataclasses import replace
    from labuse.implantation.controles import controle_combles, REUSSI, ECHOUE
    from labuse.implantation.regles import charger as reglement
    s,cv,r = plan()
    assert ajouter(s,cv,r,1)
    s.montees_combles["B"] = 4.2
    bati = replace(s, sous_sol=None, stationnement_note=None)
    ui = reglement("97411","Ui")
    assert ui.hauteur_egout.valeur is None
    assert bati.combles_mesures and bati.montees_combles["B"] == 4.2
    assert controle_combles(bati,cv,ui,1).resultat == REUSSI
    assert controle_combles(replace(bati,combles_mesures=False),cv,ui,1).resultat == ECHOUE
