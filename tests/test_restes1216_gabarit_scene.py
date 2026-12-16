"""RESTES-1216 (a) — la vue 3D du Gabarit est servie à TOUT compte connecté, plus seulement à l'admin.

COCORICO-2 avait ouvert le bouton « Vue 3D » à tous, mais le serveur appelait encore `_exiger_admin`
sur la scène, les coupes, le plan-clé, l'orthophoto et le PDF des coupes : un client recevait 403 et
voyait « Scène indisponible. ». ROUGE avant le correctif (403), VERT après (la route répond).
La recette `/outils/gabarit/sol/stats` reste réservée à l'admin.
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from labuse.api import auth


class _SceneFactice:
    scene_id = "sid-test"
    idu = "974110000A0001"
    adresse = "1 rue du Test"
    coupes: list = []

    def to_dict(self) -> dict:
        return {"scene_id": self.scene_id, "idu": self.idu, "coupes": []}


@pytest.fixture
def client_non_admin(monkeypatch):
    """Auth ACTIVE (simulée) + session CLIENT non-admin (titulaire), comme un client payant en prod."""
    from labuse.api.app import app
    from labuse.gabarit import ortho as ortho_mod
    from labuse.gabarit import scene as scene_mod
    monkeypatch.setattr(auth, "enabled", lambda: True)
    monkeypatch.setattr(
        auth, "session_info",
        lambda cookie: ({"utilisateur_id": 1, "compte_id": 1, "role": "titulaire",
                         "statut_compte": "actif", "acces": "complet"} if cookie else None))
    monkeypatch.setattr(scene_mod, "build_scene", lambda db, idu, use_cache=True: _SceneFactice())
    monkeypatch.setattr(ortho_mod, "ortho_pour_scene", lambda scene: None)   # jamais l'IGN en test
    import labuse.api.app as app_mod   # garde CORRECTION-4 : la parcelle factice « existe » (sans base)
    monkeypatch.setattr(app_mod, "_etat_parcelle_requete", lambda idu: "existe")
    c = TestClient(app, base_url="https://testserver")
    c.cookies.set(auth.COOKIE, "u.session-client-non-admin")
    return c


def test_scene_servie_a_un_client_non_admin(client_non_admin):
    r = client_non_admin.get("/outils/gabarit/scene/974110000A0001")
    assert r.status_code == 200, f"scène refusée à un client non-admin : {r.status_code} {r.text[:200]}"
    assert r.json()["scene_id"] == "sid-test"


@pytest.mark.parametrize("chemin", [
    "/outils/gabarit/scene/974110000A0001/coupe/A.svg?sid=sid-test",
    "/outils/gabarit/scene/974110000A0001/plan.svg?sid=sid-test",
    "/outils/gabarit/scene/974110000A0001/ortho?sid=sid-test",
])
def test_routes_de_la_vue_3d_jamais_403_pour_un_client(client_non_admin, chemin):
    # La scène factice n'a ni coupe ni relief : 404/502 attendus, JAMAIS 403 (garde admin retirée).
    r = client_non_admin.get(chemin)
    assert r.status_code != 403, f"{chemin} encore réservé à l'admin"
    assert r.status_code != 401


def test_recette_sol_stats_reste_admin(client_non_admin):
    assert client_non_admin.get("/outils/gabarit/sol/stats").status_code == 403


def test_code_aucune_garde_admin_sur_les_routes_de_scene():
    import inspect

    from labuse.api import gabarit
    for nom in ("gabarit_scene", "gabarit_coupe_svg", "gabarit_coupes_pdf", "gabarit_ortho",
                "gabarit_plan_cle_svg"):
        assert "_exiger_admin" not in inspect.getsource(getattr(gabarit, nom)), nom
    assert "_exiger_admin" in inspect.getsource(gabarit.gabarit_sol_stats)
