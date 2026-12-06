"""SOURCES-FIX-4 §3.5 — la variation de prix se mesure annonce par annonce.

Cas réel (prod/local, 06/10/2026) : biens 299 et 300, plusieurs annonces Leboncoin (lots d'une même résidence)
rattachées au même bien par la règle B (même quartier, surface exacte, prix libre). À chaque passage,
chaque annonce « confirmait » le bien avec SON prix : 33 fausses baisses/hausses par bien en 4 minutes,
dont 16-17 lignes identiques."""
from __future__ import annotations

import pytest
from sqlalchemy import text

from labuse.db import session_scope
from labuse.pige import html_ingest, html_next

pytestmark = pytest.mark.db

_A, _B, _C = 900000401, 900000402, 900000403   # list_ids [SOURCES-FIX-4-TEST]


def _rec(list_id, prix, sh=80):
    return {
        "list_id": list_id, "url": f"https://www.leboncoin.fr/ad/ventes_immobilieres/{list_id}",
        "commune": "Saint-Denis", "type": "appartement", "prix": prix,
        "surface_hab": sh, "surface_terrain": None, "pieces": 3,
        "provenance": html_next.PROV_RICHE, "source_position": "city", "district": "Le Butor - Champ-Fleuri",
        "lat": -20.9, "lng": 55.45, "zipcode": "97400",
        "first_publication_date": "2026-09-01T10:00:00+04:00", "index_date": "2026-09-01T10:00:00+04:00",
        "expiration_date": "2026-11-01T10:00:00+04:00", "statut_portail": "active",
        "owner_type": "particulier", "brut": {},
    }


def _purger(db):
    ids = {"i": [_A, _B, _C]}
    db.execute(text("DELETE FROM event_log e USING pige_annonces a WHERE a.list_id = ANY(:i) "
                    "AND (e.dedup LIKE 'pige:%:' || a.bien_id || ':%' OR e.dedup = 'pige:nouvelle:' || a.bien_id)"), ids)
    db.execute(text("DELETE FROM pige_biens WHERE bien_id IN "
                    "(SELECT bien_id FROM pige_annonces WHERE list_id = ANY(:i))"), ids)


@pytest.fixture()
def propre():
    with session_scope() as db:
        _purger(db)
        db.commit()
    yield
    with session_scope() as db:
        _purger(db)
        db.commit()


def _historique(bien_id):
    with session_scope() as db:
        return [tuple(r) for r in db.execute(text(
            "SELECT ancien_prix, nouveau_prix FROM pige_prix_historique WHERE bien_id = :b ORDER BY id"),
            {"b": bien_id})]


def _ingerer(rec):
    with session_scope() as db:
        r = html_ingest._ingester_annonce(db, rec)
        db.commit()
    return r


def test_deux_lots_sur_le_meme_bien_n_alternent_plus(propre):
    assert _ingerer(_rec(_A, 129000)) == "nouvelle"
    assert _ingerer(_rec(_B, 235000)) == "fusion"            # règle B : même quartier, surface exacte
    with session_scope() as db:
        bien = db.execute(text("SELECT bien_id FROM pige_annonces WHERE list_id = :l"), {"l": _A}).scalar()
    apres_fusion = _historique(bien)
    for _ in range(5):                                       # passages suivants : chaque lot revu à SON prix
        assert _ingerer(_rec(_A, 129000)) == "maj"
        assert _ingerer(_rec(_B, 235000)) == "maj"
    assert _historique(bien) == apres_fusion                 # aucune fausse variation ajoutée
    assert len(apres_fusion) <= 1                            # au plus celle du rattachement


def test_vraie_baisse_d_une_annonce_toujours_historisee(propre):
    _ingerer(_rec(_A, 129000))
    _ingerer(_rec(_B, 235000))
    with session_scope() as db:
        bien = db.execute(text("SELECT bien_id FROM pige_annonces WHERE list_id = :l"), {"l": _A}).scalar()
    avant = _historique(bien)
    _ingerer(_rec(_A, 120000))                               # le lot A baisse vraiment
    assert _historique(bien) == avant + [(129000, 120000)]
    _ingerer(_rec(_A, 120000))                               # revu au même prix : rien de plus
    assert _historique(bien) == avant + [(129000, 120000)]


def test_meme_variation_le_meme_jour_non_dupliquee(propre):
    _ingerer(_rec(_C, 300000))
    with session_scope() as db:
        bien = db.execute(text("SELECT bien_id FROM pige_annonces WHERE list_id = :l"), {"l": _C}).scalar()
        html_ingest._maj_prix(db, bien, 300000, 280000)
        html_ingest._maj_prix(db, bien, 300000, 280000)
        db.commit()
    assert _historique(bien).count((300000, 280000)) == 1
