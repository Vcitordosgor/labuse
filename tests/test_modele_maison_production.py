"""Contrôle du témoin figé du banc et du retrait réel d'une vente."""
from datetime import date
from labuse.pige.modele_maison import calculer


def test_prix_reference_et_exclusion_complete():
    kwargs = dict(idu="97414000HI0260", surface=75, jour=date(2026, 1, 13))
    original = calculer(**kwargs)
    assert original["prix"] == 159000
    vente = "2021-1679877"
    assert vente in {r["mid"] for r in original["refs"]}
    exclu = calculer(**kwargs, exclusions=[vente])
    assert exclu["prix"] == 161000
    assert exclu["apprentissage"] == original["apprentissage"] - 1
    assert vente not in {r["mid"] for r in exclu["refs"]}
    assert calculer(**kwargs)["prix"] == original["prix"]
