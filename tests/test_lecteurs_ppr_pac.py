"""Compteur d’aléas distincts : un aléa de niveau négligeable n’y entre pas (pige.distinct_hazards).

FUSION-GITHUB-1129 — les tests GitHub `test_pm1_sans_zonage` (PM1 sortie du calcul PPR) et
`test_alea_pac` (aléa négligeable sans signal + libellé PAC dans RisquesLayer) sont ÉCARTÉS : le Mac
garde RisquesLayer tel quel (PM1 en rouge par prudence, NU-D-001 ; libellé « niveau <niveau> » que
`risques_arbitrage._ALEA_RE` relit — « niveau très élevé » y prendrait le rang 0). Renvoyés au
mandat PM1 / aléas avec mesure avant/après."""
from labuse.pige.api import distinct_hazards


def test_seul_alea_expose_entre_dans_le_compteur():
    nul = {"nature":"Aléa inondation", "niveau":"negligeable"}
    mouvement = {"nature":"Aléa mouvement de terrain", "niveau":"tres_eleve"}
    assert distinct_hazards([nul]) == []
    assert distinct_hazards([nul,mouvement]) == ["Mouvement de terrain"]
