"""COUVERTURE-24 suite — reconstruction de `parcel_couche_intersection` trop lente (1re tranche de 4 000
parcelles > 26 min). EXPLAIN ANALYZE sur 500 parcelles (banc scanfix, 01/12/2026) : 750 s, dont 15 s
d'index ; le reste = `ST_Intersection`. Trois causes :

1. le sous-SELECT LATERAL est APLATI par Postgres : `ST_Intersection` est évalué DEUX fois par ligne
   (une fois dans `ST_Area(...)`, une fois pour la géométrie rangée) ;
2. 417 couches SUP pour 123 géométries distinctes (même périmètre PPR porté par 5 servitudes) : la même
   intersection est recalculée pour chaque copie ;
3. les SUP en GEOMETRYCOLLECTION (polygones + lignes) coûtent ~30× une MULTIPOLYGON (GEOS unit la
   collection à chaque appel) — non corrigé ici : changer l'entrée changerait les octets rangés.

Règle « résultat identique » : le nouveau calcul range EXACTEMENT les mêmes lignes, octet pour octet,
que l'ancienne requête (recopiée ci-dessous telle qu'elle était au commit bbbfac226).
"""
from __future__ import annotations

import pytest
from sqlalchemy import text

from labuse import couche_intersection as C

# Ancienne requête de tranche, verbatim (référence de non-régression).
_ANCIEN = """
    INSERT INTO {cible} (parcel_id, layer_id, kind, subtype, area_m2, geom_2975)
    SELECT p.id, sl.id, sl.kind, sl.subtype,
           ST_Area(inter.g) AS area_m2, inter.g AS geom_2975
    FROM parcels p
    JOIN spatial_layers sl
      ON ST_Intersects(p.geom_2975, sl.geom_2975) AND {kind_filter}
    CROSS JOIN LATERAL (SELECT CASE
             WHEN sl.kind = 'plu_gpu_zone'
               THEN ST_Intersection(sl.geom_2975, p.geom_2975)
               ELSE ST_Intersection(p.geom_2975, sl.geom_2975)
             END AS g) inter
    WHERE p.id >= :a AND p.id < :b
"""

_P = "POLYGON((340000 7660000, 340040 7660000, 340040 7660030, 340000 7660030, 340000 7660000))"
# collection polygones + ligne (forme des SUP PPR en GEOMETRYCOLLECTION), coupe la parcelle
_GC = ("GEOMETRYCOLLECTION(POLYGON((339990 7659990, 340020 7659990, 340025 7660040, 339990 7660040, "
       "339990 7659990)), POLYGON((340030 7660010, 340060 7660010, 340060 7660020, 340030 7660020, "
       "340030 7660010)), LINESTRING(339980 7660005, 340080 7660005))")
_MP = "MULTIPOLYGON(((340010 7659980, 340050 7659980, 340050 7660015, 340010 7660015, 340010 7659980)))"
_LOIN = "POLYGON((350000 7670000, 350010 7670000, 350010 7670010, 350000 7670010, 350000 7670000))"


def _cible(db, nom):
    db.execute(text(f"DROP TABLE IF EXISTS {nom}"))
    db.execute(text(f"CREATE TEMP TABLE {nom} (parcel_id integer, layer_id integer, kind varchar, "
                    "subtype varchar, area_m2 double precision, geom_2975 geometry)"))


