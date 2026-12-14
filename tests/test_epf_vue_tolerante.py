"""EPF — la vue v_foncier_epf tolère l'absence de `droit_code` (prod) ; le chargeur ne déclare que
SA ligne data_sources (plus de seed_sources.seed, qui réécrivait tout le catalogue de la base cible)."""
from __future__ import annotations

import inspect

from labuse import cli
from labuse.ingestion import epf_reunion as epf


class _Db:
    def __init__(self, a_droit):
        self.a_droit = a_droit

    def execute(self, *_a, **_k):
        a = self.a_droit

        class _R:
            def scalar(self):
                return a
        return _R()


def test_vue_filtre_le_droit_quand_la_colonne_existe():
    sql = epf._ddl_vue(_Db(True))
    assert sql.count("pm.droit_code = 'P'") == 2


def test_vue_sans_colonne_droit_ne_la_cite_pas():
    sql = epf._ddl_vue(_Db(False))
    assert "droit_code" not in sql
    assert sql.count("pm.siren = '444704977'") == 2 and "ancien_portage" in sql


def test_chargeur_epf_ne_seed_plus_tout_le_catalogue():
    src = inspect.getsource(cli.ingest_epf_portages_cmd)
    assert "seed_sources" not in src and "declarer_source" in src
    assert "seed_sources.seed(" not in inspect.getsource(epf)
