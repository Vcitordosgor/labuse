"""Simulations patrimoniales conditionnelles. Aucune attribution de secteur par adresse."""
from dataclasses import replace
from math import atan2, ceil, degrees, floor
from statistics import median

from shapely.ops import unary_union
from shapely.errors import GEOSException

from . import moteur
from .geometrie import Frame, alignement_brise
from .regles import charger
from .relief_terrain import charger_projet
from .terrain import zone_pour
from .uavap import _SECTEURS


def cote_voie(terrain, fond):
    if not terrain.voie_edges or fond is None:
        return None
    mesures = [fond.sous_emprise(g) for g in terrain.voie_edges]
    if not all(mesures):
        return None
    return floor(100 * min(map(min, mesures))) / 100


def calage(zs, voie, conv, n, he, h):
    # Hypothèse de terrassement de Saint-Denis. Comparer les cotes absolues,
    # sans substituer la médiane de la parcelle au point bas de la voie.
    if not zs or voie is None:
        return None
    egout = conv.hauteur_egout_m(n)
    sommet = conv.hauteur_sommet_m(n)
    if n > 1 and sommet-egout > egout/2 + 1e-8:
        return None
    bas = ceil((max(zs)-2.99)*100)/100
    haut = floor(100*min(min(zs)+3, voie+he-egout, voie+h-sommet)+1e-7)/100
    if bas > haut:
        return None
    rdc = max(bas, min(haut, round(median(zs), 2)))
    return dict(rdc_m=rdc, egout_m=round(rdc+egout-voie, 2), sommet_m=round(rdc+sommet-voie, 2))


def axes(t, mit, zone, continu):
    frame = Frame.depuis(zone)
    if not mit:
        return [frame, replace(frame, angle_deg=frame.angle_deg+90)]
    g = t.autres_edges[mit[0]]
    if len(mit) == 2 and not continu:
        g = alignement_brise(g, t.autres_edges[mit[1]])
    (x, y), (u, v) = g.coords[0], g.coords[-1]
    angle = degrees(atan2(v-y, u-x)) + (90 if continu else 0)
    return [replace(frame, angle_deg=angle+d) for d in (0, 180)]


def limite_reelle(anneau, bord):
    """Retrouver la portion cadastrale dont la classification a simplifié les sommets."""
    from shapely.geometry import Point, LineString
    from shapely.ops import substring
    a, b = [anneau.project(Point(bord.coords[i])) for i in (0, -1)]
    if a == b:
        return bord
    lo, hi = sorted((a, b))
    if hi-lo <= anneau.length/2:
        arc = substring(anneau, lo, hi)
    else:
        arc = LineString([*substring(anneau, hi, anneau.length).coords, *substring(anneau, 0, lo).coords])
    if arc.hausdorff_distance(bord) > .05:
        return bord
    return arc


def _plateaux(terrain, conv, n, rep, voie, continu, maximum, cour):
    if cour:
        if continu:
            from .corps import front_cour
            for scene, cv in front_cour(terrain, conv, maximum, n, voie):
                from copy import deepcopy
                yield deepcopy(scene), cv, 1
                yield scene, cv, 2
        return
    for d in dict.fromkeys([conv.profondeur_m, *conv.profondeurs_essai]):
        cv = replace(conv, profondeur_m=d, toiture="pente", toiture_pente_m=round(.15*d, 3))
        scene = front(terrain, cv, n, rep, voie) if continu else None
        if not continu or scene is not None:
            yield scene, cv, 1


