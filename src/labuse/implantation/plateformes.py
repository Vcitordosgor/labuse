"""Calage de principe par corps de bâtiment sur le MNT local. Altitudes en mètres."""
from __future__ import annotations

import logging
from contextlib import nullcontext
import time
from math import ceil, floor, isfinite
from statistics import median

from shapely.geometry import MultiPoint, Point, LineString
from shapely.ops import unary_union
from sqlalchemy import text


class CotesEtude:
    """Réutiliser les mesures réussies entre variantes du même calcul uniquement."""

    def __init__(self, session, ressources=None, *, grille_requise=False):
        self.grille_requise = grille_requise
        self.session = session
        self.ressources = ressources
        self.client = None
        self.fond = None
        self.mesures = {}
        self.lacunes = 0

    def connexion_ign(self):
        import httpx

        if self.client is not None:
            return nullcontext(self.client)
        client = httpx.Client(timeout=6, headers={"User-Agent": "labuse/1.0"})
        if self.ressources is None:
            return client
        self.client = self.ressources.enter_context(client)
        return nullcontext(self.client)

    def lire(self, points):
        cles = [p.wkb for p in points]
        inconnus = {k: p for k, p in zip(cles, points) if k not in self.mesures}
        if inconnus and (self.fond is not None or not self.grille_requise):
            points_a_lire = list(inconnus.values())
            zs = self.fond.lire(points_a_lire) if self.fond is not None else _lire_source(self, points_a_lire)
            if len(zs) == len(inconnus):
                self.mesures.update({k: z for k, z in zip(inconnus, zs) if z is not None})
        resultat = [self.mesures.get(k) for k in cles]
        self.lacunes += resultat.count(None)
        return resultat


def _lire(session, points):
    if isinstance(session, CotesEtude):
        return session.lire(points)
    return _lire_source(session, points)


def _lire_source(session, points):
    """Un appel pour toute la série. Ne jamais substituer zéro à une lacune du raster."""
    cache = session if isinstance(session, CotesEtude) else CotesEtude(session)
    session = cache.session
    if not points or session is None:
        return []
    try:
        with session.begin_nested():
            rows = session.execute(text("""
              WITH pts AS (
                SELECT (p).path[1] AS i, (p).geom AS pt
                FROM ST_DumpPoints(ST_GeomFromText(:points, 2975)) AS p)
              SELECT i, (SELECT ST_Value(r.rast, pts.pt) AS z FROM rgealti_mnt_5m r
                         WHERE ST_Intersects(r.rast, pts.pt)
                         ORDER BY z DESC NULLS LAST LIMIT 1)
              FROM pts ORDER BY i
            """), {"points": MultiPoint(points).wkt}).all()
    except Exception:
        logging.getLogger(__name__).warning("Lecture des cotes du terrain impossible", exc_info=True)
        return []
    valeurs = [float(z) if z is not None and isfinite(z) and z > -1000 else None for _, z in rows]
    if None in valeurs and len(valeurs) == len(points):
        # Même repli RGE ALTI que la coupe. Refuser toute réponse désalignée.
        import httpx
        from labuse.geo import _transformer_2975_to_4326
        from labuse.connectors.rge_alti import fetch_elevations
        projection = _transformer_2975_to_4326()
        indices = [i for i, z in enumerate(valeurs) if z is None]
        coords = [projection.transform(points[i].x, points[i].y) for i in indices]
        with cache.connexion_ign() as client:
            for tentative in range(2):
                try:
                    alts = fetch_elevations(coords, client=client)
                    if len(alts) != len(indices):
                        raise ValueError("Nombre de cotes incohérent")
                    for i, z in zip(indices, alts):
                        if z is not None and isfinite(float(z)) and float(z) > -1000:
                            valeurs[i] = float(z)
                    break
                except (httpx.HTTPError, ValueError, TypeError, KeyError) as exc:
                    code = getattr(getattr(exc, "response", None), "status_code", None)
                    if not tentative and (code is None or code == 429 or code >= 500):
                        time.sleep(1.2)
                        continue
                    logging.getLogger(__name__).warning("Profil de projet IGN indisponible (%s)",
                                                        code or type(exc).__name__)
                    break
    return valeurs


def _points(g):
    # Sommets, bord tous les 5 m au plus, puis intérieur sur une maille de 5 m.
    for p in getattr(g, "geoms", [g]):
        if p.geom_type != "Polygon" or p.is_empty:
            continue
        coords = list(p.exterior.coords)
        for u, v in zip(coords, coords[1:]):
            ligne = LineString([u, v])
            n = max(1, ceil(ligne.length / 5))
            for i in range(n):
                yield ligne.interpolate(i/n, normalized=True)
        yield p.representative_point()
        x0, y0, x1, y1 = p.bounds
        for i in range(ceil((x1-x0)/5)):
            for j in range(ceil((y1-y0)/5)):
                q = Point(x0+2.5+5*i, y0+2.5+5*j)
                if p.contains(q):
                    yield q


