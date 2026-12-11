from scripts.etude_banc import resumer, tableau


def test_programme_tenu_et_total_dessine_restent_distincts():
    v = {"role": "votre_programme", "resume": {"logements": 28}}
    p = {"variantes": [v], "depassement": {"total_tiennent": 25}, "capacite_maximale": {"logements": 29}}
    r = resumer(p, "programme")
    assert (r["logements"], r["plan_initial"]) == (25, 28)
    assert resumer(p, "maximum")["logements"] == 29
    d = dict(cle="T", nom="Terrain", etude="programme", architecte={"logements": 26}, labuse=r)
    assert "| 25 | 28 |" in tableau([d], public=True)
    assert "| 26 | 25 | -1 | 28 |" in tableau([d], public=False)
    for public in (True, False):
        assert len({l.count("|") for l in tableau([d], public).splitlines()}) == 1