def plans(t, regles, conv, rep, maximum, n, recul, continu, *, voie=None, cour=False):
    laterales = tuple(i for i, nature in enumerate(t.autres_types)
                      if nature == "side" and t.autres_cadastrales[i])
    if continu:
        # Au-delà de la bande de 8 m, l'article 2 p. 59 autorise le retrait.
        if voie is None:
            yield from plans(t, regles, conv, rep, maximum, n, recul, False, voie=8.01, cour=cour)
        if len(laterales) != 2:
            return
    eligibles = [i for i, g in enumerate(t.autres_edges) if t.autres_cadastrales[i] and g.length >= 8.]
    essais = [laterales] if continu else [(), *((i,) for i in eligibles)]
    if not continu and voie is None and len(laterales) == 2:
        yield from plans(t, regles, conv, rep, maximum, n, recul, True, voie=recul, cour=cour)
    if not continu:
        from itertools import combinations
        essais.extend((i, j) for i, j in combinations(eligibles, 2)
                      if alignement_brise(t.autres_edges[i], t.autres_edges[j]) is not None)
    voie = recul if voie is None else voie
    for mit in essais:
        if len(mit) == len(t.autres_edges):
            continue
        terrain = replace(t, inset_m=0. if voie == 0 else t.inset_m, mitoyennes=mit, recul_voie_aretes=tuple(voie for _ in t.voie_edges))
        zone = zone_pour(terrain, recul_voie_m=voie,
                         reculs_autres=[0 if i in mit else recul for i in range(len(t.autres_edges))])
        if zone is None or zone.is_empty or zone.area < 60:
            continue
        terrain = replace(terrain, zone_implantation=zone, aire_zone_m2=zone.area, zone_morceaux=())
        il = dict(limites_max=len(mit), cotes="toutes", article="AVAP 2", page_pdf=58) if mit else None
        r = replace(regles, implantation_limite=il,
                    recul_voie=replace(regles.recul_voie, valeur=voie),
                    recul_separatives=replace(regles.recul_separatives, valeur=recul))
        for frame in ([None] if continu else axes(t, mit, zone, continu)):
            for scene, cv, ss in _plateaux(terrain, conv, n, rep, voie, continu, maximum, cour):
                forme = "traversante" if continu else "barre"
                try:
                    paquet, _ = moteur._evaluer(terrain, scene.frame if continu else frame, cv, r, forme, n, 1., rep,
                                             "sous_sol", ss, "collectif", maximum, scene_preparee=scene)
                except GEOSException:
                    # Une découpe invalide ne doit jamais compter comme un plan.
                    continue
                if not paquet:
                    continue
                sc, cap, controles, _, geo, *_ = paquet
                if not geo or any(c.resultat == "Échoué" for c in controles):
                    continue
                if cap.places_imposees is None or cap.places < cap.places_imposees:
                    continue
                bati = unary_union([o.geom_world for o in sc.of("batiment_emprise")])
                if bati.difference(zone).area > 1e-6 or any(
                        moteur.ctrl_mod.contact_limite_m(bati, t.autres_edges[i]) < 1 for i in mit):
                    continue
                if sc.of("place") or (not cour and (sc.sous_sol or {}).get("places_niveau_moins2")):
                    continue
                libres = unary_union([o.geom_world for o in sc.of("espace_libre")]).intersection(t.assiette)
                requis = .05 * cap.sdp_m2
                if max((g.area for g in getattr(libres, "geoms", [libres])), default=0) < requis:
                    continue
                if cour:
                    from .corps import verifier_proposition
                    if sc.logements_retires_stationnement or not verifier_proposition(paquet, maximum.commande, cv):
                        continue
                    if ss == 2 and not cap.places_niveau_moins2:
                        continue
                    cap.dessin_cour = [
                        dict(objet=o.kind, niveau=o.niveau, type=o.type_logement, forme=o.geom_world.wkt)
                        for o in sc.objets if o.geom_world is not None]
                yield bati, cv, cap, requis, mit


