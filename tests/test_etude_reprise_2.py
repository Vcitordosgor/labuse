"""ETUDE-REPRISE-1, étape 2 — construire en limite séparative quand le PLU l'autorise, et prospect L ≥ H chiffré.

Rouges d'abord. Sans base : géométries synthétiques et calibrations versionnées (lecture Étude).
Règle de fond : une implantation en limite (qui AUGMENTE la capacité) n'est appliquée que si l'article est
cité mot pour mot avec sa page ET que chacune de ses conditions est modélisée (sinon : fermée).
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from shapely.geometry import LineString, Polygon, box


# ---------------------------------------------------------------- règles lues (calibration Étude)
def test_saint_denis_ui7_implantation_en_limite_citee():
    from labuse.implantation.regles import charger
    il = charger("97411", "Ui").implantation_limite
    assert il and il["limites_max"] == 2 and il["longueur_max_m"] == 18.0
    assert il["article"] == "Article Ui.7" and il["page_pdf"] == 55
    assert "sur une longueur maximale de 18 mètres par limite" in il["citation"]


def test_saint_denis_ud_prospect_chiffre_et_hauteur_en_limite():
    from labuse.implantation.moteur import regles_manquantes_pour_chiffrer
    from labuse.implantation.regles import charger
    r = charger("97411", "Ud")
    assert r.prospect_chiffre["voie"]["ligne_m"] == 10.0
    assert r.prospect_chiffre["separatives"] == {**r.prospect_chiffre["separatives"], "fraction": 0.5, "min_m": 4.0}
    assert r.implantation_limite["hauteur_max_m"] == 18.0
    assert not r.hauteur_non_chiffrable
    assert regles_manquantes_pour_chiffrer(r) == []     # la hauteur est bornée par le prospect chiffré


def test_saint_andre_uc_une_seule_laterale_fond_interdit():
    from labuse.implantation.regles import charger
    il = charger("97409", "UC").implantation_limite
    assert il["limites_max"] == 1 and il["cotes"] == "laterales"
    assert "sur une seule limite séparative latérale" in il["citation"]


def test_sans_calibration_pas_d_implantation_en_limite():
    """Une zone dont l'article n'a pas été transcrit en entier n'ouvre JAMAIS la limite (rien d'inventé)."""
    from labuse.implantation.regles import charger
    assert charger("97415", "U3c").implantation_limite is None


# ---------------------------------------------------------------- géométrie
def _terrain_carre():
    """Assiette 30 × 40 m ; voie au sud ; latérales ouest/est ; fond au nord."""
    assiette = box(0, 0, 30, 40)
    voie = LineString([(0, 0), (30, 0)])
    ouest, est, fond = LineString([(0, 0), (0, 40)]), LineString([(30, 0), (30, 40)]), LineString([(0, 40), (30, 40)])
    return SimpleNamespace(assiette=assiette, voie_edges=[voie], autres_edges=[ouest, est, fond],
                           autres_types=["side", "side", "rear"], autres_cadastrales=[True, True, True],
                           ppr_rouge=None, prescriptions_geom=None, inset_m=0.0, mitoyennes=())


def test_zone_pour_reculs_et_mitoyennete():
    from labuse.implantation.terrain import zone_pour
    t = _terrain_carre()
    z = zone_pour(t, recul_voie_m=4.0, reculs_autres=[3.0, 3.0, 3.0])
    assert z.bounds == pytest.approx((3.0, 4.0, 27.0, 37.0))
    z2 = zone_pour(t, recul_voie_m=4.0, reculs_autres=[0.0, 3.0, 3.0])     # ouest mitoyenne
    assert z2.bounds == pytest.approx((0.0, 4.0, 27.0, 37.0))


def test_reculs_pour_hauteur_prospect():
    """Prospect : voie H ≤ d + 10 → recul voie ≥ H − 10 ; séparatives L ≥ max(4, H/2) hors limite mitoyenne."""
    from labuse.implantation.moteur import reculs_pour_hauteur
    regles = SimpleNamespace(recul_voie=SimpleNamespace(valeur=4.0), recul_separatives=SimpleNamespace(valeur=4.0),
                             prospect_chiffre={"voie": {"ligne_m": 10.0}, "separatives": {"fraction": 0.5, "min_m": 4.0}})
    t = _terrain_carre()
    rv, ra = reculs_pour_hauteur(t, regles, 16.0)
    assert rv == 6.0 and ra == [8.0, 8.0, 8.0]
    t.mitoyennes = (0,)
    rv, ra = reculs_pour_hauteur(t, regles, 16.0)
    assert ra == [0.0, 8.0, 8.0]
    rv, ra = reculs_pour_hauteur(t, regles, 9.0)
    assert rv == 4.0 and ra == [0.0, 4.5, 4.5]


def test_variantes_mitoyennes_respectent_le_nombre_et_les_cotes():
    from labuse.implantation.moteur import variantes_mitoyennes
    t = _terrain_carre()
    v1 = variantes_mitoyennes(t, {"limites_max": 1, "cotes": "laterales"})
    assert v1 and all(len(v) == 1 and t.autres_types[v[0]] == "side" for v in v1)
    v2 = variantes_mitoyennes(t, {"limites_max": 2, "cotes": "toutes"})
    assert any(len(v) == 2 for v in v2) and all(len(v) <= 2 for v in v2)


def test_controle_limite_longueur_et_entre_deux():
    """Bâtiment sur la limite ouest : contact ≤ longueur max → réussi ; au-delà → échoué ; bâtiment à 1 m
    d'une limite mitoyenne (ni en limite, ni en retrait) → échoué."""
    from labuse.implantation.controles import ECHOUE, REUSSI, controle_implantation_limite
    t = _terrain_carre()
    t.mitoyennes = (0,)
    il = {"limites_max": 1, "cotes": "laterales", "longueur_max_m": 18.0, "hauteur_max_m": None,
          "article": "Art. 7", "page_pdf": 1, "citation": "x"}
    ok = controle_implantation_limite([box(0, 10, 12, 25)], t, il, hauteur_m=12.0, recul_m=4.0)
    assert ok.resultat == REUSSI
    long = controle_implantation_limite([box(0, 5, 12, 30)], t, il, hauteur_m=12.0, recul_m=4.0)
    assert long.resultat == ECHOUE and "25" in long.mesure
    entre = controle_implantation_limite([box(1, 10, 12, 25)], t, il, hauteur_m=12.0, recul_m=4.0)
    assert entre.resultat == ECHOUE
    haut = controle_implantation_limite([box(0, 10, 12, 25)], t, {**il, "hauteur_max_m": 6.0},
                                        hauteur_m=12.0, recul_m=4.0)
    assert haut.resultat == ECHOUE


