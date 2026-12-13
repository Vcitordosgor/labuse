"""ETUDE-FORMES-4 — grand terrain (arrêt clair et déterministe) ; ligne « À vérifier » accès des secours (3e famille B)."""
from __future__ import annotations

import os

import pytest

LIGNE_SECOURS = ("À vérifier : accès aux escaliers à moins de 50 m d'une voie praticable par les secours "
                 "(arrêté du 31/01/1986, art. 3)")


def test_ligne_secours_en_3e_famille_seulement():
    from types import SimpleNamespace
    from labuse.implantation.service import a_verifier_secours

    def sc(niveaux, combles=False):
        dist = [{"niveau": 0, "par_type": {"T2": 4}}] + ([{"niveau": niveaux, "par_type": {"T1": 2}, "combles": True}]
                                                       if combles else [])
        return SimpleNamespace(niveaux=niveaux, capacite=SimpleNamespace(distribution_niveaux=dist))
    assert a_verifier_secours(sc(4)) is None                 # R+3 : 2e famille
    assert a_verifier_secours(sc(5)) == LIGNE_SECOURS        # R+4 : 3e famille
    assert a_verifier_secours(sc(4, combles=True)) == LIGNE_SECOURS


def test_pdf_porte_la_ligne_secours():
    from labuse.exports import etude_faisabilite as ef
    import html
    assert html.unescape(ef._secours_ligne({"a_verifier_secours": LIGNE_SECOURS})).count(LIGNE_SECOURS) == 1
    assert LIGNE_SECOURS.split(" d'")[0] in ef._secours_ligne({"a_verifier_secours": LIGNE_SECOURS})
    assert ef._secours_ligne({}) == ""


# ---------------------------------------------------------------------------------------------------------------
# Point 1 — grand terrain. Mesuré : 97415000AB0899 (38 ha) 403 s ; DK1169 (35 ha) erreur brute après 621 s ;
# BA0385 (32 ha) erreur brute après 883 s. Le refus est décidé par la SURFACE de l'assiette (connue avant tout calcul,
# donc identique d'un lancement à l'autre), jamais par le temps : message clair, aucun résultat partiel.

MESSAGE = ("Terrain de plus de 5 hectares : l'étude automatique n'est pas encore disponible pour cette "
           "surface")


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
        assert p["message"] == MESSAGE and p["motif_hors_perimetre"] == "terrain_trop_grand"
        assert p["scenarios"] == [] and p["capacite_maximale"] is None
        vus.append(p["message"])
    assert vus[0] == vus[1]


def test_pdf_grand_terrain_dit_le_message_et_pas_le_motif_de_la_fiche():
    import html
    from labuse.exports.etude_faisabilite import note_hors_perimetre
    n = note_hors_perimetre("terrain_trop_grand", MESSAGE)
    assert "fiche" not in n and "refus d'urbanisme" in n


@pytest.mark.reel
def test_pdf_grand_terrain_porte_le_message():
    import html
    os.environ["LABUSE_PDF_PROCESS_ISOLE"] = "0"
    from labuse.exports import etude_faisabilite as ef
    from labuse.implantation.service import etudier_payload
    s = _session()
    try:
        p = etudier_payload(s, {"idus": ["97415000AB0899"], "type_projet": "collectif"})
    finally:
        s.rollback(); s.close()
    h = html.unescape(ef.rendu_hors_perimetre(p, genere_le="2026-12-02")["html"])
    assert MESSAGE in h


def test_plage_des_grandes_assiettes():
    from labuse.implantation.service import terrain_trop_grand
    assert not terrain_trop_grand(10_001)
    assert not terrain_trop_grand(50_000)
    assert terrain_trop_grand(50_001)