def comparer(session, terrain, conv, rep, maximum, secteur=None, *, cour=False):
    """Projets collectifs neufs ordinaires. Un seul corps, sans attique ni exception."""
    if terrain.assiette.geom_type != "Polygon" or terrain.assiette.is_empty:
        return dict(capacites=[dict(secteur=k, logements=None, motif="Assiette discontinue à étudier par îlot.")
                               for k in _SECTEURS if not secteur or secteur == k], voie_m=None)
    anneau = terrain.assiette.exterior
    terrain = replace(terrain, autres_edges=[limite_reelle(anneau, e) for e in terrain.autres_edges])
    fond = charger_projet(session, terrain)
    voie = cote_voie(terrain, fond)
    regles = charger("97411", "Uavap")
    cache, lignes = {}, []
    for nom, (ces, he, h, etages) in _SECTEURS.items():
        if secteur and nom != secteur:
            continue
        if nom != "S6" and 0 < (terrain.aire_union_m2 or terrain.aire_dessin_m2) < 200 and 0 < terrain.contenance_totale_m2 < 200:
            ces += 10
        resultat = dict(secteur=nom, ces=ces, he=he, h=h, logements=None)
        lignes.append(resultat)
        if voie is None:
            resultat["motif"] = "Cote de voie indisponible."
            continue
        if terrain.ppr_bleue is not None and not terrain.ppr_bleue.is_empty:
            resultat["motif"] = "Vérifier le plancher et le sous-sol en zone bleue."
            continue
        for n in range(etages+1, 0 if nom == "S5" else 1, -1):
            recul = 3 if nom == "S5" else 4 if n <= 2 else 5
            cle = n, recul, nom == "S2"
            if cle not in cache:
                cache[cle] = [(bati, cv, cap, requis, mit, fond.sous_emprise(bati))
                              for bati, cv, cap, requis, mit in plans(terrain, regles, conv, rep, maximum, *cle, cour=cour)]
            lots = list(cache[cle])
            if nom != "S3" and n >= 2:
                joint = (n, recul, "alignement")
                if joint not in cache:
                    cache[joint] = [(bati, cv, cap, requis, mit, fond.sous_emprise(bati))
                                    for bati, cv, cap, requis, mit in plans(terrain, regles, conv, rep, maximum,
                                                                          n, recul, True, voie=0., cour=cour)
                                    if any(moteur.ctrl_mod.contact_limite_m(bati, g) >= 1 for g in terrain.voie_edges)]
                lots.extend(cache[joint])
            for bati, cv, cap, requis, mit, zs in lots:
                if bati.area > terrain.aire_nette_m2 * ces / 100:
                    continue
                cal = calage(zs, voie, cv, n, he, h)
                if cal is None or cap.logements <= (resultat["logements"] or 0):
                    continue
                if getattr(maximum, "commande", None):
                    resultat["commande"] = maximum.commande.bilan(cap.par_type, cap.shab_par_type_m2)
                if cour:
                    resultat.update(dessin_cour=cap.dessin_cour, places_ss1=cap.places_niveau_moins1,
                                    places_ss2=cap.places_niveau_moins2)
                resultat.update(**cal, logements=cap.logements, par_type=cap.par_type, niveaux=n, surface_m2=cap.sdp_m2,
                                emprise_m2=round(bati.area, 2), places=cap.places, recul_m=recul,
                                voie_retrait_m=round(min(bati.distance(g) for g in terrain.voie_edges), 2),
                                arbres=ceil(((terrain.aire_union_m2 or terrain.aire_dessin_m2)-bati.area)/100),
                                minimum_places=0 if cap.logements <= 2 else cap.places_imposees,
                                commun_m2=ceil(requis*100)/100, limites=len(mit))
        if not resultat["logements"]:
            resultat["motif"] = ("Continuité entre limites latérales non démontrée." if nom == "S2"
                                 else "Aucun plan démontré avec ces retraits, hauteurs et places.")
    return dict(capacites=lignes, voie_m=voie, voie_supposee=terrain.voie_hypothese,
                front_m=round(sum(g.length for g in terrain.voie_edges), 2),
                source_relief=fond.libelle() if fond is not None else None)


def front(terrain, cv, n, rep, recul):
    """Corps traversant entre deux latérales. Les travées de rive suivent les pignons."""
    from shapely.geometry import box
    from .geometrie import scene_depuis, poser_aile, _bande_x
    if len(terrain.voie_edges) != 1:
        return
    voie = terrain.voie_edges[0]
    (x, y), (u, v) = voie.coords[0], voie.coords[-1]
    repere = Frame(x, y, degrees(atan2(v-y, u-x)))
    if repere.to_local(terrain.assiette).centroid.y < 0:
        repere = replace(repere, angle_deg=repere.angle_deg+180)
    scene = scene_depuis(terrain, repere)
    zone = scene.zone_local
    xmin, _, xmax, _ = zone.bounds
    y0 = max(p[1] for p in repere.to_local(voie).coords) + recul + terrain.inset_m + .02
    if recul == 0:
        if repere.to_local(voie).bounds[3] - repere.to_local(voie).bounds[1] > 1e-6:
            return
        y0 = 0.
    y1 = y0 + cv.profondeur_m
    bande = zone.intersection(box(xmin-1, y0, xmax+1, y1))
    if bande.geom_type != "Polygon" or bande.is_empty or bande.interiors:
        return
    cotes = [repere.to_local(terrain.autres_edges[i]) for i in terrain.mitoyennes]
    if any(bande.buffer(1e-6).intersection(g).length < y1-y0-1e-5 for g in cotes):
        return
    span = _bande_x(bande, y0+1e-7, y1-1e-7, xmin, xmax, pas=.1)
    if span is None:
        return
    a, b = span
    if not poser_aile(scene, cv, rect_xy=(a, y0, b, y1), axe="x", coursive_min=False,
                      repartition=rep, niveaux=n, ref="B"):
        return
    bati = scene.of("batiment_emprise")[0]
    lo, _, hi, _ = bati.geom_local.bounds
    if lo-bande.bounds[0] > 2 or bande.bounds[2]-hi > 2:
        return
    for o in scene.objets:
        if o is bati:
            continue
        l, bas, r, haut = o.geom_local.bounds
        g = bande.intersection(box(xmin-1 if abs(l-lo)<1e-6 else l, bas,
                                   xmax+1 if abs(r-hi)<1e-6 else r, haut))
        if g.geom_type != "Polygon" or g.is_empty or o.geom_local.difference(g).area > 1e-6:
            return
        o.geom_local = g
    bati.geom_local = bande
    if getattr(cv, "commande", None):
        scene.plateau_urbain = True
    for niveau in range(n):
        pieces = [o.geom_local for o in scene.objets if o.niveau == niveau]
        if unary_union(pieces).symmetric_difference(bande).area > 1e-6:
            return
    return scene


