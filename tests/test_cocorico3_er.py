"""COCORICO-3 lot 2 — numéro d'emplacement réservé (attrs->txt) servi partout, objet manquant dit,
faute « Empalcement » corrigée, aucun bénéficiaire inventé. Logique PURE (sans base)."""
from labuse.emplacement_reserve import afficher, est_er, numero, objet


def test_numero_depuis_txt():
    assert afficher("Emplacement réservé pour installations d'intérêt général", "8")["libelle"] \
        == "Emplacement réservé n° 8 — installations d'intérêt général"


def test_numero_txt_prefixe_er():
    assert numero("Emplacement réservé", "ER282") == "282"
    assert numero("ER 22 - Bassin", "ER 22") == "22"


def test_numero_depuis_libelle_quand_txt_vaut_er():
    # « 7 » + txt « ER » → le numéro est 7 (porté par le libellé).
    v = afficher("7", "ER")
    assert v["numero"] == "7" and v["objet_absent"] is True


def test_objet_dans_libelle_er_prefixe():
    v = afficher("ER - Raidillon de Saint-François voie piétonne - 3 m", "191")
    assert v["numero"] == "191"
    assert v["objet"] == "Raidillon de Saint-François voie piétonne - 3 m"


def test_objet_absent_message_annexe():
    v = afficher("Emplacement réservé", "b")
    assert v["objet_absent"] is True
    assert v["libelle"] == "Emplacement réservé n° b — objet à lire dans la liste annexée au PLU"


def test_faute_empalcement_corrigee():
    assert afficher("Empalcement réservé", "ER133")["libelle"].startswith("Emplacement réservé n° 133")


def test_non_er_garde_son_libelle():
    # corridor écologique / périmètre d'attente rangés sous « 05 » : PAS reformatés en ER.
    assert est_er("Corridors écologiques protégés", "continuité") is False
    v = afficher("Corridors écologiques protégés", "continuité")
    assert v["est_er"] is False and v["libelle"] == "Corridors écologiques protégés"


def test_aucun_beneficiaire_invente():
    # le libellé ne contient que l'objet GPU, jamais un bénéficiaire deviné.
    v = afficher("Emplacement réservé aux logements", "L.42")
    assert v["objet"] == "logements"
    assert "bénéficiaire" not in v["libelle"].lower()
