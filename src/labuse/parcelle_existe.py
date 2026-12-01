"""CORRECTION-4 — « Parcelle introuvable » : UN SEUL verdict d'existence d'une référence cadastrale.

`etat_parcelle(db, idu)` → "existe" | "disparue" | "inconnue" | "mal_formee"
  · mal_formee : la référence n'a pas la forme d'un IDU (14 caractères : INSEE 974xx, préfixe 3,
                 section 2, numéro 4) ;
  · disparue   : présente au cadastre ingéré mais SORTIE de la dernière version
                 (`cadastre_disparue.info_disparue`, convention existante : chaque route la refuse à sa
                 façon, 422 `erreur=parcelle_disparue` pour les documents) ;
  · inconnue   : absente du cadastre ingéré (référence mal tapée, ex. 97411000ZZ9999) ;
  · existe     : tout le reste.

`exiger_parcelle(db, idu)` lève l'erreur HTTP NORMALISÉE (code machine + message unique) :
  404 {"code": "parcelle_inconnue", "message": MESSAGE_INCONNUE}
  422 {"code": "reference_mal_formee", "message": …}
  410 {"code": "parcelle_disparue", …} — seulement si `refuser_disparue=True` (les routes qui gèrent
      déjà la parcelle disparue gardent leur réponse ; la garde globale les laisse passer).

Le front lit `code` (`frontend/src/lib/parcelleIntrouvable.ts`) et affiche le MÊME texte partout.
"""
from __future__ import annotations

import re

from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

MESSAGE_INCONNUE = "Parcelle introuvable au cadastre : vérifiez la référence."
MESSAGE_MAL_FORMEE = ("Référence cadastrale mal formée : 14 caractères attendus "
                      "(ex. 97411000BH0104 = commune, préfixe, section, numéro).")
MESSAGE_DISPARUE = "Parcelle disparue du cadastre (remplacée lors d'une mise à jour cadastrale)."

#: forme d'un IDU de La Réunion : 974 + commune (2) + préfixe (3) + section (2) + numéro (4)
_RX_IDU = re.compile(r"^974\d{2}[0-9A-Z]{3}[0-9A-Z]{2}\d{4}$")


def forme_valide(idu: str | None) -> bool:
    return bool(idu) and bool(_RX_IDU.match(str(idu).strip().upper()))


def etat_parcelle(db: Session, idu: str | None) -> str:
    if not idu or not str(idu).strip():
        return "mal_formee"
    brut = str(idu).strip()
    if not db.execute(text("SELECT to_regclass('parcels') IS NOT NULL")).scalar():
        return "existe" if forme_valide(brut) else "mal_formee"   # sans cadastre : on ne juge que la forme
    # Une parcelle PRÉSENTE au cadastre passe toujours, quel que soit son format (parcelles de test,
    # identifiants historiques) : la forme n'est jugée que pour une référence ABSENTE.
    if db.execute(text("SELECT 1 FROM parcels WHERE idu = :i"), {"i": brut}).first():
        return "existe"
    if not forme_valide(brut):
        return "mal_formee"
    idu = brut.upper()
    from . import cadastre_disparue
    if cadastre_disparue.info_disparue(db, idu):
        return "disparue"
    if db.execute(text("SELECT 1 FROM parcels WHERE idu = :i"), {"i": idu}).first():
        return "existe"
    return "inconnue"


def detail_inconnue(idu: str | None = None) -> dict:
    """Le `detail` normalisé d'un 404 « parcelle introuvable » (code machine + message unique)."""
    return {"code": "parcelle_inconnue", "message": MESSAGE_INCONNUE, "idu": idu}


def erreur(etat: str, idu: str | None = None) -> HTTPException | None:
    """L'HTTPException normalisée d'un état (None pour « existe »)."""
    if etat == "inconnue":
        return HTTPException(404, {"code": "parcelle_inconnue", "message": MESSAGE_INCONNUE, "idu": idu})
    if etat == "mal_formee":
        return HTTPException(422, {"code": "reference_mal_formee", "message": MESSAGE_MAL_FORMEE, "idu": idu})
    if etat == "disparue":
        return HTTPException(410, {"code": "parcelle_disparue", "message": MESSAGE_DISPARUE, "idu": idu})
    return None


def exiger_parcelle(db: Session, idu: str | None, *, refuser_disparue: bool = False) -> str:
    """Lève l'erreur normalisée si la parcelle n'existe pas ; rend l'état sinon."""
    etat = etat_parcelle(db, idu)
    if etat in ("inconnue", "mal_formee") or (etat == "disparue" and refuser_disparue):
        raise erreur(etat, idu)
    return etat
