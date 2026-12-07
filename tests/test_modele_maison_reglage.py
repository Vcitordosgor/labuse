"""ESTIMATEUR-FIX-1 — le modèle maison derrière LABUSE_MODELE_MAISON, et son repli.

  · PUR (aucune base) : réglage absent = désactivé ; désactivé, le modèle n'est jamais importé ; en
    panne (import, fichier absent, erreur de calcul) le rapport de la méthode actuelle revient intact
    avec une note ; terrains et appartements n'y touchent jamais.
  · RÉEL (marqueur `reel`) : réglage absent, les maisons ont EXACTEMENT les chiffres de main (témoins
    relevés en exécutant le code de main sur la base locale le 06/12/2026, mêmes fiches).
"""
from __future__ import annotations

import copy
import os
import sys

import pytest

from labuse.config import get_settings
from labuse.pige import estimer3 as E3


@pytest.fixture
def reglage(monkeypatch):
    """Pose (ou retire) LABUSE_MODELE_MAISON et invalide le cache des réglages."""
    def poser(valeur: str | None):
        if valeur is None:
            monkeypatch.delenv("LABUSE_MODELE_MAISON", raising=False)
        else:
            monkeypatch.setenv("LABUSE_MODELE_MAISON", valeur)
        get_settings.cache_clear()
    yield poser
    get_settings.cache_clear()


def _rapport(type_bien="maison"):
    return {"idu": "97411000XX0001", "type_bien": type_bien, "commune": "Saint-Denis",
            "estimation": {"valeur_eur": 300000, "valeur_basse": 240000, "valeur_haute": 360000,
                           "eur_m2": 3000, "surface_utilisee_m2": 100, "surface_connue": True,
                           "n_comparables": 20, "radius_m": 500, "methode_prix": "semblable",
                           "multi_logement": False},
            "ventes_retenues": [{"id": "m1", "ecartee": False}], "precision_par_niveau": {}}


@pytest.fixture
def calcul_fige(monkeypatch):
    """Remplace le calcul en base par un rapport figé ; garde la trace de l'argument maison_main."""
    appels = {}

    def faux(db, idu, fiche, **kw):
        appels.update(kw)
        return _rapport(faux.type_bien)
    faux.type_bien = "maison"
    monkeypatch.setattr(E3, "_calcul_rapport3", faux)
    return faux, appels


def _modele_empoisonne(monkeypatch):
    """Tout import de labuse.pige.modele_maison lève ImportError (comme scikit-learn absent)."""
    monkeypatch.setitem(sys.modules, "labuse.pige.modele_maison", None)


def test_reglage_absent_vaut_desactive(reglage):
    reglage(None)
    assert E3.modele_maison_actif() is False
    reglage("1")
    assert E3.modele_maison_actif() is True
    reglage("0")
    assert E3.modele_maison_actif() is False


def test_desactive_le_modele_n_est_jamais_importe(reglage, calcul_fige, monkeypatch):
    reglage(None)
    _modele_empoisonne(monkeypatch)
    faux, appels = calcul_fige
    rep = E3.rapport3(None, "97411000XX0001", {})
    attendu = _rapport()["estimation"]
    assert appels["maison_main"] is True, "les maisons doivent passer par le calcul de main"
    assert {k: rep["estimation"][k] for k in attendu} == attendu
    assert "modele_note" not in rep["estimation"]
    assert rep["estimation"]["methode_prix"] == "semblable"


@pytest.mark.parametrize("panne", ["import", "fichier", "calcul"])
def test_panne_du_modele_repli_avec_note(reglage, calcul_fige, monkeypatch, tmp_path, panne):
    reglage("1")
    if panne == "import":
        _modele_empoisonne(monkeypatch)
    else:
        pytest.importorskip("sklearn")
        from labuse.pige import modele_maison as MM
        if panne == "fichier":
            MM.donnees.cache_clear()
            monkeypatch.setattr(MM, "DOSSIER", tmp_path / "absent")
        else:
            def boum(*a, **k):
                raise RuntimeError("panne du modèle")
            monkeypatch.setattr(MM, "calculer", boum)
    rep = E3.rapport3(None, "97411000XX0001", {})
    attendu = _rapport()["estimation"]
    assert {k: rep["estimation"][k] for k in attendu} == attendu, "le prix de la méthode actuelle reste servi"
    assert rep["estimation"]["modele_note"] == E3.NOTE_REPLI_MODELE
    assert rep["ventes_retenues"] == _rapport()["ventes_retenues"]


