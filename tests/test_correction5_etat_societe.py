"""CORRECTION-5 — LOT 0 : le FILET « société radiée / siège fermé ».

La base SAIT (cache `owner_enrichment`, API Recherche d'entreprises) qu'une société est radiée ou que son
siège est fermé ; seule la fiche s'en servait. Témoins au 29/11/2026. Base `labuse` en LECTURE SEULE.
8 et 9 restent ROUGES tant que le cache n'est pas rafraîchi (écriture à autoriser, A-AUTORISER.md).
"""
from __future__ import annotations

import re
import sys
from contextlib import contextmanager
from pathlib import Path

import pytest
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import Session

APP_URL = "postgresql+psycopg://openclaw@localhost:5432/labuse"


@contextmanager
def _ro():
    eng = create_engine(APP_URL, connect_args={"options": "-c default_transaction_read_only=on"})
    sys.path.insert(0, "scripts")
    from api_lecture_seule import _DDL_IDEMPOTENTE

    @event.listens_for(eng, "before_cursor_execute", retval=True)
    def _n(conn, cursor, statement, parameters, context, executemany):  # noqa: ARG001
        if _DDL_IDEMPOTENTE.match(statement or ""):
            return "SELECT 1", ({} if isinstance(parameters, dict) else ())
        return statement, parameters
    try:
        with Session(eng) as db:
            db.execute(text("SET statement_timeout = 0"))
            yield db
    finally:
        eng.dispose()


_SUCC = {}


def _ligne_succession(idu):
    if not _SUCC:
        from labuse.api import modules
        with _ro() as db:
            for i in modules._calcul_successions(db, None, None, 10000, 0)["items"]:
                _SUCC[i["idu"]] = i
    return _SUCC.get(idu)


# ───────────── 1 à 4 — Successions ─────────────
@pytest.mark.db
@pytest.mark.reel
@pytest.mark.parametrize("idu, date", [("97410000AI0652", "02/10/2024"), ("97416000HX0733", "30/10/2009"),
                                       ("97411000CH0142", "28/11/2024"), ("97411000AE0725", "18/03/2026")])
def test_01_04_successions_societe_radiee(idu, date):
    it = _ligne_succession(idu)
    if it is None:
        pytest.skip(f"{idu} n'est plus listée (CORRECTION-1 : propriétaire à vérifier)")
    assert (it.get("societe_etat") or {}).get("libelle") == f"société radiée le {date}", it.get("societe_etat")


@pytest.mark.db
@pytest.mark.reel
def test_01b_filtre_radiees_et_compteur():
    from labuse.api import modules
    with _ro() as db:
        r = modules._calcul_successions(db, None, None, 10000, 0, radiees=True)
    assert r["total"] == r["n_societes_radiees"] > 0
    assert all((i.get("societe_etat") or {}).get("etat") == "cessee" for i in r["items"])


# ───────────── 5 · 6 — Courrier ─────────────
@pytest.mark.db
@pytest.mark.reel
def test_05_courrier_societe_radiee_bloque():
    from labuse.courrier_adressage import resoudre_destinataire
    with _ro() as db:
        r = resoudre_destinataire(db, "97410000AI0652")
    assert r["bloque"] and r["code"] == "societe_radiee", r
    assert r["motif"].startswith("Société radiée le 02/10/2024, siège fermé : écrire au liquidateur")


@pytest.mark.db
@pytest.mark.reel
def test_06_courrier_siege_ferme_societe_active():
    from labuse.courrier_adressage import resoudre_destinataire
    with _ro() as db:
        r = resoudre_destinataire(db, "97411000ES0132")   # SCI TECHER : A + siège F (cache du 10/07/2026)
    assert r["bloque"] and r["code"] in ("siege_ferme", "societe_radiee"), r


