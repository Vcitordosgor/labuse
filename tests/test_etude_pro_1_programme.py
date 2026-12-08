"""ETUDE-PRO-1 (phase 2) — saisie du programme en pourcentages, Studio distinct du T1. Sans base."""
import pytest

from labuse.implantation.programme_maximum import repartir_total
from labuse.implantation.service import programme_depuis_repartition, valider_entree_etude


@pytest.mark.parametrize("parts, total, attendu", [
    ({"T2": 35, "T3": 46, "T4": 19}, 48, {"T2": 17, "T3": 22, "T4": 9}),
    ({"T2": 50, "T3": 50}, 7, {"T2": 3, "T3": 4}),   # égalité : le type le plus grand d'abord
    ({"Studio": 100}, 67, {"Studio": 67}),
    ({"T2": 33, "T3": 33, "T4": 34}, 1, {"T2": 0, "T3": 0, "T4": 1}),
])
def test_pourcentages_vers_nombres_entiers_somme_exacte(parts, total, attendu):
    nombres = repartir_total(parts, total)
    assert nombres == attendu
    assert sum(nombres.values()) == total


def test_total_donne_un_programme_saisi_avec_les_surfaces():
    prog, echo = programme_depuis_repartition({
        "mode": "repartition", "parts": {"T2": 75, "T3": 25}, "total": 32,
        "lignes": [{"type": "T2", "surface_m2": 46.6}, {"type": "T3", "surface_m2": 58.2}]})
    assert prog["mode"] == "saisi"
    assert prog["lignes"] == [{"type": "T2", "nombre": 24, "surface_m2": 46.6},
                              {"type": "T3", "nombre": 8, "surface_m2": 58.2}]
    assert echo == {"parts": {"T2": 75, "T3": 25}, "fixes": {}, "total": 32, "nombres": {"T2": 24, "T3": 8}}


def test_sans_total_cherche_le_maximum_dans_la_repartition():
    prog, echo = programme_depuis_repartition({"mode": "repartition", "parts": {"Studio": 100}, "total": None})
    assert prog["mode"] == "maximum" and prog["parts"] == {"Studio": 100} and prog["fixes"] == {}
    assert echo["total"] is None and echo["nombres"] is None


@pytest.mark.parametrize("programme", [
    {"mode": "repartition", "parts": {"T2": 60, "T3": 30}, "total": 10},      # somme ≠ 100
    {"mode": "repartition", "parts": {"T2": 100}, "total": 0},
    {"mode": "repartition", "parts": {"T2": 100}, "total": 12.5},
    {"mode": "repartition", "parts": {"T6": 100}, "total": 10},
])
def test_repartition_invalide_refusee_avant_calcul(programme):
    with pytest.raises(ValueError):
        valider_entree_etude({"idus": ["parcelle"], "programme": programme})


def test_studio_accepte_dans_une_recherche_du_maximum():
    valider_entree_etude({"idus": ["parcelle"], "programme": {
        "mode": "maximum", "parts": {"Studio": 60, "T2": 40}, "fixes": {}}})


def test_quantites_imposees_puis_pourcentages_sur_le_complement():
    prog, echo = programme_depuis_repartition({"mode": "repartition", "parts": {"T2": 100}, "fixes": {"T4": 3},
                                               "total": 10})
    assert echo["nombres"] == {"T4": 3, "T2": 7}
    with pytest.raises(ValueError):
        programme_depuis_repartition({"mode": "repartition", "parts": {"T2": 100}, "fixes": {"T4": 3}, "total": 2})
