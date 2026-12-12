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


@pytest.mark.parametrize("date_iso,multi,nature,phrase,mot", [
    ("2025-01-10", False, "maison", "+26,5 %", "Moyenne"),
    ("2021-12-12", False, "maison", None, "Élevée"),
    ("2027-01-01", False, "maison", None, "Élevée"),
    ("2025-01-10", True, "appartement", "lot de l’immeuble", "Élevée"),
])
def test_derniere_vente_date_identite_et_plafond(date_iso, multi, nature, phrase, mot):
    from datetime import date
    from labuse.pige.estimer3 import _comparer_derniere_vente
    est = dict(valeur_eur=534000, fiabilite_mot="Élevée", multi_logement=multi,
               fourchettes=[dict(nom="1 fois sur 2", basse=450000, haute=610000)])
    vente = dict(date_iso=date_iso, nature=nature, prix_eur=422000)
    _comparer_derniere_vente(dict(estimation=est, derniere_vente=vente, type_bien=nature), date(2026, 12, 12))
    assert est["valeur_eur"] == 534000 and est["fiabilite_mot"] == mot
    if phrase:
        assert phrase in vente["comparaison"]
    else:
        assert "comparaison" not in vente


def test_radar_vide_et_surface_du_terrain_imprimes():
    assert "Aucune annonce comparable" in _prix_demandes({"biens": []})
    html = _prix_demandes({"biens": [dict(type="Terrain", surface_m2=9, terrain_m2=300,
                                          prix_affiche_eur=100000, observation="2026-10-29")]})
    assert "300 m²" in html and "9 m²" not in html and "Relevé le 2026-10-29" in html


def test_mesures_terrain_et_capacite_ne_se_confondent_pas():
    from labuse.pige.estimer3 import _lecture_surfaces
    assert _lecture_surfaces({}) is None
    lecture = _lecture_surfaces(dict(contenance_m2=1567, surface_dessin_m2=1625,
                                     potentiel_a_batir=dict(sdp_restante_m2=0)))
    assert "1 567 m²" in lecture and "1 625 m²" in lecture
    assert "0 m² dans le scénario à bâti conservé" in lecture


def test_dossier_presente_prix_et_declarations_avant_les_cartes():
    from labuse.exports.blocs.annonce import rendu_parcelle
    est = dict(median=2000, libelle_valeur="Valeur estimée",
               valeur_indicative=dict(surface_m2=58, valeur_eur=116000, eur_m2=2000))
    rendu = rendu_parcelle(dict(estimation=est, lot="<Lot A>", surface_documentee=58,
                                source_surface="Mesurage <fourni>"), plan_ortho_html="CARTE")
    assert rendu.index("116 000") < rendu.index("Prix estimé au m²") < rendu.index("CARTE")
    assert rendu.index("&lt;Lot A&gt;") < rendu.index("CARTE")
    assert "Mesurage &lt;fourni&gt;" in rendu
    assert "Source à confirmer" in rendu_parcelle(dict(estimation=est, surface_documentee=58))


def test_cache_comparables_dure_apres_la_lecture(monkeypatch):
    from unittest.mock import Mock
    from labuse.pige import estimer3
    horloge = iter((0, 40, 41))
    monkeypatch.setattr(estimer3.time, "monotonic", lambda: next(horloge))
    monkeypatch.setattr(estimer3, "_POOL_CACHE", {})
    db = Mock()
    db.execute.return_value.mappings.return_value.all.return_value = []
    for _ in range(2):
        estimer3._pool_comparables(db, "test", "97411")
    assert db.execute.call_count == 1


def test_pdf_explique_le_total_masque_pour_surface_inconnue():
    from labuse.exports.blocs.annonce import _estimation
    rendu = _estimation(dict(median=3821, total_masque=True))
    assert "Surface habitable à confirmer" in rendu and "montant fiable" in rendu
