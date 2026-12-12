"""Deux workers HTTP et des enfants spawn. Le moteur témoin attend une autorisation SQL."""
import multiprocessing
import os
import time
import uuid
from concurrent.futures import ProcessPoolExecutor

import pytest
from sqlalchemy import create_engine, text

from labuse import db
from labuse.api import modules
from labuse.implantation import file_calcul, service
from labuse.implantation.service import _study_id

pytestmark = pytest.mark.db


def _connexion(schema):
    return create_engine(os.environ["LABUSE_DATABASE_URL"], connect_args={"options": f"-c search_path={schema}"})


def _brancher(schema, espace):
    db._engine = _connexion(schema)
    db._Session = None
    file_calcul._ESPACE = espace


def _moteur_temoin(session, data):
    sid = _study_id(data)
    with db.session_scope() as s:
        s.execute(text("INSERT INTO passages VALUES (:sid,pg_backend_pid(),false)"), {"sid": sid})
    limite = time.monotonic() + 40
    while time.monotonic() < limite:
        with db.session_scope() as s:
            if s.scalar(text("SELECT bool_and(libere) FROM passages WHERE sid=:sid"), {"sid": sid}):
                return {"study_id": sid, "hors_perimetre": True, "entrees": {"idus": data["idus"]}}
        time.sleep(0.05)
    raise RuntimeError("Le test n'a pas libéré son calcul témoin.")


def _enfant(schema, espace, place, pid, fn, demande):
    _brancher(schema, espace)
    if fn == modules._calculer_ticket:
        service.etudier_payload = _moteur_temoin
        # Le schéma de test ne contient pas les données géographiques du territoire.
        modules._attach_au_ouverture = modules._attach_contraintes_signalees = modules._attach_zone_gabarit = lambda *_: None
    return modules._travail_reserve(place, pid, fn, demande)


def _worker_http(schema, espace, barriere):
    _brancher(schema, espace)
    global _depart
    _depart = barriere
    spawn = modules._dans_processus

    def calcul_controle(fn, args, timeout_s=None):
        place, pid, travail, demande = args
        return spawn(_enfant, (schema, espace, place, pid, travail, demande), timeout_s)

    modules._dans_processus = calcul_controle


def _lancer(idu, simultane=False):
    if simultane:
        _depart.wait(timeout=20)
    return os.getpid(), modules.etude_async(modules.EtudeIn(idus=[idu]))


def _pdf(idu):
    # Signaler au test que le POST PDF a réellement rejoint le ticket.
    inscrire = modules._inscrire_etude

    def suivre(*args, **kwargs):
        suivi = inscrire(*args, **kwargs)
        with db.session_scope() as s:
            s.execute(text("INSERT INTO consommateurs VALUES ('pdf')"))
        return suivi

    modules._inscrire_etude = suivre
    try:
        data = modules.EtudePdfIn(idus=[idu]).model_dump()
        rendu = modules._rendre_etude_pdf(data, [idu], None, "12/12/2026")
        return rendu["pdf"].startswith(b"%PDF-"), rendu["payload"]["revision_id"]
    finally:
        modules._inscrire_etude = inscrire


def _attendre(f):
    fin = time.monotonic() + 30
    while time.monotonic() < fin:
        valeur = f()
        if valeur:
            return valeur
        time.sleep(0.05)
    pytest.fail("Le calcul témoin n'a pas atteint l'état attendu.")


@pytest.fixture
def file_isolee(monkeypatch):
    # Base de test du conftest, schéma privé et espace de verrous propre à cette exécution.
    schema = "test_file_" + uuid.uuid4().hex
    espace = uuid.uuid4().int % (2**31 - 1)
    eng = _connexion(schema)
    with eng.begin() as c:
        c.execute(text(f"CREATE SCHEMA {schema}"))
        c.execute(text("CREATE TABLE passages(sid text, pid int, libere boolean)"))
        c.execute(text("CREATE TABLE consommateurs(parcours text)"))
    monkeypatch.setattr(db, "_engine", eng)
    monkeypatch.setattr(db, "_Session", None)
    monkeypatch.setattr(file_calcul, "_ESPACE", espace)
    monkeypatch.setenv("LABUSE_ETUDE_PROCESSUS_MAX", "2")
    from labuse.config import get_settings
    monkeypatch.setattr(get_settings(), "etude_processus_max", 2)
    try:
        yield schema, espace, eng
    finally:
        with eng.begin() as c:
            c.execute(text(f"DROP SCHEMA {schema} CASCADE"))
        eng.dispose()


