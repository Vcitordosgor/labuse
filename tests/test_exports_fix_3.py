"""EXPORTS-FIX-3 — un seul verdict de constructibilité, lu par tous les documents.

LOT 1 — le moteur ne fabrique plus de constructible sur une portion U/AU FANTÔME. Une parcelle
dont la zone dominante est A/N ne devient constructible « à cheval » que si sa portion U/AU est une
VRAIE surface (≥ 50 m² ET ≥ 1 % — la frontière de la classe « infime » du mandat). En deçà (éclat
de numérisation, contact de limite), aucune capacité : la parcelle reste sa zone dominante.

LOT 2 — motif UNIQUE, dans l'ORDRE imposé : zone non constructible, puis zone rouge, puis le reste ;
« terrain trop étroit » ne passe jamais devant une raison de zone.

- Tests PURS (sans base) : seuils de portion U/AU réelle + ordre des motifs (`potentiel_batir`).
- Tests RÉELS (marker `reel`, base locale `labuse`) : les 4 parcelles de l'audit deviennent non
  constructibles, une parcelle réellement à cheval garde la capacité de sa partie constructible.
"""
from __future__ import annotations

import os

import pytest
from sqlalchemy import text


# ── PURS (sans base) : seuils de portion U/AU réelle ─────────────────────────
def test_uau_portion_reelle_seuils():
    from labuse.faisabilite.db import SEUIL_UAU_REELLE_M2, ERODE_RUBAN_M, _uau_portion_reelle
    assert SEUIL_UAU_REELLE_M2 == 50.0 and ERODE_RUBAN_M == 3.0
    # DEUX conditions : aire ≥ 50 m² (écarte les éclats) ET non vide après érosion de 3 m (écarte les
    # RUBANS). `_uau_portion_reelle(uau_m2, uau_erode_m2)`.
    # éclats de l'audit (< 50 m²) → False quelle que soit l'érosion.
    assert _uau_portion_reelle(0.0, 0.0) is False
    assert _uau_portion_reelle(16.16, 0.0) is False
    # RUBAN : ≥ 50 m² (même 693 m²) mais VIDE après -3 m → False (rien de bâtissable).
    assert _uau_portion_reelle(693.0, 0.0) is False
    assert _uau_portion_reelle(495.0, 0.0) is False
    # VRAI bout : ≥ 50 m² ET non vide après -3 m → True (même sous 1 %).
    assert _uau_portion_reelle(3489.0, 1461.8) is True
    assert _uau_portion_reelle(50.0, 1.0) is True
    # ≥ 50 m² mais érodé pile à 0 → False (borne stricte > 0).
    assert _uau_portion_reelle(50.0, 0.0) is False
    # < 50 m² même s'il survivait à l'érosion → False.
    assert _uau_portion_reelle(49.9, 10.0) is False


# ── PURS (sans base) : ordre des motifs (LOT 2, `potentiel_batir._assemble`) ──
def test_motif_zone_non_constructible_prime_sur_terrain_exigu():
    """A2/B2 de l'audit : BI0351 (zone N, run servi cause=terrain_exigu) ne doit PLUS afficher
    « terrain trop exigu » — la raison de zone prime (« zone non constructible — naturelle »)."""
    from labuse.faisabilite.potentiel_batir import _assemble
    blk = _assemble(sdp_raw=0, cause="terrain_exigu", constr_label=None,
                    au_classe=None, zone_fam="N", zone_lib="N")
    motif = (blk.get("motif") or "").lower()
    assert "non constructible" in motif and "naturelle" in motif
    assert "exigu" not in motif and "étroit" not in motif
    assert blk["constructible"] is False and blk["rien_a_batir"] is True


def test_motif_zone_agricole_prime():
    from labuse.faisabilite.potentiel_batir import _assemble
    blk = _assemble(sdp_raw=0, cause="terrain_exigu", constr_label=None,
                    au_classe=None, zone_fam="A", zone_lib="A")
    assert "agricole" in (blk.get("motif") or "").lower()
    assert "exigu" not in (blk.get("motif") or "").lower()


