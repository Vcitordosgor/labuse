"""COUVERTURE-24 lot 3 — périmètres d'intervention du Conservatoire du littoral (Géoplateforme).

Couche WFS ``CONSERVATOIRE_LITTORAL.PERIMETRES:perimetre_intervention`` (data.geopf.fr) : la zone où
le Conservatoire peut acquérir (à l'amiable, par préemption au titre des espaces naturels sensibles,
ou par expropriation). La base n'avait que les TERRAINS DÉJÀ ACQUIS (INPN/patrinat, kind ``ens`` /
``conservatoire_du_littoral``) ; ce périmètre est l'approximation publique de sa zone d'action foncière.

Vérifié le 30/11/2026 : 27 périmètres pour La Réunion (délégation « Outre-mer »). La couche est servie
en EPSG:3857 et ne répond pas à une emprise en EPSG:4326 : l'emprise de l'île est donc passée en 3857.
Stockage : ``spatial_layers`` kind ``cdl_intervention`` (île : commune NULL), attaché à la source
« INPN / patrinat — espaces protégés » en attendant une ligne de catalogue propre (À AUTORISER).
"""
from __future__ import annotations

import httpx
from sqlalchemy import text
from sqlalchemy.orm import Session

from .. import constants

WFS = "https://data.geopf.fr/wfs/ows"
TYPENAME = "CONSERVATOIRE_LITTORAL.PERIMETRES:perimetre_intervention"
#: emprise de La Réunion en EPSG:3857 (x de 55,15° à 55,93° E ; y de 21,45° à 20,80° S)
BBOX_3857 = "6140000,-2445000,6225000,-2365000,urn:ogc:def:crs:EPSG::3857"
SOURCE = "Conservatoire du littoral — périmètres d'intervention"   # SOURCES-FIX-4 (F-01) : sa propre ligne


def ingest_cdl_perimetres(session: Session, log=print, client: httpx.Client | None = None) -> dict:
    from .layers_ingest import _insert_layer
    sid = session.execute(text("SELECT id FROM data_sources WHERE name = :n"), {"n": SOURCE}).scalar()
    own = client is None
    c = client or httpx.Client(timeout=120.0, headers={"User-Agent": constants.USER_AGENT},
                               follow_redirects=True)
    try:
        r = c.get(WFS, params={"SERVICE": "WFS", "VERSION": "2.0.0", "REQUEST": "GetFeature",
                               "TYPENAMES": TYPENAME, "OUTPUTFORMAT": "application/json",
                               "SRSNAME": "EPSG:4326", "BBOX": BBOX_3857, "COUNT": 1000})
        r.raise_for_status()
        feats = r.json().get("features") or []
    finally:
        if own:
            c.close()
    if not feats:
        raise RuntimeError("Conservatoire du littoral : 0 périmètre renvoyé — rien n'est remplacé")
    session.execute(text("DELETE FROM spatial_layers WHERE kind = 'cdl_intervention'"))
    n = 0
    for f in feats:
        p = f.get("properties") or {}
        if not f.get("geometry"):
            continue
        _insert_layer(session, "cdl_intervention", "perimetre_intervention",
                      p.get("pera_nom") or "Périmètre d'intervention du Conservatoire du littoral",
                      f["geometry"], sid, None, None,
                      {"pera_id": p.get("pera_id"), "nom": p.get("pera_nom"), "delegation": p.get("nom_delg"),
                       "source": f"Conservatoire du littoral — Géoplateforme ({TYPENAME})"})
        n += 1
    # SOURCES-FIX-4 (G5) : la ligne propre (F-01) est datée à chaque rechargement
    session.execute(text("UPDATE data_sources SET last_sync_at = now() WHERE name = :n"), {"n": SOURCE})
    session.flush()
    log(f"✓ Conservatoire du littoral : {n} périmètre(s) d'intervention")
    return {"perimetres": n}
