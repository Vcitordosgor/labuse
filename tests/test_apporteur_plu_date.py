"""EXPORTS-FIX-4 (A1) — la date imprimée par l'Apporteur est la date d'APPROBATION du PLU (Sudocuh), la
même que le Dossier ; la date du Géoportail (`horizon`) n'est qu'une date d'ENREGISTREMENT, dite comme
telle en repli (revient sur CHIRURGICAL-FIX-1 LOT F E7 : l'Apporteur affichait 27/05/2023 et 17/12/2025,
dates d'enregistrement, là où le Dossier donnait les vraies approbations 29/05/2013 et 27/09/2012)."""
from labuse.exports.blocs.apporteur import _coup_d_oeil
from labuse.registre.valeur import Valeur


def _v(x):
    return Valeur(valeur=x, chiffre_id="t", version_def="t", run=None)


def _valeurs(statut_plu):
    return {
        "surface_parcelle_m2": _v(1703),
        "zone_plu_famille": _v("U"),
        "reglement_plu_bloc": _v({"zones": [{"zone": "Ud", "libelle": "urbaine"}]}),
        "statut_plu": _v(statut_plu),
    }


def test_apporteur_prend_la_date_d_approbation_comme_le_dossier():
    statut = {"horizon": "2025-12-17", "approbation_sudocuh": "2012-09-27",
              "libelle": "PLU approuvé le 2025-12-17"}
    html = _coup_d_oeil(_valeurs(statut), ctx={})
    assert "PLU approuvé le 27/09/2012" in html      # la date d'approbation (= Dossier)
    assert "17/12/2025" not in html                  # jamais la date d'enregistrement présentée en approbation
    assert "servie" not in html


def test_apporteur_repli_geoportail_dit_comme_enregistrement():
    statut = {"horizon": "2023-05-27", "libelle": "PLU"}
    html = _coup_d_oeil(_valeurs(statut), ctx={})
    assert "PLU enregistré au Géoportail" in html and "27/05/2023" in html and "approuvé" not in html
