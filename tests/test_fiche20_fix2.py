"""FICHE-20-FIX-2 — filets."""


# 1 — Taux légaux : valeur exacte, sans zéros inutiles.
def test_1_taux_exacts_sans_zeros():
    from labuse.fiscalite_libelle import _pct, lignes_taxe_fonciere
    assert _pct(41.77) == "41,77 %"
    assert _pct(16.0) == "16 %"
    assert _pct(40.70) == "40,7 %"
    assert _pct(36.735) == "36,735 %"
    l = lignes_taxe_fonciere({"tfpb_commune_pct": 41.77, "teom_pct": 16.0})[0]["ligne"]
    assert "41,77 %" in l and "TEOM 16 %" in l
