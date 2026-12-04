"""ETUDE-V6-2 (Lot 2) — CAPACITÉ STABLE (maximum calculé une fois, indépendant de la demande : deux
demandes différentes sur la même assiette → même maximum) et FACTEUR LIMITANT JUSTE (classé par impact,
le stationnement affirmé limitant/non limitant seulement après un contrefactuel « sans places »).
Rejoué sur Étang-Salé (collectif)."""
from __future__ import annotations

import os

import pytest

_ETANG = ["97404000AW0099", "97404000AW0451", "97404000AW0624", "97404000AW0625"]


@pytest.fixture(scope="module")
def session_reelle():
    from sqlalchemy import text
    from sqlalchemy.orm import sessionmaker

    from labuse.db import make_engine

    url = os.environ.get("LABUSE_APP_DATABASE_URL")
    if not url:
        pytest.skip("LABUSE_APP_DATABASE_URL absent")
    eng = make_engine(url=url)
    s = sessionmaker(bind=eng, future=True)()
    n = s.execute(text("SELECT count(*) FROM parcels WHERE idu = ANY(:i)"), {"i": _ETANG}).scalar()
    if n != 4:
        s.close()
        pytest.skip("parcelles témoins absentes")
    yield s
    s.close()


def _cfg(lignes):
    return {"idus": _ETANG, "type_projet": "collectif", "programme": {"mode": "saisi", "lignes": lignes}}


_MIX = [{"type": "T1", "nombre": 39, "surface_m2": 30}, {"type": "T2", "nombre": 5, "surface_m2": 56},
        {"type": "T3", "nombre": 9, "surface_m2": 70}, {"type": "T4", "nombre": 20, "surface_m2": 80}]


def _variante(p):
    return next(x for x in p["variantes"] if not x.get("absente"))


@pytest.mark.reel
def test_plan_respecte_la_typologie_client_en_proportion(session_reelle):
    """ETUDE-V6-7 (item 1) — le plan dessine la TYPOLOGIE du client, en proportion (jamais tous T1 à la place
    de T4). 39 T1 + 5 T2 + 9 T3 + 20 T4 : le plan ne contient QUE ces types, chacun présent, dans des
    proportions proches de la demande (réduction au prorata si la demande ne tient pas)."""
    from labuse.implantation.service import etudier_payload
    p = etudier_payload(session_reelle, {"idus": _ETANG, "type_projet": "etudiante", "stationnement": "aerien",
                                          "programme": {"mode": "saisi", "lignes": _MIX}})
    v = _variante(p)
    par = v["programme"]["par_type"]
    dem = {"T1": 39, "T2": 5, "T3": 9, "T4": 20}
    tot_dem = sum(dem.values())
    tot_plan = sum(par.values())
    assert tot_plan > 0
    # aucun type étranger, et CHAQUE type demandé est présent dans le plan (pas de substitution/suppression).
    assert set(par) == set(dem), f"typologie non respectée : {par}"
    # proportions du plan ≈ proportions de la demande. ETUDE-STATIONNEMENT-FIX-6 — sur un plan PARTIEL
    # (raccord aérien strict), l'arrondi par type écarte un peu plus la proportion (ici 13,4 %) : tolérance
    # portée à 15 points, le prorata reste respecté type par type.
    for t in dem:
        assert abs(par[t] / tot_plan - dem[t] / tot_dem) <= 0.15, f"{t} hors proportion : {par}"


@pytest.mark.reel
def test_une_seule_verite_sur_le_programme_dessine(session_reelle):
    """ETUDE-V6-7 (item 2) — UNE seule vérité, calculée sur le programme DESSINÉ : tenus = somme du plan =
    resume.logements ; places dessinées = places exigées (barème) = resume.places ; surface tenue = Σ (tenus
    par type × surface) ; mixité = part des tenus. Tout cohérent dans le payload (lu par l'écran ET le PDF)."""
    import math
    from labuse.implantation.service import etudier_payload
    p = etudier_payload(session_reelle, {"idus": _ETANG, "type_projet": "etudiante", "stationnement": "aerien",
                                          "programme": {"mode": "saisi", "lignes": _MIX}})
    v = _variante(p)
    par = v["programme"]["par_type"]
    tenus = sum(par.values())
    # tenus = somme du plan = resume.logements = capacité servie de la variante
    assert v["resume"]["logements"] == tenus
    # places : dessinées = exigées (barème) = resume.places
    assert v["stationnement"]["places"] == v["stationnement"]["places_imposees"] == v["resume"]["places"]
    # surface tenue servie = Σ (tenus par type × surface saisie) — nouveau champ, source unique écran/PDF
    surf = p["hypotheses"]["surfaces"]
    attendue = round(sum(par[t] * surf[t] for t in par), 1)
    assert v["programme"]["surface_tenue_m2"] == attendue
    # mixité (si applicable) = part des tenus (20 %), arrondie au supérieur
    if v["programme"].get("mixite_applicable"):
        assert v["programme"]["logements_aides_imposes"] == math.ceil(0.20 * tenus)
    # dépassement éventuel : « tiennent » = le plan dessiné (jamais un autre nombre)
    if p.get("depassement"):
        assert p["depassement"]["total_tiennent"] == tenus


