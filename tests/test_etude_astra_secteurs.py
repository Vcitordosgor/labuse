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
