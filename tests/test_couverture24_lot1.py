"""COUVERTURE-24 lot 1 — plus aucun faux silence.

Rapport : ~/Desktop/audit-outils/COUVERTURE-24.md (§3). Une phrase d'absence (« aucun », « hors »,
« rien à signaler », « vérifié ») n'est servie que si la source couvre RÉELLEMENT la commune de la
parcelle, d'après le registre de couverture (`labuse.couverture`), calculé depuis la base. Hors
couverture, le client lit « non vérifié pour cette commune — à confirmer en mairie », à l'écran (fiche,
Pièges et risques), dans le Dossier, au Copilote et dans les filtres d'exclusion.

Cas réels (parcelles du rapport) :
  · prescriptions PLU absentes du GPU : Saint-André BI0229, Saint-Leu DF0105, Petite-Île AR1019 ;
  · DPU publié en « renforcé » seulement : Le Tampon CL1134, Sainte-Marie AT2092 (zone A, hors du renforcé de 1 430 ha) ;
  · carte d'aléa mouvement de terrain absente : Saint-Denis AI0197 ;
  · zones humides (inventaires par secteurs) ; remplacements OCS GE / DPF ; commune au RNU (Saint-Philippe).

Lecture seule sur la base applicative réelle (LABUSE_APP_DATABASE_URL).
"""
from __future__ import annotations

import json
import os
import re

import pytest

pytestmark = [pytest.mark.local, pytest.mark.reel]

PHRASE = "non vérifié pour cette commune — à confirmer en mairie"

PRESCRIPTIONS = ("97409000BI0229", "97413000DF0105", "97405000AR1019")
DPU_RENFORCE_SEUL = ("97422000CL1134", "97418000AT2092")
MVT_STD = "97411000AI0197"
RNU_SPH = "97417000BC0831"


@pytest.fixture(scope="module")
def eng():
    from sqlalchemy import create_engine, event
    url = os.environ.get("LABUSE_APP_DATABASE_URL")
    if not url:
        pytest.skip("LABUSE_APP_DATABASE_URL absent — base applicative réelle inconnue")
    e = create_engine(url)

    @event.listens_for(e, "connect")
    def _ro(dbapi_conn, rec):          # lecture seule stricte
        c = dbapi_conn.cursor()
        c.execute("SET default_transaction_read_only = on")
        c.close()
        dbapi_conn.commit()
    return e


@pytest.fixture(autouse=True)
def _base_reelle(eng):
    from labuse import db as db_mod
    ancien = db_mod._engine, db_mod._Session
    db_mod._engine, db_mod._Session = eng, None
    try:
        yield
    finally:
        db_mod._engine, db_mod._Session = ancien


_CACHE: dict = {}


def _fiche(eng, idu):
    if idu not in _CACHE:
        from sqlalchemy.orm import Session
        from labuse.api.app import parcel_fiche
        from labuse.api import servitudes as sv
        from labuse.exports import builder
        with Session(eng) as s:
            f = parcel_fiche(idu, db=s, request=None)
            serv = sv.servitudes_invisibles(idu, db=s)
            html = builder.construire(s, idu, "dossier", fiche=f).html
        _CACHE[idu] = (f, serv, html)
    return _CACHE[idu]


def _lignes(f, layer):
    return [l for l in f["lines"] if l["layer"] == layer]


def _verifie_box(html: str) -> str:
    """Le texte de l'encadré « Vérifié : rien à signaler » du Dossier (toutes occurrences)."""
    out = []
    for m in re.finditer(r'<div class="sansobjet"><div class="t">Vérifié : rien à signaler</div>(.*?)</div>',
                         html, re.S):
        out.append(m.group(1))
    return "\n".join(out)


# ── 1. Prescriptions PLU (ER / EBC) ─────────────────────────────────────────────────────────────

@pytest.mark.parametrize("idu", PRESCRIPTIONS)
def test_prescriptions_non_verifiees_fiche(eng, idu):
    f, _, _ = _fiche(eng, idu)
    pass_aucune = [l for l in _lignes(f, "prescription_plu")
                   if l["result"] == "PASS" and "Aucune prescription" in l["detail"]]
    assert not pass_aucune, f"faux silence fiche : {pass_aucune}"
    assert any(l["result"] == "UNKNOWN" and PHRASE in l["detail"] for l in _lignes(f, "prescription_plu"))
    assert (f["dispositifs"] or {}).get("prescriptions", {}).get("etat") == "non_verifie", f["dispositifs"]


@pytest.mark.parametrize("idu", PRESCRIPTIONS)
def test_prescriptions_non_verifiees_dossier(eng, idu):
    _, _, html = _fiche(eng, idu)
    box = _verifie_box(html)
    for faux in ("Hors emplacement réservé", "Hors espace boisé classé"):
        assert faux not in box, f"Dossier : « {faux} » sous « Vérifié : rien à signaler »"
        assert faux not in html
    assert PHRASE in html
    assert html.count("prescriptions du PLU : " + PHRASE) == 1, "ligne « non vérifié » en double"
    assert "Secteurs d&#x27;information sur les sols (SIS) : non vérifié" not in html   # inventaire complet


@pytest.mark.parametrize("idu", PRESCRIPTIONS)
def test_prescriptions_pieges_et_risques(eng, idu):
    _, serv, _ = _fiche(eng, idu)
    assert "Prescription du PLU (constructibilité)" not in serv["verifie"]


# ── 2. DPU renforcé seul (Le Tampon, Sainte-Marie) ──────────────────────────────────────────────

