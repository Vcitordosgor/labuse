"""Comparer des ventes identifiées. Les points mesurent la ressemblance descriptive.
Le calcul de prix ne lit que les critères soumis au banc temporel.
"""

from __future__ import annotations

import math
import statistics
from datetime import date
from ..tz import today_reunion

from sqlalchemy import text

from ..marche_dvf_commune import ACTE_TERRAIN_NU_CTE

# (libellé, poids, échelle où la ressemblance tombe de moitié, mode)
# Chaque élément apporte 0..poids. Un manque reste explicite, sans bonus.
REGLES = {
    "terrain": [
        ("surface", "Surface du terrain (m²)", 27, 1, "ratio"),
        ("distance", "Distance entre parcelles (m)", 15, 700, "distance"),
        ("date", "Ancienneté de la vente (années)", 8, 3, "distance"),
        ("quartier", "Quartier INSEE", 8, 1, "identique"),
        ("zone", "Zone PLU cartographiée", 9, 1, "identique"),
        ("pente", "Pente moyenne (°)", 7, 5, "ecart"),
        ("largeur", "Largeur inscriptible (m)", 5, 6, "ecart"),
        ("forme", "Compacité du contour (0 à 1)", 4, 0.15, "ecart"),
        ("altitude", "Altitude médiane (m)", 4, 100, "ecart"),
        ("versant", "Orientation de la pente (° depuis le nord)", 3, 60, "angle"),
        ("replat", "Plus grand replat contigu (m²)", 6, 1, "ratio"),
        ("recul_replat", "Distance replat–bord côté voie (m)", 4, 12, "ecart"),
    ],
    "maison": [
        ("surface", "Surface habitable (m²)", 40, 1, "ratio"),
        ("terrain", "Terrain (m²)", 25, 1, "ratio"),
        ("distance", "Distance entre parcelles (m)", 25, 900, "distance"),
        ("date", "Ancienneté de la vente (années)", 10, 4, "distance"),
    ],
    "appartement": [
        ("surface", "Surface habitable (m²)", 45, 1, "ratio"),
        ("pieces", "Pièces", 20, 1, "ecart"),
        ("distance", "Distance entre parcelles (m)", 25, 500, "distance"),
        ("date", "Ancienneté de la vente (années)", 10, 2, "distance"),
    ],
}
PRIX_TERRAIN = {"surface", "distance", "date"}


def comparer(sujet, vente, type_bien, au, criteres=None):
    lignes = []
    for cle, nom, poids, echelle, mode in REGLES[type_bien]:
        if criteres is not None and cle not in criteres:
            continue
        a, b = sujet.get(cle), vente.get(cle)
        if cle == "date":
            a, b = 0, round((au - vente["jour"]).days / 365.25, 2)
        elif cle == "distance":
            a = 0
        coefficient = None
        if a is not None and b is not None:
            if mode == "identique":
                coefficient = float(a == b)
            elif mode == "ratio":
                if min(a, b) > 0:
                    coefficient = min(a, b) / max(a, b)
                elif a == b == 0:
                    coefficient = 1
                else:
                    coefficient = 0
            else:
                delta = abs(a - b)
                if mode == "angle":
                    delta = min(delta, 360 - delta)
                coefficient = 0.5 ** (delta / echelle)
        points = round(poids * coefficient, 2) if coefficient is not None else None
        lignes.append(dict(cle=cle, nom=nom, sujet=a, vente=b, poids=poids, points=points))
    connus = [ligne for ligne in lignes if ligne["points"] is not None]
    ecarts = [ligne for ligne in connus if ligne["cle"] not in ("distance", "date") and ligne["points"] < ligne["poids"]]
    principale = max(ecarts, key=lambda ligne: ligne["poids"] - ligne["points"], default=None)
    return dict(
        score=round(sum(ligne["points"] for ligne in connus), 2),
        documente=sum(ligne["poids"] for ligne in connus),
        criteres=lignes,
        difference=principale["nom"] if principale else None,
    )