def _jeu(db) -> tuple[int, list[int]]:
    pid = db.execute(text(
        "INSERT INTO parcels (idu, commune, geom_2975, geom) VALUES ('97415000ZV0001', 'Saint-Paul', "
        "ST_SetSRID(ST_GeomFromText(:w), 2975), ST_Transform(ST_SetSRID(ST_GeomFromText(:w), 2975), 4326)) "
        "RETURNING id"), {"w": _P}).scalar()
    couches = [("sup", "pm1", _GC), ("sup", "pm1", _GC), ("sup", "pm3", _GC),   # 3 copies d'un PPR
               ("sup", "ac1", _MP), ("dpu", "dpu", _MP),                          # même géom, kinds ≠
               ("plu_gpu_prescription", "01", _MP), ("plu_gpu_prescription", "07", _MP),  # 07 hors filtre
               ("peb", "C", _LOIN), ("plu_gpu_zone", "U", _MP), ("plu_gpu_zone", "AU", _GC)]
    ids = []
    for kind, sub, w in couches:
        ids.append(db.execute(text(
            "INSERT INTO spatial_layers (kind, subtype, name, geom_2975, geom) VALUES (:k, :s, 'test', "
            "ST_SetSRID(ST_GeomFromText(:w), 2975), ST_Transform(ST_SetSRID(ST_GeomFromText(:w), 2975), 4326)) "
            "RETURNING id"), {"k": kind, "s": sub, "w": w}).scalar())
    return pid, ids


def _lignes(db, nom):
    return sorted(tuple(r) for r in db.execute(text(
        f"SELECT parcel_id, layer_id, kind, subtype, area_m2, encode(ST_AsEWKB(geom_2975), 'hex') FROM {nom}")))


@pytest.mark.db
@pytest.mark.parametrize("with_zone", [False, True])
def test_tranche_identique_octet_pour_octet_a_l_ancienne(db_session, with_zone):
    db = db_session
    pid, _ = _jeu(db)
    filtre = C.filtre_kinds(with_zone)
    _cible(db, "pci_ancien")
    _cible(db, "pci_nouveau")
    db.execute(text(_ANCIEN.format(cible="pci_ancien", kind_filter=filtre)), {"a": pid, "b": pid + 1})
    groupes = C.groupes_geometrie(db, filtre)
    n = C.inserer_tranche(db, pid, pid + 1, filtre, groupes, cible="pci_nouveau")
    ancien, nouveau = _lignes(db, "pci_ancien"), _lignes(db, "pci_nouveau")
    assert len(ancien) == (8 if with_zone else 6)            # 3 PPR + ac1 + dpu + presc 01 (+ 2 zones)
    assert n == len(ancien)
    assert nouveau == ancien


@pytest.mark.db
def test_geometries_identiques_regroupees(db_session):
    """Les 3 copies du PPR → UN représentant ; ac1/dpu/presc01 (même géom) → UN ; la zone PLU (ordre
    d'arguments inverse) n'est JAMAIS regroupée avec une servitude de même géométrie."""
    db = db_session
    _, ids = _jeu(db)
    for with_zone in (False, True):
        groupes = C.groupes_geometrie(db, C.filtre_kinds(with_zone))
        rep = dict(zip(groupes[0], groupes[1]))
        assert rep[ids[0]] == rep[ids[1]] == rep[ids[2]] == ids[0]
        assert rep[ids[3]] == rep[ids[4]] == rep[ids[5]] == ids[3]
        assert ids[6] not in rep                                   # presc 07 hors filtre
    rep = dict(zip(*C.groupes_geometrie(db, C.filtre_kinds(True))))
    assert rep[ids[8]] == ids[8] and rep[ids[9]] == ids[9]


@pytest.mark.db
def test_une_seule_intersection_par_paire(db_session):
    """Plan VERBOSE : l'expression `st_intersection` n'apparaît que dans UN CASE (2 branches), pas deux."""
    db = db_session
    pid, _ = _jeu(db)
    _cible(db, "pci_nouveau")
    filtre = C.filtre_kinds(False)
    groupes = C.groupes_geometrie(db, filtre)
    plan = "\n".join(r[0] for r in db.execute(
        text("EXPLAIN VERBOSE " + C.tranche_sql(filtre, "pci_nouveau")),
        {"a": pid, "b": pid + 1, "lids": groupes[0], "reps": groupes[1]}))
    assert plan.lower().count("st_intersection(") == 2, plan


# SOURCES-FIX-4 — fixtures fictives (commune étiquette / doublon exact voulu) : trigger de rattachement coupé.
pytestmark = pytest.mark.usefixtures("sans_rattachement")
