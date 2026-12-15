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
from .refonte import VERSION
MOTEUR_VERSION = VERSION or "etude-astra-terrain-73"

DDL = """
CREATE TABLE IF NOT EXISTS etude_revisions (
    study_id       text PRIMARY KEY,
    payload        jsonb NOT NULL,
    moteur_version text NOT NULL DEFAULT 'etude-fiable-1',
    cree_le        timestamptz NOT NULL DEFAULT now()
)
"""


def _ensure_table(session) -> bool:
    try:
        session.execute(text(DDL))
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


def disponible(session, study_id: str) -> bool:
    """Tester la clé de calcul sans transférer ses plans pendant l'admission."""
    if session.scalar(text("SELECT to_regclass('etude_revisions')")) is None:
        return False
    return bool(session.scalar(text("SELECT EXISTS(SELECT 1 FROM etude_revisions "
                                    "WHERE study_id=:sid AND moteur_version=:v)"),
                               {"sid": _cle_stockage(study_id), "v": MOTEUR_VERSION}))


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


def base_prix_surface(session, origine: str, config_origine: str, config_surface: str, surface: str | None = None):
    """Figer une paire de révisions. Une réouverture relit la première paire confirmée."""
    # Seul le pointeur est ajouté. Les deux gros dessins restent dans leurs archives immuables.
    cle = f"prix:{origine}:{config_surface}"
    ancienne = session.execute(text(
        "SELECT moteur_version FROM etude_revisions WHERE study_id = :origine "
        "AND payload->>'study_id' = :config"), {"origine": origine, "config": config_origine}).scalar()
    if ancienne is None:
        raise ValueError("La demande ne correspond pas à la révision du plan affiché.")

    def relire():
        return session.execute(text("SELECT payload->>'surface' FROM etude_revisions WHERE study_id = :cle"),
                               {"cle": cle}).scalar()

    cible = relire()
    if cible is None:
        # Chercher dans la génération du plan ouvert, y compris pour un ancien dossier.
        candidat = session.execute(text(
            "SELECT payload->>'revision_id' FROM etude_revisions WHERE study_id = :id "
            "AND moteur_version = :version AND payload->>'study_id' = :config"),
            {"id": surface or f"{ancienne}:{config_surface}", "version": ancienne, "config": config_surface}).scalar()
        if not candidat:
            if surface or ancienne != MOTEUR_VERSION:
                raise ValueError("Aucun plan en surface de cette version. Relancez l’étude pour établir une nouvelle base de prix.")
            return None
        # Un dessin clos, relisible par sa clé de contenu, est requis avant de fixer le prix.
        archive = charger(session, candidat)
        if archive is None:
            raise ValueError("La révision du plan en surface est introuvable.")
        plan = next((v for v in archive.get("variantes") or [] if v.get("role") == "votre_programme"
                     and not v.get("absente")), None)
        if not plan or (plan.get("stationnement") or {}).get("mode") != "aerien":
            return archive
        decision = plan.get("decision") or {}
        if not decision.get("coherent") or not decision.get("plan") or decision["plan"] != plan.get("resume", {}).get("logements"):
            return archive
        session.execute(text(
            "INSERT INTO etude_revisions (study_id, payload, moteur_version) "
            "VALUES (:cle, CAST(:paire AS jsonb), :version) ON CONFLICT (study_id) DO NOTHING"),
            {"cle": cle, "paire": json.dumps({"surface": candidat}), "version": ancienne})
        cible = relire()
        if cible == candidat:
            return archive
    base = charger(session, cible)
    if base is None or base.get("study_id") != config_surface:
        raise ValueError("La base de prix archivée est indisponible pour cette demande.")
    return base