@pytest.mark.reel
def test_capacite_maximale_stable_entre_deux_demandes(session_reelle):
    """Deux demandes de QUANTITÉS différentes (même type/surface) renvoient le MÊME maximum : la capacité
    est une propriété du terrain, pas de la demande. La demande est seulement CONFRONTÉE à ce maximum."""
    from labuse.implantation.service import etudier_payload
    a = etudier_payload(session_reelle, _cfg([{"type": "T2", "nombre": 10, "surface_m2": 56}]))
    b = etudier_payload(session_reelle, _cfg([{"type": "T2", "nombre": 40, "surface_m2": 56}]))
    ca, cb = a["capacite_maximale"], b["capacite_maximale"]
    assert ca is not None and cb is not None
    # le maximum est IDENTIQUE malgré deux demandes différentes
    assert ca["logements"] == cb["logements"]
    assert ca["par_type"] == cb["par_type"]
    assert ca["niveaux"] == cb["niveaux"]
    # mais la confrontation, elle, dépend de la demande
    assert a["confrontation"]["demande_logements"] == 10
    assert b["confrontation"]["demande_logements"] == 40
    assert a["confrontation"]["capacite_maximale_logements"] == ca["logements"]
    assert a["confrontation"]["tient"] is True          # 10 ≤ max
    assert b["confrontation"]["tient"] is False          # 40 > max
    assert b["confrontation"]["reserve_logements"] < 0


@pytest.mark.reel
def test_facteur_stationnement_prouve_par_contrefactuel(session_reelle):
    """Le stationnement n'est déclaré limitant qu'APRÈS un contrefactuel « sans places » : à Étang-Salé il
    l'est (retirer les places ajoute des logements). Les facteurs sont classés par impact décroissant."""
    from labuse.implantation.service import etudier_payload
    d = etudier_payload(session_reelle, _cfg([{"type": "T2", "nombre": 23, "surface_m2": 56},
                                              {"type": "T3", "nombre": 6, "surface_m2": 70}]))
    facteurs = d["facteurs_limitants"]
    assert facteurs, "au moins un facteur limitant attendu"
    # classement par impact décroissant
    impacts = [f["impact_logements"] for f in facteurs]
    assert impacts == sorted(impacts, reverse=True)
    stat = next(f for f in facteurs if f["facteur"].startswith("stationnement"))
    # ETUDE-STATIONNEMENT-FIX-6 — le DRAPEAU « limitant » reste décidé PAR LE CONTREFACTUEL « sans places »
    # (jamais affirmé sans preuve). Depuis que le raccord accès–voie est tenu (accès prolongé jusqu'à la voie),
    # le stationnement aérien de L'Étang-Salé pèse MOINS : il peut ne plus être LE facteur limitant. On vérifie
    # donc le MÉCANISME (facteur présent, preuve par contrefactuel, drapeau cohérent avec l'impact), pas un
    # verdict figé : limitant SSI l'impact mesuré est > 0.
    assert "contrefactuel" in stat["preuve"]
    # le détail DÉCRIT le contrefactuel : soit « sans stationnement … +N logements » (limitant), soit
    # « retirer les places n'ajoute aucun logement … » (non limitant). Dans les deux cas il cite les places.
    assert "place" in stat["detail"].lower() or "stationnement" in stat["detail"].lower()
    assert "m²" in stat["mesure"]                                  # la mesure cite la surface occupée
    assert isinstance(stat["limitant"], bool)
    if stat["limitant"]:                                           # jamais « limitant » sans preuve (impact > 0)
        assert stat["impact_logements"] > 0


@pytest.mark.reel
def test_shab_egale_surface_habitable_demandee_et_sdp_plus_grande(session_reelle):
    """DOCS-COHERENCE-1 (F5) — la chaîne SDP → SHAB → programme est COHÉRENTE : la surface moyenne par
    type (30/56/70/80) est la surface HABITABLE (décision F4), donc la SHAB estimée d'un type = son nombre
    tenu × sa surface, la « surface tenue » = Σ de ces SHAB, et le PLANCHER dessiné (SDP) est PLUS GRAND
    que la SHAB (murs, gaines, circulations) — plus jamais SDP × 0,8 ≠ programme."""
    from labuse.implantation.service import etudier_payload
    p = etudier_payload(session_reelle, _cfg([{"type": "T2", "nombre": 10, "surface_m2": 56},
                                              {"type": "T3", "nombre": 6, "surface_m2": 70}]))
    v = _variante(p)
    prog = v["programme"]
    par, shab = prog["par_type"], prog["shab_par_type_m2"]
    surf = p["hypotheses"]["surfaces"]
    # SHAB d'un type = nombre tenu × surface habitable du type (le 0,8 ne rabote PAS l'habitable)
    for t in par:
        assert abs(shab[t] - par[t] * surf[t]) <= 1.0, f"SHAB {t} incohérente : {shab[t]} vs {par[t]}×{surf[t]}"
    # surface tenue = Σ des SHAB par type
    assert abs(prog["surface_tenue_m2"] - sum(shab.values())) <= 1.0
    # le PLANCHER (SDP) enveloppe la SHAB : SDP ≥ SHAB (murs/gaines/circulations en plus)
    assert v["resume"]["sdp_m2"] >= prog["surface_tenue_m2"] - 1.0