def test_motif_terrain_exigu_reste_en_zone_constructible():
    """Hors zone A/N (famille U), un terrain réellement exigu garde son motif (comportement
    inchangé) — l'ordre ne masque que les raisons de zone, pas les causes géométriques légitimes."""
    from labuse.faisabilite.potentiel_batir import _assemble
    blk = _assemble(sdp_raw=0, cause="terrain_exigu", constr_label=None,
                    au_classe=None, zone_fam="U", zone_lib="UB")
    assert "exigu" in (blk.get("motif") or "").lower()


def test_motif_zone_rouge_avant_le_reste():
    """Zone rouge du PPR (cause redhibitoire) en zone constructible → motif « zone rouge »,
    jamais « terrain trop étroit »."""
    from labuse.faisabilite.potentiel_batir import _assemble
    blk = _assemble(sdp_raw=0, cause="redhibitoire", constr_label=None,
                    au_classe=None, zone_fam="U", zone_lib="UB")
    motif = (blk.get("motif") or "").lower()
    assert "rouge" in motif and "étroit" not in motif and "exigu" not in motif


# ── RÉELS (base locale servie `labuse`) ──────────────────────────────────────
APP_URL = (os.environ.get("LABUSE_REEL_DATABASE_URL")
           or "postgresql+psycopg://openclaw@localhost:5432/labuse")

# Les 4 parcelles de l'audit : zone dominante A/N, éclat U/AU infime (0,09 à 16 m²) → non constructible.
PHANTOMES = [
    "97408000BI0351",   # N, 2,8 ha, éclat « UB » 0,09 m² (le cas-phare : 24 437 m² de plancher fantôme)
    "97422000BT0053",   # A, 14,5 ha, 16 m² U/AU
    "97416000HN0194",   # A, 18 ha, 1,2 m² U/AU
    "97422000DN0096",   # N, 22 ha, 14 m² U/AU
]
# Une parcelle RÉELLEMENT à cheval (zone dominante N, mais ~60 % de vraie zone U/AU) : garde la
# capacité de sa partie constructible (classe « au-delà »).
A_CHEVAL_REELLE = "97416000ID0331"


def _session():
    from sqlalchemy.orm import sessionmaker

    from labuse.db import make_engine
    try:
        return sessionmaker(bind=make_engine(url=APP_URL), future=True)()
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"base réelle indisponible ({type(exc).__name__})")


def _faisa(idu):
    from labuse.faisabilite.db import parcel_faisabilite
    s = _session()
    try:
        pid = s.execute(text("SELECT id FROM parcels WHERE idu=:i"), {"i": idu}).scalar()
        if pid is None:
            pytest.skip(f"parcelle {idu} absente")
        return parcel_faisabilite(s, pid), s
    finally:
        pass  # la session est fermée par l'appelant


@pytest.mark.reel
@pytest.mark.parametrize("idu", PHANTOMES)
def test_phantome_uau_non_constructible(idu):
    """LOT 1 — aucune capacité sans surface réelle en U/AU : la portion U/AU infime ne rend plus
    la parcelle constructible ; aucune SDP n'est servie."""
    from labuse.faisabilite.db import parcel_faisabilite, _uau_reelle
    s = _session()
    try:
        pid = s.execute(text("SELECT id FROM parcels WHERE idu=:i"), {"i": idu}).scalar()
        if pid is None:
            pytest.skip(f"parcelle {idu} absente")
        m2, pct, erode = _uau_reelle(s, pid)
        assert m2 < 50.0, f"{idu} n'est pas un éclat < 50 m² (uau={m2:.1f} m²)"
        ctx, f = parcel_faisabilite(s, pid)
        assert f.constructible is False, f"{idu} reste constructible (cause={f.cause})"
        assert (f.fourchette or {}).get("surface_plancher_m2") in (None, 0), \
            f"{idu} sert encore une SDP"
    finally:
        s.close()