def test_panne_partielle_ne_laisse_aucun_chiffre_du_modele(reglage, calcul_fige, monkeypatch):
    """Une panne APRÈS que le modèle a commencé à écrire ne laisse rien de lui dans le rapport servi."""
    reglage("1")
    pytest.importorskip("sklearn")
    from labuse.pige import modele_maison as MM

    def moitie(rapport, idu, exclusions):
        rapport["estimation"]["valeur_eur"] = 1
        raise ValueError("au milieu")
    monkeypatch.setattr(MM, "appliquer", moitie)
    rep = E3.rapport3(None, "97411000XX0001", {})
    assert rep["estimation"]["valeur_eur"] == 300000
    assert rep["estimation"]["modele_note"] == E3.NOTE_REPLI_MODELE


@pytest.mark.parametrize("type_bien", ["terrain", "appartement"])
def test_terrains_et_appartements_ignorent_le_modele(reglage, calcul_fige, monkeypatch, type_bien):
    reglage("1")
    _modele_empoisonne(monkeypatch)          # tout import du modèle échouerait
    faux, _ = calcul_fige
    faux.type_bien = type_bien
    rep = E3.rapport3(None, "97411000XX0001", {})
    assert rep["type_bien"] == type_bien
    assert "modele_note" not in rep["estimation"], "le modèle n'a même pas été tenté"
    assert rep["estimation"]["valeur_eur"] == 300000


# ══════════════════════════════════════════════════════════════════════════════════════════════════
#  RÉEL — réglage absent : les maisons gardent les chiffres de main
# ══════════════════════════════════════════════════════════════════════════════════════════════════
# (valeur, basse, haute, €/m², n comparables, méthode, nb ventes retenues) relevés sur main ab914ab45.
TEMOINS_MAIN = {
    ("97401000AS1131", None): (620000, 471000, 769000, 3714, 35, "semblable", 12),
    ("97401000AS1131", 95): (362000, 275000, 449000, 3811, 35, "semblable", 12),
    ("97411000EK0271", None): (310000, 223000, 397000, 3737, 62, "secteur", 12),
    ("97406000AP0335", None): (590000, 413000, 767000, 2202, 10, "secteur", 10),
}


@pytest.fixture(scope="module")
def db():
    from sqlalchemy import create_engine, text
    from sqlalchemy.orm import Session
    url = os.environ.get("LABUSE_REEL_DATABASE_URL") or os.environ.get("LABUSE_DATABASE_URL")
    if not url:
        pytest.skip("LABUSE_REEL_DATABASE_URL non défini (recette réelle)")
    eng = create_engine(url, connect_args={"options": "-c statement_timeout=60000"})
    conn = eng.connect()
    trans = conn.begin()
    sess = Session(bind=conn)
    try:
        if sess.execute(text("SELECT to_regclass('dvf_mutations_parcelle')")).scalar() is None:
            pytest.skip("DVF absent")
        yield sess
    finally:
        sess.close()
        trans.rollback()
        conn.close()
        eng.dispose()


@pytest.mark.reel
def test_desactive_maisons_identiques_a_main(db, reglage):
    from labuse.api.app import parcel_fiche
    reglage(None)
    fiches = {}
    for (idu, surface), attendu in TEMOINS_MAIN.items():
        fiche = fiches.setdefault(idu, parcel_fiche(idu, db=db))
        rep = E3.rapport3(db, idu, copy.deepcopy(fiche), surface_hab=surface)
        e = rep["estimation"]
        obtenu = (e["valeur_eur"], e["valeur_basse"], e["valeur_haute"], e["eur_m2"], e["n_comparables"],
                  e["methode_prix"], len(rep["ventes_retenues"]))
        assert rep["type_bien"] == "maison"
        assert obtenu == attendu, f"{idu} surface={surface} : {obtenu} ≠ main {attendu}"
        assert "modele_version" not in e
