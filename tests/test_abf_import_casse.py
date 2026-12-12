from labuse.ingestion.abf_merimee import _nature_protection


def test_une_variation_de_casse_ne_supprime_pas_la_categorie():
    assert _nature_protection('arrêté', 'Arrêté') == 'Arrêté'
    assert _nature_protection(' Arrêté ', 'arrêté') == 'arrêté'


def test_un_changement_reel_n_est_pas_masque():
    assert _nature_protection('décret', 'Arrêté') == 'décret'
    assert _nature_protection(None, 'Arrêté') is None
    assert _nature_protection('arrêté', None) == 'arrêté'
