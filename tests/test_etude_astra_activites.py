"""Ne jamais transformer une opération mixte en collectif pur en silence."""
import pytest
from labuse.implantation.service import valider_entree_etude, conventions_programme
from labuse.implantation.conventions import charger
from labuse.implantation.economie_etude import chiffrer


def requete(usage, surface):
    return dict(idus=["97411000ZZ0001"], type_projet="collectif", stationnement="aerien",
                programme=dict(mode="maximum", parts={"T2": 100}, rdc=dict(usage=usage, surface_m2=surface)))


@pytest.mark.parametrize("usage", ["bureaux", "commerce", "local_commun"])
def test_surface_et_usage_conserves_et_pas_de_prix_sans_instruction(usage):
    q = requete(usage, 60)
    valider_entree_etude(q)
    assert conventions_programme(charger(), {}, q["programme"]).rdc_activite == q["programme"]["rdc"]
    with pytest.raises(ValueError, match="activité"):
        chiffrer({"reserve_activite": "activité non vérifiée"}, {}, {})


@pytest.mark.parametrize("surface", [None, "", 0, -1, True, float("nan"), float("inf")])
def test_local_inconnu_bloque_avant_calcul(surface):
    with pytest.raises(ValueError, match="surface positive"):
        valider_entree_etude(requete("commerce", surface))


def test_pas_de_double_affectation_du_rez_de_chaussee():
    with pytest.raises(ValueError, match="parking"):
        valider_entree_etude(dict(requete("bureaux", 100), stationnement="rdc"))
