"""Contrat de la décision, indépendant du solveur et du temps de calcul."""
from copy import deepcopy

import pytest

from labuse.exports.etude_decision import rendu_decision
from labuse.implantation.decision import decision, perimetre
from labuse.implantation.revisions import cle_revision


def dossier():
    return {"study_id": "EF-test", "programme_saisi": {"demande": {"T2": 1, "T4": 2}},
            "entrees": {"idus": ["97404000AW0008"], "commune": "L'Étang-Salé", "type_projet": "collectif"},
            "terrain": {"parcelles": [{"contenance_m2": 1824}], "contenance_totale_m2": 1260.4,
                        "aire_dessin_m2": 1233.3, "zone_implantation_m2": 836.2},
            "variantes": [{"ref": "votre_programme", "programme": {"par_type": {"T2": 2, "T4": 1}},
                           "resume": {"logements": 3, "sdp_m2": 201}, "verdict": "À compléter",
                           "controles": [{"nom": "Voirie", "resultat": "Non effectué"}]},
                          {"ref": "optimisation", "programme": {"par_type": {"T2": 5}},
                           "resume": {"logements": 5, "sdp_m2": 289}, "verdict": "À compléter"}]}


def test_manque_par_type_meme_a_total_egal():
    p = dossier()
    d = decision(p, p["variantes"][0])
    assert d["plan"] == d["demande"] == 3 and d["manque"] == 1
    assert d["controles"] == {"Non effectué": 1}
    assert d["lignes"][-1] == {"type": "T4", "plan": 1, "demande": 2, "manque": 1}


def test_contour_cadastral_et_part_etudiee_ne_se_confondent_pas():
    p = dossier()
    assert perimetre(p["terrain"])["cadastre"] == 1824
    assert perimetre(p["terrain"])["part_etudiee"] == 1260.4
    assert perimetre({"parcelles": [{"contenance_m2": 12}, {}]})["cadastre"] is None


def test_identite_de_contenu_et_version_imprimee():
    p = dossier()
    p["revision_id"] = cle_revision(p)
    assert cle_revision(p) == p["revision_id"]
    initial = deepcopy(p)
    html = rendu_decision(p, "optimisation", "11/12/2026")["html"]
    assert "289 m²" in html and "201 m²" not in html and "1 824 m²" in html
    assert p == initial
    p["variantes"][1]["resume"]["sdp_m2"] = 290
    assert cle_revision(p) != initial["revision_id"]
    with pytest.raises(ValueError):
        rendu_decision(p, "inconnue", "11/12/2026")


def test_incoherence_par_niveau_bloque_le_verdict():
    p = dossier()
    v = p["variantes"][0]
    v["distribution_niveaux"] = [{"par_type": {"T2": 3}}]
    assert decision(p, v)["statut"] == "À revoir"


def test_pas_de_double_compte_du_socle_ni_de_varangues_inventees():
    from labuse.implantation.decision import surfaces_plan
    p = dossier()
    v = p["variantes"][0]
    v["distribution_niveaux"] = [{"coursive_m2": 18}, {"coursive_m2": 12}]
    v["stationnement"] = {"mode": "sous_sol", "emprise_dessinee_m2": 110}
    assert surfaces_plan(p, v)["avec_ouverts"] is None
    p["hypotheses"] = {"varangues": {"T2": 9, "T4": 14}}
    assert surfaces_plan(p, v) == {"clos_estime": 201, "varangues": 32, "coursives": 30,
                                  "avec_ouverts": 263, "socle_enterre": 110}


def test_secteur_bati_separe_des_allees_par_le_risque():
    from shapely.geometry import box
    from labuse.implantation.service import _feature

    p = dossier()
    v = p["variantes"][0]
    def objet(k, x, y, w, h):
        return _feature(box(330000+x, 7670000+y, 330000+x+w, 7670000+y+h), {"kind": k})
    objets = [objet("assiette", 0, 0, 50, 50), objet("zone", 5, 5, 40, 15),
              objet("zone", 5, 25, 40, 20), objet("ppr_rouge", 0, 20, 50, 5),
              objet("batiment_emprise", 10, 5, 12, 10), objet("allee", 1, 25, 10, 20)]
    v["geojson"] = {"features": objets}
    d = decision(p, v)
    assert d["lecture"]["implantation"] == 1400
    assert d["lecture"]["morceaux"] == [800, 600]
    assert "120 m²" in d["lecture"]["acces_isole"]
    objets.append(objet("acces", 0, 1, 4, 10))
    assert decision(p, v)["lecture"]["acces_isole"] is None


def test_plan_ne_colorie_pas_un_trou_de_la_zone():
    from shapely.geometry import box
    from labuse.implantation.planche import _poly, _Vue
    geom = box(0, 0, 50, 60).difference(box(10, 10, 20, 25))
    dessin = _poly(geom, _Vue(geom), fill="#666")
    assert 'fill-rule="evenodd"' in dessin and dessin.count(" Z") == 2


