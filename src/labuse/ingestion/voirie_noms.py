"""DONNEES-1216 (2) — noms de voie sur la couche voirie (spatial_layers kind='voirie').

Source : IGN BD TOPO® v3, classe `troncon_de_route`, via le WFS Géoplateforme
(https://data.geopf.fr/wfs/ows, typename BDTOPO_V3:troncon_de_route) — Licence Ouverte Etalab 2.0.
Le nom retenu est le nom BAN porté par le tronçon (`nom_voie_ban_gauche`, sinon `_droite`) — le nom
d'adressage officiel, en casse normale ; à défaut, le toponyme de route nommée
(`cpx_toponyme_route_nommee`) ; à défaut, le numéro de route (`cpx_numero`, ex. « RN1 »). Les noms
« collaboratifs » (abrégés, majuscules) ne sont PAS utilisés. Rien n'est inventé : un tronçon sans
nom reste sans nom.

Deux temps, idempotents :
  1. moisson → table `voirie_nom_bdtopo` (cleabs, nom, numero, geom_2975) — staging contrôlée
     puis swap atomique (`injection_sure.remplacer_servie`) ;
     bornée à l'emprise de l'île (garde-fou 974 par coordonnées + INSEE 974xx quand présent) ;
  2. rattachement → `spatial_layers.attrs.nom_voie` (+ `numero_route`) de la voirie : par `cleabs`
     quand la ligne le porte, sinon par géométrie (même tronçon : distance de Hausdorff < 2 m).
"""
from __future__ import annotations

import time

import httpx
from sqlalchemy import text

WFS = "https://data.geopf.fr/wfs/ows"
TYPENAME = "BDTOPO_V3:troncon_de_route"
# emprise île (lat,lon — ordre EPSG:4326 du WFS 2.0), cf. garde_974
BBOX = "-21.45,55.10,-20.80,55.95,urn:ogc:def:crs:EPSG::4326"
PROPS = ("cleabs,nom_voie_ban_gauche,nom_voie_ban_droite,cpx_toponyme_route_nommee,cpx_numero,"
         "insee_commune_gauche,insee_commune_droite,geometrie")
PAGE = 5000


def nom_du_troncon(p: dict) -> str | None:
    """Nom officiel d'un tronçon BD TOPO (BAN > route nommée > numéro). None si aucun."""
    for k in ("nom_voie_ban_gauche", "nom_voie_ban_droite", "cpx_toponyme_route_nommee"):
        v = (p.get(k) or "").strip()
        if v:
            return v
    v = (p.get("cpx_numero") or "").strip()
    return v or None


def _est_974(p: dict) -> bool:
    ins = [p.get("insee_commune_gauche"), p.get("insee_commune_droite")]
    ins = [i for i in ins if i]
    return (not ins) or any(str(i).startswith("974") for i in ins)


def _preparer(session) -> None:
    session.execute(text("""
        CREATE TABLE IF NOT EXISTS voirie_nom_bdtopo (
            cleabs text PRIMARY KEY, nom text, numero text, geom_2975 geometry(Geometry, 2975))"""))


