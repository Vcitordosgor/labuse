"""COCORICO-3 lot 1 — outil « ERP · état des risques » (Géorisques / ERRIAL).

Le client entre une parcelle et repart avec l'état des risques officiel de Géorisques, sans aller
sur le site. Ce routeur ORCHESTRE le connecteur Géorisques EXISTANT (retry/throttle en place) :
 - centre de la parcelle en lon/lat → `GET /api/v1/resultats_rapport_risque?latlon=` ;
 - la liste des risques naturels et technologiques renvoyés, chacun « présent / absent » + son
   statut à l'adresse, LIBELLÉS DE GÉORISQUES TELS QUELS. Aucun risque ajouté, aucun verdict déduit.
 - le PDF officiel (`rapport_pdf`) servi en flux, 3 tentatives ; en cas d'échec, le front retombe
   sur le LIEN « Ouvrir l'ERP sur Géorisques » (jamais d'écran bloqué).
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from sqlalchemy import text
from sqlalchemy.orm import Session

log = logging.getLogger("labuse.erp")
router = APIRouter(prefix="/outils/erp", tags=["erp"])


def get_db():
    from .app import get_db as _g
    yield from _g()


def _centre(db: Session, idu: str) -> tuple[float, float] | None:
    """Centre de la parcelle en lat/lon (EPSG 4326). None si la parcelle est inconnue."""
    row = db.execute(text(
        "SELECT ST_Y(ST_Centroid(geom)) AS lat, ST_X(ST_Centroid(geom)) AS lon "
        "FROM parcels WHERE idu = :i"), {"i": idu}).mappings().first()
    if not row or row["lat"] is None:
        return None
    return float(row["lat"]), float(row["lon"])


def _liste(bloc: dict) -> list[dict]:
    """Chaque risque du bloc Géorisques → {cle, present, libelle, statut_commune, statut_adresse},
    libellés TELS QUELS. L'ordre de Géorisques est conservé."""
    out: list[dict] = []
    for cle, r in (bloc or {}).items():
        if not isinstance(r, dict):
            continue
        out.append({
            "cle": cle,
            "present": bool(r.get("present")),
            "libelle": r.get("libelle") or cle,
            "statut_commune": r.get("libelleStatutCommune"),
            "statut_adresse": r.get("libelleStatutAdresse"),
        })
    return out


def erp_donnees(db: Session, idu: str) -> dict:
    """L'état des risques de la parcelle. `disponible=False` + `url` (page officielle, construite
    sans l'API si besoin) quand Géorisques ne répond pas — le front sait alors renvoyer au site."""
    idu = idu.strip().upper()
    centre = _centre(db, idu)
    if centre is None:
        raise HTTPException(404, f"Parcelle inconnue : {idu}")   # motif gabarit (jamais de 404 texte libre figé)
    lat, lon = centre
    insee = idu[:5]
    base = {"idu": idu, "insee": insee, "lat": lat, "lon": lon}
    from ..connectors.georisques import GeorisquesConnector
    try:
        d = GeorisquesConnector().resultats_rapport_risque(lat, lon)
    except Exception as exc:  # noqa: BLE001 — Géorisques muet : on le DIT, avec le lien officiel.
        log.info("ERP %s — Géorisques indisponible : %s", idu, exc)
        return {**base, "disponible": False,
                "url": _url_officielle(lat, lon, insee),
                "adresse": None, "commune": None, "naturels": [], "technologiques": []}
    com = d.get("commune") or {}
    adr = d.get("adresse") or {}
    return {
        **base,
        "disponible": True,
        "url": d.get("url") or _url_officielle(lat, lon, insee),
        "adresse": adr.get("libelle"),
        "commune": com.get("libelle"),
        "code_postal": com.get("codePostal"),
        "naturels": _liste(d.get("risquesNaturels") or {}),
        "technologiques": _liste(d.get("risquesTechnologiques") or {}),
    }


def _url_officielle(lat: float, lon: float, insee: str) -> str:
    """La page officielle Géorisques de la parcelle (repli quand l'API ne renvoie pas d'`url`)."""
    return ("https://www.georisques.gouv.fr/mes-risques/connaitre-les-risques-pres-de-chez-moi/"
            f"rapport2?typeForm=adresse&codeInsee={insee}&lon={lon}&lat={lat}")


@router.get("/{idu}", include_in_schema=False)
def erp(idu: str, request: Request, db: Session = Depends(get_db)) -> dict:
    return erp_donnees(db, idu)


@router.get("/{idu}/pdf", include_in_schema=False)
def erp_pdf(idu: str, db: Session = Depends(get_db)):
    """Le PDF officiel de l'état des risques, proxifié (3 tentatives). 502 en cas d'échec → le front
    retombe sur le lien « Ouvrir l'ERP sur Géorisques » (jamais d'écran bloqué)."""
    idu = idu.strip().upper()
    centre = _centre(db, idu)
    if centre is None:
        raise HTTPException(404, f"Parcelle inconnue : {idu}")
    lat, lon = centre
    from ..connectors.georisques import GeorisquesConnector
    try:
        pdf = GeorisquesConnector().rapport_pdf(lat, lon, code_insee=idu[:5])
    except Exception as exc:  # noqa: BLE001
        log.info("ERP PDF %s — indisponible : %s", idu, exc)
        raise HTTPException(502, "Géorisques indisponible — PDF non récupéré")
    return Response(content=pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="ERP-{idu}.pdf"',
                             "Cache-Control": "no-store"})


@router.get("/{idu}/pdf-labuse", include_in_schema=False)
def erp_pdf_labuse(idu: str, db: Session = Depends(get_db)):
    """COCORICO-3 reprise — PDF LABUSE d'UNE PAGE « État des risques — données Géorisques », produit
    quand le PDF OFFICIEL échoue (3 essais). RÉUTILISE la page du Dossier (`miroir.erp_page` : même
    liste écran — risque, présent/absent, statut — + parcelle, adresse, mention fixe et lien vers
    l'ERP officiel). Aucun second gabarit. Toujours servi (Géorisques muet → page « indisponible »
    + lien)."""
    idu = idu.strip().upper()
    if _centre(db, idu) is None:
        raise HTTPException(404, f"Parcelle inconnue : {idu}")
    from ..exports.miroir import erp_page
    from ..exports.rendu import Cartouche, FOOT_LIGNE, entete_marque, page_html, render_pdf
    cart = Cartouche(doc_title=f"LABUSE — État des risques · {idu}", doc_ref=idu, doc_foot=FOOT_LIGNE)
    corps = (entete_marque("État des risques")
             + "<h1>État des risques — données Géorisques</h1>"
             + erp_page(db, idu))
    pdf = render_pdf(page_html("État des risques — données Géorisques", cart, corps))
    return Response(content=pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="ERP-LABUSE-{idu}.pdf"',
                             "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0"})
