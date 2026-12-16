"""CIRCUIT-5 lot 5 — le verrou des concepts et des moteurs. Preuves cassé → vert."""
from __future__ import annotations

import pytest

from labuse import circuit_verrous as CV
from labuse import sonde_circuit
from labuse.registre import donnees as D

pytestmark = pytest.mark.verrous


# ── V5a — un concept = un id ────────────────────────────────────────────────────────────

def test_v5a_prouve_casse_sur_un_doublon_de_libelle(monkeypatch):
    """Deux ids au même libellé normalisé (posés exprès) cassent le verrou — la casse et les
    accents ne suffisent pas à distinguer deux concepts."""
    dbl = dict(D.DONNEES)
    modele = next(iter(D.DONNEES.values()))
    dbl["zz_doublon_a"] = D.Donnee("Prix du marché", "€", "commune", "définition A",
                                   None, "passe_plat", "f:a")
    dbl["zz_doublon_b"] = D.Donnee("PRIX du   marche", "€", "commune", "définition B",
                                   None, "passe_plat", "f:b")
    monkeypatch.setattr(D, "DONNEES", dbl)
    r = CV.verrou_concepts()
    assert r.verdict == "casse"
    assert any("zz_doublon_a" in d and "zz_doublon_b" in d for d in r.details)


def test_v5a_prouve_casse_sur_une_definition_partagee_non_assumee(monkeypatch):
    dbl = dict(D.DONNEES)
    dbl["zz_def_a"] = D.Donnee("Libellé A", "€", "commune", "la même phrase exactement",
                               None, "passe_plat", "f:a")
    dbl["zz_def_b"] = D.Donnee("Libellé B", "€", "commune", "La même  phrase exactement",
                               None, "passe_plat", "f:b")
    monkeypatch.setattr(D, "DONNEES", dbl)
    r = CV.verrou_concepts()
    assert r.verdict == "casse"


def test_v5a_vert_sur_le_registre_reel_et_groupes_assumes():
    """Le registre réel passe : zéro collision hors les DEUX groupes assumés (hypothèses
    saisies, mosaïques ortho par période) — motivés dans le code et CONCEPTS-CANONIQUES.md."""
    r = CV.verrou_concepts()
    assert r.verdict == "ok", r.details
    assert len(D.DEFINITIONS_PARTAGEES_ASSUMEES) == 2


# ── V5b — une donnée = une fonction ─────────────────────────────────────────────────────

def test_v5b_prouve_casse_sur_un_sql_propre(monkeypatch):
    """Un `sql_propre` réintroduit (la régression que CIRCUIT-2 a éteinte) casse le verrou."""
    dbl = dict(D.DONNEES)
    dbl["zz_sauvage"] = D.Donnee("Compteur sauvage", "nombre", "global", "un SELECT dans un coin",
                                 None, "sql_propre", "api/app.py:9999")
    monkeypatch.setattr(D, "DONNEES", dbl)
    r = CV.verrou_une_donnee_une_fonction()
    assert r.verdict == "casse"
    assert any("zz_sauvage" in d and "sql_propre" in d for d in r.details)


def test_v5b_prouve_casse_sans_fonction(monkeypatch):
    dbl = dict(D.DONNEES)
    dbl["zz_sans_fonction"] = D.Donnee("Sans producteur", "nombre", "global", "def",
                                       None, "passe_plat", "  ")
    monkeypatch.setattr(D, "DONNEES", dbl)
    r = CV.verrou_une_donnee_une_fonction()
    assert r.verdict == "casse"


def test_v5b_vert_sur_le_registre_reel():
    r = CV.verrou_une_donnee_une_fonction()
    assert r.verdict == "ok", r.details[:5]
    assert "sql_propre = 0, front = 0" in r.preuve


# ── V5c — zéro couple silencieux ────────────────────────────────────────────────────────