def moissonner(session, log=print, client=None) -> dict:
    """Moisson BD TOPO → `voirie_nom_bdtopo`, remplacée par `injection_sure.remplacer_servie` (staging
    contrôlée puis swap atomique ; moisson vide ou interrompue → refus, table servie intacte)."""
    import json as _json

    from . import injection_sure

    st = {"n": 0, "rejet": 0, "lus": 0}

    def charger(conn, staging: str) -> None:
        own = client is None
        c = client or httpx.Client(timeout=180)
        try:
            start = 0
            while True:
                params = {"SERVICE": "WFS", "VERSION": "2.0.0", "REQUEST": "GetFeature",
                          "TYPENAMES": TYPENAME, "OUTPUTFORMAT": "application/json", "BBOX": BBOX,
                          "PROPERTYNAME": PROPS, "COUNT": PAGE, "STARTINDEX": start, "SORTBY": "cleabs"}
                for essai in range(4):
                    try:
                        r = c.get(WFS, params=params)
                        r.raise_for_status()
                        feats = r.json().get("features") or []
                        break
                    except Exception:  # noqa: BLE001 — Géoplateforme intermittente : on réessaie
                        if essai == 3:
                            raise
                        time.sleep(5 * (essai + 1))
                rows = []
                for f in feats:
                    p = f.get("properties") or {}
                    if not f.get("geometry") or not _est_974(p):
                        st["rejet"] += 1
                        continue
                    nom = nom_du_troncon(p)
                    if not nom:
                        continue
                    rows.append({"c": p.get("cleabs"), "n": nom, "num": (p.get("cpx_numero") or None),
                                 "g": _json.dumps(f["geometry"])})
                if rows:
                    conn.execute(text(f"""
                        INSERT INTO "{staging}" (cleabs, nom, numero, geom_2975)
                        SELECT :c, :n, :num, ST_Transform(ST_Force2D(ST_SetSRID(ST_GeomFromGeoJSON(:g), 4326)), 2975)
                        WHERE ST_Intersects(ST_SetSRID(ST_GeomFromGeoJSON(:g), 4326),
                                            ST_MakeEnvelope(55.10, -21.45, 55.95, -20.80, 4326))
                        ON CONFLICT (cleabs) DO NOTHING"""), rows)
                    st["n"] += len(rows)
                start += len(feats)
                st["lus"] = start
                log(f"  voirie-noms : {start} tronçons lus, {st['n']} nommés")
                if len(feats) < PAGE:
                    break
        finally:
            if own:
                c.close()

    injection_sure.remplacer_servie(
        session, table="voirie_nom_bdtopo", charger_staging=charger, preparer=_preparer,
        a_geometrie=True, couverture_974_min=0, delta_max_pct=35.0, like_including="ALL",
        alerter=injection_sure.alerte_injection("voirie_nom_bdtopo", "IGN BD TOPO — troncon_de_route"),
        log=log)
    session.execute(text("CREATE INDEX IF NOT EXISTS voirie_nom_bdtopo_g ON voirie_nom_bdtopo USING gist (geom_2975)"))
    session.execute(text("ANALYZE voirie_nom_bdtopo"))
    return {"lus": st["lus"], "nommes": st["n"], "rejet_hors_974": st["rejet"]}


def rattacher(session) -> dict:
    """Pose attrs.nom_voie / numero_route sur la voirie (cleabs d'abord, sinon même géométrie)."""
    # remise à zéro (idempotent) — seules les clés posées ici.
    session.execute(text("""
        UPDATE spatial_layers SET attrs = attrs - 'nom_voie' - 'numero_route'
        WHERE kind = 'voirie' AND (attrs ? 'nom_voie' OR attrs ? 'numero_route')"""))
    a = session.execute(text("""
        UPDATE spatial_layers s SET attrs = COALESCE(s.attrs, '{}'::jsonb)
               || jsonb_strip_nulls(jsonb_build_object('nom_voie', n.nom, 'numero_route', n.numero))
        FROM voirie_nom_bdtopo n
        WHERE s.kind = 'voirie' AND s.attrs->>'cleabs' = n.cleabs""")).rowcount
    b = session.execute(text("""
        UPDATE spatial_layers s SET attrs = COALESCE(s.attrs, '{}'::jsonb)
               || jsonb_strip_nulls(jsonb_build_object('nom_voie', m.nom, 'numero_route', m.numero))
        FROM (
            SELECT DISTINCT ON (v.id) v.id, n.nom, n.numero
            FROM spatial_layers v
            JOIN voirie_nom_bdtopo n ON ST_DWithin(v.geom_2975, n.geom_2975, 2)
            WHERE v.kind = 'voirie' AND NOT (v.attrs ? 'nom_voie')
              AND ST_HausdorffDistance(v.geom_2975, n.geom_2975) < 2
            ORDER BY v.id, ST_HausdorffDistance(v.geom_2975, n.geom_2975)
        ) m
        WHERE s.id = m.id""")).rowcount
    tot = session.execute(text("SELECT count(*) FROM spatial_layers WHERE kind='voirie'")).scalar()
    nom = session.execute(text(
        "SELECT count(*) FROM spatial_layers WHERE kind='voirie' AND attrs ? 'nom_voie'")).scalar()
    return {"par_cleabs": a, "par_geometrie": b, "voirie_total": tot, "voirie_nommee": nom}


def nom_voie_desserte(db, idu: str) -> dict | None:
    """Nom de la voie nommée la plus proche de la parcelle (≤ 15 m), avec sa distance. None sinon."""
    r = db.execute(text("""
        SELECT s.attrs->>'nom_voie' AS nom, round(ST_Distance(p.geom_2975, s.geom_2975)::numeric, 0) AS d
        FROM parcels p JOIN spatial_layers s
          ON s.kind = 'voirie' AND s.attrs ? 'nom_voie' AND ST_DWithin(p.geom_2975, s.geom_2975, 15)
        WHERE p.idu = :i
        ORDER BY ST_Distance(p.geom_2975, s.geom_2975) LIMIT 1"""), {"i": idu}).mappings().first()
    if not r or not r["nom"]:
        return None
    return {"nom": r["nom"], "distance_m": int(r["d"])}
