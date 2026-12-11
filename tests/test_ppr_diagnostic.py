from types import SimpleNamespace

from shapely.geometry import box

from labuse.implantation.ppr_diagnostic import diagnostic, prescription


def test_union_des_objets_et_mesure_metrique_sans_double_compte():
    g = box(0, 0, 10, 10)
    scene = SimpleNamespace(objets=[SimpleNamespace(kind='batiment_emprise', geom_world=g)] * 2
                            + [SimpleNamespace(kind='acces', geom_world=box(0, 0, 2, 10))])
    z = {'id': 1, 'subtype': 'PRESCRIPTION', 'attrs': {'code_degre': 'B2u'}, 'geom': box(0, 0, 5, 10)}
    d = diagnostic(scene, [z])[0]
    assert d['intersections_m2']['batiment'] == 50
    assert d['intersections_m2']['desserte'] == 20
    assert not d['objets_presents']['sous_sol']
    assert not d['reserve_levee']


def test_regle_jamais_transferee_a_une_autre_date_commune_ou_plan():
    attrs = dict(code_insee='97415', document='PPR', approbation='2016-10-26', code_degre='B2u')
    assert prescription(attrs)['etat'] == 'prescriptions identifiées'
    for key, value in [('code_insee', '97411'), ('document', 'PPRL'), ('approbation', '2020-01-01')]:
        assert prescription({**attrs, key: value})['etat'] == 'règlement à instruire'
    assert not prescription(attrs)['reserve_levee']


def test_incoherence_b3_2026_signalee_sans_reclasser_la_zone():
    attrs = dict(code_insee='97409', document='PPR', approbation='2026-04-16', code_degre='B3')
    d = diagnostic(SimpleNamespace(objets=[]), [{'id': 1, 'subtype': 'PRESCRIPTION',
                                              'attrs': attrs, 'geom': box(0, 0, 10, 10)}])[0]
    assert d['etat'] == 'source incohérente'
    assert d['couleur'] == 'bleu'
    assert d['source_url'].endswith('#page=115')
    assert not d['reserve_levee']


def test_b3_saint_denis_ne_recoit_pas_interdiction_saint_andre():
    p = prescription(dict(code_insee='97411', document='PPR', approbation='2012-10-17', code_degre='B3'))
    assert p['etat'] == 'prescriptions identifiées'
    assert any('admissible sous conditions' in a for a in p['a_obtenir'])
    assert not p['reserve_levee']


def test_lots_ne_sont_pas_des_batiments_et_voie_reste_conditionnelle():
    from labuse.implantation.ppr_diagnostic import diagnostic_lotissement
    terrain = SimpleNamespace(ppr_zones=[{'id': 1, 'subtype': 'PRESCRIPTION',
                                         'attrs': {'code_degre': 'B2u'}, 'geom': box(0, 0, 10, 10)}])
    d = diagnostic_lotissement(terrain, [box(0, 0, 5, 10)], box(5, 0, 10, 10))[0]
    assert d['intersections_m2']['lots'] == 50
    assert d['intersections_m2']['desserte'] == 50
    assert not d['objets_presents']['batiment']
    assert not d['reserve_levee']


def test_instruction_ppr_non_resolue_bloque_verdict_exploitable():
    from labuse.implantation.controles import A_CONFIRMER, ControleReg, verdict_global
    c = ControleReg('PPR — instruction par zone', 'B3', '10 m²', A_CONFIRMER)
    assert verdict_global([c], statut_base='exploitable en pré-faisabilité',
                          terrain=SimpleNamespace(has_voie=True)) == 'À compléter'


def test_cible_lot_tolere_erreur_flottante_pas_arrondi_affichage():
    from labuse.implantation.lotissement import nombre_atteignant_cible
    lots = [box(0, 0, 1, 449.99999997), box(0, 0, 1, 449.96), box(0, 0, 1, 451)]
    assert nombre_atteignant_cible(lots, 450) == 2


def test_saint_andre_r1_distingue_desserte_et_desenclavement():
    attrs = dict(code_insee='97409', document='PPR', approbation='2026-04-16', code_degre='R1')
    p = prescription(attrs)
    assert p['source_url'].endswith('#page=127') and not p['reserve_levee']
    desserte, acces = p['a_obtenir'][1:3]
    assert 'non-aggravation' in desserte and 'tiers' in desserte and 'viable' not in desserte
    assert 'technique' in acces and 'tiers' in acces and 'moindre aléa' in acces
    assert prescription({**attrs, 'approbation': '2014-06-25'})['source_url'] is None
