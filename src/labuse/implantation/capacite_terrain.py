"""Comparer les implantations déjà contrôlées sur le relief mesuré, sans modifier la demande."""
from math import ceil, floor

from .plateformes import caler
from .hauteurs_terrain import plafonds, relever, verifier, reference, complet, toit_projet


def bornes(bas, haut, mediane, marge, terrassement, *, remblai=None):
    """Cote la plus proche de la médiane dans l'intervalle admissible, arrondie vers l'intérieur."""
    if marge < 0 and remblai is None:
        return None
    mini = ceil((haut - terrassement) * 100 - 1e-8) / 100
    maxi = floor((bas + min(marge, remblai if remblai is not None else terrassement)) * 100 + 1e-8) / 100
    if mini > maxi:
        return None
    return min(maxi, max(mini, round(mediane, 2)))


def limite_terrassement(regles, conv):
    # Saint-Denis, dispositions générales XV p.16 et XXI p.22.
    # Plancher créant de la surface à moins de 3 m sous le sol initial. Le contrôle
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
    local = regles.insee == "97411" and regles.zone.upper() in {"UI", "UM", "UH", "UJ", "UD"}
    if local and not separatives:
        page = {"UD": 42, "UM": 67, "UH": 73, "UJ": 61}.get(regles.zone.upper(), 55)
        separatives = dict(fraction=.5, article=f"Article {regles.zone.capitalize()}.7", page_pdf=page)
    marges = []
    for o in scene.of("batiment_emprise"):
        if o.ref != ref:
            continue
        if separatives and separatives.get("fraction"):
            for i, bord in enumerate(getattr(terrain, "autres_edges", ())):
                if i in terrain.mitoyennes and contact_limite_m(o.geom_world, bord) >= 1:
                    if local and regles.zone.upper() == "UD":
                        marges.append((18. - sommet, dict(article="Article Ud.7", page_pdf=42)))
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