# Un acte, une seule parcelle, aucun bâti, usage « terrain à bâtir » explicite.
# Le rayon de 3 km et la période de quatre ans sont toujours indiqués au lecteur.
VENTES = (
    """
WITH sujet AS (SELECT geom_2975 g, commune FROM parcels WHERE idu=:idu),
voisins AS MATERIALIZED (
 SELECT p.idu, ST_Distance(p.geom_2975,s.g) AS distance FROM parcels p, sujet s
 WHERE p.commune=s.commune AND p.idu<>:idu AND ST_DWithin(p.geom_2975,s.g,3000)
), """
    + ACTE_TERRAIN_NU_CTE
    + """,
usage AS (
 SELECT id_mutation, min(id_parcelle) idu FROM dvf_mutations_parcelle
 WHERE date_mutation BETWEEN :debut AND :fin
 GROUP BY id_mutation
 HAVING count(DISTINCT id_parcelle)=1
 AND (bool_and(nature_mutation='Vente terrain à bâtir') OR
      bool_and(coalesce(nature_culture,'') IN ('terrains a bâtir','terrains à bâtir')))
)
SELECT a.id_mutation mid, u.idu, a.d0 jour, a.terr_tot surface, a.val prix,
       v.distance, d.adresse lieu
FROM acte_nu a JOIN usage u USING(id_mutation) JOIN voisins v ON u.idu=v.idu
LEFT JOIN dvf_mutation_detail d ON d.id_mutation=a.id_mutation AND d.id_parcelle=u.idu
WHERE a.val>0 AND a.terr_tot>0 AND a.val/a.terr_tot BETWEEN 50 AND 20000
ORDER BY a.d0,a.id_mutation
"""
)

PROFILS = """
SELECT p.idu, coalesce(p.contenance_m2,p.surface_m2) surface,
       round(g.largeur_inscriptible_m,1)::float largeur, g.polsby_popper::float forme,
       round(t.pente_moy_deg::numeric,1)::float pente, z.zone_lib AS zone, i.name quartier,
       ST_AsBinary(p.geom_2975) geom, ST_AsBinary(v.geom_2975) voie
FROM parcels p LEFT JOIN parcel_geometrie g ON g.parcel_id=p.id
LEFT JOIN parcel_terrain t ON t.idu=p.idu LEFT JOIN parcel_zone_plu z ON z.idu=p.idu
LEFT JOIN LATERAL (SELECT name FROM spatial_layers WHERE kind='iris_insee'
 AND ST_Covers(geom, ST_PointOnSurface(p.geom)) ORDER BY subtype LIMIT 1) i ON true
LEFT JOIN LATERAL (SELECT geom_2975 FROM spatial_layers WHERE kind='voirie'
 AND ST_DWithin(geom_2975,p.geom_2975,15) ORDER BY geom_2975 <-> p.geom_2975,id LIMIT 1) v ON true
WHERE p.idu=ANY(:ids)
"""


