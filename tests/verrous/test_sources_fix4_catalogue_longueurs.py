"""SOURCES-FIX-4 lot F — chaque champ du catalogue `seed_sources.SOURCES` tient dans sa colonne.

Trouvé le 06/12/2026 : trois lignes neuves (158-160) dépassaient `source_millesime` varchar(64) ; le seed
aurait échoué au démarrage de la prod (StringDataRightTruncation)."""
from __future__ import annotations

import pytest

from labuse.ingestion.seed_sources import SOURCES
from labuse.models import DataSource

pytestmark = pytest.mark.verrous


def test_aucun_champ_du_catalogue_ne_depasse_sa_colonne():
    trop_longs = []
    for col in DataSource.__table__.columns:
        n = getattr(col.type, "length", None)
        if not n:
            continue
        for d in SOURCES:
            v = d.get(col.name)
            if isinstance(v, str) and len(v) > n:
                trop_longs.append((d["name"], col.name, len(v), n))
    assert not trop_longs, trop_longs
