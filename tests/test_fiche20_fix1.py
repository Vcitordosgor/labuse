"""FICHE-20-FIX-1 — filets des corrections de données de la fiche parcelle (audit FICHE-20)."""
from types import SimpleNamespace

from labuse.exports import miroir


def _val(v):
    return SimpleNamespace(valeur=v)


# A1 — France Ruralités : une commune « hors » (Le Port) ne compte pas comme dispositif au Dossier.
def test_a1_frr_hors_pas_compte_au_dossier():
    tf = {"zfang": {"libelle": "Régime standard"},
          "frr": {"classement": "hors", "libelle": "Commune hors zone (non classée)."},
          "dispositifs_dom": [{"libelle": "Zone B1"}], "perimetres": []}
    t, _, _ = miroir._verdict_factuel("fiscalite", {"perimetres_dispositifs_liste": _val(tf)})
    assert "1 dispositif territorial" in t


def test_a1_frr_partie_compte():
    tf = {"zfang": {"libelle": "Régime standard"},
          "frr": {"classement": "partie", "libelle": "Commune classée FRR en partie"},
          "dispositifs_dom": [{"libelle": "Zone B1"}], "perimetres": []}
    t, _, _ = miroir._verdict_factuel("fiscalite", {"perimetres_dispositifs_liste": _val(tf)})
    assert "2 dispositifs territoriaux" in t
