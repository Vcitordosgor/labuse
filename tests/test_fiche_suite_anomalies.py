"""Régressions : type de pondération implicite et ancien instantané de viabilisation."""
from types import SimpleNamespace

import pytest

from labuse.faisabilite import bilan


@pytest.mark.parametrize("type_bien", ["appartement", "maison"])
def test_type_retenu_determine_les_poids_meme_sans_type_demande(monkeypatch, type_bien):
    # Un comparable proche cher et des comparables moins chers éloignés rendent
    # la médiane pondérée sensible au choix du noyau : le défaut ancien diverge ici.
    sales = [dict(prix=3000 + 10 * i, cat=type_bien, annee=bilan.annee_ref(),
                  dist=1100, vefa=False, surf=60, terr=300) for i in range(20)]
    sales.append(dict(prix=6750, cat=type_bien, annee=bilan.annee_ref(),
                      dist=25, vefa=False, surf=60, terr=300))
    monkeypatch.setattr(bilan, "_ventes_bati_dedup", lambda *a: (sales, 0))
    monkeypatch.setattr(bilan, "_surface_terrain_sujet", lambda *a: (None, 285))
    db = SimpleNamespace(execute=lambda *a, **k: SimpleNamespace(scalar=lambda: 1))
    implicite = bilan.sector_price(db, 1, None)
    explicite = bilan.sector_price(db, 1, None, type_prioritaire=type_bien)
    locale = bilan.reference_locale(db, "97415000BW2027", type_bien)
    assert implicite["median"] == explicite["median"] == round(locale["eur_m2"])
    assert implicite["q1"] == explicite["q1"]
    assert implicite["distribution"]["prix_retenu"]["median"] == implicite["median"]
    assert locale["distribution"]["methode"] == "quantiles simples non pondérés"
    assert locale["methode"] == "médiane pondérée"


def test_viabilisation_relit_les_signaux_et_ne_reutilise_pas_le_batch(monkeypatch):
    from labuse.api.app import _viabilisation_block
    from labuse.faisabilite import viabilisation_build as build

    sig = {"c100": 0, "c200": 0, "zone_fam": "N"}
    monkeypatch.setattr(build, "signaux_parcelle", lambda db, idu: dict(sig))
    monkeypatch.setattr(build, "ilot_s3renr_note", lambda db: None)
    monkeypatch.setattr(build, "solaire_note", lambda db, idu: {"note": "source solaire conservée"})
    avant = _viabilisation_block(None, "97415000BW2027")
    sig.update(c100=6, c200=6)
    apres = _viabilisation_block(None, "97415000BW2027")
    assert apres["score"] > avant["score"]
    assert apres["perimee"] is False
    assert apres["mode_calcul"] == "donnees_courantes"
    assert "6 permis" in apres["contributions"][0]["detail"]
    assert apres["solaire"] == avant["solaire"]
    assert "probabilité" in apres["disclaimer"].lower()


@pytest.mark.parametrize("niveau", ["memoire", "partage"])
def test_fiche_en_cache_actualise_la_viabilisation_sans_perdre_le_reste(monkeypatch, niveau):
    from collections import OrderedDict
    from labuse.api import app

    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)
    monkeypatch.setattr(app, "_fiche_version", lambda db: "version-test")
    monkeypatch.setattr(app, "_score_labuse_run", lambda: "score-test")
    db = SimpleNamespace(execute=lambda *a, **k: SimpleNamespace(scalar=lambda: "parcelle-test"))
    cache = {"idu": "test", "le_bien": {"nb_batiments": 2}, "viabilisation": {"perimee": True}}
    key = ("test", "run-test", "score-test", "version-test", "parcelle-test")
    monkeypatch.setattr(app, "_FICHE_CACHE", OrderedDict([(key, cache)]) if niveau == "memoire" else OrderedDict())
    monkeypatch.setattr(app, "_fiche_db_cle", lambda *a: "cle-test")
    monkeypatch.setattr(app, "_fiche_cache_db_get", lambda *a: cache)
    monkeypatch.setattr(app, "_viabilisation_block", lambda *a: {"perimee": False, "score": 45})
    result = app._fiche_servie(db, "test", "run-test")
    assert result["viabilisation"] == {"perimee": False, "score": 45}
    assert result["le_bien"] == cache["le_bien"]
    assert cache["viabilisation"]["perimee"] is True
