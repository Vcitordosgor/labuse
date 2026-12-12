"""Profil exploratoire entre un seuil dessiné et un axe de la BD TOPO."""
from math import ceil, isfinite

from shapely import from_wkt
from shapely.geometry import LineString
from sqlalchemy import text


def _rayon(seuil, pied, portee):
    longueur = seuil.distance(pied)
    if longueur <= 0:
        return None
    facteur = portee / longueur
    return LineString([seuil, (seuil.x + facteur * (seuil.x - pied.x),
                               seuil.y + facteur * (seuil.y - pied.y))])


def _nombre_fr(valeur):
    return f"{valeur:.2f}".replace(".", ",")


def lire_approche(db, fond, rampe, idus=(), portee=25.0, *, assiette=None, palier_haut=None):
    """Prolonger l’axe de la rampe vers la rue. Un segment cadastral ne prouve aucun droit."""
    if db is None or rampe is None:
        return None
    p, q, r, s = list(rampe.exterior.coords)[:4]
    seuil = LineString([p, q]).centroid
    rayon = _rayon(seuil, LineString([r, s]).centroid, portee)
    if rayon is None:
        return None

    with db.begin_nested():
        troncons = db.execute(text("""
            SELECT ST_AsText(v.geom_2975) AS ligne, v.subtype AS nature,
                   v.attrs->>'largeur' AS largeur, ds.source_millesime AS edition
            FROM spatial_layers v LEFT JOIN data_sources ds ON ds.id = v.data_source_id
            WHERE v.kind = 'voirie' AND v.subtype NOT IN ('Sentier', 'Escalier')
              AND ST_Intersects(v.geom_2975, ST_GeomFromText(:g, 2975))
            ORDER BY v.id
        """), {"g": rayon.wkt}).mappings().all()
    points = []
    for troncon in troncons:
        intersection = rayon.intersection(from_wkt(troncon["ligne"]))
        for point in getattr(intersection, "geoms", [intersection]):
            if point.is_empty:
                continue
            if point.geom_type != "Point":
                return {"etat": "axes confondus", "portee_m": portee}
            points.append((seuil.distance(point), troncon, point))
    if not points:
        return {"etat": "aucun axe recoupé", "portee_m": portee}
    points.sort(key=lambda t: t[0])
    distance, troncon, axe = points[0]
    if distance < 0.01 or (len(points) > 1 and points[1][0] - distance < 0.01):
        return {"etat": "intersection ambiguë", "portee_m": portee}

    try:
        largeur = float(troncon["largeur"])
    except (TypeError, ValueError):
        largeur = None
    section = LineString([axe, seuil])
    resultat = {"etat": "axe recoupé", "distance_m": round(distance, 2),
                "nature": troncon["nature"], "edition": troncon["edition"],
                "largeur_m": largeur if largeur and isfinite(largeur) and largeur > 0 else None}
    if idus:
        with db.begin_nested():
            parcelles = db.execute(text("""
                WITH passage AS (SELECT ST_GeomFromText(:g, 2975) AS ligne)
                SELECT p.idu, ST_Length(ST_Difference(ST_Intersection(p.geom_2975, l.ligne),
                                                       ST_Boundary(p.geom_2975))) AS longueur
                FROM parcels p CROSS JOIN passage l
                WHERE p.geom_2975 && l.ligne AND NOT (p.idu = ANY(:idus))
                  AND ST_Relate(p.geom_2975, l.ligne, '1********')
                ORDER BY p.idu
            """), {"g": section.wkt, "idus": list(idus)}).mappings().all()
        resultat["autres_parcelles"] = [
            {"idu": p["idu"], "longueur_m": round(p["longueur"], 2)}
            for p in parcelles if p["longueur"] and p["longueur"] >= 0.01]
    if fond is not None:
        n = max(1, ceil(distance / fond.pas))
        echantillons = fond.lire([section.interpolate(i / n, normalized=True) for i in range(n + 1)])
        if len(echantillons) == n + 1 and all(z is not None and isfinite(z) for z in echantillons):
            resultat.update(terrain_axe_m=round(echantillons[0], 2),
                            terrain_seuil_m=round(echantillons[-1], 2),
                            denivele_m=round(echantillons[-1] - echantillons[0], 2),
                            source_relief=fond.libelle())

    lecture = f"L’axe routier cartographié se trouve à {_nombre_fr(distance)} m dans le prolongement de la rampe."
    if "terrain_axe_m" in resultat:
        lecture += (f" Terrain du modèle à l’axe {_nombre_fr(resultat['terrain_axe_m'])} m,"
                    f" au seuil {_nombre_fr(resultat['terrain_seuil_m'])} m.")
    for p in resultat.get("autres_parcelles", ()):
        lecture += f" Le segment recoupe {p['idu']} sur {_nombre_fr(p['longueur_m'])} m."
    if resultat["largeur_m"] is not None and assiette is not None and palier_haut:
        from .entree_chaussee import virage_au_seuil
        route = from_wkt(troncon["ligne"])
        lignes = [g for g in getattr(route, "geoms", (route,)) if g.geom_type == "LineString" and g.distance(axe) < .001]
        if len(lignes) == 1:
            resultat["virage"] = virage_au_seuil(lignes[0], axe, resultat["largeur_m"], rampe, assiette, palier_haut)
    resultat["lecture"] = lecture
    return resultat