def test_deux_workers_un_seul_calcul_et_attente_fifo(file_isolee):
    schema, espace, eng = file_isolee
    ctx = multiprocessing.get_context("spawn")
    idus = [f"97404000AW000{i}" for i in range(1, 5)]

    def passages():
        with eng.connect() as c:
            return c.scalars(text("SELECT sid FROM passages")).all()

    def liberer(sid):
        with eng.begin() as c:
            c.execute(text("UPDATE passages SET libere=true WHERE sid=:sid"), {"sid": sid})

    with ProcessPoolExecutor(2, mp_context=ctx, initializer=_worker_http,
                             initargs=(schema, espace, ctx.Barrier(2))) as pool:
        a, b = [f.result(timeout=30) for f in [pool.submit(_lancer, idus[0], True) for _ in range(2)]]
        assert a[0] != b[0]
        sid = a[1]["study_id"]
        assert sid == b[1]["study_id"]
        deux, trois, quatre = [pool.submit(_lancer, i).result(timeout=15)[1] for i in idus[1:]]
        _attendre(lambda: len(passages()) == 2)
        assert sorted(passages()) == sorted([sid, deux["study_id"]])
        assert (trois["etat"], trois["position"]) == ("en_attente", 1)
        assert (quatre["etat"], quatre["position"]) == ("en_attente", 2)
        assert pool.submit(modules.etude_job, trois["study_id"]).result()["position"] == 1

        liberer(sid)
        _attendre(lambda: trois["study_id"] in passages())
        assert file_calcul.lire(quatre["study_id"]) == {"etat": "en_attente", "position": 1}
        # La demande dupliquée relit exactement la révision écrite par le seul calcul.
        pret = pool.submit(_lancer, idus[0]).result()[1]
        assert pret == {"study_id": sid, "etat": "pret"}
        assert pool.submit(modules.etude_job, sid).result() == file_calcul.lire(sid)
        liberer(trois["study_id"])
        _attendre(lambda: quatre["study_id"] in passages())
        for etude in [deux, quatre]:
            liberer(etude["study_id"])
        for etude in [deux, trois, quatre]:
            _attendre(lambda: file_calcul.lire(etude["study_id"])["etat"] == "pret")
        assert sorted(passages()) == sorted([sid, *(x["study_id"] for x in [deux, trois, quatre])])


def test_reprise_apres_perte_du_worker_et_limite_configurable(file_isolee, monkeypatch):
    from labuse.config import get_settings
    monkeypatch.setattr(get_settings(), "etude_processus_max", 1)
    data = {"idus": ["97404000AW0001"]}
    sid = _study_id(data)
    file_calcul.inscrire(data, sid, 30)
    r = file_calcul.reserver()
    with file_calcul.dans_place(r.place, r.pid):
        r.connexion.close()  # Le parent disparaît tandis que son enfant calcule.
        assert file_calcul.reserver() is None
        assert file_calcul.reserver(rendu=True) is None
    reprise = file_calcul.reserver()
    try:
        assert reprise.ticket == r.ticket
        with pytest.raises(RuntimeError, match="expirée"), file_calcul.dans_place(r.place, r.pid):
            pytest.fail("Un enfant retardataire a utilisé une réservation périmée.")
        file_calcul.echouer(reprise.ticket, {"message": "Calcul interrompu."})
    finally:
        reprise.connexion.close()
    assert file_calcul.lire(sid) == {"etat": "echec", "message": "Calcul interrompu."}
    assert file_calcul.inscrire(data, sid, 30) == {"etat": "en_attente", "position": 1}
    suivant = file_calcul.reserver()
    try:
        assert suivant.ticket > r.ticket
    finally:
        suivant.connexion.close()

def test_parcours_synchrone_ecran_et_pdf_partagent_la_revision(file_isolee):
    schema, espace, eng = file_isolee
    ctx = multiprocessing.get_context("spawn")
    idu = "97404000AW0001"

    def compte(table):
        with eng.connect() as c:
            return c.scalar(text(f"SELECT count(*) FROM {table}"))

    with ProcessPoolExecutor(2, mp_context=ctx, initializer=_worker_http,
                             initargs=(schema, espace, None)) as pool:
        synchrone = pool.submit(modules.etude_implantation, modules.EtudeIn(idus=[idu]))
        _attendre(lambda: compte("passages") == 1)
        _, ecran = pool.submit(_lancer, idu).result(timeout=15)
        assert ecran["etat"] == "en_cours"
        pdf = pool.submit(_pdf, idu)
        _attendre(lambda: compte("consommateurs") == 1)
        assert not pdf.done() and not synchrone.done()
        with eng.begin() as c:
            c.execute(text("UPDATE passages SET libere=true"))
        resultat = synchrone.result(timeout=15)
        assert pdf.result(timeout=30) == (True, resultat["revision_id"])
        assert file_calcul.lire(ecran["study_id"])["payload"] == resultat
        assert compte("passages") == 1
