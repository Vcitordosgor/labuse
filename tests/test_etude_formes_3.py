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


# ---------------------------------------------------------------------------------------------------------------
# Point 2 — combles affichés à part : « dont N logements en combles », article et page, et la phrase « volume entre
# la hauteur à l'égout et la hauteur au faîtage ». Écran (payload) ET PDF. Aucun chiffre ne change.

PHRASE = "volume entre la hauteur à l'égout et la hauteur au faîtage"


def test_combles_affiches_depuis_la_distribution():
    from types import SimpleNamespace
    from labuse.implantation.controles import ControleReg
    from labuse.implantation.service import combles_affiches
    sc = SimpleNamespace(
        capacite=SimpleNamespace(distribution_niveaux=[
            {"niveau": 0, "par_type": {"T1": 20}}, {"niveau": 3, "par_type": {"T1": 7, "T2": 2}, "combles": True}]),
        controles=[ControleReg("Combles habitables", "r", "m", "réussi",
                               "PLU art. U1f.10.2 · p. 24 ; PLU art. U1f.10.2 · p. 24")])
    c = combles_affiches(sc)
    assert c["logements"] == 9
    assert c["texte"].startswith("dont 9 logements en combles")
    assert PHRASE in c["texte"] and "10.2" in c["texte"] and "p. 24" in c["texte"]
    assert c["citation"].count("p. 24") == 1                   # citation dédoublonnée
    sans = SimpleNamespace(capacite=SimpleNamespace(distribution_niveaux=[{"niveau": 0, "par_type": {"T1": 3}}]),
                           controles=[])
    assert combles_affiches(sans) is None


def test_pdf_porte_la_ligne_combles():
    from labuse.exports import etude_faisabilite as ef
    t = "dont 9 logements en combles — " + PHRASE + " (PLU art. 10.2 · p. 24)"
    assert "dont 9 logements en combles" in ef._combles_ligne({"combles": {"texte": t}})
    assert ef._combles_ligne({"combles": None}) == ""


@pytest.mark.reel
def test_bv220_dont_combles_ecran_et_pdf():
    os.environ["LABUSE_PDF_PROCESS_ISOLE"] = "0"
    from labuse.exports import etude_faisabilite as ef
    from labuse.implantation.service import etudier_payload
    from test_etude_formes_2 import BV220_MAX
    s = _session()
    try:
        p = etudier_payload(s, dict(BV220_MAX))
    finally:
        s.rollback(); s.close()
    sc = p["scenarios"][0]
    n = sum(sum(d["par_type"].values()) for d in sc["distribution_niveaux"] if d.get("combles"))
    assert n > 0 and sc["combles"]["logements"] == n
    assert f"dont {n} logements en combles" in sc["combles"]["texte"]
    assert p["capacite_maximale"]["combles"]["logements"] > 0
    html = ef.rendu_etude(p, genere_le="2026-12-02")["html"]
    assert "logements en combles" in html
    assert PHRASE in html or PHRASE.replace("'", "&#x27;") in html

