"""CORRECTION-3 — LOT 0 : le FILET « une seule source par grandeur ».

Le même terrain ne doit recevoir qu'UN chiffre : plancher restant (`potentiel_batir`), emprise bâtie
(`bati.emprise_bati_bdtopo_m2` / `bati.classify`), piscines (point unique `piscines_servies`),
changements de propriétaires (`proprietaire_historique`), prix de secteur (bloc Marché de la fiche).
Lecture seule de la base servie `labuse`. Écrits AVANT correction (rouges sur le code d'origine).
"""
from __future__ import annotations

import re
from contextlib import contextmanager
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

APP_URL = "postgresql+psycopg://openclaw@localhost:5432/labuse"


@contextmanager
def _ro():
    eng = create_engine(APP_URL, connect_args={"options": "-c default_transaction_read_only=on"})
    # DDL idempotentes (CREATE … IF NOT EXISTS) neutralisées : en lecture seule PostgreSQL les refuse et
    # perd la transaction de la fiche (blocs « erreur technique » qui n'existent pas en service) — même
    # règle que scripts/api_lecture_seule.py. Toute vraie écriture reste refusée.
    import sys
    sys.path.insert(0, "scripts")
    from api_lecture_seule import _DDL_IDEMPOTENTE
    from sqlalchemy import event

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


def _succ(db, limit=60):
    from labuse.api import modules
    return modules._calcul_successions(db, None, None, limit, 0)


def _pot(db, idu):
    from labuse.faisabilite.potentiel_batir import potentiel_batir
    return potentiel_batir(db, idu)


# ───────────── 1 à 4 — Successions : plancher = potentiel_batir (porte comprise) ─────────────
@pytest.mark.db
@pytest.mark.reel
@pytest.mark.parametrize("idu", ["97414000EN1148", "97402000AH0273", "97422000CS1520", "97420000AC0643",
                                 "97402000AD1057", "97414000EN1142", "97414000EN1740"])
def test_01_03_successions_rien_a_batir_affiche_0(idu):
    with _ro() as db:
        items = {i["idu"]: i for i in _succ(db, 6000)["items"]}
        pot = _pot(db, idu)
    assert pot.get("rien_a_batir"), f"{idu} : la fiche ne dit plus « rien à bâtir » ({pot.get('libelle')})"
    if idu in items:
        assert items[idu]["sdp_residuelle_m2"] in (0, None), \
            f"Successions {idu} : {items[idu]['sdp_residuelle_m2']} m² alors que la fiche dit « {pot.get('libelle')} »"


@pytest.mark.db
@pytest.mark.reel
def test_04_successions_premiere_ligne():
    with _ro() as db:
        first = _succ(db, 1)["items"][0]
        pot = _pot(db, first["idu"])
    assert first["idu"] == "97411000BL0098", first
    assert first["sdp_residuelle_m2"] == pot["sdp_restante_m2"]


@pytest.mark.db
@pytest.mark.reel
def test_04b_successions_valeur_egale_fiche_sur_la_page():
    with _ro() as db:
        items = _succ(db, 50)["items"]
        from labuse.faisabilite.potentiel_batir import potentiel_batir_batch
        pots = potentiel_batir_batch(db, [i["idu"] for i in items])
    for i in items:
        p = pots[i["idu"]]
        attendu = 0 if p.get("rien_a_batir") else p.get("sdp_restante_m2")
        assert i["sdp_residuelle_m2"] == attendu, (i["idu"], i["sdp_residuelle_m2"], attendu, p.get("libelle"))


# ───────────── 5 — fiche : Analyse LABUSE alignée sur le potentiel servi ─────────────
@pytest.mark.db
@pytest.mark.reel
def test_05_fiche_analyse_sans_sdp_si_rien_a_batir():
    from labuse.api.app import parcel_fiche
    with _ro() as db:
        f = parcel_fiche("97414000EN1148", db=db)
    assert (f.get("potentiel_a_batir") or {}).get("rien_a_batir")
    libs = " | ".join(c.get("libelle", "") for c in ((f.get("analyse_labuse") or {}).get("contributions") or []))
    m = re.search(r"(\d+) m² de surface de plancher constructible restante", libs)
    assert not (m and int(m.group(1)) > 0), f"Analyse LABUSE : « {libs} » à côté de « Rien à bâtir »"


# ───────────── 6 · 7 — Solaire : toit = emprise bâtie de la fiche ─────────────
def _fiche_emprise(db, idu):
    from labuse.api.app import parcel_fiche
    return (parcel_fiche(idu, db=db).get("le_bien") or {}).get("emprise_batie_m2")


@pytest.mark.db
@pytest.mark.reel
@pytest.mark.parametrize("idu, toit", [("97413000DI0361", 59), ("97414000EK0341", 168), ("97410000BW0468", 222)])
def test_06_07_solaire_toit_egal_fiche(idu, toit):
    from labuse.api import modules
    with _ro() as db:
        s = modules.prospection_solaire_parcelle(idu, db=db)
    with _ro() as db:
        emp = _fiche_emprise(db, idu)
    assert s["toit_m2"] == round(emp) == toit, (idu, s["toit_m2"], emp)


@pytest.mark.db
@pytest.mark.reel
def test_06b_solaire_di0361_puissance():
    from labuse.api import modules
    with _ro() as db:
        s = modules.prospection_solaire_parcelle("97413000DI0361", db=db)
    assert (round(s["kwc"], 1), s["prod_annuel"]) == (11.8, round(11.8 * s["productible"])), s


