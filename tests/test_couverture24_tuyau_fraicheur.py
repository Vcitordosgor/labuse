"""COUVERTURE-24 — `tuyau_subdivise` (lu par les aléas de la fiche) est suivi par le contrôle de fraîcheur et
reconstruit par le geste unique `labuse rebuild`.

Cas réel (01/12/2026) : après le chargement de l'aléa mouvement de terrain de Saint-Denis (17 zones), la fiche
de 97411000AI0197 (aléa fort sur 17,8 % de la parcelle) n'affichait AUCUN aléa : `servitudes.aleas_parcelle`
lit `tuyau_subdivise`, que `labuse rebuild` ne reconstruisait pas (geste manuel VITESSE-PROD-1 G2).
"""
from __future__ import annotations

import inspect
import os

import pytest


def test_le_controle_et_le_geste_couvrent_tuyau_subdivise():
    from labuse import fraicheur_caches as F
    src_etat = inspect.getsource(F.etat)
    assert "_etat_tuyau_subdivise(db)" in src_etat
    src_geste = inspect.getsource(F.rebuild_tout)
    assert "build_tuyau_subdivise(db)" in src_geste and "_etat_tuyau_subdivise(db)" in src_geste
    from labuse.api import couches_tuyau as C
    assert "tuyau_subdivise_meta" in inspect.getsource(C.build_tuyau_subdivise)


def test_la_meta_est_une_table_declaree():
    from labuse.registre.tables import tables_carte
    assert "tuyau_subdivise_meta" in tables_carte()


@pytest.mark.local
@pytest.mark.reel
def test_cle_coherente_sur_la_base():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from labuse.fraicheur_caches import _etat_tuyau_subdivise
    url = os.environ.get("LABUSE_APP_DATABASE_URL")
    if not url:
        pytest.skip("LABUSE_APP_DATABASE_URL absent")
    with Session(create_engine(url)) as s:
        e = _etat_tuyau_subdivise(s)
    assert e["cle_attendue"].startswith("n="), e
    # périmé ⇔ la clé enregistrée diffère de l'état courant de spatial_layers
    assert e["perime"] == (e["cle_reelle"] != e["cle_attendue"]), e
