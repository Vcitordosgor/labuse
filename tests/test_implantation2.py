"""IMPLANTATION-2 LOT A — le moteur SERVI par l'API (payload, contrôles, programme, hypothèses).

On exerce le vrai moteur sur des terrains réels (marqués `reel`, rejoués au banc, jamais en CI) :
le payload servi est ASSEMBLÉ par `service.etudier_payload` et la route `POST /modules/etude` est
appelée en direct (sans serveur : respecte « une seule API à la fois »). Les invariants sont
RE-MESURÉS depuis la géométrie servie (GeoJSON 4326), pas crus sur parole.
"""
from __future__ import annotations

import os

import pytest
from shapely.geometry import shape
from shapely.ops import unary_union

from labuse.implantation.controles import ECHOUE, NON_APPLICABLE, NON_EFFECTUE, REUSSI
from labuse.implantation.moteur import IDUS_ETANG_SALE
from labuse.implantation.service import etudier_payload

pytestmark = pytest.mark.reel

_STATUTS = {"exploitable en pré-faisabilité", "à compléter", "simulation impossible", "ne tient pas"}


@pytest.fixture(autouse=True)
def _base_reelle():
    """REMISE-1 (Lot B) — rebranche l'engine GLOBAL de l'app sur la base applicative réelle
    (LABUSE_APP_DATABASE_URL) le temps du test. Les tests de ROUTE (`etude_implantation`) reçoivent
    `db=session_reelle`, mais le CALCUL (`modules._etudier_borne`) ouvre sa PROPRE `session_scope()`
    (moteur global) — sous pytest, conftest le pointe sur `labuse_test` (vide des parcelles témoins)
    → « parcelles introuvables ». En prod/au banc, le moteur global vise déjà la base servie ; ici on
    l'y pointe aussi. Même patron que test_a05_1_capacite_pdf_fiche._base_reelle."""
    from labuse import db as db_mod
    app_url = os.environ.get("LABUSE_APP_DATABASE_URL")
    if not app_url:
        pytest.skip("LABUSE_APP_DATABASE_URL absent — base applicative réelle inconnue")
    ancien_eng, ancien_sess = db_mod._engine, db_mod._Session
    db_mod._engine = db_mod.make_engine(app_url)
    db_mod._Session = None
    # COHERENCE-HOOK-1 — la route `etude_implantation` calcule dans un PROCESSUS SÉPARÉ « spawn »
    # (ETUDE-ASYNC-1) : le fils ne voit PAS `db_mod._engine` rebranché en mémoire, il relit
    # `LABUSE_DATABASE_URL` dans l'environnement — que conftest a épinglé sur `labuse_test` (vide
    # des parcelles témoins) → « parcelles introuvables ». On pointe donc AUSSI l'environnement
    # (hérité par le fils) sur la base applicative réelle le temps du test, restauré ensuite.
    ancien_url = os.environ.get("LABUSE_DATABASE_URL")
    os.environ["LABUSE_DATABASE_URL"] = app_url
    try:
        yield
    finally:
        db_mod._engine, db_mod._Session = ancien_eng, ancien_sess
        if ancien_url is None:
            os.environ.pop("LABUSE_DATABASE_URL", None)
        else:
            os.environ["LABUSE_DATABASE_URL"] = ancien_url


@pytest.fixture(scope="module")
def session_reelle():
    from sqlalchemy import text
    from sqlalchemy.orm import sessionmaker

    from labuse.db import make_engine

    url = os.environ.get("LABUSE_APP_DATABASE_URL")
    if not url:
        pytest.skip("LABUSE_APP_DATABASE_URL absent (base applicative non définie)")
    eng = make_engine(url=url)
    s = sessionmaker(bind=eng, future=True)()
    n = s.execute(text("SELECT count(*) FROM parcels WHERE idu = ANY(:i)"),
                  {"i": IDUS_ETANG_SALE}).scalar()
    if n != len(IDUS_ETANG_SALE):
        s.close()
        pytest.skip("parcelles témoins absentes de la base")
    yield s
    s.close()


@pytest.fixture(scope="module")
def payload(session_reelle):
    return etudier_payload(session_reelle, {"idus": IDUS_ETANG_SALE, "objectif": "equilibre"})


