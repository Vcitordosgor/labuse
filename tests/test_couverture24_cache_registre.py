"""COUVERTURE-24 — le registre ne bloque jamais une requête après son premier calcul (constat 01/12/2026 :
~1 min de calcul à chaque expiration du mémo). Périmé → dernière valeur servie + recalcul en arrière-plan."""
from __future__ import annotations

import time


def test_perime_sert_la_derniere_valeur_et_rafraichit_en_fond(monkeypatch):
    from labuse import couverture as cv
    monkeypatch.setenv("LABUSE_COUVERTURE_CACHE_TESTS", "1")
    lances = []
    monkeypatch.setattr(cv, "rafraichir_en_fond", lambda: lances.append(1))
    cv._memo.clear()
    appels = []
    assert cv._cache(("t",), lambda: appels.append(1) or "v1") == "v1"          # premier calcul : synchrone
    cv._memo[("t",)] = (time.monotonic() - cv._TTL_S - 1, "v1")                 # expire
    assert cv._cache(("t",), lambda: appels.append(1) or "v2") == "v1"          # sert l'ancienne valeur…
    assert lances == [1] and len(appels) == 1                                    # …et lance le recalcul
    cv._tl.force = True
    try:
        assert cv._cache(("t",), lambda: "v3") == "v3"                           # recalcul forcé
    finally:
        cv._tl.force = False
    cv._memo.clear()


def test_le_rechauffage_de_l_api_calcule_le_registre():
    import inspect
    from labuse.api import app
    assert "rafraichir(db)" in inspect.getsource(app._rechauffer_worker)
