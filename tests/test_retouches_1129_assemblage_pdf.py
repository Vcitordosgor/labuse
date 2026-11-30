"""RETOUCHES-1129 (E, n° 44) — export PDF de l'Assemblage : un MIROIR de l'outil.

Le document reçoit la réponse SERVIE par /moteurs/assemblage (aucun recalcul) et doit en reprendre les
chiffres tels quels : assiette, plancher possible, existant, charge foncière, chaque parcelle, et les
réserves de l'écran (maîtrise foncière, existant partiel, recul sur voie, mixité non déclenchée). Les
particuliers ne sont jamais nommés. Lecture seule sur la base `labuse` (témoin CP2072 + CP2073 + CP1645,
la capture de Vic).
"""
from __future__ import annotations

import pytest

pytestmark = [pytest.mark.db, pytest.mark.reel]

IDUS = ["97415000CP2072", "97415000CP2073", "97415000CP1645"]


@pytest.fixture()
def db():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    eng = create_engine("postgresql+psycopg://openclaw@localhost:5432/labuse",
                        connect_args={"options": "-c default_transaction_read_only=on"})
    with Session(eng) as s:
        yield s


@pytest.fixture()
def rendu(db):
    from labuse.api.moteurs import AssemblageIn, assemblage
    from labuse.exports import builder
    data = assemblage(AssemblageIn(idus=IDUS), db=db)
    return data, builder.construire_assemblage(IDUS, data, map_html="")


def _n(s: str) -> str:
    """Espaces fines et insécables → espace simple."""
    return s.replace("\u202f", " ").replace("\xa0", " ")


def _txt(html: str) -> str:
    import re
    return _n(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)))


def test_memes_chiffres_que_l_ecran(rendu):
    from labuse.exports.registre_fmt import groupe
    data, res = rendu
    t = _txt(res.html)
    for cle in ("surface_totale_m2", "sdp_terrain_libere_m2", "sdp_existante_totale_m2"):
        assert _n(f"{groupe(data[cle])} m²") in t, cle
    assert "92 k€" in t                                     # charge foncière centrale servie : 92 104 €
    assert f"{data['charge_fonciere']['par_m2_terrain']} €/m²" in t
    for it in data["items"]:
        assert _n(f"{groupe(it['surface_m2'])} m²") in t


def test_reserves_de_l_ecran_et_vie_privee(rendu):
    data, res = rendu
    t = _txt(res.html)
    assert "Maîtrise foncière" in t
    assert "partiel" in t and "Existant mesuré sur 2" in t
    assert "Recul sur voie non déduit" in t
    assert "Mixité sociale" in t and "non déclenchée" in t
    assert "non déterminé" in t                              # aucun particulier nommé
    assert res.numero.startswith("AS-")


def test_carte_de_situation_de_l_assiette(db):
    """La carte est un plus : sans réseau, un cadre neutre légendé, jamais une erreur."""
    from labuse.api.documents import _assemblage_map_html
    html = _assemblage_map_html(db, {"items": [{"idu": i} for i in IDUS]})
    assert "zone-map" in html


def test_parcelle_disparue_refusee(monkeypatch):
    """Comme le Comparatif (B-F1) : une parcelle disparue du cadastre → 422 parcelle_disparue, aucun PDF."""
    import labuse.cadastre_disparue as cd
    from fastapi.testclient import TestClient
    from labuse.api.app import app
    monkeypatch.setattr(cd, "info_disparue", lambda db, idu: {"idu": idu, "message": "disparue"})
    r = TestClient(app).get("/assemblage.pdf?idus=" + ",".join(IDUS[:2]))
    assert r.status_code == 422
    assert r.json()["detail"]["erreur"] == "parcelle_disparue"
