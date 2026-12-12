"""Une correction de source ou une bascule doit invalider la fiche, L1 comme L2."""
from sqlalchemy import text

from labuse.api import app
from labuse.db import session_factory
from labuse import fraicheur_caches


def test_version_suit_chaque_source_et_le_residuel(monkeypatch):
    # Table TEMPORAIRE : aucune source réelle n'est modifiée. Une source future
    # masque volontairement toutes les autres avec l'ancien MAX(COALESCE(...)).
    clock = [100.0]
    dependency = ['residuel=seq1']
    monkeypatch.setattr(app, '_FICHE_VER', {'v': '', 'at': -1.0})
    monkeypatch.setattr(app.time, 'monotonic', lambda: clock[0])
    monkeypatch.setattr(fraicheur_caches, 'empreinte_attendue', lambda db: dependency[0])
    with session_factory()() as db:
        try:
            db.execute(text('CREATE TEMP TABLE data_sources (name text, last_sync_at timestamptz, updated_at timestamptz, source_millesime text) ON COMMIT DROP'))
            db.execute(text('CREATE TEMP TABLE mvt_meta (key text, value text, updated_at timestamptz) ON COMMIT DROP'))
            db.execute(text("INSERT INTO mvt_meta VALUES ('residuel_seq', '1', '2026-01-01')"))
            db.execute(text("INSERT INTO data_sources VALUES ('A', '2099-01-01', '2026-01-01', '2025'), ('B', '2025-01-01', '2026-01-01', '2025')"))
            before = app._fiche_version(db)
            assert before
            db.execute(text("UPDATE data_sources SET updated_at='2026-02-01' WHERE name='B'"))
            clock[0] += 61
            corrected = app._fiche_version(db)
            assert corrected != before
            # Un millésime corrigé sans bump d'horodatage est également détecté.
            db.execute(text("UPDATE data_sources SET source_millesime='2026' WHERE name='B'"))
            clock[0] += 61
            edition = app._fiche_version(db)
            assert edition != corrected
            dependency[0] = 'residuel=seq2'
            clock[0] += 61
            bascule = app._fiche_version(db)
            assert bascule != edition
            # Les tables dérivées terminent leur reconstruction après la bascule.
            db.execute(text("UPDATE mvt_meta SET value='2',updated_at='2026-02-02'"))
            clock[0] += 61
            assert app._fiche_version(db) != bascule
        finally:
            db.rollback()


def test_jeton_parcelle_absent_interdit_le_cache(monkeypatch):
    from collections import OrderedDict
    from types import SimpleNamespace
    monkeypatch.delenv('PYTEST_CURRENT_TEST', raising=False)
    monkeypatch.setattr(app, '_fiche_version', lambda db: 'v')
    monkeypatch.setattr(app, '_score_labuse_run', lambda: 'score')
    monkeypatch.setattr(app, '_FICHE_CACHE', OrderedDict({('idu', 'run', 'score', 'v', None): {'ancienne': True}}))
    db = SimpleNamespace(execute=lambda *args: SimpleNamespace(scalar=lambda: None))
    class Recalcul(Exception):
        pass
    def recalc(*args, **kwargs):
        raise Recalcul()
    monkeypatch.setattr(app, '_q_v2_fiche', recalc)
    import pytest
    with pytest.raises(Recalcul):
        app._fiche_servie(db, 'idu', 'run')