def caler(session, scene):
    """Une cote commune aux corps jointifs, minimisant la somme des écarts absolus aux points lus."""
    groupes = []
    for o in scene.of("batiment_emprise"):
        if not o.ref or o.geom_world is None:
            return {}
        refs, g = {o.ref}, o.geom_world
        for i in reversed(range(len(groupes))):
            voisins, voisin = groupes[i]
            if refs & voisins or g.distance(voisin) < 0.01:
                groupes.pop(i)
                refs.update(voisins)
                g = unary_union([g, voisin])
        groupes.append((refs, g))
    fond = getattr(session, "fond", None)
    if fond is not None:
        series_z = [(refs, fond.sous_emprise(g)) for refs, g in groupes]
    else:
        series = [(refs, list(_points(g))) for refs, g in groupes]
        points = [p for _, pts in series for p in pts]
        if not points or len(points) > 4000:
            return {}
        valeurs = _lire(session, points)
        if len(valeurs) != len(points):
            return {}
        series_z = []
        i = 0
        for refs, pts in series:
            series_z.append((refs, valeurs[i:i+len(pts)]))
            i += len(pts)
    resultat = {}
    for refs, zs in series_z:
        if not zs or None in zs:
            continue
        bas, haut = min(zs), max(zs)
        for ref in refs:
            resultat[ref] = {"min_m": floor(bas*100)/100, "max_m": ceil(haut*100)/100,
                             "rdc_m": round(median(zs), 2), "points": len(zs)}
    return resultat


def profil_rampe(session, scene, rampe):
    """Relief sur l'axe du passage. Le seuil oblique reste à plat dans l'hypothèse."""
    p, q, r, s = list(scene.frame.to_world(rampe).exterior.coords)[:4]
    axe = LineString([LineString([p, q]).centroid, LineString([r, s]).centroid])
    n = max(2, ceil(axe.length/5))
    pts = [axe.interpolate(i/n, normalized=True) for i in range(n+1)]
    zs = _lire(session, pts)
    if len(zs) != len(pts) or None in zs:
        return []
    return [[round(i*axe.length/n, 2), round(z, 2)] for i, z in enumerate(zs)]


def controler_calage(scenario):
    """Remplacer l'estimation de recherche par les cotes du plan retenu avant publication."""
    from .controles import A_CONFIRMER, ControleReg, egout_m

    cotes = scenario.scene.plateformes
    # Le test de hauteur sur plan horizontal ne suffit jamais à valider
    # la hauteur réelle. Ne pas laisser un voyant vert contradictoire.
    for controle in scenario.controles:
        if controle.nom == "Hauteur" and controle.resultat == "Réussi":
            controle.resultat = A_CONFIRMER
            controle.mesure += " hors dénivelé"
            controle.detail = "Vérifier la cote du terrain et la hauteur en aval."
    plafond = scenario.regles.hauteur_egout
    if not plafond.validee or plafond.valeur is None:
        return
    refs = {o.ref for o in scenario.scene.of("batiment_emprise")}
    if not refs:
        return
    mesure = "Relief sous le bâti incomplet. Hauteur aval non démontrée."
    nom = "Hauteur sur terrain en pente"
    detail = "Relevé de géomètre et vérification de la référence de hauteur nécessaires."
    if refs <= cotes.keys():
        # Enveloppe conservatrice pour des plateaux horizontaux, hors combles.
        hauteurs = {}
        for ref in sorted(refs):
            niveaux = [o.niveau for o in scenario.scene.objets if o.ref == ref and o.kind in
                       {"module", "rdc_activite", "noyau"} and o.niveau is not None and not o.comble]
            if not niveaux:
                break
            c = cotes[ref]
            hauteurs[ref] = egout_m(scenario.conventions, max(niveaux)+1) + c["rdc_m"] - c["min_m"]
        if len(hauteurs) == len(refs):
            ref = max(hauteurs, key=hauteurs.get)
            hauteur = hauteurs[ref]
            mesure = f"{ref} · hauteur aval estimée {hauteur:.2f} m sur plateforme horizontale".replace(".", ",")
            detail = "Égout estimé depuis le point le plus bas échantillonné sous le corps, avec le RDC de la coupe. " + detail
            if hauteur > plafond.valeur + 1e-6:
                nom = "Implantation étagée à vérifier"
                ecart = f"{hauteur-plafond.valeur:.2f}".replace(".", ",")
                mesure += f" · dépassement potentiel {ecart} m. Aucun gradin dessiné sur ce plan initial."
    nouveau = ControleReg(nom, f"Plafond à l’égout {plafond.valeur:g} m", mesure,
                          A_CONFIRMER, plafond.citation, detail=detail)
    for i, controle in enumerate(scenario.controles):
        if controle.nom in {"Implantation étagée à vérifier", "Hauteur sur terrain en pente"}:
            scenario.controles[i] = nouveau
            break
    else:
        scenario.controles.append(nouveau)
    if scenario.statut == "exploitable en pré-faisabilité":
        scenario.statut = "à compléter"
