"""EXPORTS-FIX-5 — ce que le banc de 30 parcelles a trouvé (EXPORTS-BANC-30).

LOT 1 — un seul verdict de constructibilité : une parcelle en zone A/N reste non constructible même
quand le run de capacité n'a pas pu mesurer sa surface (cause d'IGNORANCE : surface incertaine, zone
non résolue). Avant, `potentiel_batir` rendait « Analyse incomplète » (constructible=None) → le
pré-dossier PC passait sa garde (Saint-Paul AW1573, Ncor, 99 % en zone rouge) alors que le Dossier
disait « Terrain non constructible — zone naturelle ».

- Tests PURS (sans base).
- Tests RÉELS (marker `reel`, base locale `labuse`).
"""
from __future__ import annotations

import os

import pytest


# ── LOT 1 — PURS ─────────────────────────────────────────────────────────────
@pytest.mark.parametrize("cause", ["surface_incertaine", "zone_non_resolue:Ncor", "hors_plu"])
@pytest.mark.parametrize("fam,lib,nat", [("N", "Ncor", "naturelle"), ("A", "A", "agricole")])
def test_lot1_ignorance_en_zone_A_N_reste_non_constructible(cause, fam, lib, nat):
    from labuse.faisabilite.potentiel_batir import _assemble
    r = _assemble(sdp_raw=None, cause=cause, constr_label=None, au_classe=None,
                  zone_fam=fam, zone_lib=lib)
    assert r["constructible"] is False
    assert r["rien_a_batir"] is True
    assert r["zone_ouverte"] is False
    assert r["motif"].startswith(f"Zone non constructible — {nat}")
    assert "Analyse incomplète" not in r["libelle"]


def test_lot1_ignorance_en_zone_U_reste_analyse_incomplete():
    """Hors A/N, l'ignorance reste une ignorance (on ne fabrique pas de « non constructible »)."""
    from labuse.faisabilite.potentiel_batir import _assemble
    r = _assemble(sdp_raw=None, cause="surface_incertaine", constr_label=None, au_classe=None,
                  zone_fam="U", zone_lib="Ub")
    assert r["constructible"] is None
    assert r["libelle"].startswith("Analyse incomplète")


def test_lot1_vraie_portion_UAU_garde_analyse_incomplete():
    """Zone dominante N mais vraie portion U/AU (règle FIX-3) : la partie constructible existe."""
    from labuse.faisabilite.potentiel_batir import _assemble
    r = _assemble(sdp_raw=None, cause="zone_non_resolue:N", constr_label=None, au_classe=None,
                  zone_fam="N", zone_lib="N", uau_reelle=True)
    assert r["constructible"] is None
    assert r["libelle"].startswith("Analyse incomplète")


# ── RÉELS : session sur la base locale ───────────────────────────────────────
APP_URL = (os.environ.get("LABUSE_REEL_DATABASE_URL")
           or os.environ.get("LABUSE_APP_DATABASE_URL")
           or "postgresql+psycopg://openclaw@localhost:5432/labuse")


def _session():
    from sqlalchemy.orm import sessionmaker

    from labuse.db import make_engine
    try:
        return sessionmaker(bind=make_engine(url=APP_URL), future=True)()
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"base réelle indisponible ({type(exc).__name__})")


class _Req:  # le refus précède toute lecture de la requête
    headers: dict = {}


def _pre_dossier_refus(s, idu):
    from fastapi import HTTPException

    from labuse.api import pre_dossier as _pd
    try:
        _pd.pre_dossier_zip(idu, _Req(), db=s)
    except HTTPException as exc:
        return exc
    return None


# ── LOT 1 — RÉELS ────────────────────────────────────────────────────────────
@pytest.mark.reel
def test_lot1_aw1573_pre_dossier_refuse():
    s = _session()
    try:
        exc = _pre_dossier_refus(s, "97415000AW1573")
        assert exc is not None, "AW1573 (Ncor, 99 % rouge) reçoit encore un pré-dossier PC"
        assert exc.status_code == 422
        assert exc.detail["erreur"] == "non_constructible"
        assert "naturelle" in exc.detail["message"]
    finally:
        s.close()


