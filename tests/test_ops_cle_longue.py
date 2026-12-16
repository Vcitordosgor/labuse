"""FUSION-1215 — un incident au nom de plus de 96 caractères ne casse plus la vigie.

Avant : le rappel quotidien d'un incident à clé longue fabriquait une clé de dédup > varchar(96) ;
l'erreur de la cloche était attrapée mais la transaction restait avortée, et l'instruction suivante
tombait (InFailedSqlTransaction). Désormais : clé bornée (troncature + court hachage) et cloche isolée
dans un point de reprise.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import text

NOM_LONG = "injection-refusee:" + "registre national des copropriétés (Anah) — source de test très longue " * 2


def test_cle_bornee_unique_et_stable():
    from labuse.ops_alertes import CLE_MAX, _cle_bornee
    assert len(NOM_LONG) > CLE_MAX
    b = _cle_bornee(NOM_LONG)
    assert len(b) <= CLE_MAX
    assert b == _cle_bornee(NOM_LONG)                       # stable
    assert b != _cle_bornee(NOM_LONG + "x")                 # deux clés longues restent distinctes
    assert _cle_bornee("job-retard:backup-postgres") == "job-retard:backup-postgres"   # courte : inchangée


def test_incident_nom_long_ouvert_rappele_resolu_sans_casser_la_transaction(db_session):
    from labuse import ops_alertes
    cle = "fusion1215-test:" + NOM_LONG
    assert len(cle) > 96 and len(f"ops:{cle}:2026-12-16") > 96
    ops_alertes.resoudre(db_session, cle)                    # base de test persistante : ardoise propre

    assert ops_alertes.signaler(db_session, cle, "Source refusée", "détail") == "ouvert"
    # on vieillit le dernier envoi d'un jour pour déclencher le rappel quotidien (dédup datée)
    db_session.execute(text(
        "UPDATE ops_incidents SET dernier_envoi_at = :t WHERE cle = :c AND resolu_at IS NULL"),
        {"t": datetime.now(timezone.utc) - timedelta(days=1), "c": ops_alertes._cle_bornee(cle)})
    assert ops_alertes.signaler(db_session, cle, "Source refusée", "détail") == "rappel"

    # la transaction est toujours utilisable après la cloche
    assert db_session.execute(text("SELECT 1")).scalar() == 1
    assert ops_alertes._cle_bornee(cle) in {i["cle"] for i in ops_alertes.incidents_ouverts(db_session)}
    assert ops_alertes.resoudre(db_session, cle) is True


def test_cloche_en_echec_n_avorte_pas_la_transaction(db_session, monkeypatch):
    from labuse import ops_alertes
    from labuse.api import events

    def casse(db, **kw):
        db.execute(text("SELECT 1/0"))                      # erreur SQL réelle dans la cloche

    monkeypatch.setattr(events, "creer_notification", casse)
    assert ops_alertes._sink(db_session, "sujet", "corps", dedup="fusion1215:cloche-cassee") == "ok"
    assert db_session.execute(text("SELECT 1")).scalar() == 1
