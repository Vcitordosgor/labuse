from labuse.implantation.gradins import reserver_hauteur


def plateforme(z, pic, egout, sommet):
    return {"rdc_m": z, "max_m": pic, "egout_aval_m": egout, "sommet_aval_m": sommet}


def test_garde_le_plain_pied_entre_deux_etages_et_respecte_le_deblai():
    p = {"A": plateforme(100, 101, 6.99, 8), "B": plateforme(103, 104.45, 6.1, 8),
         "C": plateforme(106.5, 107, 5, 6)}
    r = reserver_hauteur(p, 3, 7, None)
    assert r == {"cible_m": .1, "marge_initiale_m": .01, "marge_finale_m": .06, "abaissement_max_m": .05}
    assert p["A"]["rdc_m"] + 3 == p["B"]["rdc_m"]
    assert p["B"]["max_m"] - p["B"]["rdc_m"] == 1.5


def test_le_faitage_peut_commander_meme_si_la_gouttiere_a_de_la_marge():
    p = {"A": plateforme(100, 100, 5, 8.99), "B": plateforme(99.5, 100, 4, 8)}
    r = reserver_hauteur(p, 3, 7, 9)
    assert r["marge_finale_m"] == .10 and p["A"]["rdc_m"] == 99.91


def test_on_ne_fusionne_pas_deux_groupes_d_etages_deja_distincts():
    p = {"A": plateforme(100, 100, 7, 8), "B": plateforme(99.90, 100, 4.5, 8)}
    r = reserver_hauteur(p, 3, 7, None)
    assert r["abaissement_max_m"] == 0 and p["A"]["rdc_m"] == 100
