"""Groupement de maisons de plain-pied sur une unité foncière, sans division."""
from shapely.geometry import box
from shapely.ops import unary_union

from .geometrie import Frame, Objet, scene_depuis


def grille(zone, surface, largeur, rang, distance, decalage):
    """Trames de maisons isolées ou accolées deux par deux, sans chevauchement."""
    profondeur = surface / largeur
    x0, y0, x1, y1 = zone.bounds
    pas_x, pas_y = largeur * rang + distance, profondeur + distance
    def origines(debut, fin, pas):
        valeur = debut + decalage * pas
        while valeur <= fin:
            yield valeur
            valeur += pas
    for y in origines(y0, y1 - profondeur, pas_y):
        for x in origines(x0, x1 - largeur, pas_x):
            modules = [box(x+i*largeur, y, x+(i+1)*largeur, y+profondeur) for i in range(rang)]
            retenus = [g for g in modules if zone.covers(g)]
            if retenus:
                yield retenus


def rechercher(terrain, regles, conv, objectif, fond):
    from .moteur import _evaluer, _clef
    from .controles import distance_requise
    from .hauteurs_terrain import plafond_limite

    surface = conv.empreinte_module_m2("T4")
    distance = max(4., conv.retrait_inter_barre_m)
    if regles.distance_constructions.est_chiffrable:
        distance = max(distance, distance_requise(regles.distance_constructions, 1, conv)[0])
    frame = Frame.depuis(terrain.zone_implantation)
    zone = frame.to_local(unary_union([terrain.zone_implantation, *terrain.zone_morceaux]))
    essais, valides, cache = [], [], {}
    plafond = regles.emprise_ces.valeur if regles.emprise_ces.validee else None
    budget = terrain.aire_nette_m2 * (plafond / 100 if plafond is not None else 1)
    for rang in (1, 2):
        for largeur in (conv.largeur_module("T4"), conv.profondeur_logement_m()):
            for decalage in (0., .5):
                blocs = []
                for modules in grille(zone, surface, largeur, rang, distance, decalage):
                    g = unary_union(modules)
                    monde = frame.to_world(g)
                    zs = fond.sous_emprise(monde) if fond else []
                    relief = max(zs) - min(zs) if zs else 0
                    if regles.insee == "97411" and regles.zone.upper() in ("UH", "UM", "UI", "UJ") and zs:
                        # Rejeter en amont uniquement une impossibilité de prospect démontrée.
                        if any(monde.distance(bord) < 4 - 1e-6 for bord in terrain.autres_edges):
                            continue
                        limites = [plafond_limite(monde, bord, fond, cache) for bord in terrain.autres_edges]
                        if any(h and h["plafond_altim_m"] < max(zs)-2.99+conv.hauteur_egout_m(1)
                               for h in limites):
                            continue
                    blocs.append((relief, g, modules))
                blocs.sort(key=lambda t: (t[0], -t[1].area))
                retenus, aire = [], 0.
                for bloc in blocs:
                    if aire + bloc[1].area <= budget + 1e-6:
                        retenus.append(bloc)
                        aire += bloc[1].area
                for taille in sorted({len(retenus), len(retenus)*3//4, len(retenus)//2, 1}, reverse=True):
                    if not 0 < taille <= len(retenus):
                        continue
                    scene = scene_depuis(terrain, frame)
                    for i, (_, g, modules) in enumerate(retenus[:taille], 1):
                        ref = f"M{i}"
                        scene.ajouter(Objet("batiment_emprise", g, ref=ref))
                        for m in modules:
                            scene.ajouter(Objet("module", m, 0, "T4", ref))
                    paquet, candidat = _evaluer(terrain, frame, conv, regles, "maisons", 1, 1.,
                        ["T4"], "aerien", 1, "maisons", scene_preparee=scene)
                    essais.append(candidat)
                    if paquet is not None and paquet[1].places_imposees is not None:
                        cle = _clef(objectif, paquet[5], paquet[1], 1, "maisons", 1.)
                        valides.append((cle, paquet, "maisons", 1, 1.))
    return valides, essais