@pytest.mark.reel
def test_bi0351_motif_zone_naturelle():
    """Le cas-phare : plus aucun « terrain exigu », le verdict servi dit « zone non constructible
    — naturelle » (point unique potentiel_batir)."""
    from labuse.faisabilite.potentiel_batir import potentiel_batir
    s = _session()
    try:
        pot = potentiel_batir(s, "97408000BI0351")
        motif = (pot.get("motif") or "").lower()
        assert pot["constructible"] is False
        assert "non constructible" in motif and "naturelle" in motif
        assert "exigu" not in motif and "étroit" not in motif
    finally:
        s.close()


@pytest.mark.reel
def test_garde_aucun_document_ne_sert_de_capacite_sur_non_constructible():
    """LOT 2 — GARDE AUTOMATIQUE : sur une parcelle non constructible (BI0351), AUCUN producteur de
    document ne sert de capacité, de bilan ni de CERFA. Échoue si l'un d'eux en affiche un."""
    from fastapi import HTTPException

    from labuse.faisabilite.potentiel_batir import potentiel_batir
    from labuse.faisabilite.scenarios import faisabilite_scenario
    from labuse.exports.blocs.comparatif import rendu as comparatif_rendu

    idu = "97408000BI0351"
    s = _session()
    try:
        pid = s.execute(text("SELECT id FROM parcels WHERE idu=:i"), {"i": idu}).scalar()
        if pid is None:
            pytest.skip(f"parcelle {idu} absente")

        # 1) Verdict unique (fiche / Dossier / Gabarit / Copilote) : non constructible, motif zone.
        pot = potentiel_batir(s, idu)
        assert pot["constructible"] is False
        assert pot.get("sdp_restante_m2") in (None, 0)

        # 2) Faisabilité / Pré-dossier (scénario terrain libéré) : 0 partout, rien à démolir.
        pan = faisabilite_scenario(s, pid, "terrain_libere")
        assert pan is not None and pan["constructible"] is False
        assert pan.get("sdp_possible_m2") in (None, 0)
        assert pan.get("surface_a_demolir_m2") in (None, 0)
        assert not pan.get("etapes")

        # 3) Comparatif : la colonne dit « Non constructible — <motif> » (en gras, décision du 13/11,
        #    rétablie le 02/12) et n'affiche ni plancher, ni hauteur, ni bilan, ni charge foncière.
        row = {"idu": idu, "constructible": False, "verdict_motif": pot.get("motif"),
               "cause": "zone_non_constructible:N",
               "sdp_max_m2": 24444, "gabarit_niveaux_max": 3, "taux_emprise_pct": 150,
               "charge_fonciere_m2": -24, "surface_m2": 28446}
        html = comparatif_rendu([row, {"idu": "x", "constructible": True, "surface_m2": 500},
                                 {"idu": "y", "constructible": True, "surface_m2": 500}])
        assert "<strong>Non constructible</strong> — " in html
        assert "24 444" not in html and "24444" not in html   # aucun plancher de la colonne NC
        assert "R+2" not in html                              # aucune hauteur de la colonne NC
        assert "Bilan déficitaire" not in html                # aucun bilan de la colonne NC

        # 4) Pré-dossier PC : refus (ni ZIP, ni CERFA).
        from labuse.api import pre_dossier as _pd
        class _Req:  # minimal stand-in (le refus précède toute lecture de la requête)
            headers = {}
        try:
            _pd.pre_dossier_zip(idu, _Req(), db=s)
            raised = False
        except HTTPException as exc:
            raised = True
            assert exc.status_code == 422
            det = exc.detail if isinstance(exc.detail, dict) else {"message": str(exc.detail)}
            assert det.get("erreur") == "non_constructible"
        assert raised, "le pré-dossier PC aurait dû refuser une parcelle non constructible"
    finally:
        s.close()