@pytest.mark.reel
@pytest.mark.parametrize("idu,attendu", [
    ("97415000AW1573", False),   # Ncor, surface incertaine, aucune portion U/AU
    ("97415000BK0062", None),    # N dominante, 32 % de vraie zone U/AU : partie constructible à mesurer
])
def test_lot1_verdict_reel(idu, attendu):
    from labuse.faisabilite.potentiel_batir import potentiel_batir
    s = _session()
    try:
        assert potentiel_batir(s, idu)["constructible"] is attendu
    finally:
        s.close()


# ── LOT 2 — zones à urbaniser : un verdict, un plancher ──────────────────────
def test_lot2_verdict_potentiel_dit_la_reserve_AU():
    """§3 du Dossier : une réserve d'ouverture AU (garde partagée avec Bilan/Comparatif) prime sur
    « terrain nu constructible » — même texte que le Bilan."""
    from labuse.exports.verdicts import verdict_potentiel
    lec = ("Capacité à vérifier — aucune surface de plancher retenue avant vérification. Hypothèse de "
           "reconstruction : 7 394 m² (estimation rapide). 1AUb — Zone à urbaniser — ouverture conditionnée.")
    pv = {"cause": None, "libelle": "x", "sdp_residuelle_m2": None, "parcelle_nue": True,
          "surface_a_retenir": {"valeur_m2": 7394, "phrase": "Surface à retenir : 7 394 m²"},
          "capacite": {"a_verifier": True, "lecture": lec, "seule": True}}
    vals = {"potentiel_verdict": _valeur(pv)}
    txt, ton, _ = verdict_potentiel(vals)
    assert txt == lec and ton == "warn"
    assert "terrain nu constructible" not in txt


def _valeur(v):
    class _V:  # stand-in minimal de registre.valeur.Valeur (seul `.valeur` est lu)
        valeur = v
    return _V()


@pytest.mark.reel
@pytest.mark.parametrize("idu,seule", [("97404000AL1751", False), ("97418000AS1394", True),
                                       ("97416000IB0059", True)])
def test_lot2_garde_porte_la_reserve(idu, seule):
    from labuse.bilan.reperes import garde_fou_bilan
    s = _session()
    try:
        g = garde_fou_bilan(s, idu)
        assert g["reserves_au"], f"{idu} : aucune réserve AU lue"
        assert g["pas_constructible_seule"] is (not seule)
    finally:
        s.close()


@pytest.mark.reel
def test_lot2_al1751_pre_dossier_refuse_pas_constructible_seule():
    s = _session()
    try:
        exc = _pre_dossier_refus(s, "97404000AL1751")
        assert exc is not None and exc.status_code == 422
        assert "constructible seule" in exc.detail["message"].lower()
    finally:
        s.close()


@pytest.mark.reel
def test_lot2_dossier_extracteur_porte_la_capacite():
    from labuse import runs
    from labuse.api.app import _fiche_servie
    from labuse.exports.robinet_fiche import _c_potentiel
    s = _session()
    try:
        f = _fiche_servie(s, "97418000AS1394", runs.current())
        pt = _c_potentiel(s, "97418000AS1394", f)
        cap = pt["capacite"]
        assert cap["a_verifier"] is True and "opération d'aménagement d'ensemble" in cap["lecture"]
    finally:
        s.close()


# ── LOT 4 — bâti : un seul état, lu sur `le_bien` ────────────────────────────
@pytest.mark.reel
@pytest.mark.parametrize("idu", ["97420000AS0616", "97404000AL1751", "97418000AS1394", "97416000IB0059"])
def test_lot4_garde_terrain_nu_sans_bati_ni_hypothese(idu):
    """Terrain nu (aucun bâtiment BD TOPO, aucune emprise CoSIA) : la garde du Bilan/Comparatif ne
    détecte pas de bâti (p_model_bati périmé ignoré) et n'écrit aucune « hypothèse bâti conservé »."""
    from labuse.bilan.reperes import garde_fou_bilan
    from labuse.bati import le_bien_block
    from labuse.faits_parcelle import etat_bati
    s = _session()
    try:
        assert etat_bati({"le_bien": le_bien_block(s, idu)}) == "nu"
        g = garde_fou_bilan(s, idu)
        assert g["bati_detecte"] is False
        assert "bâti conservé" not in g["lecture_capacite"].lower()
    finally:
        s.close()