def examiner(scene, conv, regles, cotes, cache, *, cibles=None):
    empreintes = tuple((o.ref, o.geom_world.wkb) for o in scene.of("batiment_emprise"))
    if not empreintes or cotes.fond is None:
        return None, []
    if empreintes not in cache:
        cache[empreintes] = (caler(cotes, scene, groupes_lies=True), relever(scene, cotes.fond, regles, conv))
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
        face = faces[ref].copy()
        limites = toit_projet(scene, ref, face, plafonds(regles, conv, n), conv, regles, n)
        face.pop("_profil", None)
        bas, haut = min(z["min_m"], face["facade_min_m"]), z["max_m"]
        regles_h = [(plafond - h + (face.get("toit_origine_m", bas) - bas if nom == "sommet"
                                     else face["facade_min_m"] - bas if face["mode"] == "initial" else 0), r)
                    for nom, h, plafond, r in limites]
        if not complet(regles, conv, limites):
            return None, []
        marge, regle = min(regles_h, key=lambda x: x[0])
        sommet = face.get("faitage_m", conv.hauteur_sommet_m(n))
        prospect, source = marge_prospect(scene, regles, ref, sommet, bas, cotes.fond, cache)
        if prospect is None:
            return None, []
        article, page = regle.article, regle.page_pdf
        if prospect < marge:
            marge = prospect
            article, page = source.get("article") or "Prospect", source.get("page_pdf")
        remblai = 3. if regles.insee == "97411" else limite
        from .ppr_bleu import plancher_minimal
        mini = plancher_minimal(scene.terrain_etude, scene.of("batiment_emprise"), ref, cotes.fond)
        cible = (cibles or {}).get(ref, z["rdc_m"])
        if mini is not None and mini != float("inf"):
            cible = max(cible, mini)
        cote = bornes(bas, haut, cible, marge, limite, remblai=remblai)
        if mini is not None and (cote is None or cote < mini):
            cote = None
        seuil = limite + min(marge, remblai)
        if not face.get("pente_toit_valide", True) or (marge < 0 and regles.insee != "97411"):
            cote = None
        ligne = dict(ref=ref, denivele_m=round(haut-bas, 2), seuil_m=round(seuil, 2),
                     marge_m=floor(marge*100+1e-7)/100, limite_remblai_m=remblai, article=article, page=page,
                     plafond_m=regle.valeur, niveaux=n, limite_m=round(limite, 2))
        ligne.update(**face, rdc_initial_m=z["rdc_m"], a_plat=verifier(face, z, z["rdc_m"], limites))
        if "plafond_altim_m" in source:
            ligne["prospect_limite"] = {k:source[k] for k in ("plafond_altim_m", "limite_altim_m", "distance_m", "article", "page_pdf")}
        if mini is not None:
            ligne["plancher_ppr_m"] = None if mini == float("inf") else mini
        controle.append(ligne)
        groupes.setdefault(z["groupe"], []).append((ligne, cote, limites, bas))
    for groupe in groupes.values():
        if any(cote is None for _, cote, _, _ in groupe):
            continue
        commune = min(cote for _, cote, _, _ in groupe)
        for ligne, _, limites, bas in groupe:
            ref = ligne["ref"]
            z = mesures[ref]
            if "plancher_ppr_m" in ligne and (ligne["plancher_ppr_m"] is None or commune < ligne["plancher_ppr_m"]):
                continue
            hauteurs = verifier(ligne, z, commune, limites)
            if any(not h["conforme"] for h in hauteurs):
                continue
            if "prospect_limite" in ligne:
                prospect = ligne["prospect_limite"]
                prospect["sommet_altim_m"] = round(commune + ligne.get("faitage_m", conv.hauteur_sommet_m(ligne["niveaux"])), 2)
                if prospect["sommet_altim_m"] > prospect["plafond_altim_m"]:
                    continue
            ligne["hauteur_facade_m"] = round(commune + conv.hauteur_egout_m(ligne["niveaux"]) - ligne["facade_min_m"], 2)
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
        "Plancher à moins de 3 m sous le terrain initial. Remblai apparent de 3 m au plus. PLU XV p. 16 et XXI p. 22. "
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
        if it[1][1].logements < (1 if it[2] == "maisons" else 2):
            continue
        if len(retenus) >= 3 and partiel:
            if expose(it[1][0], bleu):
                continue
        scene = it[1][0]
        cv = getattr(scene, "conv_etude", None) or conv
        socle = getattr(scene,"socle",None)
        plateformes, details = examiner(scene, cv, regles, cotes, cache,
                                       cibles={"B":socle["cote_m"]} if socle else None)
        if socle and (not plateformes or plateformes["B"]["rdc_m"] != socle["cote_m"]):
            continue
        if not bilan["examines"]:
            bilan["initial"] = details
        bilan["examines"] += 1
        if plateformes and not espacement(scene, details, regles):
            # 10 cm de jeu recherchés, sans en faire un minimum réglementaire.
            # Chaque essai repart des cotes d'origine et repasse le PPR.
            for jeu in (.10, 0.):
                cibles = abaisser(scene, details, jeu=jeu)
                if not cibles:
                    continue
                essai, mesures = examiner(scene, cv, regles, cotes, cache, cibles=cibles)
                if essai and espacement(scene, mesures, regles):
                    plateformes, details = essai, mesures
                    break
        if not plateformes or not espacement(scene, details, regles) or not it[1][4] or any(c.resultat == "Échoué" for c in it[1][2]):
            continue
        scene.plateformes_retenues = plateformes
        if not retenus:
            mesures = distances_facades(scene, details, regles)
            if mesures:
                bilan["distance_critique"] = min(mesures, key=lambda a: a["marge_m"])
            bilan.update(capacite_terrain=it[1][1].logements, retenu=details, disposition=getattr(scene, "implantation_pente", None))
        retenus.append(it)
        if partiel and bilan["hors_bleu"] is None and not expose(scene, bleu):
            bilan["hors_bleu"] = it[1][1].logements
        if len(retenus) >= 3 and (not partiel or bilan["hors_bleu"] is not None):
            break
    if not retenus:
        bilan["motif"] = ("Aucune implantation contrôlée ne tient dans les limites de terrassement et de hauteur."
                          if bilan["initial"] else "Relief ou hauteur non vérifiable sur ce dessin.")
        if any("plancher_ppr_m" in c for c in bilan["initial"]):
            bilan["motif"] = "Aucun plan démontré avec la cote minimale du PPR, la hauteur et les limites de terrassement."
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
    coupes = {}
    relief_par_aile = {}
    for item in sorted(faisables, key=lambda it: -it[1][1].logements):
        source, n = item[1][0], item[3]
        terrain = source.terrain_etude
        if terrain.mitoyennes or n in vus or not (regles.hauteur_egout.validee or regles.hauteur_faitage.validee):
            continue
        vus.add(n)
        cv = getattr(source, "conv_etude", None) or conv
        from .replats import collecter, assemblages
        stock = {}
        independants = set()
        # L'orientation et la largeur du replat diffèrent du terrain entier.
        # Comparer la profondeur gagnante à plat et les extrêmes du catalogue.
        profondeurs = [cv.profondeur_m]
        if conv.profondeurs_essai:
            catalogue = (conv.profondeur_m, *conv.profondeurs_essai)
            profondeurs.extend([min(catalogue), max(catalogue)])
        from dataclasses import replace
        for profondeur in dict.fromkeys(profondeurs):
            cv = replace(cv, profondeur_m=profondeur, profondeurs_essai=())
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
            def implantations():
                # La profondeur des modules ne modifie pas les courbes de niveau.
                cle = (zone.wkb, amplitude)
                if cle not in coupes:
                    coupes[cle] = list(decoupages(cotes.fond, zone, amplitude))
                for dessin, parts in coupes[cle]:
                    if dessin != "parallele" and regles.insee == "97411":
                        large = max(ecart_min, min(regles.hauteur_egout.valeur or 0, cv.hauteur_egout_m(n) + borne))
                        if large > ecart_min:
                            yield dessin, parts, large
                    yield dessin, parts, ecart_min

            ecart_min = ecart
            for dessin, parts, ecart in implantations():
                if not parts:
                    continue
                frame = Frame.depuis(parts[0])
                scene = scene_depuis(terrain, frame)
                scene.terrain_etude = terrain
                poses = 0
                for part in parts[:24 if dessin == "parallele" else 60]:
                    g = frame.to_local(part)
                    if type_projet == "collectif" and (part.wkb, profondeur) not in independants:
                        independants.add((part.wkb, profondeur))
                        # Un replat doit pouvoir accueillir une petite aile même si la
                        # barre de départ lui retirerait une partie de son assise.
                        autre = scene_depuis(terrain, Frame.depuis(part))
                        compact = sorted(repartition, key=cv.empreinte_module_m2)
                        if poser_dans_morceau(autre, cv, autre.frame.to_local(part), repartition=compact,
                                              niveaux=n, ref="A"):
                            collecter(stock, autre, cv)
                    if poses:
                        deja = unary_union([o.geom_local for o in scene.of("batiment_emprise")])
                        g = g.difference(deja.buffer(ecart))
                    g = max(getattr(g, "geoms", [g]), key=lambda x: x.area, default=None)
                    if g is None or g.geom_type != "Polygon" or g.area < 60:
                        continue
                    if dessin == "parallele":
                        pose = poser_dans_morceau(scene, cv, g, repartition=repartition, niveaux=n, ref=f"P{poses+1}")
                    else:
                        pose = aile_sur_replat(scene, cv, g, repartition, n, f"P{poses+1}", cadrage=g)
                    if not pose:
                        continue
                    poses += 1
                if not poses:
                    continue
                if type_projet == "collectif":
                    collecter(stock, scene, cv)
                # Retirer une barre entière si les surfaces ou le stationnement ne tiennent pas.
                for nombre in range(poses, 0, -1):
                    essai = copy(scene)
                    refs = {f"P{i+1}" for i in range(nombre)}
                    essai.objets = [copy(o) for o in scene.objets if o.ref in refs]
                    trouve = False
                    variantes = [essai]
                    if nombre == 2 and dessin != "parallele" and ecart == ecart_min:
                        variantes.extend(sorted(decaler_ailes(essai, frame.to_local(zone)),
                                                key=lambda sc: -sc.of("batiment_emprise")[0].geom_local.distance(
                                                    sc.of("batiment_emprise")[1].geom_local)))
                    for original in variantes:
                        variantes_etages = [original]
                        if cv.commande and n>=2 and len(original.of("batiment_emprise"))>=2:
                            variante = etager_corps(original,cv,regles,cotes,relief_par_aile,n)
                            if variante:
                                variantes_etages.append(variante)
                        for essai in variantes_etages:
                            paquet, candidat = moteur._evaluer(
                                terrain, frame, cv, regles, "barres_multiples", n, 1., repartition,
                                stationnement, niveaux_ss, type_projet, scene_preparee=essai)
                            if paquet is not None:
                                paquet[0].conv_etude = cv
                                paquet[0].implantation_pente = dessin
                                cle = moteur._clef(objectif, paquet[5], paquet[1], n, "barres_multiples", 1.)
                                candidats.append((cle, paquet, "barres_multiples", n, 1.))
                                trouve = True
                    if trouve:
                        break
        minimum = (cotes.comparaison or {}).get("capacite_terrain") or 0
        for sc, config in assemblages(stock, terrain, ecart_min if stock else 0, minimum):
            paquet, _ = moteur._evaluer(terrain, sc.frame, config, regles, "barres_multiples",
                                        n, 1., repartition, stationnement, niveaux_ss,
                                        type_projet, scene_preparee=sc)
            if paquet:
                paquet[0].conv_etude = config
                paquet[0].implantation_pente = "independant"
                cle = moteur._clef(objectif, paquet[5], paquet[1], n, "barres_multiples", 1.)
                candidats.append((cle, paquet, "barres_multiples", n, 1.))
        if len(vus) >= 3:
            break
    return candidats


