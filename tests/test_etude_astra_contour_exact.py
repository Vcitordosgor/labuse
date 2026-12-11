from types import SimpleNamespace

from shapely.geometry import Polygon, box

from labuse.implantation import moteur


def test_la_grille_ne_comble_aucune_encoche_et_conserve_la_surface(monkeypatch):
    parcelle = box(0, 0, 100, 100)
    interdit = Polygon([(40, 100), (40.4, 99.7), (40.8, 100)])
    zone = parcelle.difference(interdit)
    assert zone.simplify(.5).difference(zone).area > .1
    terrain = SimpleNamespace(zone_implantation=zone, aire_zone_m2=zone.area)
    regles = SimpleNamespace(hauteur_plafond=SimpleNamespace(validee=False))
    observes = []

    def evaluer(t, *args, **kwargs):
        observes.append(t.zone_implantation)
        return None, None

    monkeypatch.setattr(moteur, "_evaluer", evaluer)
    moteur._rechercher(terrain, regles, None, "equilibre", ordre="faisable_probable", budget_override=2)
    assert len(observes) == 2
    assert all(geom.equals(zone) for geom in observes)
    assert terrain.zone_implantation.equals(zone)
    assert terrain.aire_zone_m2 == zone.area