def profil_relief(geom, voie, fond, enveloppe=None):
    """Mesure topographique actuelle sur pixels natifs intégralement documentés.
    Connexité par un côté. Le seuil descriptif de 12° ne vaut pas autorisation de construire.
    """
    import numpy as np
    from rasterio.features import geometry_mask, shapes
    from rasterio.transform import from_origin
    from shapely.geometry import shape

    transform = from_origin(fond.ox, fond.oy, fond.pas, fond.pas)
    if min(fond.a.shape) < 3:
        return {}
    xmin, ymin, xmax, ymax = geom.bounds
    height, width = fond.a.shape
    if xmin < fond.ox or xmax > fond.ox + width * fond.pas or ymax > fond.oy or ymin < fond.oy - height * fond.pas:
        return {}
    inside = geometry_mask([geom], fond.a.shape, transform=transform, invert=True)
    gy, gx = np.gradient(fond.a, fond.pas)
    valid = inside & np.isfinite(gx) & np.isfinite(gy) & np.isfinite(fond.a)
    if valid.sum() < 4 or valid.sum() != inside.sum():
        return {}
    dzx, dzy = float(np.mean(gx[valid])), float(np.mean(gy[valid]))
    angle = round(math.degrees(math.atan2(-dzx, dzy)) % 360) % 360
    replat = valid & (np.hypot(gx, gy) <= math.tan(math.radians(12)))
    patches = [
        shape(poly).intersection(geom)
        for poly, _ in shapes(replat.astype("uint8"), mask=replat, transform=transform, connectivity=4)
    ]
    patches = [g for p in patches for g in getattr(p, "geoms", [p]) if g.geom_type == "Polygon" and not g.is_empty]
    if enveloppe is not None:
        # L’intersection peut couper un replat en plusieurs morceaux : mesurer un seul tenant.
        fragments = [p.intersection(enveloppe) for p in patches]
        patches = [
            g for f in fragments for g in getattr(f, "geoms", [f]) if g.geom_type == "Polygon" and not g.is_empty
        ]
    best = max(patches, key=lambda p: p.area, default=None)
    res = dict(
        altitude=round(float(np.median(fond.a[valid]))),
        versant=angle if math.hypot(dzx, dzy) >= 0.05 else None,
        replat=round(best.area) if best is not None else 0,
        maille=fond.pas,
    )
    if voie is not None and best is not None:
        # Bord voisin de l'axe cartographié ; ni portail, ni droit de passage.
        bord = geom.boundary.intersection(voie.buffer(geom.distance(voie) + 1.5))
        if not bord.is_empty:
            res["recul_replat"] = round(best.distance(bord), 1)
            res["bord_voie"] = round(bord.length, 1)
            if enveloppe is not None:
                # Corridor géométrique continu jusqu'au replat ; obstacles et servitudes à vérifier.
                res["passage_3m"] = passage_possible(geom, bord, best, 3)
                res["passage_5m"] = passage_possible(geom, bord, best, 5)
    return res


def passage_possible(geom, bord, destination, largeur):
    rayon = largeur / 2
    interieur = geom.buffer(-rayon)
    return any(
        g.distance(bord) <= rayon + 0.05 and g.intersects(destination)
        for g in getattr(interieur, "geoms", [interieur])
        if not g.is_empty
    )


def profils(db, ids, enveloppe=None):
    from shapely import wkb

    from ..config import get_settings
    from ..gabarit.scene import _lire_fond_local, charger_surface

    out = {}
    for row in db.execute(text(PROFILS), {"ids": list(set(ids))}).mappings():
        r = dict(row)
        raw, voie = r.pop("geom"), r.pop("voie")
        geom = wkb.loads(bytes(raw)) if raw else None
        if geom is not None and geom.is_valid and not geom.is_empty:
            x, y, X, Y = geom.bounds
            if (X - x + 8) * (Y - y + 8) <= 400000:
                fond = charger_surface(x, y, X, Y, marge=10)
                if fond is None:
                    fond = _lire_fond_local(get_settings().mnt5m_file, 5, x, y, X, Y, 10)
                if fond is not None:
                    r.update(profil_relief(geom, wkb.loads(bytes(voie)) if voie else None, fond, enveloppe))
        out[r["idu"]] = r
    return out


def ordonner(sujet, ventes, type_bien, au, criteres=None):
    lignes = [{**v, **comparer(sujet, v, type_bien, au, criteres)} for v in ventes]
    return sorted(lignes, key=lambda v: (-v["score"], v["distance"], v["mid"]))


def prix_terrain(sujet, ventes, au, criteres=PRIX_TERRAIN):
    """Médiane des huit meilleurs profils documentés, au moins trois actes."""
    refs = ordonner(sujet, ventes, "terrain", au, criteres)[:8]
    prix = sorted(v["prix"] / v["surface"] for v in refs)
    return (statistics.median(prix) if len(prix) >= 3 else None), refs


def debut_fenetre(au):
    return date(au.year - 4, au.month, min(au.day, 28) if au.month == 2 and au.day == 29 else au.day)


