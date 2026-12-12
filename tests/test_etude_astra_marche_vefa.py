from contextlib import nullcontext
from datetime import date
from unittest.mock import Mock

import pytest
from sqlalchemy.exc import OperationalError

from labuse.implantation import marche_etude


def test_intercommunal_ou_sans_base():
    assert marche_etude.repere_vefa(None, ["97404000AW0008"]) is None
    assert marche_etude.repere_vefa(Mock(), ["97404000AW0008","97415000CT2825"]) is None


@pytest.mark.parametrize("ventes,mediane", [(1,None),(8,4400)])
def test_lecture_datee_du_profil_sans_imputation(monkeypatch,ventes,mediane):
    db = Mock()
    db.begin_nested.return_value = nullcontext()
    db.execute.return_value.scalar_one.return_value = date(2026,6,29)
    appel = Mock(return_value=dict(fenetre_ans=5,n=ventes,seuil_effectif=8,mediane_prix_m2_bati=mediane))
    monkeypatch.setattr(marche_etude,"marche_dvf",appel)
    p = marche_etude.repere_vefa(db,["97404000AW0008"])
    appel.assert_called_once_with(db,"97404000AW0008",profil=marche_etude.DVF_NEUF_VEFA)
    assert p == dict(etat="lu",insee="97404",fin="2026-06-29",annees=5,ventes=ventes,seuil=8,mediane_ttc_m2_bati=mediane)


def test_changement_de_borne_ou_lecture_impossible(monkeypatch):
    db = Mock()
    db.begin_nested.return_value = nullcontext()
    db.execute.return_value.scalar_one.side_effect = [date(2026,5,1), date(2026,6,29)]
    monkeypatch.setattr(marche_etude,"marche_dvf",lambda *a,**k:dict(n=20))
    attendu = dict(etat="indisponible",insee="97404")
    assert marche_etude.repere_vefa(db,["97404000AW0008"]) == attendu
    db.execute.side_effect = OperationalError("lecture",{},RuntimeError("test"))
    assert marche_etude.repere_vefa(db,["97404000AW0008"]) == attendu
