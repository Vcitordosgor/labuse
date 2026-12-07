from labuse.pige.explication_prix import expliquer


def test_prix_absent():
    assert expliquer({"estimation": {"valeur_eur": None}}) == []


def test_le_texte_suit_les_chiffres_du_scenario():
    estimation = dict(
        valeur_eur=171000,
        surface_utilisee_m2=440,
        eur_m2=389,
        n_comparables=19,
        radius_m=500,
        periode=[2021, 2026],
        methode_prix="secteur",
        eur_m2_bas=219,
        eur_m2_haut=430,
    )
    rapport = {"type_bien": "terrain", "estimation": estimation}
    texte = " ".join(expliquer(rapport))
    assert "19 ventes" in texte and "171 000 €" in texte and "219 et 430 €/m²" in texte
    assert "miroir" not in texte and "probabilité" in texte


def test_logement_calibration_et_repli():
    estimation = dict(
        valeur_eur=170000,
        surface_utilisee_m2=85,
        eur_m2=2000,
        n_comparables=10,
        methode_prix="semblable",
        precision_source="mesure",
        ecart_median_pct=18,
    )
    rapport = {"type_bien": "maison", "estimation": estimation}
    texte = " ".join(expliquer(rapport))
    assert "pondérée" in texte and "18 %" in texte and "calibration" in texte
    estimation["precision_source"] = "bande"
    assert "18 %" not in " ".join(expliquer(rapport))
