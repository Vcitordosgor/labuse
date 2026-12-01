"""ETUDE-REPRISE-5 — décisions du 01/12 : coefficient du module lu au même endroit que le Bilan (jamais écrit deux
fois) ; jauge rapide et calcul : même fonction de stationnement ; varangue dans l'emprise au sol. Rouges d'abord."""
from __future__ import annotations

from pathlib import Path

import pytest
import yaml

RACINE = Path(__file__).resolve().parents[1]


def test_coef_non_ecrit_dans_les_conventions():
    raw = yaml.safe_load((RACINE / "config" / "implantation_conventions.yaml").read_text(encoding="utf-8"))
    assert not isinstance(raw["batiment"]["coef_plancher_habitable"], (int, float))   # aucun chiffre recopié


def test_coef_lu_par_la_fonction_du_bilan(monkeypatch):
    from labuse.faisabilite.engine import Hypotheses
    from labuse.implantation.conventions import charger
    assert charger(insee="97409").coef_plancher_habitable == pytest.approx(
        1.0 / Hypotheses.charger("97409").coef_plancher_habitable, abs=1e-12)
    # le Bilan change → l'Étude suit, sans autre écriture
    orig = Hypotheses.charger.__func__

    def faux(cls, commune=None):
        h = orig(cls, commune); h.coef_plancher_habitable = 1.20; return h
    monkeypatch.setattr(Hypotheses, "charger", classmethod(faux))
    assert charger(insee="97409").coef_plancher_habitable == pytest.approx(1 / 1.20)


def test_saint_paul_residences_sans_places_visiteurs():
    """Art. 12.2 (p. 30-31) : la ligne visiteurs (« Lotissements ou opérations de plus de 5 lots ou 5 logements »)
    appartient au bloc « Habitations » ; « Foyers et résidences » est une catégorie distincte, sans visiteurs."""
    from types import SimpleNamespace
    from labuse.implantation.regles import charger
    for zone in ("U1f", "U3c", "U2a"):
        b = charger("97415", zone).stationnement
        mods = [SimpleNamespace(pieces=1, surface_m2=23.0)] * 67
        ex = b.exiger(mods, destination="etudiant")
        assert ex.places_residents == 22 and ex.places_visiteurs == 0 and ex.places == 22, zone
        assert b.exiger([SimpleNamespace(pieces=2, surface_m2=56.0)] * 10, destination="collectif").places_visiteurs == 2


def test_jauge_et_calcul_meme_fonction_de_stationnement(monkeypatch):
    """La jauge chiffre les places par logement par la MÊME chaîne que le calcul : barème + plafond national
    attaché par `attacher_plafond_national`, puis `exiger` avec la destination du projet."""
    import labuse.implantation.moteur as M
    import labuse.implantation.service as SV
    appels = []
    orig = M.attacher_plafond_national

    def espion(*a, **k):
        appels.append(a[2] if len(a) > 2 else k.get("type_projet"))
        return orig(*a, **k)
    monkeypatch.setattr(M, "attacher_plafond_national", espion)
    import inspect
    src = inspect.getsource(SV.jauge_payload)
    assert "attacher_plafond_national" in src and ".exiger(" in src
    assert "attacher_plafond_national" in inspect.getsource(M.etudier_complet)


def test_bande_batie_de_la_jauge_sans_la_cour():
    """La jauge comptait la cour entre deux barres (6 m) comme bâtie, et une zone de moins de 32 m de large
    entière : une barre de 13 m dans 25 m de large n'en bâtit que 13."""
    from labuse.implantation.conventions import charger
    from labuse.implantation.service import bande_batie_m2
    conv = charger()
    D, g = conv.profondeur_m, conv.retrait_inter_barre_m
    assert bande_batie_m2(40.0, 25.0, 1000.0, conv) == pytest.approx(40 * D)          # une barre
    assert bande_batie_m2(40.0, 2 * D + g, 5000.0, conv) == pytest.approx(40 * 2 * D)  # deux barres, cour non bâtie
    assert bande_batie_m2(40.0, 60.0, 5000.0, conv) == pytest.approx(40 * 2 * D)
    assert bande_batie_m2(40.0, 9.0, 360.0, conv) == pytest.approx(360.0)              # plus étroit qu'une barre
    assert bande_batie_m2(40.0, 25.0, 300.0, conv) == pytest.approx(300.0)             # jamais plus que la zone


def test_varangue_comptee_dans_l_emprise_au_sol():
    """Vérification demandée le 01/12 : la varangue sort de la SDP, mais RESTE dans l'emprise au sol (elle est dans
    le volume dessiné). Emprise = modules (varangues comprises) + noyaux + coursives."""
    from types import SimpleNamespace
    from shapely.geometry import LineString, box
    from labuse.implantation.capacite import calculer
    from labuse.implantation.conventions import charger
    from labuse.implantation.geometrie import Frame, scene_depuis
    from labuse.implantation.moteur import _construire
    from labuse.implantation.regles import charger as charger_regles
    conv = charger()
    t = SimpleNamespace(assiette=box(0, 0, 60, 40), zone_implantation=box(4, 4, 56, 36), zone_morceaux=(),
                        voie_edges=[LineString([(0, 0), (60, 0)])], ppr_rouge=None)
    sc = scene_depuis(t, Frame(ox=0.0, oy=0.0, angle_deg=0.0))
    _construire("barre", sc, conv, niveaux=1, fraction=1.0, repartition=["T2", "T3"])
    cap = calculer(sc, conv, charger_regles("97414", "UC"))
    mods = sc.of("module")
    var = sum(conv.varangue_module_m2(o.type_logement) for o in mods)
    rdc = sum(o.geom_local.area for o in sc.objets if o.kind in ("module", "noyau", "coursive"))
    assert var > 0 and cap.emprise_sol_m2 == pytest.approx(rdc, abs=0.5)        # varangue DANS l'emprise
    assert cap.sdp_m2 == pytest.approx(rdc - var - sum(o.geom_local.area for o in sc.of("coursive")), abs=0.5)
