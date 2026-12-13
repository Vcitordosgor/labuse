"""Liaisons géométriques du parking retenu. Ne certifie ni giration ni sécurité incendie."""
from __future__ import annotations

import math

from shapely.geometry import LineString, Polygon
from shapely.ops import unary_union
from shapely.prepared import prep

from .geometrie import Objet


def _reseau(allees, depart, largeur):
    """Composantes d'allées joignables à pleine largeur, pas par un simple angle."""
    accessibles = []
    restant = list(allees)
    front = [depart]
    while front:
        g = front.pop().buffer(0.005, join_style=2)
        for i in reversed(range(len(restant))):
            a = restant[i]
            if not g.intersects(a):
                continue
            contact = g.intersection(a)
            if contact.area < largeur**2 and a.boundary.intersection(g).length < largeur - 0.01:
                continue
            accessibles.append(restant.pop(i))
            front.append(a)
    return accessibles


def _places_reliees(places, allees, largeur):
    if not allees:
        return 0
    utile = unary_union(allees).buffer(0.005, join_style=2)
    return sum(any(abs(bord.length - largeur) <= 0.02 and utile.covers(bord)
                   for bord in (LineString([a, b]) for a, b in zip(p.exterior.coords, list(p.exterior.coords)[1:])))
               for p in places)


def rampe_droite(scene, longueur, largeur, places, allees, largeur_place):
    """Balayer les entrées sur les bords de voie. Ne jamais découper le rectangle requis.
    La tête est sur la voie. Le pied doit toucher une allée sur toute sa largeur.
    """
    if not (longueur > 0 and largeur > 0 and allees and places):
        return None, 0
    obstacles = [o.geom_local for o in scene.objets if o.kind in {"batiment_emprise", "place", "acces", "allee"}]
    if scene.ppr_rouge_local is not None:
        obstacles.append(scene.ppr_rouge_local)
    if getattr(scene, "interdit_ss", None) is not None:
        obstacles.append(scene.interdit_ss)
    libre = prep(scene.assiette_local.difference(unary_union(obstacles + places)).buffer(1e-5))
    reseau = unary_union(allees)
    arrivee = prep(reseau.buffer(0.005))
    x0, y0, x1, y1 = scene.assiette_local.bounds
    portee = math.hypot(x1-x0, y1-y0)
    best, total = None, 0
    for voie in sorted(scene.voie_local, key=lambda g: -g.length):
        for a, b in zip(voie.coords, list(voie.coords)[1:]):
            route = LineString([a, b])
            if route.length < largeur:
                continue
            nx, ny = (a[1] - b[1]) / route.length, (b[0] - a[0]) / route.length
            n = max(1, min(80, math.ceil((route.length - largeur) / 0.5)))
            for i in sorted(range(n + 1), key=lambda j: abs(j - n / 2)):
                d = (route.length - largeur) * i / n
                p, q = (route.interpolate(t).coords[0] for t in (d, d + largeur))
                for signe in (-1, 1):
                    milieu = ((p[0] + q[0])/2, (p[1] + q[1])/2)
                    axe = LineString([milieu, (milieu[0] + signe*nx*portee, milieu[1] + signe*ny*portee)])
                    if not arrivee.intersects(axe):
                        continue
                    intersection = reseau.intersection(axe)
                    if intersection.is_empty:
                        continue
                    distance = axe.interpolate(0).distance(intersection)
                    if distance + 1e-6 < longueur:
                        continue
                    r, s = [(x + signe * nx * distance, y + signe * ny * distance) for x, y in (p, q)]
                    pied = LineString([r, s])
                    if not arrivee.covers(pied):
                        continue
                    rampe = Polygon([p, q, s, r])
                    if not libre.covers(rampe):
                        continue
                    acces = [g for g in allees if g.buffer(0.005).covers(pied)]
                    if not acces:
                        continue
                    # La projection verticale de la rampe ne doit pas recouvrir l'allée.
                    if any(g.intersection(rampe).area > 0.01 for g in allees):
                        continue
                    desservies = _places_reliees(places, acces + _reseau(allees, acces[0], largeur), largeur_place)
                    if desservies > total:
                        best, total = rampe, desservies
                    if total == len(places):
                        return best, total
    return best, total


