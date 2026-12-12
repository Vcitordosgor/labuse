from copy import deepcopy
from decimal import Decimal
import pytest
from pydantic import ValidationError

from labuse.implantation.economie_etude import chiffrer
from labuse.exports.etude_decision import rendu_decision


def dossier():
    rev = "ER-" + "0" * 32
    v = {"ref": "plan", "programme": {"surface_tenue_m2": 93.2, "par_type": {"T2": 2}},
         "resume": {"sdp_m2": 100, "logements": 2}, "stationnement": {"places": 4}}
    p = {"revision_id": rev, "entrees": {"idus": []}, "variantes": [v]}
    from labuse.implantation.decision import decision
    v["decision"] = decision(p, v)
    h = dict(revision_id=rev, scenario_ref="plan", vente_m2="2000", travaux_m2="1000",
             parking_place="3000", foncier="25000", autres="5000", source="Essai arithmétique <sans offre>")
    return p, v, h


def test_solde_et_enveloppe_fonciere_conditionnelle():
    p, v, h = dossier()
    r = chiffrer(p, v, h)
    assert r["solde"] == 44400 and r["foncier_admissible"] is None
    h["solde_vise"] = "90000"
    autre = chiffrer(p, v, h)
    assert autre["foncier_admissible"] == -20600 and r["ref"] != autre["ref"]
    etat = deepcopy(p)
    document = rendu_decision(p, "plan", "12/12/2026", annexe=h)
    assert autre["ref"] in document["numero"] and "Déficit avant tout achat" in document["html"]
    assert "&lt;sans offre&gt;" in document["html"] and p == etat
    assert "Bilan de la variante" not in rendu_decision(p, "plan", "12/12/2026")["html"]


def test_centime_et_montants_equivalents():
    p, v, h = dossier()
    h.update(vente_m2="0.05", travaux_m2="0", parking_place="0", foncier="0", autres="0")
    v["programme"]["surface_tenue_m2"] = 1.1
    r = chiffrer(p, v, h)
    assert r["solde"] == Decimal("0.06")
    h["foncier"] = "0.00"
    assert chiffrer(p, v, h)["ref"] == r["ref"]


@pytest.mark.parametrize("valeur", ["", "-1", "nan", "1.555", "2e9", "2,50", "9999999999999", None])
def test_un_montant_non_defini_ou_ambigu_ne_devient_pas_zero(valeur):
    p, v, h = dossier()
    with pytest.raises(ValidationError):
        chiffrer(p, v, {**h, "autres": valeur})


def test_la_variante_et_les_quantites_doivent_correspondre():
    p, v, h = dossier()
    for modification in [{"revision_id": "ER-" + "1"*32}, {"scenario_ref": "autre"}]:
        with pytest.raises(ValueError):
            chiffrer(p, v, {**h, **modification})
    for quantite in [None, float('nan'), -1, True]:
        v["programme"]["surface_tenue_m2"] = quantite
        with pytest.raises(ValueError):
            chiffrer(p, v, h)



def test_le_pdf_sans_revision_indique_le_parcours_asynchrone_apres_un_delai(monkeypatch):
    from fastapi import HTTPException
    from labuse.api import modules
    def depasse(*args):
        raise HTTPException(503, detail=modules._ETUDE_TROP_LOURDE)
    monkeypatch.setattr(modules, "_rendre_etude_pdf", depasse)
    with pytest.raises(HTTPException) as exc:
        modules.etude_pdf(modules.EtudePdfIn(idus=["97404000AW0008"]), request=None, db=None)
    assert exc.value.status_code == 503 and "depuis Docs" in exc.value.detail["message"]


def test_un_nombre_de_logements_absent_des_deux_cotes_reste_inconnu():
    p, v, h = dossier()
    del v["resume"]["logements"], v["decision"]["plan"]
    with pytest.raises(ValueError, match="Décompte"):
        chiffrer(p, v, h)


def test_le_chiffrage_accompagne_les_places_et_logements_de_leurs_reserves():
    p, v, h = dossier()
    v["stationnement"]["mode"] = "sous_sol"
    v["decision"]["lecture"]["acces_isole"] = "Le dessin isole un logement."
    with pytest.raises(ValueError, match="prix doit utiliser la révision du plan en surface"):
        rendu_decision(p, "plan", "12/12/2026", annexe=h)
    assert "Sous-sol à confier à un architecte." in rendu_decision(p, "plan", "12/12/2026")["html"]
    v["stationnement"]["mode"] = "aerien"
    doc = rendu_decision(p, "plan", "12/12/2026", annexe=h)["html"].split("Bilan de la variante")[-1]
    assert "Le dessin isole un logement." in doc

def test_seul_le_controle_depuis_la_rue_sur_tout_le_sous_sol_autorise_son_prix():
    p, v, h = dossier()
    v["stationnement"].update(mode="sous_sol", niveaux_sous_sol=1,
                              liaison={"reliees": 4, "total": 4})
    v["controles"] = [{"nom": "Accès au sous-sol", "resultat": "À confirmer"}]
    with pytest.raises(ValueError, match="Sous-sol à confier"):
        chiffrer(p, v, h)
    v["controles"][0]["resultat"] = "Réussi"
    assert chiffrer(p, v, h)["quantites"][2] == 4
    v["stationnement"]["niveaux_sous_sol"] = 2
    with pytest.raises(ValueError, match="Sous-sol à confier"):
        chiffrer(p, v, h)


@pytest.mark.parametrize("cause", ["contrôle", "desserte", "passage en zone rouge", "ancienne révision"])
def test_un_plan_a_revoir_reste_chiffrable_sans_prix_d_achat(cause):
    p, v, h = dossier()
    if cause == "contrôle":
        v["controles"] = [{"nom": "Largeur de desserte", "resultat": "Échoué"}]
    elif cause == "passage en zone rouge":
        v["controles"] = [{"nom": "Accès en zone rouge (PPR)", "resultat": "À confirmer"}]
    elif cause == "desserte":
        v["decision"]["lecture"]["acces_isole"] = "Desserte distincte à justifier."
    else:
        v["decision"]["statut"] = "À revoir"
    h["solde_vise"] = "15000"
    r = chiffrer(p, v, h)
    assert r["solde"] == 44400
    assert r["cible"] == 15000 and r["foncier_admissible"] is None
    annexe = rendu_decision(p, "plan", "12/12/2026", annexe=h)["html"].split("Bilan de la variante")[-1]
    assert "Prix foncier en attente." in annexe and r["reserve_fonciere"] in annexe
    assert "Foncier disponible pour ce solde" not in annexe
