"""Rechercher des coursives de plain-pied entre les tranches d’un même bâtiment."""
from collections import defaultdict
from itertools import product
from math import ceil, floor
from statistics import median

from shapely.ops import unary_union


def _compter(objets, cotes, conv):
    """Un disque de la largeur de coursive doit pouvoir rejoindre une cage superposée."""
    par_altitude = defaultdict(list)
    cages = defaultdict(list)
    for o in objets:
        z = round(cotes[o.ref] + o.niveau * conv.hauteur_etage_m, 6)
        par_altitude[z].append(o)
        if o.kind == "noyau":
            cages[o.ref, o.niveau].append(o.geom_local)

    total = relies = 0
    for etage in par_altitude.values():
        modules = [o for o in etage if o.kind == "module" and o.niveau > 0]
        if not modules:
            continue
        total += len(modules)
        departs = []
        for o in etage:
            if o.kind != "noyau":
                continue
            superpose = all(any(g.buffer(1e-7).covers(o.geom_local) for g in cages[o.ref, i])
                            for i in range(o.niveau))
            if superpose:
                departs.append(o.geom_local.representative_point())
        if not departs:
            continue
        commun = unary_union([o.geom_local for o in etage if o.kind in {"coursive", "noyau"}])
        for o in modules:
            # La circulation ne traverse aucun autre logement. La petite tolérance
            # conserve la ligne médiane d'une coursive exactement à la largeur d'essai.
            espace = commun.union(o.geom_local).buffer(-conv.largeur_coursive_m / 2 + 1e-7)
            centre = o.geom_local.representative_point()
            for piece in getattr(espace, "geoms", (espace,)):
                if piece.covers(centre) and any(piece.covers(d) for d in departs):
                    relies += 1
                    break
    return total, relies


def ajuster(objets, plateformes, conventions, egout, faitage):
    """Conserver toute cellule, les hauteurs admises, le déblai et l’écart maximal au terrain."""
    init = {r: p["rdc_m"] for r, p in plateformes.items()}
    limite_aval = max(z - plateformes[r]["min_m"] for r, z in init.items())
    niveaux = {r: 1 + max(o.niveau for o in objets if o.ref == r) for r in init}
    corps = defaultdict(list)
    intervalles = {}
    for ref, p in plateformes.items():
        nom, _, tranche = ref.rpartition(".")
        corps[nom].append((int(tranche), ref))
        bas = ceil((p["max_m"] - conventions.hauteur_etage_m / 2) * 100 - 1e-8) / 100
        haut = p["min_m"] + min(limite_aval, egout - conventions.hauteur_egout_m(niveaux[ref]))
        if faitage is not None:
            haut = min(haut, p["min_m"] + faitage - conventions.hauteur_sommet_m(niveaux[ref]))
        intervalles[ref] = bas, floor(haut * 100 + 1e-8) / 100

    cotes = init.copy()
    # Quatre tranches au plus par corps. Une partition regroupe des voisines
    # dont les intervalles admissibles possèdent une cote commune au centimètre.
    total = relies_total = 0
    for refs_numerotees in corps.values():
        refs = [r for _, r in sorted(refs_numerotees)]
        dalles = [o for o in objets if o.ref in refs]
        nb_etage, compte = _compter(dalles, cotes, conventions)
        total += nb_etage
        meilleur, score = cotes, (compte, 0)
        for coupures in product((False, True), repeat=len(refs)-1):
            groupes = [[refs[0]]]
            for ref, couper in zip(refs[1:], coupures):
                if couper:
                    groupes.append([])
                groupes[-1].append(ref)
            proposition = cotes.copy()
            for groupe in groupes:
                if len(groupe) == 1:
                    continue
                bas = max(intervalles[r][0] for r in groupe)
                haut = min(intervalles[r][1] for r in groupe)
                if bas > haut:
                    break
                cote = round(min(haut, max(bas, median(init[r] for r in groupe))), 2)
                proposition.update(dict.fromkeys(groupe, cote))
            else:
                if len(set(proposition.values())) < 2:
                    continue
                _, relies = _compter(dalles, proposition, conventions)
                cout = -round(sum(abs(proposition[r] - init[r]) for r in refs), 2)
                if (relies, cout) > score:
                    meilleur, score = proposition, (relies, cout)
        cotes = meilleur
        relies_total += score[0]
    for ref, cote in cotes.items():
        p = plateformes[ref]
        p.update(rdc_m=cote, egout_aval_m=round(cote - p["min_m"] + conventions.hauteur_egout_m(niveaux[ref]), 2),
                 sommet_aval_m=round(cote - p["min_m"] + conventions.hauteur_sommet_m(niveaux[ref]), 2))
    return dict(modules_etage=total, relies_a_une_cage=relies_total, largeur_m=conventions.largeur_coursive_m)
