"""CORRECTION-3 LOT 1 — POINT UNIQUE des piscines servies (fiche, outil Piscines, fiche soleil).

Source : table `piscines` (FLAIR ∪ CoSIA dédoublonnées, statut posé par la précision mesurée) :
  · `servie`       = « confirmée » (précision mesurée ≥ 85 %) ;
  · `a_confirmer`  = « à confirmer » (précision 30-60 %) ;
  · `ecartee`      = jamais servie.
Les parcelles signalées « pas une piscine » (`piscine_corrections`) sont toujours exclues.

Avant : la fiche ne lisait que `servie` (une piscine « à confirmer » de l'outil n'existait pas sur la
fiche : 97412000BL1161, 97415000CK0667) et l'outil additionnait les deux statuts sous un seul compteur
(« 24 190 piscines »). Ici, les deux nombres restent DISTINCTS partout.
"""
from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.orm import Session

CONFIRMEE = "servie"
A_CONFIRMER = "a_confirmer"
LIBELLES = {CONFIRMEE: "confirmée", A_CONFIRMER: "à confirmer"}


def disponible(db: Session) -> bool:
    return bool(db.execute(text("SELECT to_regclass('piscines') IS NOT NULL")).scalar())


def _corr(alias: str = "pi") -> str:
    """Exclusion « pas une piscine » (table absente sur une base neuve → aucune exclusion)."""
    return (f" AND NOT EXISTS (SELECT 1 FROM piscine_corrections pc WHERE pc.idu = {alias}.idu)")


def _corr_ok(db: Session) -> bool:
    return bool(db.execute(text("SELECT to_regclass('piscine_corrections') IS NOT NULL")).scalar())


def piscines_parcelle(db: Session, idu: str) -> dict:
    """{"confirmees": n, "a_confirmer": n, "surface_m2": plus grande surface confirmée (ou à confirmer
    s'il n'y a pas de confirmée), "statut": "confirmée"|"à confirmer"|None}."""
    vide = {"confirmees": 0, "a_confirmer": 0, "surface_m2": None, "statut": None}
    if not disponible(db):
        return vide
    corr = _corr() if _corr_ok(db) else ""
    r = db.execute(text(
        f"""SELECT count(*) FILTER (WHERE pi.statut = :c) AS confirmees,
                   count(*) FILTER (WHERE pi.statut = :a) AS a_confirmer,
                   max(pi.surface_m2) FILTER (WHERE pi.statut = :c) AS s_c,
                   max(pi.surface_m2) FILTER (WHERE pi.statut = :a) AS s_a
            FROM piscines pi WHERE pi.idu = :idu{corr}"""),
        {"idu": idu, "c": CONFIRMEE, "a": A_CONFIRMER}).mappings().first()
    if not r:
        return vide
    c, a = int(r["confirmees"] or 0), int(r["a_confirmer"] or 0)
    surf = r["s_c"] if c else r["s_a"]
    return {"confirmees": c, "a_confirmer": a,
            "surface_m2": round(float(surf)) if surf is not None else None,
            "statut": LIBELLES[CONFIRMEE] if c else (LIBELLES[A_CONFIRMER] if a else None)}


def compte(db: Session, commune: str | None = None, statut: str = CONFIRMEE) -> int:
    """Nombre de piscines d'un statut (`servie` | `a_confirmer`), île ou commune, corrections exclues."""
    if statut not in (CONFIRMEE, A_CONFIRMER) or not disponible(db):
        return 0
    corr = _corr() if _corr_ok(db) else ""
    return int(db.execute(text(
        f"""SELECT count(*) FROM piscines pi
            LEFT JOIN parcels p ON p.idu = pi.idu
            WHERE pi.statut = :s AND pi.idu IS NOT NULL
              AND (CAST(:c AS text) IS NULL OR p.commune = :c){corr}"""),
        {"s": statut, "c": commune}).scalar() or 0)


def comptes(db: Session, commune: str | None = None) -> dict:
    """Les DEUX nombres, jamais additionnés en un seul : {"confirmees", "a_confirmer"}."""
    return {"confirmees": compte(db, commune, CONFIRMEE), "a_confirmer": compte(db, commune, A_CONFIRMER)}


def sql_statuts(statut: str) -> str:
    """Fragment `IN (...)` de la sélection de statut des listes/carte : `servie` (défaut) ·
    `a_confirmer` · `tous` (les deux, chacun porté par sa ligne avec son statut)."""
    if statut == "tous":
        return f"('{CONFIRMEE}','{A_CONFIRMER}')"
    return f"('{A_CONFIRMER}')" if statut == A_CONFIRMER else f"('{CONFIRMEE}')"
