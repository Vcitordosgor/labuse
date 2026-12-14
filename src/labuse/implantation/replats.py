"""Recherche de groupes de bâtiments indépendants dans un même repère cadastral."""
from copy import copy
from dataclasses import replace

import shapely
from .geometrie import scene_depuis


def collecter(stock, scene, cv):
    for mur in scene.of("batiment_emprise"):
        forme = scene.frame.to_world(mur.geom_local)
        cle = forme.normalize().wkb
        if cle in stock:
            continue
        objets = [o for o in scene.objets if o.ref == mur.ref]
        compte = sum(o.kind == "module" for o in objets)
        if compte:
            stock[cle] = (forme, compte, scene.frame, objets, cv)


def groupes(formes, effectifs, ecart):
    """Étendre chaque départ en préférant le gain de logements et les choix encore ouverts."""
    from numpy import asarray
    geoms = asarray(formes, dtype=object)
    compatibles = shapely.distance(geoms[:, None], geoms[None, :]) >= max(0.01, ecart)
    voisins = [set(ligne.nonzero()[0].tolist()) for ligne in compatibles]
    vus = set()
    for i, libres in enumerate(voisins):
        choix = [i]
        while libres:
            j = max(libres, key=lambda x: (effectifs[x], len(voisins[x] & libres), -x))
            choix.append(j)
            libres = libres & voisins[j]
            vus.add(tuple(sorted(choix)))
    return sorted(vus, key=lambda g: (-sum(effectifs[i] for i in g), len(g), g))


def assemblages(stock, terrain, ecart, minimum):
    if len(stock) < 2:
        return
    # Borner le coût quadratique et conserver des alternatives dans chaque partie du terrain.
    ailes = list(stock.values())
    if len(ailes) > 180:
        ailes = [ailes[i*len(ailes)//180] for i in range(180)]
    formes, effectifs, *_ = zip(*ailes)
    essais = groupes(formes, effectifs, ecart)
    # Conserver plusieurs tailles de programme en cas de dépassement de l'emprise.
    par_taille = {}
    for g in essais:
        total = sum(effectifs[i] for i in g)
        if total <= minimum:
            break
        if par_taille.get(total, 0) >= 8:
            continue
        par_taille[total] = par_taille.get(total, 0) + 1
        frame = ailes[g[0]][2]
        sc = scene_depuis(terrain, frame)
        sc.terrain_etude = terrain
        sc.profondeurs_ailes = {}
        for k, i in enumerate(g, 1):
            _, _, origine, objets, cv = ailes[i]
            ref = f"P{k}"
            sc.profondeurs_ailes[ref] = cv.profondeur_m
            for obj in objets:
                o = copy(obj)
                o.ref = ref
                o.geom_local = frame.to_local(origine.to_world(obj.geom_local))
                sc.ajouter(o)
        yield sc, replace(ailes[g[0]][4], profondeur_m=max(sc.profondeurs_ailes.values()))
        if sum(par_taille.values()) >= 24:
            break
