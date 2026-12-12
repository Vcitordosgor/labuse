"""PAGE-ACQUEREUR-1 — logique PURE de la « Page acquéreur ».

On gèle les invariants du mandat : variantes maison/terrain, SDP existante dérivée des deux
sorties moteur (sans rien inventer), seuils LÉGAUX cités, scénarios en surface de plancher
HOMOGÈNE (pas l'emprise), dédoublonnage à moins de 10 %, message clair quand plus de place au
sol, règles PLU lues du calibrage (valeur sous clé propre), niveaux déduits, et risques TRADUITS
en langage client SANS aucun jargon moteur ni acronyme en capitales.
"""
from __future__ import annotations

from labuse import page_acquereur as pa


# ── variantes ───────────────────────────────────────────────────────────────────────────
def test_variante_terrain_si_pas_de_bati():
    assert pa.variante(sous_densite=False, bati_present=False, pct_potentiel=None) == "terrain"


def test_variante_terrain_si_sous_densite():
    assert pa.variante(sous_densite=True, bati_present=True, pct_potentiel=6) == "terrain"


def test_variante_maison_si_bati_et_pas_sous_densite():
    assert pa.variante(sous_densite=False, bati_present=True, pct_potentiel=45) == "maison"


# ── SDP existante dérivée ────────────────────────────────────────────────────────────────
def test_sdp_existante_derivee_des_deux_sorties_moteur():
    ex, mx = pa.sdp_existante_et_max(141, 45)
    assert round(ex) == 115 and round(mx) == 256


def test_sdp_existante_indeterminee_si_pct_hors_bornes():
    assert pa.sdp_existante_et_max(141, 0) == (None, None)
    assert pa.sdp_existante_et_max(141, 100) == (None, None)


# ── démarches (seuils légaux) ────────────────────────────────────────────────────────────
def test_demarche_declaration_prealable_petite_extension():
    d = pa.demarche(surface_projet_m2=30, sdp_existante_m2=115)
    assert d["regime"] == "dp" and d["architecte"] is False


def test_demarche_permis_architecte_au_dela_de_150():
    d = pa.demarche(surface_projet_m2=100, sdp_existante_m2=115)
    assert d["regime"] == "permis" and d["architecte"] is True
    assert "1977" in d["source_architecte"]


# ── scénarios : unité homogène, dédoublonnage, message sol ───────────────────────────────
def test_scenario_etage_en_surface_de_plancher_pas_emprise():
    # un étage = SDP d'un niveau existant (115), JAMAIS l'emprise au sol (136 : murs compris).
    res = pa.scenarios_maison(residuelle_m2=141, emprise_bati_m2=136,
                              zone_implantation_m2=113, marge_hauteur_m=6, sdp_existante_m2=115)
    etage = next(s for s in res["scenarios"] if s["cle"] == "etage")
    assert etage["surface_m2"] == 115


def test_scenario_message_place_au_sol_quand_plus_de_place():
    # emprise 136 > zone 113 → aucune place au sol : pas de carte « une pièce », une phrase claire.
    res = pa.scenarios_maison(residuelle_m2=141, emprise_bati_m2=136,
                              zone_implantation_m2=113, marge_hauteur_m=6, sdp_existante_m2=115)
    assert all(s["cle"] != "piece" for s in res["scenarios"] if s["visible"])
    assert "on agrandit en montant" in (res["note_sol"] or "")


def test_maximum_phrase_accordee_a_la_place_au_sol():
    # plus de place au sol → « en montant » sans « en s'étendant » (accord avec la note sol).
    sans_sol = pa.scenarios_maison(residuelle_m2=141, emprise_bati_m2=136,
                                   zone_implantation_m2=113, marge_hauteur_m=6, sdp_existante_m2=115)
    maxi = next(s for s in sans_sol["scenarios"] if s["cle"] == "maximum")
    assert "en s'étendant" not in maxi["sous_titre"] and "en montant" in maxi["sous_titre"]
    # place au sol disponible → « en montant et en s'étendant »
    avec_sol = pa.scenarios_maison(residuelle_m2=300, emprise_bati_m2=50,
                                   zone_implantation_m2=250, marge_hauteur_m=6, sdp_existante_m2=115)
    maxi2 = next(s for s in avec_sol["scenarios"] if s["cle"] == "maximum")
    assert "en s'étendant" in maxi2["sous_titre"]