def _composer(scene, conv, longueur, cible):
    """Construire depuis une entrée. Une épine et des allées transversales continues au −1.

    Les places ne peuvent naître que sur une travée adjacente à une allée entière. Les
    traversées restent libres. Ne renvoie rien si le niveau entier ne peut pas être remplacé.
    """
    from .geometrie import Frame, _footprint_sous_sol, rect

    w, aw = conv.rampe_largeur_m, conv.allee_largeur_m
    pw, pl = conv.place_largeur_m, conv.place_longueur_m
    if cible <= 0 or min(w, aw, pw, pl, longueur) <= 0 or aw < w:
        return None
    sol = scene.assiette_local
    obstacles = [o.geom_local for o in scene.objets if o.kind in {"batiment_emprise", "place", "acces", "allee"}]
    if scene.ppr_rouge_local is not None:
        obstacles.append(scene.ppr_rouge_local)
    if getattr(scene, "interdit_ss", None) is not None:
        obstacles.append(scene.interdit_ss)
    libre = sol.difference(unary_union(obstacles))
    sous_sol = _footprint_sous_sol(scene)
    if sous_sol.is_empty or sous_sol.area < cible * pw * (pl + aw / 2):
        return None
    for voie in sorted(scene.voie_local, key=lambda g: -g.length):
        for a, b in zip(voie.coords, list(voie.coords)[1:]):
            distance = math.dist(a, b)
            if distance < w:
                continue
            for p, q in ((a, b), (b, a)):
                repere = Frame(p[0], p[1], math.degrees(math.atan2(q[1]-p[1], q[0]-p[0])))
                autorise = prep(repere.to_local(libre).buffer(1e-6))
                fond = repere.to_local(sous_sol).buffer(1e-6)
                tient = prep(fond)
                ymax = fond.bounds[3]
                if ymax < longueur + aw:
                    continue
                pas = max(1, min(80, math.ceil((distance - w) / 0.75)))
                for i in sorted(range(pas + 1), key=lambda j: abs(j - pas/2)):
                    x = w/2 + i * (distance - w) / pas
                    rampe = rect(x-w/2, 0, x+w/2, longueur)
                    if not autorise.covers(rampe):
                        continue
                    gauche, droite = x - aw/2, x + aw/2
                    allees, places = [], []
                    y = longueur
                    while y + aw < ymax:
                        # Continuité à pleine largeur entre les allées successives.
                        liaison = rect(gauche, y - (2*pl if allees else 0), droite, y + aw)
                        if not tient.covers(liaison):
                            break
                        allees.append(liaison)
                        for debut, sens in ((gauche, -1), (droite, 1)):
                            bord = debut
                            while len(places) < cible:
                                x0, x1 = sorted((bord, bord + sens*pw))
                                trav = rect(x0, y, x1, y+aw)
                                if not tient.covers(trav):
                                    break
                                allees.append(trav)
                                for bas in (y-pl, y+aw):
                                    place = rect(x0, bas, x1, bas+pl)
                                    if len(places) < cible and tient.covers(place):
                                        places.append(place)
                                        if len(places) == cible:
                                            ensemble = unary_union([*allees, *places])
                                            if not isinstance(ensemble, Polygon) or not ensemble.is_valid:
                                                return None
                                            return (repere.to_world(rampe), repere.to_world(ensemble),
                                                    repere.to_world(unary_union(allees)),
                                                    [repere.to_world(o) for o in places])
                                bord += sens*pw
                        y += aw + 2*pl
    return None


def _remplacer_niveau(scene, solution):
    rampe, emprise, allee, places = solution
    scene.objets = [o for o in scene.objets if o.kind not in {"place_ss", "sous_sol_emprise", "allee_ss"}]
    scene.ajouter(Objet("sous_sol_emprise", emprise, niveau=-1))
    scene.ajouter(Objet("allee_ss", allee, niveau=-1))
    for i, g in enumerate(places, 1):
        scene.ajouter(Objet("place_ss", g, niveau=-1, ref=str(i)))
    scene.sous_sol.update(emprise_m2=round(emprise.area, 1), emprise_dessinee_m2=round(emprise.area, 1),
                          surface_cumulee_m2=round(emprise.area, 1))
    return rampe


def _profil_descente(scene, session, acces, plancher):
    from .plateformes import profil_rampe

    profil = profil_rampe(session, scene, acces)
    p, q, r, s = list(acces.exterior.coords)[:4]
    longueur = min(math.dist(p, s), math.dist(q, r)) - 2
    chute = round(profil[0][1] - plancher, 2) if profil and plancher is not None else None
    pente = 100 * chute / longueur if chute is not None and longueur > 0 else None
    return profil, longueur, chute, pente


