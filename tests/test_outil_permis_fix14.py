"""OUTIL-PERMIS-FIX-14 — LOT 0 : le FILET, écrit AVANT le correctif (il doit échouer maintenant).

Relecture-permis-7, point 3 : la table dérivée `p_model_permits` est PÉRIMÉE — `date_autorisation`
porte parfois la date de DÉPÔT brute (ex. 97415000DP0016 : 28/08/2023 au lieu du 26/02/2020 réel) et
il lui manque des couples. La rubrique « Bâti » de la fiche lit cette table pour l'avertissement
« un permis autorisé après le survol LiDAR a pu changer le bâti » → elle annonce « permis du
28/08/2023 postérieur au survol » alors que le permis réel (sitadel_permits) est du 26/02/2020,
ANTÉRIEUR au survol : avertissement FAUX.

Le correctif (LOT 1) fait lire la SOURCE `sitadel_permits.date` par une FONCTION UNIQUE
`permis_classe.permis_autorise_apres`. Ce filet verrouille son contrat : la date STALE de
`p_model_permits` ne doit JAMAIS ressortir ; seule la date d'autorisation source compte.
"""
from __future__ import annotations

import datetime as dt

import pytest
from sqlalchemy import text


def _seed_parcelle(db, idu):
    wkt = "POLYGON((55.30 -21.0,55.301 -21.0,55.301 -21.001,55.30 -21.001,55.30 -21.0))"
    db.execute(text("DELETE FROM parcels WHERE idu = :i"), {"i": idu})
    return db.execute(text(
        "INSERT INTO parcels (idu, commune, section, numero, geom, geom_2975, surface_m2, centroid, bbox) "
        "VALUES (:i,'Survolville','DP','0016', ST_GeomFromText(:w,4326), "
        " ST_Transform(ST_GeomFromText(:w,4326),2975), 500, ST_Centroid(ST_GeomFromText(:w,4326)), "
        " ST_Envelope(ST_GeomFromText(:w,4326))) RETURNING id"), {"i": idu, "w": wkt}).scalar()


@pytest.mark.db
def test_lot0_caveat_survol_lit_sitadel_pas_la_table_perimee(db_session):
    """Témoin DP0016 — permis réel autorisé 26/02/2020 (ANTÉRIEUR au survol 18/08/2023), mais la table
    périmée `p_model_permits` porte 28/08/2023 (postérieur). L'avertissement « permis postérieur au
    survol » doit valoir None (le permis est antérieur). ÉCHOUE avant LOT 1 (la fonction unique
    `permis_classe.permis_autorise_apres` n'existe pas encore ; l'ancien code lisait 28/08/2023)."""
    from labuse import permis_classe
    s = db_session
    idu = "97415000DP0016"
    _seed_parcelle(s, idu)
    # permis RÉEL (source Sitadel) : autorisé 26/02/2020, rattaché à la parcelle via idu_codes
    s.execute(text("DELETE FROM sitadel_permits WHERE permit_id = '97441520A0030'"))
    s.execute(text(
        "INSERT INTO sitadel_permits (permit_id, type, date, idu_codes, commune, raw) "
        "VALUES ('97441520A0030','PC','2020-02-26', CAST(:i AS jsonb),'Survolville','{}'::jsonb)"),
        {"i": '["%s"]' % idu})
    # table PÉRIMÉE : une date d'autorisation FAUSSE (28/08/2023) — ne doit JAMAIS ressortir
    s.execute(text("CREATE TABLE IF NOT EXISTS p_model_permits "
                   "(permit_id varchar(64), idu text, type varchar(8), date_autorisation date)"))
    s.execute(text("DELETE FROM p_model_permits WHERE idu = :i"), {"i": idu})
    s.execute(text("INSERT INTO p_model_permits (permit_id, idu, type, date_autorisation) "
                   "VALUES ('97441520A0030', :i, 'PC', '2023-08-28')"), {"i": idu})

    survol = dt.date(2023, 8, 18)
    # la fonction unique lit la SOURCE : le seul permis (26/02/2020) est antérieur au survol → None
    assert permis_classe.permis_autorise_apres(s, idu, survol) is None

    # contrôle positif : un VRAI permis postérieur au survol (10/01/2024) ressort bien
    s.execute(text(
        "INSERT INTO sitadel_permits (permit_id, type, date, idu_codes, commune, raw) "
        "VALUES ('97441520A9999','PC','2024-01-10', CAST(:i AS jsonb),'Survolville','{}'::jsonb)"),
        {"i": '["%s"]' % idu})
    assert permis_classe.permis_autorise_apres(s, idu, survol) == dt.date(2024, 1, 10)
