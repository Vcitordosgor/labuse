"""Deux clés dans la même table. Le study_id suit le dernier calcul d’une
configuration. La clé de contenu ne peut jamais être remplacée. Les archives
antérieures à ce dispositif ne garantissent pas la révision d’origine.
"""
from __future__ import annotations

import hashlib
import json
import logging
from typing import Optional

from sqlalchemy import text

_log = logging.getLogger("labuse")

# Version du MOTEUR stockée avec la révision (trace : quelle logique a produit ces chiffres).
MOTEUR_VERSION = "etude-astra-relief-partage-32"

_DDL = """
CREATE TABLE IF NOT EXISTS etude_revisions (
    study_id       text PRIMARY KEY,
    payload        jsonb NOT NULL,
    moteur_version text NOT NULL DEFAULT 'etude-fiable-1',
    cree_le        timestamptz NOT NULL DEFAULT now()
)
"""


def _ensure_table(session) -> bool:
    try:
        session.execute(text(_DDL))
        return True
    except Exception:  # noqa: BLE001 — la persistance ne doit jamais casser l'étude
        _log.exception("étude : création table etude_revisions impossible")
        return False


def cle_revision(payload: dict) -> str:
    contenu = {k: v for k, v in payload.items() if k != "revision_id"}
    brut = json.dumps([MOTEUR_VERSION, contenu], sort_keys=True, default=str, ensure_ascii=False)
    return "ER-" + hashlib.sha256(brut.encode()).hexdigest()[:32]


def _cle_stockage(sid: str) -> str:
    """Isoler le cache mutable des moteurs qui partagent la base. Les archives restent lisibles."""
    return sid if sid.startswith("ER-") else f"{MOTEUR_VERSION}:{sid}"


def enregistrer(session, payload: dict) -> Optional[str]:
    """Enregistre (ou met à jour) la révision correspondant au `study_id` du payload. Renvoie le study_id
    enregistré, ou None si impossible (best-effort). Le payload stocké est EXACTEMENT celui servi à l'écran."""
    if not isinstance(payload, dict):
        return None
    study_id = payload.get("study_id")
    if not study_id:
        return None
    if not _ensure_table(session):
        return None
    try:
        from .decision import decision, perimetre, surfaces_plan
        if payload.get("terrain"):
            payload["perimetre"] = perimetre(payload["terrain"])
        for variante in payload.get("variantes") or []:
            if not variante.get("absente"):
                variante["decision"] = decision(payload, variante)
                variante["surfaces_plan"] = surfaces_plan(payload, variante)
        rid = cle_revision(payload)
        brut = json.dumps({**payload, "revision_id": rid}, ensure_ascii=False, default=str)
        session.execute(text(
            "INSERT INTO etude_revisions (study_id, payload, moteur_version, cree_le) "
            "VALUES (:sid, CAST(:p AS jsonb), :mv, now()) ON CONFLICT (study_id) DO NOTHING"),
            {"sid": rid, "p": brut, "mv": MOTEUR_VERSION})
        session.execute(text(
            "INSERT INTO etude_revisions (study_id, payload, moteur_version, cree_le) "
            "VALUES (:sid, CAST(:p AS jsonb), :mv, now()) "
            "ON CONFLICT (study_id) DO UPDATE SET payload = EXCLUDED.payload, "
            "moteur_version = EXCLUDED.moteur_version, cree_le = now()"),
            {"sid": _cle_stockage(study_id), "p": brut, "mv": MOTEUR_VERSION})
        payload["revision_id"] = rid
        return study_id
    except Exception:  # noqa: BLE001
        _log.exception("étude : enregistrement révision %s impossible", study_id)
        return None


def charger(session, study_id: str) -> Optional[dict]:
    """Relit la révision par study_id (EF-…). None si absente ou base sans la table. Le payload rendu est
    identique à celui servi à l'écran lors de l'analyse → le PDF/l'affichage ne rappellent PAS le moteur."""
    if not study_id:
        return None
    try:
        with session.begin_nested():
            row = session.execute(text(
                "SELECT payload FROM etude_revisions WHERE study_id = :sid AND (moteur_version = :version OR :archive)"),
                {"sid": _cle_stockage(study_id), "version": MOTEUR_VERSION, "archive": study_id.startswith("ER-")}).first()
    except Exception:  # noqa: BLE001 — table absente / base nue : chemin historique (recalcul)
        return None
    if not row or row[0] is None:
        return None
    payload = row[0]
    # psycopg rend le jsonb en dict ; par sécurité, tolère une chaîne.
    if isinstance(payload, str):
        try:
            payload = json.loads(payload)
        except Exception:  # noqa: BLE001
            return None
    return payload if isinstance(payload, dict) else None
