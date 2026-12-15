"""Recherche de corps desservis par un noyau commun. Les logements restent des polygones."""
from collections import Counter
from dataclasses import replace
from math import atan2, degrees, sqrt

from shapely.geometry import box
from shapely.ops import unary_union

from .geometrie import Frame, Objet, _bande_x, scene_depuis
from .incendie import conv_pour_famille
from .repartition_etages import decoupe_oblique


def front_cour(terrain, cv, maximum, n, recul):
    """Entre deux pignons, reporter la circulation verticale sur la cour.

    La largeur vient des pignons réels. La profondeur est résolue pour les
    surfaces du programme, sans étirer de logement jusqu'à la limite.
    """
    if (len(terrain.voie_edges) != 1 or len(terrain.mitoyennes) != 2
            or not maximum.commande or not cv.profondeurs_essai):
        return
    voie = terrain.voie_edges[0]
    (x, y), (u, v) = voie.coords[0], voie.coords[-1]
    axe = Frame(x, y, degrees(atan2(v-y, u-x)))
    if axe.to_local(terrain.assiette).centroid.y < 0:
        axe = replace(axe, angle_deg=axe.angle_deg+180)
    zone = axe.to_local(terrain.zone_implantation)
    gauche, _, droite, fond = zone.bounds
    rue = axe.to_local(voie)
    if not recul and rue.bounds[3]-rue.bounds[1] > 1e-6:
        return
    debut = rue.bounds[3] + (recul+terrain.inset_m+.02 if recul else 0.)
    lateraux = [axe.to_local(terrain.autres_edges[i]) for i in terrain.mitoyennes]
    cv = conv_pour_famille(cv, n)
    c = cv.largeur_coursive_m
    for nb in range(cv.max_logements_par_noyau, 1, -1):
        repartition = maximum.cible(nb)
        if not maximum.commande.accepte(repartition):
            continue
        types = [t for t, k in repartition.items() for _ in range(k)]
        aires = [cv.empreinte_module_m2(t) for t in types]
        cible = sum(aires)
        def tranche(a, b):
            return zone.intersection(box(gauche-1, a, droite+1, b))
        bas = debut
        haut = min(fond, debut + max(cv.profondeurs_essai)-c)
        if haut <= bas or tranche(bas, haut).area < cible:
            continue
        for _ in range(34):
            milieu = (bas+haut)/2
            if tranche(debut, milieu).area < cible:
                bas = milieu
            else:
                haut = milieu
        profondeur = haut-debut
        if profondeur+c < min(cv.profondeurs_essai):
            continue
        logements = tranche(debut, haut)
        if (logements.geom_type != "Polygon" or logements.interiors
                or any(logements.buffer(1e-6).intersection(g).length < profondeur-1e-6 for g in lateraux)):
            continue
        # La coursive s'arrête aux retours de façade, sans rogner sa largeur utile.
        bande = _bande_x(zone, haut, haut+c, gauche, droite, pas=.05)
        if not bande or bande[1]-bande[0] > cv.longueur_max_coursive_par_noyau_m:
            continue
        passage = box(bande[0], haut, bande[1], haut+c)
        morceaux = decoupe_oblique(logements, aires, passage)
        if not morceaux or any(g.intersection(passage).length < c for g in morceaux):
            continue
        if unary_union(morceaux).symmetric_difference(logements).area > 1e-5:
            continue
        for largeur in (sqrt(cv.surface_noyau_m2), 2*c):
            fin = haut+c+cv.surface_noyau_m2/largeur
            intervalle = _bande_x(zone, haut+c, fin, *bande, pas=.05, min_len=largeur)
            if not intervalle:
                continue
            lo, hi = intervalle
            for a in dict.fromkeys(((lo+hi-largeur)/2, lo, hi-largeur)):
                noyau = box(a, haut+c, a+largeur, fin)
                bati = unary_union([logements, passage, noyau])
                if bati.geom_type != "Polygon" or not zone.buffer(1e-7).covers(bati):
                    continue
                # Un front continu ne peut pas boucher l'accès à la cour.
                # Retirer une travée de rive au RDC avant tout comptage.
                ouverture = passage_sur_cour(morceaux, types, n, passage, noyau, cv, maximum)
                if ouverture is None:
                    continue
                libre, palier, reserve = ouverture
                scene = scene_depuis(terrain, axe)
                scene.degage_les_places = True
                scene.ajouter(Objet("sol_couvert", reserve, 0, ref="B"))
                scene.ajouter(Objet("batiment_emprise", bati, ref="B"))
                for i in range(n):
                    scene.ajouter(Objet("noyau", noyau, i, ref="B"))
                    scene.ajouter(Objet("coursive", passage if i else palier, i, ref="B"))
                    for j, (t, g) in enumerate(zip(types, morceaux)):
                        if not i and j == libre:
                            continue
                        scene.ajouter(Objet("module", g, i, t, "B"))
                # Toiture du corps le plus profond, cage de cour comprise par prudence.
                yield scene, replace(cv, profondeur_m=profondeur+c, toiture="pente",
                                     toiture_pente_m=.15*(fin-debut))


