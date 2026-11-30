"""ETUDE-REPRISE-1 — ne plus rien dire de faux (filet écrit AVANT les correctifs, rouge d'abord).

Tests sans base : règles lues des calibrations versionnées (config/plu_destinations), fonctions pures du
moteur. Aucun cas particulier de parcelle : les zones citées le sont comme exemples d'une règle générale.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest
import yaml

from labuse.plu import destinations as D


# ---------------------------------------------------------------- 1. renvois de règlement
def _zones_renvoi_sans_enveloppe():
    """Toutes les zones (24 communes) qui RENVOIENT au règlement d'une autre zone et dont le bloc propre ne
    porte aucune règle d'enveloppe (hauteur, emprise, pleine terre, recul sur voie) — ex. « AU3c : se reporter
    au règlement de la zone U3 ayant le même indice »."""
    out = []
    for path in sorted(D._DEST_DIR.glob("974??_*.yaml")):
        doc = yaml.safe_load(path.read_text())
        insee = (doc.get("meta") or {}).get("insee")
        zones = doc.get("zones") or {}
        for z, v in zones.items():
            if not (isinstance(v, dict) and v.get("renvoi") and v.get("regles")):
                continue
            own = v["regles"]
            if {"hauteur", "emprise_sol", "pleine_terre"} & set(own) or (own.get("retraits") or {}).get("voie"):
                continue
            out.append((insee, z, v["renvoi"]))
    return out


def test_renvoi_inventaire_non_vide():
    zs = _zones_renvoi_sans_enveloppe()
    assert len(zs) >= 40
    assert ("97415", "AU3c", "U3c") in zs


def test_renvoi_defaut_inchange_pour_gabarit_et_bilan():
    """Le lecteur partagé garde son comportement par défaut (Gabarit, Bilan) : AU3c n'a que sa feuille propre."""
    r = D.regles_zone("97415", "AU3c")
    assert "hauteur" not in r and "pleine_terre" not in r


@pytest.mark.parametrize("insee,zone,cible", _zones_renvoi_sans_enveloppe())
def test_renvoi_complete_les_regles_de_la_zone_cible(insee, zone, cible):
    """Avec `completer_renvoi=True`, chaque rubrique absente de la zone est lue dans la zone cible du renvoi ;
    les feuilles propres de la zone restent prioritaires."""
    propre = D.regles_zone(insee, zone)
    mere = D.regles_zone(insee, cible)
    full = D.regles_zone(insee, zone, completer_renvoi=True)
    for rub in mere:
        assert rub in full, (zone, rub)
    for rub, val in propre.items():
        for k, v in (val or {}).items():
            if isinstance(v, dict):
                attendu = {**((mere.get(rub) or {}).get(k) or {}), **v}
            else:
                attendu = v
            assert full[rub][k] == attendu, (zone, rub, k)


def test_implantation_lit_la_hauteur_par_renvoi_au3c():
    from labuse.implantation.regles import charger
    r = charger("97415", "AU3c")
    assert r.hauteur_egout.validee and r.hauteur_egout.valeur == 9.0
    assert r.pleine_terre.validee and r.pleine_terre.valeur == 40.0
    assert r.recul_voie.validee and r.recul_separatives.validee


# ---------------------------------------------------------------- 2. statut sans règle validée
def _regle(validee=True, absent=False, valeur=1.0):
    from labuse.implantation.regles import Regle
    return Regle(nom="x", valeur=valeur if validee else None, unite="m", validee=validee, absent=absent)


def _regles_stub(**surcharges):
    base = dict(hauteur_egout=_regle(), hauteur_faitage=_regle(), emprise_ces=_regle(), recul_voie=_regle(),
                recul_separatives=_regle(), pleine_terre=_regle(), prospect=None)
    base.update(surcharges)
    ns = SimpleNamespace(**base)
    ns.hauteur_plafond = ns.hauteur_egout if ns.hauteur_egout.validee else ns.hauteur_faitage
    ns.hauteur_non_chiffrable = ns.prospect is not None
    return ns


@pytest.mark.parametrize("cle", ["emprise_ces", "pleine_terre", "recul_voie", "recul_separatives"])
def test_statut_jamais_exploitable_si_regle_non_validee(cle):
    from labuse.implantation import controles as C
    scene = SimpleNamespace(objets=[], of=lambda k: [])
    terrain = SimpleNamespace(ppr_bleue=None)
    regles = _regles_stub(**{cle: _regle(validee=False)})
    assert C.statut_etude([], True, scene=scene, terrain=terrain, regles=regles) == "à compléter"


