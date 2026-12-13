from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from sqlalchemy import text

from labuse import autonomie, circuit_garanties, jobs, jobs_impl, matin, sentinelle, sources_catalog

T = datetime(2026, 12, 13, 7, 30, tzinfo=matin.REUNION)


def test_meme_ensemble(db_session, monkeypatch):
    db = db_session

    for nom, statut in (
        ("DVF / valeurs foncières", "connecte"),
        ("BD ORTHO 20 cm (IGN)", "connecte"),
        ("Cadastre d'époque (Etalab / PCI vecteur DGFiP)", "interne"),
        ("Autre", "alias"),
        ("Géorisques", "connecte"),
    ):
        sid = db.execute(
            text("""INSERT INTO data_sources(name,status) VALUES (:n,:s)
            ON CONFLICT(name) DO UPDATE SET status=excluded.status RETURNING id"""),
            {"n": nom, "s": statut},
        ).scalar()
        methode = "dvf" if nom.startswith("DVF") else "ortho"
        db.execute(
            text("""INSERT INTO source_veille(source_id,methode,actif,cadence_heures,
            echecs_consecutifs,mail_alerte) VALUES (:i,:m,true,24,0,false)
            ON CONFLICT(source_id) DO UPDATE SET methode=excluded.methode"""),
            {"i": sid, "m": methode},
        )
    cible = {r["name"] for r in sources_catalog.sources_comptees(db) if r["comptee"]}
    assert len(cible) == sources_catalog.compter_sources(db)
    assert {
        "DVF / valeurs foncières",
        "BD ORTHO 20 cm (IGN)",
        "Cadastre d'époque (Etalab / PCI vecteur DGFiP)",
    } <= cible
    assert not cible.intersection({"Autre", "Géorisques"})
    assert not {"DVF / valeurs foncières", "BD ORTHO 20 cm (IGN)"}.intersection(
        a["name"] for a in circuit_garanties.sources_sans_amont(db)
    )
    sonde = Mock(return_value=dict(sondees=0, nouvelles=0, illisibles=0, injoignables=0, notifs=0, details=[]))
    monkeypatch.setattr(sentinelle, "passer", sonde)
    monkeypatch.setattr(sentinelle, "passer_rappels", Mock(return_value=dict(notifs=0, rappels=0, retards=0)))
    classement = Mock(wraps=autonomie.sources_par_classe)
    monkeypatch.setattr(autonomie, "sources_par_classe", classement)
    db.execute(text("UPDATE source_veille SET dernier_statut=NULL"))
    for fn in (jobs_impl.sonde_sources, jobs_impl.injection_nuit, jobs_impl.fraicheur_nuit):
        ctx = jobs.JobContext(db=db, dry_run=True)
        fn(ctx)
        assert ctx.compteurs["total"] == len(cible)
    assert set(sonde.call_args.kwargs["source_ids"]) == set(sources_catalog.ids_comptees(db))
    assert {s["name"] for s in classement.call_args.args[0]} == cible
    assert set(db.execute(text("SELECT name FROM fraicheur_controle_nuit")).scalars()) == cible
    assert set(db.execute(text("SELECT preuve->>'nom' FROM matin_recus")).scalars()) == cible
    assert not sentinelle._lignes_a_sonder(db, source_ids=[], forcer=True)


@pytest.mark.parametrize(
    "m,statut,vu,age,ok",
    [
        ("rappel", "ok", "2026", 0, False),
        ("page", "ok", " ", 0, False),
        ("api", "injoignable", "2026", 0, False),
        ("api", "illisible", None, 0, False),
        ("agent", "ok", "2026", 14, True),
        ("agent", "ok", "2026", 15, False),
        ("dvf", "ok", "2026", 1, False),
        ("ortho", "nouvelle_version", "2026", 0, True),
    ],
)
def test_preuve(m, statut, vu, age, ok):
    r = dict(id=1, methode=m, statut=statut, vu=vu, passage=T - timedelta(days=age), actif=True, message=None)
    assert (not matin.raison(r, T, {1: r["passage"]})) == ok


def test_seuils():
    ops = dict(fin=T, taille=1024, copie=T, en_ligne=True, coupures=0, incomplet=False)
    r = dict(nom="Source", verifiee=True, etat="cette nuit", attente=None, ingeree=False)
    assert "✅" in matin.rendre([r], ops, T)[1]
    for changement in (
        dict(fin=T - timedelta(hours=30)),
        dict(copie=T - timedelta(days=8)),
        dict(copie=None),
        dict(en_ligne=None),
        dict(incomplet=True),
    ):
        assert "✅" not in matin.rendre([r], ops | changement, T)[1]
    assert "✅" not in matin.rendre([r | dict(attente="2026")], ops, T)[1]


