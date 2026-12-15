"""Logements desservis directement depuis les noyaux dans la bande utile d'un toit à deux ou quatre pans."""
from collections import Counter
from copy import copy
from dataclasses import replace

from shapely.geometry import box

from .controles import HAUTEUR_HABITABLE_M, PLANCHER_COMBLES_M
from .geometrie import Frame, Objet, scene_depuis

# Saint-Denis, articles 10 et 11. Pas d'extrapolation à un sous-secteur.
ARTICLES = {"UI": "Ui.10 et 11 p. 56–57, XVI p. 17", "UH": "Uh.11 p. 74", "UM": "Um.11 p. 69"}


def applicable(regles):
    return getattr(regles, "insee", "") == "97411" and regles.zone.upper() in ARTICLES


def bande(profondeur, montee):
    """Le plancher est horizontal. On déduit son épaisseur de la hauteur en chaque point."""
    if profondeur <= 0 or not .15 * profondeur <= montee <= .50 * profondeur:
        return 0.
    return profondeur * max(0., 1 - (HAUTEUR_HABITABLE_M + PLANCHER_COMBLES_M) / montee)


def emplacements(scene, cv, regles, n):
    """Un module de part et d'autre d'une cage, sans traverser un autre noyau."""
    for bat in scene.of("batiment_emprise"):
        ref = bat.ref
        montee = scene.montees_combles.get(ref, regles.hauteur_faitage.valeur - cv.hauteur_egout_m(n))
        if sum(o.ref == ref for o in scene.of("batiment_emprise")) != 1:
            continue
        noyaux = [o for o in scene.of("noyau") if o.ref == ref and o.niveau == n-1]
        if not noyaux or any(o.ref == ref and o.niveau >= n for o in scene.of("module")):
            continue
        axe = Frame.depuis(bat.geom_local)
        # XVI p. 17. Un versant du NE au NO. Sur les axes nord-sud,
        # deux croupes de pente 100 % ferment les pignons.
        croupes = abs((axe.angle_deg+scene.frame.angle_deg+90)%180-90) > 45
        g = axe.to_local(bat.geom_local)
        x0, y0, x1, y1 = g.bounds
        if x1-x0 <= y1-y0+.001 or g.geom_type!="Polygon" or (x1-x0)*(y1-y0)-g.area > 1e-5:
            continue
        if croupes:
            garde = HAUTEUR_HABITABLE_M + PLANCHER_COMBLES_M + .01
            x0 += garde
            x1 -= garde
        if x1 <= x0:
            continue
        utile = bande(y1-y0, montee) - .02  # 1 cm de garde par rive après reprojection
        if utile < cv.largeur_coursive_m:
            continue
        milieu = (y0+y1)/2
        zone = box(x0, milieu-utile/2, x1, milieu+utile/2)
        cages = sorted((axe.to_local(o.geom_local).bounds for o in noyaux))
        profondeur = getattr(scene, "profondeurs_ailes", {}).get(ref, cv.profondeur_m)
        local = replace(cv, profondeur_m=profondeur)
        for i, (a, bas, b, haut) in enumerate(cages):
            if bas > milieu-utile/2 or haut < milieu+utile/2 or b-a < cv.largeur_coursive_m:
                continue
            arrivee = zone.intersection(box(a, bas, b, haut))
            if a<x0-1e-6 or b>x1+1e-6:
                continue
            if not any(axe.to_local(o.geom_local).buffer(1e-6).covers(arrivee) for o in noyaux):
                continue
            for bord, signe, fin in [(a,-1,max(x0,cages[i-1][2]) if i else x0),
                                     (b,1,min(x1,cages[i+1][0]) if i+1<len(cages) else x1)]:
                longueur = (fin-bord)*signe
                if longueur >= local.profondeur_logement_m()-1e-7:
                    yield ref, axe, arrivee, bord, signe, milieu, utile, local, longueur


