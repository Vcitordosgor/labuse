"""Parité du Dossier et du tiroir Marché aux deux côtés du seuil local."""
import re

import pytest

from labuse.api.app import parcel_fiche
from labuse.api.mon_secteur import medianes_par_type
from labuse.exports.builder import construire
from labuse.exports.registre_fmt import groupe

pytestmark = pytest.mark.coherence


@pytest.mark.parametrize(("idu", "type_bien", "ventes", "suffisant"), [
    ("97419000AS0260", "appartement", 3, False),
    ("97406000AM0978", "maison", 22, True),
])
def test_dossier_suit_la_mediane_de_la_fiche(app_session, idu, type_bien, ventes, suffisant):
    fiche = parcel_fiche(idu, db=app_session)
    repere = medianes_par_type(app_session, idu)[type_bien]
    document = construire(app_session, idu, "dossier", fiche=fiche)
    texte = " ".join(re.sub("<[^>]*>", " ", document.html).split())
    message = "Ancien bâti — secteur : échantillon DVF insuffisant"
    if not suffisant:
        assert repere is None
        assert message in texte
        assert f"{ventes} ventes" in texte.split(message, 1)[1][:120]
        assert "Prix ancien médian" not in texte
        assert "Ancien bâti — fourchette des prix" not in texte
    else:
        assert repere["n"] == ventes
        montant = " ".join(groupe(repere["eur_m2"]).split())
        assert f"médiane {montant}" in texte
        assert message not in texte
