from labuse.api.app import _note_potentiel_recalcule


def test_potentiel_publie_distingue_du_recalcul_courant():
    note = _note_potentiel_recalcule(1143, {"disponible": True, "sdp_residuelle_m2": 1151})
    assert "enregistré : 1 143 m²" in note
    assert "actuelles : 1 151 m²" in note
    assert "pas encore intégré" in note


def test_pas_de_fausse_alerte_ni_de_valeur_inconnue():
    assert _note_potentiel_recalcule(83, {"disponible": True, "sdp_residuelle_m2": 83.8}) is None
    assert _note_potentiel_recalcule(None, {"disponible": True, "sdp_residuelle_m2": 10}) is None
    assert _note_potentiel_recalcule(83, {"disponible": False, "sdp_residuelle_m2": None}) is None