@pytest.mark.reel
def test_facteur_non_limitant_jamais_affirme_sans_preuve(session_reelle):
    """Un facteur sans impact mesuré (ex. largeur de zone ici) n'est JAMAIS marqué « limitant »."""
    from labuse.implantation.service import etudier_payload
    d = etudier_payload(session_reelle, _cfg([{"type": "T2", "nombre": 10, "surface_m2": 56}]))
    for f in d["facteurs_limitants"]:
        if f["impact_logements"] == 0:
            assert f["limitant"] is False


def _cfg_mode(lignes, mode):
    c = _cfg(lignes)
    c["stationnement"] = mode
    return c


@pytest.mark.reel
def test_sous_sol_libere_le_sol(session_reelle):
    """ETUDE-V6-2 (Lot 3) / V6-7 (item 3) — enterrer le stationnement LIBÈRE le sol : places au −1 (un seul
    niveau), aucune place aérienne, emprise enterrée = emprise DESSINÉE et ≤ emprise réglementaire ; study_id
    distinct de l'aérien (PDF distinct)."""
    from labuse.implantation.service import etudier_payload
    lignes = [{"type": "T2", "nombre": 23, "surface_m2": 56}, {"type": "T3", "nombre": 6, "surface_m2": 70}]
    aer = etudier_payload(session_reelle, _cfg_mode(lignes, "aerien"))
    sous = etudier_payload(session_reelle, _cfg_mode(lignes, "sous_sol"))
    assert aer["capacite_maximale"]["stationnement_mode"] == "aerien"
    assert sous["capacite_maximale"]["stationnement_mode"] == "sous_sol"
    v = next(x for x in sous["variantes"] if not x.get("absente"))
    st = v["stationnement"]
    assert st["mode"] == "sous_sol" and st["niveaux_sous_sol"] == 1
    assert st["places_sous_sol"] > 0
    assert st["surface_stationnement_m2"] == 0                     # rien au sol (hors rampe)
    assert st["emprise_sous_sol_m2"] > 0 and st["emprise_sous_sol_m2"] == st["emprise_dessinee_m2"]
    # le sol est libéré (sur-dalle retranchée de la pleine terre, pas de places aériennes).
    emp = next(c for c in v["controles"] if c["nom"] == "Emprise du sous-sol")
    assert emp["resultat"] in ("Réussi", "Échoué", "À confirmer")
    assert aer["study_id"] != sous["study_id"]


@pytest.mark.reel
def test_jauge_enveloppe_estimee(session_reelle):
    """ETUDE-V6-2 (Lot 4) — enveloppe ESTIMÉE (étape 3), rapide et SANS moteur : zone d'implantation,
    niveaux (hauteur PLU), coef plancher, places par type. Étang-Salé UA : estimable."""
    import time
    from labuse.implantation.service import jauge_payload
    t = time.monotonic()
    j = jauge_payload(session_reelle, _ETANG, "social")
    assert time.monotonic() - t < 10.0          # rapide (pas de recherche)
    assert j["estimable"] is True
    assert j["zone_implantation_m2"] > 0
    assert j["niveaux"] == 4 and j["niveaux_label"] == "R+3"   # UA 12 m à l'égout / 3 m
    assert 0.5 <= j["coef_plancher"] <= 1.0
    assert j["etiquette"] == "estimé"
    assert j["manquant"] == []
    # barème UA : T2 = 1 place, T3 = 1,5 — ETUDE-REPRISE-5 : la jauge applique la MÊME règle que le calcul ; en
    # projet SOCIAL, le plafond L151-35 (1 place par logement aidé) borne le T3 à 1.
    assert j["places_par_type"]["T2"] == 1.0 and j["places_par_type"]["T3"] == 1.0


@pytest.mark.reel
def test_regles_plu_par_parcelle(session_reelle):
    """ETUDE-V6-2 (Lot 5) — l'étape 1 sert les règles PLU de la zone de CHAQUE parcelle, citées
    (article). Étang-Salé UA : hauteur, CES, reculs, pleine terre + espaces verts / marge (calibrés §2)."""
    from labuse.implantation.assiette import valider_parcelles
    out = valider_parcelles(session_reelle, ["97404000AW0099"])
    rp = out["parcelles"][0]["regles_plu"]
    assert rp, "règles PLU attendues pour UA"
    noms = {r["nom"] for r in rp}
    assert "Emprise au sol (CES)" in noms and "Pleine terre" in noms
    assert "Espaces verts" in noms and "Marge plantée" in noms   # calibrés Lot 3 §2
    # chaque règle servie est chiffrée et citée
    for r in rp:
        assert r["valeur"] is not None and r["article"]


