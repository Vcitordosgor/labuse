"""Un long cul-de-sac accessible sur un palier plat et une place isolée."""
from shapely.geometry import Polygon, box

from labuse.implantation.manoeuvres import tester_places as calculer_trajets


def test_rejoindre_le_bout_d_une_allee_sans_traverser_les_autres_places():
    rampe = Polygon([(-75, 10.6), (-75, 14.1), (0, 14.1), (0, 10.6)])
    allee = box(-70, 0, 7, 5).union(box(0, 0, 7, 15))
    places = [box(-70, 5, -67.5, 10), box(25, 5, 27.5, 10)]
    resultat = calculer_trajets(rampe, allee, places, virages_a_plat=True, recherche_etendue=True)
    assert resultat["numeros"] == [1]
    assert resultat["places_testees"] == 2
    assert len(resultat["changements_de_sens"]) == 1
    assert 'id="g-trajet-1"' in resultat["schema_svg"]
    assert 'id="g-trajet-2"' not in resultat["schema_svg"]