def _sol_disponible(scene, solution):
    """Sol à ciel ouvert hors bâti, circulations de surface, rampe et projection du sous-sol."""
    rampe, sous_sol, _, _ = solution
    fixes = [o.geom_local for o in scene.objets if o.kind in {"batiment_emprise", "place", "allee", "acces"}]
    return scene.assiette_local.difference(unary_union([*fixes, rampe, sous_sol])).area


def _agrandir_palier(scene, conv, session, plancher, longueur, cible, pente, profondeur, *, prolongement=0, recherche_etendue=False, minimum_sol=None):
    from .manoeuvres import RACCORD, profil_vertical, tester_places
    from .rampe_laterale import laterale

    solution = laterale(scene, conv, longueur, cible, session, plancher,
                        raccord_m=RACCORD, profondeur_palier=profondeur, prolongement_m=prolongement)
    if not solution or (minimum_sol is not None and _sol_disponible(scene, solution) < minimum_sol):
        return None
    rampe, _, allee, places = solution
    if _places_reliees(places, [allee], conv.place_largeur_m) != len(places):
        return None
    profil = _profil_descente(scene, session, rampe, plancher)
    _, utile, chute, _ = profil
    raccord = profil_vertical(utile, chute, pente) if chute and chute > 0 else None
    if not raccord:
        return None
    return solution, profil, raccord, tester_places(rampe, allee, places, virages_a_plat=True,
                                                  recherche_etendue=recherche_etendue)


def _depuis_aval(scene, conv, session, plancher, cible):
    """La longueur utile dépend de la chute réelle, avec deux raccords obligatoires."""
    from .manoeuvres import RACCORD, profil_vertical
    from .rampe_laterale import laterale

    solution = laterale(scene, conv, 2 * RACCORD + 1e-5, cible, session, plancher,
                        raccord_m=RACCORD)
    if not solution:
        return None
    rampe, _, allee, places = solution
    _, utile, chute, _ = _profil_descente(scene, session, rampe, plancher)
    if not chute or not profil_vertical(utile, chute, scene.sous_sol["rampe_pente_pct"]):
        return None
    if _places_reliees(places, [allee], conv.place_largeur_m) != len(places):
        return None
    return solution


