"""Étages traversants ou en angle dans une enveloppe urbaine irrégulière."""
from dataclasses import replace
from itertools import combinations
from math import degrees, atan2

from shapely.geometry import box
from shapely.errors import GEOSException

from . import controles, geometrie, terrain as sol
from .avap_capacite import front, limite_reelle
from .incendie import conv_pour_famille


def travees(g, conv, rep):
    """Réserver les surfaces demandées, partager le surplus et garder un noyau central."""
    types = []
    marge = g.area - conv.surface_noyau_m2
    for i in range(conv.max_logements_par_noyau):
        t = rep[i % len(rep)]
        petit = min(rep, key=conv.empreinte_module_m2)
        minimum = conv.empreinte_module_m2(petit)
        if int(marge/minimum) > 1+int((marge-conv.empreinte_module_m2(t))/minimum) or conv.empreinte_module_m2(t) > marge:
            t = petit
        if conv.empreinte_module_m2(t) > marge:
            break
        types.append(t)
        marge -= conv.empreinte_module_m2(t)
    if not types:
        return []
    types.insert(len(types)//2, None)
    a, bas, b, haut = g.bounds
    parts = []
    for i,t in enumerate(types):
        surface = conv.surface_noyau_m2 if t is None else conv.empreinte_module_m2(t)+marge/(len(types)-1)
        lo, hi = a, b
        if i+1 < len(types):
            for _ in range(18):
                x = (lo+hi)/2
                if g.intersection(box(a,bas,x,haut)).area < surface:
                    lo = x
                else:
                    hi = x
        piece = g.intersection(box(a,bas,hi,haut))
        if (piece.geom_type != "Polygon" or piece.area < surface-.01
                or piece.area < .78 * piece.envelope.area or piece.buffer(-.85).is_empty):
            return []
        parts.append((t, piece))
        a = hi
    return parts


def plateau(t, frame, conv, n, rep, d):
    scene = geometrie.scene_depuis(t, frame)
    zone = scene.zone_local
    xmin, ymin, xmax, ymax = zone.bounds
    if ymax-ymin < d:
        return
    bande = zone.intersection(box(xmin-1, ymin-1, xmax+1, ymin+d))
    if bande.geom_type != "Polygon" or bande.is_empty or bande.interiors:
        return
    haut = ymin + d
    fond = haut-conv.largeur_coursive_m
    span = geometrie._bande_x(zone, fond, haut, xmin, xmax, pas=.1, min_len=7)
    if not span:
        return
    a,b = span
    longueur = t.longueur_contact
    if longueur and b-a >= longueur:
        milieu = a + longueur/2
        a, b = milieu-longueur/2+.1, milieu+longueur/2-.1
    if b-a > conv.longueur_max_coursive_par_noyau_m:
        return
    cour = box(a,fond,b,haut)
    if cour.difference(zone).area > 1e-7:
        return
    corps = bande.intersection(box(a, ymin-1, b, fond))
    if corps.geom_type != "Polygon" or corps.is_empty or corps.area < .82*corps.envelope.area:
        return
    bati = corps.union(cour)
    if bati.geom_type != "Polygon" or not bati.is_valid or bati.interiors:
        return
    monde = frame.to_world(bati)
    if any(controles.contact_limite_m(monde,t.autres_edges[i]) < 1 for i in t.mitoyennes):
        return
    pieces = travees(corps,conv,rep)
    if not pieces or any(g.distance(cour)>1e-7 or g.intersection(cour.buffer(1e-6)).length < 2 for _,g in pieces):
        return
    scene.ajouter(geometrie.Objet("batiment_emprise",bati,ref="B"))
    scene.plateau_urbain = True
    for etage in range(n):
        scene.ajouter(geometrie.Objet("coursive",cour,niveau=etage,ref="B"))
        for typ,g in pieces:
            scene.ajouter(geometrie.Objet("module" if typ else "noyau",g,etage,typ,"B"))
    return scene


def chercher(t, r, conv, rep, maximum, mode, ss, objectif):
    from . import moteur
    il = r.implantation_limite or {}
    if (r.insee != "97411" or r.zone.upper() != "UI" or il.get("limites_max") != 2 or not rep
            or maximum.fixes or conv.rdc_activite or not t.voie_edges or t.assiette.geom_type != "Polygon"):
        return []
    # Petites enveloppes : moins de quatre grands modules avec circulation.
    if t.aire_zone_m2 > 4 * max(conv.empreinte_module_m2(k) for k in rep) + conv.surface_noyau_m2:
        return []
    t = replace(t, autres_edges=[limite_reelle(t.assiette.exterior,e) for e in t.autres_edges])
    elig = [i for i,g in enumerate(t.autres_edges) if t.autres_cadastrales[i] and g.length >= 5
            and (t.voie_hypothese or t.autres_types[i] in ("rear","side"))]
    elig = sorted(elig,key=lambda i:-t.autres_edges[i].length)[:6]
    candidats = []
    for n in range(controles.niveaux_sous_plafond(conv,r) or 0,1,-1):
        cv = conv_pour_famille(conv,n)
        essais = []
        for pair in combinations(elig,2):
            tv = replace(t,mitoyennes=pair)
            rv,ra = moteur.reculs_pour_hauteur(tv,r,controles.sommet_m(cv,n))
            z = sol.zone_pour(tv,recul_voie_m=rv,reculs_autres=ra)
            if z is None or z.is_empty or z.area < 80:
                continue
            tv = replace(tv,zone_implantation=z,aire_zone_m2=z.area,zone_morceaux=())
            tv.longueur_contact = il.get("longueur_max_m") if geometrie.alignement_brise(*(tv.autres_edges[j] for j in pair)) is not None else None
            if all(tv.autres_types[i] == "side" for i in pair):
                for d in sorted({cv.profondeur_m, *cv.profondeurs_essai}):
                    sc = front(tv, replace(cv, profondeur_m=d), n, rep, max(rv) if isinstance(rv, list) else rv)
                    if sc:
                        sc.plateau_urbain = True
                        essais.append((tv, sc, d))
            for i in pair:
                bord = tv.autres_edges[i]
                (x,y),(u,v) = bord.coords[0],bord.coords[-1]
                frame = geometrie.Frame(x,y,degrees(atan2(v-y,u-x)))
                if frame.to_local(z).centroid.y < 0:
                    frame = replace(frame,angle_deg=frame.angle_deg+180)
                for d in sorted({cv.profondeur_m,*cv.profondeurs_essai}):
                    try:
                        scene = plateau(tv,frame,cv,n,rep,d)
                    except GEOSException:
                        continue
                    if scene:
                        essais.append((tv,scene,d))
        selection = sorted(essais,key=lambda v:-len(v[1].of("module")))[:6]
        if mode == "sous_sol" and ss == 1 and n >= 3:
            from copy import copy
            for tv, scene, d in selection[:2]:
                mixte = copy(scene)
                mixte.objets = [copy(o) for o in scene.objets]
                mixte.mixte_urbain = True
                selection.append((tv, mixte, d))
        for tv,scene,d in selection:
            # Le bord en biais rend la profondeur disponible différente du cadre.
            modules = [o for o in scene.of("module") if o.niveau == 0]
            profondeur = min(o.geom_local.bounds[3]-o.geom_local.bounds[1] for o in modules)
            c = replace(cv,profondeur_m=profondeur + cv.largeur_coursive_m)
            try:
                paquet,_ = moteur._evaluer(tv,scene.frame,c,r,"barre",n,1.,rep,mode,ss,"collectif",
                                           maximum,scene_preparee=scene)
            except GEOSException:
                continue
            if paquet and paquet[0].of("batiment_emprise")[0].geom_local.equals(scene.of("batiment_emprise")[0].geom_local):
                paquet[0].conv_etude = c
                cle = moteur._clef(objectif,paquet[5],paquet[1],n,"barre",1.)
                candidats.append((cle,paquet,"barre",n,1.))
    return candidats



def hall_pied_de_cage(scene):
    """Au RDC sans logement, conserver le palier du noyau sous la coursive d'étage."""
    noyaux = [o for o in scene.of("noyau") if o.niveau == 0]
    if len(noyaux) != 1:
        return
    x0, _, x1, _ = noyaux[0].geom_local.bounds
    for o in scene.of("coursive"):
        if o.niveau == 0:
            _, bas, _, haut = o.geom_local.bounds
            hall = o.geom_local.intersection(box(x0, bas, x1, haut))
            if hall.geom_type == "Polygon" and not hall.is_empty and hall.distance(noyaux[0].geom_local) < 1e-7:
                o.geom_local = hall
