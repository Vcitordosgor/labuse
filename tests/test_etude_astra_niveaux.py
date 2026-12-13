from types import SimpleNamespace as NS
from xml.etree import ElementTree

import pytest
from shapely.geometry import box

from labuse.exports.etude_dxf import dxf
from labuse.implantation.niveaux import coupe, modele
from labuse.implantation.service import _feature


def coupe_test(trou=False):
    x, y = 330000, 7670000
    def cellule(n, a, b, d=0):
        return NS(kind="module", ref="B", niveau=n, geom_world=box(x+a, y-1+d, x+b, y+1+d),
                  geom_local=box(a, d-1, b, d+1), type_logement="T2", comble=False)
    sc = NS(scene=NS(objets=[cellule(0, 0, 6), cellule(1, 0, 4), cellule(1, 7, 9, 4)]),
            conventions=NS(hauteur_etage_m=3))
    ctx = NS(axe=dict(ox=x, oy=y, ux=1, uy=0, L=10),
             tn_section=[dict(d_m=0, alt_m=100), dict(d_m=5, alt_m=None if trou else 102), dict(d_m=10, alt_m=104)])
    return modele(sc, ctx, _feature)


def test_coupe_reelle_sans_projection_des_volumes_voisins():
    m = coupe_test()
    assert m["niveau_zero_estime_m"] == 101.2
    assert [(s["niveau"], s["a"]) for s in m["sections"]] == [(0, 6), (1, 4)]
    assert len([f for f in m["objets"] if f["properties"]["kind"] == "module"]) == 3
    ElementTree.fromstring(coupe(m))
    assert "profil altimétrique incomplet" in coupe(coupe_test(trou=True))


def test_dxf_fige_par_niveau():
    p = {"revision_id": "ER-" + "0"*32, "variantes": [
        {"ref": "votre_programme", "geojson": {"features": []}, "modele_niveaux": coupe_test()}]}
    data = dxf(p, "votre_programme")
    assert b"N01_MODULE_T2" in data and b"N00_MODULE_T2" in data
    assert b"330000.0000" in data and b"7670001.0000" in data
    assert data.count(b"POLYLINE") == 4 and data.endswith(b"EOF\r\n")
    with pytest.raises(ValueError):
        dxf(p, "optimisation")


def test_le_controle_aval_utilise_le_calage_de_la_coupe_sans_inventer_de_gradins():
    from labuse.implantation.plateformes import controler_calage
    scene = NS(plateformes={"B": {"min_m": 100, "max_m": 108, "rdc_m": 104}},
               objets=[NS(ref="B", kind="module", niveau=2, comble=False)],
               of=lambda _: [NS(ref="B")])
    sc = NS(scene=scene, regles=NS(hauteur_egout=NS(validee=True, valeur=9, citation=None)),
            conventions=NS(hauteur_etage_m=3), statut="exploitable en pré-faisabilité",
            controles=[NS(nom="Hauteur sur terrain en pente")])
    controler_calage(sc)
    assert sc.statut == "à compléter" and len(sc.controles) == 1
    assert "13,00 m" in sc.controles[0].mesure and "Aucun gradin dessiné" in sc.controles[0].mesure
    assert sc.controles[0].resultat == "Échoué"
    sc.scene.plateformes = {}
    controler_calage(sc)
    assert "incomplet" in sc.controles[0].mesure and len(sc.controles) == 1


def test_coupe_dans_la_cour_releve_un_nouvel_axe_sans_modifier_les_autres_variantes(monkeypatch):
    from labuse.implantation import contexte
    from labuse.implantation.niveaux import _axe

    ancien = contexte.Contexte(axe=dict(ox=0, oy=5, ux=1, uy=0, L=20),
                               tn_section=[dict(d_m=0, alt_m=999)])
    rdc = [box(2, 1, 6, 3), box(12, 7, 18, 9)]
    scn = NS(scene=NS(objets=[NS(kind="module", niveau=0, geom_world=g) for g in rdc]),
             terrain=NS(assiette=box(0, 0, 20, 10)))
    mesures = []

    def terrain(session, axe, *, avec_ign):
        mesures.append(axe)
        return []  # lacune sur le nouvel axe, aucune reprise de la cote 999

    monkeypatch.setattr(contexte, "_tn_section", terrain)
    nouveau = contexte.coupe_sur_bati(None, ancien, scn)
    assert all(_axe(nouveau).intersection(g).length > 1 for g in rdc)
    assert mesures == [nouveau.axe] and nouveau.tn_section == []
    assert ancien.axe["oy"] == 5 and ancien.tn_section[0]["alt_m"] == 999
    assert contexte.coupe_sur_bati(None, nouveau, scn) is nouveau
    assert len(mesures) == 1


def test_dxf_des_gradins_repart_du_dessin_etage_sans_reprendre_le_sous_sol():
    m = coupe_test()
    g = {"modele": m, "plateformes": {"B": {"rdc_m": 107.25}}}
    fosse = {**m["objets"][0], "properties": {"kind": "sous_sol_emprise"}}
    p = {"revision_id": "ER-" + "0"*32, "variantes": [
        {"ref": "votre_programme", "gradins": g, "geojson": {"features": [fosse]}}]}
    donnees = dxf(p, "votre_programme", gradins=True)
    assert b"Z10725CM_MODULE_T2" in donnees and b"Z11025CM_MODULE_T2" in donnees
    assert b"30\r\n107.25\r\n" in donnees and b"SOUS_SOL" not in donnees
    for entite in donnees.decode("ascii").split("0\r\nVERTEX\r\n")[1:]:
        lignes = entite.splitlines()
        if lignes[1].startswith("Z"):
            z = int(lignes[1].split("CM_")[0][1:]) / 100
            assert lignes[6:10] == ["30", str(z), "70", "32"]
    g["plateformes"].clear()
    with pytest.raises(ValueError, match="Altitude"):
        dxf(p, "votre_programme", gradins=True)