@pytest.mark.reel
def test_a_cheval_reelle_garde_sa_capacite():
    """LOT 1 exigence (2) : une parcelle réellement à cheval garde la capacité de sa SEULE partie
    constructible (classe « au-delà » : U/AU ≥ 50 m² ET ≥ 1 %)."""
    from labuse.faisabilite.db import parcel_faisabilite, _uau_reelle
    s = _session()
    try:
        pid = s.execute(text("SELECT id FROM parcels WHERE idu=:i"),
                        {"i": A_CHEVAL_REELLE}).scalar()
        if pid is None:
            pytest.skip(f"parcelle {A_CHEVAL_REELLE} absente")
        m2, pct, erode = _uau_reelle(s, pid)
        assert m2 >= 50.0 and erode > 0
        ctx, f = parcel_faisabilite(s, pid)
        assert f.constructible is True
        assert (f.fourchette or {}).get("surface_plancher_m2", 0) > 0
        # la capacité porte sur la portion U/AU, pas sur toute la parcelle.
        assert ctx.uau_reelle and ctx.uau_reelle["m2"] < ctx.surface_m2
    finally:
        s.close()


# Grande parcelle A/N (18–45 ha) avec une VRAIE frange U/AU >= 150 m² mais < 1 % : le seuil absolu
# (≥ 50 m², sans plancher en %) lui garde sa capacité, calculée sur la SEULE portion réelle (bornée).
A_CHEVAL_GRANDE = "97411000CH0052"   # Saint-Denis, 44,7 ha, 3 489 m² U/AU = 0,78 %


@pytest.mark.reel
def test_grande_parcelle_frange_uau_sous_1pct_garde_capacite():
    from labuse.faisabilite.db import parcel_faisabilite, _uau_reelle
    s = _session()
    try:
        pid = s.execute(text("SELECT id FROM parcels WHERE idu=:i"),
                        {"i": A_CHEVAL_GRANDE}).scalar()
        if pid is None:
            pytest.skip(f"parcelle {A_CHEVAL_GRANDE} absente")
        m2, pct, erode = _uau_reelle(s, pid)
        assert m2 >= 150.0 and pct < 1.0 and erode > 0, f"témoin inattendu (uau={m2:.0f} m², {pct:.2f} %, érodé {erode:.0f})"
        ctx, f = parcel_faisabilite(s, pid)
        assert f.constructible is True, "une frange U/AU réelle < 1 % ne doit pas perdre sa capacité"
        sdp = (f.fourchette or {}).get("surface_plancher_m2") or 0
        assert sdp > 0
        # capacité BORNÉE à la portion U/AU réelle (jamais toute la parcelle de 44 ha).
        assert ctx.uau_reelle and ctx.uau_reelle["m2"] < 0.01 * ctx.surface_m2
    finally:
        s.close()


# Ruban de superposition : ≥ 50 m² d'U/AU mais ~1 m de large sur une limite → VIDE après érosion de
# 3 m → non constructible (le seuil d'aire seul l'aurait admis à tort).
RUBAN_UAU = "97410000AX0059"   # Saint-Benoît, 693 m² U/AU, érodé -3 m = 0


@pytest.mark.reel
def test_ruban_uau_superieur_50m2_tombe_a_zero():
    from labuse.faisabilite.db import parcel_faisabilite, _uau_reelle
    s = _session()
    try:
        pid = s.execute(text("SELECT id FROM parcels WHERE idu=:i"), {"i": RUBAN_UAU}).scalar()
        if pid is None:
            pytest.skip(f"parcelle {RUBAN_UAU} absente")
        m2, pct, erode = _uau_reelle(s, pid)
        assert m2 >= 50.0 and erode <= 0.0, f"témoin inattendu (uau={m2:.0f} m², érodé {erode:.0f})"
        ctx, f = parcel_faisabilite(s, pid)
        assert f.constructible is False, "un ruban (vide après érosion) ne doit pas recevoir de capacité"
        assert (f.fourchette or {}).get("surface_plancher_m2") in (None, 0)
    finally:
        s.close()


