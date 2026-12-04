import pytest


@pytest.mark.parametrize(("brut", "affiche"), [(181090.5, "181 091 €"), (185092.5, "185 093 €"), (-2.5, "-3 €")])
def test_arrondi_euro(brut, affiche):
    from labuse.bilan.pdf import _eur
    assert _eur(brut) == affiche


@pytest.mark.parametrize("champ", ["suv", "lots"])
def test_produit_negatif(champ):
    from pydantic import ValidationError
    from labuse.api.bilan import ProduitIn
    with pytest.raises(ValidationError) as erreur:
        ProduitIn(**{champ: -1})
    assert erreur.value.errors()[0]["loc"] == (champ,)
    assert getattr(ProduitIn(**{champ: 0}), champ) == 0



def test_panne_taux_secteur(monkeypatch):
    from unittest.mock import MagicMock
    from labuse import taxe_amenagement as taxe
    db = MagicMock()
    db.execute.side_effect = RuntimeError("secteur indisponible")
    monkeypatch.setattr(taxe, "taux_communal_public", lambda *a, **k: {"part_communale_pct": 5})
    taux = taxe.taux_parcelle(db, "97415000AB0001")
    assert taux["part_communale_pct"] is None
    assert "taux à vérifier" in taux["millesime"].lower()

