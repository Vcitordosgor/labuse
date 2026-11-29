"""RETOUCHES-1129 (C, n° 37) — Veille promoteurs, « Opérations déposées depuis le 12/10/2020 » → 0
opération (3 237 sans filtre) sur l'installation de la capture.

Non reproduit ici (branche et instance :8000 : 1 471 opérations). Seul chemin du code qui mène à 0 :
le filtre `depot_depuis_cond_sql` ÉCARTE EN SILENCE tout permis dont la date de dépôt est inexploitable
(ni jour affichable, ni année `raw->>'an_depot'`) — si les permis d'une installation n'ont pas l'année
de dépôt, tout disparaît sans un mot.
Correction (la sélection ne change pas) : sous filtre de date, la route compte les permis IMPOSSIBLES À
DATER du même périmètre (`n_permis_depot_inconnu`) pour que l'écran le dise. Lecture seule.
"""
from __future__ import annotations

import pytest
from sqlalchemy import text

pytestmark = [pytest.mark.db, pytest.mark.reel]


@pytest.fixture()
def db():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    eng = create_engine("postgresql+psycopg://openclaw@localhost:5432/labuse",
                        connect_args={"options": "-c default_transaction_read_only=on"})
    with Session(eng) as s:
        yield s


def _attendu(db, commune):
    from labuse import permis_classe
    aff = permis_classe.depot_affichable_sql("s.")
    return int(db.execute(text(
        "SELECT count(*) FROM sitadel_permits s WHERE (s.raw->>'nb_lgt') ~ '^[0-9]+$' "
        "AND (s.raw->>'nb_lgt')::int >= 1 AND s.geom IS NOT NULL "
        "AND (CAST(:c AS text) IS NULL OR s.commune = :c) "
        f"AND ({aff}) IS NULL AND NOT (coalesce(s.raw->>'an_depot','') ~ '^[0-9]{{4}}$')"), {"c": commune}).scalar())


@pytest.mark.parametrize("commune", [None, "Saint-Denis"])
def test_filtre_de_date_dit_les_permis_impossibles_a_dater(db, commune):
    from labuse.api.veille_promoteurs import veille_promoteurs
    out = veille_promoteurs(commune=commune, categorie=None, depuis="2020-10-12", siren=None, limit=5, db=db)
    assert out["n_permis_depot_inconnu"] == _attendu(db, commune)


def test_sans_filtre_de_date_rien_a_dire(db):
    from labuse.api.veille_promoteurs import veille_promoteurs
    out = veille_promoteurs(commune=None, categorie=None, depuis=None, siren=None, limit=5, db=db)
    assert out.get("n_permis_depot_inconnu") is None
