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
