"""ETUDE-REPRISE-3, étape 7 — combles habitables sous le faîtage permis ; parking semi-enterré sur terrain en pente.
Chaque gain est cité (hauteurs à l'égout et au faîtage validées). Rouges d'abord, sans base."""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from shapely.geometry import LineString, box


def _r(v, ok=True):
    return SimpleNamespace(valeur=v, validee=ok, citation_complete=f"art. {v}")


def _regles(egout=7.0, faitage=11.0, prospect=None):
    return SimpleNamespace(hauteur_egout=_r(egout, egout is not None), hauteur_faitage=_r(faitage, faitage is not None),
                           prospect_chiffre=prospect)


def test_ratio_combles_sous_le_faitage_permis():
    from labuse.implantation.controles import ratio_combles
    from labuse.implantation.conventions import avec_surcharges, charger
    conv = charger()
    r, hc = ratio_combles(conv, _regles(7.0, 11.0), 2)      # égout projet 5,6 m → toiture 5,4 m
    assert hc == pytest.approx(5.4) and r == pytest.approx(1 - 1.8 / 5.1, abs=1e-3)
    assert ratio_combles(avec_surcharges(conv, toiture="terrasse"), _regles(7.0, 11.0), 2)[0] == 0
    assert ratio_combles(conv, _regles(7.0, None), 2)[0] == 0           # faîtage non réglementé : pas de combles
    assert ratio_combles(conv, _regles(9.0, 10.0), 3)[0] == 0           # 10 − 8,4 = 1,6 m : trop bas
    assert ratio_combles(conv, _regles(18.0, 20.0, prospect={"voie": {}}), 3)[0] == 0


def _scene():
    from labuse.implantation.geometrie import Frame, scene_depuis
    t = SimpleNamespace(assiette=box(0, 0, 60, 40), zone_implantation=box(4, 4, 56, 36), zone_morceaux=(),
                        voie_edges=[LineString([(0, 0), (60, 0)])], ppr_rouge=None)
    return scene_depuis(t, Frame(ox=0.0, oy=0.0, angle_deg=0.0))


def test_combles_ajoutent_des_logements_sans_ajouter_de_niveau_droit():
    from labuse.implantation.capacite import calculer
    from labuse.implantation.conventions import charger
    from labuse.implantation.geometrie import poser_combles
    from labuse.implantation.moteur import _construire
    conv = charger()
    sc = _scene()
    n = _construire("barre", sc, conv, niveaux=2, fraction=1.0)
    k = poser_combles(sc, conv, niveau=2, ratio=0.647)
    assert k == int(n * 0.647)
    combles = [o for o in sc.of("module") if o.comble]
    assert len(combles) == k and all(o.niveau == 2 for o in combles)
    from labuse.implantation.regles import charger as charger_regles
    cap = calculer(sc, conv, charger_regles("97414", "UC"))
    assert cap.niveaux == 2 and cap.logements == 2 * n + k


def test_semi_enterre_rampe_raccourcie_par_le_relief():
    from labuse.implantation.conventions import charger
    from labuse.implantation.geometrie import poser_sous_sol
    from labuse.implantation.moteur import _construire
    conv = charger()
    res = {}
    for relief in (0.0, 1.5, 3.5):
        sc = _scene()
        _construire("barre", sc, conv, niveaux=2, fraction=0.6)
        sc.relief_sous_bati_m = relief
        poser_sous_sol(sc, conv, cible=10)
        res[relief] = sc.sous_sol
    assert res[0.0]["rampe_longueur_m"] > res[1.5]["rampe_longueur_m"] > 0
    assert res[3.5]["rampe_longueur_m"] == 0 and res[3.5]["rampe_m2"] == 0


def test_les_combles_ont_leur_propre_budget():
    """Les rejeux « avec combles » s'AJOUTENT aux compositions ; ils ne leur prennent jamais de budget (sinon une
    composition gagnante disparaît : régression mesurée au banc)."""
    import inspect
    from labuse.implantation import moteur
    src = inspect.getsource(moteur._rechercher)
    assert "[:_BUDGET_COMPOSITIONS] + _comb" in src


def test_combles_figurent_dans_la_repartition_par_niveau():
    from labuse.implantation.capacite import calculer
    from labuse.implantation.conventions import charger
    from labuse.implantation.geometrie import poser_combles
    from labuse.implantation.moteur import _construire
    from labuse.implantation.regles import charger as charger_regles
    conv = charger()
    sc = _scene()
    _construire("barre", sc, conv, niveaux=2, fraction=1.0)
    poser_combles(sc, conv, niveau=2, ratio=0.647)
    cap = calculer(sc, conv, charger_regles("97414", "UC"))
    total = sum(v for d in cap.distribution_niveaux for v in d["par_type"].values())
    assert total == cap.logements and cap.distribution_niveaux[-1].get("combles")


def test_semi_enterre_seulement_si_la_voie_est_en_aval():
    """Sans donnée sur le côté de la voie (profil LiDAR = amplitudes), la rampe n'est pas raccourcie."""
    import inspect
    from labuse.implantation import moteur
    assert '_pente.get("voie_en_aval") is True' in inspect.getsource(moteur._evaluer)