def ajouter(scene, cv, regles, n, exclus=()):
    commande = cv.commande
    nombres = Counter(o.type_logement for o in scene.of("module"))
    parts = commande.parts if commande else nombres.copy()
    total = sum(parts.values())
    occupes, ajouts = [], []
    for ref, axe, hall, bord, sens, y, utile, local, longueur in emplacements(scene, cv, regles, n):
        if ref in exclus:
            continue
        base = sum(nombres[t] for t in parts)
        ordre = sorted(parts, key=lambda t: (nombres[t]*total-parts[t]*(base+1), t))
        for t in ordre:
            if cv.modules[t].duplex:
                continue
            largeur, prof = local.largeur_module(t), local.profondeur_logement_m()
            if largeur > utile or prof > longueur+1e-7:
                continue
            double = (t in ("Studio", "T1") and 2*largeur <= utile and (not commande or commande.accepte(nombres+Counter({t:2}),final=True)))
            logement = axe.to_world(box(bord, y-(largeur if double else largeur/2), bord+sens*prof, y+(largeur if double else largeur/2)))
            if any(logement.intersection(g).area > 1e-6 for g in occupes):
                continue
            if not double and commande and not commande.accepte(nombres + Counter({t: 1}), final=True):
                continue
            palier = axe.to_world(hall)
            if not any(o.kind == "noyau" and o.geom_local.equals_exact(palier, 1e-7) for o in ajouts):
                ajouts.append(Objet("noyau", palier, n, ref=ref, comble=True))
            for centre in ((y-largeur/2,y+largeur/2) if double else (y,)):
                lot = axe.to_world(box(bord, centre-largeur/2, bord+sens*prof, centre+largeur/2))
                ajouts.append(Objet("module", lot, n, t, ref, comble=True))
                occupes.append(lot)
                nombres[t] += 1
            break
    for o in ajouts:
        scene.ajouter(o)
    return len(occupes)


def explorer(plans, regles, conv, objectif, repartition, mode, niveaux_ss, type_projet, cotes):
    from .moteur import _evaluer, _clef
    from .controles import ratio_combles
    from .capacite_terrain import examiner
    resultats, cache = [], {}
    for _, paquet, forme, n, fraction in plans:
        source = paquet[0]
        cv = getattr(source, "conv_etude", None) or conv
        ui = regles.zone.upper()=="UI"
        if ui and (cv.toiture!="pente" or not regles.hauteur_faitage.validee
                   or not regles.hauteur_faitage.citation_complete or n < 4):
            continue
        if ((not ui and (n > 2 or not ratio_combles(cv, regles, n)[0])) or source.parking_rdc or
                any(o.comble or (o.kind == "module" and cv.modules[o.type_logement].duplex)
                    for o in source.objets)):
            continue
        scene = scene_depuis(source.terrain_etude, source.frame)
        scene.terrain_etude = source.terrain_etude
        scene.objets = [copy(o) for o in source.objets if o.kind in
                        {"module","coursive","batiment_emprise","noyau","sol_couvert","mur_limite"}]
        for attr in ("implantation_pente", "profondeurs_ailes", "villas"):
            if hasattr(source, attr):
                setattr(scene, attr, getattr(source, attr))
        scene.combles_mesures = True
        scene.montees_combles = {}
        if ui:
            for bat in scene.of("batiment_emprise"):
                cadre = Frame.depuis(bat.geom_local)
                _,bas,_,haut = cadre.to_local(bat.geom_local).bounds
                scene.montees_combles[bat.ref] = min((haut-bas)/2,regles.hauteur_faitage.valeur-cv.hauteur_egout_m(n))
        if not ajouter(scene, cv, regles, n):
            continue
        # Une aile sans hauteur disponible ne doit pas condamner les autres.
        # Recomposer entièrement les types sur les corps encore admissibles.
        exclus = set()
        while True:
            scene.finaliser_monde()
            _, mesures = examiner(scene, cv, regles, cotes, cache)
            admis = {m["ref"] for m in mesures if "hauteurs" in m}
            echecs = {o.ref for o in scene.of("module") if o.comble} - admis
            if not echecs:
                break
            for ref in sorted(echecs):
                sommet = regles.hauteur_faitage.valeur - cv.hauteur_egout_m(n)
                # Refaire le dessin à chaque abaissement du faîtage, par pas de 5 cm.
                h = scene.montees_combles.get(ref, sommet) - .05
                if h <= HAUTEUR_HABITABLE_M + PLANCHER_COMBLES_M:
                    exclus.add(ref)
                else:
                    scene.montees_combles[ref] = h
            scene.objets = [o for o in scene.objets if not o.comble]
            if not ajouter(scene, cv, regles, n, exclus):
                break
        if not any(o.comble for o in scene.of("module")):
            continue
        p, _ = _evaluer(scene.terrain_etude, scene.frame, cv, regles, forme, n, fraction,
                        repartition, mode, niveaux_ss, type_projet, scene_preparee=scene)
        if not p or p[1].logements <= paquet[1].logements or not any(o.comble for o in p[0].of("module")):
            continue
        p[0].conv_etude = cv
        resultats.append((_clef(objectif, p[5], p[1], n, forme, fraction), p, forme+"_et_combles", n, fraction))
    return resultats
