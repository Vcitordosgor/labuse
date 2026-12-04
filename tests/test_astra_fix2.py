import pytest


@pytest.mark.parametrize(("brut", "affiche"), [(181090.5, "181 091 €"), (185092.5, "185 093 €"), (-2.5, "-3 €")])
def test_arrondi_euro(brut, affiche):
    from labuse.bilan.pdf import _eur
    assert _eur(brut) == affiche