# ───────────── 8 — Scan patrimoine : état bâti = fiche ─────────────
@pytest.mark.db
@pytest.mark.reel
@pytest.mark.parametrize("idu, siren", [("97402000AK1910", "500257316"), ("97416000HS0612", "880175401")])
def test_08_scan_etat_bati_egal_fiche(idu, siren):
    from labuse import bati
    from labuse.api import modules
    from labuse.api.app import parcel_fiche
    with _ro() as db:
        scan = modules.patrimoine(siren=siren, fmt="json", limit=2000, offset=0, blocs_limit=12,
                                  request=None, db=db)
        fiche = parcel_fiche(idu, db=db)
    item = next(i for i in scan["items"] if i["idu"] == idu)
    code_fiche = (fiche.get("le_bien") or {}).get("code")      # « vacant » = Aucun bâti significatif
    assert code_fiche == "vacant", code_fiche
    assert (item.get("etat_bati") or {}).get("code") == code_fiche, (item.get("etat_bati"), code_fiche)


# ───────────── 9 · 10 — Piscines : deux nombres, même statut que la fiche ─────────────
@pytest.mark.db
@pytest.mark.reel
def test_09_piscines_compteur_deux_nombres():
    from labuse.api import modules
    with _ro() as db:
        r = modules.prospection_piscines(commune=None, inclure_incertaines=True, db=db)
    assert r.get("confirmees") == 12561 and r.get("a_confirmer") == 11629, \
        {k: r.get(k) for k in ("total", "confirmees", "a_confirmer")}


@pytest.mark.db
@pytest.mark.reel
@pytest.mark.parametrize("idu", ["97412000BL1161", "97415000CK0667"])
def test_10_piscine_a_confirmer_meme_statut(idu):
    from labuse import piscines_servies
    from labuse.api.app import parcel_fiche
    with _ro() as db:
        p = piscines_servies.piscines_parcelle(db, idu)
        f = parcel_fiche(idu, db=db)
    assert p["confirmees"] == 0 and p["a_confirmer"] >= 1, p
    import json
    blob = json.dumps(f, ensure_ascii=False, default=str)
    assert re.search(r"[Pp]iscine[^\"]{0,40}à confirmer", blob), \
        f"fiche {idu} : la piscine « à confirmer » de l'outil n'apparaît pas sur la fiche"


# ───────────── 11 — Étude de zone : mêmes millésimes PM que Communes ─────────────
@pytest.mark.db
@pytest.mark.reel
def test_11_zone_millesimes_pm_comme_communes():
    import json
    from labuse import zone
    from labuse.proprietaire_historique import millesimes_disponibles
    with _ro() as db:
        g = db.execute(text("SELECT ST_AsGeoJSON(ST_Transform(ST_Buffer(ST_Centroid(geom_2975), 1000), 4326)) "
                            "FROM parcels WHERE idu='97411000BH0104'")).scalar()
        a = zone.acquisitions_pm_zone(db, json.loads(g))
        mills = millesimes_disponibles(db)
    assert (a["millesime_precedent"], a["millesime_courant"]) == (mills[-2], mills[-1])


# ───────────── 12 — Estimer PDF : deux prix, méthode nommée ─────────────
def test_12_estimer_pdf_nomme_la_difference_de_methode():
    src = Path("src/labuse/exports/blocs/annonce.py").read_text(encoding="utf-8")
    assert "comparables" in src and "médiane de secteur" in src.lower() or "mediane de secteur" in src.lower(), \
        "le PDF Estimer doit nommer la différence : comparables ressemblants contre médiane de secteur"


# ───────────── 13 — Blocs : plancher = somme de potentiel_batir des membres ─────────────
@pytest.mark.db
@pytest.mark.reel
def test_13_bloc_cbo_saint_paul_somme_servie():
    from labuse import blocs
    from labuse.faisabilite.potentiel_batir import potentiel_batir_batch
    with _ro() as db:
        b = db.execute(text("SELECT id, sdp_residuelle_m2 FROM parcel_blocs WHERE denomination = 'CBO TERRITORIA' "
                            "AND 'Saint-Paul' = ANY(communes) ORDER BY n_parcelles DESC LIMIT 1")).one()
        idus = [r[0] for r in db.execute(text("SELECT idu FROM parcel_bloc_membres WHERE bloc_id=:b"), {"b": b.id})]
        pots = potentiel_batir_batch(db, idus)
        servi = blocs.sdp_servie_membres(pots)
    attendu = sum((0 if p.get("rien_a_batir") else (p.get("sdp_restante_m2") or 0)) for p in pots.values())
    assert servi["sdp_m2"] == attendu and round(b.sdp_residuelle_m2) == round(attendu), \
        (b.sdp_residuelle_m2, servi, attendu)


# ───────────── structurels : lecteurs hors producteur ─────────────
#: modules SERVIS qui ne doivent plus lire les grandeurs brutes (hors producteur / scoring / construction)
_SERVIS = ["src/labuse/api/modules.py", "src/labuse/blocs.py"]


@pytest.mark.parametrize("motif, exemptes", [
    (r"p_model_bati", {}),
    (r"p_model_ext_dataset[^\n]*sdp_residuelle|d\.sdp_residuelle_m2", {}),
    (r"piscines \w+ WHERE[^\n]*statut|\.statut\s*=\s*'servie'", {}),
])
def test_structurel_lecteurs(motif, exemptes):
    fautifs = []
    for f in _SERVIS:
        for i, l in enumerate(Path(f).read_text(encoding="utf-8").splitlines()):
            if l.lstrip().startswith("#"):
                continue
            if re.search(motif, l) and f"{f}:{i + 1}" not in exemptes:
                fautifs.append(f"{f}:{i + 1}: {l.strip()[:90]}")
    assert not fautifs, fautifs