def aile_sur_replat(scene, conv, g, repartition, niveaux, ref, *, cadrage):
    """Orienter une aile dans le repère du replat, puis réintégrer chaque objet."""
    from copy import copy
    from .geometrie import Frame, poser_dans_morceau
    repere = Frame.depuis(cadrage)
    sous_scene = copy(scene)
    sous_scene.objets = []
    nombre = poser_dans_morceau(sous_scene, conv, repere.to_local(g), repartition=repartition,
                                 niveaux=niveaux, ref=ref)
    if not nombre:
        return 0
    for o in sous_scene.objets:
        o.geom_local = repere.to_world(o.geom_local)
    if any(not g.buffer(1e-6).covers(o.geom_local) for o in sous_scene.of("batiment_emprise")):
        return 0
    scene.objets.extend(sous_scene.objets)
    return nombre


def decoupages(fond, zone, amplitude):
    """Deux découpages fixes, puis replats glissants ordonnés par aire et par altitude."""
    simples = [bandes(fond, zone, amplitude, offset) for offset in (0., .5)]
    for parts in simples:
        yield "parallele", parts
        # Le premier replat fixe le repère et réserve sa distance aux suivants.
        # Commencer par l'autre extrémité peut libérer une seconde aile.
        if len(parts) > 1:
            yield "parallele", list(reversed(parts))
    glissants = [g for parts in simples for g in parts]
    supplements = []
    for pas in (1, 2, 3, 5, 6, 7):
        parts = bandes(fond, zone, amplitude, pas / 8)
        if pas in (2, 6):
            glissants.extend(parts)
        if parts:
            supplements.append(parts)
    yield "eventail", sorted(glissants, key=lambda g: (-g.area, g.bounds))
    def altitude(g):
        return fond.lire([g.representative_point()])[0]
    ordonnes = sorted(glissants, key=lambda g: (altitude(g), -g.area))
    yield "aval", ordonnes
    yield "amont", list(reversed(ordonnes))
    # Les replats parallèles à une autre altitude peuvent donner trois ailes
    # au lieu de deux. Conserver les essais initiaux en priorité à égalité.
    for parts in supplements:
        yield "parallele", parts
        if len(parts) > 1:
            yield "parallele", list(reversed(parts))


