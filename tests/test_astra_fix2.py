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