def publier(payload, session, terrain, conv, rep, maximum, *, hypotheses=None):
    """Le tableau reste distinct du plan pour le prix, y compris à la réouverture."""
    avap = payload["secteurs_avap"]
    secteur = avap.get("secteur")
    if getattr(maximum, "commande", None):
        payload["entrees"].update(programme_mode="maximum", programme_maximum=maximum.description())
    avap.update(comparer(session, terrain, conv, rep, maximum, secteur))
    if maximum:
        from .enveloppe import estimer
        fond = charger_projet(session, terrain)
        regles = charger("97411","Uavap")
        from .inondation_tri import lire
        zones_tri = lire(session, terrain.assiette)
        for ligne in avap["capacites"]:
            ligne["enveloppe"] = estimer(terrain, regles, conv, maximum, "collectif", fond, hypotheses,
                                         secteur=ligne["secteur"], voie=avap["voie_m"], zones_tri=zones_tri)
        from .refonte import VERSION, choisir_secteurs
        if VERSION and maximum.commande and not maximum.commande.villas and zones_tri == []:
            autres = comparer(session, terrain, conv, rep, maximum, secteur, cour=True)
            payload["recherche_conjointe"] = choisir_secteurs(avap, autres)
    avap["assiette_m2"] = round(terrain.aire_nette_m2, 2)
    avap["lignes"] = [s for s in avap["lignes"] if not s.startswith("AVAP art. 4")]
    avap["precisions"] = (
        "Simulation de collectif neuf, un bâtiment sans attique, un sous-sol. "
        "Rampe d’accès à confirmer par l’architecte. Vérifier les bâtiments de référence "
        "(un niveau supplémentaire au plus), balcons, angles de rue, jardins, arbres existants et protections. "
        "S4 au Bas de la Rivière, vérifier la cote du rempart. PLU Uavap.6 à 13 et XVII, AVAP art. 1 à 5. "
        "Aucun prix retenu sur ces hypothèses.")
    if avap.get("front_m") is not None:
        largeur = str(avap["front_m"]).replace(".", ",")
        avap["precisions"] += f" Front de voie détecté sur {largeur} m. Desserte à vérifier."
    for ligne in avap["capacites"]:
        if ligne["logements"] is not None:
            ligne["detail"] = (
                f"R+{ligne['niveaux']-1} · RDC {ligne['rdc_m']:.2f} m · emprise {ligne['emprise_m2']:.2f} m² "
                f"sur {avap['assiette_m2']:.2f} m² ({ligne['ces']} % maximum) · rue {ligne['voie_retrait_m']:.2f} m "
                f"· {ligne['limites']} limite(s) touchée(s) · retrait séparatif sinon {ligne['recul_m']} m "
                f"· espace commun requis {ligne['commun_m2']:.2f} m² · {ligne['arbres']} arbres à prévoir "
                f"· minimum {ligne['minimum_places']} places.").replace(".", ",").rstrip(",") + "."
            if ligne.get("dessin_cour"):
                ligne["detail"] += (
                    f" Cage côté cour et traversée réservée au rez-de-chaussée. {ligne['places_ss1']} places en R−1"
                    + (f" et {ligne['places_ss2']} en R−2" if ligne["places_ss2"] else "")
                    + ". Rampe et accès à confirmer par l’architecte.")
            if ligne.get("par_type"):
                ligne["detail"] += " " + " · ".join(f"{n} {t}" for t,n in ligne["par_type"].items() if n)
    if any(ligne.get("places_ss2") for ligne in avap["capacites"]):
        avap["precisions"] = avap["precisions"].replace("un sous-sol.", "un ou deux sous-sols selon le secteur.")
    if getattr(maximum, "commande", None):
        avap["precisions"] += " " + maximum.description()
    payload.pop("motif_hors_perimetre", None)
    payload["terrain"].pop("hors_perimetre", None)
    payload.update(hors_perimetre=False, statut_global="hypothèses patrimoniales",
                   verdict="Capacité selon le secteur",
                   message=(f"{secteur} · secteur déclaré par l'utilisateur, à vérifier sur le plan de l'AVAP"
                            if secteur else "Hypothèses distinctes · secteur à vérifier sur le plan de l'AVAP"))
    return payload
