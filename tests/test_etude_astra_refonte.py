"""Deux recherches indépendantes sur la même commande. Pas d'accès à la base."""
import pytest

from labuse.implantation import refonte
from labuse.implantation.service import _study_id


def dossier(n, origine):
    return dict(study_id="identique", origine=origine,
                enveloppe={"haut":{"logements":20}},
                comparaison_terrain={"capacite_terrain":n, "retenu":[{"hauteurs":[{"conforme":True}]}]},
                variantes=[dict(role="votre_programme", resume={"logements":n},
                                programme={"par_type":{"T2":n}}, controles=[],
                                stationnement={"mode":"rdc","places":n,"places_imposees":n})])


def test_refonte_opt_in_et_cache_isole(monkeypatch):
    demande = {"programme":{"mode":"maximum"}, "stationnement":"rdc"}
    monkeypatch.setattr(refonte,"VERSION",None)
    assert not refonte.applicable(demande)
    identifiant = _study_id(demande)
    monkeypatch.setattr(refonte,"VERSION","essai")
    assert refonte.applicable(demande) and _study_id(demande) != identifiant
    assert not refonte.applicable(dict(demande,programme={"mode":"saisi"}))
    assert not refonte.applicable(dict(demande,stationnement="sous_sol"))


def test_comparer_les_plans_entiers_et_conserver_ancien_a_egalite():
    a,b = dossier(8,"A"),dossier(10,"B")
    r = refonte.choisir(a,b)
    assert r["origine"] == "B" and r["variantes"] == b["variantes"]
    assert r["recherche_conjointe"]["ancien"]["logements"] == 8
    assert refonte.choisir(a,dossier(8,"C"))["origine"] == "A"
    with pytest.raises(ValueError):
        refonte.choisir(a,dict(b,study_id="autre"))


@pytest.mark.parametrize("cause",["sol","controle","hauteur","parking","bareme","programme","borne","terrain"])
def test_gain_apparent_rejete_si_controle_manquant_ou_echec(cause):
    a,b = dossier(8,"A"),dossier(12,"B")
    v = b["variantes"][0]
    if cause=="sol":
        b["reserve_sol"]="Règle manquante"
    elif cause=="controle":
        v["controles"]=[{"resultat":"Échoué"}]
    elif cause=="hauteur":
        b["comparaison_terrain"]["retenu"][0]["hauteurs"][0]["conforme"]=False
    elif cause=="parking":
        v["stationnement"]["places"]=11
    elif cause=="bareme":
        v["stationnement"]["places_imposees"]=None
    elif cause=="programme":
        v["programme"]["par_type"]["T2"]=8
    elif cause=="borne":
        a["enveloppe"]["haut"]["logements"]=10
    else:
        b["comparaison_terrain"]["capacite_terrain"]=None
    r = refonte.choisir(a,b)
    assert r["origine"]=="A" and r["recherche_conjointe"]["nouveau"]["motif"]
