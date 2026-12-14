"""Contrôle du terrain au droit des façades et du classement en capacité maximale."""
from types import SimpleNamespace as NS

import numpy as np
import pytest
from affine import Affine
from shapely.geometry import box

from labuse.implantation.capacite_terrain import choisir, bornes
from labuse.implantation.hauteurs_terrain import relever, verifier
from labuse.implantation.plateformes import controler_calage
from labuse.implantation.relief_terrain import TerrainRaster


def cas(pente=4, zone="Um"):
    valeurs = np.full((16, 16), 104.)
    valeurs[5, 7] -= pente  # un creux entre deux sommets de la façade
    fond = TerrainRaster(valeurs, Affine(1, 0, 0, 0, -1, 16), (0, 0, 16, 16), "essai", 1, "essai")
    def plafond(h):
        return NS(validee=True, valeur=h, article="10", citation="essai", page_pdf=1)
    regles = NS(insee="97411", zone=zone, hauteur_egout=plafond(9), hauteur_faitage=plafond(11),
                prospect_chiffre=None)
    conv = NS(hauteur_etage_m=3, toiture="pente", hauteur_egout_m=lambda n: 3*n,
              hauteur_sommet_m=lambda n: 3*n+2)
    def scene(n):
        mur = NS(ref="B", geom_world=box(3.2, 4.2, 12.2, 10.2))
        return NS(of=lambda _: [mur], objets=[NS(ref="B", niveau=n-1, kind="module", comble=False)],
                  terrain_etude=NS(ppr_bleue=None), plateformes={"B": dict(min_m=104-pente, max_m=104, rdc_m=104)})
    return fond, regles, conv, scene


@pytest.mark.parametrize("pente,etat", [(0, "Réussi"), (0.01, "Échoué"), (4, "Échoué")])
def test_creux_de_facade_remplace_le_feu_vert_horizontal(pente, etat):
    fond, regles, conv, scene = cas(pente)
    sc = NS(scene=scene(3), regles=regles, conventions=conv, statut="à compléter",
            controles=[NS(nom="Hauteur", resultat="Réussi"), NS(nom="Hauteur sur terrain en pente")])
    controler_calage(sc, fond)
    assert len(sc.controles) == 1
    assert sc.controles[0].resultat == etat
    if pente:
        assert "Non conforme" in sc.controles[0].mesure


def test_sommet_excede_meme_si_egout_passe():
    fond, regles, conv, scene = cas(0)
    regles.hauteur_faitage.valeur = 10
    sc = NS(scene=scene(3), regles=regles, conventions=conv, statut="à compléter", controles=[])
    controler_calage(sc, fond)
    assert sc.controles[0].resultat == "Échoué"
    assert "sommet" in sc.controles[0].mesure


def test_deblai_ne_donne_pas_un_etage_gratuit():
    z = {"min_m": 100}
    limites = [("égout", 10, 9, NS())]
    for mode, hauteur in [("deblai", 10), ("initial", 8)]:
        h, = verifier(dict(mode=mode, facade_min_m=100), z, 98, limites)
        assert h["hauteur_aval_m"] == hauteur


@pytest.mark.parametrize("zone", ["Um", "inconnue"])
def test_classement_exclut_le_plan_qui_depasse_et_la_definition_inconnue(zone):
    fond, regles, conv, scene = cas(zone=zone)
    candidats = [(None, (scene(n), NS(logements=n*4), [], {}, True, ""), "", n) for n in (3, 2)]
    plans, bilan = choisir(candidats, NS(fond=fond), regles, conv)
    if zone == "inconnue":
        assert not plans and bilan["capacite_terrain"] is None
        return
    assert bilan["maximum_reglementaire"] == 12
    assert len(plans) == 1 and bilan["capacite_terrain"] == 8
    assert not bilan["initial"][0]["a_plat"][0]["conforme"]
    assert all(h["conforme"] for h in bilan["retenu"][0]["hauteurs"])


def test_pas_de_feu_vert_si_maille_manquante():
    fond, regles, conv, scene = cas()
    fond.valeurs[5, 7] = np.nan
    assert not relever(scene(3), fond, regles)


def test_corps_jointifs_meme_cote_malgre_niveaux_differents():
    fond, regles, conv, scene = cas(1)
    s = scene(3)
    murs = s.of(None) + [NS(ref="C", geom_world=box(12.2, 4.2, 13.2, 10.2))]
    s.of = lambda _: murs
    s.objets.append(NS(ref="C", niveau=0, kind="module", comble=False))
    candidats = [(None, (s, NS(logements=10), [], {}, True, ""), "", 3)]
    plans, bilan = choisir(candidats, NS(fond=fond), regles, conv)
    assert plans and {c["rdc_m"] for c in bilan["retenu"]} == {103.}
    assert {c["ref"] for c in bilan["retenu"]} == {"B", "C"}


