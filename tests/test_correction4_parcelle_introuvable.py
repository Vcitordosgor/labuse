"""CORRECTION-4 — LOT 0 : le FILET « parcelle introuvable ».

Une référence absente du cadastre (97411000ZZ9999, 97401000ZZ9999) reçoit PARTOUT la même réponse :
404 `{"code": "parcelle_inconnue", "message": "Parcelle introuvable au cadastre : vérifiez la référence."}` ;
mal formée (9741100) → 422 `reference_mal_formee`. Jamais un « 0 permis », un PDF Gabarit ou une lettre.

Les témoins `reel` interrogent l'app sur la base SERVIE `labuse` en LECTURE SEULE, dans un PROCESSUS À PART
(`scripts/correction4_mesure.py --temoins`, l'app y lit `labuse` ; pytest force `labuse_test`).
`C4_SRC` = code mesuré (défaut : `src` ; le code d'origine extrait par `git archive` pour le filet rouge).
"""
from __future__ import annotations

import inspect
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

FAUX = ["97411000ZZ9999", "97401000ZZ9999"]
ROUTES = ["parcelle-permis", "gabarit.pdf", "courrier/pdf", "courrier/composer", "solaire", "servitudes",
          "taxe/prefill", "estimation3", "fiche"]
MESSAGE = "Parcelle introuvable au cadastre : vérifiez la référence."


@pytest.fixture(scope="module")
def temoins(tmp_path_factory):
    sortie = tmp_path_factory.mktemp("c4") / "temoins.json"
    env = {**os.environ, "PGOPTIONS": "-c default_transaction_read_only=on",
           "LABUSE_DATABASE_URL": "postgresql+psycopg://openclaw@localhost:5432/labuse",
           "LABUSE_SKIP_BOOT_HEAL": "1", "PYTHONPATH": os.environ.get("C4_SRC", "src")}
    subprocess.run([sys.executable, "scripts/correction4_mesure.py", "--temoins", "--sortie", str(sortie)],
                   env=env, check=True, capture_output=True, timeout=3000)
    return json.loads(sortie.read_text())


@pytest.mark.db
@pytest.mark.reel
@pytest.mark.parametrize("route", ROUTES)
@pytest.mark.parametrize("idu", FAUX)
def test_01_05_reference_inconnue_404_code(temoins, route, idu):
    r = temoins[route][idu]
    assert (r["status"], r.get("code")) == (404, "parcelle_inconnue"), (route, idu, r)
    assert r.get("message") == MESSAGE


@pytest.mark.db
@pytest.mark.reel
@pytest.mark.parametrize("route", ROUTES)
def test_reference_mal_formee_422(temoins, route):
    r = temoins[route]["9741100"]
    assert (r["status"], r.get("code")) == (422, "reference_mal_formee"), (route, r)


@pytest.mark.db
@pytest.mark.reel
def test_06_solaire_parcelle_reelle_sans_calcul_sans_jargon(temoins):
    r = temoins["solaire_sans_calcul"]
    assert r["status"] == 200 and "V1 gelée" not in (r.get("message") or "")
    assert "après le calcul du 23/08/2026" in r["message"], r


@pytest.mark.db
@pytest.mark.reel
@pytest.mark.parametrize("route", ROUTES)
def test_07_parcelle_reelle_200(temoins, route):
    assert temoins[route]["97413000DE2314"]["status"] == 200


# ───────────── structurel : toute route à IDU passe par la garde ─────────────
def test_structurel_routes_a_idu_gardees():
    from fastapi.routing import APIRoute
    from labuse.api import app as A
    gardees = {r.path for r, _, _ in A.routes_a_idu()}
    manquantes = []
    for r in A.app.routes:
        if not isinstance(r, APIRoute):
            continue
        a_idu = any(p.name == "idu" for p in list(r.dependant.path_params) + list(r.dependant.query_params))
        if a_idu and r.path not in gardees and r.path not in A.GARDE_IDU_EXEMPTEES:
            manquantes.append(r.path)
    assert not manquantes, manquantes


def test_structurel_routes_idu_dans_le_corps():
    from labuse.api import courrier
    for f in (courrier.courrier_composer, courrier.courrier_pdf):
        assert "exiger_parcelle" in inspect.getsource(f), f.__name__


def test_structurel_plus_de_404_texte_libre():
    fautifs = [f"{p}:{i + 1}" for p in Path("src/labuse").rglob("*.py")
               for i, l in enumerate(p.read_text(encoding="utf-8").splitlines())
               if 'HTTPException(404, "Parcelle inconnue' in l or 'HTTPException(404, "parcelle inconnue' in l]
    assert not fautifs, fautifs


def test_etat_parcelle_forme():
    from labuse.parcelle_existe import forme_valide
    assert forme_valide("97411000ZZ9999") and forme_valide("97413000de2314")
    assert not forme_valide("9741100") and not forme_valide("") and not forme_valide(None)


# ───────────── Courrier : refus anonyme distinct du chemin client ─────────────
# COUVERTURE-24 (01/12/2026) — `test_07` recevait 422 sur `courrier/pdf` : le banc appelait SANS compte, et
# le Courrier refuse à juste titre de signer « au nom de rien » (EXPORTS-FIX-4 E13, 30/11). En production
# l'authentification est obligatoire (fail-closed) : toute requête porte un compte, et tous les comptes ont
# un nom. Le banc mesure donc le chemin CLIENT (compte nommé) ; le refus anonyme est mesuré À PART.
@pytest.mark.db
@pytest.mark.reel
def test_07b_courrier_anonyme_refuse_avec_message_clair(temoins):
    from labuse.courrier_compose import MSG_SANS_NOM
    r = temoins["courrier/pdf_anonyme"]
    assert (r["status"], r.get("message")) == (422, MSG_SANS_NOM), r
    assert r["type"] != "application/pdf"


def test_recherche_par_point_utilise_la_route_statique():
    from fastapi.testclient import TestClient
    from labuse.api.app import app

    # Sans coordonnées, la validation doit demander lon/lat ; « at » n'est jamais un IDU.
    reponse = TestClient(app).get("/parcels/at")
    assert reponse.status_code == 422
    assert {tuple(e["loc"]) for e in reponse.json()["detail"]} == {("query", "lon"), ("query", "lat")}
