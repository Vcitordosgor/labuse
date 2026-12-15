"""Terrain : assiette fusionnée, limites classées, zone d'implantation réglementaire, contraintes.

Tout en EPSG:2975 (métrique, La Réunion). Réutilise :
  - `ST_Union(geom_2975)` pour fusionner les parcelles (patron assemblage.py) ;
  - `gabarit.limites.classify_parcel_limits(sub_geom_wkt=...)` pour la classification voie/séparative ;
  - shapely buffer/difference pour la zone d'implantation (patron gabarit/engine.py).

IMPLANTATION-1BIS : PPR rouge (interdiction) DÉDUITE de la zone d'implantation ; PPR bleue
(prescription) conservée pour tester si elle touche le bâti proposé. Dénivelé LiDAR reporté
(fait contextuel), non pris en compte dans le volume.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from shapely import wkt as shp_wkt
from shapely.geometry import LineString, MultiPolygon, Polygon
from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union

# contraintes cartographiques cherchées sur l'assiette (kind dans spatial_layers)
_CONTRAINTES = ("ppr", "emplacement_reserve", "ebc", "sup", "servitude")

# ETUDE-REPRISE-1 — prescriptions du PLU (GPU, standard CNIG : 01 = espace boisé classé, 05 = emplacement
# réservé) déjà en base (`spatial_layers.kind = 'plu_gpu_prescription'`). Surfaciques seulement : elles
# interdisent le bâti de l'opération sur leur emprise → retirées de la zone d'implantation, et citées.
_PRESCRIPTIONS_RETIREES = {"05": "emplacement_reserve", "01": "ebc"}


# ETUDE-REPRISE-2 (étape 4) — largeur minimale d'un AUTRE morceau constructible gardé : un carré de 8 m doit y
# tenir (la plus petite longueur de barre que le moteur pose, `_bande_x(min_len=8)`). Les éclats plus fins sont
# des résidus de reculs, jamais un terrain à bâtir.
LARGEUR_MIN_MORCEAU_M = 8.0


def morceaux_utiles(zone_brute, largeur_min_m: float = LARGEUR_MIN_MORCEAU_M) -> list:
    """ETUDE-REPRISE-2 (étape 4) — les AUTRES morceaux de la zone constructible (hors le plus grand, qui reste
    `zone_implantation`), assez larges pour un bâtiment. Avant, ils étaient jetés (`_plus_grand_polygone`)."""
    if zone_brute is None or zone_brute.is_empty:
        return []
    geoms = sorted((g for g in getattr(zone_brute, "geoms", [zone_brute])
                    if isinstance(g, Polygon) and g.area > 1.0), key=lambda g: g.area, reverse=True)
    return [g for g in geoms[1:] if not g.buffer(-largeur_min_m / 2.0).is_empty]


def _zone_brute(terrain, *, recul_voie_m: float, reculs_autres: list):
    """Assiette − reculs − PPR rouge − prescriptions, TOUS morceaux (avant le choix du plus grand)."""
    inset = float(getattr(terrain, "inset_m", 0.0) or 0.0)
    mit = set(getattr(terrain, "mitoyennes", ()) or ())
    # Variante EN LIMITE : le retrait de sécurité (`inset`) s'ajoute aux reculs des AUTRES côtés, jamais le long
    # de la limite mitoyenne (sinon aucun bâtiment ne pourrait la toucher). Sans mitoyenneté : chaîne d'origine.
    plus = inset if mit else 0.0
    # Décision du 30/11/2026 — `recul_voie_m` peut être une LISTE (un recul par limite sur voie, selon la largeur
    # mesurée de chaque voie) ; un nombre vaut pour toutes les limites sur voie (comportement d'origine).
    rvs = (list(recul_voie_m) if isinstance(recul_voie_m, (list, tuple))
           else [recul_voie_m] * len(terrain.voie_edges))
    bufs = [g.buffer(r + plus) for g, r in zip(terrain.voie_edges, rvs) if r + plus > 0]
    for i, (g, r) in enumerate(zip(terrain.autres_edges, reculs_autres)):
        rr = r + (plus if i not in mit else 0.0)
        if rr > 0:
            bufs.append(g.buffer(rr))
    zone = terrain.assiette.difference(unary_union(bufs)) if bufs else terrain.assiette
    for g in (getattr(terrain, "ppr_rouge", None), getattr(terrain, "prescriptions_geom", None)):
        if g is not None and not g.is_empty:
            zone = zone.difference(g.buffer(plus) if plus > 0 else g)
    return zone


def zone_pour(terrain, *, recul_voie_m: float, reculs_autres: list) -> Polygon:
    """ETUDE-REPRISE-1 (étape 2) — zone d'implantation recalculée avec des reculs DONNÉS (prospect selon la
    hauteur, recul 0 sur une limite mitoyenne), par la MÊME chaîne que `charger` : assiette − reculs − PPR
    rouge − prescriptions, plus grand morceau, retrait de sécurité. Pure (aucune base)."""
    inset = float(getattr(terrain, "inset_m", 0.0) or 0.0)
    mit = set(getattr(terrain, "mitoyennes", ()) or ())
    zone = _plus_grand_polygone(_zone_brute(terrain, recul_voie_m=recul_voie_m, reculs_autres=reculs_autres))
    if inset > 0 and not mit and not zone.is_empty:
        zone = _plus_grand_polygone(zone.buffer(-inset))
    return zone


def morceaux_pour(terrain, *, recul_voie_m: float, reculs_autres: list) -> tuple:
    """ETUDE-REPRISE-2 (étape 4) — les AUTRES morceaux constructibles pour ces reculs (même chaîne, même
    retrait de sécurité)."""
    inset = float(getattr(terrain, "inset_m", 0.0) or 0.0)
    mit = set(getattr(terrain, "mitoyennes", ()) or ())
    z = _zone_brute(terrain, recul_voie_m=recul_voie_m, reculs_autres=reculs_autres)
    if inset > 0 and not mit and not z.is_empty:
        z = z.buffer(-inset)
    return tuple(morceaux_utiles(z))


def _bati_riverain(session, edge, assiette_wkt: str) -> bool:
    from sqlalchemy import text
    r = session.execute(text(
        "SELECT 1 FROM spatial_layers WHERE kind = 'batiment' "
        "AND ST_DWithin(geom_2975, ST_GeomFromText(:g, 2975), 0.5) "
        "AND NOT ST_Within(ST_PointOnSurface(geom_2975), ST_GeomFromText(:a, 2975)) "
        "AND ST_Length(ST_Intersection(ST_Buffer(geom_2975, 0.5), ST_GeomFromText(:g, 2975))) >= 2.0 LIMIT 1"),
        {"g": edge.wkt, "a": assiette_wkt}).first()
    return r is not None


def voisin_principal(session, edge, idus: list) -> Optional[str]:
    """Parcelle voisine qui borde le plus longuement `edge` (à 0,5 m), hors assiette ; None si aucune."""
    from sqlalchemy import text
    r = session.execute(text(
        "SELECT idu FROM parcels WHERE ST_DWithin(geom_2975, ST_GeomFromText(:g, 2975), 0.5) "
        "AND NOT (idu = ANY(:i)) AND cadastre_disparue_le IS NULL "
        "ORDER BY ST_Length(ST_Intersection(ST_Buffer(geom_2975, 0.5), ST_GeomFromText(:g, 2975))) DESC LIMIT 1"),
        {"g": edge.wkt, "i": list(idus)}).first()
    return r[0] if r else None


def fusionner_limites(edges: list, types: list, cads: list, voisins: list, angle_max_deg: float = 10.0,
                      tol_m: float = 0.05) -> tuple[list, list, list]:
    """ETUDE-REPRISE-3 (étape 5) — fusionne les segments CONSÉCUTIFS (bout à bout), de même type, même
    caractère cadastral, MÊME voisin (non nul) et dont la direction reste à moins de `angle_max_deg` de celle
    du premier segment du groupe. Pure ; l'ordre est conservé."""
    import math
    from shapely.geometry import LineString as _LS

    def _dir(g):
        (x0, y0), (x1, y1) = g.coords[0], g.coords[-1]
        return math.degrees(math.atan2(y1 - y0, x1 - x0))

    def _ecart(a, b):
        d = abs(a - b) % 360.0
        return min(d, 360.0 - d)

    n = len(edges)
    if not n or len(types) != n or len(cads) != n or len(voisins) != n:
        return list(edges), list(types), list(cads)
    groupes: list = []
    for g, t, c, v in zip(edges, types, cads, voisins):
        if groupes:
            G = groupes[-1]
            if (v is not None and G["voisin"] == v and G["type"] == t and G["cad"] == c
                    and math.dist(G["coords"][-1], g.coords[0]) <= tol_m
                    and _ecart(G["dir"], _dir(g)) <= angle_max_deg):
                G["coords"] += list(g.coords)[1:]
                continue
        groupes.append({"coords": list(g.coords), "type": t, "cad": c, "voisin": v, "dir": _dir(g)})
    return ([_LS(G["coords"]) for G in groupes], [G["type"] for G in groupes], [G["cad"] for G in groupes])


