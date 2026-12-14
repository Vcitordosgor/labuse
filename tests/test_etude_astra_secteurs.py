from labuse.implantation.uavap import lecture
from labuse.exports.etude_faisabilite import rendu_hors_perimetre


def test_six_secteurs_sans_attribution_arbitraire():
    lecture_avap = lecture()
    lignes = lecture_avap['lignes']
    assert [l[:2] for l in lignes] == [f'S{i}' for i in range(1, 7)]
    assert '60 %' in lignes[2] and 'alignement' not in lignes[2]
    assert 'rempart' in lignes[3] and '6,5 m' in lignes[4]
    assert '18 m' in lignes[5]
    pdf = rendu_hors_perimetre(dict(entrees={'commune': 'Saint-Denis', 'zone': 'Uavap'},
                                    motif_hors_perimetre='regles_non_validees',
                                    secteurs_avap=lecture_avap, message='Secteur inconnu'), genere_le='13/12/2026')
    assert all(l[:2] in pdf['html'] for l in lignes)
    assert 'Secteur inconnu' in pdf['html']


def test_declaration_par_secteur_plafond_net_et_revision():
    from types import SimpleNamespace
    from labuse.implantation.uavap import enveloppe
    from labuse.implantation.service import _study_id, valider_entree_etude
    import pytest
    revisions = set()
    for i, taux in enumerate([70, 70, 60, 70, 70, 80], 1):
        secteur = f"S{i}"
        entree = dict(idus=["97411000000000"], hypotheses={"secteur_avap": secteur})
        valider_entree_etude(entree)
        revisions.add(_study_id(entree))
        fiche = enveloppe(secteur, SimpleNamespace(aire_nette_m2=300.01))
        assert fiche["emprise_m2"] == 3 * taux
        assert fiche["lignes"][0].startswith(secteur + " ")
        assert len(fiche["lignes"]) == 2
    assert len(revisions) == 6
    with pytest.raises(ValueError, match="Secteur AVAP"):
        valider_entree_etude(dict(idus=["97411000000000"], hypotheses={"secteur_avap": "S7"}))


def test_secteur_declare_identique_dans_la_note_et_le_pdf():
    from types import SimpleNamespace
    from unittest.mock import Mock
    from labuse.implantation.service import _payload_hors_perimetre
    from labuse.implantation.moteur import EtudeHorsPerimetre
    session = Mock()
    session.execute.return_value.mappings.return_value.first.return_value = dict(insee="97411", commune="Saint-Denis")
    refus = EtudeHorsPerimetre("regles_non_validees", "", "Uavap", terrain=SimpleNamespace(aire_nette_m2=450))
    entree = dict(idus=["97411000000000"], hypotheses={"secteur_avap": "S3"})
    payload = _payload_hors_perimetre(session, entree["idus"], entree, refus)
    assert "secteur déclaré" in payload["message"]
    assert not payload["variantes"]
    html = rendu_hors_perimetre(payload, genere_le="14/12/2026")["html"]
    assert "secteur déclaré" in html and "270,0 m²" in html and "S4 ·" not in html
