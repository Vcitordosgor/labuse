"""COCORICO-3 lot 1 — outil « ERP · état des risques » (Géorisques).

Logique PURE : la liste des risques est servie TELLE QUELLE (libellés + statuts Géorisques,
présent/absent), aucun risque ajouté, aucun verdict déduit ; le robinet/chiffre est au registre."""
from labuse.api.erp import _liste, _url_officielle


def test_liste_sert_les_libelles_tels_quels():
    bloc = {
        "inondation": {"present": True, "libelle": "Inondation",
                       "libelleStatutCommune": "Risque Existant",
                       "libelleStatutAdresse": "Risque non Connu", "specifique": None},
        "avalanche": {"present": False, "libelle": "Avalanche",
                      "libelleStatutCommune": None, "libelleStatutAdresse": None, "specifique": None},
    }
    out = _liste(bloc)
    assert [r["cle"] for r in out] == ["inondation", "avalanche"]   # ordre Géorisques conservé
    assert out[0] == {"cle": "inondation", "present": True, "libelle": "Inondation",
                      "statut_commune": "Risque Existant", "statut_adresse": "Risque non Connu"}
    assert out[1]["present"] is False and out[1]["libelle"] == "Avalanche"


def test_liste_vide_si_bloc_vide():
    assert _liste({}) == [] and _liste(None) == []


def test_url_officielle_porte_lat_lon_insee():
    u = _url_officielle(-20.9, 55.29, "97407")
    assert u.startswith("https://www.georisques.gouv.fr/") and "codeInsee=97407" in u
    assert "lon=55.29" in u and "lat=-20.9" in u


def test_robinet_et_chiffre_au_registre():
    from labuse import registre
    assert "outil_erp" in registre.ROBINETS
    assert registre.ROBINETS["outil_erp"].chiffres == ("erp_etat_risques",)
    assert "erp_etat_risques" in registre.CHIFFRES
    # le registre reste intègre (le chiffre est servi, réservoir déclaré)
    assert registre.verifier() == [] or all("erp" not in p for p in registre.verifier())


def test_verrou_module_erp_mappe():
    from labuse.circuit_verrous import OUTIL_ROBINET_MENU
    assert OUTIL_ROBINET_MENU.get("erp") == "outil_erp"