def liaison(scene, conv, session=None, *, desserte=None, logements=0, minimum_sol=None):
    """Diagnostic sur les géométries retenues. Une simple proximité ne prouve pas une liaison."""
    ss = scene.sous_sol or {}
    if not ss.get("places"):
        return None
    places = [o.geom_local for o in scene.of("place_ss") if o.niveau == -1]
    allees = [o.geom_local for o in scene.of("allee_ss") if o.niveau == -1]
    h = ss.get("rampe_profondeur_m")
    w = ss.get("rampe_largeur_m")
    pente = ss.get("rampe_pente_pct")
    if not (h and w and pente):
        return None
    # La pente au droit de la voie est inconnue. Ne pas raccourcir la rampe
    # à partir de la seule dénivelée globale du bâtiment.
    longueur = 100 * max(h, conv.hauteur_sous_sol_m) / pente
    from .rampe_laterale import laterale
    from .manoeuvres import EMPATTEMENT, RACCORD, RAYON, profil_vertical, tester_places
    calages = getattr(scene, "plateformes", {})
    refs = {o.ref for o in scene.of("batiment_emprise")}
    plancher = (round(min(calages[r]["rdc_m"] for r in refs) - conv.hauteur_sous_sol_m, 2)
                if refs and refs <= calages.keys() else None)
    avant = getattr(session, "lacunes", 0)
    if not ss.get("places_niveau_moins2") and places:
        essai = laterale(scene, conv, longueur, len(places), session, plancher, raccord_m=RACCORD)
        # Une descente plus douce peut décaler la traverse et conserver une rangée entière.
        # Mesurer chaque tracé sur la même grille native, à programme et largeur constants.
        if getattr(session, "fond", None) is not None:
            for demi_travees in (1, 2, 3, 4):
                if essai and len(essai[3]) == len(places):
                    break
                autre = laterale(scene, conv, longueur, len(places), session, plancher, raccord_m=RACCORD,
                                 prolongement_m=demi_travees * conv.place_largeur_m / 2)
                if autre and (not essai or len(autre[3]) > len(essai[3])):
                    essai = autre
        # Une rue aval peut déboucher entre deux planchers. Garder les deux
        # raccords et dimensionner chaque descente depuis son seuil mesuré.
        if (plancher is not None and getattr(session, "fond", None) is not None
                and (not essai or len(essai[3]) < len(places))):
            aval = _depuis_aval(scene, conv, session, plancher, len(places))
            if aval and (not essai or len(aval[3]) > len(essai[3])):
                essai = aval
                if len(aval[3]) == len(places):
                    longueur = 2 * RACCORD + 1e-5
        if not essai or len(essai[3]) < len(places):
            court = laterale(scene, conv, longueur, len(places), session, plancher)
            if court and (not essai or len(court[3]) > len(essai[3])):
                essai = court
        if essai:
            acces, emprise, allee, cases = essai
            profil, utile, denivele, inclinaison = _profil_descente(scene, session, acces, plancher)
            complet = len(cases) == len(places)
            if (inclinaison is not None and 0 < inclinaison <= pente + 1e-6
                    and _places_reliees(cases, [allee], conv.place_largeur_m) == len(cases)):
                if not complet:
                    return {"reliees": None, "total": len(places), "longueur_m": round(utile, 2),
                            "essai_reliees": len(cases),
                            "motif": f"Autre tracé depuis la rue, non retenu · {len(cases)} places reliées "
                                     f"sur {len(places)}. Accès au plan affiché non démontré."}
                largeur_note = ""
                if (desserte and logements >= (desserte.get("seuil_logements") or 0)
                        and (desserte.get("largeur_min_m") or 0) > w):
                    from dataclasses import replace
                    large = desserte["largeur_min_m"]
                    alternative = laterale(scene, replace(conv, rampe_largeur_m=large),
                                           longueur, len(places), session, plancher)
                    source = " · ".join(str(x) for x in (desserte.get("article"),
                                        f"p. {desserte['page_pdf']}" if desserte.get("page_pdf") else "") if x)
                    largeur_note = f" Voirie de {large:g} m" + (f" ({source})" if source else "")
                    largeur_note += ". Application à la rampe à confirmer."
                    if alternative:
                        largeur_note += f" Essai à {large:g} m · {len(alternative[3])} places reliées en plan."
                vertical = profil_vertical(utile, denivele, pente)
                palier_bas = conv.allee_largeur_m
                manoeuvre = tester_places(acces, allee, cases, virages_a_plat=True)
                comparaison = None
                # Dimension d’essai, pas un minimum réglementaire. Le plan affiché
                # ne peut perdre ni une place, ni une trajectoire déjà démontrée.
                profond = max(palier_bas, math.ceil((RAYON + EMPATTEMENT) * 2) / 2)
                if (vertical and profond > palier_bas and getattr(session, "fond", None) is not None
                        and manoeuvre["places_avec_trajectoire"] < len(cases)):
                    essai_palier = _agrandir_palier(scene, conv, session, plancher, longueur, len(places), pente, profond)
                    candidats = [(profond, essai_palier)] if essai_palier else []
                    if not essai_palier or len(essai_palier[0][3]) < len(places):
                        # Décaler la traverse d'une largeur de place change la position des files.
                        # Explorer un palier intermédiaire au mètre entier sur les mêmes limites.
                        intermediaire = max(palier_bas, math.floor((palier_bas + profond) / 2 + 0.5))
                        autre_travee = _agrandir_palier(
                            scene, conv, session, plancher, longueur, len(places), pente, intermediaire,
                            prolongement=conv.place_largeur_m, recherche_etendue=True)
                        if autre_travee:
                            candidats.append((intermediaire, autre_travee))
                            # Un trajet complet peut encore consommer trop de pleine terre.
                            # Affiner au décimètre, à véhicule et largeur de place constants.
                            if (minimum_sol is not None and len(autre_travee[0][3]) == len(places)
                                    and _sol_disponible(scene, autre_travee[0]) < minimum_sol):
                                for retrait in (0.1, 0.2):
                                    court = max(palier_bas, intermediaire - retrait)
                                    for decalage in (conv.place_largeur_m, max(0, conv.place_largeur_m - 0.1)):
                                        compact = _agrandir_palier(
                                            scene, conv, session, plancher, longueur, len(places), pente, court,
                                            prolongement=decalage, recherche_etendue=True, minimum_sol=minimum_sol)
                                        if compact:
                                            candidats.append((court, compact))
                    for profondeur, (autre, profil_autre, raccord_autre, manoeuvre_autre) in candidats:
                        dessinees = len(autre[3])
                        atteintes = manoeuvre_autre["places_avec_trajectoire"]
                        reference = manoeuvre["places_avec_trajectoire"]
                        mieux_au_sol = False
                        if dessinees == len(places) and atteintes == reference and minimum_sol is not None:
                            avant = manoeuvre["changements_de_sens"]
                            apres = manoeuvre_autre["changements_de_sens"]
                            mieux_au_sol = (
                                _sol_disponible(scene, autre) > _sol_disponible(scene, essai) + 1e-6
                                and sum(v <= 3 for v in apres) >= sum(v <= 3 for v in avant)
                                and max(apres, default=0) <= max(avant, default=0))
                        if dessinees == len(places) and (atteintes > reference or mieux_au_sol):
                            essai = autre
                            acces, emprise, allee, cases = autre
                            profil, utile, denivele, inclinaison = profil_autre
                            vertical, manoeuvre, palier_bas = raccord_autre, manoeuvre_autre, profondeur
                        elif 0 < atteintes and dessinees < len(places) and (
                                comparaison is None or atteintes > comparaison["atteintes"]):
                            comparaison = dict(profondeur_m=profondeur, places_au_plan=dessinees, atteintes=atteintes,
                                               schema_svg=manoeuvre_autre["schema_svg"], numeros=manoeuvre_autre["numeros"],
                                               changements_de_sens=manoeuvre_autre["changements_de_sens"])
                n = manoeuvre["places_avec_trajectoire"]
                trajectoire = manoeuvre.pop("exemple")
                if trajectoire:
                    from labuse.geo import to_4326
                    manoeuvre["ligne_lonlat"] = list(to_4326(scene.frame.to_world(LineString(trajectoire))).coords)
                if vertical is None:
                    avis = "Sous-sol non faisable avec cette rampe, ces paliers et les raccords du véhicule testé."
                elif n == 0:
                    avis = f"Aucun trajet trouvé vers les {len(cases)} places en finissant la descente avant de tourner."
                elif n == len(cases):
                    avis = f"Le tracé dessert les {n} places en plan avec le véhicule testé et respecte les raccords de pente."
                else:
                    avis = f"Raccords dessinés, giration démontrée pour {n} places sur {len(cases)} depuis le seuil."
                reprises = manoeuvre["changements_de_sens"]
                if reprises and max(reprises) > 3:
                    faciles = sum(r <= 3 for r in reprises)
                    avis = (f"{n} places atteintes sur {len(cases)} en tournant à plat, dont {faciles} avec trois changements de sens au plus."
                            if vertical else avis)
                _remplacer_niveau(scene, essai)
                return {"reliees": len(cases), "total": len(places), "longueur_m": round(utile, 2),
                        "rampe": Objet("rampe", acces, niveau=-1), "profil_m": profil,
                        "raccord": vertical, "manoeuvre": manoeuvre, "avis": avis,
                        "seuil_m": profil[0][1], "plancher_m": plancher, "denivele_m": denivele,
                        "pente_pct": vertical["pente_pct"] if vertical else round(inclinaison, 2), "largeur_m": w,
                        "palier_haut_m": 2, "palier_bas_m": palier_bas, "autre_palier": comparaison,
                        "motif": (f"Seuil IGN {profil[0][1]:.2f} m · −1 supposé {plancher:.2f} m · "
                                  f"descente de {utile:.2f} m à {inclinaison:.1f} % en moyenne · largeur {w:g} m · "
                                  f"paliers de 2 et {palier_bas:g} m").replace(".", ",")
                                 + ". " + avis + (f" Jusqu’à {max(reprises)} changements de sens sur les trajets trouvés." if reprises else "") + " Raccord à la chaussée et obstacles en hauteur à vérifier." + largeur_note}
    rampe, n = rampe_droite(scene, longueur, w, places, allees, conv.place_largeur_m)
    if n < len(places) and not ss.get("places_niveau_moins2"):
        solution = _composer(scene, conv, longueur, len(places))
        if solution is not None:
            rampe = _remplacer_niveau(scene, solution)
            n = len(places)
    if rampe is None:
        lacune = plancher is None or getattr(session, "lacunes", 0) > avant
        return {"reliees": None, "total": len(places), "longueur_m": round(longueur, 2),
                "motif": ("Données altimétriques incomplètes. Liaison entre voie et sous-sol non démontrée."
                          if lacune else "Aucune rampe droite complète reliant la voie aux allées n’a été démontrée.")}
    return {"reliees": n, "total": len(places), "longueur_m": round(rampe.area / w, 2),
            "rampe": Objet("rampe", rampe, niveau=-1),
            "motif": "Continuité géométrique au niveau −1. Paliers, giration et pente réelle restent à valider."}
