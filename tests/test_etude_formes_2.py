"""ETUDE-FORMES-2 — formes des architectes, sans règle nouvelle.

Point 1 — combles sur les COMPOSITIONS (L, U, plots…). Le moteur rejouait les combles habitables seulement sur les
meilleurs candidats de la grille d'origine (barres), jamais sur les compositions. Mesuré sur BV 220 (Saint-Paul,
U1f) : la meilleure implantation est un U (51 logements, R+2) et aucun niveau de combles n'était essayé, alors que la
règle déjà lue par le moteur les permet : hé 9 m / hf 13 m (art. 10.2, p. 24 du règlement), toiture à versants de
25 à 100 % avec lucarnes et outeaux autorisés (art. 11.5, p. 27). Rouge d'abord. Aucun chiffre d'architecte."""
from __future__ import annotations

import os

import pytest

BV220_MAX = {"idus": ["97415000BV0220"], "type_projet": "etudiante", "stationnement": "sous_sol",
             "niveaux_sous_sol": 1,
             "programme": {"mode": "maximum", "parts": {"T1": 100, "T2": 0, "T3": 0, "T4": 0},
                           "fixes": {"T1": 0, "T2": 0, "T3": 0, "T4": 0}}}


def _session():
    url = os.environ.get("LABUSE_APP_DATABASE_URL") or os.environ.get("LABUSE_DATABASE_URL")
    if not url:
        pytest.skip("base applicative absente")
    from sqlalchemy.orm import sessionmaker
    from labuse.db import make_engine
    return sessionmaker(bind=make_engine(url=url), future=True)()


def test_les_compositions_sont_rejouees_avec_combles():
    """Les meilleures compositions faisables sont rejouées avec combles, à budget propre (ajouté après le reste)."""
    import inspect
    from labuse.implantation import moteur
    src = inspect.getsource(moteur._rechercher)
    assert "_comb_compo" in src
    assert "[:_BUDGET_COMPOSITIONS] + _comb" in src        # le budget des compositions reste intact


@pytest.mark.reel
def test_bv220_combles_sur_la_composition_citees():
    from labuse.implantation.service import etudier_payload
    s = _session()
    try:
        p = etudier_payload(s, dict(BV220_MAX))
    finally:
        s.rollback(); s.close()
    sc = p["scenarios"][0]
    assert sc["forme"].endswith("_et_combles"), sc["forme"]
    assert sc["resume"]["logements"] > 51
    assert any(d.get("combles") for d in sc["distribution_niveaux"])
    ctrl = next(c for c in sc["controles"] if c["nom"] == "Combles habitables")
    assert "10.2" in ctrl["citation"] and "24" in ctrl["citation"]
    st = sc["stationnement"]
    assert st["places"] >= st["places_imposees"]        # le stationnement exigé est dessiné


# ---------------------------------------------------------------------------------------------------------------
# Point 2 — profondeurs essayées (plage relevée sur les plans : 9,6 à 14 m, Estimé). Chaque scénario porte SA
# profondeur ; une profondeur saisie par le client coupe l'essai ; sur Saint-André, un logement de plus n'est
# retenu que si le stationnement exigé ET ses allées sont dessinés sur le terrain.

SAINT_ANDRE_MAX = {"idus": ["97409000AX0255", "97409000AX0256"], "type_projet": "social", "stationnement": "aerien",
                   "programme": {"mode": "maximum", "parts": {"T1": 0, "T2": 35, "T3": 46, "T4": 19},
                                 "fixes": {"T1": 0, "T2": 0, "T3": 0, "T4": 0}}}


def test_conventions_essaient_plusieurs_profondeurs():
    from labuse.implantation.conventions import charger
    conv = charger()
    assert conv.profondeur_m == 13.0
    assert len(conv.profondeurs_essai) >= 3
    assert min(conv.profondeurs_essai) >= 9.6 and max(conv.profondeurs_essai) <= 14.0


def test_profondeur_saisie_coupe_l_essai():
    from labuse.implantation.service import conventions_depuis_hypotheses
    conv = conventions_depuis_hypotheses({"profondeur_m": 12})
    assert conv.profondeur_m == 12 and conv.profondeurs_essai == ()
    assert conventions_depuis_hypotheses({}).profondeurs_essai


def test_scenario_porte_la_profondeur_de_sa_scene():
    from dataclasses import replace
    from types import SimpleNamespace
    from shapely.geometry import LineString, box
    from labuse.implantation.conventions import charger
    from labuse.implantation.geometrie import Frame, scene_depuis
    from labuse.implantation.moteur import _paquet_en_scenario
    conv = charger()
    t = SimpleNamespace(assiette=box(0, 0, 60, 40), zone_implantation=box(4, 4, 56, 36), zone_morceaux=(),
                        voie_edges=[LineString([(0, 0), (60, 0)])], ppr_rouge=None, note_limites=None)
    sc = scene_depuis(t, Frame(ox=0.0, oy=0.0, angle_deg=0.0))
    sc.conv_etude = replace(conv, profondeur_m=11.0, profondeurs_essai=())
    regles = SimpleNamespace(stationnement=None)
    s = _paquet_en_scenario(t, conv, regles, "plus_logements", [], (None, (sc, None, [], [], None, "ok"), "barre", 2, 1.0))
    assert s.conventions.profondeur_m == 11.0


@pytest.mark.reel
def test_saint_andre_stationnement_et_allees_dessines():
    from labuse.implantation.service import etudier_payload
    s = _session()
    try:
        p = etudier_payload(s, dict(SAINT_ANDRE_MAX))
    finally:
        s.rollback(); s.close()
    sc = p["scenarios"][0]
    st = sc["stationnement"]
    assert st["places"] >= st["places_imposees"] > 0
    geo = {c["nom"]: c["ok"] for c in sc["checks_geometriques"]}
    assert geo.get("places/allées/accès ⊆ assiette, hors bâti") is True
    assert all(geo.values()), geo
    assert p["hypotheses"]["profondeur_m"] in p["hypotheses"]["profondeurs_essayees_m"]