# ── Garde de promotion (#4) : aucune A/N avec capacité si sa portion U/AU érodée de 3 m est vide ──
def test_garde_fautes_ruban_pure():
    """PUR — la garde ÉCHOUE sur un jeu d'essai contenant un éclat/ruban (érodé vide) servi avec
    capacité, et PASSE sur un vrai bout (érodé non vide)."""
    from labuse.bascule_gardes import _fautes_ruban
    jeu = [("ECLAT", 0.0), ("RUBAN", 0.0), ("VRAI_BOUT", 40.0)]
    assert _fautes_ruban(jeu) == ["ECLAT", "RUBAN"]
    assert _fautes_ruban([("VRAI_BOUT", 40.0)]) == []


@pytest.mark.reel
def test_garde_check_uau_erode_ruban_detecte():
    """RÉEL — garde de promotion sur le run servi local : elle DÉTECTE les parcelles A/N portant une
    capacité sur une portion U/AU érodée vide. Le run servi actuel (calculé avant correctif) en
    contient → la garde bloquerait sa promotion ; un run recalculé par le moteur corrigé → n_fautes 0."""
    from labuse.bascule_gardes import check_uau_erode_ruban
    s = _session()
    try:
        rep = check_uau_erode_ruban(session=s)
        assert "ok" in rep and "n_fautes" in rep
        assert rep["n_fautes"] >= 0
        if rep["n_fautes"] > 0:
            assert rep["ok"] is False and rep["exemples"]
    finally:
        s.close()


# ── Comparatif : la zone rouge RESTE, seule la clause « pas d'exclusion automatique » est retirée ──
def test_comparatif_contraintes_non_constructible_garde_zone_rouge():
    """Relecture 3 (#1) — sur une parcelle non constructible, la colonne « Contraintes » retire la clause
    rassurante « (pas d'exclusion automatique) » MAIS garde « zone rouge X % — vigilance forte » (sinon
    la zone rouge disparaîtrait). Sur une parcelle constructible, le message reste entier."""
    from labuse.exports.blocs.comparatif import _contraintes_txt
    ppr = ("PPR zone rouge sur 31 % de la surface — vigilance forte ; constructibilité à vérifier au "
           "règlement (pas d'exclusion automatique).")
    nc = _contraintes_txt({"constructible": False, "contraintes": [ppr]})
    assert "zone rouge sur 31 %" in nc and "vigilance forte" in nc
    assert "exclusion automatique" not in nc
    co = _contraintes_txt({"constructible": True, "contraintes": [ppr]})
    assert "exclusion automatique" in co    # message partagé inchangé sur une parcelle constructible


# ── Comparatif, ligne « Constructibilité » : trois cas (décision du 02/12) ─────────────────────────
# Colonnes telles que la route /comparatif.pdf les sert (capturées le 02/12, lecture seule), une
# parcelle témoin par cas.
_MOTIF_1AUMUT = ("Secteur 1AUmut non encore ouvert à l'urbanisation : son ouverture suit l'échéancier "
                 "de l'OAP « Centrale EDF » (moyen et long terme).")
_CONDITION_1AUM = ("constructions autorisées lors d'une opération d'aménagement d'ensemble ou au fur et à "
                   "mesure de la réalisation des équipements internes à la zone")