def passage_sur_cour(morceaux, types, n, passage, noyau, cv, maximum):
    """Réserver la traversée de l'immeuble. La rampe au-delà reste à étudier."""
    for j in (0, len(types)-1):
        repartition = Counter(types*n)
        repartition[types[j]] -= 1
        if not maximum.commande.accepte(repartition):
            continue
        logement = morceaux[j]
        x, y, u, v = logement.bounds
        a, b, d, h = passage.bounds
        libre = passage.intersection(box(x, b, u, h))
        largeur = max(cv.rampe_largeur_m, cv.acces_largeur_m)
        if libre.is_empty or libre.intersection(noyau).length > 1e-6:
            continue
        reserve = logement.union(libre)
        if reserve.geom_type != "Polygon" or not _bande_x(
                reserve.buffer(1e-7), y, h, x, u, pas=.05, min_len=largeur):
            continue
        palier = passage.difference(libre)
        if (palier.geom_type == "Polygon" and palier.intersection(noyau).length >= cv.largeur_coursive_m
                and all(g.intersection(palier).length >= cv.largeur_coursive_m
                        for i, g in enumerate(morceaux) if i != j)):
            return j, palier, reserve
    return None


def emplacements(zone, fond, cv, reprise, amplitude):
    """Bandes à l'échelle de chaque replat, puis du terrain. Les deux bouts restent candidats."""
    import numpy as np
    from .capacite_terrain import bandes
    from .trames_relief import axes
    from .geometrie import _intervalles

    profondeur = sorted({cv.profondeur_m, *cv.profondeurs_essai})
    mini = min(cv.empreinte_module_m2(k) for k in reprise)
    pieces = [zone]
    valeurs = fond.sous_emprise(zone)
    if not len(valeurs):
        return
    if max(valeurs)-min(valeurs) > amplitude:
        for decalage in (0., .5):
            pieces.extend(bandes(fond, zone, amplitude, decalage)[:8])
    for i, piece in enumerate(pieces):
        if piece.area < cv.surface_noyau_m2+mini:
            continue
        for j, axe in enumerate(axes(piece, fond)):
            if i and j >= 2:
                break
            g = axe.to_local(piece)
            x, y, u, v = g.bounds
            for d in profondeur:
                if d > v-y:
                    continue
                h = d-cv.largeur_coursive_m
                largeur = (cv.surface_noyau_m2+mini)/h
                portee = cv.longueur_max_coursive_par_noyau_m + cv.surface_noyau_m2/h
                pas = .25
                for a in np.linspace(y, v-d, 2+min(28, int((v-d-y)/cv.largeur_coursive_m))):
                    for debut, fin in _intervalles(g, a, a+d, x, pas, int((u-x)/pas)):
                        l = (fin-debut)*pas
                        if l < largeur:
                            continue
                        for nb in range(1, min(3, int(l/portee)+1)+1):
                            longueur = min(l/nb, portee)
                            if longueur < largeur:
                                break
                            for b in dict.fromkeys((x+debut*pas, x+fin*pas-longueur*nb)):
                                rect = box(b, a, b+longueur*nb, a+d)
                                if g.covers(rect):
                                    yield axe, b, float(a), longueur, d, nb, rect


