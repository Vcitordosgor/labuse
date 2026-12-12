"""Coupes par place du sous-sol archivé sous les planchers en gradins."""
import pymupdf as pdf
from shapely import set_precision
from shapely.geometry import LineString, Point, shape
from shapely.ops import unary_union
from ..gabarit._geom import to_metric
from ..implantation.niveaux import ETAGE
from ..implantation.manoeuvres import tester_places
from ..implantation.recoupement_sous_sol import HAUTEUR_VEHICULE_M

def coupes_par_place(payload, ref):
    solution = next((solution for solution in payload.get('variantes', []) if solution.get('ref') == ref and (not solution.get('absente'))), None)
    gradins = (solution or {}).get('gradins') or {}
    mesure = gradins.get('sous_sol_initial')
    liaison = ((solution or {}).get('stationnement') or {}).get('liaison') or {}
    if not mesure or not (liaison.get('manoeuvre') or {}).get('virages_a_plat') or (not gradins.get('modele')):
        raise ValueError('Comparaison du parking et des gradins indisponible sur cette révision.')
    commune = (payload.get('entrees') or {}).get('commune') or 'Étude'

    def geometrie_metrique(objet):
        return to_metric(shape(objet['geometry']))
    site = solution['geojson']['features']
    altitude_parking = mesure['plancher_m']
    atteintes = set(liaison['manoeuvre']['numeros'])
    cases = [(int(objet['properties']['ref']), geometrie_metrique(objet)) for objet in site if objet['properties']['kind'] == 'place_ss' and objet['properties']['niveau'] == -1]
    dalles = []
    for batiment, plateforme in gradins['plateformes'].items():
        plancher = unary_union([geometrie_metrique(objet) for objet in gradins['modele']['objets'] if objet['properties'].get('ref') == batiment and objet['properties']['niveau'] == 0 and (objet['properties']['kind'] in ETAGE)])
        dalles.append((plateforme['rdc_m'], plancher))
    zone_basse = unary_union([surface for altitude, surface in dalles if altitude - altitude_parking < HAUTEUR_VEHICULE_M]).buffer(1e-06)
    parking = unary_union([geometrie_metrique(objet) for objet in site if objet['properties']['kind'] in ('sous_sol_emprise', 'rampe')])
    rampes = [geometrie_metrique(objet) for objet in site if objet['properties']['kind'] == 'rampe']
    if len(rampes) != 1 or not cases or len({numero for numero, _ in cases}) != len(cases):
        raise ValueError('La rampe ou les numéros des places manquent dans cette révision.')
    rampe = rampes[0]
    allee = unary_union([geometrie_metrique(objet) for objet in site if objet['properties']['kind'] == 'allee_ss'])
    if allee.geom_type != 'Polygon' or allee.is_empty:
        raise ValueError('Le contour continu de l’allée manque dans cette révision.')
    rampe = set_precision(rampe, 1e-06, mode='pointwise')
    atteintes_brutes = _trajets_sous_gradins(rampe, allee, cases, atteintes, zone_basse, dalles)
    return _dessiner(payload['revision_id'], solution['ref'], commune, altitude_parking, mesure, parking, rampe, allee, cases, dalles, zone_basse, atteintes, atteintes_brutes)

def _trajets_sous_gradins(rampe, allee, cases, atteintes, zone_basse, dalles):
    """Reproduire le témoin puis exclure les zones basses avant chaque recherche."""
    # La relecture métrique doit reproduire les trajets de la variante archivée.
    temoin = tester_places(rampe, allee, [geometrie for _, geometrie in sorted(cases)], virages_a_plat=True, recherche_etendue=True)
    if {sorted(cases)[i - 1][0] for i in temoin['numeros']} != atteintes:
        raise ValueError('Le trajet témoin diffère de la révision. Recalculer l’étude.')
    if zone_basse.is_empty and not any(rampe.intersection(dalle).area >= 1e-6 for _, dalle in dalles):
        return atteintes
    libre = allee.difference(zone_basse)
    segments = [geometrie for geometrie in getattr(libre, 'geoms', [libre]) if geometrie.geom_type == 'Polygon']
    atteintes_brutes = set()
    utilisables = [(numero, place) for numero, place in sorted(cases) if place.intersection(zone_basse).area < 1e-06]
    # La cote du parking ne suffit pas à vérifier un plafond sur une rampe en pente.
    recouvrement_rampe = rampe.intersection(unary_union([poly for _, poly in dalles])).area
    if recouvrement_rampe < 1e-06 and utilisables:
        for passage in segments:
            if not passage.buffer(1e-06).intersects(rampe):
                continue
            essai = tester_places(rampe, passage, [geometrie for _, geometrie in utilisables], virages_a_plat=True, recherche_etendue=True)
            atteintes_brutes.update((utilisables[indice - 1][0] for indice in essai['numeros']))
    return atteintes_brutes

