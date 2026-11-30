"""Recul sur voie selon la LARGEUR RÉELLE de la voie (décision du 30/11/2026, calibration partagée Gabarit/Étude).

Saint-Denis Ud.6 (p. 40) : voies ≥ 12 m → alignement ou 4 m ; < 12 m → 4 m minimum ; < 3,50 m → 3 m minimum.
Largeur inconnue → 4 m. Les zones de Saint-Denis à règle du même type sont lues de la même façon. Sans base.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest
import yaml
from shapely.geometry import LineString, box


def _voie(zone):
    from labuse.plu.destinations import regles_zone
    return regles_zone("97411", zone)["retraits"]["voie"]


def test_ud_largeur_inconnue_4m_et_table_par_largeur():
    from labuse.plu.largeur_voie import recul_selon_largeur
    v = _voie("Ud")
    assert v["min_m"] == 4
    t = v["par_largeur"]
    assert t["article"] == "Article Ud.6" and t["page_pdf"] == 40
    assert recul_selon_largeur(t, 3.0)[0] == 3
    assert recul_selon_largeur(t, 7.8)[0] == 4
    assert recul_selon_largeur(t, 15.0)[0] == 4
    assert recul_selon_largeur(t, None)[0] == 4
    assert "inconnue" in recul_selon_largeur(t, None)[1]


def test_udop_six_metres_au_dela_de_12():
    from labuse.plu.largeur_voie import recul_selon_largeur
    t = _voie("Udop")["par_largeur"]
    assert recul_selon_largeur(t, 15.0)[0] == 6
    assert recul_selon_largeur(t, 8.0)[0] == 4
    assert recul_selon_largeur(t, None)[0] == 4


def test_zones_saint_denis_du_meme_type_lues_de_la_meme_facon():
    """Toute zone de Saint-Denis dont l'article 6 distingue les voies de moins de 3,50 m porte la table par
    largeur (3 m sous 3,50 m) et sert 4 m quand la largeur est inconnue — plus de « 3 m » servi par défaut."""
    from pathlib import Path
    doc = yaml.safe_load((Path(__file__).parents[1] / "config/plu_destinations/97411_saint_denis.yaml").read_text())
    vues = 0
    for z, zv in doc["zones"].items():
        v = (((zv or {}).get("regles") or {}).get("retraits") or {}).get("voie") or {}
        texte = " ".join(str(v.get(k) or "") for k in ("formule", "citation", "note"))
        if "3,50 m" in texte or "voies étroites" in texte:
            vues += 1
            assert v.get("min_m") == 4, z
            tr = (v.get("par_largeur") or {}).get("tranches") or []
            assert tr and tr[0] == {"moins_de_m": 3.5, "recul_m": 3}, z
    assert vues >= 8


def test_largeur_mesuree_entre_la_limite_et_les_parcelles_d_en_face():
    from labuse.plu.largeur_voie import largeur_entre
    parcelle = box(0, 0, 20, 30)                        # voie au sud, y = 0
    en_face = box(-10, -50, 40, -7.6)                    # parcelles de l'autre côté : 7,60 m
    edge = LineString([(0, 0), (20, 0)])
    assert largeur_entre(edge, parcelle, en_face) == pytest.approx(7.6, abs=0.1)
    assert largeur_entre(edge, parcelle, box(-10, -100, 40, -60)) is None      # rien à moins de 40 m
    assert largeur_entre(edge, parcelle, box(-10, -5, 40, -0.2)) is None       # parcelle collée


def test_zone_etude_recul_par_limite_sur_voie():
    """L'Étude applique un recul PAR limite sur voie (deux voies de largeurs différentes)."""
    from labuse.implantation.terrain import _zone_brute
    t = SimpleNamespace(assiette=box(0, 0, 30, 30), voie_edges=[LineString([(0, 0), (30, 0)]),
                                                                 LineString([(0, 30), (30, 30)])],
                        autres_edges=[], inset_m=0.0, mitoyennes=(), ppr_rouge=None, prescriptions_geom=None)
    z = _zone_brute(t, recul_voie_m=[3.0, 4.0], reculs_autres=[])
    assert z.bounds == pytest.approx((0.0, 3.0, 30.0, 26.0))


def test_regles_etude_portent_la_table():
    from labuse.implantation.regles import charger
    assert charger("97411", "Ud").recul_voie_par_largeur["tranches"][0]["recul_m"] == 3
    assert charger("97409", "UC").recul_voie_par_largeur is None


def test_controle_reculs_dit_la_largeur_mesuree():
    from labuse.implantation.controles import controles_reglementaires  # noqa: F401
    from labuse.implantation.moteur import reculs_pour_hauteur
    regles = SimpleNamespace(recul_voie=SimpleNamespace(valeur=4.0), recul_separatives=SimpleNamespace(valeur=4.0),
                             prospect_chiffre={"voie": {"ligne_m": 10.0}, "separatives": {"fraction": 0.5, "min_m": 4.0}})
    t = SimpleNamespace(voie_edges=[LineString([(0, 0), (30, 0)]), LineString([(0, 30), (30, 30)])],
                        autres_edges=[], mitoyennes=(), recul_voie_aretes=(3.0, 4.0))
    rv, _ra = reculs_pour_hauteur(t, regles, 12.0)
    assert rv == [3.0, 4.0]
    rv, _ra = reculs_pour_hauteur(t, regles, 15.5)
    assert rv == [5.5, 5.5]


@pytest.mark.reel
def test_gabarit_recul_par_voie_mesuree_reel():
    """Sur des parcelles Ud réelles (lecture seule) : chaque limite sur voie porte le recul de SA largeur
    mesurée (3 m sous 3,50 m, 4 m sinon ou si inconnue) et le raccordement dit la largeur lue."""
    import os
    url = os.environ.get("LABUSE_APP_DATABASE_URL")
    if not url:
        pytest.skip("LABUSE_APP_DATABASE_URL absent")
    from sqlalchemy import create_engine, text
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import NullPool
    from labuse.gabarit.builder import build_gabarit_input
    eng = create_engine(url, poolclass=NullPool, connect_args={"options": "-c default_transaction_read_only=on"})
    s = sessionmaker(bind=eng, future=True)()
    try:
        idus = [r[0] for r in s.execute(text(
            "SELECT z.idu FROM parcel_zone_plu z JOIN parcels p ON p.idu = z.idu WHERE z.idu LIKE '97411%' "
            "AND z.zone_lib = 'Ud' AND p.surface_m2 BETWEEN 400 AND 2000 ORDER BY z.idu LIMIT 12"))]
        vus = 0
        for idu in idus:
            res = build_gabarit_input(s, idu)
            if res is None or res.blocking:
                continue
            routes = [sb.setbackM for sb in res.input.setbacks if sb.type == "road"]
            vl = (res.raccordement or {}).get("voies_largeur") or []
            assert len(vl) == len(routes)
            for v, r in zip(vl, routes):
                attendu = 4.0 if v["largeur_m"] is None or v["largeur_m"] >= 3.5 else 3.0
                assert r == attendu, (idu, v, r)
                vus += 1
        assert vus > 0
    finally:
        s.rollback(); s.close()
