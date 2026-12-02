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



# C13 — Sol : les deux mesures disent leur maille et leur millésime (« îlot, 2022 » / « parcelle, 2025 »).
def test_c13_dossier_dit_ilot_et_parcelle():
    import html

    from labuse.exports import miroir
    t = html.unescape(miroir._r_artif_ocsge({"pct": 100.0, "millesime": "2022"}))
    assert "îlot, 2022" in t
    c = html.unescape(miroir._r_cosia_pct({"pct": 63.1, "millesime": "2025"}))
    assert "parcelle, 2025" in c and "63,1" in c


def test_c13_cosia_porte_son_millesime():
    from labuse.bati import COSIA_MILLESIME
    assert COSIA_MILLESIME == "2025"
