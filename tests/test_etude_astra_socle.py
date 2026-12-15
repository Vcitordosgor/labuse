"""Contrôles du parking au rez-de-chaussée. Terrains synthétiques, sans accès à la base."""
from types import SimpleNamespace
from dataclasses import replace

from shapely.geometry import box, LineString
from shapely.ops import unary_union

from labuse.implantation import socle, geometrie
from labuse.implantation.conventions import charger
from labuse.implantation.terrain import Terrain


def unite():
    sol = box(0, 0, 30, 42)
    zone = box(4, 4, 26, 37)
    return Terrain("97411", "Saint-Denis", [], sol, sol.area, sol.area, zone, zone.area,
                   [LineString([(0, 0), (15, 0), (30, 0)])],
                   [LineString([(0, 0), (0, 42)]), LineString([(0, 42), (30, 42)]),
                    LineString([(30, 42), (30, 0)])], True, None, constructible=sol)


def dalle():
    terrain = unite()
    cv = replace(charger(), profondeur_m=15.)
    desc = next(socle.bandes(terrain, cv, ["T2"]))
    sc = socle.etages(desc, cv, 4)
    sc.parking_rdc = True
    sc.terrain_etude = terrain
    socle.garer(sc, 12)
    geometrie.poser_espaces_libres(sc)
    sc.finaliser_monde()
    return sc,cv


def test_une_allee_depuis_la_rue_et_trois_niveaux_habites():
    sc,cv = dalle()
    assert {o.niveau for o in sc.of("module")} == {1, 2, 3}
    assert len(sc.of("place")) == 12
    rue = unary_union(sc.terrain_etude.voie_edges)
    entree = sc.of("acces")[0].geom_world
    assert rue.intersection(entree.buffer(1e-6)).length >= 5
    allee = sc.of("allee")[0].geom_world
    assert entree.distance(allee) < 1e-6
    assert all(o.geom_world.intersection(allee.buffer(1e-6)).length >= cv.place_largeur_m
               for o in sc.of("place"))
    noyau = unary_union([o.geom_world for o in sc.obstacles_sol()])
    assert noyau.intersection(allee.union(entree)).area < 1e-6
    bati = sc.of("batiment_emprise")[0].geom_world
    terre = unary_union([o.geom_world for o in sc.of("espace_libre")])
    assert terre.intersection(bati.union(entree).union(allee)).area < 1e-6


def test_interdiction_sur_toute_la_bouche_et_voie_trop_etroite():
    t = unite()
    t.ppr_rouge = box(0, 0, 30, 1)
    assert not list(socle.bandes(t, charger(), ["T2"]))
    t.voie_edges = [LineString([(0, 0), (4.9, 0)])]
    assert not list(socle.reperes(t, 5))


class Profil:
    def sous_emprise(self, geom):
        return [100.+geom.bounds[1]*.03,100.+geom.bounds[3]*.03]


def calage(sc, cv, cote, profil):
    def examiner(*args, **kwargs):
        return ({"B":{"rdc_m":cote}}, []) if cote else (None, [])
    return socle.caler_acces(sc, cv, SimpleNamespace(insee="97411"),
                             SimpleNamespace(fond=profil), {}, examiner)


def test_pente_raccordee_sans_niveau_gratuit_et_refus_si_plafond():
    sc,cv = dalle()
    _,_,info = calage(sc, cv, 100.25, Profil())
    assert info["semi_enterre"]
    assert info["contact_m"] == 5
    assert 0 < info["pente_pct"] <= cv.rampe_pente_max_pct
    assert calage(sc, cv, 102.95, Profil())[2]["pente_pct"] == 17.9
    assert calage(sc, cv, 102.98, Profil()) is None
    assert calage(sc, cv, None, Profil()) is None
    assert calage(sc, cv, 100.25, None) is None
    sc.terrain_etude.ppr_zones = [{"interdit_ss": sc.terrain_etude.assiette}]
    assert calage(sc, cv, 100.25, Profil()) is None


def test_une_lacune_sur_le_trajet_invalide_le_socle():
    sc,cv = dalle()
    class Lacune(Profil):
        def sous_emprise(self, geom):
            if geom.geom_type == "Polygon" and geom.bounds[1] < 1:
                return []
            return super().sous_emprise(geom)
    assert calage(sc, cv, 100.25, Lacune()) is None


def test_socle_semi_enterre_et_ppr_bleu():
    sc,cv = dalle()
    t = sc.terrain_etude
    t.ppr_bleue = t.assiette
    assert calage(sc, cv, 100.25, Profil()) is None
    t.ppr_zones = [{"geom":t.assiette,"lecture_bleue":{"sous_sol":"Sous-sol sous conditions","article":"Article témoin"}}]
    info = calage(sc, cv, 100.25, Profil())[2]
    assert "Sous-sol sous conditions" in info["texte"] and "Article témoin" in info["texte"]