# ───────────── 7 — fiche ─────────────
@pytest.mark.db
@pytest.mark.reel
def test_07_fiche_societe_radiee():
    from labuse.api.app import parcel_fiche
    import json
    with _ro() as db:
        f = parcel_fiche("97410000AI0652", db=db)
    blob = json.dumps(f, ensure_ascii=False, default=str)
    assert "société radiée le 02/10/2024" in blob


# ───────────── 8 · 9 — après rafraîchissement du cache (LOT 3, écriture à autoriser) ─────────────
@pytest.mark.db
@pytest.mark.reel
def test_08_sci_techer_radiee_apres_rafraichissement():
    from labuse.societe_etat import etat_societe, libelle
    with _ro() as db:
        e = etat_societe(db, "398216812")
    assert libelle(e) == "société radiée le 15/07/2026", e


@pytest.mark.db
@pytest.mark.reel
def test_09_departement_personne_publique_bloque():
    """Décision C5-D2 (30/11/2026) : les personnes publiques restent BLOQUÉES au Courrier propriétaire,
    avec un motif clair « personne publique » — même quand leur siège est relevé."""
    from labuse.courrier_adressage import resoudre_destinataire
    with _ro() as db:
        r = resoudre_destinataire(db, "97416000CD0062")
    assert r["bloque"] and r["code"] == "personne_publique", r
    assert "personne publique" in r["motif"].lower() and "ni siège déclaré" not in r["motif"], r


# ───────────── 10 — unitaire ─────────────
def test_10_etat_depuis_payload():
    from labuse.societe_etat import etat_depuis_payload, libelle
    c = etat_depuis_payload({"etat_administratif": "C", "date_fermeture": "2024-10-02",
                             "siege": {"etat_administratif": "F", "adresse": "X"}})
    assert c["etat"] == "cessee" and libelle(c) == "société radiée le 02/10/2024"
    a = etat_depuis_payload({"etat_administratif": "A", "siege": {"etat_administratif": "F",
                                                                  "date_fermeture": "2026-04-14"}})
    assert a["etat"] == "active" and a["siege_ferme"] and libelle(a) == "siège fermé le 14/04/2026"
    assert etat_depuis_payload(None)["etat"] == "inconnu"      # jamais « active » par défaut
    assert etat_depuis_payload({})["etat"] == "inconnu"


@pytest.mark.db
def test_10b_etat_societe_batch_labuse_test(db_session):
    import json
    from labuse.societe_etat import etat_societe_batch
    db_session.execute(text("CREATE TABLE IF NOT EXISTS owner_enrichment (siren text, payload jsonb, fetched_at timestamptz)"))
    db_session.execute(text("INSERT INTO owner_enrichment (siren, payload, fetched_at) VALUES "
                            "('999999990', CAST(:p AS jsonb), now())"),
                       {"p": json.dumps({"etat_administratif": "C", "date_fermeture": "2020-01-02"})})
    r = etat_societe_batch(db_session, ["999999990", "999999991"])
    assert r["999999990"]["etat"] == "cessee" and r["999999991"]["etat"] == "inconnu"


# ───────────── structurel : un seul lecteur de l'état administratif ─────────────
EXEMPTES = {"src/labuse/scoring/score_v.py": "scoring (au recalcul seulement, ne doit pas changer)",
            "src/labuse/connectors/recherche_entreprises.py": "le connecteur qui PRODUIT le payload",
            "src/labuse/verite_terrain_sources.py": "banc de vérité terrain (réponse API brute)",
            "src/labuse/societe_etat.py": "le point unique"}


def test_structurel_un_seul_lecteur_etat_administratif():
    fautifs = []
    for f in Path("src/labuse").rglob("*.py"):
        if str(f) in EXEMPTES:
            continue
        for i, l in enumerate(f.read_text(encoding="utf-8").splitlines()):
            if l.lstrip().startswith("#"):
                continue
            if re.search(r"payload->>'etat_administratif'|\.get\(\"etat_administratif\"\)|\[\"etat_administratif\"\]", l):
                fautifs.append(f"{f}:{i + 1}")
    assert not fautifs, fautifs
