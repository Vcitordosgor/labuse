"""ETUDE-REPRISE-4, étape 11 — voie d'accès. (1) DH 232 : l'allée cadastrée (DH 17, traversée par la voirie
BD TOPO) n'était pas reconnue comme parcelle de voirie parce qu'un bâtiment riverain la touche d'un bord
(0 m² de recouvrement). (2) Sans aucune voie classée, l'Étude prenait TOUT le contour comme « voie supposée ».
(3) Le client est averti de ce que cela ferme. Rouges d'abord."""
from __future__ import annotations

import os
from types import SimpleNamespace

import pytest


def test_ce_que_ferme_sans_voie_suit_les_regles_servies():
    from labuse.implantation.controles import ce_que_ferme_sans_voie
    r = SimpleNamespace(implantation_limite={"limites_max": 1}, recul_voie_par_largeur={"x": 1},
                        prospect_chiffre={"voie": {"ligne_m": 4}})
    t = ce_que_ferme_sans_voie(r)
    assert t.startswith("Ce que cela ferme :")
    assert "limite séparative" in t and "largeur de la voie" in t and "prospect sur voie" in t
    t2 = ce_que_ferme_sans_voie(SimpleNamespace(implantation_limite=None, recul_voie_par_largeur=None,
                                                prospect_chiffre=None))
    assert "limite séparative" not in t2 and "prospect" not in t2 and "à compléter" in t2


def _session():
    url = os.environ.get("LABUSE_APP_DATABASE_URL") or os.environ.get("LABUSE_DATABASE_URL")
    if not url:
        pytest.skip("base applicative absente")
    from sqlalchemy.orm import sessionmaker
    from labuse.db import make_engine
    return sessionmaker(bind=make_engine(url=url), future=True)()


@pytest.mark.reel
def test_dh232_allee_cadastree_reconnue_comme_voie_etude_seule():
    from sqlalchemy import text
    from labuse.gabarit.limites import classify_parcel_limits
    from labuse.implantation import moteur as m
    from labuse.implantation.conventions import charger
    s = _session()
    try:
        pid = s.execute(text("SELECT id FROM parcels WHERE idu='97411000DH0232'")).scalar()
        if pid is None:
            pytest.skip("parcelle absente")
        # Gabarit (défaut inchangé) : pas de voie
        assert classify_parcel_limits(s, pid).has_voie is False
        # option Étude : l'allée DH 17 (bâti seulement en contact de bord) est une parcelle de voirie
        assert classify_parcel_limits(s, pid, bati_contact_tolere=True).has_voie is True
        t, _r, _z = m._charger(s, ["97411000DH0232"], None, charger(), avec_pente=False)
        assert t.has_voie and not t.voie_hypothese
    finally:
        s.rollback(); s.close()


def test_sans_voie_le_contour_est_decoupe_en_cotes():
    """Pur : un contour rendu d'un seul tenant est découpé en côtés (un voisin, une limite) ; l'accès supposé
    porte sur UN côté, pas sur tout le contour."""
    from shapely.geometry import box
    from labuse.implantation.terrain import _contour_segments, fusionner_limites
    a = box(0, 0, 40, 30)
    segs = _contour_segments(a)
    e, ty, cad = fusionner_limites(segs, ["rear"] * len(segs), [True] * len(segs), ["V1", "V2", "V3", "V4"])
    assert len(e) == 4 and max(g.length for g in e) == 40.0


def test_paire_face_a_face_la_plus_ecartee_est_essayee():
    """DH 232 (mesuré) : l'architecte pose la barre sur les limites ouest et est (≈ 55 m d'écart) ; seule la paire
    nord-sud (les deux plus longues) était essayée."""
    from shapely.geometry import LineString
    from labuse.implantation.moteur import variantes_mitoyennes
    t = SimpleNamespace(voie_edges=[LineString([(0, 0), (8, 0)])], voie_hypothese=False,
                        autres_edges=[LineString([(8, 0), (60, 0)]),       # sud 52 m
                                      LineString([(60, 0), (60, 20)]),     # est 20 m
                                      LineString([(60, 20), (0, 28)]),     # nord ≈ 60 m
                                      LineString([(0, 28), (0, 0)])],      # ouest 28 m
                        autres_types=["side", "rear", "rear", "side"], autres_cadastrales=[True] * 4,
                        limites_riveraines=())
    v = variantes_mitoyennes(t, {"limites_max": 2, "cotes": "toutes"})
    assert (2, 0) in v or (0, 2) in v          # nord-sud (les plus longues)
    assert (3, 1) in v or (1, 3) in v          # ouest-est (la plus écartée), chaque limite ≥ profondeur


def test_traversante_touche_les_deux_limites_sur_une_zone_non_rectangulaire():
    from shapely.geometry import LineString, Polygon, box
    from labuse.implantation.conventions import charger
    from labuse.implantation.geometrie import Frame, scene_depuis
    from labuse.implantation.moteur import _construire
    zone = Polygon([(0, 0), (50, 0), (50, 30), (6, 30), (0, 24)])      # coin coupé (accès)
    lim_o, lim_e = LineString([(0, 0), (0, 24)]), LineString([(50, 0), (50, 30)])
    t = SimpleNamespace(assiette=box(-1, -1, 51, 31), zone_implantation=zone, zone_morceaux=(),
                        voie_edges=[LineString([(0, 24), (6, 30)])], ppr_rouge=None,
                        autres_edges=[lim_o, lim_e], mitoyennes=(0, 1))
    sc = scene_depuis(t, Frame(ox=0.0, oy=0.0, angle_deg=0.0))
    sc.__dict__["terrain_etude"] = t
    assert _construire("traversante", sc, charger(), niveaux=2, fraction=1.0) > 0
    b = sc.of("batiment_emprise")[0].geom_local
    assert b.distance(lim_o) <= 0.7 and b.distance(lim_e) <= 0.7
