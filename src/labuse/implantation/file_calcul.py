"""File FIFO de l'Étude. Les workers partagent les tickets et les places dans PostgreSQL."""
from __future__ import annotations

import json
from contextlib import contextmanager
from dataclasses import dataclass

from sqlalchemy import Connection, text

from ..config import get_settings
from ..db import engine, session_scope
from . import revisions

# Clés advisory à deux entiers dans la base applicative. La place zéro sérialise
# les brèves décisions d'admission. Les places 1..n couvrent les calculs et les rendus.
_ESPACE = 0x45545544
_DDL = """
CREATE TABLE IF NOT EXISTS etude_file_calcul (
    ticket bigserial PRIMARY KEY,
    version text NOT NULL,
    study_id text NOT NULL,
    demande jsonb NOT NULL,
    delai double precision NOT NULL,
    etat text NOT NULL CHECK (etat IN ('en_attente','en_cours','echec')),
    place integer,
    erreur jsonb,
    UNIQUE (version, study_id)
)"""
# Les deux clés d'un advisory lock sont exposées comme classid et objid.
_VERROUS = """
    SELECT objid::bigint AS place, pid FROM pg_locks
    WHERE locktype='advisory' AND granted AND classid=:espace AND objsubid=2
      AND database=(SELECT oid FROM pg_database WHERE datname=current_database())
"""


def _admission(db):
    db.execute(text("SELECT pg_advisory_xact_lock(:espace, 0)"), {"espace": _ESPACE})


def preparer(db):
    if db.scalar(text("SELECT to_regclass('etude_file_calcul')")) is None:
        _admission(db)
        db.execute(text(_DDL))
        db.execute(text("""CREATE INDEX IF NOT EXISTS etude_file_calcul_attente
            ON etude_file_calcul (version, ticket) WHERE etat='en_attente'"""))
        db.execute(text(revisions.DDL))


def _etat(db, sid):
    row = db.execute(text("""
        SELECT etat, erreur, CASE WHEN etat='en_attente' THEN
            (SELECT count(*) FROM etude_file_calcul f WHERE f.version=q.version
             AND f.etat='en_attente' AND f.ticket<=q.ticket) END AS position
        FROM etude_file_calcul q WHERE version=:v AND study_id=:sid
    """), {"v": revisions.MOTEUR_VERSION, "sid": sid}).mappings().first()
    if row is None:
        return None
    if row["etat"] == "echec":
        return {"etat": "echec", **row["erreur"]}
    if row["etat"] == "en_attente":
        return {"etat": "en_attente", "position": row["position"]}
    return {"etat": "en_cours"}


def inscrire(data, sid, delai, *, recalculer=False):
    with session_scope() as db:
        _admission(db)
        preparer(db)
        etat = _etat(db, sid)
        if etat and etat["etat"] != "echec":
            return etat
        if not recalculer and etat is None and revisions.disponible(db, sid):
            return {"etat": "pret"}
        db.execute(text("""
            INSERT INTO etude_file_calcul (version, study_id, demande, delai, etat)
            VALUES (:v,:sid,CAST(:d AS jsonb),:delai,'en_attente')
            ON CONFLICT (version, study_id) DO UPDATE SET ticket=EXCLUDED.ticket,
                demande=EXCLUDED.demande, delai=EXCLUDED.delai, etat='en_attente', place=NULL, erreur=NULL
        """), {"v": revisions.MOTEUR_VERSION, "sid": sid, "d": json.dumps(data), "delai": delai})
        return _etat(db, sid)


def lire(sid):
    with session_scope() as db:
        preparer(db)
        etat = _etat(db, sid)
        if etat is not None:
            return etat
        payload = revisions.charger(db, sid)
        return {"etat": "pret", "payload": payload} if payload is not None else {"etat": "inconnu"}


@dataclass
class Reservation:
    connexion: Connection
    place: int
    pid: int
    ticket: int | None
    demande: dict | None
    delai: float | None


def reserver(*, rendu=False):
    """Réserver AVANT le spawn. Un processus en file n'occupe ni RAM moteur ni connexion durable."""
    conn = engine().connect()
    try:
        _admission(conn)
        preparer(conn)
        # Reprise après disparition d'un worker ET de son enfant. Un enfant encore
        # vivant conserve le verrou, même si son superviseur a déjà disparu.
        conn.execute(text(f"""
            UPDATE etude_file_calcul SET etat='en_attente', place=NULL
            WHERE etat='en_cours' AND place NOT IN (SELECT place FROM ({_VERROUS}) l)
        """), {"espace": _ESPACE})
        job = conn.execute(text("""SELECT ticket, demande, delai FROM etude_file_calcul
            WHERE version=:v AND etat='en_attente' ORDER BY ticket LIMIT 1"""),
            {"v": revisions.MOTEUR_VERSION}).first()
        # Un rendu direct laisse passer les calculs déjà en file.
        if (rendu and job is not None) or (not rendu and job is None):
            conn.commit()  # Publier aussi la reprise des tickets orphelins.
            return None
        limite = get_settings().etude_processus_max
        places = set(conn.scalars(text(f"SELECT place FROM ({_VERROUS}) l WHERE place>0"),
                                 {"espace": _ESPACE}))
        if len(places) >= limite:
            conn.commit()
            return None
        place = next(i for i in range(1, limite + 1) if i not in places)
        # Détacher de la pool : fermer cette connexion libérera ses verrous de
        # session, y compris si le spawn, la transaction ou le superviseur échoue.
        conn.detach()
        pid = conn.execute(text("SELECT pg_backend_pid(), pg_advisory_lock_shared(:e,:p)"),
                           {"e": _ESPACE, "p": place}).first()[0]
        if job:
            conn.execute(text("UPDATE etude_file_calcul SET etat='en_cours', place=:p WHERE ticket=:t"),
                         {"p": place, "t": job.ticket})
        conn.commit()
        reservation = Reservation(conn, place, pid, job.ticket if job else None, job.demande if job else None,
                                  job.delai if job else None)
        conn = None
        return reservation
    finally:
        if conn is not None:
            conn.close()


@contextmanager
def dans_place(place, pid):
    """L'enfant rejoint la réservation avant le premier travail lourd."""
    with engine().connect() as conn:
        conn.detach()
        _admission(conn)
        present = conn.scalar(text(f"SELECT EXISTS(SELECT 1 FROM ({_VERROUS}) l WHERE place=:p AND pid=:pid)"),
                              {"espace": _ESPACE, "p": place, "pid": pid})
        if not present:
            raise RuntimeError("Réservation de calcul expirée.")
        conn.execute(text("SELECT pg_advisory_lock_shared(:e,:p)"), {"e": _ESPACE, "p": place})
        conn.commit()
        yield


def publier(db, ticket, sid):
    # Même commit que les deux clés de révision : aucune fenêtre de double calcul.
    resultat = db.execute(text("DELETE FROM etude_file_calcul WHERE ticket=:t AND study_id=:sid"),
                          {"t": ticket, "sid": sid})
    if resultat.rowcount != 1:
        raise RuntimeError("Révision de calcul indisponible pour cette demande.")


def echouer(ticket, erreur):
    with session_scope() as db:
        db.execute(text("""UPDATE etude_file_calcul SET etat='echec', place=NULL, demande='{}', erreur=CAST(:e AS jsonb)
            WHERE ticket=:t"""), {"t": ticket, "e": json.dumps(erreur)})