def assiette_nette(assiette, *exclusions):
    """Union cadastrale déjà zonée, avant reculs. Les contraintes peuvent se recouvrir."""
    surfaces = [g for g in exclusions if g is not None and not g.is_empty and g.area > 0]
    return assiette.difference(unary_union(surfaces)) if surfaces else assiette


def prescriptions_plu(session, commune: str, assiette_wkt: str) -> dict:
    """Prescriptions surfaciques ER / EBC du PLU touchant l'assiette, et si la commune en a CHARGÉ (sinon on
    ne peut rien affirmer : « non chargées pour cette commune »). Renvoie {chargees, emplacement_reserve,
    ebc, geom (union, ou None), m2, libelles}."""
    from sqlalchemy import text
    chargees = bool(session.execute(text(
        "SELECT EXISTS(SELECT 1 FROM spatial_layers WHERE kind='plu_gpu_prescription' AND commune=:c)"),
        {"c": commune}).scalar())
    out = {"chargees": chargees, "emplacement_reserve": 0, "ebc": 0, "geom": None, "m2": 0.0, "libelles": []}
    rows = session.execute(text(
        "SELECT CASE kind WHEN 'ebc' THEN '01' WHEN 'emplacement_reserve' THEN '05' "
        "ELSE subtype END AS subtype, name, ST_AsText(ST_Intersection(ST_MakeValid(geom_2975), ST_GeomFromText(:g,2975))) AS w "
        "FROM spatial_layers WHERE ((kind='plu_gpu_prescription' AND subtype = ANY(:st)) "
        "OR kind IN ('ebc', 'emplacement_reserve')) "
        "AND ST_Dimension(geom_2975) = 2 AND ST_Intersects(geom_2975, ST_GeomFromText(:g,2975))"),
        {"g": assiette_wkt, "st": list(_PRESCRIPTIONS_RETIREES)}).mappings().all()
    geoms = []
    for r in rows:
        g = shp_wkt.loads(r["w"]) if r["w"] else None
        if g is None or g.is_empty or g.area <= 0.0:
            continue
        cause = _PRESCRIPTIONS_RETIREES[r["subtype"]]
        out.setdefault("surfaces", {}).setdefault(cause, []).append(g)
        out[cause] += 1
        out["libelles"].append(f"{r['name'] or _PRESCRIPTIONS_RETIREES[r['subtype']]} ({g.area:.0f} m²)")
        geoms.append(g)
    if geoms:
        out["geom"] = unary_union(geoms)
        out["m2"] = round(out["geom"].area, 1)
    return out