# --------------------------------------------------------------- forme du payload
def test_payload_entetes(payload):
    assert payload["moteur"]["livrable"] == "IMPLANTATION-2"
    assert payload["moteur"]["crs_carte"] == "EPSG:4326"
    e = payload["entrees"]
    assert e["idus"] == IDUS_ETANG_SALE
    assert e["type_projet"] == "collectif" and e["objectif"] == "equilibre"
    assert e["zone"]
    assert payload["statut_global"] in _STATUTS
    assert payload["hypotheses"]["profondeur_m"] > 0
    assert set(payload["hypotheses"]["surfaces"]) >= {"T2", "T3", "T4"}


def test_etang_sale_servi(payload):
    # témoin collectif exploitable : au moins un scénario, statut cohérent avec le 1er scénario.
    assert payload["scenarios"], "L'Étang-Salé doit être servi"
    assert payload["statut_global"] == payload["scenarios"][0]["statut_etude"]
    assert payload["message"] is None


def test_trois_chiffres_cles(payload):
    for sc in payload["scenarios"]:
        r = sc["resume"]
        assert set(r) == {"logements", "places", "sdp_m2"}
        assert isinstance(r["logements"], int) and r["logements"] > 0
        assert isinstance(r["places"], int) and r["places"] >= 0
        assert r["sdp_m2"] > 0


def test_scenarios_distincts(payload):
    sigs = [(sc["forme"], sc["niveaux"]) for sc in payload["scenarios"]]
    assert len(sigs) <= 3
    assert len(sigs) == len(set(sigs)), "les scénarios doivent être géométriquement distincts"


def test_controles_cinq_etats(payload):
    # ETUDE-V6 (Lot B) — 5ᵉ état « À confirmer » (ambiguïté donnée/texte : PPR, prospect, servitude, barème).
    from labuse.implantation.controles import A_CONFIRMER
    for sc in payload["scenarios"]:
        c = sc["controles_compte"]
        assert set(c) == {"reussi", "echoue", "non_effectue", "non_applicable", "a_confirmer"}
        for ct in sc["controles"]:
            assert ct["resultat"] in (REUSSI, ECHOUE, NON_EFFECTUE, NON_APPLICABLE, A_CONFIRMER)
            # VERROU : un « Réussi » n'existe jamais sans règle citée.
            if ct["resultat"] == REUSSI:
                assert ct["citation"] and str(ct["citation"]).strip(), \
                    f"« Réussi » sans citation : {ct['nom']}"
        # ETUDE-STATIONNEMENT-FIX-8 — un scénario servi ne porte aucun contrôle « Échoué » DUR ; les défauts
        # d'AMÉNAGEMENT hors-faisabilité (largeur de desserte, haie paysagère) sont montrés en rouge sans annuler
        # la capacité (verdict « À compléter »). À L'Étang-Salé l'accès dessiné (4 m) < 5 m exigés → desserte
        # en échec, le scénario reste servi.
        _hors_fais = {"Largeur de desserte", "Stationnement — haie paysagère"}
        _durs = [ct["nom"] for ct in sc["controles"] if ct["resultat"] == ECHOUE and ct["nom"] not in _hors_fais]
        assert _durs == [], f"contrôle DUR échoué sur un scénario servi : {_durs}"


def test_versions_moteur_et_regles(payload):
    assert payload["moteur"]["version_conventions"]
    lignes = payload["regles"]["lignes"]
    assert lignes, "les règles citées doivent être servies"
    # au moins une règle validée porte une citation (verrou « validée + citation »).
    assert any(r["validee"] and r.get("citation") for r in lignes)


# --------------------------------------------------------------- GeoJSON (carte)
def test_geojson_valide_et_sans_chevauchement(payload):
    for sc in payload["scenarios"]:
        fc = sc["geojson"]
        assert fc["type"] == "FeatureCollection" and fc["features"]
        sol = {}
        for f in fc["features"]:
            assert "kind" in f["properties"]
            g = shape(f["geometry"])
            assert g.is_valid, f"feature {f['properties']['kind']} invalide"
            k = f["properties"]["kind"]
            if k in ("batiment_emprise", "place", "allee", "acces", "espace_libre"):
                sol.setdefault(k, []).append(g)
        unions = {k: unary_union(v) for k, v in sol.items()}
        ks = list(unions)
        for i in range(len(ks)):
            for j in range(i + 1, len(ks)):
                inter = unions[ks[i]].intersection(unions[ks[j]]).area
                assert inter < 1e-9, f"chevauchement {ks[i]} ∩ {ks[j]}"


