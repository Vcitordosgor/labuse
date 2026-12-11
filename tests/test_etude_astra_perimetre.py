"""L'entrée géométrique est facultative. Une surface ne peut fournir un contour."""
from pyproj import Transformer
import pytest
from shapely.geometry import box, mapping
from shapely.ops import transform

from labuse.implantation.lotissement import contour_operation


def test_perimetre_importe_mesure_en_metres_et_non_agrandi():
    g = box(325000, 7670000, 325100, 7670132.46)
    entree = mapping(transform(Transformer.from_crs(2975, 4326, always_xy=True).transform, g))
    decoupe = contour_operation(entree, g.buffer(10))
    assert decoupe.area == pytest.approx(13246, abs=0.01)
    with pytest.raises(ValueError, match="dépasse"):
        contour_operation(entree, g.buffer(-1))


@pytest.mark.parametrize("entree", [13246, {}, {"type": "Polygon", "coordinates": []},
                                   {"type": "Point", "coordinates": [55.2, -21.2]},
                                   {"type": "Polygon", "coordinates": [[[1, 2], [3, 4], [4, 5], [2, 1]]]}])
def test_pas_de_contour_invente(entree):
    with pytest.raises(ValueError):
        contour_operation(entree, box(0, 0, 100, 100))
