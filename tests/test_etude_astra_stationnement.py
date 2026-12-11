"""Confrontation au règlement. Un témoin par commune, sans accès à la base."""
from types import SimpleNamespace

import pytest

from labuse.implantation.conventions import charger as conventions
from labuse.implantation.regles import charger
from labuse.implantation.service import _besoin_saisi


def logements(n, pieces=2, surface=56):
    return [SimpleNamespace(pieces=pieces, surface_m2=surface)] * n


# Dix T2 de 56 m², SDP d'opération imposée à 560 m² pour tester les tranches.
# Nombre sur le terrain, hors places sur voie publique. Pages physiques du PDF GPU.
@pytest.mark.parametrize("commune,zone,page,attendu", [
    (1, "Ua", 17, 16), (2, "Ua", 22, 10), (3, "Ua", 27, 22),
    (4, "UA", 22, 10), (5, "UB", 31, 10), (6, "Ua", 103, 15),
    (7, "Ua", 30, 9), (8, "UA", 21, 22), (9, "UC", 42, 15),
    (10, "Ua", 17, 12), (11, "Ui", 19, 10), (12, "U1", 25, 10),
    (13, "UA", 13, 10), (14, "UC", 52, 20), (15, "U3c", 120, 22),
    (16, "Ucv", 72, 7), (17, "U", None, None), (18, "UA", 26, 10),
    (19, "Ua", 17, 15), (20, "UA", 17, 20), (21, "UA", 18, 20),
    (22, "Ua", 22, 15), (23, "Ua", 22, 16), (24, "Ua", 28, 15),
])
def test_bareme_commune(commune, zone, page, attendu):
    b = charger(f"974{commune:02}", zone).stationnement
    assert b.page_pdf == page
    ex = b.exiger(logements(10), sdp_total=560)
    if attendu is None:
        assert ex is None
    else:
        assert ex.couvert and ex.places == attendu and b.article and b.citation


@pytest.mark.parametrize("n,visiteurs", [(5, 0), (6, 1), (10, 2), (26, 5), (32, 6)])
def test_u3c_visiteurs_arrondis_en_fin_de_calcul(n, visiteurs):
    b = charger("97415", "U3c").stationnement
    ex = b.exiger(logements(n))
    assert ex.places_visiteurs == visiteurs
    assert ex.places == 2 * n + visiteurs
    assert b.page_arrondi == 122
    assert b.exiger(logements(n), destination="etudiant").places_visiteurs == 0


def test_trois_bassins_plafond_du_collectif():
    b = charger("97423", "Ua").stationnement
    assert b.exiger(logements(10, surface=115), sdp_total=1150).places == 20


def test_saisie_et_dessin_etang_sale():
    b = charger("97404", "UA").stationnement
    programme = {"mode": "saisi", "lignes": [
        {"type": "T2", "nombre": 12, "surface_m2": 56},
        {"type": "T3", "nombre": 4, "surface_m2": 70},
        {"type": "T4", "nombre": 3, "surface_m2": 80},
    ]}
    besoin = _besoin_saisi(b, conventions(), programme, "collectif")
    assert besoin["places"] == 22 and besoin["page_arrondi"] == 22
    assert b.exiger(logements(12) + logements(4, 3) + logements(3, 4)).places == 22
    assert _besoin_saisi(charger("97416", "Ucv").stationnement, conventions(),
                         programme, "collectif") is None


def test_aide_saint_paul_total_non_certifie_et_composantes_conservees():
    b = charger("97415", "U3c").stationnement
    ex = b.exiger(logements(26), destination="social")
    assert (ex.places_residents, ex.places_visiteurs) == (26, 2)
    assert not ex.couvert and "L. 151-35" in ex.details["reserve"]
    assert _besoin_saisi(b, conventions(), {"mode": "saisi", "lignes": [
        {"type": "T2", "nombre": 26, "surface_m2": 56}]}, "social")["places"] is None


def test_sainte_marie_operation_d_un_seul_logement():
    b = charger("97418", "UA").stationnement
    assert b.exiger(logements(1, surface=100)).places == 2
    assert b.exiger(logements(1, surface=99)).places == 1
    assert b.exiger(logements(2, surface=100)).places == 3


def test_arrondi_introuvable_pas_de_total_presente_comme_certain():
    b = charger("97424", "Ua").stationnement
    ex = b.exiger(logements(3))
    assert not ex.couvert and "4 ou 5" in ex.details["reserve"]
    assert b.exiger(logements(4)).couvert
    b = charger("97414", "UC").stationnement
    ex = b.exiger(logements(21), destination="social")
    assert ex.couvert and ex.places == 21
    assert "10 ou 11" in ex.conditions[-1]


def test_reduction_du_plan_conserve_les_deux_moities_du_duplex():
    from shapely.geometry import box
    from labuse.implantation.service import _modules_retenus
    modules = [SimpleNamespace(ref="A", niveau=n, geom_local=box(x, 0, x + 1, 4))
               for n, x in [(0, 0), (0, 1), (1, 1), (1, 0)]]
    assert _modules_retenus(modules, 1, True) == [modules[0], modules[3]]
    assert not _modules_retenus(modules[:2], 1, True)
    assert _modules_retenus(modules, 1, False) == [modules[0]]
