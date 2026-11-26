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


def terrain_decoupe(db, bandes, commune="Saint-Paul"):
    pid = db.scalar(text("""
        INSERT INTO parcels (idu, commune, surface_m2, geom, geom_2975)
        SELECT '97415000ZZ9910', :commune, 5000, ST_Transform(g,4326), g
        FROM (SELECT ST_MakeEnvelope(300000,7650000,300100,7650050,2975) g) s RETURNING id
    """), {"commune": commune})
    db.execute(text("""
        INSERT INTO spatial_layers (kind, commune, subtype, name, attrs, geom, geom_2975)
        SELECT 'plu_gpu_zone',:commune,fam,code,jsonb_build_object('libelle',code),ST_Transform(g,4326),g
        FROM (SELECT CAST(:fam AS text) fam, CAST(:code AS text) code,
                     CAST(:x1 AS float) x1, CAST(:x2 AS float) x2) z
        CROSS JOIN LATERAL (SELECT ST_MakeEnvelope(300000+x1,7650000,300000+x2,7650050,2975) g) s
    """), [dict(fam=fam, code=code, x1=x1, x2=x2, commune=commune) for fam, code, x1, x2 in bandes])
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


def test_bilan_nco_nom_de_zone_naturelle_conserve(session_test):
    from labuse.bilan.reperes import sources_parcelle

    db = session_test
    idu = "97415000ZZ9910"
    terrain_decoupe(db, [("N", "Nco", 0, 65), ("AUc", "2AUb", 65, 99.5),
                         ("AUc", "1AUb", 99.5, 100)], commune="Les Trois-Bassins")
    db.execute(text("INSERT INTO parcel_zone_plu (idu,zone_lib,zone_fam) VALUES (:i,'Nco','N')"), {"i": idu})
    src = sources_parcelle(db, idu)
    assert "zone dominante Nco" in src["non_constructible_motif"]
    assert src["constructible_m2"] == 0


def test_bilan_declasse_servi_mais_capacite_sur_la_portion_ouverte(session_test):
    from labuse.bilan.reperes import garde_fou_bilan, sources_parcelle
    from labuse.faisabilite.potentiel_batir import potentiel_batir

    db = session_test
    pid = terrain_decoupe(db, [("AUc", "AU3st", 0, 86.5), ("U", "U3c", 86.5, 100)])
    idu = "97415000ZZ9910"
    db.execute(text("INSERT INTO parcel_zone_plu (idu,zone_lib,zone_fam) VALUES (:i,'AU3st','AU')"), {"i": idu})
    db.execute(text("INSERT INTO parcel_constructibilite (parcel_id,label,cause) "
                    "VALUES (:p,'declasse_zone_fermee','zone_transition')"), {"p": pid})
    pb = potentiel_batir(db, idu)
    assert pb["constructible"] is True
    source = sources_parcelle(db, idu)
    assert source["non_constructible_motif"] is None
    assert source["constructible_m2"] == 675
    assert "AU3st 86,5 %" in source["zonage"] and "U3c 13,5 %" in source["zonage"]
    assert "seule portion U3c" in source["mention_portion"]
    assert "675 m²" in source["mention_portion"]
    assert "zone à urbaniser fermée" in source["mention_portion"]
    garde = garde_fou_bilan(db, idu)
    assert not garde["non_constructible"]
    assert garde["mention_portion"] == source["mention_portion"]
    assert db.scalar(text("SELECT label FROM parcel_constructibilite WHERE parcel_id=:p"), {"p": pid}) == "declasse_zone_fermee"


@pytest.mark.parametrize(("limite", "surface"), [(85, 750), (99.5, 0)])
def test_bilan_mixte_dominante_n_ignore_la_surface_au_fermee(session_test, limite, surface):
    from labuse.bilan.reperes import sources_parcelle

    db = session_test
    idu = "97415000ZZ9910"
    terrain_decoupe(db, [("N", "N", 0, 65), ("AUc", "AU3st", 65, limite), ("U", "U3c", limite, 100)])
    db.execute(text("INSERT INTO parcel_zone_plu (idu,zone_lib,zone_fam) VALUES (:i,'N','N')"), {"i": idu})
    src = sources_parcelle(db, idu)
    assert src["constructible_m2"] == surface
    if surface:
        assert "seule portion U3c" in src["mention_portion"]
    else:
        assert src["non_constructible_motif"]


def test_comparatif_explique_la_constructibilite_partielle():
    from labuse.exports.blocs.comparatif import _ligne_verdict

    mention = "Capacité calculée sur la seule portion U3c (675 m²)."
    assert mention in _ligne_verdict([{"constructible": True, "mention_portion": mention},
                                      {"constructible": True}])


def test_modele_bilan_lit_derniere_mutation_et_garde_le_repere(session_test):
    from labuse.bilan.reperes import reperes_publics, sources_parcelle

    db = session_test
    terrain_decoupe(db, [("U", "U3c", 0, 100)])
    idu = "97415000ZZ9910"
    db.execute(text("""
        INSERT INTO dvf_mutations_parcelle (id_mutation, id_parcelle, date_mutation, valeur_fonciere, millesime)
        VALUES ('fix10-ancienne',:i,'2022-05-03',110000,2022),
               ('fix10-recente',:i,'2024-08-12',125000,2024)
    """), {"i": idu})
    source = sources_parcelle(db, idu)
    assert source["prix_achat_dvf"] is not None
    assert source["prix_achat_dvf"]["valeur"] == 125000
    assert source["prix_achat_dvf"]["date"] == "2024-08-12"
    assert reperes_publics(db, idu, source)["faisabilite"]["valeur"] > 0
    assert db.scalar(text("SELECT 1")) == 1


def test_comparatif_porte_le_motif_sans_interdiction_generale():
    from labuse.exports.blocs.comparatif import _ligne_verdict

    motif = "Capacité non calculée — zone dominante Nco. La portion ouverte mesure 2 m²."
    html = _ligne_verdict([{"constructible": False, "verdict_motif": motif}])
    assert motif in html
    assert "Non constructible" not in html


def test_lecture_individuelle_reglement_a_verifier(session_test):
    from labuse.bilan.reperes import garde_fou_bilan
    db = session_test
    terrain_decoupe(db, [("AUc", "2AUb", 0, 100)], commune="Les Trois-Bassins")
    # IDU de la commune de la fixture (le régime d'ouverture dépend du code INSEE).
    idu = "97423000ZZ9910"
    db.execute(text("UPDATE parcels SET idu=:i WHERE idu='97415000ZZ9910'"), {"i": idu})
    db.execute(text("INSERT INTO parcel_zone_plu (idu,zone_lib,zone_fam) VALUES (:i,'2AUb','AU')"), {"i": idu})
    garde = garde_fou_bilan(db, idu)
    lecture = garde["lecture_capacite"]
    assert "2AUb" in lecture and "à vérifier" in lecture
    assert garde["surface_a_retenir"] is None
    assert "0 m²" not in lecture


def test_lecture_individuelle_porte_la_surface_retenue(session_test):
    from labuse.bilan.reperes import garde_fou_bilan
    terrain_decoupe(session_test, [("U", "U3c", 0, 100)])
    garde = garde_fou_bilan(session_test, "97415000ZZ9910")
    assert garde["surface_a_retenir"] > 0
    assert "Capacité estimée" in garde["lecture_capacite"]
    assert "reconstruction" in garde["lecture_capacite"]
