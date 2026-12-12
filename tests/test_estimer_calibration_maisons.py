from datetime import date
from pathlib import Path
import runpy

import pytest

banc = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts/estimation/calibration_maisons.py"))


def test_antecedent_exclut_mutation_ambigue_perimee_ou_future():
    date_acte = date(2021, 1, 31)
    vente = (date_acte, 58., 100000., True)
    precedent = banc["precedent"]
    assert precedent({"p": [vente]}, "p", date(2026, 1, 30)) == vente[:3]
    assert precedent({"p": [vente]}, "p", date(2026, 1, 31)) is None
    assert precedent({"p": [vente]}, "p", date_acte) is None
    assert precedent({"p": [vente, vente]}, "p", date(2025, 1, 1)) is None
    assert precedent({"p": [(*vente[:3], False)]}, "p", date(2025, 1, 1)) is None


def test_bandes_calibrees_sans_prix_de_la_cible():
    cal = [dict(reel=p, candidat=100000) for p in (65000, 80000, 90000, 100000, 110000, 120000, 150000)]
    lignes = [dict(mode="historique", ancre=True, candidat=150000)]
    q = banc["seuils"](cal)
    banc["bandes"](lignes, {"historique": {"ensemble": q}})
    s = lignes[0]
    assert 0 < s["bas75"] < s["bas50"] < s["candidat"] < s["haut50"] < s["haut75"]
    assert banc["bilan"]([]) == {"n": 0}
    assert banc["bilan"]([dict(s, reference=150000, reel=150000)])["bande50"]["couverture_pct"] == 100


def test_gel_modifie_refuse_avant_la_lecture_des_signatures(tmp_path):
    (tmp_path / "gel.csv").write_text("modifié")
    (tmp_path / "manifeste.json").write_text('{"gel_sha256": "ancienne empreinte"}')
    with pytest.raises(ValueError, match="empreinte"):
        banc["noter"](tmp_path)