@pytest.mark.parametrize("idu", DPU_RENFORCE_SEUL)
def test_dpu_renforce_seul_non_verifie(eng, idu):
    f, serv, html = _fiche(eng, idu)
    dpu = f["dispositifs"]["dpu"]
    assert dpu["etat"] != "hors", f"faux « hors périmètre » : {dpu}"
    if dpu["etat"] != "servi":                 # dans un périmètre renforcé : c'est un fait positif
        assert PHRASE in (dpu.get("detail") or ""), dpu
        assert "Préemption" not in serv["verifie"]
        assert "Hors périmètre de préemption urbaine publié" not in html
        from labuse.copilote_v2.resume_fiche import valeur_dpu_texte
        assert "hors du périmètre" not in (valeur_dpu_texte(dpu) or "")


# ── 3. Aléa mouvement de terrain à Saint-Denis ─────────────────────────────────────────────────

def test_mvt_saint_denis_non_verifie(eng):
    """Avant le chargement (base sans aléa MVT à Saint-Denis) : « non vérifié », jamais « aucun aléa ».
    Après le chargement autorisé du 01/12/2026 (PAC DEAL du 26/11/2026, 17 zones) : l'aléa est NOMMÉ avec son
    niveau (AI0197 : fort 17,8 %, moyen 48,3 %, faible 30,0 %, négligeable 3,9 %), plus de « non vérifié »."""
    from sqlalchemy.orm import Session
    from labuse import couverture as cv
    with Session(eng) as s:
        charge = cv.couvre(s, "alea_mvt", "Saint-Denis")
    f, serv, html = _fiche(eng, MVT_STD)
    assert not [l for l in _lignes(f, "risques") if l["result"] == "PASS"], "« Aucun risque PPR/aléa »"
    assert "aucun aléa réglementaire ne touche cette parcelle" not in html
    al = f.get("aleas") or {}
    if charge:
        natures = [(a["nature"], a.get("niveau")) for a in al.get("liste") or []]
        assert any("mouvement" in n.lower() and (niv or "").lower() == "fort" for n, niv in natures), natures
        assert "mouvement_terrain" not in (al.get("non_verifie") or []), al
        assert "Aléas naturels" not in serv.get("non_couvert", [])
    else:
        assert any(l["result"] == "UNKNOWN" and "mouvement de terrain" in l["detail"].lower()
                   and PHRASE in l["detail"] for l in f["lines"]), [l["detail"] for l in _lignes(f, "risques")]
        assert "Aléas naturels" not in serv["verifie"]
        assert "mouvement de terrain" in html and PHRASE in html
        assert "mouvement_terrain" in (al.get("non_verifie") or []), al


# ── 4. Zones humides : jamais « aucune intersection » (inventaire par secteurs) ─────────────────

@pytest.mark.parametrize("idu", ("97409000BI0229", "97423000AK0629"))
def test_zone_humide_jamais_verifiee_par_absence(eng, idu):
    f, serv, _ = _fiche(eng, idu)
    assert "Zone humide" not in serv["verifie"]
    zh = _lignes(f, "zone_humide")
    assert all(l["result"] != "PASS" for l in zh), zh


# ── 5. Une seule réponse « occupation du sol » : l'OCS GE à la parcelle, plus la BD CARTO ────────

@pytest.mark.parametrize("idu", ("97409000BI0229", MVT_STD))
def test_ocs_ge_remplace_bd_carto(eng, idu):
    f, _, html = _fiche(eng, idu)
    tout = json.dumps(f["lines"], ensure_ascii=False)
    assert "BD CARTO" not in tout, "la ligne BD CARTO (grain grossier) est encore servie"
    oc = _lignes(f, "ocs_ge")
    assert len(oc) == 1 and "OCS GE" in oc[0]["detail"], oc


# ── 6. Ravines : le domaine public fluvial de la DEAL, pas les seuls tronçons BD TOPO ────────────

@pytest.mark.parametrize("idu", (RNU_SPH, "97409000BI0229"))
def test_ravine_lit_le_dpf(eng, idu):
    f, _, _ = _fiche(eng, idu)
    rv = _lignes(f, "ravine")
    assert len(rv) == 1 and "domaine public fluvial" in rv[0]["detail"], rv
    assert "DEAL" in (rv[0].get("source") or "") or "DPF" in (rv[0].get("source") or ""), rv


# ── 7. Commune au RNU : aucune phrase sur l'ER / l'EBC « du PLU » ───────────────────────────────

def test_rnu_aucune_phrase_er_ebc_du_plu(eng):
    f, _, html = _fiche(eng, RNU_SPH)
    motif = re.compile(r"(emplacement réservé|espace boisé classé)[^.<]{0,30}du PLU", re.I)
    assert not motif.search(html), motif.search(html)
    assert not motif.search(json.dumps(f, ensure_ascii=False, default=str))
    assert (f["dispositifs"] or {}).get("prescriptions", {}).get("etat") == "rnu"


# ── 8. Filtre carte « exclure » : une commune non couverte n'est pas « sans X » ──────────────────

def test_filtre_exclusion_ecarte_les_communes_non_couvertes(eng):
    from sqlalchemy.orm import Session
    from labuse import couverture as cv
    with Session(eng) as s:
        non = cv.communes_non_couvertes_pour_flags(s, ["prescription_plu"])
        assert {"Saint-André", "Saint-Leu", "Petite-Île"} <= set(non)
        # Saint-Denis : non couvert pour les risques tant que l'aléa MVT n'est pas chargé ; couvert après.
        assert ("Saint-Denis" in cv.communes_non_couvertes_pour_flags(s, ["risques"])) == (
            not cv.couvre(s, "alea_mvt", "Saint-Denis"))
