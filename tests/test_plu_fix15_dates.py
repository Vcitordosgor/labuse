import pytest
from labuse.api import modules
from labuse.registre.moteurs import commune


@pytest.fixture
def annuaire(monkeypatch):
    codes = ["97407", "97408", "97410", "97414", "97423"]
    def etat(db, mil):
        return {"n_communes": len(codes), "n_rnu": 0, "communes": [
            {"insee": c, "commune": mil[c]["commune"], "idurba": mil[c]["idurba"], "statut": "servable"} for c in codes]}
    monkeypatch.setattr(commune, "etat_corpus_plu", etat)
    return {r["insee"]: r for r in modules.plu_annuaire_communes(None)["communes"]}


@pytest.mark.parametrize("code,approbation,modification,lot", [
    ("97407", "2018-10-02", "2024-01-30", "2024-12-09"),
    ("97408", "2019-06-12", "2025-12-17", "2026-06-25"),
    ("97414", "2014-03-11", "2025-07-09", "2025-12-18"),
    ("97423", "2017-02-21", "2022-06-02", "2022-06-02"),
    ("97410", None, None, "2020-02-06"),
])
def test_dates_couverture_et_depot(annuaire, code, approbation, modification, lot):
    c = annuaire[code]
    assert c["date_approbation"] == approbation
    assert c.get("derniere_modification_couverture") == modification
    assert c["millesime_lot"] == lot


# FICHE-20-FIX-1 A2 (décision 02/12) — la fiche affiche l'APPROBATION du PLU (Sudocuh, lecture unique
# partagée avec le Dossier), plus la date de couverture du règlement (« Approbation en couverture »).
@pytest.mark.parametrize("code,sudocuh,libelle", [
    ("97416", "2016-06-27", "PLU approuvé le 27/06/2016"),
    ("97407", "2018-10-02", "PLU approuvé le 02/10/2018"),
    ("97410", None, "Dépôt GPU 97410_PLU_20200206"),
])
def test_date_du_document_sur_la_fiche(monkeypatch, code, sudocuh, libelle):
    import datetime as dt

    from labuse import plu_dates
    from labuse.api.app import _plu_fraicheur
    monkeypatch.setattr(plu_dates, "approbation_plu",
                        lambda db, insee: dt.date.fromisoformat(sudocuh) if sudocuh else None)
    assert _plu_fraicheur(code + "000AA0001", db=object())["document_servi"] == libelle