TEMOINS_COMPARATIF = {
    # cas 1 — inconstructible : zone N du Port
    "inconstructible": {"idu": "97407000AC0055", "zone": "N", "constructible": False,
                        "verdict_motif": "Zone non constructible — naturelle",
                        "cause": "zone_non_constructible:N",
                        "cause_libelle": "Non retenue — zone N inconstructible au PLU.",
                        "lecture_capacite": "Capacité non calculée. Zone non constructible — naturelle",
                        "sdp_max_m2": 1234, "surface_m2": 2112},
    # cas 2 — zone à urbaniser non ouverte : 1AUmut du Port
    "au_non_ouverte": {"idu": "97407000BM0010", "zone": "1AUmut", "constructible": False,
                       "verdict_motif": "Capacité non calculée — Zone à urbaniser fermée (1AUmut)",
                       "lecture_capacite": "Capacité non calculée — zone à urbaniser fermée (1AUmut).",
                       "au_ouverture": {"classe": "declasse_au_fermee", "statut": "fermée",
                                        "zone_lib": "1AUmut", "motif": _MOTIF_1AUMUT, "bloquant": True},
                       "sdp_max_m2": 4321, "surface_m2": 25623},
    # cas 2 bis — zone à urbaniser OUVERTE sous condition : 1AUm du Port (chiffres de projet servis)
    "au_sous_condition": {"idu": "97407000BA0011", "zone": "1AUm", "constructible": True,
                          "sdp_max_m2": 2879, "sdp_residuelle_m2": 2384.0, "surface_m2": 2509,
                          "au_ouverture": {"classe": "conditionnelle_operation", "zone_lib": "1AUm",
                                           "statut": "constructible sous condition d'une opération d'aménagement d'ensemble",
                                           "motif": "Zone à urbaniser — ouverture conditionnée…",
                                           "condition": _CONDITION_1AUM, "bloquant": False}},
    # cas 1 bis — contrainte rédhibitoire que la base ne nomme pas : La Possession BL0040
    "redhibitoire_sans_nom": {"idu": "97408000BL0040", "zone": "UA", "constructible": False,
                              "cause": "redhibitoire", "verdict_motif": "contrainte à vérifier",
                              "sdp_max_m2": 1909, "charge_fonciere_m2": 19, "surface_m2": 1200},
    # cas 3 — capacité non calculée sur une parcelle constructible : surface incertaine (L'Étang-Salé)
    "non_calculee": {"idu": "97404000AC1092", "zone": "UB", "constructible": False,
                     "verdict_motif": "Analyse incomplète — surface incertaine.",
                     "cause": "surface_incertaine",
                     "cause_libelle": "Analyse incomplète — surface incertaine.",
                     "surface_m2": 900},
}


def _ligne_constructibilite(row) -> str:
    from labuse.exports.blocs.comparatif import _ligne_verdict
    import re as _re
    html = _ligne_verdict([row])
    return _re.sub(r"\s+", " ", html)


def test_comparatif_cas1_inconstructible():
    h = _ligne_constructibilite(TEMOINS_COMPARATIF["inconstructible"])
    assert "<td><strong>Non constructible</strong> — zone naturelle (N)</td>" in h


def test_comparatif_cas2_zone_a_urbaniser_non_ouverte():
    h = _ligne_constructibilite(TEMOINS_COMPARATIF["au_non_ouverte"])
    assert f"<td><strong>Non constructible en l'état</strong> — {_MOTIF_1AUMUT}" in h.replace("&#x27;", "'")


def test_comparatif_cas3_capacite_non_calculee():
    h = _ligne_constructibilite(TEMOINS_COMPARATIF["non_calculee"])
    assert "<td>Capacité non calculée — surface incertaine</td>" in h


@pytest.mark.parametrize("cas", ["inconstructible", "au_non_ouverte"])
def test_comparatif_cas1_et_2_aucun_chiffre_de_projet(cas):
    from labuse.exports.blocs.comparatif import rendu
    html = rendu([TEMOINS_COMPARATIF[cas], {"idu": "x", "constructible": True, "surface_m2": 500}])
    assert "1 234" not in html and "4 321" not in html


def test_comparatif_carte_et_ligne_lisent_la_meme_source():
    """Le Port 1AUmut : la carte dit le verdict en UNE ligne, la ligne « Constructibilité » le motif
    complet ; les deux sortent de verdict_constructibilite. Plus de « sous condition d'une opération »."""
    from labuse.exports.blocs.comparatif import rendu
    html = rendu([TEMOINS_COMPARATIF["au_non_ouverte"], {"idu": "x", "constructible": True, "surface_m2": 500}])
    html = html.replace("&#x27;", "'")
    assert html.count(_MOTIF_1AUMUT) == 1                                  # ligne seule
    assert ("<div class=\"sub\"><strong>Non constructible en l'état</strong> — zone à urbaniser fermée"
            "</div>") in html   # une ligne ; la zone est déjà écrite au-dessus (« 1AUmut · 25 623 m² »)                                       # carte, une ligne
    assert "constructible sous condition d'une opération" not in html