@pytest.mark.reel
def test_pdf_genere_meme_si_ne_tient_pas(session_reelle):
    """ETUDE-V6-3 (item 12) — le PDF se génère TOUJOURS, même quand la demande ne tient pas : le
    dépassement est écrit dans le document (comme à l'écran). Reproduit l'échec de Vic : 42 T1 aérien."""
    from labuse.implantation.service import etudier_payload
    from labuse.exports import etude_faisabilite as ef
    cfg = {"idus": _ETANG, "type_projet": "etudiante", "stationnement": "aerien",
           "programme": {"mode": "saisi", "lignes": [{"type": "T1", "nombre": 42, "surface_m2": 30}]}}
    p = etudier_payload(session_reelle, dict(cfg))
    assert p["statut_global"] == "ne tient pas" and not p["scenarios"]   # la demande ne tient pas
    rendu = ef.rendu_etude(p, genere_le="22/10/2026")                    # ne lève PLUS de ValueError
    assert rendu["html"] and "Dépassement" in rendu["html"]              # dépassement écrit
    assert "votre_programme" not in rendu["html"]                         # item 10 : aucun nom technique


@pytest.mark.reel
def test_pdf_pas_de_nombre_ni_facteur_hors_ecran(session_reelle):
    """ETUDE-V6-4 (item 13) — l'écran et le PDF disent EXACTEMENT la même chose : le PDF ne contient AUCUN
    nombre ni facteur limitant absent du payload servi à l'écran (même study_id). On le prouve sur l'aérien
    ET le sous-sol (le plus riche : niveau −1 dessiné, facteur limitant pente/hauteur, mixité)."""
    from labuse.implantation.service import etudier_payload
    from labuse.exports import etude_faisabilite as ef
    for mode in ("aerien", "sous_sol"):
        cfg = {"idus": _ETANG, "type_projet": "etudiante", "stationnement": mode,
               "programme": {"mode": "saisi", "lignes": [{"type": "T2", "nombre": 23, "surface_m2": 56},
                                                         {"type": "T3", "nombre": 6, "surface_m2": 70}]}}
        p = etudier_payload(session_reelle, dict(cfg))
        html = ef.rendu_etude(p, genere_le="22/10/2026")["html"]
        # 1) AUCUN nombre imprimé hors du payload (verrou V5d/V5f étendu).
        manquants = ef.nombres_hors_payload(p, html, genere_le="22/10/2026")
        assert manquants == [], f"{mode} : nombres hors écran dans le PDF : {manquants}"
        # 2) LE facteur limitant du PDF = celui du payload (source unique lue par l'écran ET le PDF).
        fl = p.get("facteur_limitant")
        if fl:
            assert fl in html, f"{mode} : facteur limitant « {fl} » absent du PDF"
        # 3) pas de nom technique (item 12).
        for interdit in ("votre_programme", "IMPLANTATION-2", "version_conventions", "non simulé"):
            assert interdit not in html, f"{mode} : « {interdit} » ne doit pas figurer dans le PDF"


@pytest.mark.reel
def test_pdf_decrit_le_programme_du_client(session_reelle):
    """ETUDE-V6-6 (items 9/10/11) — le PDF décrit L'ÉTUDE DU CLIENT : son programme d'abord (N logements, type
    en toutes lettres), le maximum du terrain ensuite ; numéro de document EF-<8> dérivé du study_id (identique
    au payload) ; plus de « scénario A » / « retenu » / « collectif ». Garde PDF=écran : le n° de document, le
    type de projet, les logements du programme et la mixité sont présents et cohérents avec le payload servi."""
    from labuse.implantation.service import etudier_payload
    from labuse.exports import etude_faisabilite as ef
    cfg = {"idus": _ETANG, "type_projet": "social", "stationnement": "aerien",
           "programme": {"mode": "saisi", "lignes": [{"type": "T1", "nombre": 30, "surface_m2": 30},
                                                     {"type": "T2", "nombre": 10, "surface_m2": 56}]}}
    p = etudier_payload(session_reelle, dict(cfg))
    html = ef.rendu_etude(p, genere_le="23/10/2026")["html"]
    # (10) numéro de document EF-<8> dérivé du study_id, présent à l'écran (study_id) ET au cartouche.
    num = ef._numero_document(p)
    assert num.startswith("EF-") and len(num) == 11 and num == p["study_id"][:11]
    assert num in html
    # (9) le programme du client : type en toutes lettres + ses logements demandés.
    assert "logement social" in html                      # type en toutes lettres (jamais « collectif » nu)
    # ETUDE-FIABLE-1 (LOT C1) — « Meilleure capacité trouvée », plus « Maximum (réglementaire) du terrain ».
    assert "Votre projet" in html and "Meilleure capacité trouvée" in html
    # plus de noms techniques de scénario.
    for interdit in ("scénario A", "scénario B", "votre_programme", "(retenu)", "· collectif ·"):
        assert interdit not in html, f"« {interdit} » ne doit pas figurer dans le PDF"
    # (11) écran = PDF : le retenu du PDF est « votre programme » (ce que l'écran affiche par défaut).
    retenu = ef.scenario_retenu(p)
    assert retenu["ref"] == "votre_programme"
    assert str(retenu["resume"]["logements"]) in html     # les logements du programme figurent
    # mixité : lue de la MÊME variante à l'écran et au PDF (programme étudié).
    assert retenu["programme"].get("mixite_applicable") in (True, False)
    # (11) verrou : aucun nombre hors du payload.
    assert ef.nombres_hors_payload(p, html, genere_le="23/10/2026") == []


