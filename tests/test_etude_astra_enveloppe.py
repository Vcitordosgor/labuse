"""L'enveloppe ne reçoit aucun scénario. Les exemples sont géométriques."""
from dataclasses import replace
from types import SimpleNamespace
import pytest
from shapely.geometry import box,LineString

from labuse.implantation.enveloppe import parametres, DEFAUTS, composition, estimer, borne, besoin
from labuse.implantation.conventions import charger
from labuse.implantation.programme_maximum import ProgrammeMaximum
from labuse.implantation.regles import charger as reglement
from labuse.implantation.terrain import Terrain
from labuse.exports.etude_enveloppe import fourchette


class Plat:
    def libelle(self):
        return "Terrain synthétique"

    def sous_emprise(self, geom):
        return [40.,40.]


def exemple():
    sol = box(0,0,50,40)
    t = Terrain("97411","Saint-Denis",[],sol,2000,2000,sol,2000,
                [LineString([(0,0),(50,0)])],
                [LineString([(0,0),(0,40)]),LineString([(0,40),(50,40)]),LineString([(50,40),(50,0)])],
                True,None,constructible=sol)
    c = ProgrammeMaximum.lire(dict(commande=True,parts={"T2":50,"T3":50},surfaces={"T2":50,"T3":70}))
    return t, reglement("97411","Um"),c.commande.conventions(charger()),c


@pytest.mark.parametrize("p", [{"prudent":86},{"rendement_bas":91},{"ouvrage":0},{"haut":None},
                                {"comble":-1},{"surface":float("nan")},{"haut":True},{"inconnu":0}])
def test_valeurs_invalides(p):
    with pytest.raises(ValueError):
        parametres({"enveloppe":p})


def test_double_calcul_et_assiette():
    t,r,cv,m = exemple()
    avant=estimer(t,r,cv,m,"collectif",Plat(),{})
    assert avant["moyenne_m2"]==60
    assert avant["sol_reserve_m2"]==700
    for cle,part,rdt in (("prudent",.60,.70),("haut",.85,.80)):
        v=avant[cle]
        assert v["bati_m2"]==pytest.approx(v["utilisable_m2"]*part,abs=.1)
        assert v["bati_m2"]<=1000*part
        assert v["habitable_m2"]==pytest.approx(v["plancher_m2"]*rdt,abs=.1)
        assert v["logements"]<=v["habitable_m2"]/60+.01
        assert v["surface"]*15+v["bati_m2"]+700<=2000+.1
        assert v["places"]==v["surface"]+v["ouvrage"]+v["rdc"]
        assert v["comble_pct"]>0
    rouge=box(0,0,25,40)
    t=replace(t,constructible=t.assiette.difference(rouge),ppr_rouge=rouge)
    apres=estimer(t,r,cv,m,"collectif",Plat(),{})
    assert apres["sol_reserve_m2"]==350
    assert apres["haut"]["bati_m2"]<=425
    assert apres["haut"]["logements"]<avant["haut"]["logements"]


def test_zone_bleue_sans_parking_enterre_et_sans_double_compte():
    t,r,cv,m = exemple()
    t=replace(t,ppr_bleue=t.assiette,ppr_bleue_m2=2000,ppr_zones=[dict(
        geom=t.assiette,lecture_bleue={"article":"prescription"},interdit_ss=t.assiette)])
    e=estimer(t,r,cv,m,"collectif",Plat(),dict(enveloppe=dict(surface=100)))
    for k in ("prudent","haut"):
        v=e[k]
        assert v["ouvrage"]==0
        assert v["rdc"]>0
        assert v["plancher_m2"]==pytest.approx(v["bati_m2"]*(v["niveaux"]+v["comble_pct"]/100)-v["rdc"]*22,abs=1)


def test_absences_et_hypotheses():
    t,r,cv,m=exemple()
    assert "motif" in estimer(t,r,cv,m,"collectif",None,{})
    assert "motif" in estimer(t,replace(r,pleine_terre=replace(r.pleine_terre,citation=None)),cv,m,"collectif",Plat(),{})
    e=estimer(t,r,cv,m,"collectif",Plat(),{"enveloppe":{"comble":0,"prudent":35}})
    assert e["prudent"]["comble_pct"]==0
    assert e["prudent"]["bati_m2"]<=350
    assert DEFAUTS["prudent"]==60
    assert "Incohérence" in fourchette(e,e["haut"]["logements"]+1)
    assert "architecte peut" in fourchette(e,0)
    assert fourchette(None,2)==""


