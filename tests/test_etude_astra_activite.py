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


def test_marge_sur_rue_exclut_les_places_pas_les_acces():
    from types import SimpleNamespace
    from shapely.geometry import LineString, box
    from labuse.implantation.geometrie import _bandes_stationnement, marge_rue
    s = SimpleNamespace(terrain_etude=SimpleNamespace(insee="97411"),
                        voie_local=[LineString([(0, 0), (25, 0)])])
    marge = marge_rue(s)
    assert marge.intersection(box(0, 0, 25, 20)).area == pytest.approx(100.)
    terrain = box(0, 0, 25, 20)
    bandes = _bandes_stationnement(terrain, terrain.bounds, 5., 2.5, 5., marge)
    assert bandes and any(g.intersection(marge).area > 0 for _, g, _ in bandes)
    assert all(y >= 4 for _, _, places in bandes for _, y, _ in places)
