"""EXPORTS-FIX-4 (Lot 0) — banc de cohérence des exports sur les 3 parcelles témoins.

Génère tous les documents (mêmes routes que les boutons) sur 97415000HM0085, 97406000AM0978 et
97412000CL0347, extrait le texte et échoue si un même fait a deux valeurs entre documents, si un mot
interdit (§4 de la relecture EXPORTS-AUDIT-4) apparaît, ou si un refus fabrique un document.

Test RÉEL : il lui faut une API locale qui tourne et la session du compte de test (Bilan, Apporteur).
    LABUSE_BANC_EXPORTS4_URL=http://127.0.0.1:7730 LABUSE_BANC_EXPORTS4_COOKIE=/chemin/cookie.txt \
        pytest tests/test_banc_exports4.py
Sans ces variables : ignoré (skip).
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

URL = os.environ.get("LABUSE_BANC_EXPORTS4_URL")
COOKIE = os.environ.get("LABUSE_BANC_EXPORTS4_COOKIE")


@pytest.mark.skipif(not (URL and COOKIE), reason="banc réel : API locale + session du compte de test requises")
def test_banc_exports4_vert(tmp_path: Path):
    out = Path(os.environ.get("LABUSE_BANC_EXPORTS4_OUT") or tmp_path)
    r = subprocess.run([sys.executable, "scripts/banc_exports4.py", "--base", URL, "--cookie-file", COOKIE,
                        "--out", str(out)], capture_output=True, text=True, timeout=3600)
    rapport = (out / "banc.md").read_text() if (out / "banc.md").exists() else r.stdout + r.stderr
    assert r.returncode == 0, rapport


def test_banc_exports4_detecte_les_ecarts():
    """Le contrôle lui-même (sans API) : deux valeurs d'un même fait et un mot interdit sont signalés."""
    sys.path.insert(0, "scripts")
    import banc_exports4 as b
    t = {
        "01-dossier": "Recul limites séparatives      3,5 m Art. Ub 7.2 · p.28\n   • catégorie 2\n",
        "13-etude-faisabilite": "Reculs     voie 4 m · séparatives 4 m      bâti dans la zone\n",
    }
    r = b.controler("B", "97406000AM0978", "97406000AM0977", t, True)
    # EXPORTS-FIX-4 (8dff1b262) — les reculs de l'Étude de faisabilité sont HORS PÉRIMÈTRE du banc
    # (moteur de l'Étude traité par une autre session) : l'écart Dossier/Étude est un avertissement.
    assert any(e["fait"] == "recul séparatif" for e in r["hors_perimetre"])
    # Deux documents DANS le périmètre qui divergent restent un écart qui fait échouer le banc.
    t["02-gabarit"] = "Recul limites séparatives      4 m\n"
    r = b.controler("B", "97406000AM0978", "97406000AM0977", t, True)
    assert any(e["fait"] == "recul séparatif" for e in r["ecarts"])
    assert any(m["motif"].startswith("« catégorie N »") for m in r["mots"])
