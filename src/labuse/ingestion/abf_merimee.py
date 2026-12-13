"""Ingestion ABF / Monuments Historiques (clôture Vague B) → spatial_layers kind='abf'  [data pure].

Source Mérimée (ministère de la Culture, export POP sur data.gouv.fr — API tabulaire) : 206 MH pour le 974 au 01/12/2026. Pour chaque MH on génère les abords
par un TAMPON ~500 m (en 2975, métrique) → polygone → intersection parcelles.

⚠ FLAG QUALITÉ (# TODO étage 1), PAS une exclusion étage 0. Le tampon 500 m SUR-COUVRE vs le
régime réel (périmètre délimité PDA, ou 500 m AVEC covisibilité) → attr `flag` explicite
« abords ~500 m (tampon), covisibilité à instruire » (amendement Vic).

Rattachement parcelle par INTERSECTION SPATIALE du buffer UNIQUEMENT — jamais via
`cog_insee_lors_de_la_protection` (code d'époque). La géométrie fait foi (amendement Vic).
"""
from __future__ import annotations

import json

from sqlalchemy import text
from sqlalchemy.orm import Session

from ..connectors.merimee import MerimeeConnector

SOURCE_NAME = "ABF / Monuments historiques"
BUFFER_M = 500
FLAG = "abords ~500 m (tampon), covisibilité à instruire"

# Insert : géométrie = tampon 500 m (calculé en 2975 puis reprojeté 4326) ; commune = commune de la
# parcelle CONTENANT le MH (lookup géométrique, pas cog_insee) ; le trigger remplit geom_2975.
_INSERT = text(
    "INSERT INTO spatial_layers (kind, subtype, name, geom, attrs, data_source_id, commune) "
    "SELECT 'abf', :subtype, :name, "
    "  ST_Transform(ST_Buffer(ST_Transform(ST_SetSRID(ST_Point(:lon,:lat),4326),2975), :buf), 4326), "
    "  CAST(:attrs AS jsonb), :sid, "
    "  (SELECT commune FROM parcels WHERE ST_Contains(geom, ST_SetSRID(ST_Point(:lon,:lat),4326)) LIMIT 1)")

# COCORICO-3 lot 3 — le MONUMENT lui-même (point Mérimée), à côté des abords : la couche carte le
# montre (nom/protection/référence) dans une teinte distincte du tampon. Même attrs que l'abord.
_INSERT_POINT = text(
    "INSERT INTO spatial_layers (kind, subtype, name, geom, attrs, data_source_id, commune) "
    "SELECT 'monument', :subtype, :name, ST_SetSRID(ST_Point(:lon,:lat),4326), "
    "  CAST(:attrs AS jsonb), :sid, "
    "  (SELECT commune FROM parcels WHERE ST_Contains(geom, ST_SetSRID(ST_Point(:lon,:lat),4326)) LIMIT 1)")


def ingest(session: Session, connector: MerimeeConnector | None = None) -> dict:
    """Ingère tous les MH du 974 en abords ABF (tampon 500 m). Idempotent (purge kind='abf' d'abord).
    Retourne des compteurs. ⚠ ÉCRIT + APPELS RÉSEAU. Ne touche PAS au score (# TODO étage 1)."""
    connector = connector or MerimeeConnector()
    sid = session.execute(text("SELECT id FROM data_sources WHERE name=:n"), {"n": SOURCE_NAME}).scalar()
    session.execute(text("DELETE FROM spatial_layers WHERE kind IN ('abf', 'monument')"))
    n = n_geo = 0
    for rec in connector.fetch_reunion():
        n += 1
        c = connector.coords(rec)
        if c is None:
            continue
        lon, lat = c
        nom = (rec.get("denomination_de_l_edifice") or rec.get("titre_editorial_de_la_notice")
               or "Monument historique")
        attrs = {
            "reference": rec.get("reference"),
            "denomination": rec.get("denomination_de_l_edifice"),
            "nature_protection": rec.get("nature_de_la_protection"),
            "commune_source": rec.get("commune_forme_editoriale"),
            "protection": rec.get("typologie_de_la_protection"),
            "maj_notice": rec.get("date_de_la_derniere_mise_a_jour"),
            "flag": FLAG,
            "buffer_m": BUFFER_M,
        }
        base = {"subtype": (rec.get("nature_de_la_protection") or None), "name": str(nom)[:255],
                "lon": lon, "lat": lat, "sid": sid}
        # discriminateur de rendu (couche MIXTE) : abord = polygone, monument = point.
        session.execute(_INSERT, {**base, "buf": BUFFER_M,
                                  "attrs": json.dumps({**attrs, "geo_kind": "abords"}, ensure_ascii=False)})
        session.execute(_INSERT_POINT, {**base,
                                        "attrs": json.dumps({**attrs, "geo_kind": "monument"}, ensure_ascii=False)})
        n_geo += 1
    session.execute(text("UPDATE data_sources SET last_sync_at=now() WHERE name=:n"), {"n": SOURCE_NAME})
    session.flush()
    return {"mh_total": n, "mh_geolocalises": n_geo}


def backfill_points(session: Session) -> int:
    """COCORICO-3 lot 3 — reconstruit les points `monument` depuis les abords `abf` DÉJÀ ingérés,
    SANS rejouer l'ingestion réseau : le tampon ABF est un cercle de 500 m autour du point Mérimée,
    donc son CENTRE (ST_Centroid en 2975) EST ce point, exactement. Idempotent. Retourne le compte.
    (La prochaine ingestion Mérimée écrira les points nativement, cf. `_INSERT_POINT`.)"""
    # discriminateur de rendu (couche MIXTE) : l'abord est un polygone, le monument un point.
    session.execute(text(
        "UPDATE spatial_layers SET attrs = jsonb_set(attrs, '{geo_kind}', '\"abords\"') WHERE kind='abf'"))
    session.execute(text("DELETE FROM spatial_layers WHERE kind='monument'"))
    session.execute(text(
        "INSERT INTO spatial_layers (kind, subtype, name, geom, attrs, data_source_id, commune) "
        "SELECT 'monument', subtype, name, ST_Transform(ST_Centroid(geom_2975), 4326), "
        "       jsonb_set(attrs, '{geo_kind}', '\"monument\"'), data_source_id, commune "
        "FROM spatial_layers WHERE kind='abf'"))
    session.flush()
    return int(session.execute(text("SELECT count(*) FROM spatial_layers WHERE kind='monument'")).scalar() or 0)


def parcelles_intersectees(session: Session) -> int:
    """Nombre de parcelles intersectant AU MOINS un abord ABF (intersection géométrique du buffer)."""
    return int(session.execute(text(
        "SELECT count(DISTINCT p.id) FROM parcels p "
        "WHERE EXISTS (SELECT 1 FROM spatial_layers l WHERE l.kind='abf' "
        "  AND ST_Intersects(p.geom_2975, l.geom_2975))")).scalar() or 0)


def bilan(session: Session) -> dict:
    """Bilan ABF : total abords, parcelles intersectées, top communes."""
    total = int(session.execute(text("SELECT count(*) FROM spatial_layers WHERE kind='abf'")).scalar() or 0)
    par_commune = {r[0]: r[1] for r in session.execute(text(
        "SELECT commune, count(*) FROM spatial_layers WHERE kind='abf' GROUP BY commune "
        "ORDER BY 2 DESC NULLS LAST LIMIT 6")).all()}
    return {"abords": total, "parcelles_intersectees": parcelles_intersectees(session),
            "top_communes": par_commune}