def test_scenarios_dedoublonnage_sous_dix_pourcent():
    # deux scénarios à moins de 10 % d'écart → un seul montré (le plus grand).
    res = pa.scenarios_maison(residuelle_m2=120, emprise_bati_m2=50,
                              zone_implantation_m2=300, marge_hauteur_m=6, sdp_existante_m2=115)
    # étage = min(120, 115) = 115 ; maximum = 120 → écart 5/120 ≈ 4 % → un seul visible.
    vis = [s for s in res["scenarios"] if s["visible"]]
    surfaces = sorted(s["surface_m2"] for s in vis)
    for a, b in zip(surfaces, surfaces[1:]):
        assert (b - a) / b > 0.10  # aucun doublon à moins de 10 %


def test_scenario_etage_masque_si_marge_hauteur_insuffisante():
    res = pa.scenarios_maison(residuelle_m2=200, emprise_bati_m2=80,
                              zone_implantation_m2=300, marge_hauteur_m=1.0, sdp_existante_m2=115)
    assert all(s["cle"] != "etage" for s in res["scenarios"])


def test_scenarios_vide_si_pas_de_residuelle():
    assert pa.scenarios_maison(residuelle_m2=None, emprise_bati_m2=80, zone_implantation_m2=150,
                               marge_hauteur_m=6, sdp_existante_m2=115) == {"scenarios": [], "note_sol": None}


# ── niveaux déduits de la hauteur ────────────────────────────────────────────────────────
def test_niveaux_depuis_hauteur_egout():
    assert pa.niveaux(12) == "rez-de-chaussée et trois étages"
    assert pa.niveaux(9) == "rez-de-chaussée et deux étages"
    assert pa.niveaux(3) == "rez-de-chaussée"
    assert pa.niveaux(None) is None


# ── règles PLU lues du calibrage (valeur sous clé propre) ────────────────────────────────
def test_regles_depuis_calibrage_lit_chaque_rubrique():
    reg = {
        "hauteur": {"faitage": {"m": 15.0, "article": "UA 2.5.2", "page_pdf": 19, "statut": "valide"},
                    "egout": {"m": 12.0, "article": "UA 2.5.2", "page_pdf": 19, "statut": "valide"}},
        "retraits": {"voie": {"min_m": 4.0, "article": "UA 2.1", "page_pdf": 17, "statut": "valide"},
                     "limites_separatives": {"min_m": 3.0, "article": "UA 2.2", "page_pdf": 17, "statut": "valide"}},
        "emprise_sol": {"ces": {"pct": 70.0, "article": "UA 2.4", "page_pdf": 18, "statut": "valide"}},
        "pleine_terre": {"pct": {"pct": 30.0, "article": "UA 2.6", "page_pdf": 21, "statut": "valide"}},
        "stationnement": {"par_logement": {"places": 2.0, "article": "UA 2.7.3", "page_pdf": 22, "statut": "valide"}},
        "mixite": {"quota_pct": 20, "article": "UA 1.3", "page_pdf": 17, "statut": "valide"},
    }
    regles = pa.regles_depuis_calibrage(reg)
    d = {r["label"]: r["valeur"] for r in regles}
    assert d["Hauteur maximale"] == "15 m au faîtage · 12 m à l'égout"
    assert d["Distance à la rue"] == "4 m"
    assert d["Distance aux voisins"] == "3 m"
    assert d["Emprise au sol maximale"] == "70 % du terrain"
    assert d["Surface à laisser perméable"] == "30 % du terrain"
    assert d["Stationnement"] == "2 places par logement"
    assert d["Logements sociaux"] == "20 % du programme"
    art = {r["label"]: r["article"] for r in regles}
    assert art["Distance à la rue"] == "UA 2.1 · p.17"


def test_regles_valeur_absente_pas_de_ligne():
    reg = {"hauteur": {"faitage": {"m": None, "statut": "valide"}},
           "emprise_sol": {"ces": {"article": "X", "statut": "valide"}}}  # pas de pct
    regles = pa.regles_depuis_calibrage(reg)
    assert regles == []  # aucune valeur chiffrée → aucune ligne muette


# ── risques en langage client (anti-jargon) ──────────────────────────────────────────────
JARGON = [
    {"layer_name": "risques", "detail": "Exclue : PPR zone rouge (inconstructible) — 100 % de la surface."},
    {"layer_name": "risques", "detail": "Aléa inondation — niveau fort."},
    {"layer_name": "risques", "detail": "Aléa mouvement de terrain — niveau fort."},
    {"layer_name": "prescription_plu", "detail": "Espace boisé classé (EBC) : EBC (~31% de la parcelle) — clippée au socle."},
    {"layer_name": "zonage_plu_gpu", "detail": "Zonage mixte — « N » inconstructible sur ~31 % (recouvrement)."},
    {"layer_name": "ravine", "detail": "Proximité d'une ravine (au contact de la berge)."},
    {"layer_name": "sup", "detail": "Servitude(s) d'utilité publique sur la parcelle : AC1, PM1."},
]