def supports(zone, fond, cv, parts, amplitude):
    """Conserver des corps courts et longs dans chaque partie de la zone."""
    from collections import defaultdict
    cellules = defaultdict(list)
    for axe, x, y, l, d, nb, rect in emplacements(zone, fond, cv, parts, amplitude):
        emprise = axe.to_world(rect)
        habitable = nb*(l*(d-cv.largeur_coursive_m)-cv.surface_noyau_m2)
        p = emprise.centroid
        pas = min(cv.profondeurs_essai)
        cle = int(p.x//pas), int(p.y//pas), nb
        cellules[cle].append((habitable, axe, x, y, l, d, nb, emprise))
    # Préférer des orientations différentes à deux déplacements voisins de la même barre.
    for cellule in cellules.values():
        retenus = set()
        for candidat in sorted(cellule, key=lambda a: -a[0]):
            signature = round(candidat[1].angle_deg % 180 / 15), candidat[5]
            if signature in retenus:
                continue
            zs = fond.sous_emprise(candidat[-1])
            if not len(zs) or max(zs)-min(zs) > amplitude+1e-6:
                continue
            yield candidat
            retenus.add(signature)
            if len(retenus) >= 5:
                break


def distribuer(groupe, cv, n, commande, *, inverse=False):
    """Affectation globale des types sur les paliers, avant le calcul des places."""
    from .repartition_etages import composer_etages
    types = tuple(commande.parts)
    surfaces = tuple(round(cv.empreinte_module_m2(k)*10000) for k in types)
    disponibles = tuple((int((aire/k+1e-7)*10000), min(cv.max_logements_par_noyau, 6))
                        for aire, _, _, _, _, _, k, _ in groupe for _ in range(k*n))
    solution = composer_etages(tuple(commande.parts.values()), surfaces, disponibles, 0)
    if not solution:
        return
    solution = iter(solution)
    for _, axe, x, y, l, d, nb, _ in groupe:
        plans = []
        for j in range(nb):
            etages = [tuple(types[k] for k in next(solution)) for _ in range(n)]
            plans.append(etages[::-1] if inverse else etages)
        yield axe, x, y, l, d, plans


def dessiner(terrain, repere, cv, affectations, *, centre=False):
    """Deux ailes peuvent partager une cage. Les balcons d'accès restent ouverts sur la façade."""
    sc = scene_depuis(terrain, repere)
    sc.terrain_etude = terrain
    sc.profondeurs_ailes = {}
    sc.etages_variables = True
    sc.degage_les_places = True
    for i, (axe, x, y, l, d, plans) in enumerate(affectations, 1):
        ref = f"P{i}"
        sc.profondeurs_ailes[ref] = d
        c = replace(cv, profondeur_m=d)
        nw = c.largeur_noyau_m()
        palier = y+c.largeur_coursive_m
        def poser(kind, g, etage=None, typ=None):
            geom = g if axe == repere else repere.to_local(axe.to_world(g))
            sc.ajouter(Objet(kind, geom, etage, typ, ref))
        # La cage centrée n'est possible que si tous les étages l'acceptent au même endroit.
        for j, etages in enumerate(plans):
            a = x+j*l
            longueurs = [[c.largeur_module(k) for k in niveau] for niveau in etages]
            bornes = [0.]
            if centre:
                bornes = [sum(liste[:k]) for liste in longueurs for k in range(1,len(liste))]
                bornes.sort(key=lambda b: abs(b-(l-nw)/2))
                bornes.append(0.)
            for position in bornes:
                rangs = [max(k for k in range(len(lst)+1) if sum(lst[:k]) <= position+1e-7)
                         for lst in longueurs]
                droite = max(sum(lst[k:]) for lst,k in zip(longueurs,rangs))
                if position+nw+droite <= l+1e-7:
                    break
            else:
                return None
            b = a+position
            for etage, (niveau, largeurs, pivot) in enumerate(zip(etages,longueurs,rangs)):
                poser("noyau", box(b, palier, b+nw, y+d), etage)
                poser("coursive", box(a, y, a+l, palier), etage)
                debut = b-sum(largeurs[:pivot])
                fin = b+nw+sum(largeurs[pivot:])
                curseur = debut
                for k, (t, largeur) in enumerate(zip(niveau, largeurs)):
                    if k == pivot:
                        curseur = b+nw
                    poser("module", box(curseur, palier, curseur+largeur, y+d), etage, t)
                    curseur += largeur
                if etage == 0:
                    for origine, limite in ((a,debut), (fin,a+l)):
                        if limite-origine > 1e-7:
                            poser("sol_couvert", box(origine, palier, limite, y+d), 0)
        poser("batiment_emprise", box(x, y, x+len(plans)*l, y+d))
    return sc


def compatibles(terrain, cotes, r, cv, n, amplitude, parts):
    """Écarter tôt les plateformes dont le bord aval ne peut pas tenir le prospect."""
    from .capacite_terrain import marge_prospect, limite_terrassement
    cache = {}
    scene = scene_depuis(terrain, Frame.depuis(terrain.assiette))
    scene.terrain_etude = terrain
    limite = limite_terrassement(r, cv)
    for option in supports(terrain.zone_implantation, cotes.fond, cv, parts, amplitude):
        g = option[-1]
        z = cotes.fond.sous_emprise(g)
        scene.objets = [Objet("batiment_emprise", scene.frame.to_local(g), ref="B", geom_world=g)]
        sommet = cv.hauteur_sommet_m(n)
        if cv.toiture == "pente":
            sommet = max(sommet, cv.hauteur_egout_m(n) + .15*min(option[4]*option[6],option[5]))
        marge, _ = marge_prospect(scene, r, "B", sommet, min(z), cotes.fond, cache)
        if marge is not None and max(z)-min(z) <= limite+marge+.01:
            yield option


def chercher(t, r, cv, rep, maximum, projet, objectif, cotes, mode, ss):
    """Comparer des groupes sur leurs propres replats, avec le stationnement du dossier."""
    from . import moteur, controles, terrain as sol
    from .capacite_terrain import limite_terrassement, plafonds, complet
    from .replats import groupes
    from shapely.errors import GEOSException
    commande = maximum.commande
    if not commande or not rep or cv.rdc_activite or maximum.fixes or not t.voie_edges:
        return []
    if any(cv.modules[k].duplex for k in rep) or not cv.profondeurs_essai:
        return []
    candidats = []
    for n in range(controles.niveaux_sous_plafond(cv, r) or 0, 1, -1):
        c = conv_pour_famille(cv, n)
        regles = plafonds(r,c,n)
        if not complet(r,c,regles):
            continue
        marge = min(plafond-h for _,h,plafond,_ in regles)
        borne = limite_terrassement(r,c)
        amplitude = borne+min(borne,marge)
        rv, ra = moteur.reculs_pour_hauteur(t, r, controles.sommet_m(c, n))
        for site, sc, convention in obliques(t,r,c,n,commande,rep):
            t.grille_candidats_prevus += 1
            t.grille_candidats_examines += 1
            try:
                paquet,_ = moteur._evaluer(site,sc.frame,convention,r,"barre",n,1.,rep,mode,ss,projet,
                                            maximum,scene_preparee=sc)
            except GEOSException:
                continue
            if verifier_proposition(paquet, commande, convention):
                paquet[0].conv_etude = convention
                paquet[0].implantation_pente = "Cage décalée, paliers sur front brisé"
                cle = moteur._clef(objectif,paquet[5],paquet[1],n,"barre",1.)
                candidats.append((cle,paquet,"barre",n,1.))
        z = sol.zone_pour(t, recul_voie_m=rv, reculs_autres=ra)
        if z is None or z.is_empty or z.area<60:
            continue
        terrain = replace(t, zone_implantation=z, aire_zone_m2=z.area, zone_morceaux=())
        choix = list(compatibles(terrain, cotes, r, c, n, amplitude, commande.parts))
        if len(choix)>180:
            choix = [choix[k*len(choix)//180] for k in range(180)]
        dc = r.distance_constructions
        ecart = max(c.retrait_inter_barre_m, controles.distance_requise(dc,n,c)[0] if dc.est_chiffrable else 0)
        ensembles = groupes([a[-1] for a in choix], [a[0] for a in choix], ecart) if choix else []
        ensembles.extend((i,) for i in range(len(choix)))
        ensembles.sort(key=lambda g:-sum(choix[i][0] for i in g))
        essais = []
        solutions = [(terrain,[choix[i] for i in indices]) for indices in ensembles[:54]]
        solutions.extend(pignons(t,r,c,n,cotes,amplitude))
        for site,groupe in solutions:
            for inverse in (False,True):
                aff = list(distribuer(groupe,c,n,commande,inverse=inverse))
                if not aff:
                    break
                taille = sum(len(etage) for *_,plans in aff for aile in plans for etage in aile)
                essais.append((taille,aff,inverse,site))
        essais.sort(key=lambda e:-e[0])
        t.grille_candidats_prevus += len(essais)
        for taille, aff, inverse, site in essais[:18]:
            t.grille_candidats_examines += 1
            cadre = aff[-1][0] if inverse else aff[0][0]
            sc = dessiner(site, cadre, c, aff, centre=inverse)
            if not sc:
                continue
            forme = "barre" if len(aff)==1 else "barres_multiples"
            convention = replace(c, profondeur_m=max(sc.profondeurs_ailes.values()))
            try:
                paquet,_ = moteur._evaluer(site,cadre,convention,r,forme,n,1.,rep,mode,ss,projet,
                                            maximum,scene_preparee=sc)
            except GEOSException:
                continue
            if not verifier_proposition(paquet, commande, convention):
                continue
            scene, cap = paquet[:2]
            scene.conv_etude = convention
            scene.implantation_pente = "Corps sur replats, répartition par palier"
            cle = moteur._clef(objectif,paquet[5],cap,n,forme,1.)
            candidats.append((cle,paquet,forme,n,1.))
    t.grille_complete = False
    return candidats


def pignons(t, r, c, n, cotes, amplitude):
    """Rechercher un pignon sur une vraie limite, coursive perpendiculaire au mur aveugle."""
    from . import moteur, terrain as sol, controles
    from .avap_capacite import limite_reelle
    import numpy as np
    if not r.implantation_limite or t.assiette.geom_type != "Polygon":
        return
    t = replace(t, autres_edges=[limite_reelle(t.assiette.exterior,e) for e in t.autres_edges])
    h = controles.sommet_m(c, n)
    longueur = (r.implantation_limite or {}).get("longueur_max_m")
    for indices in moteur.variantes_mitoyennes(t, r.implantation_limite):
        terrain = replace(t, mitoyennes=indices)
        rv, ra = moteur.reculs_pour_hauteur(terrain, r, h)
        z = sol.zone_pour(terrain, recul_voie_m=rv, reculs_autres=ra)
        if z is None or z.is_empty or z.area < 60:
            continue
        terrain = replace(terrain, zone_implantation=z, aire_zone_m2=z.area, zone_morceaux=())
        choix = []
        for i in indices:
            bord = terrain.autres_edges[i]
            (x,y),(u,v) = bord.coords[0],bord.coords[-1]
            axe = Frame(x,y,degrees(atan2(v-y,u-x))-90)
            if axe.to_local(z).centroid.x < 0:
                axe = replace(axe, angle_deg=axe.angle_deg+180)
            local = axe.to_local(z).buffer(1e-7)
            _,a,_,b = axe.to_local(bord).bounds
            for d in sorted({c.profondeur_m,*c.profondeurs_essai}):
                if d > b-a or (longueur and d > longueur):
                    continue
                for pos in np.linspace(a,b-d,2+min(20,int((b-a-d)/c.largeur_coursive_m))):
                    span = _bande_x(local,pos,pos+d,0.,local.bounds[2],pas=.1,min_len=5.)
                    if span is None or span[0] > 1e-6:
                        continue
                    dep = d-c.largeur_coursive_m
                    limite = c.longueur_max_coursive_par_noyau_m+c.surface_noyau_m2/dep
                    for k in (1,2):
                        if k>1 and span[1] < limite:
                            continue
                        l = min(span[1]/k,limite)
                        g = axe.to_world(box(0., pos, l*k, pos+d))
                        if (not z.buffer(1e-6).covers(g)
                                or controles.contact_limite_m(g,bord)<1):
                            continue
                        valeurs = cotes.fond.sous_emprise(g)
                        if not len(valeurs) or max(valeurs)-min(valeurs) > amplitude:
                            continue
                        choix.append((k*(l*dep-c.surface_noyau_m2),axe,0.,float(pos),l,d,k,g))
        for option in sorted(choix,key=lambda e:-e[0])[:5]:
            yield terrain,[option]


def palier_oblique(source, c, n, commande):
    """Réserver une cage en bout sur un front brisé puis distribuer librement chaque niveau."""
    from .repartition_etages import composer_etages
    bati, = source.of("batiment_emprise")
    passage = source.of("coursive")[0].geom_local
    corps = bati.geom_local.difference(passage)
    if corps.geom_type != "Polygon" or corps.interiors:
        return
    types = tuple(commande.parts)
    surfaces = tuple(round(c.empreinte_module_m2(t)*10000) for t in types)
    aire = int((corps.area-c.surface_noyau_m2)*10000)
    if aire <= 0:
        return
    aff = composer_etages(tuple(commande.parts.values()), surfaces,
                          ((aire, min(6,c.max_logements_par_noyau)),)*n, 0)
    if not aff:
        return
    for gauche in (True, False):
        sc = replace(source, objets=[bati])
        sc.plateau_urbain = True
        sc.degage_les_places = True
        cage = None
        for niveau, repartition in enumerate(aff):
            noms = [types[i] for i in repartition]
            libres = [i for i,t in enumerate(noms) if t not in commande.surfaces]
            aires = [c.empreinte_module_m2(t) for t in noms]
            reste = corps.area-c.surface_noyau_m2-sum(aires)
            if reste > 1e-6 and not libres:
                break
            for i in libres:
                aires[i] += reste/len(libres)
            index = 0 if gauche else len(noms)
            aires.insert(index,c.surface_noyau_m2)
            noms.insert(index,None)
            pieces = decoupe_oblique(corps,aires,passage)
            if not pieces or any(g.intersection(passage).length < c.largeur_coursive_m for g in pieces):
                break
            if cage is not None and pieces[index].symmetric_difference(cage).area > 1e-5:
                break
            cage = pieces[index]
            sc.ajouter(Objet("coursive",passage,niveau,ref="B"))
            for t,g in zip(noms,pieces):
                sc.ajouter(Objet("module" if t else "noyau",g,niveau,t,"B"))
        else:
            yield sc


def obliques(t,r,c,n,commande,rep):
    from . import moteur, terrain as sol, controles, urbain
    from .avap_capacite import limite_reelle
    from .geometrie import alignement_brise
    from shapely.errors import GEOSException
    if not r.implantation_limite or t.assiette.geom_type != "Polygon":
        return
    t = replace(t,autres_edges=[limite_reelle(t.assiette.exterior,e) for e in t.autres_edges])
    for mit in moteur.variantes_mitoyennes(t,r.implantation_limite):
        if len(mit)!=2 or alignement_brise(*(t.autres_edges[i] for i in mit)) is None:
            continue
        terrain = replace(t,mitoyennes=mit)
        rv,ra = moteur.reculs_pour_hauteur(terrain,r,controles.sommet_m(c,n))
        z = sol.zone_pour(terrain,recul_voie_m=rv,reculs_autres=ra)
        if z is None or z.is_empty or z.area < 60:
            continue
        terrain = replace(terrain,zone_implantation=z,aire_zone_m2=z.area,zone_morceaux=())
        terrain.longueur_contact = r.implantation_limite.get("longueur_max_m")
        for i in mit:
            bord = terrain.autres_edges[i]
            (x,y),(u,v) = bord.coords[0],bord.coords[-1]
            axe = Frame(x,y,degrees(atan2(v-y,u-x)))
            if axe.to_local(z).centroid.y < 0:
                axe = replace(axe,angle_deg=axe.angle_deg+180)
            for d in sorted({c.profondeur_m,*c.profondeurs_essai}):
                try:
                    modele = urbain.plateau(terrain,axe,c,n,rep,d)
                    if modele:
                        for sc in palier_oblique(modele,c,n,commande):
                            prof = min(o.geom_local.bounds[3]-o.geom_local.bounds[1] for o in sc.of("module"))
                            yield terrain,sc,replace(c,profondeur_m=prof+c.largeur_coursive_m)
                except GEOSException:
                    continue


def desserte_etages(sc):
    """Chaque logement rejoint une cage superposée par la coursive de son niveau."""
    for bati in sc.of("batiment_emprise"):
        pieces = [o for o in sc.objets if o.ref == bati.ref and o.kind in ("module", "noyau", "coursive")]
        niveaux = {o.niveau for o in pieces}
        if not niveaux or None in niveaux or niveaux != set(range(max(niveaux)+1)):
            return False
        reference = None
        for n in sorted(niveaux):
            def formes(kind):
                return [o.geom_local for o in pieces if o.kind == kind and o.niveau == n]
            modules = formes("module")
            escaliers = formes("noyau")
            coursives = formes("coursive")
            if not modules or not escaliers or not coursives:
                return False
            cages = unary_union(escaliers)
            if reference is not None and cages.symmetric_difference(reference).area > 1e-5:
                return False
            reference = cages
            surfaces = modules + escaliers + coursives
            total = unary_union(surfaces)
            if (sum(g.area for g in surfaces)-total.area > 1e-5
                    or total.difference(bati.geom_local).area > 1e-5):
                return False
            acces = unary_union(coursives).buffer(1e-6)
            # Une ligne de contact est requise, pas une simple tangence en un point.
            for palier in getattr(acces, "geoms", (acces,)):
                if cages.intersection(palier).length < 1:
                    return False
            if any(g.intersection(acces).length < 1 for g in escaliers+modules):
                return False
    return bool(sc.of("batiment_emprise"))


def verifier_proposition(paquet, commande, cv):
    from .parking_secteur import lecture
    from shapely.errors import GEOSException
    if not paquet:
        return False
    sc, cap = paquet[:2]
    try:
        return (commande.conforme(cap, sc, cv) and lecture(sc, cap, cv) is not None
                and desserte_etages(sc))
    except GEOSException:
        return False
