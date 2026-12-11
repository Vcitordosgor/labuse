"""PAGE-ACQUEREUR-1 — logique PURE de la « Page acquéreur ».

On gèle les invariants du mandat : deux variantes automatiques (maison/terrain), SDP existante
dérivée des DEUX sorties moteur (résiduelle + pct_potentiel) sans rien inventer, seuils LÉGAUX
cités pour DP/permis/architecte, et scénarios RETENUS seulement s'ils tiennent dans le gabarit ET
la surface restante. Pas de base ni de moteur de taxe ici (routeur) → tests rapides.
"""
from __future__ import annotations

from labuse import page_acquereur as pa


def test_variante_terrain_si_pas_de_bati():
    assert pa.variante(sous_densite=False, bati_present=False, pct_potentiel=None) == "terrain"


def test_variante_terrain_si_sous_densite():
    assert pa.variante(sous_densite=True, bati_present=True, pct_potentiel=6) == "terrain"


def test_variante_maison_si_bati_et_pas_sous_densite():
    assert pa.variante(sous_densite=False, bati_present=True, pct_potentiel=45) == "maison"


def test_variante_terrain_si_bati_anecdotique():
    # bâti présent mais potentiel à peine entamé (< 15 %) → terrain à bâtir
    assert pa.variante(sous_densite=False, bati_present=True, pct_potentiel=6) == "terrain"


def test_sdp_existante_derivee_des_deux_sorties_moteur():
    # résiduelle 141, pct_potentiel 45 → existante = 141·45/55 ≈ 115,4 ; max ≈ 256,4 (témoin Saint-Paul)
    ex, mx = pa.sdp_existante_et_max(141, 45)
    assert round(ex) == 115
    assert round(mx) == 256


def test_sdp_existante_indeterminee_si_pct_hors_bornes():
    assert pa.sdp_existante_et_max(141, 0) == (None, None)
    assert pa.sdp_existante_et_max(141, 100) == (None, None)
    assert pa.sdp_existante_et_max(None, 45) == (None, None)


def test_demarche_declaration_prealable_petite_extension():
    # 30 m² d'extension, total 145 < 150 → déclaration préalable, pas d'architecte
    d = pa.demarche(surface_projet_m2=30, sdp_existante_m2=115)
    assert d["regime"] == "dp"
    assert d["architecte"] is False


def test_demarche_permis_architecte_au_dela_de_150():
    # total 115 + 100 = 215 > 150 → permis + architecte
    d = pa.demarche(surface_projet_m2=100, sdp_existante_m2=115)
    assert d["regime"] == "permis"
    assert d["architecte"] is True
    assert "1977" in d["source_architecte"]


def test_demarche_permis_si_extension_depasse_40_meme_total_inconnu():
    d = pa.demarche(surface_projet_m2=60, sdp_existante_m2=None)
    assert d["regime"] == "permis"
    assert d["total_inconnu"] is True
    assert d["architecte"] is False  # non testable sans l'existant → on ne l'affirme pas


def test_scenarios_bornes_a_la_residuelle_et_dedup_du_maximum():
    # résiduelle 20, emprise 136 : « un étage » est BORNÉ à la résiduelle (20) et atteint donc le
    # maximum → la carte « maximum » (doublon) est masquée, « un étage » reste.
    scen = pa.scenarios_maison(residuelle_m2=20, emprise_bati_m2=136,
                               zone_implantation_m2=113, marge_hauteur_m=6, sdp_existante_m2=115)
    etage = next(s for s in scen if s["cle"] == "etage")
    assert etage["visible"] is True
    assert etage["surface_m2"] == 20  # plafonné à la résiduelle, jamais au-dessus
    maximum = next(s for s in scen if s["cle"] == "maximum")
    assert maximum["visible"] is False  # doublon du scénario le plus ambitieux déjà montré


def test_scenario_etage_masque_si_marge_hauteur_insuffisante():
    scen = pa.scenarios_maison(residuelle_m2=200, emprise_bati_m2=80,
                               zone_implantation_m2=150, marge_hauteur_m=1.0, sdp_existante_m2=115)
    etage = next(s for s in scen if s["cle"] == "etage")
    assert etage["visible"] is False
    assert "hauteur" in (etage["raison_masque"] or "")


def test_scenario_piece_borne_au_seuil_dp_et_a_la_place_libre():
    # zone libre = 150 − 80 = 70 ; borné à 40 (seuil DP) et à la résiduelle.
    scen = pa.scenarios_maison(residuelle_m2=200, emprise_bati_m2=80,
                               zone_implantation_m2=150, marge_hauteur_m=6, sdp_existante_m2=115)
    piece = next(s for s in scen if s["cle"] == "piece")
    assert piece["surface_m2"] == pa.SEUIL_DP_EXTENSION_M2
    assert piece["visible"] is True


def test_scenarios_vide_si_pas_de_residuelle():
    assert pa.scenarios_maison(residuelle_m2=None, emprise_bati_m2=80,
                               zone_implantation_m2=150, marge_hauteur_m=6, sdp_existante_m2=115) == []


def test_regles_depuis_gabarit_lit_les_appliedRules_avec_article():
    gab = {
        "hauteurReglementaireM": 12.0, "hauteurEgoutM": 9.0,
        "appliedRules": [
            {"label": "Limites séparatives", "value": 3.0, "unit": "m",
             "source": {"article": "Art. 7.2"}},
            {"label": "Emprise au sol", "value": None, "unit": None, "source": None},
        ],
    }
    regles = pa.regles_depuis_gabarit(gab)
    hauteur = next(r for r in regles if r["label"] == "Hauteur maximale")
    assert "12 m au faîtage" in hauteur["valeur"] and "9 m à l'égout" in hauteur["valeur"]
    sep = next(r for r in regles if r["label"] == "Limites séparatives")
    assert sep["valeur"] == "3 m"
    assert sep["article"] == "Art. 7.2"
    # une règle sans valeur chiffrée ne produit PAS de ligne muette
    assert all(r["label"] != "Emprise au sol" for r in regles)


def test_a_verifier_ecart_surface_cadastre_mesure():
    av = pa.a_verifier(risques=[], plu_en_revision=False,
                       surface_cadastre_m2=378, surface_mesuree_m2=426)
    assert any(x["titre"] == "Surface à confirmer" for x in av)


def test_a_verifier_pas_d_ecart_si_surfaces_proches():
    av = pa.a_verifier(risques=[], plu_en_revision=False,
                       surface_cadastre_m2=378, surface_mesuree_m2=380)
    assert all(x["titre"] != "Surface à confirmer" for x in av)


def test_a_verifier_relaye_les_risques_servis_tels_quels():
    av = pa.a_verifier(risques=[{"detail": "Zone bleue du PPR", "source": "DEAL"}],
                       plu_en_revision=True, surface_cadastre_m2=None, surface_mesuree_m2=None)
    titres = [x["titre"] for x in av]
    assert titres[0] == "Le PLU est en révision"
    assert "Zone bleue du PPR" in titres


def test_format_nombre_francais():
    assert pa._m(12.0) == "12"
    assert pa._m(6.1) == "6,1"
    assert pa._m(141) == "141"


def test_format_date_francais():
    assert pa._m_date("2021-12-16") == "16/12/2021"
    assert pa._m_date(None) is None
