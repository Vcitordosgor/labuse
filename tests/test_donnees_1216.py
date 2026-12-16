"""DONNEES-1216 — garde-fous des quatre ajouts (fonctions pures, sans base)."""
from shapely.geometry import LineString

from labuse.anc_service import COMMUNES_ZONAGE_COMPLET
from labuse.api.couches_tuyau import _props_referencees
from labuse.ingestion.pistes_cyclables import INSEE_NOM, dans_emprise, type_amenagement
from labuse.ingestion.voirie_noms import nom_du_troncon


def test_nom_voie_ban_avant_tout():
    assert nom_du_troncon({"nom_voie_ban_gauche": "Rue Pasteur", "cpx_numero": "RN1"}) == "Rue Pasteur"
    assert nom_du_troncon({"nom_voie_ban_droite": "Rue Juliette Dodu"}) == "Rue Juliette Dodu"
    assert nom_du_troncon({"cpx_toponyme_route_nommee": "Route des Tamarins"}) == "Route des Tamarins"
    assert nom_du_troncon({"cpx_numero": "RN1"}) == "RN1"


def test_nom_voie_jamais_invente_ni_collaboratif():
    assert nom_du_troncon({}) is None
    assert nom_du_troncon({"nom_voie_ban_gauche": "  "}) is None
    assert nom_du_troncon({"nom_collaboratif_gauche": "R PASTEUR"}) is None


def test_type_amenagement_ignore_aucun():
    assert type_amenagement("AUCUN", "BANDE CYCLABLE") == "BANDE CYCLABLE"
    assert type_amenagement("piste cyclable", None) == "PISTE CYCLABLE"
    assert type_amenagement("AUCUN", "AUCUN") is None


def test_garde_fou_974_emprise_et_communes():
    assert dans_emprise(LineString([(55.45, -20.88), (55.46, -20.89)]))
    assert not dans_emprise(LineString([(2.35, 48.85), (2.36, 48.86)]))       # Paris
    assert not dans_emprise(LineString([(55.45, -20.88), (2.36, 48.86)]))     # à cheval
    assert len(INSEE_NOM) == 24 and all(c.startswith("974") for c in INSEE_NOM)


def test_etiquette_portee_par_la_tuile():
    props = _props_referencees({"etiquette": {"propriete": "nom_voie"}, "popup": []})
    assert "nom_voie" in props


def test_zonage_assainissement_complet_mesure():
    # mesure 16/12/2026 : seules ces deux communes dépassent 95 % des parcelles urbaines couvertes
    assert COMMUNES_ZONAGE_COMPLET == ("Le Port", "L'Étang-Salé")