def _dessiner(revision, variante, commune, altitude_parking, mesure, parking, rampe, allee, cases, dalles, zone_basse, atteintes, atteintes_brutes):
    """La même position métrique définit le trait du plan et les intersections de la coupe."""
    x0, y0, x1, y1 = parking.bounds
    echelle_plan = min(535 / (x1 - x0), 345 / (y1 - y0))

    def xy(pt):
        return (30 + (pt[0] - x0) * echelle_plan, 425 - (pt[1] - y0) * echelle_plan)
    couleurs = {}
    for numero, place in cases:
        if zone_basse.covers(place):
            couleur = (0.93, 0.62, 0.56)
        elif place.intersection(zone_basse).area >= 1e-6:
            couleur = (0.94, 0.86, 0.63)
        elif numero in atteintes_brutes:
            couleur = (0.64, 0.85, 0.74)
        else:
            couleur = (0.86, 0.91, 0.94)
        couleurs[numero] = couleur
    document = pdf.open()
    places_trop_basses = 0
    for numero, place in sorted(cases):
        page = document.new_page(width=595, height=675)

        def texte(x, y, libelle, size=10):
            page.insert_text((x, y), libelle, fontsize=size)
        texte(30, 32, f'{commune}  /  Sous-sol initial sous les gradins  /  Place {numero}', 16)
        texte(30, 52, revision + '  -  ' + variante, 9)

        def tracer(poly, color, fill=None):
            if poly.is_empty:
                return
            for geometrie in getattr(poly, 'geoms', [poly]):
                if geometrie.geom_type == 'Polygon':
                    dessin = page.new_shape()
                    for anneau in (geometrie.exterior, *geometrie.interiors):
                        dessin.draw_polyline([xy(pt) for pt in anneau.coords])
                    dessin.finish(color=color, fill=fill, even_odd=True, width=0.6)
                    dessin.commit()
        tracer(parking, (0.4, 0.4, 0.4))
        tracer(allee, (0.67, 0.67, 0.67))
        tracer(rampe, (0.2, 0.3, 0.5), (0.86, 0.9, 0.95))
        tracer(zone_basse.intersection(parking), (0.73, 0.22, 0.16), (0.98, 0.82, 0.78))
        for indice, geometrie in cases:
            tracer(geometrie, (0.28, 0.31, 0.34), couleurs[indice])
            u, w = xy(geometrie.centroid.coords[0])
            texte(u - 3, w + 2, str(indice), 7)
        tracer(place, (0, 0, 0))
        sommets = list(place.minimum_rotated_rectangle.exterior.coords)
        u, w = max(zip(sommets, sommets[1:]), key=lambda e: LineString(e).length)
        dx, dy = (w[0] - u[0], w[1] - u[1])
        m = (dx * dx + dy * dy) ** 0.5
        dx /= m
        dy /= m
        cx, cy = place.centroid.coords[0]
        axis = LineString([(cx - 5 * dx, cy - 5 * dy), (cx + 5 * dx, cy + 5 * dy)])
        page.draw_line(xy(axis.coords[0]), xy(axis.coords[-1]), color=(0.1, 0.2, 0.6), width=1.5)
        texte(30, 451, 'Coupe dans la longueur de la place - trait bleu sur le plan', 12)

        def coord(x, altitude):
            return (50 + x * 47, 571 - (altitude - altitude_parking) * 13)
        page.draw_line(coord(0, altitude_parking), coord(10, altitude_parking))
        texte(30, 589, f'Plancher du parking {altitude_parking:.2f} m. Profil sur 10 m. Echelle verticale distincte.')
        page.draw_rect(pdf.Rect(coord(5 - 4.063 / 2, altitude_parking + HAUTEUR_VEHICULE_M), coord(5 + 4.063 / 2, altitude_parking)), color=(0.42, 0.42, 0.42), dashes='[3 2] 0')
        texte(30, 605, 'Pointillé : encombrement de référence, 4,063 × 1,448 m, centré sur la place.', 8)
        for altitude, poly in dalles:
            intersection = poly.intersection(axis)
            for segment in getattr(intersection, 'geoms', [intersection]):
                if segment.is_empty or segment.geom_type != 'LineString':
                    continue
                lo, hi = sorted((axis.project(Point(geometrie)) for geometrie in [segment.coords[0], segment.coords[-1]]))
                page.draw_line(coord(lo, altitude), coord(hi, altitude), color=(0.1, 0.4, 0.3), width=2)
                if hi - lo > 1:
                    texte(*coord((lo + hi) / 2 - 0.4, altitude + 0.25), f'{altitude - altitude_parking:.2f} m', 8)
        entierement_basse = zone_basse.covers(place)
        places_trop_basses += entierement_basse
        texte(30, 619, ('Trajet du plan initial démontré' if numero in atteintes else 'Trajet du plan initial non démontré') + '.')
        texte(30, 635, 'Place entièrement trop basse pour la Clio.' if entierement_basse else 'Trajet recalculé hors zones trop basses. Dalle, poutres et réseaux à vérifier.' if numero in atteintes_brutes else 'Accès sous les gradins non démontré.')
        texte(30, 654, 'Rouge : place entièrement trop basse. Ocre : recoupement partiel. Vert : trajet brut retrouvé. Bleu : autre.', 9)
    if places_trop_basses != mesure['places_entieres']:
        raise ValueError('Les contours relus diffèrent des zones basses de la révision.')
    contenu = document.tobytes(deflate=True)
    document.close()
    return contenu