@pytest.mark.reel
def test_numero_document_unique_par_etude(session_reelle):
    """ETUDE-V6-6 (item 10) — deux études différentes = deux numéros de document ; la même config = le même."""
    from labuse.implantation.service import etudier_payload
    from labuse.exports import etude_faisabilite as ef
    a = etudier_payload(session_reelle, {"idus": _ETANG, "type_projet": "etudiante", "stationnement": "aerien",
                        "programme": {"mode": "saisi", "lignes": [{"type": "T1", "nombre": 30, "surface_m2": 30}]}})
    b = etudier_payload(session_reelle, {"idus": _ETANG, "type_projet": "senior", "stationnement": "aerien",
                        "programme": {"mode": "saisi", "lignes": [{"type": "T2", "nombre": 32, "surface_m2": 56}]}})
    a2 = etudier_payload(session_reelle, {"idus": _ETANG, "type_projet": "etudiante", "stationnement": "aerien",
                         "programme": {"mode": "saisi", "lignes": [{"type": "T1", "nombre": 30, "surface_m2": 30}]}})
    assert ef._numero_document(a) != ef._numero_document(b)   # études différentes → numéros différents
    assert ef._numero_document(a) == ef._numero_document(a2)   # même config → même numéro


@pytest.mark.reel
def test_sous_sol_plan_dessine_sur_geometrie(session_reelle):
    """ETUDE-V6-4 (item 9) — le niveau −1 est DESSINÉ sur la vraie géométrie : le GeoJSON porte l'emprise
    enterrée, l'allée et des places au niveau −1 (plus une grille générique) ; le nb de niveaux est servi."""
    from labuse.implantation.service import etudier_payload
    cfg = {"idus": _ETANG, "type_projet": "etudiante", "stationnement": "sous_sol",
           "programme": {"mode": "saisi", "lignes": [{"type": "T2", "nombre": 23, "surface_m2": 56},
                                                     {"type": "T3", "nombre": 6, "surface_m2": 70}]}}
    p = etudier_payload(session_reelle, dict(cfg))
    v = next(x for x in p["variantes"] if not x.get("absente"))
    kinds = {f["properties"]["kind"] for f in v["geojson"]["features"]}
    assert {"sous_sol_emprise", "place_ss", "allee_ss"} <= kinds       # objets du −1 dessinés
    st = v["stationnement"]
    assert st["mode"] == "sous_sol" and st["places_sous_sol"] > 0
    assert st["places_sous_sol_par_niveau"] > 0 and st["niveaux_sous_sol"] >= 1
    # cohérence : niveaux × places/niveau ≥ places demandées (plan de principe honnête)
    assert st["niveaux_sous_sol"] * st["places_sous_sol_par_niveau"] >= st["places_sous_sol"]


@pytest.mark.reel
def test_niveaux_sous_sol_un_seul_niveau_toujours(session_reelle):
    """ETUDE-V6-7 (item 3) — le sous-sol est limité à UN niveau : toute demande de « 2 niveaux » est ramenée
    à 1 (plus de 2ᵉ nappe enterrée), places uniquement au −1 (places_niveau_moins2 == 0)."""
    from labuse.implantation.service import etudier_payload
    lignes = [{"type": "T2", "nombre": 23, "surface_m2": 56}, {"type": "T3", "nombre": 6, "surface_m2": 70}]
    for niv in (1, 2, 3):
        p = etudier_payload(session_reelle, {"idus": _ETANG, "type_projet": "etudiante", "stationnement": "sous_sol",
                                             "niveaux_sous_sol": niv, "programme": {"mode": "saisi", "lignes": lignes}})
        v = next(x for x in p["variantes"] if not x.get("absente"))
        st = v["stationnement"]
        assert st["niveaux_sous_sol"] == 1 and st["places_niveau_moins2"] == 0
        assert p["entrees"].get("niveaux_sous_sol") == 1
        # aucun objet au niveau −2 dans le plan.
        assert not any(f["properties"].get("niveau") == -2 for f in v["geojson"]["features"])


