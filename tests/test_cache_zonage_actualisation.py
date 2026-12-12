from sqlalchemy import text

from test_zone1 import zone1_env as zone1_env, T1, T2, T3, T4
from labuse.api.tiles import build_parcel_zone_plu


def test_cache_materialise_conserve_les_zones_dominantes(zone1_env):
    db = zone1_env
    build_parcel_zone_plu(db)
    rows = db.execute(text(
        "SELECT idu,zone_lib,zone_fam FROM parcel_zone_plu WHERE idu=ANY(:ids)"
    ), {"ids": [T1, T2, T3, T4]}).all()
    assert set(rows) == {(T1, "U1a", "U"), (T2, "Ud3", "U"),
                         (T3, "N", "N"), (T4, "Uh", "U")}
