"""Stationnement des hébergements. L151-35 distingue catégorie et proximité des transports."""
from __future__ import annotations

import os

import pytest

_SD = ["97411000DL0247", "97411000DL0248"]


@pytest.fixture(scope="module")
def session_reelle():
    from sqlalchemy import text
    from sqlalchemy.orm import sessionmaker

    from labuse.db import make_engine

    url = os.environ.get("LABUSE_APP_DATABASE_URL")
    if not url:
        pytest.skip("LABUSE_APP_DATABASE_URL absent")
    eng = make_engine(url=url)
    s = sessionmaker(bind=eng, future=True)()
    n = s.execute(text("SELECT count(*) FROM parcels WHERE idu = ANY(:i)"), {"i": _SD}).scalar()
    if n != len(_SD):
        s.close()
        pytest.skip("parcelles Saint-Denis absentes")
    yield s
    s.close()


@pytest.mark.reel
def test_senior_regle_generale_plus_plafond_a_confirmer(session_reelle):
    """Le plafond du 2° vaut aussi hors rayon. Aucun effectif d'hébergement n'est déduit des T2."""
    from labuse.implantation.service import stationnement_payload
    out = stationnement_payload(session_reelle, _SD, "senior")
    g = out["regimes"]["general"]
    # Le barème local et le plafond national conditionné au statut restent distincts.
    assert g["applique"] is True and g["validee"] is True
    assert g["ratio_par_logement"] is None and g["regle_courte"]
    assert g["article"] and g["millesime"]
    # plafond national L151-35 : SOUS CONDITION — éligibilité à confirmer, jamais la règle du PLU
    pf = out["regimes"]["plafond_national"]
    assert pf is not None
    assert pf["reference"] == "L151-35"
    assert pf["statut"] == "À confirmer" and pf["eligibilite_categorie"] == "À confirmer"
    assert pf["rayon_tcsp_m"] == 800
    assert pf["condition_tcsp_sous_500m"] is False and pf["distance_tcsp_m"] >= 800
    assert pf["applicable_si_eligible"] and pf["ratio_plafond"] == 0.5
    assert pf["ratio_conditionnel"] is None and not pf["reduction_sous_500m"]
    assert "L151-34, 2°" in pf["categorie"] and "R151-46" in pf["note"]
    assert "indépendamment de la desserte" in pf["note"]
    assert "plafond total non établi" in pf["note"]
    univ = stationnement_payload(session_reelle, _SD, "etudiante")["regimes"]["plafond_national"]
    assert "L151-34, 3°" in univ["categorie"] and univ["ratio_plafond"] == 0.5
    assert "R151-46" in univ["note"] and univ["applicable_si_eligible"]


@pytest.mark.reel
def test_collectif_pas_de_plafond_reduit(session_reelle):
    from labuse.implantation.service import stationnement_payload
    out = stationnement_payload(session_reelle, _SD, "collectif")
    assert out["regimes"]["plafond_national"] is None   # pas de catégorie L151-34


@pytest.mark.reel
def test_senior_capacite_reduite_sans_objet_hors_rayon(session_reelle):
    """La distance ne déclenche pas une seconde simulation pour les hébergements."""
    from labuse.implantation.service import etudier_payload
    p = etudier_payload(session_reelle, {
        "idus": _SD, "type_projet": "senior",
        "programme": {"mode": "saisi", "lignes": [{"type": "T2", "nombre": 10, "surface_m2": 56}]}})
    cr = p["capacite_reduite"]
    v = next(x for x in p["variantes"] if not x.get("absente"))
    assert any("R151-46" in c for c in v["stationnement"]["conditions"])
    assert cr is None or cr.get("statut") == "sans effet"
    assert p["verdict"] == "À compléter"       # PPR + prospect À confirmer → jamais « Exploitable »