@dataclass
class Parcelle:
    idu: str
    numero: str
    contenance_m2: Optional[float]
    aire_dessin_m2: float
    geom_2975: Optional[Polygon] = None


@dataclass
class Terrain:
    insee: str
    commune: str
    parcelles: list[Parcelle]
    assiette: Polygon
    contenance_totale_m2: float
    aire_dessin_m2: float
    zone_implantation: Polygon            # 2975, après reculs ET déduction PPR rouge
    aire_zone_m2: float
    voie_edges: list[LineString]
    autres_edges: list[LineString]
    has_voie: bool
    note_limites: Optional[str]
    # RECETTE-4 — aucune limite classée « voie » : au lieu d'arrêter l'étude, on retient l'arête la plus
    # longue comme ACCÈS HYPOTHÉTIQUE. `voie_hypothese=True` → l'étude continue, mais le verdict et le PDF
    # disent « accès à confirmer » (has_voie reste False : l'accès n'est PAS établi).
    voie_hypothese: bool = False
    contraintes: dict[str, int] = field(default_factory=dict)
    # ETUDE-ZONE-1 — l'assiette est déjà restreinte à la portion CONSTRUCTIBLE (familles U/AU, même
    # source zone_servie que Dossier/Gabarit) : le non-constructible (A/N) en est retiré AVANT reculs/PPR.
    aire_hors_zone_m2: float = 0.0         # part non constructible retirée de l'assiette (dessin, 2975)
    pct_constructible: Optional[float] = None   # part constructible de la parcelle (surface dessin)
    note_constructibilite: Optional[str] = None
    # ETUDE-REPRISE-1 — prescriptions du PLU (ER, EBC) retirées de la zone d'implantation, et leur source.
    prescriptions_retirees_m2: float = 0.0
    prescriptions_libelles: list = field(default_factory=list)
    prescriptions_geom: Optional[BaseGeometry] = None
    # ETUDE-REPRISE-1 (étape 2) — type de chaque arête de `autres_edges` ('side' latérale, 'rear' fond,
    # 'nonclass'), si elle est un côté du contour CADASTRAL (jamais une coupe interne posée en limite), et
    # les arêtes posées EN LIMITE (recul 0) pour une variante d'implantation (indices dans `autres_edges`).
    autres_types: list = field(default_factory=list)
    autres_cadastrales: list = field(default_factory=list)
    mitoyennes: tuple = ()
    inset_m: float = 0.0
    # ETUDE-REPRISE-2 (étape 4) — AUTRES morceaux constructibles (hors `zone_implantation`, le plus grand).
    zone_morceaux: tuple = ()
    # Décision du 30/11/2026 — recul retenu PAR limite sur voie (même ordre que `voie_edges`) et la largeur
    # mesurée de chaque voie avec son libellé ((largeur|None, libellé), …). Vide = recul unique de la règle.
    recul_voie_aretes: tuple = ()
    # ETUDE-REPRISE-3 (étape 6) — pour chaque limite de `autres_edges` : une construction voisine y est contiguë.
    limites_riveraines: tuple = ()
    largeurs_voie: tuple = ()
    ppr_rouge: Optional[BaseGeometry] = None      # interdiction, déduite de la zone
    ppr_bleue: Optional[BaseGeometry] = None       # prescription, signalée
    ppr_rouge_m2: float = 0.0
    ppr_bleue_m2: float = 0.0
    secteur_pdu: Optional[str] = None
    ppr_zones: list = field(default_factory=list)
    pente: Optional[dict] = None                   # dénivelé LiDAR (fait contextuel)
    # FAISA-REGLES-1 (D-003/E-057) — posé par le moteur : grille réduite (grande assiette) et/ou recherche
    # bornée par le budget de temps (résultat rendu dans la borne au lieu d'un 503). Dit au client.
    grille_reduite: bool = False
    grille_budget_atteint: bool = False
    # ETUDE-FIABLE-1 (LOT A) — état DÉTERMINISTE de la recherche (nombre de candidats examinés, prévu,
    # complétude, déclenchement du filet temps). Alimente l'état « recherche complète / partielle / non
    # aboutie » servi à l'écran et au PDF (identique sur toute machine à saisies égales).
    grille_candidats_prevus: int = 0
    grille_candidats_examines: int = 0
    grille_complete: bool = False
    grille_garde_fou_temps: bool = False
    constructible: Optional[BaseGeometry] = None
    aire_union_m2: Optional[float] = None
    ebc_hors_rouge_m2: float = 0.0
    reserve_hors_rouge_ebc_m2: float = 0.0
    ebc_union: Optional[BaseGeometry] = None  # avant découpe par le zonage

    @property
    def aire_nette_m2(self):
        return self.constructible.area if self.constructible is not None else self.aire_dessin_m2

    @property
    def ecart_contenance_dessin_m2(self) -> float:
        return self.contenance_totale_m2 - self.aire_dessin_m2

    @property
    def contraintes_presentes(self) -> list[str]:
        return [k for k, n in self.contraintes.items() if n > 0]