def espacement(scene, details, regles):
    return all(d["marge_m"] >= -1e-6 for d in distances_facades(scene, details, regles))


def distances_facades(scene, details, regles):
    """Articles 8 de Saint-Denis. Enveloppe des façades hors toiture, par paire."""
    if regles.insee != "97411" or regles.zone.upper() not in ("UI", "UM", "UH", "UJ", "UD"):
        return []
    from itertools import combinations
    from shapely.ops import unary_union
    murs = scene.of("batiment_emprise")
    enveloppes = []
    for c in details:
        g = unary_union([o.geom_world for o in murs if o.ref == c["ref"]])
        hauteur = c["hauteur_facade_m"]
        enveloppes.append((g, hauteur, c["ref"]))
    mesures = []
    for (a, h, ra), (b, k, rb) in combinations(enveloppes, 2):
        distance = a.distance(b)
        minimum = max(4., (h+k)/2)
        if distance > 1e-6:
            mesures.append(dict(a=ra, b=rb, distance_m=distance, minimum_m=minimum,
                                marge_m=distance-minimum, article=regles.zone + ".8"))
    return mesures


def abaisser(scene, details, *, jeu=0.):
    """Article 8. Répartir au centimètre le déblai nécessaire entre deux ailes.

    Les hauteurs maximales de chaque façade restent enveloppantes. On ne
    change pas le critère de distance. Tous les contrôles sont ensuite rejoués.
    """
    from itertools import combinations
    from shapely.ops import unary_union
    murs = scene.of("batiment_emprise")
    surfaces = {c["ref"]: unary_union([o.geom_world for o in murs if o.ref == c["ref"]])
                for c in details}
    marge = {c["ref"]: max(0, floor((c["limite_m"]-c["deblai_m"])*100 + 1e-6)) for c in details}
    baisse = dict.fromkeys(marge, 0)
    for a, b in combinations(details, 2):
        i, j = a["ref"], b["ref"]
        d = surfaces[i].distance(surfaces[j])
        if d <= 1e-6:
            continue
        d -= jeu
        if d < 4 - 1e-6:
            return {}
        besoin = ceil(100*(a["hauteur_facade_m"]+b["hauteur_facade_m"]-2*d)-1e-6)
        restant = besoin - baisse[i] - baisse[j]
        if restant <= 0:
            continue
        disponible_i, disponible_j = marge[i]-baisse[i], marge[j]-baisse[j]
        if restant > disponible_i + disponible_j:
            return {}
        # Équilibrer la marge restante sous le plafond de déblai.
        equilibre = (restant + disponible_i - disponible_j)//2
        part = min(restant, disponible_i, max(0, restant-disponible_j, equilibre))
        baisse[i] += part
        baisse[j] += restant-part
    return {c["ref"]: round(c["rdc_m"]-baisse[c["ref"]]/100, 2) for c in details}


