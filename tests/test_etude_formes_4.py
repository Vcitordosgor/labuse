"""ETUDE-FORMES-4 — grand terrain (arrêt clair et déterministe) ; ligne « À vérifier » accès des secours (3e famille B)."""
from __future__ import annotations

import os

import pytest

LIGNE_SECOURS = ("À vérifier : accès aux escaliers à moins de 50 m d'une voie praticable par les secours "
                 "(arrêté du 31/01/1986, art. 3)")


# ---------------------------------------------------------------------------------------------------------------
# Point 1 — grand terrain. Mesuré : 97415000AB0899 (38 ha) 403 s ; DK1169 (35 ha) erreur brute après 621 s ;
# BA0385 (32 ha) erreur brute après 883 s. Le refus est décidé par la SURFACE de l'assiette (connue avant tout calcul,
# donc identique d'un lancement à l'autre), jamais par le temps : message clair, aucun résultat partiel.

MESSAGE = "Terrain trop grand pour l'étude automatique"


def _session():
    url = os.environ.get("LABUSE_APP_DATABASE_URL") or os.environ.get("LABUSE_DATABASE_URL")
    if not url:
        pytest.skip("base applicative absente")
    from sqlalchemy.orm import sessionmaker
    from labuse.db import make_engine
    return sessionmaker(bind=make_engine(url=url), future=True)()


def test_seuil_de_surface_deterministe():
    from labuse.implantation.service import SURFACE_MAX_ETUDE_AUTO_M2, terrain_trop_grand
    assert not terrain_trop_grand(SURFACE_MAX_ETUDE_AUTO_M2)
    assert terrain_trop_grand(SURFACE_MAX_ETUDE_AUTO_M2 + 1)


@pytest.mark.reel
def test_grand_terrain_refuse_vite_et_clairement():
    import time
    from labuse.implantation.service import etudier_payload
    req = {"idus": ["97415000AB0899"], "type_projet": "collectif", "stationnement": "aerien",
           "programme": {"mode": "maximum", "parts": {"T1": 0, "T2": 50, "T3": 35, "T4": 15},
                         "fixes": {"T1": 0, "T2": 0, "T3": 0, "T4": 0}}}
    vus = []
    for _ in range(2):
        s = _session()
        t0 = time.monotonic()
        try:
            p = etudier_payload(s, dict(req))
        finally:
            s.rollback(); s.close()
        assert time.monotonic() - t0 < 30
        assert p["message"].startswith(MESSAGE) and p["motif_hors_perimetre"] == "terrain_trop_grand"
        assert p["scenarios"] == [] and p["capacite_maximale"] is None
        vus.append(p["message"])
    assert vus[0] == vus[1]
