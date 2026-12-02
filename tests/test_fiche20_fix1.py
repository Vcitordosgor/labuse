"""FICHE-20-FIX-1 — filets des corrections de données de la fiche parcelle (audit FICHE-20)."""
from types import SimpleNamespace

from labuse.exports import miroir


def _val(v):
    return SimpleNamespace(valeur=v)


# A1 — France Ruralités : une commune « hors » (Le Port) ne compte pas comme dispositif au Dossier.
def test_a1_frr_hors_pas_compte_au_dossier():
    tf = {"zfang": {"libelle": "Régime standard"},
          "frr": {"classement": "hors", "libelle": "Commune hors zone (non classée)."},
          "dispositifs_dom": [{"libelle": "Zone B1"}], "perimetres": []}
    t, _, _ = miroir._verdict_factuel("fiscalite", {"perimetres_dispositifs_liste": _val(tf)})
    assert "1 dispositif territorial" in t


def test_a1_frr_partie_compte():
    tf = {"zfang": {"libelle": "Régime standard"},
          "frr": {"classement": "partie", "libelle": "Commune classée FRR en partie"},
          "dispositifs_dom": [{"libelle": "Zone B1"}], "perimetres": []}
    t, _, _ = miroir._verdict_factuel("fiscalite", {"perimetres_dispositifs_liste": _val(tf)})
    assert "2 dispositifs territoriaux" in t


# A2 — Date du PLU : la date d'APPROBATION (Sudocuh), jamais la date de couverture/mise en ligne ;
# même valeur fiche (plu_fraicheur.document_servi) et Dossier (approbation_sudocuh).
class _FakeDb:
    def __init__(self, rows):
        self.rows = rows

    def execute(self, *_a, **_k):
        rows = self.rows

        class R:
            def mappings(self):
                return self

            def first(self):
                return rows

        return R()

    def rollback(self):
        pass


def test_a2_approbation_plu_sudocuh():
    import datetime as dt

    from labuse import plu_dates
    plu_dates._CACHE.clear()
    db = _FakeDb({"approbation_opp": dt.date(2013, 10, 26), "executoire_du_vigueur": dt.date(2013, 11, 29)})
    assert plu_dates.approbation_plu(db, "97411") == dt.date(2013, 10, 26)


def test_a2_fiche_affiche_approbation_pas_couverture(monkeypatch):
    import datetime as dt

    from labuse import plu_dates
    from labuse.api import app as A
    monkeypatch.setattr(plu_dates, "approbation_plu", lambda db, insee: dt.date(2013, 10, 26))
    pf = A._plu_fraicheur("97411000BD0821", db=object())
    assert "26/10/2013" in pf["document_servi"]
    assert "02/2024" not in pf["document_servi"]
    assert "couverture" not in pf["document_servi"].lower()
    assert pf["approbation_sudocuh"] == "2013-10-26"
