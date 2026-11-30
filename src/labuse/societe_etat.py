"""CORRECTION-5 — ÉTAT d'une société propriétaire : POINT UNIQUE (fiche, Successions, Courrier, Blocs,
Scan patrimoine, Copilote, exports).

Source : `owner_enrichment.payload` (API Recherche d'entreprises, DINUM/INSEE), dernière ligne par SIREN :
  · `etat_administratif` de l'unité légale : A (active) / C (cessée = radiée) ;
  · `date_fermeture` (date de cessation) ;
  · `siege.etat_administratif` A / F (siège fermé), `siege.date_fermeture`, `siege.adresse`.
SIRENE local (`sirene_etablissements`) n'ingère que des établissements ACTIFS : il ne peut pas dire « cessée ».

Jamais « active » par défaut : sans relevé, l'état est `inconnu`.
"""
from __future__ import annotations

from datetime import date

from sqlalchemy import text
from sqlalchemy.orm import Session

ETATS = ("active", "cessee", "inconnu")
INCONNU = {"etat": "inconnu", "date_fermeture": None, "siege_ferme": False, "siege_date_fermeture": None,
           "siege_adresse": None, "releve_le": None, "date_maj_insee": None}

_SQL = """SELECT DISTINCT ON (siren) siren, payload, fetched_at FROM owner_enrichment
          WHERE siren = ANY(:s) ORDER BY siren, fetched_at DESC"""


def etat_depuis_payload(payload, fetched_at=None) -> dict:
    """L'état d'UNE société depuis un payload Recherche d'entreprises (fonction pure)."""
    if not isinstance(payload, dict):
        return dict(INCONNU)
    ea = (payload.get("etat_administratif") or "").strip().upper()
    siege = payload.get("siege") or {}
    sa = (siege.get("etat_administratif") or "").strip().upper()
    adr = (siege.get("adresse") or "").strip() or None
    return {
        "etat": "cessee" if ea == "C" else ("active" if ea == "A" else "inconnu"),
        "date_fermeture": payload.get("date_fermeture") or None,
        "siege_ferme": sa == "F",
        "siege_date_fermeture": siege.get("date_fermeture") or None,
        "siege_adresse": adr,
        "releve_le": fetched_at.date().isoformat() if hasattr(fetched_at, "date") else (
            str(fetched_at)[:10] if fetched_at else None),
        "date_maj_insee": payload.get("date_mise_a_jour") or None,
    }


def etat_societe_batch(db: Session, sirens) -> dict[str, dict]:
    """{siren → état} en une requête ; SIREN absent du cache → `inconnu`."""
    sirens = sorted({str(s) for s in sirens if s})
    out = {s: dict(INCONNU) for s in sirens}
    if not sirens:
        return out
    try:
        with db.begin_nested():
            rows = db.execute(text(_SQL), {"s": sirens}).mappings().all()
    except Exception:  # noqa: BLE001 — cache optionnel (base neuve) : état inconnu, jamais bloquant
        return out
    for r in rows:
        out[r["siren"]] = etat_depuis_payload(r["payload"], r["fetched_at"])
    return out


def etat_societe(db: Session, siren: str | None) -> dict:
    if not siren:
        return dict(INCONNU)
    return etat_societe_batch(db, [siren])[str(siren)]


def _jj(d: str | None) -> str | None:
    try:
        return date.fromisoformat(str(d)[:10]).strftime("%d/%m/%Y")
    except (TypeError, ValueError):
        return None


def libelle(etat: dict | None) -> str | None:
    """« société radiée le 02/10/2024 » / « siège fermé le 14/04/2026 » / None (active ou inconnu)."""
    if not etat:
        return None
    if etat["etat"] == "cessee":
        d = _jj(etat.get("date_fermeture"))
        return f"société radiée le {d}" if d else "société radiée"
    if etat.get("siege_ferme"):
        d = _jj(etat.get("siege_date_fermeture"))
        return f"siège fermé le {d}" if d else "siège fermé"
    return None


def resume(etat: dict | None) -> dict | None:
    """Forme courte servie aux listes (Successions, Blocs, Scan) : None si rien à signaler."""
    lib = libelle(etat)
    if not lib:
        return None
    return {"etat": etat["etat"], "siege_ferme": etat["siege_ferme"], "libelle": lib,
            "date_fermeture": etat.get("date_fermeture"), "releve_le": etat.get("releve_le")}
