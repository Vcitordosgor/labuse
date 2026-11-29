"""RETOUCHES-1129 (C, n° 15) — « Permis dormants : 0 » alors que la base en compte des centaines.

Cause : un dormant exige la PREUVE « aucun bâtiment détecté » (couche `parcel_bati_emprise`, construite
une fois par base puis rafraîchie). Là où cette couche est ABSENTE (ou vide), le calcul ne peut rien
prouver et renvoyait 0 dormant SANS LE DIRE : l'écran affichait « 0 » comme un fait.
Correction : la mesure manquante est DITE — `dormant` vaut None (pas 0) et l'API joint le motif ; la
définition du dormant, elle, ne change pas (mêmes chiffres quand la couche est là).
Lecture seule sur la base `labuse`.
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


def test_couche_presente_le_compteur_reste_un_nombre(db):
    from labuse import permis_classe
    from labuse.api import modules
    assert permis_classe.bati_mesure_disponible(db) is True
    out = modules.permis(count_only=True, etats=True, months=240, db=db, commune=None, nature=None,
                         limit=300, offset=0, etat=None, geo="tous")
    assert isinstance(out["etats"]["dormant"], int) and out["etats"]["dormant"] > 0
    assert out.get("dormant_indisponible") is None


def test_sans_mesure_du_bati_le_compteur_dit_indisponible_et_jamais_zero(db, monkeypatch):
    from labuse import permis_classe
    from labuse.api import modules
    monkeypatch.setattr(permis_classe, "bati_mesure_disponible", lambda _db: False)
    out = modules.permis(count_only=True, etats=True, months=240, db=db, commune=None, nature=None,
                         limit=300, offset=0, etat=None, geo="tous")
    assert out["etats"]["dormant"] is None, "mesure absente : jamais « 0 dormant »"
    assert "bâti" in (out.get("dormant_indisponible") or "")
    cnt = modules.promesses(commune=None, months=36, limit=1000, offset=0, count_only=True, db=db, geo="tous")
    assert cnt["total"] is None and "bâti" in (cnt.get("indisponible") or "")
