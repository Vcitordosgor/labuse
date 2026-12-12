"""Recette du scénario de l’estimateur, indépendante de la base."""
import pytest

from labuse.exports.blocs.annonce import _valeur_indicative, _ventes_ecran, _prix_demandes
from labuse.pige.api import figer_estimation, ouvrir_estimation


def test_export_fige_identite_prix_et_signature():
    rapport = {"idu": "A", "estimation": {"valeur_eur": 534000}}
    scenario = figer_estimation(rapport)
    rapport["estimation"]["valeur_eur"] = 1
    assert ouvrir_estimation(scenario, "A")["estimation"]["valeur_eur"] == 534000
    for jeton, idu in [(scenario, "B"), (scenario + "A", "A")]:
        with pytest.raises(ValueError):
            ouvrir_estimation(jeton, idu)


def test_pdf_bandes_net_et_selection_visibles():
    est = dict(libelle_valeur="Valeur estimée", honoraires=100.25,
               valeur_indicative=dict(surface_m2=40, valeur_eur=120000),
               fourchettes=[dict(nom=n, basse=80, haute=130) for n in ("1 fois sur 2", "3 fois sur 4")])
    rendu = _valeur_indicative(est)
    for t in ("Valeur estimée", "1 fois sur 2", "3 fois sur 4", "Net vendeur", "119 899,75", "100,25"):
        assert t in rendu
    ventes = [dict(id=f"acte-{i}", distance_m=i, ecartee=i == 9) for i in reversed(range(10))]
    rendu = _ventes_ecran(dict(ventes_ecran=ventes))
    assert rendu.index("acte-0") < rendu.index("acte-7") < rendu.index("Autres ventes écartées")
    assert "acte-8" not in rendu and "acte-9" in rendu
    assert "acte-8" in _ventes_ecran(dict(ventes_ecran=ventes, toutes_ventes=True))
    assert "Prix demandés" in _prix_demandes({"biens": [{"type": "Maison", "prix_affiche_eur": 300000}]})
