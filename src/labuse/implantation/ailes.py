"""Essai de remplacement d’un corps par deux ailes courtes autour d’un noyau commun."""
from collections import Counter
from copy import copy
from math import sqrt

from shapely.affinity import affine_transform
from shapely.geometry import box
from shapely.ops import unary_union
from shapely.prepared import prep

from .geometrie import Objet

BATI = {"batiment_emprise", "module", "noyau", "coursive"}


def _bras(est, debut, fin, bas, haut, cote):
    return box(cote + debut, bas, cote + fin, haut) if est else box(cote-haut, cote+debut, cote-bas, cote+fin)


def _dessiner(conv, demande, longueurs, niveaux, priorite):
    """Une coursive par bras. Le noyau et les paliers se superposent à chaque étage."""
    cote, c, d = sqrt(conv.surface_noyau_m2), conv.largeur_coursive_m, conv.profondeur_m
    largeurs = {t: conv.largeur_module(t) for t in demande}
    reste = Counter(demande)
    objets = []
    emprises = [box(0, 0, cote, cote)]
    longueurs_utiles = [0., 0.]
    etages = []
    for n in range(niveaux):
        curseurs = [0., 0.]
        desservis = 0
        for bras in range(2):
            # Réserver au moins une desserte au bras opposé, sans dépasser le plafond commun.
            maxi = conv.max_logements_par_noyau - desservis - (1 if bras == 0 else 0)
            for _ in range(maxi):
                choix = [t for t in reste if reste[t] > 0 and curseurs[bras]+largeurs[t] <= longueurs[bras]]
                if not choix:
                    break
                t = max(choix, key=lambda t: (priorite*largeurs[t], reste[t], t))
                debut = curseurs[bras]
                curseurs[bras] += largeurs[t]
                reste[t] -= 1
                desservis += 1
                objets.append(Objet("module", _bras(bras == 0, debut, curseurs[bras], c, d, cote),
                                    niveau=n, ref="A", type_logement=t))
        if not desservis:
            break
        etages.append(curseurs)
        longueurs_utiles = [max(u,v) for u,v in zip(longueurs_utiles, curseurs)]
    if not all(longueurs_utiles):
        return None
    for bras, longueur in enumerate(longueurs_utiles):
        emprises.append(_bras(bras == 0, 0, longueur, 0, d, cote))
    objets.append(Objet("batiment_emprise", unary_union(emprises), ref="A"))
    for n, curseurs in enumerate(etages):
        objets.append(Objet("noyau", emprises[0], niveau=n, ref="A"))
        for bras, longueur in enumerate(longueurs_utiles):
            objets.append(Objet("coursive", _bras(bras == 0, 0, longueur, 0, c, cote), niveau=n, ref="A"))
            if longueur-curseurs[bras] > 1e-6:
                objets.append(Objet("coursive", _bras(bras == 0, curseurs[bras], longueur, c, d, cote),
                                    niveau=n, ref="A"))
    return objets


def essais(scene, conv, programme, niveaux, ecart):
    zone = unary_union([scene.zone_local, *scene.morceaux_local])
    emprises = scene.of("batiment_emprise")
    cote = sqrt(conv.surface_noyau_m2)
    if not emprises or any(o.comble for o in scene.of("module")):
        return
    for ref in dict.fromkeys(o.ref for o in emprises):
        autres = [o for o in scene.objets if o.kind in BATI and o.ref != ref]
        existants = Counter(o.type_logement for o in autres if o.kind == "module")
        demande = Counter(programme) - existants
        if not demande:
            continue
        obstacle = unary_union([o.geom_local for o in autres if o.kind == "batiment_emprise"])
        libre = prep(zone.difference(obstacle.buffer(ecart)))
        x0,y0,x1,y1 = unary_union([o.geom_local for o in emprises if o.ref == ref]).bounds
        largeurs = sorted({conv.largeur_module(t) for t in demande})
        # Toutes les longueurs changent à l'ajout d'un logement. Une recherche
        # dichotomique du dernier rectangle couvert suffit pour comparer ces sommes.
        solutions = []
        for x in (x0, (x0+x1)/2, x1):
            for y in (y0, (y0+y1)/2, y1):
                for a,b in ((1,0),(0,1),(-1,0),(0,-1)):
                    matrice = (a,-b,b,a,x,y)
                    if not libre.covers(affine_transform(box(0,0,cote,cote), matrice)):
                        continue
                    limites = []
                    for est in (True,False):
                        lo,hi = 0., conv.longueur_max_coursive_par_noyau_m
                        for _ in range(10):
                            mid = (lo+hi)/2
                            g = _bras(est, 0, mid, 0, conv.profondeur_m, cote)
                            if libre.covers(affine_transform(g, matrice)):
                                lo = mid
                            else:
                                hi = mid
                        limites.append(lo)
                    if min(limites) >= largeurs[0]:
                        solutions.append((sum(limites), limites, matrice))
        # Deux orientations de plan parmi les plus longues, deux priorités typologiques.
        for _, limites, matrice in sorted(solutions, reverse=True)[:2]:
            for priorite in (-1, 1):
                elements = _dessiner(conv, demande, limites, niveaux, priorite)
                if elements:
                    out = copy(scene)
                    out.objets = [copy(o) for o in autres]
                    out.stationnement_reserve = False
                    out.stationnement_note = None
                    out.acces_ppr_rouge_m2 = 0
                    out.sous_sol = None
                    for o in elements:
                        o.ref = f"{ref}-ailes"
                        o.geom_local = affine_transform(o.geom_local, matrice)
                        out.ajouter(o)
                    yield out
