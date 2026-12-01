"""COUVERTURE-24 — le Dossier affichait « Usage du sol dominant (OCS GE) : US6.3 » (code brut). Libellés
d'usage selon le descriptif de contenu OCS GE de l'IGN (DC_OCS_GE_1-1, data.geopf.fr) ; chaque code
d'usage présent en base a un libellé."""
from __future__ import annotations

import os

import pytest

from labuse.exports.miroir import _ocs_ge_libelle


def test_libelles_officiels():
    assert _ocs_ge_libelle("US6.3") == "Sans usage"
    assert _ocs_ge_libelle("US4.1.4") == "Réseaux de transport fluvial et maritime"
    assert _ocs_ge_libelle("US4.2") == "Services de logistique et de stockage"
    assert _ocs_ge_libelle("US4.3") == "Réseaux d'utilité publique"


def test_jamais_un_code_brut_seul():
    assert not _ocs_ge_libelle("US9.9").startswith("US9.9"), _ocs_ge_libelle("US9.9")


@pytest.mark.local
@pytest.mark.reel
def test_chaque_code_en_base_a_un_libelle():
    from sqlalchemy import create_engine, text
    url = os.environ.get("LABUSE_APP_DATABASE_URL")
    if not url:
        pytest.skip("LABUSE_APP_DATABASE_URL absent")
    with create_engine(url).connect() as c:
        codes = [r[0] for r in c.execute(text("SELECT DISTINCT us_dominant FROM parcel_ocsge WHERE us_dominant IS NOT NULL"))]
    sans = [x for x in codes if _ocs_ge_libelle(x) == x or "code" in _ocs_ge_libelle(x)]
    assert not sans, sans
