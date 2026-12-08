"""FICHE-COMMUNE-2 (C1) — la fiche commune est SERVIE depuis un cache précalculé (job nocturne
`fiche-commune-cache`), pour une ouverture < 500 ms (mesuré : 20–27 s → ~10 ms). Ces tests verrouillent
le contrat du cache : sur HIT on sert le payload stocké + la date de calcul, JAMAIS le recalcul ; sur
MISS on calcule en direct (honnête) avec `cache_calcule_le = null` ; le point d'écriture (`rafraichir`)
stocke bien le payload. Le calcul lourd lui-même est monkeypatché (déterministe, sans dépendre des
tables de scoring)."""
from __future__ import annotations

import pytest
from sqlalchemy import text

from labuse.api import app as A


@pytest.mark.db
def test_contexte_servi_depuis_cache_sans_recalcul(db_session, monkeypatch):
    # COHERENCE-FIX-1 (lot A) — le contrat du HIT exige désormais une ligne FRAÎCHE : la clé de
    # fraîcheur de la ligne doit être la clé attendue (run servi + résiduel + millésimes + code).
    # Une ligne sans clé (ou à clé périmée) est INVALIDE et se recalcule à la lecture — c'est le
    # correctif racine du FAUX-CLIENT n° 1 de COHERENCE-1 (test dédié plus bas).
    from labuse.fraicheur_caches import empreinte_attendue
    A._ensure_contexte_cache(db_session)
    db_session.execute(text(
        "INSERT INTO commune_contexte_cache (commune, insee, payload, computed_at, cle_fraicheur) "
        "VALUES ('Saint-Denis', '97411', CAST(:p AS jsonb), TIMESTAMPTZ '2026-08-31 10:00:00+04', :k) "
        "ON CONFLICT (commune) DO UPDATE SET payload = EXCLUDED.payload, "
        "computed_at = EXCLUDED.computed_at, cle_fraicheur = EXCLUDED.cle_fraicheur"),
        {"p": '{"commune":"Saint-Denis","foncier":{"n_parcelles":42}}',
         "k": empreinte_attendue(db_session)})
    db_session.flush()

    def _boom(db, c):
        raise AssertionError("le calcul lourd ne doit PAS être appelé sur un hit de cache FRAIS")
    monkeypatch.setattr(A, "_compute_commune_contexte", _boom)

    r = A.commune_contexte("Saint-Denis", db_session)
    assert r["foncier"]["n_parcelles"] == 42            # payload servi tel quel
    assert r["cache_calcule_le"].startswith("2026-08-31")   # date du calcul → pied de fiche


@pytest.mark.db
def test_contexte_cache_perime_se_regenere_a_la_lecture(db_session, monkeypatch):
    """COHERENCE-FIX-1 (lot A) — une ligne à clé PÉRIMÉE (bascule, millésime, code) est recalculée
    et RE-STOCKÉE à la lecture : plus jamais un cache qui ment des mois en silence."""
    A._ensure_contexte_cache(db_session)
    db_session.execute(text(
        "INSERT INTO commune_contexte_cache (commune, insee, payload, computed_at, cle_fraicheur) "
        "VALUES ('Bras-Panon', '97402', CAST(:p AS jsonb), now(), 'run=q_mort|perime') "
        "ON CONFLICT (commune) DO UPDATE SET payload = EXCLUDED.payload, "
        "cle_fraicheur = EXCLUDED.cle_fraicheur"),
        {"p": '{"commune":"Bras-Panon","foncier":{"n_parcelles":1}}'})
    db_session.flush()
    monkeypatch.setattr(A, "_compute_commune_contexte",
                        lambda db, c: {"commune": c, "insee": "97402",
                                       "foncier": {"n_parcelles": 99}})
    r = A.commune_contexte("Bras-Panon", db_session)
    assert r["foncier"]["n_parcelles"] == 99, "clé périmée → recalcul à la lecture"
    from labuse.fraicheur_caches import empreinte_attendue
    cle = db_session.execute(text(
        "SELECT cle_fraicheur FROM commune_contexte_cache WHERE commune='Bras-Panon'")).scalar()
    assert cle == empreinte_attendue(db_session), "la ligne re-stockée porte la clé attendue"


@pytest.mark.db
def test_cache_miss_calcule_en_direct(db_session, monkeypatch):
    A._ensure_contexte_cache(db_session)
    monkeypatch.setattr(A, "_compute_commune_contexte",
                        lambda db, c: {"commune": c, "foncier": None})
    db_session.execute(text("DELETE FROM commune_contexte_cache WHERE commune='Le Port'"))
    r = A.commune_contexte("Le Port", db_session)
    assert r["commune"] == "Le Port"
    assert r["cache_calcule_le"] is None                # miss → calcul direct, dit tel quel (jamais un faux)


@pytest.mark.db
def test_rafraichir_ecrit_le_payload(db_session, monkeypatch):
    monkeypatch.setattr(A, "_compute_commune_contexte",
                        lambda db, c: {"commune": c, "insee": "97411", "foncier": {"n_parcelles": 7}})
    A.rafraichir_contexte_cache(db_session, "Saint-Denis")
    row = db_session.execute(text(
        "SELECT insee, payload, computed_at FROM commune_contexte_cache WHERE commune = 'Saint-Denis'")
    ).mappings().first()
    assert row is not None and row["insee"] == "97411"
    assert row["payload"]["foncier"]["n_parcelles"] == 7
    assert row["computed_at"] is not None
