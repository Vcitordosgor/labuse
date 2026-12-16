"""RESTES-1216 (a) — ligne « Ravines » de la fiche : sans DPF à proximité, elle suit la cascade servie.

AO0455 (Saint-Philippe, aucun DPF) : la cascade dit « Proximité d'une ravine (traversée par l'axe…) »
mais la fiche affichait « Hors voisinage immédiat (10 m) d'une ravine du domaine public fluvial »."""
from __future__ import annotations

from labuse import couverture

DETAIL_AO0455 = ("Proximité d'une ravine (traversée par l'axe, seuil 10 m) — mesuré à l'AXE (sur une ravine "
                 "large, la berge est plus proche — recul réel à vérifier) ; recul et risque de crue à vérifier "
                 "(BD TOPO hydrographie).")


class _Res:
    def __init__(self, first=None, scalar=None):
        self._first, self._scalar = first, scalar

    def mappings(self):
        return self

    def first(self):
        return self._first

    def scalar(self):
        return self._scalar


class _Db:
    """DPF : rien à 10 m (dpf_proche=None) ou un tronçon nommé ; ravine BD TOPO nommée la plus proche."""
    def __init__(self, dpf_proche=None, nom_bdtopo="Ravine Ango"):
        self.dpf_proche, self.nom_bdtopo = dpf_proche, nom_bdtopo

    def execute(self, stmt, params=None):
        q = str(stmt)
        if "kind = 'dpf'" in q:
            return _Res(first=self.dpf_proche)
        if "kind = 'ravine'" in q:
            return _Res(scalar=self.nom_bdtopo)
        raise AssertionError(q)


def _base(result, detail):
    return {"layer": "ravine", "result": result, "severity": "MOYEN" if result == "SOFT_FLAG" else None,
            "detail": detail, "source": "cascade"}


def test_ao0455_suit_la_cascade_avec_le_nom(monkeypatch):
    monkeypatch.setattr(couverture, "_present", lambda db, cle: True)
    out = couverture._ligne_ravine_dpf(_Db(), "97417000AO0455", _base("SOFT_FLAG", DETAIL_AO0455))
    assert out["result"] == "SOFT_FLAG"
    assert out["detail"] == "Ravine Ango — " + DETAIL_AO0455
    assert "Hors voisinage" not in out["detail"]


def test_sans_nom_garde_le_libelle_de_la_cascade(monkeypatch):
    monkeypatch.setattr(couverture, "_present", lambda db, cle: True)
    out = couverture._ligne_ravine_dpf(_Db(nom_bdtopo=None), "97417000AO0455", _base("SOFT_FLAG", DETAIL_AO0455))
    assert out["result"] == "SOFT_FLAG" and out["detail"] == DETAIL_AO0455


def test_le_port_cascade_pass_inchangee(monkeypatch):
    monkeypatch.setattr(couverture, "_present", lambda db, cle: True)
    out = couverture._ligne_ravine_dpf(_Db(), "97407000AE0050",
                                       _base("PASS", "Hors voisinage immédiat d'une ravine."))
    assert out["result"] == "PASS"
    assert out["detail"] == "Hors voisinage immédiat (10 m) d'une ravine du domaine public fluvial."


def test_dpf_proche_garde_la_priorite(monkeypatch):
    monkeypatch.setattr(couverture, "_present", lambda db, cle: True)
    out = couverture._ligne_ravine_dpf(_Db(dpf_proche={"d": 4.2, "nom": "Rivière des Galets"}),
                                       "97407000AE0001", _base("SOFT_FLAG", DETAIL_AO0455))
    assert out["detail"].startswith("Rivière des Galets (domaine public fluvial) à 4 m")