def _plus_grand_polygone(geom: BaseGeometry) -> Polygon:
    if isinstance(geom, MultiPolygon):
        return max(geom.geoms, key=lambda g: g.area)
    return geom


def _distances_voirie(session, edges: list, portee_m: float = 40.0) -> list:
    """ETUDE-REPRISE-4 (étape 11) — distance de chaque arête au plus proche axe de voirie carrossable (BD TOPO,
    hors sentiers/escaliers), None au-delà de `portee_m`. Sert à choisir le côté d'accès SUPPOSÉ."""
    from sqlalchemy import text
    out = []
    for g in edges:
        try:
            d = session.execute(text(
                "SELECT min(ST_Distance(v.geom_2975, ST_GeomFromText(:g, 2975))) FROM spatial_layers v "
                "WHERE v.kind='voirie' AND v.subtype NOT IN ('Sentier','Escalier') "
                "AND ST_DWithin(v.geom_2975, ST_GeomFromText(:g, 2975), :r)"), {"g": g.wkt, "r": portee_m}).scalar()
        except Exception:  # noqa: BLE001
            d = None
        out.append(round(float(d), 2) if d is not None else None)
    return out


def _contour_segments(poly: Polygon) -> list[LineString]:
    """RECETTE-4 — le contour extérieur découpé en segments (une arête = deux sommets consécutifs).
    Repli pour l'accès hypothétique quand aucune arête n'est servie par la classification."""
    try:
        cs = list(poly.exterior.coords)
    except Exception:  # noqa: BLE001 — géométrie dégénérée : pas de segment
        return []
    return [LineString([cs[i], cs[i + 1]]) for i in range(len(cs) - 1)
            if LineString([cs[i], cs[i + 1]]).length > 0.5]


def _ppr_par_couleur(session, aw: str):
    """(geom_interdite, geom_bleue) sur l'assiette.

    PPR-UNIQUE-1 — classification déléguée au module unique `labuse.ppr` (fonction SQL
    `labuse_ppr_couleur`). La géométrie « interdite » = rouge (INTERDICTION) ∪ code non classé
    (ex. le `subtype='i'` hérité de Saint-Philippe, 1 237 parcelles, NU-D-001) : on ne dessine
    JAMAIS dans une zone PPR dont la couleur n'est pas certaine. L'ancien classement par
    sous-chaîne « interdict »/« rouge » laissait `i` NI rouge NI bleu → zone jamais retranchée."""
    from ..ppr import lire_zones_interdites_wkt
    return lire_zones_interdites_wkt(session, aw)


def _intersections_plu(session, aw: str):
    from sqlalchemy import text

    # Le libellé PRÉCIS de la zone (UE, UB…) vit dans attrs->>'libelle' (1er token), PAS dans subtype
    # (qui ne porte que la FAMILLE « U »). On extrait donc le même token que zone_servie._TOK, sinon un
    # `zone_cible="UB"` ne pourrait jamais matcher (subtype='U') et le clip retomberait sur toute la
    # famille U — y compris UE où l'habitat est de fonction (bug d'assemblage L'Étang-Salé / La Possession).
    return session.execute(text(
        "SELECT labuse_zone_famille(subtype) AS fam, "
        "COALESCE(NULLIF(rtrim(split_part(btrim(attrs->>'libelle'), ' ', 1), ':'), ''), name) AS zone_lib, "
        "ST_AsText(ST_CollectionExtract(ST_MakeValid(ST_Intersection("
        "ST_MakeValid(geom_2975), ST_GeomFromText(:g,2975))), 3)) AS wkt "
        "FROM spatial_layers WHERE kind='plu_gpu_zone' "
        "AND ST_Intersects(geom_2975, ST_GeomFromText(:g,2975))"
    ), {"g": aw}).fetchall()


