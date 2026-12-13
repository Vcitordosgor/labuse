"""Comparer les implantations déjà contrôlées sur le relief mesuré, sans modifier la demande."""
from math import ceil, floor

from .plateformes import caler
from .hauteurs_terrain import plafonds, relever, verifier, reference, complet


def bornes(bas, haut, mediane, marge, terrassement):
    """Cote la plus proche de la médiane dans l'intervalle admissible, arrondie vers l'intérieur."""
    if marge < 0:
        return None
    mini = ceil((haut - terrassement) * 100 - 1e-8) / 100
    maxi = floor((bas + min(marge, terrassement)) * 100 + 1e-8) / 100
    if mini > maxi:
        return None
    return min(maxi, max(mini, round(mediane, 2)))


def limite_terrassement(regles, conv):
    # Saint-Denis, dispositions générales XV p.16 et XXI p.22.
    # Moins de trois mètres de déblai, même sans mur apparent. Le contrôle
    # local ne démontre ni les cumuls de murs ni les distances entre talus.
    if regles.insee == "97411":
        return 2.99
    demi_etage = conv.hauteur_etage_m / 2
    return min(1.5, demi_etage) if regles.insee == "97404" else demi_etage


def marge_prospect(scene, regles, ref, sommet, bas, fond, cache):
    """Le remblai aval consomme également la marge du prospect mesuré au plan."""
    from .controles import contact_limite_m
    pc = regles.prospect_chiffre or {}
    terrain = scene.terrain_etude
    separatives, voie = pc.get("separatives"), pc.get("voie")
    local = regles.insee == "97411" and regles.zone.upper() in {"UI", "UM", "UH", "UJ"}
    if local and not separatives:
        page = {"UM": 67, "UH": 73, "UJ": 61}.get(regles.zone.upper(), 55)
        separatives = dict(fraction=.5, article=f"Article {regles.zone.capitalize()}.7", page_pdf=page)
    marges = []
    for o in scene.of("batiment_emprise"):
        if o.ref != ref:
            continue
        if separatives and separatives.get("fraction"):
            for i, bord in enumerate(getattr(terrain, "autres_edges", ())):
                if i in terrain.mitoyennes and contact_limite_m(o.geom_world, bord) >= 1:
                    continue
                if local:
                    from .hauteurs_terrain import plafond_limite
                    if o.geom_world.distance(bord) < 4 - 1e-6:
                        return None, {}
                    info = plafond_limite(o.geom_world, bord, fond, cache)
                    if info is None:
                        return None, {}
                    marges.append((round(info["plafond_altim_m"] - bas - sommet, 2), {**separatives, **info}))
                else:
                    marges.append((o.geom_world.distance(bord)/separatives["fraction"] - sommet, separatives))
        if voie and not terrain.voie_hypothese:
            for bord in terrain.voie_edges:
                marges.append((o.geom_world.distance(bord) + voie["ligne_m"] - sommet, voie))
    return min(marges, key=lambda x: x[0], default=(float("inf"), {}))


