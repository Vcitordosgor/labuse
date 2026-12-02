"""FICHE-20-FIX-1 — filets des libellés et de la forme (famille C)."""
def _sp(t):
    return t.replace("\u202f", " ").replace("\xa0", " ")


# C12 — Surfaces : « contenance cadastrale », « surface mesurée sur plan », « sol libre ». Plus de « surface utile ».
def test_c12_ligne_surface_reecrite():
    from labuse.faits_parcelle import texte_ligne_cascade
    f = {"contenance_m2": 653, "surface_m2": 626.17}
    t = _sp(texte_ligne_cascade({"layer": "surface", "detail": "Surface utile 626 m²."}, f))
    assert t == "Contenance cadastrale 653 m² · surface mesurée sur plan 626 m²."
    assert "utile" not in t


def test_c12_fiche_ne_dit_plus_surface_utile():
    from labuse.api.app import _reformuler_lignes_surface
    lines = [{"layer": "surface", "detail": "Surface utile 626 m²."}, {"layer": "pente", "detail": "x"}]
    out = _reformuler_lignes_surface(lines, {"contenance_m2": 653, "surface_m2": 626.17})
    assert _sp(out[0]["detail"]) == "Contenance cadastrale 653 m² · surface mesurée sur plan 626 m²."
    assert out[1]["detail"] == "x"