def _zone_constructible(session, aw: str, zone_cible: Optional[str] = None):
    """ETUDE-ZONE-1 — portion CONSTRUCTIBLE de l'assiette, déjà intersectée avec elle (2975).

    Source UNIQUE : les zones PLU `plu_gpu_zone` et la famille via `labuse_zone_famille(subtype)`,
    EXACTEMENT la même que `faisabilite.zone_servie.zone_dominante` (donc que le Dossier et le
    Gabarit). Constructible = familles U/AU (`FAMILLES_CONSTRUCTIBLES`) ; A/N (et « autre ») exclus.

    ETUDE-STATIONNEMENT-FIX-3 (LOT 2, assemblage) — `zone_cible` (ex. « UB ») restreint le DESSIN à la part
    de CETTE zone : sur un assemblage UE (habitat de fonction) + UB, l'implantation se trace sur UB, pas sur
    toute la famille U. Sans `zone_cible`, comportement historique (toute la part U/AU).

    Renvoie (geom_constructible | None, zonee) :
      - `zonee=False` quand AUCUNE zone PLU ne touche l'assiette (commune non zonée / RNU) : on NE
        clippe PAS (impossible de statuer sur la constructibilité → on garde l'assiette pleine) ;
      - `zonee=True` sinon ; `geom=None` si la zone PLU existe mais est entièrement A/N.
    """
    from labuse.faisabilite.zone_servie import FAMILLES_CONSTRUCTIBLES
    rows = _intersections_plu(session, aw)
    if not rows:
        return None, False
    _cible = str(zone_cible).strip().lower() if zone_cible else None
    cons_all, cons_cible, interdites = [], [], []
    for fam, zone_lib, wkt in rows:
        if fam in ("N", "A") and wkt:
            interdites.append(shp_wkt.loads(wkt))
        if fam not in FAMILLES_CONSTRUCTIBLES or not wkt:
            continue
        g = shp_wkt.loads(wkt)
        if g.is_empty:
            continue
        cons_all.append(g)
        if _cible is not None and str(zone_lib or "").strip().lower() == _cible:
            cons_cible.append(g)
    # Un secteur non localisé ne permet pas de reporter ses droits sur les autres.
    cons = cons_cible if _cible else cons_all
    geom = unary_union(cons) if cons else None
    if geom is not None and interdites:
        # Même une superposition U avec A ou N ne rend pas cette partie disponible.
        geom = assiette_nette(geom, *interdites)
    if geom is not None and not geom.is_valid:
        geom = geom.buffer(0)
    return (geom if (geom is not None and not geom.is_empty) else None), True


def _pente_lidar(session, parcelles: list[Parcelle]) -> Optional[dict]:
    """Profil sur le grand axe de la parcelle, avec les mêmes livraisons que les plans."""
    from sqlalchemy import text
    from labuse.faisabilite.profil_altimetrique import _n_points, stats_profil
    from .relief_terrain import charger as charger_relief

    parcelle = max(parcelles, key=lambda p: p.aire_dessin_m2)
    fond = charger_relief(session, parcelle.geom_2975)
    inconnu = {"disponible": False, "motif": "Profil incomplet dans les livraisons de relief de l’étude."}
    if fond is None:
        return inconnu
    wkt = session.execute(text("SELECT ST_AsText(ST_LongestLine(geom_2975, geom_2975)) "
                               "FROM parcels WHERE idu = :idu"), {"idu": parcelle.idu}).scalar()
    if not wkt:
        return inconnu
    axe = shp_wkt.loads(wkt)
    n = _n_points(axe.length)
    distances = [axe.length * i / (n - 1) for i in range(n)]
    altitudes = fond.lire([axe.interpolate(d) for d in distances])
    if None in altitudes:
        return inconnu
    stats = stats_profil([{"dist_m": d, "alt_m": z} for d, z in zip(distances, altitudes)])
    if not stats:
        return inconnu
    return {"disponible": True, "source": fond.libelle(),
            "denivele_m": round(stats["denivele_positif_m"] + stats["denivele_negatif_m"], 1),
            "pente_moyenne_pct": stats["pente_moyenne_pct"], "pente_max_pct": stats["pente_max_pct"]}