def examiner(scene, conv, regles, cotes, cache):
    empreintes = tuple((o.ref, o.geom_world.wkb) for o in scene.of("batiment_emprise"))
    if not empreintes or cotes.fond is None:
        return None, []
    if empreintes not in cache:
        cache[empreintes] = (caler(cotes, scene, groupes_lies=True), relever(scene, cotes.fond, regles))
    mesures, faces = cache[empreintes]
    if not faces or not mesures or any(ref not in mesures for ref, _ in empreintes):
        return None, []
    plateformes = {}
    controle = []
    limite = limite_terrassement(regles, conv)
    groupes = {}
    for ref, z in sorted(mesures.items()):
        niveaux = [o.niveau for o in scene.objets if o.ref == ref and not o.comble
                   and o.kind in ("module", "noyau", "rdc_activite", "coursive") and o.niveau is not None]
        if not niveaux:
            return None, []
        n = max(niveaux) + 1
        limites = plafonds(regles, conv, n)
        regles_h = [(plafond - h, r) for _, h, plafond, r in limites]
        if not complet(regles, conv, limites):
            return None, []
        marge, regle = min(regles_h, key=lambda x: x[0])
        bas, haut = min(z["min_m"], faces[ref]["facade_min_m"]), z["max_m"]
        prospect, source = marge_prospect(scene, regles, ref, conv.hauteur_sommet_m(n), bas, cotes.fond, cache)
        if prospect is None:
            return None, []
        article, page = regle.article, regle.page_pdf
        if prospect < marge:
            marge = prospect
            article, page = source.get("article") or "Prospect", source.get("page_pdf")
        cote = bornes(bas, haut, z["rdc_m"], marge, limite)
        seuil = limite + min(marge, limite)
        ligne = dict(ref=ref, denivele_m=round(haut-bas, 2), seuil_m=round(seuil, 2),
                     marge_m=round(marge, 2), article=article, page=page,
                     plafond_m=regle.valeur, niveaux=n, limite_m=round(limite, 2))
        ligne.update(**faces[ref], rdc_initial_m=z["rdc_m"], a_plat=verifier(faces[ref], z, z["rdc_m"], limites))
        if "plafond_altim_m" in source:
            ligne["prospect_limite"] = {k:source[k] for k in ("plafond_altim_m", "limite_altim_m", "distance_m", "article", "page_pdf")}
        controle.append(ligne)
        groupes.setdefault(z["groupe"], []).append((ligne, cote, limites, bas))
    for groupe in groupes.values():
        if any(cote is None for _, cote, _, _ in groupe):
            continue
        commune = min(cote for _, cote, _, _ in groupe)
        for ligne, _, limites, bas in groupe:
            ref = ligne["ref"]
            z = mesures[ref]
            hauteurs = verifier(faces[ref], z, commune, limites)
            if any(not h["conforme"] for h in hauteurs):
                continue
            if "prospect_limite" in ligne:
                prospect = ligne["prospect_limite"]
                prospect["sommet_altim_m"] = round(commune + conv.hauteur_sommet_m(ligne["niveaux"]), 2)
                if prospect["sommet_altim_m"] > prospect["plafond_altim_m"]:
                    continue
            ligne.update(hauteurs=hauteurs, rdc_m=commune, deblai_m=round(max(0., z["max_m"]-commune), 2),
                         remblai_m=round(max(0., commune-bas), 2))
            plateformes[ref] = {k:v for k,v in z.items() if k != "groupe"}
            plateformes[ref]["rdc_m"] = commune
    return (plateformes if len(plateformes) == len(mesures) else None), controle


def expose(scene, bleu):
    """Le bleu n’est pas une interdiction. Tester le scénario d’évitement sans coefficient forfaitaire."""
    return any(o.geom_world.intersection(bleu).area > 1e-6 for o in scene.objets
               if o.geom_world is not None and o.kind in {
                   "batiment_emprise", "place", "allee", "acces", "rampe", "sous_sol_emprise"})


def choisir(faisables, cotes, regles, conv):
    """Une plateforme par groupe de bâtiments jointifs. Les corps séparés peuvent être étagés."""
    cache = {}
    tries = sorted(faisables, key=lambda it: (-it[1][1].logements, len(it[1][0].of("batiment_emprise")), it[3]))
    maximum = tries[0][1][1].logements
    bilan = dict(maximum_reglementaire=maximum, capacite_terrain=None, initial=[], retenu=[], examines=0)
    bilan["hypothese"] = (
        "Déblai et remblai bornés à 2,99 m par plateforme. PLU XV p. 16 et XXI p. 22. "
        "Cumul des soutènements, espacement des talus et accès à vérifier."
        if regles.insee == "97411" else
        "Un demi-étage au plus de déblai et de remblai par plateforme par hypothèse. Règle locale, soutènements et accès à vérifier.")
    if cotes.fond is None:
        bilan["motif"] = "Données de relief insuffisantes pour contrôler les plateformes."
        return [], bilan
    if not reference(regles):
        bilan["motif"] = "La référence de hauteur de cette zone n’est pas vérifiée."
        return [], bilan
    retenus = []
    terrain = tries[0][1][0].terrain_etude
    bleu = terrain.ppr_bleue
    partiel = bleu is not None and 0 < bleu.area < terrain.aire_dessin_m2 - 0.01
    bilan["bleu_m2"] = round(bleu.area, 1) if bleu is not None else 0
    bilan["hors_bleu"] = None
    for it in tries:
        if it[1][1].logements < 2:
            continue
        if len(retenus) >= 3 and partiel:
            if expose(it[1][0], bleu):
                continue
        scene = it[1][0]
        cv = getattr(scene, "conv_etude", None) or conv
        plateformes, details = examiner(scene, cv, regles, cotes, cache)
        if not bilan["examines"]:
            bilan["initial"] = details
        bilan["examines"] += 1
        if not plateformes or not it[1][4] or any(c.resultat == "Échoué" for c in it[1][2]):
            continue
        scene.plateformes_retenues = plateformes
        if not retenus:
            bilan.update(capacite_terrain=it[1][1].logements, retenu=details)
        retenus.append(it)
        if partiel and bilan["hors_bleu"] is None and not expose(scene, bleu):
            bilan["hors_bleu"] = it[1][1].logements
        if len(retenus) >= 3 and (not partiel or bilan["hors_bleu"] is not None):
            break
    if not retenus:
        bilan["motif"] = ("Aucune implantation contrôlée ne tient dans les limites de terrassement et de hauteur."
                          if bilan["initial"] else "Relief ou hauteur non vérifiable sur ce dessin.")
    return retenus[:3], bilan