def test_statut_regle_silence_prouve_reste_exploitable():
    """Une règle « sans objet » citée (silence prouvé) n'est pas une règle manquante."""
    from labuse.implantation import controles as C
    scene = SimpleNamespace(objets=[], of=lambda k: [])
    terrain = SimpleNamespace(ppr_bleue=None)
    regles = _regles_stub(emprise_ces=_regle(validee=False, absent=True))
    assert C.statut_etude([], True, scene=scene, terrain=terrain, regles=regles) == "exploitable en pré-faisabilité"


def test_regles_manquantes_pour_chiffrer():
    """Sans hauteur ni reculs validés, aucune capacité n'est chiffrée : la fonction dit lesquelles manquent."""
    from labuse.implantation.moteur import regles_manquantes_pour_chiffrer
    assert regles_manquantes_pour_chiffrer(_regles_stub()) == []
    manque = regles_manquantes_pour_chiffrer(_regles_stub(hauteur_egout=_regle(validee=False),
                                                         hauteur_faitage=_regle(validee=False),
                                                         recul_voie=_regle(validee=False)))
    assert manque == ["hauteur maximale", "recul sur voie"]
    # un recul « sans objet » prouvé n'est pas manquant
    assert regles_manquantes_pour_chiffrer(_regles_stub(recul_separatives=_regle(validee=False, absent=True))) == []


# ---------------------------------------------------------------- 3. maximum / saisie / optimisation
def _it(logements, forme="barre", niveaux=3, batiments=1, shab=None, par_type=None):
    cap = SimpleNamespace(logements=logements, shab_estimee_m2=shab if shab is not None else 50.0 * logements,
                          par_type=par_type or {"T2": logements})
    scene = SimpleNamespace(objets=[SimpleNamespace(kind="batiment_emprise")] * batiments)
    return (None, (scene, cap), forme, niveaux)


def test_optimisation_jamais_plus_petite_que_votre_programme():
    """Une variante « Optimisation » a STRICTEMENT plus de logements que « Votre programme », sinon elle est
    absente (le nom promet l'inverse d'un plan plus petit)."""
    from labuse.implantation.moteur import _roles
    base = [_it(27, "barres_paralleles", 3, 2), _it(18, "barre", 3, 1)]   # 18 logts mais 1 bâtiment
    roles = dict((r, it) for r, it, _ in _roles(base, {"T2": 48}))
    assert roles["votre_programme"] is base[0]
    assert roles["optimisation"] is None


def test_optimisation_depasse_la_demande_couverte():
    from labuse.implantation.moteur import _roles
    base = [_it(30, "barre", 4), _it(28, "deux_barres", 3)]
    roles = dict((r, it) for r, it, _ in _roles(base, {"T2": 29}))
    assert roles["votre_programme"] is not None
    opt = roles["optimisation"]
    assert opt is None or opt[1][1].logements > 29


def test_message_ne_tient_pas_jamais_vide():
    """Chaque type tient séparément mais aucune implantation ne les réunit : le message le dit, sans
    liste vide (« ne tient pas : . »)."""
    from labuse.implantation.moteur import _message_ne_tient_pas
    regles = _regles_stub(hauteur_egout=_regle(valeur=9.0))
    conv = SimpleNamespace(hauteur_etage_m=3.0)
    faisables = [_it(30, par_type={"T2": 25, "T3": 5}), _it(22, par_type={"T2": 14, "T3": 8})]
    m = _message_ne_tient_pas(faisables, {"T2": 24, "T3": 8}, regles, conv)
    assert ": ." not in m and "ne tient pas :" in m
    assert "32" in m and "30" in m


def test_programme_maximum_couvre_fixes():
    from labuse.implantation.programme_maximum import ProgrammeMaximum
    pm = ProgrammeMaximum(fixes={"T3": 2}, parts={"T2": 100})
    assert pm.couvre_fixes({"T2": 10, "T3": 2})
    assert not pm.couvre_fixes({"T2": 10, "T3": 1})
    assert ProgrammeMaximum(fixes={}, parts={"T2": 100}).couvre_fixes({"T2": 3})


# ---------------------------------------------------------------- 4. stationnement senior / étudiant (Saint-Denis)
def test_saint_denis_foyers_residences_sociales_un_pour_trois():
    """DG XVII (p. 19) : « Foyers, résidences sociales : 1 place de stationnement pour 3 logements », arrondi à
    l'entier inférieur — vaut pour toutes les zones de la commune qui renvoient à ce barème."""
    from labuse.implantation.regles import charger
    for zone in ("Ui", "Ud"):
        b = charger("97411", zone).stationnement
        mods = [SimpleNamespace(pieces=2, surface_m2=50.0, type_logement="T2")] * 22
        e = b.exiger(mods, destination="senior")
        assert e.places_residents == 7, (zone, e)
        e3 = b.exiger(mods[:3], destination="senior")
        assert e3.places_residents == 1


