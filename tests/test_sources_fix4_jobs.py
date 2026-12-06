"""SOURCES-FIX-4 (décision Vic PAUSE-1 §3.6) — CatNat, ABF, RNB, RNIC : flux prod hebdomadaires ; BAN reste
sur le Mac, mensuel, cadence déclarée 35 j (assumée)."""
from __future__ import annotations

from labuse import jobs, jobs_impl
from labuse.ingestion.seed_sources import MODE_ET_CADENCE

FLUX = {
    "ingest-catnat": "CatNat (arrêtés GASPAR / Géorisques)",
    "ingest-abf": "ABF / Monuments historiques",
    "ingest-rnb": "RNB — Référentiel National des Bâtiments",
    "ingest-rnic": "RNIC — registre national des copropriétés (Anah)",
}


def test_jobs_flux_hebdo_au_registre():
    for nom, source in FLUX.items():
        j = jobs.JOBS[nom]
        assert j.cadence.startswith("hebdo") and j.cron_utc.endswith("* * 0"), nom
        assert j.planifie and j.gel is None, nom
        assert MODE_ET_CADENCE[source] == ("cron_hebdo", 7, "declaree"), source
    assert MODE_ET_CADENCE["Base Adresse Nationale"] == ("job_sur_clic", 35, "declaree")
    assert "ingest-ban" not in jobs.JOBS          # BAN : source de fond du Mac, pas de job prod


class _Db:
    def commit(self):
        pass


class _Ctx:
    def __init__(self):
        self.db, self.dry_run, self.comptes = _Db(), False, {}

    def compte(self, **kw):
        self.comptes.update(kw)


def test_rnic_ne_retelecharge_pas_un_fichier_inchange(monkeypatch):
    from labuse.ingestion import fraicheur
    appels = []
    monkeypatch.setattr(jobs_impl, "_rnic_version_publiee", lambda: "Wed, 01 Oct 2026 08:00:00 GMT")
    monkeypatch.setattr(fraicheur, "_etat_get", lambda db, cle: "Wed, 01 Oct 2026 08:00:00 GMT")
    monkeypatch.setattr(jobs_impl, "_ingest_via_cli", lambda ctx, *a: appels.append(a))
    import httpx
    monkeypatch.setattr(httpx, "stream", lambda *a, **k: appels.append(("stream",)))
    ctx = _Ctx()
    jobs_impl.ingest_rnic(ctx)
    assert appels == [] and ctx.comptes.get("rien_de_neuf") is True


def test_rnic_ingere_une_nouvelle_version(monkeypatch, tmp_path):
    from contextlib import contextmanager

    from labuse.ingestion import fraicheur
    appels, poses = [], {}
    monkeypatch.setattr(jobs_impl, "_rnic_version_publiee", lambda: "v2")
    monkeypatch.setattr(fraicheur, "_etat_get", lambda db, cle: "v1")
    monkeypatch.setattr(fraicheur, "_etat_set", lambda db, cle, v: poses.update({cle: v}))
    monkeypatch.setattr(jobs_impl, "_ingest_via_cli", lambda ctx, *a: appels.append(a[0]))

    class _R:
        def raise_for_status(self):
            pass

        def iter_bytes(self, n):
            yield b"id;nom\n"

    @contextmanager
    def _stream(*a, **k):
        yield _R()

    import httpx
    monkeypatch.setattr(httpx, "stream", _stream)
    jobs_impl.ingest_rnic(_Ctx())
    assert appels == ["ingest-rnic", "rnic-complements"]
    assert poses == {jobs_impl._CLE_RNIC_VERSION: "v2"}
