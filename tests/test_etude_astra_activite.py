import pytest
from labuse.implantation.activite import calcul, secteur


@pytest.mark.parametrize("usage,aire,minimum,plafond", [
    ("commerce", 249.99, 7, 6), ("commerce", 250, 8, 7), ("bureaux", 100, 2, 1),
    ("commerce", 63.05, 1, 1), ("bureaux", 200, 5, 3)])
def test_stationnement_mixte(usage, aire, minimum, plafond):
    assert calcul(usage, aire, "souple")[0] == minimum
    for zone in ("tendue", "transport en commun"):
        exigence, texte = calcul(usage, aire, zone)
        assert exigence == 0 and f"plafond de {plafond} " in texte
    assert calcul(usage, aire, None) is None


def test_ne_pas_imputer_une_zone_partielle():
    from types import SimpleNamespace
    from shapely.geometry import box
    for lignes in ([], [("Périmètre zone souple", False)],
                   [("Périmètre zone souple", True), ("Périmètre zone tendue", True)]):
        assert secteur(SimpleNamespace(execute=lambda *args: lignes), box(0, 0, 1, 1)) is None
