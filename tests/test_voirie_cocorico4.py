"""COCORICO-4 (lot M) — filet du marquage « voirie ou espace commun » (table parcel_voirie).

Vérifie le robinet de lecture (source unique) + la présence de la table (créée même vide par le
heal de schéma) + les constantes de libellés servies à la fiche/gabarit/étude. Lecture seule :
rien ici ne touche le scoring ni le résiduel.
"""
from __future__ import annotations

import pytest
from sqlalchemy import text

from labuse import voirie_compute


def test_table_declaree_au_registre():
    """parcel_voirie est un ARTEFACT FABRIQUÉ déclaré (sinon V1c la verrait orpheline)."""
    from labuse.registre import tables
    assert "parcel_voirie" in tables.TABLES_FABRIQUEES


def test_libelles_source_unique():
    """Les libellés servis (badge/motif/phrase/mention) sont des constantes — une seule source."""
    assert voirie_compute.BADGE == "Voirie ou espace commun"
    assert voirie_compute.MOTIF == "Parcelle de voirie ou d'espace commun"
    assert "aucun potentiel n'est chiffré" in voirie_compute.PHRASE_POTENTIEL
    assert voirie_compute.SDP_MENTION == "voirie probable"
    # Règle B : propriétaire public OU bailleur social (groupes 1..6 et 9).
    assert voirie_compute.GROUPES_PUBLICS_BAILLEUR == (1, 2, 3, 4, 5, 6, 9)


@pytest.mark.db
def test_ensure_schema_idempotent_et_colonnes(db_session):
    """ensure_schema crée parcel_voirie (idempotent) avec les colonnes attendues."""
    voirie_compute.ensure_schema(db_session)
    voirie_compute.ensure_schema(db_session)   # idempotent
    cols = {r[0] for r in db_session.execute(text(
        "SELECT column_name FROM information_schema.columns WHERE table_name = 'parcel_voirie'")).all()}
    assert {"idu", "regle", "axis_len_m", "imperm_pct", "bati_pct", "forme"} <= cols


@pytest.mark.db
def test_lire_marquage_et_est_marquee(db_session):
    """lire_marquage : None hors marquage, dict complet (libellés + mesures) si marquée."""
    voirie_compute.ensure_schema(db_session)
    idu = "97407000ZZ9999"
    db_session.execute(text("DELETE FROM parcel_voirie WHERE idu = :i"), {"i": idu})
    assert voirie_compute.lire_marquage(db_session, idu) is None
    assert voirie_compute.est_marquee(db_session, idu) is False
    db_session.execute(text(
        "INSERT INTO parcel_voirie (idu, regle, axis_len_m, imperm_pct, bati_pct, forme) "
        "VALUES (:i, 'A', 42.0, 77.0, 3.0, 130.0)"), {"i": idu})
    m = voirie_compute.lire_marquage(db_session, idu)
    assert m is not None and m["marquee"] is True and m["regle"] == "A"
    assert m["badge"] == voirie_compute.BADGE and m["motif"] == voirie_compute.MOTIF
    assert m["mesures"]["axe_m"] == 42.0 and m["mesures"]["imperm_pct"] == 77.0
    assert voirie_compute.est_marquee(db_session, idu) is True
    db_session.execute(text("DELETE FROM parcel_voirie WHERE idu = :i"), {"i": idu})
