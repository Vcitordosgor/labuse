"""RETOURS-1216 (c) — couverture-nuit échouait chaque nuit sur « dpf » : Saint-Leu n'a qu'UN cours d'eau
du domaine public fluvial (Ravine du Trou), ce qui est toute la publication DEAL (vérifié au WFS le
16/12/2026). Ce n'est pas une donnée manquante : l'exception est justifiée dans la famille."""
from labuse.couverture import FAMILLES


def test_dpf_saint_leu_faible_justifie():
    fam = FAMILLES["dpf"]
    assert "Saint-Leu" in fam.faibles_justifies
    assert "DEAL" in fam.faibles_justifies["Saint-Leu"]


def test_ravines_bdtopo_sans_exception_saint_philippe():
    # Saint-Philippe manque en prod faute de rechargement : on ne le masque PAS par une exception.
    assert "Saint-Philippe" not in FAMILLES["ravine_bdtopo"].faibles_justifies
    assert "Saint-Philippe" not in FAMILLES["ravine_bdtopo"].exceptions
