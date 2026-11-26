"""FIX-10 — cas cadastral reproductible, intégralement transactionnel sur labuse_test."""
import os

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from labuse.faisabilite.db import parcel_faisabilite


@pytest.fixture
def session_test():
    engine = create_engine(os.environ["LABUSE_DATABASE_URL"])
    with Session(engine) as db:
        assert db.scalar(text("SELECT current_database()")) == "labuse_test"
        yield db
        db.rollback()
    engine.dispose()


def terrain_decoupe(db, bandes):
    pid = db.scalar(text("""
        INSERT INTO parcels (idu, commune, surface_m2, geom, geom_2975)
        SELECT '97415000ZZ9910', 'Saint-Paul', 5000, ST_Transform(g,4326), g
        FROM (SELECT ST_MakeEnvelope(300000,7650000,300100,7650050,2975) g) s RETURNING id
    """))
    db.execute(text("""
        INSERT INTO spatial_layers (kind, commune, subtype, name, attrs, geom, geom_2975)
        SELECT 'plu_gpu_zone','Saint-Paul',fam,code,jsonb_build_object('libelle',code),ST_Transform(g,4326),g
        FROM (SELECT CAST(:fam AS text) fam, CAST(:code AS text) code,
                     CAST(:x1 AS float) x1, CAST(:x2 AS float) x2) z
        CROSS JOIN LATERAL (SELECT ST_MakeEnvelope(300000+x1,7650000,300000+x2,7650050,2975) g) s
    """), [dict(fam=fam, code=code, x1=x1, x2=x2) for fam, code, x1, x2 in bandes])
    return pid


def test_dominante_agricole_avec_au_fermee_et_ruban_u(session_test):
    # Les 48 m² en U3c disparaissent au recul de 3 m. Les 1 452 m² en AU3st sont fermés.
    pid = terrain_decoupe(session_test, [("A", "A", 0, 70), ("AUc", "AU3st", 70, 99.04),
                                        ("U", "U3c", 99.04, 100)])
    ctx, capacite = parcel_faisabilite(session_test, pid)
    assert ctx.zone_fam == "A"
    assert ctx.uau_reelle["m2"] == pytest.approx(48, abs=0.01)
    assert capacite.constructible is False


def test_assiette_mixte_quand_la_zone_ouverte_est_dominante(session_test):
    pid = terrain_decoupe(session_test, [("U", "U3c", 0, 55), ("AUc", "AU3st", 55, 100)])
    ctx, capacite = parcel_faisabilite(session_test, pid)
    assert ctx.zone == "U3c" and capacite.constructible
    assert ctx.portion_servie_m2 == 2750


def test_union_retire_au_fermee_de_la_surface_annoncee(session_test):
    from labuse.assemblage import _capacite_union

    pid = terrain_decoupe(session_test, [("U", "U3c", 0, 55), ("AUc", "AU3st", 55, 100)])
    parcelle = session_test.execute(text("SELECT id, idu, commune, surface_m2 FROM parcels WHERE id=:p"),
                                    {"p": pid}).one()
    union = _capacite_union(session_test, [parcelle])
    assert union["surface_constructible_m2"] == 2750
    assert union["pct_hors_zone"] == 45