def charger(session, idus: list[str], *, recul_voie_m: float, recul_separative_m: float,
            inset_m: float = 0.0, avec_pente: bool = True, zone_cible: Optional[str] = None,
            recul_voie_par_largeur: Optional[dict] = None, perimetre_projet=None) -> Terrain:
    from sqlalchemy import text
    from labuse.gabarit.limites import classify_parcel_limits

    rows = session.execute(text(
        "SELECT id, idu, numero, commune, contenance_m2, ST_Area(geom_2975) AS aire, "
        "ST_AsText(geom_2975) AS wkt FROM parcels WHERE idu = ANY(:i) ORDER BY numero"
    ), {"i": idus}).mappings().all()
    if len(rows) != len(idus):
        trouves = {r["idu"] for r in rows}
        raise ValueError(f"parcelles introuvables : {[i for i in idus if i not in trouves]}")

    ids = [r["id"] for r in rows]
    commune = rows[0]["commune"]
    insee = idus[0][:5]
    parcelles = [Parcelle(idu=r["idu"], numero=r["numero"],
                          contenance_m2=float(r["contenance_m2"]) if r["contenance_m2"] is not None else None,
                          aire_dessin_m2=float(r["aire"]),
                          geom_2975=shp_wkt.loads(r["wkt"]) if r["wkt"] else None) for r in rows]

    aw = session.execute(text("SELECT ST_AsText(ST_Union(geom_2975)) FROM parcels WHERE id = ANY(:i)"),
                         {"i": ids}).scalar()
    union = shp_wkt.loads(aw)
    assiette = _plus_grand_polygone(union)
    # IMPLANTATION-4 (parcelles multiples) — l'assiette doit être d'UN SEUL TENANT. Contiguïté =
    # LIMITE PARTAGÉE avec tolérance 0,5 m (même seuil que la classification « voisin cadastré ≤ 0,5 m »).
    # Des parcelles qui se touchent s'unissent en UN Polygon ; si l'union est un MultiPolygon, on ferme
    # les micro-écarts ≤ 0,5 m (fermeture morphologique, coins conservés) : s'il reste PLUSIEURS morceaux,
    # les parcelles ne sont pas contiguës → on REFUSE (message clair, pas de génération) au lieu de garder
    # silencieusement le plus grand morceau (ancien `_plus_grand_polygone` qui masquait le trou).
    if len(parcelles) > 1 and isinstance(union, MultiPolygon):
        morceaux = [g for g in union.geoms if g.area > 1.0]   # on ignore les éclats < 1 m² (flottant)
        if len(morceaux) > 1:
            TOL = 0.5
            ferme = union.buffer(TOL / 2, join_style=2).buffer(-TOL / 2, join_style=2)
            restants = [g for g in getattr(ferme, "geoms", [ferme]) if g.area > 1.0]
            if len(restants) > 1:
                raise ValueError(
                    "parcelles non contiguës : les parcelles choisies ne partagent pas de limite "
                    "(tolérance 0,5 m) — l'assiette doit être d'un seul tenant. "
                    "Choisissez des parcelles mitoyennes.")
            assiette = _plus_grand_polygone(ferme)            # écart ≤ 0,5 m ponté → un seul tenant
    aire_dessin_pleine = float(assiette.area)
    contenance_pleine = sum((p.contenance_m2 or p.aire_dessin_m2) for p in parcelles)

    # ETUDE-ZONE-1 — DEUX usages de la constructibilité, qu'on ne MÉLANGE pas :
    #   • le CHIFFRE servi au client (surface constructible = `contenance_totale`) est LU de la source
    #     de zonage UNIQUE `zone_servie.zone_dominante` (part × contenance) — EXACTEMENT ce qu'affichent
    #     le Dossier (fiche §PLU) et le Gabarit (`api/gabarit.py` : contenance × pct_constructible) ;
    #     JAMAIS un recalcul géométrique sur le dessin (qui divergeait de 1-3 pts : « Dossier 45,6 % »
    #     vs « Gabarit 43 % »). Même nombre partout.
    #   • le DESSIN (assiette → zone d'implantation) est clippé GÉOMÉTRIQUEMENT à la portion U/AU pour
    #     ne rien implanter en A/N. Les limites (voie/séparative) restent classées sur le contour
    #     cadastral RÉEL (`aw`) : la coupure interne U↔A/N ne porte aucun recul.
    from labuse.faisabilite.zone_servie import zone_dominante as _zdom
    contenance_constructible = 0.0
    for p, pid in zip(parcelles, ids):
        base = p.contenance_m2 if p.contenance_m2 is not None else p.aire_dessin_m2
        pct = _zdom(session, pid).pct_constructible   # None si zone indéterminée (RNU) → on ne retranche rien
        contenance_constructible += base * (100.0 if pct is None else pct) / 100.0
    contenance_totale = contenance_constructible
    pct_c = (round(100.0 * contenance_constructible / contenance_pleine, 1)
             if contenance_pleine > 0 else None)
    aire_hors_zone = max(0.0, contenance_pleine - contenance_constructible)
    note_c = None
    if aire_hors_zone > 1.0:
        note_c = (f"Implantation limitée à la portion constructible (~{pct_c:g} % de la parcelle) ; "
                  f"{aire_hors_zone:.0f} m² en zone non constructible (A/N) exclus.")

    # Clip GÉOMÉTRIQUE de l'assiette (dessin) à la portion constructible. No-op si ~100 % U/AU :
    # l'intersection PostGIS, même pleine, perturberait les sommets au flottant → dérive des témoins `reel`.
    geom_c, zonee = _zone_constructible(session, aw, zone_cible=zone_cible)
    if perimetre_projet is not None:
        if not zonee:
            geom_c = perimetre_projet
        elif geom_c is not None:
            geom_c = geom_c.intersection(perimetre_projet)
        zonee = True
    if zonee and geom_c is None:                # zone PLU connue mais 100 % A/N → rien de constructible
        assiette = Polygon()
    elif zonee and geom_c is not None:
        full_c = assiette.intersection(geom_c)
        if perimetre_projet is not None or not geom_c.covers(assiette) and assiette.difference(geom_c).area > 1e-8:
            assiette = _plus_grand_polygone(full_c)  # frame d'implantation = plus grand morceau constructible
    aire_dessin = float(assiette.area)
    if perimetre_projet is not None and aire_dessin_pleine > 0:
        # Même fraction cadastrale que le dessin réellement retenu pour la division.
        contenance_totale = sum(
            (p.contenance_m2 or p.aire_dessin_m2) * p.geom_2975.intersection(assiette).area / p.aire_dessin_m2
            for p in parcelles if p.geom_2975 is not None and p.aire_dessin_m2 > 0
        )
        aire_hors_zone = max(0.0, contenance_pleine - contenance_totale)
        pct_c = round(100 * contenance_totale / contenance_pleine, 1) if contenance_pleine else None
        note_c = (f"{aire_hors_zone:.0f} m² hors du périmètre résidentiel étudié."
                  if aire_hors_zone > 1 else None)

    # ETUDE-REPRISE-3 (étape 5) — référence cadastrale = l'UNION des parcelles de l'assiette (`aw`).
    # ETUDE-REPRISE-4 (étape 11) — une parcelle de voirie (allée cadastrée) n'est plus perdue parce qu'un
    # bâtiment riverain la touche d'un bord (0 m² de recouvrement) : option de la fonction partagée, Étude seule.
    res = classify_parcel_limits(session, ids[0], sub_geom_wkt=aw, cadastre_wkt=aw if len(ids) > 1 else None,
                                 bati_contact_tolere=True)
    voie_edges, autres_edges, autres_types, autres_cad = [], [], [], []
    for e in (res.edges if res else []):
        if e.type == "voie":
            voie_edges.append(e.geom)
        else:
            autres_edges.append(e.geom)
            autres_types.append(e.type)
            autres_cad.append(bool(getattr(e, "cadastrale", True)))
    # ETUDE-REPRISE-3 (étape 5) — une LIMITE séparative est un côté droit partagé avec UNE parcelle voisine
    # (MOTEUR-VERITE-FIX-4) : les segments consécutifs, alignés, de même nature et bordant le MÊME voisin sont
    # une seule limite (le cadastre la découpe à chaque sommet ; ces morceaux étaient pris pour autant de
    # petites limites, jamais posables en mitoyenneté).
    _vois = [voisin_principal(session, g, idus) for g in autres_edges]
    autres_edges, autres_types, autres_cad = fusionner_limites(autres_edges, autres_types, autres_cad, _vois)
    has_voie = bool(res and res.has_voie)
    # ETUDE-REPRISE-3 (étape 6) — limite « accueillant une construction riveraine contiguë » : un bâtiment de la
    # couche bâti (hors assiette) à moins de 0,5 m de la limite, sur au moins 2 m de long.
    limites_riveraines = tuple(_bati_riverain(session, g, aw) for g in autres_edges)
    note = None
    if res and res.non_classees:
        note = ("arêtes non qualifiées (ni voie ni voisin cadastré ≤ 0,5 m), traitées en recul "
                "séparatif : " + " ; ".join(res.non_classees))
    # RECETTE-4 — aucune limite classée « voie » : on ne stoppe PLUS l'étude. On promeut l'arête la plus
    # longue (frontage le plus probable) en ACCÈS HYPOTHÉTIQUE pour que l'implantation se trace, et on
    # signale « accès à confirmer » (verdict + PDF). `has_voie` reste False (l'accès n'est pas établi).
    voie_hypothese = False
    if not has_voie:
        # ETUDE-REPRISE-4 (étape 11) — sans voie, la classification rend souvent TOUT le contour comme une seule
        # limite (DH 232 : un « fond » de 175,7 m) ; la promouvoir en voie supposée appliquait le recul de voie
        # partout et ne laissait aucune séparative. On découpe donc le contour en CÔTÉS (segments consécutifs
        # alignés bordant le même voisin, règle FIX-4) et on suppose l'accès sur UN côté : le plus proche d'un
        # axe de voirie (BD TOPO, ≤ 40 m), à défaut le plus long. Les autres côtés gardent le type rendu par la
        # classification (prudent : le fond n'est jamais moins exigeant qu'une latérale).
        _perim = assiette.exterior.length if hasattr(assiette, "exterior") else 0.0
        if len(autres_edges) == 1 and _perim and autres_edges[0].length >= 0.9 * _perim:
            _t0 = autres_types[0] if autres_types else "rear"
            _segs = _contour_segments(assiette)
            _vs = [voisin_principal(session, g, idus) for g in _segs]
            autres_edges, autres_types, autres_cad = fusionner_limites(
                _segs, [_t0] * len(_segs), [True] * len(_segs), _vs)
            limites_riveraines = tuple(_bati_riverain(session, g, aw) for g in autres_edges)
        candidats_arete = autres_edges or _contour_segments(assiette)
        if candidats_arete:
            _d_route = _distances_voirie(session, candidats_arete)
            if any(d is not None for d in _d_route):
                arete = min((g for g, d in zip(candidats_arete, _d_route) if d is not None),
                            key=lambda g: (_d_route[candidats_arete.index(g)], -g.length))
            else:
                arete = max(candidats_arete, key=lambda g: g.length)
            voie_edges = [arete]
            _k = [i for i, g in enumerate(autres_edges) if g is not arete]
            autres_types = [autres_types[i] for i in _k] if len(autres_types) == len(autres_edges) else []
            autres_cad = [autres_cad[i] for i in _k] if len(autres_cad) == len(autres_edges) else []
            if len(limites_riveraines) == len(autres_edges):
                limites_riveraines = tuple(limites_riveraines[i] for i in _k)
            autres_edges = [autres_edges[i] for i in _k]
            voie_hypothese = True
            _da = _d_route[candidats_arete.index(arete)] if candidats_arete and arete in candidats_arete else None
            _ou = (f"le côté le plus proche d'une voirie (à {str(_da).replace('.', ',')} m)" if _da is not None
                   else "l'arête la plus longue")
            note = ((note + " · " if note else "")
                    + f"aucune limite classée « voie » : accès supposé sur {_ou} — à confirmer")

    # zone = assiette − reculs (voie 4 m, séparative 3 m sur tout le reste) − PPR rouge
    # Décision du 30/11/2026 — recul PAR limite sur voie selon la largeur réelle mesurée (table du règlement).
    from labuse.plu.largeur_voie import reculs_par_arete
    _rpa = reculs_par_arete(session, None if voie_hypothese else recul_voie_par_largeur, recul_voie_m,
                            voie_edges, idus)
    recul_voie_aretes = tuple(float(r if r is not None else recul_voie_m) for r, _l, _t in _rpa)
    largeurs_voie = tuple((lg, lib) for _r, lg, lib in _rpa)
    bufs = [g.buffer(r) for g, r in zip(voie_edges, recul_voie_aretes)] + \
           [g.buffer(recul_separative_m) for g in autres_edges]
    zone = assiette.difference(unary_union(bufs)) if bufs else assiette

    from .ppr_diagnostic import lire_zones
    ppr_zones = lire_zones(session, assiette)
    ppr_rouge, ppr_bleue = _ppr_par_couleur(session, aw)
    # ETUDE-REPRISE-1 (parcours 12) — PPR DÉCOUPÉ à l'assiette : surfaces citées, bilan et dessin ne portent
    # plus la part du polygone PPR située hors du terrain.
    ppr_rouge = ppr_rouge.intersection(assiette) if (ppr_rouge is not None and not ppr_rouge.is_empty) else ppr_rouge
    ppr_bleue = ppr_bleue.intersection(assiette) if (ppr_bleue is not None and not ppr_bleue.is_empty) else ppr_bleue
    if ppr_rouge is not None and not ppr_rouge.is_empty:
        zone = zone.difference(ppr_rouge)
    presc = prescriptions_plu(session, commune, aw)
    if presc["geom"] is not None:
        presc["geom"] = presc["geom"].intersection(assiette)
        presc["m2"] = round(presc["geom"].area, 1)
        zone = zone.difference(presc["geom"])
    hors_rouge = assiette_nette(assiette, ppr_rouge)
    hors_ebc = assiette_nette(hors_rouge, *presc.get("surfaces", {}).get("ebc", []))
    constructible = assiette_nette(hors_ebc, presc["geom"])
    # ETUDE-REPRISE-2 (étape 4) — les AUTRES morceaux constructibles sont gardés (au lieu d'être jetés).
    zone_morceaux = tuple(morceaux_utiles(zone.buffer(-inset_m) if (inset_m > 0 and not zone.is_empty) else zone))
    zone = _plus_grand_polygone(zone)
    if inset_m > 0 and not zone.is_empty:
        zone = _plus_grand_polygone(zone.buffer(-inset_m))

    contraintes = {}
    for kind in _CONTRAINTES:
        n = session.execute(text(
            "SELECT count(*) FROM spatial_layers WHERE kind = :k "
            "AND ST_Intersects(geom_2975, ST_GeomFromText(:g, 2975))"
        ), {"k": kind, "g": aw}).scalar()
        contraintes[kind] = int(n or 0)
    contraintes["emplacement_reserve"] = max(contraintes.get("emplacement_reserve", 0), presc["emplacement_reserve"])
    contraintes["ebc"] = max(contraintes.get("ebc", 0), presc["ebc"])
    contraintes["prescriptions_non_chargees"] = 0 if presc["chargees"] else 1
    contraintes["ppr_rouge"] = 1 if (ppr_rouge is not None and not ppr_rouge.is_empty) else 0
    contraintes["ppr_bleue"] = 1 if (ppr_bleue is not None and not ppr_bleue.is_empty) else 0
    # ETUDE-STATIONNEMENT-FIX-4 (LOT 2) — COUVERTURE par un inventaire de ZONE HUMIDE : CÂBLÉE dans le terrain
    # (donc disponible AVANT le verdict), pour qu'une zone humide couvrant l'assiette fasse basculer l'étude en
    # « À compléter » (AD0887 : inventaire « La Grande Ferme » sur toute l'assiette). % de l'assiette couvert.
    _zh = session.execute(text(
        "SELECT COALESCE(round((100*ST_Area(ST_Intersection("
        " ST_MakeValid(ST_Union(geom_2975)), ST_GeomFromText(:g,2975)))"
        " /NULLIF(ST_Area(ST_GeomFromText(:g,2975)),0))::numeric),0) FROM spatial_layers "
        "WHERE kind='zone_humide' AND ST_Intersects(geom_2975, ST_GeomFromText(:g,2975))"
    ), {"g": aw}).scalar()
    contraintes["zone_humide_pct"] = int(_zh or 0)

    pente = _pente_lidar(session, parcelles) if avec_pente else None

    return Terrain(
        insee=insee, commune=commune, parcelles=parcelles,
        aire_union_m2=union.area,
        ebc_union=unary_union(presc.get("surfaces", {}).get("ebc", [])),
        ebc_hors_rouge_m2=max(0.0, hors_rouge.area - hors_ebc.area),
        reserve_hors_rouge_ebc_m2=max(0.0, hors_ebc.area - constructible.area),
        assiette=assiette, constructible=constructible, contenance_totale_m2=contenance_totale, aire_dessin_m2=aire_dessin,
        zone_implantation=zone, aire_zone_m2=float(zone.area), zone_morceaux=zone_morceaux,
        recul_voie_aretes=recul_voie_aretes, largeurs_voie=largeurs_voie, limites_riveraines=limites_riveraines,
        voie_edges=voie_edges, autres_edges=autres_edges, has_voie=has_voie, note_limites=note,
        voie_hypothese=voie_hypothese,
        contraintes=contraintes,
        aire_hors_zone_m2=round(aire_hors_zone, 1), pct_constructible=pct_c,
        note_constructibilite=note_c,
        ppr_rouge=ppr_rouge, ppr_bleue=ppr_bleue, ppr_zones=ppr_zones,
        prescriptions_retirees_m2=presc["m2"], prescriptions_libelles=presc["libelles"],
        prescriptions_geom=presc["geom"],
        autres_types=autres_types, autres_cadastrales=autres_cad, inset_m=inset_m,
        ppr_rouge_m2=round(ppr_rouge.area, 1) if (ppr_rouge is not None and not ppr_rouge.is_empty) else 0.0,
        ppr_bleue_m2=round(ppr_bleue.area, 1) if (ppr_bleue is not None and not ppr_bleue.is_empty) else 0.0,
        pente=pente,
    )