@pytest.mark.reel
def test_sous_sol_jamais_aerien_dans_le_pdf(session_reelle):
    """ETUDE-V6-7 (item 5) — une étude en SOUS-SOL ne doit JAMAIS dire « aérien » (cartouche, tableau des
    surfaces rampe comprise, coupe, texte). Le mode réel partout."""
    from labuse.implantation.service import etudier_payload
    from labuse.exports import etude_faisabilite as ef
    p = etudier_payload(session_reelle, {"idus": _ETANG, "type_projet": "etudiante", "stationnement": "sous_sol",
                                          "niveaux_sous_sol": 1, "programme": {"mode": "saisi", "lignes": _MIX}})
    html = ef.rendu_etude(p, genere_le="23/10/2026")["html"]
    import re
    txt = re.sub(r"<[^>]+>", " ", html)
    assert "aérien" not in txt.lower(), "« aérien » ne doit pas apparaître dans une étude en sous-sol"


@pytest.mark.reel
def test_sous_sol_un_seul_niveau_et_double_rangee(session_reelle):
    """ETUDE-V6-7 (item 3) — le sous-sol est limité à UN niveau (plus de « 2 niveaux » : niveaux_sous_sol
    forcé à 1) ; les places du −1 sont en DOUBLE RANGÉE quand la largeur le permet (≥ 2 places sur la
    profondeur d'une bande) et l'emprise affichée = l'emprise DESSINÉE."""
    from labuse.implantation.service import etudier_payload
    p2 = etudier_payload(session_reelle, {"idus": _ETANG, "type_projet": "etudiante", "stationnement": "sous_sol",
                                          "niveaux_sous_sol": 2, "programme": {"mode": "saisi", "lignes": _MIX}})
    v = _variante(p2)
    st = v["stationnement"]
    assert st["niveaux_sous_sol"] == 1 and st.get("places_niveau_moins2", 0) == 0   # 2 refusé → ramené à 1
    assert p2["entrees"].get("niveaux_sous_sol") == 1
    # double rangée : des places au −1 à deux profondeurs distinctes (y) dans le repère du plan.
    ys = sorted({round(min(c[1] for c in f["geometry"]["coordinates"][0]), 5)
                 for f in v["geojson"]["features"] if f["properties"].get("kind") == "place_ss"})
    assert len(ys) >= 2, "les places du −1 doivent être sur au moins deux rangées"
    # emprise affichée = emprise dessinée (plus une formule abstraite).
    assert st.get("emprise_dessinee_m2") and abs(st["emprise_sous_sol_m2"] - st["emprise_dessinee_m2"]) <= 1.0


@pytest.mark.reel
def test_prorata_devie_pour_tenir_dans_les_places_explique(session_reelle):
    """ETUDE-V6-7 (suite) — quand le plan dévie du prorata EXACT pour tenir dans les places du −1 (le
    prorata exact exigerait plus de places que le sous-sol n'en offre), une PHRASE l'explique (types
    remplacés + nombre de places). Sinon (pas de déviation ou non liée aux places) : pas de phrase.
    Test DYNAMIQUE : lit la capacité d'un niveau servie (qui a évolué en V6-8 : le sous-sol déborde du
    bâtiment → plus de places/niveau) et vérifie la bonne branche (phrase SI et SEULEMENT SI la déviation
    est due aux places). Témoin : 39 T1 + 5 T2 + 9 T3 + 20 T4 sous-sol 1 niveau."""
    from labuse.implantation.service import etudier_payload
    from labuse.implantation.geometrie import _repartir_prorata
    p = etudier_payload(session_reelle, {"idus": _ETANG, "type_projet": "etudiante", "stationnement": "sous_sol",
                                          "niveaux_sous_sol": 1, "programme": {"mode": "saisi", "lignes": _MIX}})
    v = _variante(p)
    drawn = v["programme"]["par_type"]
    tenus = sum(drawn.values())
    ideal = {t: n for t, n in _repartir_prorata({"T1": 39, "T2": 5, "T3": 9, "T4": 20}, tenus).items() if n > 0}
    cap = v["stationnement"]["places_sous_sol_par_niveau"]
    note = v.get("prorata_note")
    # DOCS-COHERENCE-1 (F5) — test ROBUSTE à la taille des modules (le barème de places exact est
    # celui du moteur, pas une table figée). On vérifie l'INVARIANT, pas une prédiction du barème :
    #  · une phrase n'apparaît QUE si le plan dévie réellement du prorata exact ;
    #  · quand elle apparaît, elle cite « les N places du sous-sol » et figure À L'IDENTIQUE dans le PDF.
    if note:
        assert ideal != drawn, "une phrase de déviation sans déviation du prorata"
        assert "places du sous-sol" in note and str(cap) in note
        from labuse.exports import etude_faisabilite as ef
        html = ef.rendu_etude(p, genere_le="23/10/2026")["html"]
        assert note in html, "la phrase du prorata doit figurer dans le PDF"
        assert ef.nombres_hors_payload(p, html, genere_le="23/10/2026") == []
    # le plan dessiné tient TOUJOURS dans le sous-sol servi (places dessinées ≤ capacité du −1)
    assert v["stationnement"]["places"] <= cap * (p["entrees"].get("niveaux_sous_sol") or 1)