def test_villas_ponderees_sur_operation():
    m=ProgrammeMaximum.lire(dict(commande=True,parts={"T2":50,"T3":50},surfaces={"T2":50,"T3":70,"Villa":100},
                                 part_villas=10,type_villa="T5"))
    assert composition(m,m.commande.conventions(charger()))[0]==pytest.approx(64)


def test_places_par_destination_et_dispense():
    _,r,cv,m=exemple()
    assert besoin(2,m,cv,r,"collectif",120,True)==0
    assert besoin(3,m,cv,r,"collectif",180,True)>0
    assert besoin(20,m,cv,r,"etudiante",1200,False)<=besoin(20,m,cv,r,"collectif",1200,False)


def test_tri_union_avant_emprise_et_niveaux():
    t,r,cv,m = exemple()
    rouge = box(0,0,10,40)
    t = replace(t,constructible=t.assiette.difference(rouge),ppr_rouge=rouge)
    zones = [("frequent",box(0,0,15,40)),("moyen",box(5,0,20,40)),
             ("extreme",box(20,0,25,40))]
    class HorsEau(Plat):
        def sous_emprise(self, geom):
            if geom.area > 1:
                assert geom.intersection(box(0,0,25,40)).area < 1e-6
            return super().sous_emprise(geom)
    e = estimer(t,r,cv,m,"collectif",HorsEau(),{},zones_tri=zones)
    assert "1000.0 m² exposés, 600.0 m² retirés" in e["note"]
    assert e["sol_reserve_m2"] == 350
    assert e["haut"]["bati_m2"] <= 425
    assert e["haut"]["logements"] == estimer(
        replace(t,constructible=box(25,0,50,40)),r,cv,m,"collectif",Plat(),{})["haut"]["logements"]
    assert t.aire_nette_m2 == 1600


@pytest.mark.parametrize("secteur", [None, "S1"])
def test_tri_total_ou_indisponible_aucune_borne(secteur):
    t,r,cv,m = exemple()
    for zones, raison in ((None,"indisponible"),
                          ([("extreme",box(0,0,30,40)),("extreme",box(30,0,50,40))],"Aucune surface")):
        e = estimer(t,r,cv,m,"collectif",None,{},secteur=secteur,voie=40,zones_tri=zones)
        assert raison in e["motif"] and "haut" not in e and "prudent" not in e


def test_avap_le_dessin_part_de_la_meme_assiette_hors_tri(monkeypatch):
    from labuse.implantation import avap_capacite as ac, inondation_tri
    from labuse.implantation.uavap import lecture
    t,_,cv,m = exemple()
    t = replace(t,autres_types=["side","rear","side"],autres_cadastrales=[True]*3)
    inonde = box(0,0,20,40)
    monkeypatch.setattr(ac,"charger_projet",lambda *_: Plat())
    monkeypatch.setattr(inondation_tri,"lire",lambda *_: [("extreme",inonde)])
    def comparer(_,terrain,*args):
        assert terrain.aire_nette_m2==1200
        assert terrain.prescriptions_geom.equals(inonde)
        return dict(voie_m=40,capacites=[dict(secteur="S1",logements=None,motif="Non établi")])
    monkeypatch.setattr(ac,"comparer",comparer)
    p = ac.publier(dict(secteurs_avap=lecture(),terrain={},entrees={}),None,t,cv,None,m)
    ligne = p["secteurs_avap"]["capacites"][0]
    assert p["secteurs_avap"]["assiette_m2"]==1200
    assert "1200.0 m²" in ligne["enveloppe"]["note"]
    assert ligne["enveloppe"]["haut"]["bati_m2"]<=1200*.7*.85+.01
    monkeypatch.setattr(inondation_tri,"lire",lambda *_: [("moyen",t.assiette)])
    p = ac.publier(dict(secteurs_avap=lecture(),terrain={},entrees={}),None,t,cv,None,m)
    assert len(p["secteurs_avap"]["capacites"])==6
    assert all(l["logements"] is None and "haut" not in l["enveloppe"]
               for l in p["secteurs_avap"]["capacites"])


def test_secteur_continu_retrait_sur_le_fond_et_pas_de_cumul():
    from labuse.implantation.enveloppe import retrait
    t,r,_,_ = exemple()
    t = replace(t,autres_types=["side","rear","side"],autres_cadastrales=[True]*3)
    g,mit = retrait(t,r,10,t.assiette,"S2",3)
    assert mit==(0,2)
    assert g.area==pytest.approx(50*35)
    assert g.distance(t.autres_edges[1])>=5
    g,mit = retrait(t,r,10,t.assiette,"S3",3)
    assert g.distance(t.voie_edges[0])>=5
