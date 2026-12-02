"""COUVERTURE-24 — décision Vic (01/12/2026) : plus de « un DPU s'applique très probablement en zones U/AU
(… plus de 80 % des communes) ». Hors périmètre publié : « non vérifié pour cette commune — à confirmer en
mairie », à l'infobulle de la fiche comme au Copilote. Le Port (périmètre d'après les annexes du PLU) : servi."""
from __future__ import annotations

import json
import os

import pytest

PHRASE = "non vérifié pour cette commune — à confirmer en mairie"
INTERDITS = ("probablement", "80 %", "80%")


def test_aucun_texte_de_deduction_dans_le_code_servi():
    from labuse.api import app
    textes = json.dumps(getattr(app, "_DPU_HORS_GPU", {}), ensure_ascii=False) + str(
        getattr(app, "_DPU_NON_PUBLIE_DEFAUT", ""))
    for mot in INTERDITS:
        assert mot not in textes, mot


@pytest.fixture(scope="module")
def eng():
    from sqlalchemy import create_engine
    url = os.environ.get("LABUSE_APP_DATABASE_URL")
    if not url:
        pytest.skip("LABUSE_APP_DATABASE_URL absent")
    return create_engine(url, connect_args={"options": "-c default_transaction_read_only=on"})


@pytest.mark.local
@pytest.mark.reel
@pytest.mark.parametrize("idu", ["97409000BI0229", "97416000DV0285"])   # Saint-André, Saint-Pierre
def test_fiche_et_copilote_sans_deduction(eng, idu):
    from sqlalchemy.orm import Session
    from labuse.api.app import parcel_fiche
    from labuse.api.fiche_ask import _ask_context
    with Session(eng) as s:
        dpu = (parcel_fiche(idu, db=s, request=None).get("dispositifs") or {}).get("dpu") or {}
        facts, _ = _ask_context(s, idu)
    if dpu.get("etat") == "servi":
        pytest.skip(f"{idu} : DPU publié")
    assert PHRASE in (dpu.get("detail") or ""), dpu
    copilote = json.dumps(facts["droits_de_preemption"].value, ensure_ascii=False)
    for mot in INTERDITS:
        assert mot not in (dpu.get("detail") or ""), (mot, dpu)
        assert mot not in copilote, (mot, copilote)


@pytest.mark.local
@pytest.mark.reel
def test_le_port_servi_avec_sa_base(eng):
    from sqlalchemy import text
    from sqlalchemy.orm import Session
    from labuse.api.app import parcel_fiche
    with Session(eng) as s:
        idu = s.execute(text(
            "SELECT p.idu FROM spatial_layers sl JOIN parcels p ON ST_Within(p.geom_2975, sl.geom_2975) "
            "WHERE sl.kind = 'dpu' AND sl.attrs->>'origine' = 'deliberation' AND sl.commune = 'Le Port' "
            "LIMIT 1")).scalar()
        if not idu:
            pytest.skip("DPU du Port non chargé")
        dpu = parcel_fiche(idu, db=s, request=None)["dispositifs"]["dpu"]
    assert dpu["etat"] == "servi" and dpu.get("base") == "d'après les annexes du PLU approuvé le 02/10/2018", dpu


# ── Saint-Benoît (décision Vic 01/12/2026) : la « délib. DEL 079 09 2022 » n'a pas été retrouvée avec son
# URL (dossier public « SUITE DEL/30 sept 22 » de saint-benoit.re : 075 en ligne, 079 → 404 ; GPU : seule la
# délib. 078-10-2015 visant le PLU de 2006). Citation retirée ; la commune passe à la phrase du registre.

SB_RETIRES = ("079", "2022", "06/02/2020", "EPF", "institué", "saint-benoit.re")


def test_saint_benoit_sans_citation_non_retrouvee():
    from labuse.api import app
    assert "Saint-Benoît" not in app._DPU_HORS_GPU, app._DPU_HORS_GPU.get("Saint-Benoît")


@pytest.mark.local
@pytest.mark.reel
def test_saint_benoit_fiche_et_copilote_non_verifie(eng):
    from sqlalchemy.orm import Session
    from labuse.api.app import parcel_fiche
    from labuse.api.fiche_ask import _ask_context
    idu = "97410000AN0347"
    with Session(eng) as s:
        dpu = (parcel_fiche(idu, db=s, request=None).get("dispositifs") or {}).get("dpu") or {}
        facts, _ = _ask_context(s, idu)
    assert dpu.get("etat") == "non_determinee", dpu
    assert dpu.get("detail", "").startswith(PHRASE), dpu
    copilote = json.dumps(facts["droits_de_preemption"].value, ensure_ascii=False)
    for mot in SB_RETIRES:
        assert mot not in dpu.get("detail", ""), (mot, dpu)
        assert mot not in copilote, (mot, copilote)