# ── LOT 5 — Apporteur : la détection CoSIA est dite (Sainte-Rose AN0340) ─────
def test_lot5_apporteur_sur_place_cosia():
    from labuse.exports.blocs import apporteur as ap
    vals = {"n_batiments": _valeur(0), "emprise_batie_m2": _valeur(0), "cosia_detecte_m2": _valeur(78)}
    txt = ap._sur_place(vals)
    assert "0 bâtiment" not in txt and "CoSIA" in txt and "78" in txt
    assert ap._sur_place({"n_batiments": _valeur(0), "emprise_batie_m2": _valeur(0)}) == "terrain a priori nu"


# ── LOT 3 — pente : une valeur par parcelle, maximum nommé ───────────────────
def test_lot3_ligne_pente_reecrite_sur_la_fiche():
    from labuse.faits_parcelle import texte_ligne_cascade
    ligne = {"layer": "pente", "result": "SOFT_FLAG",
             "detail": "Pente très forte (~92% > seuil 30%) — terrassement et accès renchéris."}
    fiche = {"terrain": {"pente_moy_deg": 14.8, "pente_max_deg": 58.6}}
    t = texte_ligne_cascade(ligne, fiche)
    assert "~92" not in t
    assert t.startswith("Pente 14,8° (26 %) en moyenne, 58,6° au maximum")
    autre = {"layer": "bruit", "result": "SOFT_FLAG", "detail": "Bruit"}
    assert texte_ligne_cascade(autre, fiche) == "Bruit"
    assert texte_ligne_cascade(ligne, {}) == ligne["detail"]   # pas de mesure : texte inchangé


# ── LOT 5 — mots interdits ───────────────────────────────────────────────────
@pytest.mark.parametrize("article,attendu", [("Art. U8.2 « activités »", "Art. U8.2 « activités »"),
                                             ("Article Ud.7", "Art. Ud.7"), ("Ud 10", "Art. Ud 10")])
def test_lot5_pas_de_art_double(article, attendu):
    from labuse.faisabilite.zonage import _art
    assert _art({"article": article}) == attendu


# ── LOT 5 — motif du refus : UEm (Sainte-Marie AT1026) = habitat interdit, pas « zone fermée » ──
def test_lot5_motif_habitat_interdit_avant_zone_fermee():
    from labuse.faisabilite.potentiel_batir import _assemble
    r = _assemble(sdp_raw=0, cause="habitat_interdit:UEm", constr_label="declasse_zone_fermee",
                  au_classe=None, zone_fam="U", zone_lib="UEm")
    assert r["constructible"] is False
    assert r["motif"] == "Habitat interdit dans cette zone"
    # une vraie zone AU fermée garde son motif
    r2 = _assemble(sdp_raw=0, cause="zone_transition", constr_label="declasse_zone_fermee",
                   au_classe=None, zone_fam="AU", zone_lib="2AU")
    assert r2["motif"].startswith("Zone fermée à l'urbanisation")


def test_lot3_ligne_declassement_pente_meme_texte():
    """Le déclassement « pente 67 % — aménagement difficile » (max des mailles) dit LA pente de la fiche,
    au même texte que la ligne pente (dédoublonné au Comparatif)."""
    from labuse.faits_parcelle import texte_ligne_cascade
    fiche = {"terrain": {"pente_moy_deg": 19.5, "pente_max_deg": 26.8}}
    dec = {"layer": "declassement", "result": "SOFT_FLAG", "detail": "pente 67 % — aménagement difficile"}
    pen = {"layer": "pente", "result": "SOFT_FLAG", "detail": "Pente très forte (~67% > seuil 30%)"}
    assert "67" not in texte_ligne_cascade(dec, fiche)
    assert texte_ligne_cascade(dec, fiche) == texte_ligne_cascade(pen, fiche)
    autre = {"layer": "declassement", "result": "SOFT_FLAG", "detail": "surface réduite 90 m²"}
    assert texte_ligne_cascade(autre, fiche) == "surface réduite 90 m²"


def test_lot5_compte_contraintes_sans_categories_pas_d_autre_nombre():
    from labuse.exports.blocs.comparatif import _compte_contraintes
    r = {"n_categories_contraintes": None, "contraintes": ["a", "b", "c"]}
    assert _compte_contraintes(r) == "voir le détail ci-dessous"
    assert _compte_contraintes({"n_categories_contraintes": 2, "contraintes": ["a"] * 7}).startswith("2 contraintes")