def bandes(fond, zone, amplitude, decalage):
    """Polygones par tranches d'altitude, dans la zone déjà nette de risques et de retraits."""
    import numpy as np
    from rasterio.features import shapes
    from shapely.geometry import shape
    from shapely.ops import transform

    if amplitude <= 0 or zone.is_empty:
        return []
    masque = np.isfinite(fond.valeurs)
    tranches = np.zeros(fond.valeurs.shape, dtype=np.int32)
    tranches[masque] = np.floor(fond.valeurs[masque] / amplitude + decalage).astype(np.int32)
    parties = []
    for geo, _ in shapes(tranches, mask=masque, transform=fond.transform):
        p = shape(geo)
        if p.area < 60:
            continue
        if fond.projection is not None:
            p = transform(lambda x, y: fond.projection.transform(x, y, direction="INVERSE"), p)
        # Éviter qu’un bord exactement sur la maille ne prenne la cellule voisine.
        g = p.buffer(-0.01).intersection(zone)
        parties.extend(x for x in getattr(g, "geoms", [g]) if x.geom_type == "Polygon" and x.area >= 60)
    return sorted(parties, key=lambda g: (-g.area, g.bounds))


def composer(faisables, cotes, regles, conv, objectif, repartition, stationnement, niveaux_ss, type_projet):
    """Tester des corps séparés à des cotes différentes. Refaire le parking et tous les contrôles."""
    from copy import copy
    from shapely.ops import unary_union
    from . import moteur
    from .geometrie import Frame, scene_depuis, poser_dans_morceau
    from .controles import distance_requise

    candidats = []
    vus = set()
    for item in sorted(faisables, key=lambda it: -it[1][1].logements):
        source, n = item[1][0], item[3]
        terrain = source.terrain_etude
        if terrain.mitoyennes or n in vus or not (regles.hauteur_egout.validee or regles.hauteur_faitage.validee):
            continue
        vus.add(n)
        cv = getattr(source, "conv_etude", None) or conv
        limites = plafonds(regles, cv, n)
        if not complet(regles, cv, limites):
            continue
        marge = min(plafond - h for _, h, plafond, _ in limites)
        borne = limite_terrassement(regles, cv)
        amplitude = borne + min(marge, borne)
        zone = unary_union([terrain.zone_implantation, *terrain.zone_morceaux])
        ecart = cv.retrait_inter_barre_m
        if regles.distance_constructions.est_chiffrable:
            ecart = max(ecart, distance_requise(regles.distance_constructions, n, cv)[0])
        for offset in (0., .5):
            parts = bandes(cotes.fond, zone, amplitude, offset)
            if not parts:
                continue
            frame = Frame.depuis(parts[0])
            scene = scene_depuis(terrain, frame)
            scene.terrain_etude = terrain
            poses = 0
            for part in parts[:24]:
                g = frame.to_local(part)
                if poses:
                    deja = unary_union([o.geom_local for o in scene.of("batiment_emprise")])
                    g = g.difference(deja.buffer(ecart))
                g = max(getattr(g, "geoms", [g]), key=lambda x: x.area, default=None)
                if g is None or g.geom_type != "Polygon" or g.area < 60:
                    continue
                if not poser_dans_morceau(scene, cv, g, repartition=repartition, niveaux=n, ref=f"P{poses+1}"):
                    continue
                poses += 1
            if not poses:
                continue
            # Retirer une barre entière si les surfaces ou le stationnement ne tiennent pas.
            for nombre in range(poses, 0, -1):
                essai = copy(scene)
                refs = {f"P{i+1}" for i in range(nombre)}
                essai.objets = [copy(o) for o in scene.objets if o.ref in refs]
                paquet, candidat = moteur._evaluer(
                    terrain, frame, cv, regles, "barres_multiples", n, 1., repartition,
                    stationnement, niveaux_ss, type_projet, scene_preparee=essai)
                if paquet is not None:
                    paquet[0].conv_etude = cv
                    cle = moteur._clef(objectif, paquet[5], paquet[1], n, "barres_multiples", 1.)
                    candidats.append((cle, paquet, "barres_multiples", n, 1.))
                    break
        if len(vus) >= 3:
            break
    return candidats
