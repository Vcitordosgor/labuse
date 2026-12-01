"""ETUDE-REPRISE-4, étape 10 — programme réel : surfaces par type (déjà modifiables), studios et deux tailles d'un
même type, logements libres et sociaux dans la même étude, commerce / local commun en rez-de-chaussée, T5 et
duplex. Rien n'est ajouté sans choix explicite du client. Sans base. Rouges d'abord."""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from shapely.geometry import LineString, box


def _prog(*lignes, rdc=None):
    p = {"mode": "saisi", "lignes": list(lignes)}
    if rdc:
        p["rdc"] = rdc
    return p


def test_deux_tailles_d_un_meme_type_et_un_studio():
    from labuse.implantation.service import _programme_vers_demande, specs_programme
    prog = _prog({"type": "T2", "nombre": 4, "surface_m2": 45}, {"type": "T2", "nombre": 2, "surface_m2": 60},
                 {"type": "Studio", "nombre": 3})
    demande, rep, _s = _programme_vers_demande(prog)
    specs = specs_programme(prog)
    assert set(demande) == {"T2 45 m²", "T2 60 m²", "Studio"} == set(specs)
    assert demande["T2 45 m²"] == 4 and specs["T2 60 m²"]["surface_m2"] == 60 and specs["T2 60 m²"]["pieces"] == 2
    assert specs["Studio"]["pieces"] == 1 and specs["Studio"]["surface_m2"] is None   # surface non saisie
    assert sorted(set(rep)) == sorted(demande)
    from labuse.implantation.conventions import charger
    from labuse.implantation.service import conventions_programme
    conv = conventions_programme(charger(), specs, prog)
    assert conv.modules["Studio"].surface_m2 == pytest.approx(20.0)       # catalogue (choix explicite du client)
    assert conv.modules["T2 45 m²"].surface_m2 == 45.0 and conv.modules["T2 60 m²"].pieces == 2


def test_rien_n_est_ajoute_sans_choix():
    """Programme T1-T4 ordinaire : mêmes clés qu'avant, aucun studio, aucun T5, aucun RDC."""
    from labuse.implantation.conventions import charger
    from labuse.implantation.service import _programme_vers_demande, conventions_programme, specs_programme
    prog = _prog({"type": "T2", "nombre": 6, "surface_m2": 56}, {"type": "T3", "nombre": 3, "surface_m2": 70})
    demande, _r, _s = _programme_vers_demande(prog)
    assert set(demande) == {"T2", "T3"}
    conv = conventions_programme(charger(), specs_programme(prog), prog)
    assert set(conv.modules) == {"T1", "T2", "T3", "T4"} and conv.rdc_activite is None


def test_t5_et_duplex():
    from labuse.implantation.conventions import charger
    from labuse.implantation.service import conventions_programme, specs_programme
    prog = _prog({"type": "T5", "nombre": 1, "duplex": True}, {"type": "T4", "nombre": 2, "surface_m2": 80})
    specs = specs_programme(prog)
    assert "T5 duplex" in specs and specs["T5 duplex"]["pieces"] == 5 and specs["T5 duplex"]["duplex"]
    conv = conventions_programme(charger(), specs, prog)
    m = conv.modules["T5 duplex"]
    assert m.surface_m2 == pytest.approx(95.0) and m.part == 0.5
    # un demi-module par niveau : empreinte = moitié de celle d'un T5 de plain-pied
    assert conv.empreinte_module_m2("T5 duplex") == pytest.approx(
        0.5 * ((95.0 - m.varangue_m2) / conv.coef_plancher_habitable + m.varangue_m2))
    with pytest.raises(ValueError):
        specs_programme(_prog({"type": "T2", "nombre": 1, "duplex": True}))   # duplex : T4 ou T5 seulement


def _scene():
    from labuse.implantation.geometrie import Frame, scene_depuis
    t = SimpleNamespace(assiette=box(0, 0, 70, 40), zone_implantation=box(4, 4, 66, 36), zone_morceaux=(),
                        voie_edges=[LineString([(0, 0), (70, 0)])], ppr_rouge=None)
    return scene_depuis(t, Frame(ox=0.0, oy=0.0, angle_deg=0.0))


def test_libres_et_sociaux_stationnement_par_destination():
    """Saint-Paul U1f : 2 places par logement libre, 1 par logement aidé (art. 12.2)."""
    from labuse.implantation.capacite import calculer
    from labuse.implantation.conventions import charger
    from labuse.implantation.moteur import _construire
    from labuse.implantation.regles import charger as charger_regles
    from labuse.implantation.service import conventions_programme, specs_programme
    prog = _prog({"type": "T2", "nombre": 4, "surface_m2": 56}, {"type": "T2", "nombre": 4, "surface_m2": 56,
                                                                 "social": True})
    specs = specs_programme(prog)
    assert set(specs) == {"T2", "T2 social"} and specs["T2 social"]["social"]
    conv = conventions_programme(charger(), specs, prog)
    sc = _scene()
    _construire("barre", sc, conv, niveaux=1, fraction=1.0, repartition=["T2", "T2 social"])
    cap = calculer(sc, conv, charger_regles("97415", "U1f"))
    n_lib = cap.par_type.get("T2", 0); n_soc = cap.par_type.get("T2 social", 0)
    assert n_lib > 0 and n_soc > 0
    assert cap.places_imposees_residents == 2 * n_lib + n_soc
    assert cap.logements_sociaux == n_soc


def test_commerce_en_rez_de_chaussee_prend_la_place_de_logements():
    from labuse.implantation.capacite import calculer
    from labuse.implantation.conventions import charger
    from labuse.implantation.geometrie import reserver_rdc
    from labuse.implantation.moteur import _construire
    from labuse.implantation.regles import charger as charger_regles
    from labuse.implantation.service import conventions_programme, specs_programme
    prog = _prog({"type": "T2", "nombre": 10, "surface_m2": 56}, rdc={"usage": "commerce", "surface_m2": 150})
    conv = conventions_programme(charger(), specs_programme(prog), prog)
    assert conv.rdc_activite == {"usage": "commerce", "surface_m2": 150.0}
    sc = _scene()
    _construire("barre", sc, conv, niveaux=2, fraction=1.0)
    n0 = len(sc.of("module"))
    m2 = reserver_rdc(sc, conv)
    assert m2 >= 150.0
    rdc = sc.of("rdc_activite")
    assert rdc and all(o.niveau == 0 for o in rdc)
    cap = calculer(sc, conv, charger_regles("97414", "UC"))
    assert cap.logements == n0 - len(rdc) and cap.rdc_activite_m2 == pytest.approx(m2, abs=0.5)


def test_duplex_compte_un_logement_pour_deux_demi_modules():
    from labuse.implantation.capacite import calculer
    from labuse.implantation.conventions import charger
    from labuse.implantation.moteur import _construire
    from labuse.implantation.regles import charger as charger_regles
    from labuse.implantation.service import conventions_programme, specs_programme
    prog = _prog({"type": "T5", "nombre": 4, "duplex": True})
    conv = conventions_programme(charger(), specs_programme(prog), prog)
    sc = _scene()
    _construire("barre", sc, conv, niveaux=2, fraction=1.0, repartition=["T5 duplex"])
    demi = len(sc.of("module"))
    cap = calculer(sc, conv, charger_regles("97414", "UC"))
    assert cap.logements == demi // 2 and cap.par_type["T5 duplex"] == demi // 2
    assert cap.shab_estimee_m2 == pytest.approx(95.0 * (demi // 2) + 95.0 * 0.5 * (demi % 2), abs=1.0)