@pytest.mark.parametrize("nb", [19, 23, 30])
def test_derniere_page_controles_et_revision_ensemble(nb):
    from weasyprint import HTML
    p = dossier()
    v = p["variantes"][0]
    v["controles"] = [{"nom": f"Point de contrôle géométrique {i}", "resultat": "À confirmer"}
                      for i in range(nb)]
    p["regles"] = {"lignes": [{"nom": f"Règle {i}", "article": f"U {i}", "page_pdf": i+1, "validee": True}
                              for i in range(10)]}
    p["revision_id"] = cle_revision(p)
    html = rendu_decision(p, v["ref"], "11/12/2026")["html"]
    # Quatre priorités sont également reprises en page de synthèse.
    assert html.rsplit("<section", 1)[-1].count("Point de contrôle géométrique ") == nb
    assert len(HTML(string=html).render().pages) == 4


def test_uc_saint_andre_ne_presume_pas_une_majoration_de_hauteur():
    from labuse.implantation.decision import decision
    p = {"regles": {"insee": "97409", "zone": "UC",
                     "lignes": [{"article": "UC 10", "valeur": 9,
                                 "source_url": "https://www.saint-andre.re/wp-content/uploads/2019/03/3-RSglement.pdf#page=40"}]},
         "terrain": {"aire_dessin_m2": 4145},
         "programme_saisi": {"demande": {"T4": 9}}}
    v = {"programme": {"par_type": {"T4": 4}}, "resume": {"logements": 4}}
    d = decision(p, v)
    assert d["statut"] == "À compléter"
    v["essais_ailes"] = {"examines": 8, "maximum_avant_parking": 3, "maximum_apres_controles": 3}
    avec_essais = decision(p, v)
    assert avec_essais["plan"] == sum(l["plan"] for l in avec_essais["lignes"]) == 4
    assert "8 plans" in avec_essais["lecture"]["objectif"]
    assert "5 T4" in d["lecture"]["objectif"]
    assert "Éligibilité non établie" in d["lecture"]["objectif"]
    p["terrain"]["aire_dessin_m2"] = 3999
    assert "12 m" not in decision(p, v)["lecture"]["objectif"]
    p["regles"]["insee"] = "97415"
    assert "objectif" not in decision(p, v)["lecture"]

def test_le_pdf_signale_un_total_archive_contradictoire_sans_changer_la_revision():
    p = dossier()
    v = p["variantes"][0]
    v["decision"] = {**decision(p, v), "plan": 8}
    p["revision_id"] = cle_revision(p)
    initial = deepcopy(p)
    html = rendu_decision(p, v["ref"], "11/12/2026")["html"]
    assert "Le total archivé contredit le résumé du plan" in html
    assert "<b>—</b><small>logements au plan" in html
    assert p == initial


def test_un_ecart_de_typologie_ne_demontre_pas_sa_cause():
    from types import SimpleNamespace
    from labuse.implantation.moteur import _message_ne_tient_pas

    capacite = SimpleNamespace(par_type={"T2": 4}, logements=4)
    essais = [(None, (None, capacite), None, 2)]
    texte = _message_ne_tient_pas(essais, {"T2": 10, "T3": 6}, None, None)
    assert "T2 : 10 demandés, 4" in texte and "T3 : 6 demandés, 0" in texte
    assert "hauteur" not in texte and "largeur" not in texte


def test_le_dossier_court_conserve_les_signalements_et_ne_presume_pas_une_non_publication():
    p = dossier()
    terrain = p.setdefault("terrain", {})
    terrain["contraintes_signalees"] = ["Clause de logements aidés", "DPU — périmètre non publié par la commune (non vérifié)"]
    p["revision_id"] = cle_revision(p)
    archive = deepcopy(p)
    html = rendu_decision(p, p["variantes"][0]["ref"], "12/12/2026")["html"]
    assert "Clause de logements aidés" in html and "périmètre absent des données consultées (non vérifié)" in html
    assert "non publié par la commune" not in html and p == archive


def test_pdf_attache_le_reglement_a_la_desserte_mesuree_de_la_variante():
    p = dossier()
    zone = dict(couleur='rouge', code='R1', intersections_m2={'desserte': 2.39},
                a_obtenir=['Étude technique requise.'], source_url='https://example.org/reglement#page=127',
                approbation='2026-04-16')
    p['variantes'][0]['diagnostic_ppr'] = [zone]
    p['variantes'][0]['modele_niveaux'] = {'plateformes': {'A': dict(min_m=2, max_m=3, rdc_m=2.5)}}
    p['revision_id'] = cle_revision(p)
    html = rendu_decision(p, 'votre_programme', '')['html']
    assert '2,39 m² de desserte' in html and zone['source_url'] in html and 'Étude technique requise.' in html
    assert 'Source altimétrique non renseignée' in html and 'IGN RGE ALTI' not in html
    assert 'Desserte en zone R1' not in rendu_decision(p, 'optimisation', '')['html']


def test_longue_liste_de_signalements_repartie_sur_des_pages_identifiees():
    p = dossier()
    signalements = [f"Signalement de recette {i:02}" for i in range(13)]
    p["terrain"]["contraintes_signalees"] = signalements
    p["revision_id"] = cle_revision(p)
    html = rendu_decision(p, "votre_programme", "12/12/2026")["html"]
    pages = [s for s in html.split("<section>") if "<h1>Signalements sur les parcelles</h1>" in s]
    assert [s.count("<li>") for s in pages] == [7, 6]
    for page in pages:
        assert p["revision_id"][:15] in page and "Portée à vérifier" in page
    assert all(html.count(texte) == 1 for texte in signalements)