@pytest.mark.reel
def test_preuve_an0446_dossier_lit_zone_au_fermee():
    """Banc de 30 nouvelles : La Possession AN0446 (AUst) — le Dossier lit le verdict de la fiche
    (« capacité non calculée — zone à urbaniser fermée »), plus le potentiel différé ≈ 1 883 m²."""
    from labuse import runs
    from labuse.api.app import _fiche_servie
    from labuse.exports.robinet_fiche import _c_potentiel
    from labuse.exports.verdicts import verdict_potentiel
    s = _session()
    try:
        f = _fiche_servie(s, "97408000AN0446", runs.current())
        pt = _c_potentiel(s, "97408000AN0446", f)
        assert pt["capacite"]["ferme"] is True
        txt, _, _ = verdict_potentiel({"potentiel_verdict": _valeur(pt)})
        assert txt.startswith("Capacité non calculée — Zone à urbaniser fermée") and "1 883" not in txt
    finally:
        s.close()


# ── FINITION — hauteur : la règle du règlement, jamais « non réglementé » ni une valeur sans base ──
@pytest.mark.parametrize("commune,zone,mot,ref", [
    ("97411", "Ud", "alignement opposé", "Ud.10"),
    ("97411", "Udo", "50 m", "Ud.10"),
    ("97407", "1AUmut", "18 m", "1AUindicée 8"),
    ("97405", "UF", "terrain naturel", "UF.10"),
    ("97405", "UFcim", "terrain naturel", "UF.10"),
    ("97405", "AUF", "terrain naturel", "AUF.10"),
])
def test_finition_hauteur_regle_ecrite(commune, zone, mot, ref):
    from labuse.faits_parcelle import texte_regle
    from labuse.plu_reglement import resolve_reglement
    r = resolve_reglement(commune, zone, None)
    h = next(x for x in r["regles_valeurs"] if x["cle"] == "hauteur")
    txt = texte_regle(h)
    assert "non réglementé" not in txt and "9 m" not in txt, txt
    assert mot in txt and ref in txt and "p. " in txt, txt


# ── FINITION 2 — Uu écrite ; hauteur retenue pour le calcul dite quand elle diffère de la règle ──
def test_finition2_uu_regle_ecrite():
    from labuse.faits_parcelle import texte_regle
    from labuse.plu_reglement import resolve_reglement
    h = next(x for x in resolve_reglement("97411", "Uu", None)["regles_valeurs"] if x["cle"] == "hauteur")
    txt = texte_regle(h)
    assert "non réglementé" not in txt
    assert "Uu.6" in txt and "Uu.10" in txt and "p. 49" in txt, txt


@pytest.mark.parametrize("zone,attendu", [
    ("Ud", "Hauteur retenue pour le calcul : 10 m"),
    ("Uu", "Hauteur retenue pour le calcul : 10 m"),
    ("Udo", "Hauteur retenue pour le calcul : aucune"),
])
def test_finition2_hauteur_retenue_pour_le_calcul(zone, attendu):
    from labuse.faits_parcelle import texte_regle
    from labuse.plu_reglement import resolve_reglement
    h = next(x for x in resolve_reglement("Saint-Denis", zone, None)["regles_valeurs"] if x["cle"] == "hauteur")
    assert attendu in texte_regle(h)


def test_finition2_le_calcul_ne_bouge_pas():
    """La ligne est de l'AFFICHAGE : la règle de zone servie au moteur est inchangée."""
    from labuse.faisabilite.zonage import resolve_zone
    ud, uu, udo = (resolve_zone(z, "97411") for z in ("Ud", "Uu", "Udo"))
    assert ud.hauteur_mode == "prospect" and ud.hf_m is None and (ud.hauteur_plage or {}).get("plage_m", {}).get("min") == 12
    assert uu.hauteur_mode == "prospect" and uu.hf_m is None
    # PLU-FIX-1 (D1, accord Vic 06/12) — Udo n'a pas de hauteur générale (plafonds par rue) : plus de
    # 9 m générique servi comme un chiffre. Hauteur NON RÉSOLUE = aucun chiffre, zone NON CALIBRÉE.
    from labuse.faisabilite.engine import HE_DEFAUT_GENERIQUE_M
    from labuse.faisabilite.zonage import A_VERIFIER, _has_usable_height
    assert udo.he_m == A_VERIFIER and udo.hf_m is None
    assert not isinstance(udo.he_m, (int, float)) and udo.he_m != HE_DEFAUT_GENERIQUE_M
    assert udo.hauteur_estimee is False and udo.hauteur_a_verifier is True
    assert udo.calibree is False and not _has_usable_height(udo)
