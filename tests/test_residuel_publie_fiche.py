from datetime import datetime
from types import SimpleNamespace

from labuse.api.served_cascade import _gardes_lot5


def db_potentiel(sdp):
    row = {"id": 2069, "sdp_residuelle_m2": sdp,
           "computed_at": datetime(2026, 12, 5)}
    return SimpleNamespace(execute=lambda *a, **k: SimpleNamespace(
        mappings=lambda: SimpleNamespace(first=lambda: row)))


def test_fiche_et_documents_lisent_le_residuel_publie_sans_effacer_archive():
    ancien = {"layer_name": "residuel_socle", "detail": "SDP résiduelle 1143 m² — opération viable.",
              "result": "POSITIVE", "weight": 15, "weight_applied": 15,
              "date": "2026-10-18", "source_table": "parcel_residuel"}
    actuel = _gardes_lot5(db_potentiel(1151), "97415000BP0978", [ancien])[0]
    assert "1151" in actuel["detail"] and "1143" not in actuel["detail"]
    assert "opération viable" in actuel["detail"]
    assert actuel["date"] == "2026-12-05"
    assert actuel["weight"] == actuel["weight_applied"] == 15
    assert "1143" in ancien["detail"]  # L'objet archivé n'est pas muté.


def test_changement_de_palier_et_absence_ne_gardent_pas_ancien_verdict():
    ancien = {"layer_name": "residuel_socle", "detail": "SDP résiduelle 1143 m²",
              "result": "POSITIVE", "weight": 15}
    nul = _gardes_lot5(db_potentiel(0), "idu", [ancien])[0]
    assert nul["result"] == "SOFT_FLAG" and nul["weight"] == -25
    absent = _gardes_lot5(db_potentiel(None), "idu", [ancien])[0]
    assert absent["result"] == "UNKNOWN" and absent["weight"] == 0
    assert "1143" not in absent["detail"]
