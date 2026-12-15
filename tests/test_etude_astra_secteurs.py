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


def test_voie_entiere_point_defavorable_et_lacune():
    from types import SimpleNamespace
    from labuse.implantation.avap_capacite import cote_voie, calage
    from labuse.implantation.conventions import charger
    t = SimpleNamespace(voie_edges=[[22., 20., 21.], [19.51, 21.]])
    fond = SimpleNamespace(sous_emprise=lambda e: e)
    assert cote_voie(t, fond) == 19.51
    t.voie_edges.append([])
    assert cote_voie(t, fond) is None
    assert calage([23.5, 24.], 19., charger(), 3, 9.5, 14) is None
    c = calage([20., 20.5], 19., charger(), 3, 9.5, 14)
    assert c["egout_m"] <= 9.5 and c["sommet_m"] <= 14


def test_secteur_non_declare_ne_retenait_pas_le_plus_favorable(monkeypatch):
    from labuse.implantation import avap_capacite as ac
    from types import SimpleNamespace
    from labuse.implantation.uavap import lecture
    donnees = dict(voie_m=40, capacites=[
        dict(secteur="S1", logements=6, niveaux=3, rdc_m=41, emprise_m2=151, ces=70, voie_retrait_m=5,
             limites=1, recul_m=5, commun_m2=21, arbres=4, minimum_places=6, places=6, surface_m2=420,
             egout_m=9.4, he=9.5, sommet_m=11.2, h=14),
        dict(secteur="S2", logements=None, motif="Continuité non démontrée.")])
    monkeypatch.setattr(ac, "comparer", lambda *args: donnees)
    p = ac.publier(dict(secteurs_avap=lecture(), terrain={}, variantes=[], capacite_maximale=None),
                   None, SimpleNamespace(aire_nette_m2=500), None, None, None)
    assert not p["hors_perimetre"] and not p["variantes"] and p["capacite_maximale"] is None
    assert "secteur à vérifier" in p["message"]
    html = rendu_hors_perimetre(p, genere_le="14/12/2026")["html"]
    assert "6 logements" in html and "Continuité non démontrée" in html
    assert "Capacité non chiffrée" not in html


def test_parking_refuse_allee_incomplete_place_double_ou_hors_dalle():
    from shapely.geometry import box
    from labuse.implantation.parking_secteur import controle_niveau
    from labuse.implantation.conventions import charger
    cv = charger()
    p = box(0,0,2.5,5)
    allee = box(0,5,10,5+cv.allee_largeur_m)
    dalle = box(0,0,10,5+cv.allee_largeur_m)
    assert controle_niveau([p], [allee], [dalle], cv)
    assert not controle_niveau([p,p], [allee], [dalle], cv)
    assert not controle_niveau([p], [allee], [allee], cv)
    assert not controle_niveau([p], [], [dalle], cv)
    assert not controle_niveau([p], [box(.2,5,10,5+cv.allee_largeur_m)], [dalle], cv)


def test_une_allee_du_premier_sous_sol_ne_dessert_pas_le_second():
    from types import SimpleNamespace
    from shapely.geometry import box
    from labuse.implantation.parking_secteur import lecture, contours
    from labuse.implantation.geometrie import Frame, Scene, Objet
    from labuse.implantation.conventions import charger
    cv = charger()
    sol = box(0,0,10,5+cv.allee_largeur_m)
    sc = Scene(Frame(0,0,0), sol, sol, True, [])
    cap = SimpleNamespace(places_niveau_moins1=1,places_niveau_moins2=1,places=2)
    for niveau in (-1,-2):
        sc.ajouter(Objet("place_ss",box(0,0,2.5,5),niveau))
        sc.ajouter(Objet("sous_sol_emprise",sol,niveau))
    sc.ajouter(Objet("allee_ss",box(0,5,10,5+cv.allee_largeur_m),-1))
    assert lecture(sc,cap,cv) is None
    sc.ajouter(Objet("allee_ss",box(0,5,10,5+cv.allee_largeur_m),-2))
    dessins = contours(sc,lecture(sc,cap,cv))["niveaux"]
    assert [(n["niveau"],n["nombre"]) for n in dessins]==[(-1,1),(-2,1)]
    cap.places=3
    assert lecture(sc,cap,cv) is None


def test_pas_de_stationnement_en_front_de_rue_meme_au_dela_de_quatre_metres():
    from shapely.geometry import box,LineString
    from labuse.implantation.avap_capacite import hors_front
    from labuse.implantation.geometrie import Frame, Scene, Objet
    sol = box(0,0,24,30)
    rue = LineString([(0,0),(24,0)])
    sc = Scene(Frame(0,0,0), sol, sol, True, [])
    sc.ajouter(Objet("place", box(0,5,2.5,10)))
    sc.finaliser_monde()
    assert not hors_front(sc,box(4,8,18,21),[rue])
    assert not hors_front(sc,box(4,2,18,21),[])
    assert hors_front(sc,box(4,2,18,21),[rue])


def test_encoche_dans_allee_poursuit_le_pavage_apres_les_places_inaccessibles():
    from dataclasses import replace
    from shapely.geometry import box
    from labuse.implantation.conventions import charger
    from labuse.implantation.geometrie import _pack_dir_grille
    from labuse.implantation.parking_secteur import controle_niveau
    cv = replace(charger(), commande=object())
    w, l, a = cv.place_largeur_m, cv.place_longueur_m, cv.allee_largeur_m
    dalle = box(0, 0, 4*w, 2*l+a).difference(box(0, l, w-.25, l+a))
    places, allees = _pack_dir_grille(dalle, cv, 100)
    assert len(places) == 6 and all(p.bounds[0] >= w-1e-6 for p in places)
    assert controle_niveau(places, allees, [dalle], cv)