# --------------------------------------------------------------- programme saisi
def test_programme_saisi_qui_tient(session_reelle):
    # 4 T2 + 2 T3 : petit programme, doit tenir sur L'Étang-Salé (qui porte ~28 logts).
    prog = {"mode": "saisi", "lignes": [{"type": "T2", "nombre": 4, "surface_m2": 50},
                                        {"type": "T3", "nombre": 2, "surface_m2": 65}]}
    p = etudier_payload(session_reelle, {"idus": IDUS_ETANG_SALE, "programme": prog})
    assert p["scenarios"], "un petit programme doit tenir"
    assert p["entrees"]["programme_mode"] == "saisi"
    for sc in p["scenarios"]:
        assert sc["programme"]["par_type"].get("T2", 0) >= 4
        assert sc["programme"]["par_type"].get("T3", 0) >= 2


def test_programme_saisi_qui_ne_tient_pas(session_reelle):
    # Confronter la réponse publique aux T4 que la recherche a effectivement dessinés.
    prog = {"mode": "saisi", "lignes": [{"type": "T4", "nombre": 300, "surface_m2": 80}]}
    p = etudier_payload(session_reelle, {"idus": IDUS_ETANG_SALE, "programme": prog})
    assert p["scenarios"] == []
    assert p["statut_global"] == "ne tient pas"
    maximum_dessine = p["capacite_maximale"]["par_type"]["T4"]
    assert 0 < maximum_dessine < 300
    plan = next(v for v in p["variantes"] if v["ref"] == "votre_programme")
    assert plan["programme"]["par_type"] == {"T4": maximum_dessine}
    assert p["depassement"]["manquent"] == {"T4": 300 - maximum_dessine}
    assert p["message"] == f"ne tient pas : T4 : 300 demandés, {maximum_dessine} au mieux dessinés."


# --------------------------------------------------------------- hypothèses modifiables
def test_hypotheses_surcharge_recalcule(session_reelle, payload):
    # T2 porté à 90 m² (modules plus larges) → moins de logements qu'au défaut (recalcul effectif).
    base = payload["scenarios"][0]["resume"]["logements"]
    p = etudier_payload(session_reelle, {"idus": IDUS_ETANG_SALE,
                                         "hypotheses": {"surfaces": {"T2": 90, "T3": 95}}})
    assert p["hypotheses"]["surfaces"]["T2"] == 90
    assert p["scenarios"]
    gros = p["scenarios"][0]["resume"]["logements"]
    # ETUDE-STATIONNEMENT-FIX-6 — des logements plus grands ne peuvent PAS augmenter la capacité ; ils la
    # réduisent SAUF quand une autre contrainte plafonne déjà (ici, sur L'Étang-Salé, le raccord accès–voie
    # aérien borne la capacité avant la taille des modules → elle peut rester égale).
    assert gros <= base, "des logements plus grands ne doivent jamais augmenter la capacité"


# --------------------------------------------------------------- objectif pilote le rang
def test_objectif_pilote_le_rang(session_reelle):
    simple = etudier_payload(session_reelle, {"idus": IDUS_ETANG_SALE, "objectif": "plus_simple"})
    logts = etudier_payload(session_reelle, {"idus": IDUS_ETANG_SALE, "objectif": "plus_logements"})
    assert simple["scenarios"] and logts["scenarios"]
    # « projet plus simple » ne monte pas plus haut que « plus de logements ».
    assert simple["scenarios"][0]["niveaux"] <= logts["scenarios"][0]["niveaux"]


# --------------------------------------------------------------- la route POST /modules/etude
def test_route_etude_sert_les_scenarios(session_reelle):
    from labuse.api.modules import EtudeIn, etude_implantation

    out = etude_implantation(EtudeIn(idus=IDUS_ETANG_SALE), db=session_reelle)
    assert out["moteur"]["livrable"] == "IMPLANTATION-2"
    assert out["scenarios"]