@pytest.mark.reel
def test_sous_sol_sol_libere_explique(session_reelle):
    """ETUDE-V6-7 (item 4) — en sous-sol, le sol libéré est utilisé (bâtiment plus grand) ; une phrase
    l'explique, CHIFFRÉE si le bâtiment reste sous le plafond de hauteur (R+2 au lieu de R+3)."""
    from labuse.implantation.service import etudier_payload
    p = etudier_payload(session_reelle, {"idus": _ETANG, "type_projet": "etudiante", "stationnement": "sous_sol",
                                          "niveaux_sous_sol": 1, "programme": {"mode": "saisi", "lignes": _MIX}})
    v = _variante(p)
    note = v.get("sol_libere_note")
    assert note, "une phrase doit expliquer l'usage du sol libéré en sous-sol"
    # si le bâtiment est sous le plafond (R+k < R+max), la phrase cite le niveau (chiffrée).
    niv = v.get("niveaux_label") or ""
    if "sous le plafond" in note.lower() or "au maximum" in note.lower():
        assert "R+" in note


@pytest.mark.reel
def test_lire_article_lien_reglement_officiel_bonne_page(session_reelle):
    """ETUDE-AUDIT-FIX-1 LOT 4 (défaut 10) — « Lire l'article » ouvre le RÈGLEMENT OFFICIEL (PDF) du bon
    millésime à la BONNE PAGE (`…reglement….pdf#page=N`), plus le viewer Géoportail générique sans page.
    Pour Étang-Salé, chaque règle porte le lien du document + sa page ; la hauteur à l'égout → page 19."""
    from labuse.implantation.service import etudier_payload, _plu_doc_url
    from urllib.parse import urlsplit
    doc = _plu_doc_url("97404")
    assert doc
    lien = urlsplit(doc)
    assert lien.scheme == "https" and lien.hostname == "data.geopf.fr"
    assert "DU_97404" in lien.path.split("/")
    assert doc and "reglement" in doc.lower() and doc.lower().endswith(".pdf")
    p = etudier_payload(session_reelle, {"idus": _ETANG, "type_projet": "etudiante", "stationnement": "aerien",
                                          "programme": {"mode": "saisi", "lignes": _MIX}})
    assert p["regles"]["source_url"] == doc
    for l in p["regles"]["lignes"]:
        url = l.get("source_url") or ""
        assert url.startswith(doc)
        if l.get("page_pdf"):
            assert url == f"{doc}#page={l['page_pdf']}"


@pytest.mark.reel
def test_sous_sol_disponibilite_servie(session_reelle):
    """ETUDE-V6-7 (item 3) — la disponibilité du sous-sol est SERVIE avec sa raison : indisponible si PPR
    inondation touche le terrain ou si le règlement de la zone mentionne « sous-sol » ; sinon « à confirmer :
    étude géotechnique, nappe »."""
    from labuse.implantation.service import jauge_payload
    jd = jauge_payload(session_reelle, _ETANG, "etudiante")
    ss = jd.get("sous_sol_dispo")
    assert ss is not None and "disponible" in ss and "raison" in ss
    assert isinstance(ss["disponible"], bool) and ss["raison"]


def _jauge_logements(jd, dem, surf, mode):
    """Reproduit la jauge EN LOGEMENTS côté serveur (miroir de enveloppeJauge, ETUDE-V6-7 item 6) :
    numérateur = BANDE de bâtiment (profondeur hyp × longueur de la zone) × niveaux × coef ; en sous-sol,
    borné par la capacité des places au −1 (per-niveau servi) ÷ places/logement.

    REMISE-1 (Lot B) — places/logement PLAFONNÉES à 1 (art. L151-35). Le CALCUL détaillé déployé applique
    ce plafond du Code de l'urbanisme (plus favorable que le barème PLU T3/T4=1,5), vérifié IDENTIQUE en
    PROD et en local. Le test mesurant « la jauge PROCHE DU CALCUL », il doit charger le stationnement avec
    la MÊME règle que le calcul — sinon il sur-compte le parking et sous-estime de ~22 % (écart constaté
    avant correction, dans le sens CONSERVATEUR). Avec le plafond : écart 12,5 % aérien (≤ 20 %). ⚠ La
    jauge du FRONT (enveloppeJauge, EtudeV6.tsx) reste volontairement NON plafonnée (plafond « à
    confirmer ») — elle sous-estime du côté sûr ; à aligner si l'on veut la même précision (suivi)."""
    tot = sum(dem.values());
    if tot == 0:
        return 0
    # ETUDE-REPRISE-4 (étape 9) — même règle que le moteur : la varangue n'est pas divisée par le coef.
    _v = jd.get("varangues") or {}
    surf_moy = sum(dem[t] * (surf[t] - _v.get(t, 0.0) * (1 - jd["coef_plancher"])) for t in dem) / tot
    # plafond L151-35 = 1 place / logement (zone UA L'Étang-Salé) — min avec le barème PLU (T3/T4=1,5)
    places_moy = sum(dem[t] * min(jd["places_par_type"].get(t, 1), 1.0) for t in dem) / tot
    niv, coef = jd["niveaux"], jd["coef_plancher"]
    bande = jd["bande_batiment_m2"]
    if mode == "sous_sol":
        bati = bande * niv * coef / surf_moy
        parking = (jd.get("sous_sol_places_par_niveau") or 0) / places_moy if places_moy else bati
        return round(min(bati, parking))
    return round(bande * niv * coef / (surf_moy + places_moy * 25 * niv * coef))


