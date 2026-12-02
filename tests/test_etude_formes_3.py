"""ETUDE-FORMES-3 — résultat reproductible, combles affichés à part, distance à l'escalier.

Point 1 — le TEMPS ne décide plus du résultat. Le garde-fou de temps (`etude_grille_garde_fou_s`) coupait la
recherche en cours de route, et la coupure dépendait de la charge de la machine : Saint-André a rendu 36 au banc
lancé à côté d'un autre calcul, 38 seul. La recherche est désormais bornée par des NOMBRES d'essais fixes ; une
horloge qui file (machine chargée) ne change plus rien. Rouge d'abord."""
from __future__ import annotations

import inspect
import os

import pytest


def _session():
    url = os.environ.get("LABUSE_APP_DATABASE_URL") or os.environ.get("LABUSE_DATABASE_URL")
    if not url:
        pytest.skip("base applicative absente")
    from sqlalchemy.orm import sessionmaker
    from labuse.db import make_engine
    return sessionmaker(bind=make_engine(url=url), future=True)()


def test_la_recherche_ne_lit_pas_l_horloge():
    from labuse.implantation import moteur
    for f in (moteur._rechercher, moteur._rechercher_avec_repli):
        assert "monotonic" not in inspect.getsource(f), f.__name__


DH232_MAX = {"idus": ["97411000DH0232"], "type_projet": "collectif", "stationnement": "sous_sol",
             "niveaux_sous_sol": 1,
             "programme": {"mode": "maximum", "parts": {"T1": 0, "T2": 75, "T3": 25, "T4": 0},
                           "fixes": {"T1": 0, "T2": 0, "T3": 0, "T4": 0}}}


@pytest.mark.reel
def test_une_horloge_qui_file_ne_change_pas_le_chiffre(monkeypatch):
    """Même requête, horloge normale puis horloge qui avance de 1 000 s à chaque lecture : même chiffre."""
    import time as _time
    from labuse.implantation.service import etudier_payload

    def _run():
        s = _session()
        try:
            p = etudier_payload(s, dict(DH232_MAX))
        finally:
            s.rollback(); s.close()
        sc = p["scenarios"][0]
        return sc["resume"]["logements"], sc["forme"], (p.get("recherche") or {}).get("garde_fou_temps")

    normal = _run()
    t = [0.0]

    def _file():
        t[0] += 1000.0
        return t[0]
    monkeypatch.setattr(_time, "monotonic", _file)
    assert _run() == normal