@pytest.mark.parametrize("accepte", [True, False])
def test_transport_et_ping(monkeypatch, accepte):
    from contextlib import nullcontext

    from labuse import db, mail

    session = Mock()
    session.execute.return_value.scalar.return_value = T.date()
    monkeypatch.setattr(db, "session_scope", lambda: nullcontext(session))
    monkeypatch.setattr(mail, "mail_configured", lambda: True)
    monkeypatch.setattr(
        mail, "send_email", Mock(return_value=SimpleNamespace(sent=accepte, detail="ok" if accepte else "error"))
    )
    monkeypatch.setattr(matin, "relever", Mock(return_value=[]))
    monkeypatch.setattr(matin, "exploitation", Mock(return_value={}))
    monkeypatch.setattr(matin, "rendre", Mock(return_value=("sujet", "corps")))
    from labuse import ops_alertes

    monkeypatch.setattr(ops_alertes, "_destinataire", lambda s: "test@example.invalid")
    for nom in ("_journaliser_et_alerter", "_ping_temoin", "_ecrire_etat", "lire_etat"):
        monkeypatch.setattr(jobs, nom, Mock(return_value=None))
    assert jobs.exec_one("resume-matin") == (0 if accepte else 1)
    mail.send_email.assert_called_once()
    assert jobs._ping_temoin.call_count == int(accepte)
    etat = jobs._journaliser_et_alerter.call_args.args[1]
    assert etat["compteurs"]["accepte"] == accepte


def test_recu_par_version_et_relance(db_session):

    db = db_session
    nom = "DVF / valeurs foncières"
    sid = db.execute(
        text("""INSERT INTO data_sources(name,status)
        VALUES (:nom,'connecte') ON CONFLICT(name) DO UPDATE SET status='connecte' RETURNING id"""),
        {"nom": nom},
    ).scalar()
    db.execute(
        text("""INSERT INTO source_veille(source_id,methode,actif,cadence_heures,
        echecs_consecutifs,mail_alerte,dernier_vu,dernier_statut,dernier_passage_at,injection_lancee_at)
        VALUES (:i,'dvf',true,24,0,false,'S1','nouvelle_version',:t,:t)
        ON CONFLICT(source_id) DO UPDATE SET dernier_vu='S1',dernier_statut='nouvelle_version',
        dernier_passage_at=:t,methode='dvf',actif=true"""),
        {"i": sid, "t": T},
    )
    matin.preparer(db)
    r = matin.relever(db, [sid], T)
    assert r[0]["attente"] == "S1" and not r[0]["ingeree"]
    matin.archiver(db, r)
    db.execute(text("UPDATE source_veille SET dernier_statut='ok' WHERE source_id=:i"), {"i": sid})
    assert matin.relever(db, [sid], T)[0]["attente"] == "S1"
    matin.acquitter(db, sid, "S1")
    db.execute(text("UPDATE matin_ingestions SET fin=:t WHERE source_id=:i"), {"i": sid, "t": T})
    r = matin.relever(db, [sid], T)
    assert r[0]["ingeree"] and not r[0]["attente"]
    matin.archiver(db, r)
    assert (
        db.execute(
            text("SELECT count(*) FROM matin_recus WHERE source_id=:i AND jour=:j"), {"i": sid, "j": T.date()}
        ).scalar()
        == 1
    )


def test_page_vide_et_timeout():
    row = dict(methode="page", url_version="https://example.invalid", selecteur="(2026)")
    assert sentinelle.sonder_ligne(row, None, http=lambda *a, **k: (200, {}, "")).statut == "illisible"
    assert sentinelle.sonder_ligne(row, None, http=Mock(side_effect=TimeoutError)).statut == "injoignable"


def test_second_envoi_bloque(monkeypatch):
    ctx = jobs.JobContext(db=Mock(), dry_run=False)
    ctx.db.execute.return_value.scalar.side_effect = [None, "ok"]
    transport = Mock()
    monkeypatch.setattr(matin, "relever", Mock(return_value=[]))
    monkeypatch.setattr(matin, "exploitation", Mock(return_value={}))
    monkeypatch.setattr(matin, "rendre", Mock(return_value=("titre", "texte")))
    matin.envoyer(ctx, "test@example.invalid", transport, None)
    transport.assert_not_called()
    assert ctx.compteurs["doublon"] and not ctx.compteurs["accepte"]


def test_coupures_et_date_des_donnees():
    db = Mock()
    db.execute.return_value.first.return_value = (T, {"taille_mo": 100})

    def point(i):
        return T - timedelta(minutes=15 * i), dict(
            health_ok=True, readyz_ok=i not in (4, 10, 11, 12), copie_dump="labuse-labuse-20261122-092713.dump"
        )

    db.execute.return_value.all.return_value = [point(i) for i in reversed(range(96))]
    ops = matin.exploitation(db, T)
    assert ops["coupures"] == 1 and ops["en_ligne"] and not ops["incomplet"]
    assert ops["copie"].strftime("%Y%m%d") == "20261122"
    db.execute.return_value.all.return_value = []
    ops = matin.exploitation(db, T)
    assert ops["en_ligne"] is None and ops["incomplet"] and not ops["copie"]