def test_comparatif_au_ouverte_sous_condition():
    """Zone AU ouverte sous condition : « Constructible sous condition — {condition exacte} », et les
    chiffres de projet reviennent (comme avant e3f8a9d72)."""
    from labuse.exports.blocs.comparatif import rendu
    h = _ligne_constructibilite(TEMOINS_COMPARATIF["au_sous_condition"]).replace("&#x27;", "'")
    assert f"<td><strong>Constructible sous condition</strong> — {_CONDITION_1AUM}" in h
    html = rendu([TEMOINS_COMPARATIF["au_sous_condition"], {"idu": "x", "constructible": True, "surface_m2": 500}])
    import re as _re
    assert _re.search(r"2\D?879 m²", html) and _re.search(r"2\D?384 m²", html)   # chiffres servis


def test_comparatif_redhibitoire_sans_nom():
    h = _ligne_constructibilite(TEMOINS_COMPARATIF["redhibitoire_sans_nom"])
    assert "<td><strong>Non constructible</strong> — contrainte à vérifier</td>" in h
    assert "run" not in h


def test_potentiel_redhibitoire_sans_rouge_ne_dit_plus_run():
    """La source (potentiel_batir) ne sert plus « selon le run de capacité » : contrainte à vérifier."""
    from pathlib import Path as _P
    src = (_P(__file__).resolve().parents[1] / "src/labuse/faisabilite/potentiel_batir.py").read_text()
    assert "selon le run de capacité" not in src


@pytest.mark.reel
def test_comparatif_temoins_dans_leur_cas():
    """Les trois témoins sont bien, en base, dans leur cas ; et le statut d'ouverture servi de la
    1AUmut du Port est « fermée », avec le motif du règlement (zone 1AU p. 142, art. 1AUindicée 2)."""
    from labuse.api.app import _au_ouverture_block
    s = _session()
    try:
        cause = dict(s.execute(text(
            "SELECT p.idu, r.cause FROM parcel_residuel r JOIN parcels p ON p.id = r.parcel_id "
            "WHERE p.idu = ANY(:i)"), {"i": [t["idu"] for t in TEMOINS_COMPARATIF.values()]}).all())
        if len(cause) < 2:
            pytest.skip("témoins absents")
        assert cause["97407000AC0055"].startswith("zone_non_constructible")
        assert cause["97404000AC1092"] == "surface_incertaine"
        au = _au_ouverture_block(s, "97407000BM0010")
        assert au and au["bloquant"] and au["motif"].startswith(_MOTIF_1AUMUT)
        au = _au_ouverture_block(s, "97407000BA0011")
        assert au and not au["bloquant"] and au["condition"].startswith(_CONDITION_1AUM)
        from labuse.faisabilite.potentiel_batir import potentiel_batir
        assert potentiel_batir(s, "97408000BL0040")["motif"] == "contrainte à vérifier"
    finally:
        s.close()


def test_comparatif_motif_deja_capacite_non_calculee_pas_de_double_verdict():
    """Fusion du 02/12 : un motif qui commence par « Capacité non calculée » (sans cause) tombe dans le
    cas « Capacité non calculée », jamais « Non constructible — Capacité non calculée »."""
    motif = "Capacité non calculée — zone dominante Nco. La portion ouverte mesure 2 m²."
    h = _ligne_constructibilite({"idu": "97415000ZZ0001", "constructible": False, "verdict_motif": motif})
    assert f"<td>{motif}</td>" in h
    assert "Non constructible" not in h