def test_controle_prospect_chiffre():
    from labuse.implantation.controles import ECHOUE, REUSSI, controle_prospect
    t = _terrain_carre()
    pc = {"voie": {"ligne_m": 10.0, "article": "Ud.10", "page_pdf": 44, "citation": "L ≥ H"},
          "separatives": {"fraction": 0.5, "min_m": 4.0, "article": "Ud.7", "page_pdf": 42, "citation": "4m ≤ L ≥ h/2"}}
    bat = [box(8, 8, 22, 20)]            # à 8 m de la voie, 8 m des latérales, 20 m du fond
    assert controle_prospect(bat, t, pc, hauteur_m=16.0).resultat == REUSSI      # 16 ≤ 8+10 ; 8 ≥ 8
    assert controle_prospect(bat, t, pc, hauteur_m=19.0).resultat == ECHOUE      # 19 > 18


def test_contact_ponctuel_n_est_pas_une_implantation_en_limite():
    """Un bâtiment qui touche la limite mitoyenne par un COIN (contact < 1 m) n'est ni en limite ni en retrait."""
    from labuse.implantation.controles import ECHOUE, controle_implantation_limite
    t = _terrain_carre()
    t.mitoyennes = (0,)
    il = {"limites_max": 1, "cotes": "laterales", "longueur_max_m": None, "hauteur_max_m": None,
          "article": "Art. 7", "page_pdf": 1, "citation": "x"}
    coin = Polygon([(0, 15), (5, 10), (10, 15), (5, 20)])     # losange : seule la pointe touche la limite ouest
    assert controle_implantation_limite([coin], t, il, hauteur_m=9.0, recul_m=3.0).resultat == ECHOUE


def test_variante_mitoyenne_sans_batiment_en_limite_est_ecartee():
    """Une variante « en limite » ne compte que si un bâtiment touche la limite (sinon le gain viendrait de la
    bande de recul utilisée à autre chose : ce ne serait pas une implantation en limite)."""
    from labuse.implantation.moteur import batiment_en_limite
    t = _terrain_carre()
    t.mitoyennes = (0,)
    assert batiment_en_limite([box(0, 10, 12, 25)], t)
    assert not batiment_en_limite([box(4, 10, 12, 25)], t)
    assert not batiment_en_limite([box(0, 10, 12, 10.5)], t)       # contact < 1 m