def test_plafond_manquant_ne_valide_pas_la_hauteur():
    fond, regles, conv, scene = cas(0)
    regles.hauteur_faitage.validee = False
    candidats = [(None, (scene(3), NS(logements=10), [], {}, True, ""), "", 3)]
    plans, bilan = choisir(candidats, NS(fond=fond), regles, conv)
    assert not plans and bilan["capacite_terrain"] is None


def test_prospect_mesure_sur_la_limite_y_compris_un_creux_intermediaire():
    from shapely.geometry import LineString
    from labuse.implantation.hauteurs_terrain import plafond_limite
    fond, *_ = cas()
    bati = box(3.2, 1, 12.2, 5.2)
    bord = LineString([(2, 10.2), (14, 10.2)])
    resultat = plafond_limite(bati, bord, fond, {})
    assert resultat["limite_altim_m"] == 100
    assert resultat["plafond_altim_m"] == 110
    fond.valeurs[5, 7] = np.nan
    assert plafond_limite(bati, bord, fond, {}) is None


def test_mesure_du_toit_au_droit_de_la_cellule_et_non_du_faitage_projete():
    from labuse.implantation.hauteurs_terrain import toit_projet, plafonds
    fond, regles, conv, scene = cas()
    conv.toiture_pente_m = 2.
    s = scene(3)
    face = relever(s, fond, regles, conv)["B"]
    limites = toit_projet(s, "B", face, plafonds(regles, conv, 3), conv, regles, 3)
    egout, sommet = verifier(face, s.plateformes["B"], 104, limites)
    assert egout["hauteur_aval_m"] == 13
    # Au fond du creux, seul le pied du versant est à la verticale.
    assert 13 < sommet["hauteur_aval_m"] < 14
    assert face["faitage_m"] == 11


def test_remblai_apparent_et_plancher_sous_terrain_deux_seuils_distincts():
    assert bornes(100, 105.99, 103, 4, 2.99, remblai=3) == 103
    assert bornes(100, 106, 103, 4, 2.99, remblai=3) is None


def test_espacement_entre_facades_apres_calage():
    from labuse.implantation.capacite_terrain import espacement
    a = NS(ref="A", geom_world=box(0,0,10,10))
    b = NS(ref="B", geom_world=box(15,0,25,10))
    scene = NS(of=lambda _: [a,b])
    regles = NS(insee="97411", zone="Um")
    details = [dict(ref="A", hauteur_facade_m=6), dict(ref="B", hauteur_facade_m=4)]
    assert espacement(scene, details, regles)
    details[1]["hauteur_facade_m"] = 4.01
    assert not espacement(scene, details, regles)


def test_deblai_reparti_sans_depasser_le_plafond():
    from labuse.implantation.capacite_terrain import abaisser
    a = NS(ref="A", geom_world=box(0, 0, 10, 10))
    b = NS(ref="B", geom_world=box(16, 0, 26, 10))
    scene = NS(of=lambda _: [a, b])
    details = [dict(ref=ref, hauteur_facade_m=7, limite_m=2.99, deblai_m=z, rdc_m=100)
               for ref, z in (("A", 2), ("B", 1))]
    assert abaisser(scene, details) == {"A": 99.5, "B": 98.5}
    details[1]["deblai_m"] = 2
    assert abaisser(scene, details) == {}
    b.geom_world = box(13.99, 0, 23.99, 10)
    for c in details:
        c.update(hauteur_facade_m=3, deblai_m=0)
    assert abaisser(scene, details) == {}


def test_jeu_entre_ailes_est_une_preference_et_non_une_obligation():
    from labuse.implantation.capacite_terrain import abaisser
    scene = NS(of=lambda _: [NS(ref="A", geom_world=box(0, 0, 10, 10)),
                             NS(ref="B", geom_world=box(16, 0, 26, 10))])
    mesures = [dict(ref=ref, hauteur_facade_m=7, limite_m=2.99, deblai_m=1., rdc_m=100)
               for ref in ("A", "B")]
    assert abaisser(scene, mesures, jeu=.10) == {"A": 98.9, "B": 98.9}
    for c in mesures:
        c["deblai_m"] = 1.99
    assert not abaisser(scene, mesures, jeu=.10)
    assert abaisser(scene, mesures) == {"A": 99., "B": 99.}