def test_route_etude_entrees_invalides(session_reelle):
    from fastapi import HTTPException

    from labuse.api.modules import EtudeIn, etude_implantation

    with pytest.raises(HTTPException) as e1:
        etude_implantation(EtudeIn(idus=[]), db=session_reelle)
    assert e1.value.status_code == 400

    with pytest.raises(HTTPException) as e2:
        etude_implantation(EtudeIn(idus=IDUS_ETANG_SALE * 3), db=session_reelle)  # > 8
    assert e2.value.status_code == 400

    # COHERENCE-HOOK-1 — l'ancien 3ᵉ cas affirmait « type_projet=lotissement → 400 », vrai au
    # temps où seul le collectif était actif ; mais le moteur SERT désormais le lotissement
    # (`service._TYPES_PROJET` = {collectif, etudiante, senior, social, lotissement}). Ce cas ne
    # passait que par ACCIDENT : sous pytest le calcul « spawn » visait labuse_test (sans les
    # parcelles témoins) → 400 « parcelles introuvables » pour TOUT, lotissement compris. Le fils
    # pointant maintenant la base réelle (cf. _base_reelle), lotissement calcule un payload valide.
    # Garde remise en POSITIF : lotissement est un type servi, pas une entrée rejetée.
    out = etude_implantation(EtudeIn(idus=IDUS_ETANG_SALE, type_projet="lotissement"),
                             db=session_reelle)
    assert out["moteur"]["livrable"] == "ETUDE-V6-LOTISSEMENT" and out.get("lotissement")


# IMPLANTATION-4 (planche) — le payload sert la PLANCHE (SVG « façon archi »), et le VERROU tient :
# le nombre de places NUMÉROTÉES dessinées sur la planche = le nombre de places du résumé (= objets).
def test_planche_servie_places_numerotees_egalent_objets(payload):
    import re
    sc = payload["scenarios"][0]
    svg = sc.get("planche_svg") or ""
    assert svg and 'class="planche"' in svg and 'id="g-places"' in svg
    gpl = re.search(r'<g id="g-places".*?</g>', svg, flags=re.S)
    n_num = len(re.findall(r'>\d+</text>', gpl.group(0))) if gpl else 0
    assert n_num == sc["resume"]["places"]


# IMPLANTATION-4 (coupe) — le payload sert la COUPE DE PRINCIPE (SVG), avec les niveaux NOMMÉS
# (RDC, R+1…) : autant d'étiquettes de niveau que de niveaux du scénario.
def test_coupe_servie_niveaux_nommes(payload):
    import re
    sc = payload["scenarios"][0]
    svg = sc.get("coupe_svg") or ""
    assert svg and 'class="coupe"' in svg and ">RDC<" in svg
    labs = set(re.findall(r'>(RDC|R\+\d+)<', svg))
    assert len(labs) == sc["niveaux"]


# IMPLANTATION-4 (recette Vic, item 1) — la PPR SERVIE est HACHURÉE sur la planche (pas seulement dans
# la légende). Saint-Denis a une PPR rouge + bleue ; l'Étang-Salé n'en a pas.
def test_planche_ppr_hachuree_si_servie(session_reelle):
    import re
    from labuse.implantation.moteur import IDUS_SAINT_DENIS
    p = etudier_payload(session_reelle, {"idus": IDUS_SAINT_DENIS, "objectif": "equilibre"})
    svg = p["scenarios"][0].get("planche_svg") or ""
    # un <polygon> (pas un <rect> de légende) rempli d'une hachure PPR
    drawn = re.findall(r'<polygon[^>]*fill="url\(#ppr[b]?\)"', svg)
    assert drawn, "PPR servie à Saint-Denis mais non hachurée sur la planche"


def test_planche_sans_ppr_pas_de_hachure(payload):
    import re
    svg = payload["scenarios"][0].get("planche_svg") or ""
    assert not re.findall(r'<polygon[^>]*fill="url\(#ppr', svg)   # Étang-Salé : aucune PPR dessinée


# IMPLANTATION-4 (recette Vic, item 5) — « ce qui limite la capacité » est servi (une ligne non vide).
def test_limite_capacite_servie(payload):
    assert payload["scenarios"][0].get("limite_capacite")
    # La limite annoncée sur le scénario au maximum doit pouvoir être relue dans les essais.
    stat = next(f for f in payload["facteurs_limitants"] if f["facteur"] == "stationnement aérien")
    assert stat["limitant"] and stat["impact_logements"] > 0
    assert stat["detail"] in payload["scenarios"][0]["limite_capacite"]