def miroir_terrain(db, idu, exclusions, au=None):
    au = au or today_reunion()
    debut = debut_fenetre(au)
    ventes = [dict(r) for r in db.execute(text(VENTES), dict(idu=idu, debut=debut, fin=au)).mappings()]
    fiches = profils(db, [idu] + [v["idu"] for v in ventes])
    sujet = fiches.get(idu, {})
    ventes = [{**fiches.get(v["idu"], {}), **v} for v in ventes]
    actives = [v for v in ventes if v["mid"] not in exclusions]
    classes = ordonner(sujet, actives, "terrain", au)
    med, refs = prix_terrain(sujet, actives, au)
    # Profil strict défini explicitement. Les inconnus ne sont jamais comptés comme correspondances.
    exact = 0
    incomplets = 0
    for v in actives:
        if any(sujet.get(k) is None or v.get(k) is None for k in ("quartier", "zone", "pente", "surface")):
            incomplets += 1
        elif (
            v["quartier"] == sujet["quartier"]
            and v["zone"] == sujet["zone"]
            and abs(v["pente"] - sujet["pente"]) <= 3
            and 0.8 * sujet["surface"] <= v["surface"] <= 1.25 * sujet["surface"]
        ):
            exact += 1
    return dict(
        sujet=sujet,
        top=classes[:3],
        total=len(ventes),
        actives=len(actives),
        proches=exact,
        incomplets=incomplets,
        debut=debut,
        fin=au,
        median=med,
        refs=refs,
        retirees=[v for v in ventes if v["mid"] in exclusions],
    )


def implantation(db, idu):
    from shapely import wkb

    from ..api.gabarit import gabarit_detail
    from ..gabarit.scene import _geom_2975
    from ..ingestion.dfi import filiation_parcelle
    from ..ppr import date_approbation_commune, lire_zones_interdites_wkt

    carto = (
        db.execute(
            text("""
        SELECT ST_AsBinary(p.geom_2975) AS contour,
          (SELECT string_agg(DISTINCT b.name, ', ' ORDER BY b.name)
           FROM spatial_layers b WHERE b.kind='bruit_route'
           AND ST_Intersects(b.geom_2975,p.geom_2975)) AS bruit
        FROM parcels p WHERE p.idu=:idu
    """),
            {"idu": idu},
        )
        .mappings()
        .first()
    )
    contexte = {}
    if carto and carto["contour"]:
        contour = wkb.loads(bytes(carto["contour"]))
        contexte["bruit"] = carto["bruit"]
        contexte["ppr_date"] = date_approbation_commune(db, idu[:5])
        if contour.area and contexte["ppr_date"]:
            rouge, bleu = lire_zones_interdites_wkt(db, contour.wkt)
            for cle, zone in [("ppr_interdit_pct", rouge), ("ppr_bleu_pct", bleu)]:
                contexte[cle] = round(100 * zone.area / contour.area, 1) if zone is not None else 0
    if db.execute(text("SELECT to_regclass('dfi_filiation') IS NOT NULL")).scalar():
        contexte["filiation"] = filiation_parcelle(db, idu)
    from fastapi import HTTPException

    try:
        resultat = gabarit_detail(idu, db=db)
    except HTTPException as exc:
        if exc.status_code not in (404, 422):
            raise
        return {**contexte, "motif": "Enveloppe réglementaire à confirmer."}
    enveloppe = _geom_2975(resultat.zoneImplantationGeoJSON)
    if resultat.status != "ok" or enveloppe is None or enveloppe.is_empty:
        return {**contexte, "motif": resultat.message or "Enveloppe réglementaire à confirmer."}
    morceaux = [g for g in getattr(enveloppe, "geoms", [enveloppe]) if g.geom_type == "Polygon"]
    if not morceaux:
        return {**contexte, "motif": "Enveloppe réglementaire à confirmer."}
    profil = profils(db, [idu], enveloppe).get(idu, {})
    return {
        **contexte,
        "tenant": round(max(g.area for g in morceaux)),
        "replat": profil.get("replat"),
        "maille": profil.get("maille"),
        "distance": profil.get("recul_replat"),
        "bord": profil.get("bord_voie"),
        "passage_3m": profil.get("passage_3m"),
        "passage_5m": profil.get("passage_5m"),
    }
