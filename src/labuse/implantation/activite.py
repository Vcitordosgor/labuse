"""PLU Saint-Denis, XVII p. 18-20. Création d'un local sur une opération neuve."""
from dataclasses import replace
from decimal import Decimal
from sqlalchemy import text

SECTEURS = {"Périmètre zone souple": "souple", "Périmètre zone tendue": "tendue",
            "Périmètre transport en commun (T.C)": "transport en commun"}


def secteur(session, assiette):
    """Le périmètre PDU ne se déduit pas de la distance à un arrêt."""
    lignes = session.execute(text("""
        WITH a AS (SELECT ST_GeomFromText(:g,2975) AS geom)
        SELECT name, ST_Covers(geom_2975, a.geom) FROM spatial_layers, a
        WHERE kind='plu_gpu_prescription' AND subtype='04'
          AND attrs->>'idurba'='97411_PLU_20260805'
          AND ST_Intersects(geom_2975, a.geom)
          AND ST_Area(ST_Intersection(geom_2975,a.geom))>0
    """), {"g": assiette.wkt})
    zones = [(SECTEURS[n], couvre) for n, couvre in lignes if n in SECTEURS]
    return zones[0][0] if len(zones) == 1 and zones[0][1] else None


def calcul(usage, surface, zone):
    if zone not in SECTEURS.values() or usage not in ("commerce", "bureaux") or surface <= 0:
        return None
    s = Decimal(str(surface))
    minimum = zone == "souple"
    if usage == "commerce":
        taux = (3 if s < 250 else 3.5) if minimum else (2.5 if s < 250 else 3)
    else:
        taux = 2.5 if minimum else 1.5
    places = int(s * Decimal(str(taux)) / 100)
    borne = "minimum" if minimum else "plafond"
    unite = "place" if places == 1 else "places"
    note = (f"PLU XVII p. 19-20 · zone {zone} · {usage}, {s} m² de plancher supposés sur le contour réservé. "
            f"{taux:g} places pour 100 m², arrondi inférieur · {borne} de {places} {unite}.")
    if not minimum:
        note += " Aucune place affectée au local par hypothèse."
    return (places if minimum else 0), note


def completer(scene, conv, ex):
    zone = getattr(getattr(scene, "terrain_etude", None), "secteur_pdu", None)
    if not zone or not getattr(conv, "rdc_activite", None):
        return ex
    aire = sum(o.geom_local.area for o in scene.of("rdc_activite"))
    bilan = calcul(conv.rdc_activite["usage"], round(aire, 6), zone)
    if bilan is None:
        return ex
    places, note = bilan
    return replace(ex, places=ex.places + places, formule=ex.formule + " · " + note,
                   details={**ex.details, "local": note, "places_local": places})