def test_risques_client_regroupe_les_aleas_en_un_point():
    out = pa.risques_client(JARGON)
    titres = [r["titre"] for r in out]
    # un SEUL point pour zone rouge + inondation + mouvement de terrain
    assert titres.count("Plan de prévention des risques") == 1
    assert "Espace boisé classé" in titres
    assert "Partie du terrain non constructible" in titres
    assert "Proximité d'une ravine" in titres
    assert "Servitude d'utilité publique" in titres


def test_risques_client_zero_jargon_zero_acronyme():
    out = pa.risques_client(JARGON)
    texte = " ".join(r["titre"] + " " + r["phrase"] for r in out)
    bas = texte.lower()
    for mot in pa.MOTS_INTERDITS:
        assert mot not in bas, f"mot interdit servi au client : {mot!r}"
    for acr in pa.ACRONYMES_INTERDITS:
        assert acr not in texte, f"acronyme en capitales servi au client : {acr!r}"


def test_a_verifier_langage_client_et_revision_datee():
    av = pa.a_verifier(risques_raw=JARGON, plu_en_revision=True,
                       plu_procedure="révision générale du PLU", plu_prescrit_le="2022-04-28",
                       surface_cadastre_m2=378, surface_mesuree_m2=426)
    titres = [a["titre"] for a in av]
    assert titres[0] == "Le PLU est en révision"
    assert "28/04/2022" in av[0]["detail"]
    assert "Plan de prévention des risques" in titres
    assert "Surface à confirmer" in titres
    # aucun jargon ne doit fuir dans tout le bloc
    bas = " ".join(a["titre"] + " " + a["detail"] for a in av).lower()
    for mot in pa.MOTS_INTERDITS:
        assert mot not in bas


# ── formats ─────────────────────────────────────────────────────────────────────────────
def test_format_nombre_et_date():
    assert pa._m(12.0) == "12"
    assert pa._m(6.1) == "6,1"
    assert pa._m_date("2021-12-16") == "16/12/2021"


# ── cotes : CÔTÉ = segments presque alignés fusionnés (EPSG 2975), pas un segment isolé ─────
def _carre_decoupe(cote_m: float, parts: int):
    """Un carré de `cote_m` dont CHAQUE côté est découpé en `parts` segments (points intermédiaires
    presque alignés) — en mètres (2975) et en lon/lat (même ordre). Piège exact du cadastre."""
    pas = cote_m / parts
    coins = [(0.0, 0.0), (cote_m, 0.0), (cote_m, cote_m), (0.0, cote_m)]
    r2 = []
    for k in range(4):
        (ax, ay), (bx, by) = coins[k], coins[(k + 1) % 4]
        for j in range(parts):
            t = j / parts
            r2.append([ax + (bx - ax) * t, ay + (by - ay) * t])
    r2.append([0.0, 0.0])
    r4 = [[55.0 + x / 100000.0, -21.0 + y / 100000.0] for x, y in r2]  # même ordre, dessin
    return r2, r4


def test_cote_fusionne_les_segments_dun_meme_cote():
    # carré de 20 m, chaque côté découpé en QUATRE segments de 5 m → la cote doit valoir 20, pas 5.
    r2, r4 = _carre_decoupe(20.0, 4)
    cotes = pa.cotes_depuis_anneaux(r2, r4, area_m2=400)
    assert cotes and len(cotes["cotes"]) == 2
    assert cotes["cotes"][0]["length_m"] == 20.0
    assert cotes["cotes"][1]["length_m"] == 20.0


def test_cote_garde_fou_surface_plus_grand_cote_trop_court():
    # plus grand côté 10 m (100 m²) mais surface annoncée 1 000 m² → mesure douteuse → AUCUNE cote.
    r2, r4 = _carre_decoupe(10.0, 4)
    assert pa.cotes_depuis_anneaux(r2, r4, area_m2=1000) is None
    # cohérent (surface 100) → deux cotes de 10 m.
    ok = pa.cotes_depuis_anneaux(r2, r4, area_m2=100)
    assert ok and ok["cotes"][0]["length_m"] == 10.0


def test_cotes_rien_si_anneau_degenere():
    assert pa.cotes_depuis_anneaux(None, None) is None
    assert pa.cotes_depuis_anneaux([[0, 0], [1, 0], [0, 0]], [[0, 0], [1, 0], [0, 0]]) is None  # < 4 sommets