def test_saint_denis_residences_universitaires():
    from labuse.implantation.regles import charger
    b = charger("97411", "Ud").stationnement
    mods = [SimpleNamespace(pieces=1, surface_m2=30.0, type_logement="T1")] * 30
    assert b.exiger(mods, destination="etudiant").places_residents == 22   # 30 × 0,75 = 22,5 → 22


# ---------------------------------------------------------------- 5. CES « sans objet » → non réglementé
def test_ces_sans_objet_lu_par_l_etude_seule():
    """Saint-André, art. 9 des zones U : « Sans objet. » → l'Étude lit un silence PROUVÉ (non réglementé) ;
    le lecteur partagé (Gabarit, Bilan) reste inchangé."""
    from labuse.implantation.regles import charger
    r = charger("97409", "UC")
    assert r.emprise_ces.absent and not r.emprise_ces.validee
    assert r.emprise_ces.citation == "Sans objet."
    assert "emprise_sol" not in D.regles_zone("97409", "UC")


def test_regle_sans_objet_porte_sa_citation():
    """Un silence prouvé (« Sans objet. ») est affiché AVEC sa citation et sa page (« non réglementé »)."""
    from labuse.implantation.regles import Regle
    r = Regle(nom="emprise au sol (CES)", valeur=None, unite="%", validee=False, absent=True,
              article="ARTICLE UC 9", page_pdf=40, citation="Sans objet.")
    assert r.citation_complete == "PLU art. ARTICLE UC 9 · p. 40 — « Sans objet. »"


# ---------------------------------------------------------------- 6. parcours (serveur)
def test_parcours_22_libelle_contrainte_nomme_sa_nature():
    from labuse.api.modules import libelle_contrainte
    assert libelle_contrainte("Classement sonore des voies (isolement acoustique)", "catégorie 3") == \
        "Classement sonore des voies — catégorie 3"
    long = "Espace boisé classé (EBC) — inconstructible, coupe et abattage soumis à autorisation"
    assert libelle_contrainte("Prescription du PLU (constructibilité)", long) == long


def test_parcours_4_entete_annonce_la_surface_du_plan():
    """L'en-tête de l'Étude annonce la SDP du plan dessiné et cite l'estimation rapide en comparaison
    (plus « surface à retenir 1 305 m² » au-dessus d'un plan de 2 295 m² qui tient)."""
    from labuse.exports.etude_faisabilite import surface_scenario
    p = {"_garde_fiche": {"sdp_max_m2": 1305}}
    v = {"resume": {"sdp_m2": 2295.0}, "stationnement": {"mode": "sous_sol"}, "controles": []}
    r = surface_scenario(p, v)
    assert r["phrase"].startswith("Surface de plancher du plan dessiné : 2 295 m²")
    assert "1 305 m²" in r["phrase"] and "Surface à retenir : 1 305" not in r["phrase"]
    assert "stationnement non déduit" not in r["phrase"]


def test_parcours_6_terrain_constructible_nomme():
    from labuse.implantation.planche import _tableau
    t = SimpleNamespace(contenance_totale_m2=1260.4, aire_hors_zone_m2=563.6)
    cap = SimpleNamespace(emprise_sol_m2=389.0, sdp_m2=1390.0, niveaux=4, surface_stationnement_m2=0.0,
                          pleine_terre_m2=685.0, places=20, places_imposees=20, logements=16, par_type={"T2": 16},
                          stationnement_mode="sous_sol", emprise_sous_sol_m2=503.0, rampe_m2=58.0)
    svg = _tableau(t, cap)
    assert "Terrain constructible (U/AU)" in svg and "Terrain (contenance)" not in svg


def test_parcours_11_tableau_et_note_insecables():
    import inspect
    from labuse.exports import etude_faisabilite as ef
    src = inspect.getsource(ef)
    i = src.index("Chaque nombre de ce tableau compte les objets dessinés sur le plan.")
    assert "break-inside:avoid" in src[i - 600:i]


def test_etudier_complet_refuse_sans_hauteur_validee(monkeypatch):
    """Le chemin de l'écran (`etudier_complet`) refuse AVANT toute recherche quand la hauteur n'est pas validée."""
    from labuse.implantation import moteur as M
    regles = SimpleNamespace(**vars(_regles_stub(hauteur_egout=_regle(validee=False),
                                                 hauteur_faitage=_regle(validee=False))), zone="Ud",
                             stationnement=SimpleNamespace(validee=False))
    regles.hauteur_plafond = regles.hauteur_faitage
    monkeypatch.setattr(M, "_charger", lambda *a, **k: (SimpleNamespace(), regles, "Ud"))
    monkeypatch.setattr(M, "_rechercher_avec_repli", lambda *a, **k: pytest.fail("recherche lancée sans règle"))
    with pytest.raises(M.EtudeHorsPerimetre) as e:
        M.etudier_complet(None, idus=["X"], type_projet=None)
    assert e.value.code == "regles_non_validees" and "hauteur maximale" in str(e.value)
