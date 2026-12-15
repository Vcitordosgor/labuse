"""Scénarios TRI de la DEAL. Exclusion de prudence pour le potentiel, distincte du PPR."""
from dataclasses import replace

from shapely import from_wkb
from shapely.ops import unary_union
from sqlalchemy import text


def lire(session, assiette):
    """Intersection exacte, jamais le maximum des taux par classe de hauteur d'eau."""
    requete = text("""
        WITH a AS (SELECT ST_GeomFromWKB(:wkb, 2975) AS g)
        SELECT subtype, ST_AsBinary(ST_CollectionExtract(ST_Intersection(geom_2975, a.g),3))
        FROM spatial_layers CROSS JOIN a
        WHERE kind='tri_zone' AND ST_Intersects(geom_2975, a.g)
    """)
    lignes = [(s,from_wkb(bytes(w))) for s,w in session.execute(requete, {"wkb": assiette.wkb}) if w]
    if not lignes and not session.execute(text(
            "SELECT EXISTS(SELECT 1 FROM spatial_layers WHERE kind='tri_zone' AND geom_2975 IS NOT NULL)"
    )).scalar():
        return None
    return [(s,g) for s,g in lignes if g.area>0]


def reduire(t, zones):
    """L'union est déduite une seule fois après rouge, EBC et réserves."""
    if zones is None:
        return None, "Couche des scénarios inondables TRI indisponible."
    if not zones:
        return t, ""
    zone = unary_union([g for _,g in zones]).intersection(t.assiette)
    sol = t.constructible if t.constructible is not None else t.assiette
    reste = sol.difference(zone)
    noms = {"frequent":"fréquent", "moyen":"moyen", "extreme":"extrême"}
    liste = ", ".join(sorted({noms.get(k,"non classé") for k,_ in zones}))
    note = (f"TRI DEAL ({liste}) · {zone.area:.1f} m² exposés, {sol.area-reste.area:.1f} m² "
            f"retirés par prudence après les autres exclusions. Base de l’enveloppe {reste.area:.1f} m². "
            "Cette exclusion ne vaut pas interdiction réglementaire.")
    if reste.area < .01:
        return None, note + " Aucune surface restante."
    return replace(t,constructible=reste), note
