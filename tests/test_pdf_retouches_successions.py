"""PDF-RETOUCHES-1 (n° 30, chauffe mémoire) — sans base : la chauffe ne calcule que si la clé de
fraîcheur du classement île a changé ; le parallélisme ne s'enclenche qu'au-delà du seuil et rend
l'union exacte des paquets (repli série si un paquet échoue)."""
from contextlib import nullcontext

from labuse.api import modules


class _Db:
    def begin_nested(self):
        return nullcontext()


def test_chauffe_ne_recalcule_que_si_la_cle_change(monkeypatch):
    modules._SUCCESSIONS_CLASSEMENT_MEMO.clear()
    cle = {"v": "jour1"}
    appels = []
    monkeypatch.setattr(modules, "_cle_successions", lambda db, c, s, l, o: cle["v"])

    def _route(**kw):
        appels.append(kw)
        modules._SUCCESSIONS_CLASSEMENT_MEMO.get_or_compute(cle["v"], lambda: {"x": 1})
    monkeypatch.setattr(modules, "successions_liste", _route)
    assert modules.rechauffer_successions(_Db()) is True
    assert modules.rechauffer_successions(_Db()) is False          # clé inchangée → rien
    cle["v"] = "jour2"                                               # minuit / nouveau Score V
    assert modules.rechauffer_successions(_Db()) is True
    assert len(appels) == 2 and appels[0]["limit"] == 200 and appels[0]["commune"] is None
    modules._SUCCESSIONS_CLASSEMENT_MEMO.clear()


def test_paquets_union_exacte_et_repli(monkeypatch):
    from labuse.faisabilite import potentiel_batir as pb
    import labuse.db as ldb
    monkeypatch.setattr(modules, "_SUCCESSIONS_SEUIL_PARALLELE", 4)
    monkeypatch.setattr(ldb, "session_scope", lambda: nullcontext("s2"))
    vus = []

    def _batch(db, idus):
        vus.append((db, list(idus)))
        if db == "s2" and "i3" in idus:
            raise RuntimeError("paquet en panne")
        return {i: {"sdp": i} for i in idus}
    monkeypatch.setattr(pb, "potentiel_batir_batch", _batch)
    idus = [f"i{k}" for k in range(10)]
    out = modules._potentiel_par_paquets("db0", idus)
    assert out == {i: {"sdp": i} for i in idus}                     # rien ne manque, rien ne change
    assert any(db == "db0" and "i3" in ids for db, ids in vus)      # repli série dans la session courante
    vus.clear()
    assert modules._potentiel_par_paquets("db0", idus[:3]) == {i: {"sdp": i} for i in idus[:3]}
    assert vus == [("db0", idus[:3])]                                # sous le seuil : série