def test_v5c_prouve_casse_sur_un_couple_silencieux(monkeypatch):
    """Un chiffre multi-robinets retiré de NON_SONDES (silence posé exprès) casse le verrou,
    et le détail NOMME le couple — jamais un « non couvert »."""
    ampute = dict(sonde_circuit.NON_SONDES)
    ampute.pop("taux_lls_pct")
    monkeypatch.setattr(sonde_circuit, "NON_SONDES", ampute)
    r = CV.verrou_couples_sondes()
    assert r.verdict == "casse"
    assert any("taux_lls_pct" in d for d in r.details)


def test_v5c_vert_et_ventile_les_238_couples():
    r = CV.verrou_couples_sondes()
    assert r.verdict == "ok", r.details[:5]
    assert "couples sondés" in r.preuve and "mono-robinet" in r.preuve


def test_sonde_couvre_reference_le_registre():
    """SONDE_COUVRE ne peut nommer que des robinets qui SERVENT le chiffre (vérité croisée
    avec le registre — un mapping qui dérive casserait ici)."""
    from labuse.registre import CHIFFRES, ROBINETS
    robs_par_chiffre: dict[str, set] = {}
    for rid, rob in ROBINETS.items():
        for c in rob.chiffres:
            robs_par_chiffre.setdefault(c, set()).add(rid)
    for c, robs in sonde_circuit.SONDE_COUVRE.items():
        assert c in CHIFFRES, c
        for r in robs:
            assert r in ROBINETS, (c, r)
            assert r in robs_par_chiffre.get(c, set()), (c, r)
    for c in sonde_circuit.NON_SONDES:
        assert c in CHIFFRES, c


# ── 5.3 — témoins tournants ─────────────────────────────────────────────────────────────

@pytest.mark.db
def test_temoins_tournants_deterministes_et_bornes(db_session):
    """Le tirage du jour est DÉTERMINISTE (rejouable dans la nuit), borné à n, et tiré des
    parcelles consultées la VEILLE (journal d'usage)."""
    from sqlalchemy import text
    db_session.execute(text(
        "CREATE TABLE IF NOT EXISTS consultation_log (id bigserial PRIMARY KEY,"
        " ts timestamptz DEFAULT now(), sujet text, chemin text, idu varchar(20))"))
    db_session.execute(text("DELETE FROM consultation_log"))
    for i in range(80):
        db_session.execute(text(
            "INSERT INTO consultation_log (idu, ts, sujet, chemin) "
            "VALUES (:i, now(), 'parcelle', '/parcels')"),
            {"i": f"974150000A{i:04d}"})
    t1 = sonde_circuit.temoins_tournants(db_session, n=50)
    t2 = sonde_circuit.temoins_tournants(db_session, n=50)
    assert t1 == t2                       # même jour → même tirage
    assert len(t1) == 50
    db_session.execute(text(
        "UPDATE consultation_log SET ts = now() - interval '3 days'"))
    assert sonde_circuit.temoins_tournants(db_session, n=50) == []   # rien consulté hier


# ── V5f — tout chiffre d'un outil porte un id du registre (OUTILS-FIX-5 lot 7) ────────────

def test_v5f_prouve_casse_sur_une_lecture_directe(monkeypatch):
    """Un robinet d'outil qui sert un chiffre ABSENT du registre (= une lecture directe de la
    base, hors id) casse le verrou, et le détail NOMME l'outil et le chiffre."""
    from labuse.registre.robinets import Robinet
    import labuse.registre as reg
    faux = dict(reg.ROBINETS)
    faux["outil_faisabilite"] = Robinet(
        "outil", "Faisabilité", None, "/modules/faisabilite", "json_puis_js",
        ("chiffre_lu_en_direct_hors_registre",), None)
    monkeypatch.setattr(reg, "ROBINETS", faux)
    r = CV.verrou_outils_registre()
    assert r.verdict == "casse"
    assert any("chiffre_lu_en_direct_hors_registre" in d for d in r.details)


