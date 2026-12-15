"""Groupement de maisons de plain-pied ou à étage sur une unité foncière, sans division."""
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
    from dataclasses import replace
    plans, essais = _trames(terrain, regles, conv, objectif, fond, 1)
    from .controles import hauteur_projet_m
    if (regles.hauteur_plafond.validee and regles.hauteur_plafond.valeur and
            hauteur_projet_m(conv, regles, 2)[0] <= regles.hauteur_plafond.valeur):
        modules = {**conv.modules, "T4": replace(conv.modules["T4"], duplex=True)}
        duplex = replace(conv, modules=modules)
        hauts, trace = _trames(terrain, regles, duplex, objectif, fond, 2)
        plans.extend(hauts)
        essais.extend(trace)
    if fond and terrain.zone_implantation.area > 0:
        from .trames_relief import axes
        # Tester la direction des courbes et celle des façades cadastrales.
        principal = Frame.depuis(terrain.zone_implantation)
        for cadre in list(axes(terrain.zone_implantation, fond))[:3]:
            if cadre == principal:
                continue
            autres, trace = _trames(terrain, regles, conv, objectif, fond, 1, cadre)
            plans.extend(autres)
            essais.extend(trace)
    return plans, essais


def _trames(terrain, regles, conv, objectif, fond, niveaux, cadre=None):
    from .capacite import _places_imposees
    from .capacite_terrain import limite_terrassement
    from .moteur import _evaluer, _clef
    from .controles import distance_requise
    from .hauteurs_terrain import plafond_limite

    surface = conv.empreinte_module_m2("T4")
    distance = max(4., conv.retrait_inter_barre_m)
    if regles.distance_constructions.est_chiffrable:
        distance = max(distance, distance_requise(regles.distance_constructions, niveaux, conv)[0])
    frame = cadre or Frame.depuis(terrain.zone_implantation)
    zone = frame.to_local(unary_union([terrain.zone_implantation, *terrain.zone_morceaux]))
    essais, valides, cache = [], [], {}
    plafond = regles.emprise_ces.valeur if regles.emprise_ces.validee else None
    budget = terrain.aire_nette_m2 * (plafond / 100 if plafond is not None else 1)
    cours = {}
    for rang in ((2,) if cadre else (1, 2)):
        for largeur in (conv.largeur_module("T4") * niveaux**.5, conv.profondeur_logement_m() / niveaux**.5):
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
                        if any(h and h["plafond_altim_m"] < max(zs)-2.99+conv.hauteur_egout_m(niveaux)
                               for h in limites):
                            continue
                    blocs.append((relief, g, modules))
                blocs.sort(key=lambda t: (t[0], -t[1].area))
                groupes = [blocs]
                if fond and blocs:
                    # Un seul volume hors plafond ne doit pas condamner toute la rangée.
                    # L'ancienne proposition reste disponible comme référence à plat.
                    from types import SimpleNamespace
                    from .capacite_terrain import examiner
                    essai = dessiner(terrain, frame, blocs, niveaux)
                    essai.terrain_etude = terrain
                    essai.finaliser_monde()
                    _, details = examiner(essai, conv, regles, SimpleNamespace(fond=fond), cache)
                    admis = {c["ref"] for c in details if "hauteurs" in c}
                    if 0 < len(admis) < len(blocs):
                        groupes.append([b for j, b in enumerate(blocs, 1) if f"M{j}" in admis])
                for blocs in groupes:
                    retenus, aire = [], 0.
                    for bloc in blocs:
                        if aire + bloc[1].area <= budget + 1e-6:
                            retenus.append(bloc)
                            aire += bloc[1].area
                    tailles = {len(retenus), len(retenus)*3//4, len(retenus)//2, 1}
                    if fond and regles.hauteur_egout.validee:
                        marge = regles.hauteur_egout.valeur - conv.hauteur_egout_m(niveaux)
                        seuil = limite_terrassement(regles, conv) + marge
                        nb = sum(h <= seuil for h, _, _ in retenus)
                        tailles.update((nb, nb-1, nb//2))
                    for taille in sorted(tailles, reverse=True):
                        if not 0 < taille <= len(retenus):
                            continue
                        scene = dessiner(terrain, frame, retenus[:taille], niveaux)
                        cible = _places_imposees(scene, conv, regles, "maisons")[0]
                        variantes = [scene]
                        if cible and cible >= 3:
                            if cible not in cours:
                                cours[cible] = [(objets, unary_union([o.geom_local for o in objets]))
                                                for objets in cour(scene, conv, cible)]
                            for objets, emprise in cours[cible]:
                                libres = [bloc for bloc in blocs if bloc[1].disjoint(emprise)]
                                if len(libres) < taille:
                                    continue
                                if sum(g.area for _, g, _ in libres[:taille]) > budget + 1e-6:
                                    continue
                                autre = dessiner(terrain, frame, libres[:taille], niveaux)
                                if _places_imposees(autre, conv, regles, "maisons")[0] != cible:
                                    continue
                                autre.stationnement_reserve = True
                                for o in objets:
                                    autre.ajouter(Objet(o.kind, o.geom_local))
                                variantes.append(autre)
                                break
                        for scene in variantes:
                            paquet, candidat = _evaluer(terrain, frame, conv, regles, "maisons", niveaux, 1.,
                                ["T4"], "aerien", 1, "maisons", scene_preparee=scene)
                            essais.append(candidat)
                            if paquet is not None and paquet[1].places_imposees is not None:
                                if niveaux == 2:
                                    if not paquet[1].duplex or paquet[1].duplex["apparies"] != paquet[1].logements:
                                        continue
                                    paquet[0].conv_etude = conv
                                cle = _clef(objectif, paquet[5], paquet[1], niveaux, "maisons", 1.)
                                valides.append((cle, paquet, "maisons", niveaux, 1.))
    return valides, essais


def cour(scene, conv, cible):
    """Réserver une allée à double rangée perpendiculaire à la rue, avant les maisons."""
    from math import atan2, degrees
    from .rampe_laterale import _facades
    if cible < 1:
        return
    larg = max(conv.allee_largeur_m, conv.acces_largeur_m, conv.passage_desserte_m or 0)
    pas, prof = conv.place_largeur_m, conv.place_longueur_m
    from .geometrie import marge_rue
    marge = marge_rue(scene)
    libre = scene.assiette_local
    if scene.ppr_rouge_local is not None:
        libre = libre.difference(scene.ppr_rouge_local)
    libre = libre.buffer(1e-7)
    for ligne in _facades(scene):
        for a, b in zip(ligne.coords, list(ligne.coords)[1:]):
            dx, dy = b[0]-a[0], b[1]-a[1]
            longueur = (dx*dx + dy*dy)**.5
            if longueur < larg:
                continue
            for fraction in (.5, .25, .75):
                x, y = a[0]+fraction*dx, a[1]+fraction*dy
                if min(fraction, 1-fraction)*longueur < larg/2:
                    continue
                for sens in (0, 180):
                    f = Frame(x, y, degrees(atan2(dy, dx)) + sens)
                    debut = larg
                    fin = debut + ((cible+1)//2)*pas
                    couloir = f.to_world(box(-larg/2, 0, larg/2, fin))
                    if not libre.covers(couloir):
                        continue
                    places = []
                    for i in range(cible):
                        bas = debut + i//2*pas
                        gauche = larg/2 if i%2 else -larg/2-prof
                        p = f.to_world(box(gauche, bas, gauche+prof, bas+pas))
                        if not libre.covers(p) or (marge is not None and marge.intersection(p).area > 1e-7):
                            break
                        places.append(p)
                    if len(places) == cible:
                        # Continuer la recherche si le raccord est trop étroit.
                        # La première cour inscrite ne dessert pas forcément toutes ses places.
                        from .controles import _desserte_core
                        allee = f.to_world(box(-larg/2, debut, larg/2, fin))
                        acces = f.to_world(box(-larg/2, 0, larg/2, debut))
                        manque, desservies = _desserte_core([allee], places, conv.allee_largeur_m,
                                                          [acces], unary_union(scene.voie_local),
                                                          assiette=scene.assiette_local)
                        if manque > 1e-6 or desservies != cible:
                            continue
                        yield [Objet("acces", acces),
                               Objet("allee", allee),
                               *(Objet("place", g) for g in places)]


def dessiner(terrain, frame, blocs, niveaux=1, type_villa="T4"):
    scene = scene_depuis(terrain, frame)
    scene.terrain_etude = terrain
    for i, (_, g, modules) in enumerate(blocs, 1):
        ref = f"M{i}"
        scene.ajouter(Objet("batiment_emprise", g, ref=ref))
        for m in modules:
            for niveau in range(niveaux):
                scene.ajouter(Objet("module", m, niveau, type_villa, ref))
    return scene


def completer_collectif(plans, regles, conv, objectif, repartition, mode, niveaux_ss, cotes):
    from .controles import hauteur_projet_m
    solutions = _mixte(plans, regles, conv, objectif, repartition, mode, niveaux_ss, cotes, 1)
    if (regles.hauteur_plafond.validee and regles.hauteur_plafond.valeur and
            hauteur_projet_m(conv, regles, 2)[0] <= regles.hauteur_plafond.valeur):
        solutions.extend(_mixte(plans, regles, conv, objectif, repartition, mode, niveaux_ss, cotes, 2))
    return solutions


def _mixte(plans, regles, conv, objectif, repartition, mode, niveaux_ss, cotes, niveaux_villa):
    """Le T4 collectif reste indépendant des deux demi-modules de la villa."""
    from dataclasses import replace
    from copy import copy
    from .capacite_terrain import examiner
    from .controles import distance_requise
    from .moteur import _evaluer, _clef

    if not plans or cotes.fond is None or mode == "rdc":
        return []
    solutions = []
    cache = {}
    for _, paquet, forme, n, fraction in plans[:2]:
        source = paquet[0]
        terrain = source.terrain_etude
        if terrain.mitoyennes or source.of("mur_limite") or any(o.comble for o in source.objets):
            continue
        cv = getattr(source, "conv_etude", None) or conv
        commande = getattr(cv, "commande", None)
        base = "Villa" if commande else "T4"
        t = base
        if niveaux_villa == 2:
            t = base + " duplex"
            cv = replace(cv, modules={**cv.modules, t: replace(cv.modules[base], duplex=True)})
        frame = source.frame
        distance = max(4., cv.retrait_inter_barre_m)
        if regles.distance_constructions.est_chiffrable:
            distance = max(distance, distance_requise(regles.distance_constructions, n, cv)[0])
        origine = [o for o in source.objets if o.kind in {"batiment_emprise", "module", "noyau", "coursive", "sol_couvert"}]
        surface = cv.empreinte_module_m2(t)
        budget = terrain.aire_nette_m2
        if regles.emprise_ces.validee and regles.emprise_ces.valeur is not None:
            budget *= regles.emprise_ces.valeur / 100
        for collectif in _reserver_villas(origine, commande, budget, surface):
            bati = unary_union([o.geom_local for o in collectif if o.kind == "batiment_emprise"])
            appartements = sum(o.kind == "module" for o in collectif)
            if appartements < 2:
                continue
            libre = unary_union([source.zone_local, *source.morceaux_local]).difference(bati.buffer(distance))
            if libre.is_empty or libre.area < surface:
                continue
            maxi = int((budget - bati.area) / surface)
            if maxi < 1:
                continue
            dessins = []
            largeurs = (cv.largeur_module(t) * niveaux_villa**.5, cv.profondeur_logement_m() / niveaux_villa**.5)
            if commande and niveaux_villa == 2:
                # Deux demi-planchers de même contour. Essayer aussi le module conventionnel
                # dans ses deux orientations, avec son contrôle de dimensions inchangé.
                largeurs += (cv.largeur_module(t), cv.profondeur_logement_m())
            for largeur in dict.fromkeys(largeurs):
                for decalage in (0., .5):
                    blocs = []
                    for (g,) in grille(libre, surface, largeur, 1, distance, decalage):
                        if g.distance(bati) < distance - 1e-6:
                            continue
                        zs = cotes.fond.sous_emprise(frame.to_world(g))
                        if zs and None not in zs:
                            blocs.append((max(zs)-min(zs), g, [g]))
                    blocs.sort(key=lambda t: t[0])
                    if not blocs:
                        continue
                    essai = dessiner(terrain, frame, blocs, niveaux_villa, t)
                    essai.terrain_etude = terrain
                    essai.finaliser_monde()
                    _, details = examiner(essai, cv, regles, cotes, cache)
                    admis = {c["ref"] for c in details if "hauteurs" in c}
                    eligibles = [g for i, g in enumerate(blocs, 1) if f"M{i}" in admis][:maxi]
                    if eligibles:
                        dessins.append(eligibles)
            for blocs in sorted(dessins, key=len, reverse=True):
                tailles = sorted({len(blocs), len(blocs)//2, 1}, reverse=True)
                if commande:
                    tailles = [k for k in range(len(blocs), 0, -1)
                               if abs(k*1000 - commande.villas*(appartements+k)) <= 50*(appartements+k)]
                for taille in tailles:
                    if taille <= 0:
                        continue
                    scene = dessiner(terrain, frame, blocs[:taille], niveaux_villa, t)
                    for o in scene.objets:
                        o.ref = "V" + o.ref[1:]
                    scene.objets = [copy(o) for o in collectif] + scene.objets
                    p, _ = _evaluer(terrain, frame, cv, regles, forme, n, fraction, repartition, mode,
                                    niveaux_ss, "collectif_villas", scene_preparee=scene)
                    if p is None or p[1].places_imposees is None or p[1].logements != appartements + taille:
                        continue
                    if niveaux_villa == 2 and (p[1].duplex or {}).get("apparies") != taille:
                        continue
                    scene = p[0]
                    scene.conv_etude = cv
                    scene.implantation_pente = getattr(source, "implantation_pente", None)
                    scene.villas = taille
                    solutions.append((_clef(objectif, p[5], p[1], max(n, niveaux_villa), forme, fraction), p, forme, max(n, niveaux_villa), fraction))
                    break
    return solutions


def _reserver_villas(objets, commande, budget, surface):
    """Réserver le CES minimal des villas en échangeant des ailes entières."""
    from collections import Counter
    from itertools import combinations
    ailes = {o.ref: o.geom_local for o in objets if o.kind == "batiment_emprise"}
    effectifs = Counter(o.ref for o in objets if o.kind == "module")
    occupe = unary_union(list(ailes.values())).area
    if not commande:
        if budget - occupe >= surface:
            yield objets
        elif len(ailes) > 1:
            retire = min(ailes, key=lambda ref: (effectifs[ref], ref))
            yield [o for o in objets if o.ref != retire]
        return
    refs = sorted(ailes, key=lambda r: (effectifs[r], r))
    options = [(), *((r,) for r in refs), *combinations(refs[:8], 2)]
    options.sort(key=lambda rs: sum(effectifs[r] for r in rs))
    essais = 0
    for retraits in options:
        n = sum(effectifs.values()) - sum(effectifs[r] for r in retraits)
        # v / (n + v) >= part minimale commandée, une villa au minimum.
        mini = max(0, commande.villas - 50)
        v = max(1, (n * mini + 999 - mini) // (1000 - mini))
        if n < 2 or occupe - sum(ailes[r].area for r in retraits) + v * surface > budget + 1e-6:
            continue
        reste = [o for o in objets if o.ref not in retraits]
        if not commande.accepte(Counter(o.type_logement for o in reste if o.kind == "module")):
            continue
        yield reste
        essais += 1
        if essais == 4:
            break
