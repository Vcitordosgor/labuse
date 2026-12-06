import pytest


@pytest.mark.parametrize(("brut", "affiche"), [(181090.5, "181 091 €"), (185092.5, "185 093 €"), (-2.5, "-3 €")])
def test_arrondi_euro(brut, affiche):
    from labuse.bilan.pdf import _eur
    assert _eur(brut) == affiche


@pytest.mark.parametrize("champ", ["suv", "lots"])
def test_produit_negatif(champ):
    from pydantic import ValidationError
    from labuse.api.bilan import ProduitIn
    with pytest.raises(ValidationError) as erreur:
        ProduitIn(**{champ: -1})
    assert erreur.value.errors()[0]["loc"] == (champ,)
    assert getattr(ProduitIn(**{champ: 0}), champ) == 0



def test_panne_taux_secteur(monkeypatch):
    from unittest.mock import MagicMock
    from labuse import taxe_amenagement as taxe
    db = MagicMock()
    db.execute.side_effect = RuntimeError("secteur indisponible")
    monkeypatch.setattr(taxe, "taux_communal_public", lambda *a, **k: {"part_communale_pct": 5})
    taux = taxe.taux_parcelle(db, "97415000AB0001")
    assert taux["part_communale_pct"] is None
    assert "taux à vérifier" in taux["millesime"].lower()



def test_panne_mixite_journalisee(monkeypatch, caplog):
    from unittest.mock import MagicMock
    from labuse.api import bilan
    from labuse.bilan.moteur import EntreesBilan
    db = MagicMock()
    db.execute.side_effect = RuntimeError("lecture interrompue")
    monkeypatch.setattr(bilan, "_entrees_servies", lambda *a: (EntreesBilan(), None))
    resultat = bilan.calculer_bilan("97415000AB0001", bilan.CalculIn(), db)
    assert "vérification indisponible" in resultat["mixite"]["note"].lower()
    assert any(r.exc_info and "mixité" in r.message.lower() for r in caplog.records)



@pytest.mark.parametrize("zone", ["1AUm", "2AUc", "AUc"])
def test_dossier_zone_phasee(zone):
    from labuse.exports.robinet_fiche import _famille_zone
    assert _famille_zone(zone) == "AU"



def test_commune_inconnue_404():
    from fastapi import HTTPException
    from labuse.api.app import commune_contexte
    with pytest.raises(HTTPException) as exc:
        commune_contexte("Commune fictive", None)
    assert exc.value.status_code == 404 and "Commune fictive" in exc.value.detail

def test_commune_reconnue_avec_apostrophe_typographique(monkeypatch):
    from unittest.mock import MagicMock
    from labuse.api import app
    db = MagicMock()
    db.execute.return_value.mappings.return_value.first.return_value = None
    monkeypatch.setattr(app, "_ensure_contexte_cache", lambda db: None)
    monkeypatch.setattr("labuse.fraicheur_caches.empreinte_attendue", lambda db: "")
    monkeypatch.setattr(app, "_compute_commune_contexte", lambda db, nom: {"commune": nom})
    assert app.commune_contexte("L’Étang-Salé", db)["commune"] == "L'Étang-Salé"