def decaler_ailes(scene, zone):
    """Écarter deux corps selon la normale de plus courte distance, sans les déformer."""
    from copy import copy
    from shapely.affinity import translate
    from shapely.ops import nearest_points
    murs = scene.of("batiment_emprise")
    if len(murs) != 2:
        return
    a, b = nearest_points(*(o.geom_local for o in murs))
    d = a.distance(b)
    if d < 1e-6:
        return
    for mur, sens in zip(murs, (1, -1)):
        for ecart in (1., .5, .25, .05):
            dx, dy = sens*ecart*(a.x-b.x)/d, sens*ecart*(a.y-b.y)/d
            if not zone.buffer(1e-7).covers(translate(mur.geom_local, dx, dy)):
                continue
            essai = copy(scene)
            essai.objets = [copy(o) for o in scene.objets]
            for o in essai.objets:
                if o.ref == mur.ref:
                    o.geom_local = translate(o.geom_local, dx, dy)
            yield essai

def etager_corps(source, cv, regles, cotes, cache, n):
    """Retirer le seul étage en conflit avant de redistribuer les logements."""
    from copy import copy
    sc = copy(source)
    sc.objets = [copy(o) for o in source.objets]
    sc.finaliser_monde()
    _,mesures = examiner(sc,cv,regles,cotes,cache)
    trop_hauts = {m["ref"] for m in mesures if "hauteurs" not in m}
    if not mesures or len(trop_hauts)==len(mesures):
        return None
    if not trop_hauts and all(o.geom_local.envelope.area-o.geom_local.area<1e-6 for o in sc.of("coursive")):
        return None
    sc.objets = [o for o in sc.objets if not (o.ref in trop_hauts and o.niveau==n-1)]
    sc.etages_variables = True
    return sc
