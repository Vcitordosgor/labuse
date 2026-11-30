"""ETUDE-REPRISE-2, étape 3 — hauteurs réalistes : hauteur d'étage et type de toiture sont des HYPOTHÈSES
affichées et modifiables (au lieu de 3 m + 2,5 m figés).

Défauts justifiés par le banc d'architectes (relevés hors dépôt) : étage courant 2,80 m ; toiture en pente,
faîtage à 1,80 m au-dessus du dernier plafond ; toiture-terrasse : acrotère 0,50 m (égout = sommet).
Rouges d'abord. Sans base.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest


def _regle(valeur, validee=True):
    return SimpleNamespace(valeur=valeur, validee=validee)


def _regles(egout=None, faitage=None):
    he = _regle(egout, egout is not None)
    hf = _regle(faitage, faitage is not None)
    return SimpleNamespace(hauteur_egout=he, hauteur_faitage=hf, hauteur_plafond=he if he.validee else hf)


# ---------------------------------------------------------------- conventions
def test_defauts_etage_280_toiture_pente():
    from labuse.implantation.conventions import charger
    c = charger()
    assert c.hauteur_etage_m == pytest.approx(2.80)
    assert c.toiture == "pente"
    assert c.toiture_m == pytest.approx(1.80)
    assert c.acrotere_m == pytest.approx(0.50)


def test_hauteurs_egout_et_sommet_selon_la_toiture():
    from labuse.implantation.conventions import avec_surcharges, charger
    c = charger()
    assert c.hauteur_egout_m(4) == pytest.approx(11.2)      # 4 × 2,80, toiture au-dessus de l'égout
    assert c.hauteur_sommet_m(4) == pytest.approx(13.0)     # + 1,80 m de toiture
    t = avec_surcharges(c, toiture="terrasse")
    assert t.toiture == "terrasse" and t.toiture_m == pytest.approx(0.50)
    assert t.hauteur_egout_m(4) == pytest.approx(11.7)      # l'acrotère EST le haut de façade
    assert t.hauteur_sommet_m(4) == pytest.approx(11.7)


def test_surcharges_bornees_et_toiture_controlee():
    from labuse.implantation.conventions import avec_surcharges, charger
    assert avec_surcharges(charger(), hauteur_etage_m=3.1).hauteur_etage_m == pytest.approx(3.1)
    assert avec_surcharges(charger(), hauteur_etage_m=1.0).hauteur_etage_m == pytest.approx(2.5)
    assert avec_surcharges(charger(), hauteur_etage_m=9).hauteur_etage_m == pytest.approx(3.5)
    with pytest.raises(ValueError):
        avec_surcharges(charger(), toiture="dôme")
    # la source suit (transparence)
    s = avec_surcharges(charger(), hauteur_etage_m=3.0, toiture="terrasse").source["batiment"]
    assert s["hauteur_etage_m"] == 3.0 and s["toiture"] == "terrasse"


# ---------------------------------------------------------------- hauteur du projet selon la règle
def test_hauteur_projet_egout_et_faitage_selon_toiture():
    from labuse.implantation.controles import hauteur_projet_m
    from labuse.implantation.conventions import avec_surcharges, charger
    pente, terr = charger(), avec_surcharges(charger(), toiture="terrasse")
    h, base, _ = hauteur_projet_m(pente, _regles(egout=9), 3)
    assert (h, base) == (pytest.approx(8.4), "égout")
    h, base, _ = hauteur_projet_m(terr, _regles(egout=9), 3)
    assert (h, base) == (pytest.approx(8.9), "égout")
    h, base, _ = hauteur_projet_m(pente, _regles(faitage=11), 3)
    assert (h, base) == (pytest.approx(10.2), "faîtage")
    h, base, _ = hauteur_projet_m(terr, _regles(faitage=11), 3)
    assert (h, base) == (pytest.approx(8.9), "faîtage")


def test_niveaux_sous_plafond_coherents_avec_la_hauteur_projet():
    """Plus de `plafond // hauteur d'étage` : le nombre de niveaux est celui dont la hauteur PROJET (toiture
    comprise selon la règle) tient sous le plafond."""
    from labuse.implantation.controles import niveaux_sous_plafond
    from labuse.implantation.conventions import avec_surcharges, charger
    pente, terr = charger(), avec_surcharges(charger(), toiture="terrasse")
    assert niveaux_sous_plafond(pente, _regles(egout=9)) == 3
    assert niveaux_sous_plafond(terr, _regles(egout=9)) == 3
    assert niveaux_sous_plafond(pente, _regles(egout=8.6)) == 3       # 8,4 m
    assert niveaux_sous_plafond(terr, _regles(egout=8.6)) == 2        # 8,9 m > 8,6 m
    assert niveaux_sous_plafond(pente, _regles(faitage=11)) == 3      # 10,2 m ; R+3 = 13,0 m
    assert niveaux_sous_plafond(pente, _regles()) is None             # aucune hauteur validée


def test_sommet_du_prospect_suit_la_toiture():
    from labuse.implantation.controles import sommet_m
    from labuse.implantation.conventions import avec_surcharges, charger
    assert sommet_m(charger(), 5) == pytest.approx(15.8)
    assert sommet_m(avec_surcharges(charger(), toiture="terrasse"), 5) == pytest.approx(14.5)
    assert sommet_m(avec_surcharges(charger(), hauteur_etage_m=3.0), 5) == pytest.approx(16.8)


# ---------------------------------------------------------------- service : hypothèses lues et renvoyées
def test_service_lit_et_renvoie_les_hypotheses_de_hauteur():
    from labuse.implantation.service import conventions_depuis_hypotheses, hypotheses_hauteur_publiques
    conv = conventions_depuis_hypotheses({"hauteur_etage_m": 3.0, "toiture": "terrasse"})
    assert conv.hauteur_etage_m == 3.0 and conv.toiture == "terrasse"
    pub = hypotheses_hauteur_publiques(conv)
    assert pub["hauteur_etage_m"] == 3.0 and pub["toiture"] == "terrasse" and pub["toiture_m"] == 0.5
    assert "modifiable" in pub["hauteur_note"]
    d = hypotheses_hauteur_publiques(conventions_depuis_hypotheses({}))
    assert d["hauteur_etage_m"] == 2.8 and d["toiture"] == "pente" and d["toiture_m"] == 1.8
    assert "en pente" in d["toiture_libelle"] and "terrasse" in hypotheses_hauteur_publiques(conv)["toiture_libelle"]
    with pytest.raises(ValueError):
        conventions_depuis_hypotheses({"toiture": "plate"})


def test_study_id_depend_des_hypotheses_de_hauteur():
    from labuse.implantation.service import _study_id
    base = {"idus": ["97411000AA0001"], "type_projet": "collectif", "programme": None}
    a = _study_id({**base, "hypotheses": {"hauteur_etage_m": 2.8}})
    b = _study_id({**base, "hypotheses": {"hauteur_etage_m": 3.0}})
    c = _study_id({**base, "hypotheses": {"hauteur_etage_m": 2.8, "toiture": "terrasse"}})
    assert len({a, b, c}) == 3


# ---------------------------------------------------------------- PDF : les hypothèses sont dites
def test_pdf_affiche_hauteur_etage_et_toiture():
    from labuse.exports.etude_faisabilite import _p8_hypotheses
    payload = {"hypotheses": {"profondeur_m": 12, "coef_plancher_habitable": 0.8, "surfaces": {"T2": 56},
                              "place_m": [2.5, 5], "allee_largeur_m": 6, "hauteur_etage_m": 2.8,
                              "toiture": "pente", "toiture_m": 1.8,
                              "toiture_libelle": "en pente — faîtage à 1,80 m au-dessus du dernier plafond",
                              "hauteur_note": "hypothèse modifiable"},
               "entrees": {"stationnement": "aerien"}, "moteur": {"etiquette": "Estimé"}, "regles": {"zone": "Ui"}}
    import html as _h
    html = _h.unescape(_p8_hypotheses(payload, {"stationnement": {"mode": "aerien"}}, "EF-1"))
    assert "Hauteur d'étage courant" in html and "2,8 m" in html
    assert "Toiture" in html and "en pente" in html and "1,80 m" in html


def test_pdf_dit_que_balcons_et_debords_ne_sont_pas_modelises():
    """Décision du 30/11/2026 (lecture A) : le document le dit."""
    import html as _h
    from labuse.exports.etude_faisabilite import _p8_hypotheses
    payload = {"hypotheses": {"surfaces": {}, "place_m": [], "hauteur_etage_m": 2.8},
               "entrees": {}, "moteur": {"etiquette": "Estimé"}, "regles": {"zone": "Ui"}}
    html = _h.unescape(_p8_hypotheses(payload, {"stationnement": {"mode": "aerien"}}, "EF-1"))
    assert "Balcons, varangues, débords de toiture" in html and "non modélisés" in html