# OUTILS-ETUDES-1 — les clés des études SERVIES par la page Études (frontend catalogue.ts).
_ETUDES_ATTENDUES = {
    "etude-faisabilite", "gabarit", "analyse-annonce", "bilan",
    "dossier", "apporteur", "pre-dossier", "page-acquereur",
}


def _cles_etudes_page() -> set[str]:
    """Les clés du CATALOGUE des études (frontend/src/components/documents/catalogue.ts) : chaque
    entrée `{ key: '…', nom: … }`. Les champs d'interface (`key: string`, sans quote) sont exclus."""
    import re
    from pathlib import Path
    p = Path(CV.__file__).resolve().parents[2] / "frontend/src/components/documents/catalogue.ts"
    return {m.group(1) for m in re.finditer(r"\bkey:\s*'([^']+)'", p.read_text(encoding="utf-8"))}


def test_v5f_vert_sur_les_16_outils_et_8_etudes():
    """Sur l'état réel : les outils du menu (registry.ts) ont tous leur robinet, et chaque chiffre
    servi est un id du registre — aucune lecture directe.
    OUTILS-ETUDES-1 (mandat, accord Vic) : les études — qui PARTENT d'une parcelle et PRODUISENT un
    document — vivent sur la page Études (catalogue.ts). HUIT études : Étude de faisabilité, Gabarit
    réglementaire, Estimer un bien, Bilan promoteur, Dossier de la parcelle, Brief apporteur, Pré-dossier
    PC, et **Page acquéreur** (arrivée de main comme 17e outil, rangée ici).
    GABARIT-OUTIL-1 (mandat Vic) : le « Gabarit réglementaire » RETROUVE sa carte au menu Outils (famille
    « Sur une parcelle ») → le menu passe de 14 à QUINZE outils. Le gabarit vit donc aux DEUX endroits
    LÉGITIMEMENT : l'écran de l'outil (carte menu, COMPONENTS.gabarit) ET la carte Études (qui produit le
    PDF). Les clés `programme`, `analyser-annonce`, `page-acquereur` restent au registre en `hidden`
    (routes #m=… conservées) mais SANS carte au menu. Ce garde protège le RANGEMENT, pas seulement un
    nombre : il exige les 15 outils AU MENU **et** les 8 études À LA PAGE ÉTUDES. Historique :
    scoreur-adresse retiré (18→17), renouvellement plié (17→16), programme→Études, analyser-annonce→Études
    (→14 outils), page-acquereur → Études (8e étude), gabarit REMIS au menu (14→15 outils),
    RETOUCHES-1216 : « ERP · état des risques » AJOUTÉ au menu (15→16), il reste aussi dans Études."""
    cles = CV._cles_outils_menu()
    assert len(cles) == 16, f"attendu 16 outils au menu, vu {len(cles)} : {sorted(cles)}"
    assert "scoreur-adresse" not in cles
    assert "renouvellement" not in cles
    assert "programme" not in cles                 # Étude de faisabilité → page Études
    assert "gabarit" in cles                        # GABARIT-OUTIL-1 — Gabarit réglementaire REMIS au menu
    assert "analyser-annonce" not in cles          # Estimer un bien → page Études
    assert "page-acquereur" not in cles            # OUTILS-ETUDES-1 — Page acquéreur → page Études (hors menu)
    assert "erp" in cles                           # RETOUCHES-1216 — ERP au menu Outils (et toujours dans Études)
    # Les 8 études sont bien SERVIES par la page Études (le garde protège le rangement, pas qu'un nombre).
    etudes = _cles_etudes_page()
    assert _ETUDES_ATTENDUES <= etudes, (
        f"études manquantes à la page Études : {sorted(_ETUDES_ATTENDUES - etudes)}")
    # Gabarit vit AUX DEUX endroits (écran outil + carte Études/PDF) ; Estimer un bien et Page acquéreur, en études.
    assert {"gabarit", "analyse-annonce", "page-acquereur"} <= etudes
    r = CV.verrou_outils_registre()
    assert r.verdict == "ok", r.details[:5]
    assert "16 outils du menu" in r.preuve
