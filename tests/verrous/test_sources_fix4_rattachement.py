"""SOURCES-FIX-4 lot A/F — le rattachement communal par la géométrie, prouvé sur la base réelle.

Tout se passe dans UNE transaction annulée : référentiel, fonctions et trigger sont posés dedans, puis
on rejoue le scénario du bug (ingestion par rectangle) et on vérifie que la base le refuse.
"""
from __future__ import annotations

import os

import pytest
from sqlalchemy import text

from labuse.ingestion import rattachement_commune as rc

pytestmark = [pytest.mark.verrous, pytest.mark.db]

# Un carré de 10 m en plein Entre-Deux, et un rectangle à cheval Saint-Pierre / Le Tampon.
CARRE_ENTRE_DEUX = "POLYGON((55.4720 -21.2370,55.4721 -21.2370,55.4721 -21.2369,55.4720 -21.2369,55.4720 -21.2370))"


@pytest.fixture()
def tx():
    from labuse.db import make_engine
    # base APPLICATIVE réelle (le conftest racine bascule LABUSE_DATABASE_URL sur labuse_test, vide)
    url = os.environ.get("LABUSE_APP_DATABASE_URL") or os.environ.get("LABUSE_DATABASE_URL")
    if not url:
        pytest.skip("base applicative non configurée")
    eng = make_engine(url=url)
    with eng.connect() as c:
        presents = c.execute(text("SELECT to_regclass('communes_contours') IS NOT NULL "
                                  "OR to_regclass('mvt_communes') IS NOT NULL")).scalar()
        c.rollback()
        if not presents:
            pytest.skip("aucun contour communal en base")
        t = c.begin()
        c.execute(text("SET LOCAL statement_timeout = '120s'"))
        rc.construire_referentiel(c)
        c.execute(text(rc.FONCTION_COMMUNE))
        c.execute(text(rc.FONCTION_TRIGGER))
        c.execute(text(rc.TRIGGER))
        try:
            yield c
        finally:
            t.rollback()


def _inserer(c, commune):
    return c.execute(text("""
        INSERT INTO spatial_layers (kind, subtype, name, geom, attrs, commune)
        VALUES ('batiment', 'test_sf4', 'témoin', ST_SetSRID(ST_GeomFromText(:g), 4326),
                '{"n": 1}'::jsonb, :c)"""), {"g": CARRE_ENTRE_DEUX, "c": commune}).rowcount


def test_commune_fausse_corrigee_par_la_geometrie(tx):
    """Le bug : ingéré dans le rectangle de Saint-Pierre, l'objet d'Entre-Deux reçoit « Saint-Pierre »."""
    _inserer(tx, "Saint-Pierre")
    assert tx.execute(text("SELECT commune FROM spatial_layers WHERE subtype = 'test_sf4'")).scalar() \
        == "Entre-Deux"


def test_doublon_strict_refuse(tx):
    """La commune voisine réinsère le même objet : la base ne crée pas de seconde ligne."""
    assert _inserer(tx, "Entre-Deux") == 1
    assert _inserer(tx, "Saint-Pierre") == 0
    assert tx.execute(text("SELECT count(*) FROM spatial_layers WHERE subtype = 'test_sf4'")).scalar() == 1


def test_ligne_ile_reste_sans_commune(tx):
    tx.execute(text("""INSERT INTO spatial_layers (kind, subtype, geom, commune)
        VALUES ('sar', 'test_sf4', ST_SetSRID(ST_GeomFromText(:g), 4326), NULL)"""), {"g": CARRE_ENTRE_DEUX})
    assert tx.execute(text("SELECT commune FROM spatial_layers WHERE subtype = 'test_sf4'")).scalar() is None


def test_plus_grande_part_pour_un_objet_a_cheval(tx):
    """Objet à cheval : ~un demi-disque de 100 m côté Le Tampon, ~un disque de 10 m côté Saint-Pierre.
    Il va au Tampon (plus grande part), même inséré « dans le rectangle » de Saint-Pierre."""
    obj = """
        WITH t AS (SELECT ST_Union(g) AS g FROM communes_rattachement WHERE nom = 'Le Tampon'),
             s AS (SELECT ST_Union(g) AS g FROM communes_rattachement WHERE nom = 'Saint-Pierre'),
             p AS (SELECT ST_PointOnSurface(ST_Intersection(ST_Boundary(t.g), s.g)) AS pt FROM t, s)
        SELECT ST_Union(ST_Intersection(ST_Buffer(p.pt, 100), t.g), ST_Buffer(p.pt, 10)) FROM p, t"""
    g = tx.execute(text(obj)).scalar()
    assert tx.execute(text("SELECT labuse_commune_geo(CAST(:g AS geometry))"), {"g": g}).scalar() == "Le Tampon"
