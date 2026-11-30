"""RETOUCHES-1129 (D n° 23, appliqué sur ordre Vic du 30/11/2026) — « Marché des annonces (Radar) ».

Cause : le tableau par commune (`pige.marche.stats`) comptait « Actives » sur `statut = 'active'` seul et
calculait ses €/m² sur TOUTES les annonces, retirées comprises. Le reste du Radar (`radar_stats`, fiche
§Marché, RADAR-FIX-3) définit « en vente » = active + en vente longue, et « prix demandé » = annonces EN
VENTE. Même mot, deux nombres sur le même écran (164 contre 200 actives ; 3 144 contre 3 247 €/m²).
Correction : le tableau suit la règle RADAR-FIX-3. Délai médian et taux d'échec portent, eux, sur les
annonces CLÔTURÉES (c'est leur définition) : inchangés. Lecture seule sur la base `labuse`.
"""
from __future__ import annotations

import pytest

pytestmark = [pytest.mark.db, pytest.mark.reel]


@pytest.fixture()
def db():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    eng = create_engine("postgresql+psycopg://openclaw@localhost:5432/labuse",
                        connect_args={"options": "-c default_transaction_read_only=on"})
    with Session(eng) as s:
        yield s


def test_actives_du_tableau_egales_au_radar(db):
    from labuse.pige import marche
    st = marche.stats(db)
    rs = marche.radar_stats(db)
    assert st["ile"]["actives"] == rs["actives_n"]["valeur"]


def test_actives_par_commune_egales_au_radar(db):
    from labuse.pige import marche
    st = marche.stats(db)
    for ligne in st["communes"]:
        if ligne["actives"] or ligne["prix_m2_bati"]["n"]:
            rs = marche.radar_stats(db, commune=ligne["commune"])
            assert ligne["actives"] == rs["actives_n"]["valeur"], ligne["commune"]


def test_prix_demande_sur_annonces_en_vente(db):
    """Le n du €/m² bâti ne dépasse jamais le nombre d'annonces en vente (plus de retirées dedans)."""
    from labuse.pige import marche
    st = marche.stats(db)
    for ligne in st["communes"] + [st["ile"]]:
        assert ligne["prix_m2_bati"]["n"] + ligne["prix_m2_terrain"]["n"] <= ligne["actives"], ligne["commune"]
