"""Répartir des logements entre les étages sans déplacer les noyaux ni les coursives."""
from collections import Counter
from copy import copy
from functools import lru_cache
from itertools import groupby

from shapely.geometry import box
from shapely.ops import unary_union


@lru_cache(maxsize=512)
def affectations(parts, surfaces, disponibilites, seuil):
    """Essayer le plus grand total en premier. Les surfaces sont exprimées en cm².

    Une bande est un morceau de plancher continu entre deux obstacles. Le tri par
    surface décroissante protège les grandes typologies. Les deux essais de chaque
    total privilégient le programme central puis la composition la moins gourmande
    en surface dans la tolérance. Ce n'est pas une preuve d'optimalité.
    """
    maximum = sum(min(nombre, aire // min(surfaces)) for aire, nombre in disponibilites)
    ordre = sorted(range(len(parts)), key=lambda i: -surfaces[i])
    for n in range(maximum, max(seuil, len(parts)-1), -1):
        mini = [max(1, ((p-50)*n+999)//1000) for p in parts]
        maxi = [(p+50)*n//1000 for p in parts]
        if sum(mini)>n or sum(maxi)<n or any(a>b for a,b in zip(mini,maxi)):
            continue
        for compact in (False, True):
            nombres = mini.copy()
            for _ in range(n-sum(mini)):
                eligibles = (i for i in ordre if nombres[i]<maxi[i])
                i = min(eligibles, key=lambda j: surfaces[j] if compact else 1000*nombres[j]-parts[j]*n)
                nombres[i] += 1
            if sum(a*b for a,b in zip(nombres, surfaces)) > sum(a for a,_ in disponibilites):
                continue
            reste = list(disponibilites)
            groupes = [[] for _ in reste]
            for i in ordre:
                for _ in range(nombres[i]):
                    choix = [k for k,(a,m) in enumerate(reste) if a >= surfaces[i] and m]
                    if not choix:
                        break
                    k = min(choix, key=lambda j:(reste[j][0],j))
                    a,m = reste[k]
                    reste[k] = (a-surfaces[i], m-1)
                    groupes[k].append(i)
                else:
                    continue
                break
            else:
                return tuple(tuple(g) for g in groupes)
    return ()


def decoupe_oblique(g, surfaces, coursive):
    """Découper le long de la desserte réelle sans toucher à la cage ni au contour."""
    x,y,u,v = g.bounds
    if sum(surfaces) > g.area + 1e-6:
        return []
    pieces = []
    for aire in surfaces:
        lo, hi = x, u
        for _ in range(28):
            milieu = (lo+hi)/2
            if g.intersection(box(x,y,milieu,v)).area < aire:
                lo = milieu
            else:
                hi = milieu
        morceau = g.intersection(box(x,y,hi,v))
        if (morceau.geom_type != "Polygon" or morceau.is_empty or morceau.interiors
                or abs(morceau.area-aire) > .001 or morceau.area < .78*morceau.envelope.area
                or morceau.buffer(-.85).is_empty or morceau.intersection(coursive.buffer(1e-6)).length < 2):
            return []
        pieces.append(morceau)
        x = hi
    return pieces


def redistribuer(scene, cv, commande):
    """Utiliser uniquement les bandes initialement occupées par des logements."""
    modules = scene.of("module")
    if not modules or any(o.comble for o in modules):
        return
    compte = Counter(o.type_logement for o in modules)
    surdimensionne = any(o.type_logement in commande.surfaces and
                          abs(o.geom_local.area-cv.empreinte_module_m2(o.type_logement)) > .01
                          for o in modules)
    if commande.accepte(compte) and not surdimensionne:
        return
    seuil = 0 if surdimensionne else sum((commande.quantites(compte) or {}).values())
    types = tuple(commande.parts)
    surfaces = tuple(round(cv.empreinte_module_m2(t)*10000) for t in types)
    bandes = []
    def cle(o):
        return o.niveau, o.ref or ""
    for _, groupe in groupby(sorted(modules, key=cle), key=cle):
        groupe = list(groupe)
        profondeur = getattr(scene, "profondeurs_ailes", {}).get(groupe[0].ref,cv.profondeur_m)
        d = profondeur - cv.largeur_coursive_m
        g = unary_union([o.geom_local for o in groupe])
        for piece in getattr(g, "geoms", [g]):
            x,y,u,v = piece.bounds
            horizontal = abs(v-y-d)<1e-6
            if (not horizontal and abs(u-x-d)>1e-6) or piece.envelope.area-piece.area>1e-6:
                if not getattr(scene, "plateau_urbain", False):
                    return
                horizontal = None
            nombre = sum(piece.covers(o.geom_local.representative_point()) for o in groupe)
            bandes.append((piece, nombre, d, horizontal, groupe[0]))
    places = tuple((round(g.area*10000),n) for g,n,*_ in bandes)
    resultat = affectations(tuple(commande.parts.values()), surfaces, places, seuil)
    if not resultat:
        return
    poses = []
    for (g,_,d,horizontal,modele), affectation in zip(bandes,resultat):
        x,y,u,v = g.bounds
        if horizontal is None:
            voies = [o.geom_local for o in scene.of("coursive") if cle(o)==cle(modele)]
            if not voies:
                return
            aires = [cv.empreinte_module_m2(types[i]) for i in affectation]
            libres = [j for j,i in enumerate(affectation) if types[i] not in commande.surfaces]
            if libres:
                # Sur une façade biaise, une travée sans cible peut absorber le reliquat.
                bonus = max(0., g.area-sum(aires)) / len(libres)
                for j in libres:
                    aires[j] += bonus
            pieces = decoupe_oblique(g, aires, unary_union(voies))
            if len(pieces) != len(affectation):
                return
            for i, piece in zip(affectation, pieces):
                o = copy(modele)
                o.type_logement = types[i]
                o.geom_local = piece
                poses.append(o)
            continue
        for i in affectation:
            o = copy(modele)
            o.type_logement = types[i]
            w = cv.empreinte_module_m2(o.type_logement)/d
            o.geom_local = box(x,y,x+w,v) if horizontal else box(x,y,u,y+w)
            if o.geom_local.difference(g).area > 1e-6:
                return
            if horizontal:
                x += w
            else:
                y += w
            poses.append(o)
    # Ne pas libérer un plateau entier sous les étages conservés.
    if {cle(o) for o in poses} != {cle(o) for o in modules}:
        return
    scene.objets = [o for o in scene.objets if o.kind != "module"] + poses
