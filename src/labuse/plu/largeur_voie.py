"""Largeur RÉELLE d'une voie au droit d'une limite de parcelle (ETUDE-REPRISE-2, décision du 30/11).

Les règlements fixent souvent le recul sur voie selon la largeur de la voie (« voies et emprises publiques de
moins de 12 m … de moins de 3,50 m »). L'EMPRISE d'une voie publique n'est pas cadastrée : elle est l'espace
entre la limite de la parcelle et les parcelles cadastrées d'en face. On la MESURE : depuis plusieurs points de la
limite sur voie, on trace un rayon perpendiculaire vers l'extérieur et on prend la distance à la première
parcelle cadastrée rencontrée (hors parcelles étudiées). Médiane des rayons qui touchent. Rien trouvé à moins de
`PORTEE_M`, ou une parcelle collée à la limite (voie privée cadastrée, voisin mal classé) → largeur INCONNUE.
Lecture seule, aucune écriture.
"""
from __future__ import annotations

import statistics
from typing import Optional

from shapely import wkt as shp_wkt
from shapely.geometry import LineString, Point
from shapely.ops import unary_union

PORTEE_M = 40.0          # au-delà, ce n'est plus « la voie » (place, ravine, parking public…)
COLLE_M = 0.5            # une parcelle à moins de 0,5 m de la limite : pas une emprise publique mesurable
_FRACTIONS = (0.2, 0.35, 0.5, 0.65, 0.8)


def _rayons(edge: LineString, interieur, portee: float) -> list[tuple[Point, LineString]]:
    out = []
    x0, y0 = edge.coords[0]
    x1, y1 = edge.coords[-1]
    L = edge.length or 1.0
    nx, ny = -(y1 - y0) / L, (x1 - x0) / L          # normale unitaire
    for f in _FRACTIONS:
        p = edge.interpolate(f, normalized=True)
        # sens : vers l'EXTÉRIEUR de la parcelle (le point décalé ne doit pas être dans la parcelle)
        s = 1.0 if not interieur.contains(Point(p.x + nx * 0.5, p.y + ny * 0.5)) else -1.0
        q = Point(p.x + s * nx * 0.05, p.y + s * ny * 0.05)
        out.append((q, LineString([(q.x, q.y), (q.x + s * nx * portee, q.y + s * ny * portee)])))
    return out


def largeur_entre(edge: LineString, interieur, voisins, portee: float = PORTEE_M) -> Optional[float]:
    """Cœur PUR : médiane des distances de la limite `edge` aux `voisins` le long de rayons perpendiculaires
    tirés vers l'extérieur de `interieur`. None si moins de 2 rayons touchent, ou si un voisin est collé."""
    if voisins is None or voisins.is_empty:
        return None
    mesures = []
    for q, ray in _rayons(edge, interieur, portee):
        hit = ray.intersection(voisins)
        if hit.is_empty:
            continue
        d = q.distance(hit)
        if d < COLLE_M:
            return None              # parcelle collée : pas une emprise publique mesurable
        mesures.append(d)
    if len(mesures) < 2:
        return None
    return round(statistics.median(mesures), 1)


def largeur_emprise_m(session, edge, idus: list[str], portee: float = PORTEE_M) -> Optional[float]:
    """Largeur mesurée (m, arrondie au décimètre) de l'emprise de voie au droit de `edge` (EPSG:2975), ou None."""
    from sqlalchemy import text
    if edge is None or edge.is_empty or edge.length < 1.0:
        return None
    rows = session.execute(text(
        "SELECT idu, ST_AsText(geom_2975) FROM parcels "
        "WHERE ST_DWithin(geom_2975, ST_GeomFromText(:g, 2975), :r) AND cadastre_disparue_le IS NULL"),
        {"g": edge.wkt, "r": portee + 1.0}).all()
    ids = set(idus)
    propres = [shp_wkt.loads(w) for i, w in rows if i in ids and w]
    autres = [shp_wkt.loads(w) for i, w in rows if i not in ids and w]
    if not propres or not autres:
        return None
    return largeur_entre(edge, unary_union(propres), unary_union(autres), portee)


def recul_selon_largeur(par_largeur: Optional[dict], largeur_m: Optional[float],
                        defaut: Optional[float] = None) -> tuple[Optional[float], str]:
    """Recul (m) de la tranche de largeur (`tranches` ordonnées, `moins_de_m` exclusif ; la dernière sans
    borne) et un libellé qui dit pourquoi. Largeur inconnue → `inconnue_m`."""
    if not par_largeur:
        return defaut, ""
    if largeur_m is None:
        v = par_largeur.get("inconnue_m", defaut)
        return (float(v) if v is not None else None), "largeur de voie inconnue"
    bas = None
    for t in par_largeur.get("tranches") or []:
        lim = t.get("moins_de_m")
        if lim is None or largeur_m < float(lim):
            tr = (f"< {float(lim):g} m" if lim is not None else (f"≥ {bas:g} m" if bas is not None else "toute largeur"))
            lib = f"voie de {largeur_m:g} m mesurés ({tr})"
            if t.get("alignement_permis"):
                lib += " — implantation à l'alignement aussi permise, non dessinée"
            return float(t["recul_m"]), lib
        bas = float(lim)
    return defaut, ""


def reculs_par_arete(session, par_largeur: Optional[dict], defaut: Optional[float], edges, idus: list[str]
                     ) -> list[tuple[Optional[float], Optional[float], str]]:
    """Pour chaque limite sur voie : (recul, largeur mesurée ou None, libellé). Sans table : le défaut."""
    out = []
    for e in edges:
        if not par_largeur:
            out.append((defaut, None, ""))
            continue
        lg = largeur_emprise_m(session, e, idus)
        r, lib = recul_selon_largeur(par_largeur, lg, defaut)
        out.append((r, lg, lib))
    return out