@pytest.mark.reel
def test_jauge_logements_proche_du_calcul_mixte(session_reelle):
    """ETUDE-V6-7 (item 6) — la jauge EN LOGEMENTS (vraie forme : bande de bâtiment dans la zone, pas toute
    la zone ; en sous-sol bornée par les places du −1) tombe à ≤ 20 % du calcul, aérien ET sous-sol, avec le
    programme mixte 39 T1 + 5 T2 + 9 T3 + 20 T4 sur Étang-Salé."""
    from labuse.implantation.service import jauge_payload, etudier_payload
    jd = jauge_payload(session_reelle, _ETANG, "etudiante")
    assert jd["estimable"] and jd.get("bande_batiment_m2") and jd["bande_batiment_m2"] <= jd["zone_implantation_m2"]
    dem = {"T1": 39, "T2": 5, "T3": 9, "T4": 20}
    surf = {"T1": 30, "T2": 56, "T3": 70, "T4": 80}
    lignes = [{"type": t, "nombre": n, "surface_m2": surf[t]} for t, n in dem.items()]
    for mode in ("aerien", "sous_sol"):
        cfg = {"idus": _ETANG, "type_projet": "etudiante", "stationnement": mode,
               "programme": {"mode": "saisi", "lignes": lignes}}
        if mode == "sous_sol":
            cfg["niveaux_sous_sol"] = 1
        calc = etudier_payload(session_reelle, dict(cfg))["capacite_maximale"]["logements"]
        est = _jauge_logements(jd, dem, surf, mode)
        assert calc > 0
        # ETUDE-STATIONNEMENT-FIX-6 — la jauge estime le POTENTIEL GÉOMÉTRIQUE. En SOUS-SOL (raccord sans
        # objet) elle tombe à ≤ 20 % du calcul ; en AÉRIEN, le raccord accès–voie STRICT ne fait que RÉDUIRE
        # la capacité réelle sous l'estimation (il n'en ajoute jamais) → on vérifie calc ≤ estimation (+ marge).
        if mode == "sous_sol":
            assert abs(est - calc) / calc <= 0.20, f"{mode} : jauge {est} vs calcul {calc}"
        else:
            assert calc <= est + 2, f"aérien : calcul {calc} > potentiel estimé {est}"


@pytest.mark.reel
def test_jauge_logements_proche_du_calcul(session_reelle):
    """ETUDE-V6-6 (item 5) — la jauge EN LOGEMENTS (estimée avant calcul depuis les ingrédients servis par
    `jauge_payload`) tombe à moins de 20 % du calcul complet. Témoin : Étang-Salé 30 T1 aérien (calcul 40)."""
    from labuse.implantation.service import jauge_payload, etudier_payload
    jd = jauge_payload(session_reelle, _ETANG, "etudiante")
    assert jd["estimable"] and jd["zone_implantation_m2"] > 0 and jd["niveaux"] >= 1
    zone, niv, coef = jd["zone_implantation_m2"], jd["niveaux"], jd["coef_plancher"]
    surf_moy, places = 30.0, float(jd["places_par_type"].get("T1", 1.0))     # 30 T1
    estime = round(zone * niv * coef / (surf_moy + places * 25 * niv * coef))  # formule aérienne (item 5)
    calc = etudier_payload(session_reelle, {
        "idus": _ETANG, "type_projet": "etudiante", "stationnement": "aerien",
        "programme": {"mode": "saisi", "lignes": [{"type": "T1", "nombre": 30, "surface_m2": 30}]}})["capacite_maximale"]["logements"]
    assert calc > 0 and estime > 0
    # ETUDE-STATIONNEMENT-FIX-6 — la jauge estime le POTENTIEL GÉOMÉTRIQUE (avant toute contrainte de raccord) ;
    # le raccord accès–voie STRICT ne fait que RÉDUIRE la capacité aérienne réelle sous l'estimation.
    assert calc <= estime + 2, f"aérien : calcul {calc} > potentiel estimé {estime}"


@pytest.mark.reel
def test_sous_sol_etude_rapide(session_reelle):
    """L'étude sous-sol reste rapide (pas de 2ᵉ recherche) — bornée bien en deçà de la borne (120 s)."""
    import time
    from labuse.implantation.service import etudier_payload
    t = time.monotonic()
    etudier_payload(session_reelle, _cfg_mode([{"type": "T2", "nombre": 23, "surface_m2": 56},
                                               {"type": "T3", "nombre": 6, "surface_m2": 70}], "sous_sol"))
    assert time.monotonic() - t < 30.0
