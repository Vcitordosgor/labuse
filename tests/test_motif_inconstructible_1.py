"""MOTIF-INCONSTRUCTIBLE-1 — « Terrain trop exigu » n'écrase plus une zone rouge du PPR dominante.

Le run résiduel n'écrit que la cause `terrain_exigu`, sans sa raison fine. La part rouge du PPR est
déjà servie par la cascade (onglet risques) : le potentiel à bâtir la lit, sans recalcul ni écriture,
et nomme la zone rouge quand elle couvre au moins 50 % de la parcelle (CH0041 : 100 %).
Tests sans base : la session est simulée.
"""
from __future__ import annotations

import contextlib

import pytest

from labuse.faisabilite import potentiel_batir as pb


class _Res:
    def __init__(self, rows):
        self._rows = rows

    def mappings(self):
        return self

    def all(self):
        return self._rows


class _Row(dict):
    def __getattr__(self, k):
        return self[k]


class _FakeDb:
    """Répond au SELECT du potentiel et à la lecture de la part rouge servie."""

    def __init__(self, parcelles, rouge):
        self.parcelles, self.rouge, self.lectures_rouge = parcelles, rouge, []

    def begin_nested(self):
        return contextlib.nullcontext()

    def execute(self, stmt, params=None):
        if stmt is pb._SELECT:
            return _Res([p for p in self.parcelles if p["idu"] in params["idus"]])
        if stmt is pb._PCT_ROUGE_SERVI:
            self.lectures_rouge.append(params)
            return _Res([_Row(pid=pid, pct=pct) for pid, pct in self.rouge.items()
                         if pid in params["pids"]])
        raise AssertionError(f"requête inattendue : {stmt}")


def _parcelle(idu, pid, cause="terrain_exigu", zone_fam="U", zone_lib="Uh"):
    return {"idu": idu, "pid": pid, "commune": "Saint-Denis", "sdp_raw": 0, "resid_cause": cause,
            "constr_label": None, "au_classe": None, "au_motif": None,
            "zone_fam": zone_fam, "zone_lib": zone_lib, "codes_au": []}


@pytest.fixture(autouse=True)
def _isoler(monkeypatch):
    monkeypatch.setattr(pb, "_uau_reelle_si_ignorance_an", lambda db, row: False)
    import labuse.faisabilite.db as fdb
    monkeypatch.setattr(fdb, "verdict_ppr_partiel", lambda db, pid: None)
    import labuse.runs as runs
    monkeypatch.setattr(runs, "cascade", lambda: "run_cascade_servi")


def test_motif_zone_rouge_dominante_remplace_trop_exigu():
    db = _FakeDb([_parcelle("97411000CH0041", 338007)], {338007: 100})
    r = pb.potentiel_batir_batch(db, ["97411000CH0041"])["97411000CH0041"]
    assert r["motif"] == "Zone rouge du PPR sur 100 % de la parcelle — inconstructible"
    assert r["libelle"] == "Rien à bâtir — Zone rouge du PPR sur 100 % de la parcelle — inconstructible"
    assert r["constructible"] is False and r["rien_a_batir"] is True
    assert db.lectures_rouge == [{"run": "run_cascade_servi", "pids": [338007]}]


def test_seuil_cinquante_pour_cent():
    db = _FakeDb([_parcelle("A", 1), _parcelle("B", 2), _parcelle("C", 3)], {1: 50, 2: 49})
    out = pb.potentiel_batir_batch(db, ["A", "B", "C"])
    assert out["A"]["motif"].startswith("Zone rouge du PPR sur 50 %")
    assert out["B"]["motif"] == pb.MOTIF_EXIGU          # rouge minoritaire : la raison reste l'étroitesse
    assert out["C"]["motif"] == pb.MOTIF_EXIGU          # aucune ligne rouge servie


def test_zone_agricole_reste_prioritaire():
    db = _FakeDb([_parcelle("A", 1, zone_fam="A", zone_lib="A")], {1: 100})
    r = pb.potentiel_batir_batch(db, ["A"])["A"]
    assert r["motif"] == "Zone non constructible — agricole"
    assert db.lectures_rouge == []                       # rien à lire : le motif n'était pas « exigu »


def test_cascade_illisible_garde_le_motif():
    class _Panne(_FakeDb):
        def execute(self, stmt, params=None):
            if stmt is pb._PCT_ROUGE_SERVI:
                raise RuntimeError("table absente")
            return super().execute(stmt, params)
    db = _Panne([_parcelle("A", 1)], {})
    assert pb.potentiel_batir_batch(db, ["A"])["A"]["motif"] == pb.MOTIF_EXIGU


def test_regex_lit_la_ligne_servie():
    sql = str(pb._PCT_ROUGE_SERVI)
    assert "dryrun_cascade_results" in sql and "'risques'" in sql and "HARD_EXCLUDE" in sql
    assert "PPR zone rouge.* ([0-9]+) % de la surface" in sql
