"""Stationnement traversant depuis une rive de rue, logements sur dalle.

Le repère a pour abscisse la distance à la rue. L'allée occupe y=0.
Le noyau est au fond, après la dernière paire de cases. Sa position et
l'emprise ne changent pas avec le nombre d'étages.
"""
from dataclasses import replace
from math import atan2, ceil, degrees, floor

from shapely import set_precision
from shapely.errors import GEOSException
from shapely.geometry import LineString, box
from shapely.ops import unary_union
from shapely.prepared import prep

from . import controles, geometrie as geo, terrain as sol
from .incendie import conv_pour_famille


def reperes(terrain, largeur):
    """La bouche doit porter intégralement sur un bord de rue rectiligne."""
    for rue in sorted(terrain.voie_edges, key=lambda g: -g.length):
        sommets = list(rue.simplify(1e-7).coords)
        for a,b in zip(sommets, sommets[1:]):
            bord = LineString([a,b])
            if bord.length < largeur-1e-7:
                continue
            angle = degrees(atan2(b[1]-a[1], b[0]-a[0])) - 90
            origine = bord.centroid
            frame = geo.Frame(origine.x, origine.y, angle)
            if not terrain.assiette.covers(frame.to_world(box(.25,-.01,.26,.01))):
                frame = replace(frame, angle_deg=angle+180)
            yield frame,(bord.length-largeur)/2


def axes(demi, pas):
    yield 0.
    if demi > 0:
        n = min(16,ceil(demi/pas))
        for i in range(1,n+1):
            yield demi*i/n
            yield -demi*i/n


def bandes(t, cv, rep):
    """Une ou deux files de cases. Le bord opposé peut accueillir une file extérieure."""
    largeur = cv.allee_largeur_m
    pl, pw = cv.place_longueur_m, cv.place_largeur_m
    mini = max(pw, min(cv.largeur_module(k) for k in rep)) + cv.largeur_noyau_m()
    for frame,demi in reperes(t, largeur):
        sc = geo.scene_depuis(t,frame)
        # Le bord qui définit le repère est x=0. Effacer le bruit de
        # rotation inférieur au dixième de micron, sans déplacer la rue.
        sc.voie_local = [set_precision(g,1e-7) for g in sc.voie_local]
        sc.assiette_local = set_precision(sc.assiette_local,1e-7)
        sc.terrain_etude = t
        z = sc.zone_local
        if z.is_empty:
            continue
        libre = sc.assiette_local
        if sc.ppr_rouge_local is not None:
            libre = libre.difference(sc.ppr_rouge_local)
        disponible = prep(libre.buffer(1e-7))
        rue = geo.marge_rue(sc)
        cases = prep((libre.difference(rue) if rue is not None else libre).buffer(1e-7))
        x0,y0,x1,y1 = z.bounds
        for axe in axes(demi,pw/2):
            axe = int(axe*1000)/1000
            bas, haut = axe-largeur/2, axe+largeur/2
            largeur_batie = cv.profondeur_m
            for y in dict.fromkeys((bas-pl, haut+pl-largeur_batie)):
                if y < y0-1e-7 or y+largeur_batie > y1+1e-7:
                    continue
                span = geo._bande_x(z,y,y+largeur_batie,max(x0,0.),x1,pas=.25,min_len=mini)
                if not span:
                    continue
                debut,fin = span
                fin = min(fin,debut+cv.longueur_max_coursive_par_noyau_m+cv.largeur_noyau_m())
                modules,_ = geo._tile_seq(cv,0.,fin-debut,rep,cycle=True)
                modules = modules[:cv.max_logements_par_noyau]
                if not modules:
                    continue
                longueur = modules[-1][1]
                for bout in dict.fromkeys((fin,debut+longueur)):
                    noyau = bout-cv.largeur_noyau_m()
                    bati = box(bout-longueur,y,bout,y+largeur_batie)
                    if not disponible.covers(box(0.,bas,noyau,haut)):
                        continue
                    emprise = prep(bati.buffer(1e-7))
                    places = []
                    for i in range(floor(noyau/pw)):
                        x = noyau-(i+1)*pw
                        if x <= .01:
                            break
                        for j in (bas-pl,haut):
                            case = box(x,j,x+pw,j+pl)
                            if cases.covers(case):
                                places.append((emprise.covers(case),case))
                    if not any(k for k,_ in places):
                        continue
                    places.sort(key=lambda p:(not p[0],-p[1].bounds[0]))
                    yield sc, bati, modules, bas, haut, [g for _,g in places]


def etages(description, cv, n):
    source, bati, modules, bas, haut, places = description
    sc = replace(source, objets=[])
    x,y,u,v = bati.bounds
    sc.ajouter(geo.Objet("batiment_emprise",bati,ref="B"))
    cage = u-cv.largeur_noyau_m()
    palier = y+cv.largeur_coursive_m
    for etage in range(n):
        sc.ajouter(geo.Objet("noyau",box(cage,palier,u,v),etage,ref="B"))
        sc.ajouter(geo.Objet("coursive",box(x if etage else cage,y,u,palier),etage,ref="B"))
        if etage:
            for a,b,typ in modules:
                sc.ajouter(geo.Objet("module",box(u-b,palier,u-a,v),etage,typ,"B"))
    sc.trame_socle = (bas,haut,places)
    return sc


def garer(sc, cible):
    bas,haut,places = sc.trame_socle
    retenues = places[:cible]
    if not retenues:
        return
    debut = min(g.bounds[0] for g in retenues)
    fin = max(g.bounds[2] for g in retenues)
    def local(g):
        if hasattr(sc,"axe_socle"):
            return sc.frame.to_local(sc.axe_socle.to_world(g))
        return g
    sc.acces_socle = box(0,bas,debut,haut)
    sc.ajouter(geo.Objet("acces",local(sc.acces_socle)))
    sc.ajouter(geo.Objet("allee",local(box(debut,bas,fin,haut))))
    for place in retenues:
        sc.ajouter(geo.Objet("place",local(place)))


def caler_acces(scene, cv, regles, cotes, cache, examiner):
    """Raccorder la dalle au profil du débouché. L'accès n'est jamais pris pour une pente moyenne."""
    from .capacite_terrain import limite_terrassement
    if not scene.of("acces") or cotes.fond is None:
        return None
    axe = getattr(scene,"axe_socle",scene.frame)
    acces = scene.acces_socle
    _,bas,longueur,haut = acces.bounds
    bouche = axe.to_world(LineString([(0,bas),(0,haut)]))
    terrain_etude = scene.terrain_etude
    if not (unary_union(terrain_etude.voie_edges).buffer(1e-6).covers(bouche)
            and terrain_etude.assiette.boundary.buffer(1e-6).covers(bouche)):
        return None
    # Vérifier la bouche d'un seul tenant, y compris si plusieurs segments
    # cadastraux colinéaires portent ensemble sa largeur.
    if not scene.of("acces")[0].geom_world.boundary.buffer(1e-6).covers(bouche):
        return None
    zs = cotes.fond.sous_emprise(bouche)
    if not len(zs):
        return None
    # Raccord horizontal aux deux extrémités, avec transitions linéaires de
    # pente sur une longueur de place au total, ou la moitié de l'accès.
    transition = min(longueur/2,cv.place_longueur_m/2)
    course = longueur-transition
    delta = cv.rampe_pente_max_pct*course/100
    mini, maxi = max(zs)-delta, min(zs)+delta
    if mini > maxi:
        return None
    parking = unary_union([o.geom_world for o in scene.objets if o.kind in ("place","allee")])
    terrain = cotes.fond.sous_emprise(parking)
    if not len(terrain):
        return None
    limite = limite_terrassement(regles,cv)
    corps = scene.of("batiment_emprise")
    if len(corps) != 1:
        return None
    alt = cotes.fond.sous_emprise(corps[0].geom_world)
    if not len(alt):
        return None
    # Si la rue est basse, monter la plateforme jusqu'au pied du bâtiment
    # plutôt que d'enterrer la totalité du garage.
    mini = max(mini,max(terrain)-limite,ceil(min(alt)*100-1e-8)/100)
    maxi = min(maxi,min(terrain)+limite)
    if mini > maxi:
        return None
    cible = min(maxi,max(mini,(min(zs)+max(zs))/2))
    pf,details = examiner(scene, cv, regles, cotes, cache, cibles={"B":cible})
    if not pf:
        return None
    cote = pf["B"]["rdc_m"]
    if not mini-1e-8 <= cote <= maxi+1e-8:
        return None
    if max(alt) >= cote + cv.hauteur_etage_m:
        return None
    semi = max(alt)>cote+.01
    prescriptions = []
    if semi:
        ouvrages = [o.geom_world for o in scene.objets
                    if o.kind in ("place", "allee", "acces", "batiment_emprise")]
        bleu = terrain_etude.ppr_bleue
        for zone in terrain_etude.ppr_zones:
            lecture, contour = zone.get("lecture_bleue"), zone.get("geom")
            if lecture and contour is not None and any(g.intersection(contour).area > 1e-6 for g in ouvrages):
                if bleu is not None:
                    bleu = bleu.difference(contour)
                prescriptions.append(" ".join(x for x in (lecture.get("sous_sol"), lecture.get("article")) if x))
            interdit = zone.get("interdit_ss")
            if interdit is not None and any(g.intersection(interdit).area > 1e-6 for g in ouvrages):
                return None
        if bleu is not None and any(g.intersection(bleu).area > 1e-6 for g in ouvrages):
            return None
    # Vérifier les terrassements de la bande d'accès sur les cellules du raster.
    def progression(x):
        if x < transition:
            return x*x/(2*transition*course)
        if x > longueur-transition:
            return 1-progression(longueur-x)
        return (x-transition/2)/course
    nb = ceil(longueur)
    for i in range(nb):
        a,b = longueur*i/nb,longueur*(i+1)/nb
        z = cotes.fond.sous_emprise(axe.to_world(box(a,bas,b,haut)))
        profil = [h+(cote-h)*progression(x) for h in (min(zs),max(zs)) for x in (a,b)]
        if not len(z) or max(z)-min(profil)>limite or max(profil)-min(z)>limite:
            return None
    info = dict(cote_m=cote, voie_min_m=round(min(zs),2), voie_max_m=round(max(zs),2),
                pente_pct=ceil(max(abs(h-cote) for h in zs)*1000/course)/10,
                limite_pct=cv.rampe_pente_max_pct, transition_m=round(transition,2),
                longueur_m=round(longueur,2), largeur_m=round(haut-bas,2), semi_enterre=bool(semi))
    info["contact_m"] = round(bouche.length,2)
    info["voie_supposee"] = bool(terrain_etude.voie_hypothese)
    info["texte"] = texte_acces(info)
    if prescriptions:
        info["texte"] += " PPR · " + " · ".join(dict.fromkeys(prescriptions)) + "."
    return pf,details,info


def chercher(t, r, cv, rep, maximum, projet, objectif, cotes):
    """Comparer toutes les hauteurs, en recalculant prospects, noyau et desserte."""
    from . import moteur
    if not rep or maximum.fixes or cv.rdc_activite or not t.voie_edges:
        return []
    if any(cv.modules[k].duplex for k in rep):
        return []
    candidats = []
    largeur = max(cv.allee_largeur_m,cv.acces_largeur_m,(r.desserte or {}).get("largeur_min_m") or 0)
    from .capacite_terrain import examiner
    cache, mesures = {}, {}
    trames = list(voies(t,replace(cv,allee_largeur_m=largeur)))
    for n in range(controles.niveaux_sous_plafond(cv,r) or 0,1,-1):
        famille = conv_pour_famille(cv,n)
        rv,ra = moteur.reculs_pour_hauteur(t,r,controles.sommet_m(famille,n))
        zone = sol.zone_pour(t,recul_voie_m=rv,reculs_autres=ra)
        propositions = list(laterales(t,r,replace(famille,allee_largeur_m=largeur),rep,n,trames)) if trames else []
        tv = replace(t,zone_implantation=zone,aire_zone_m2=zone.area,zone_morceaux=())
        for ep in (largeur+2*cv.place_longueur_m,largeur+cv.place_longueur_m):
            if zone.is_empty or zone.area<60:
                break
            c = replace(famille, profondeur_m=ep, allee_largeur_m=largeur)
            cle = zone.wkb,ep,c.largeur_coursive_m,c.surface_noyau_m2,c.max_logements_par_noyau,c.longueur_max_coursive_par_noyau_m
            if cle not in cache:
                choix = list(bandes(tv,c,rep))
                choix.sort(key=lambda b:(-len(b[2]),-len(b[-1]),-b[1].area))
                cache[cle] = choix[:12]
            for trame in cache[cle]:
                propositions.append((tv,c,etages(trame,c,n)))
        t.grille_candidats_prevus += len(propositions)
        for tv,c,sc in propositions:
            t.grille_candidats_examines += 1
            try:
                paquet,_ = moteur._evaluer(tv,sc.frame,c,r,"barre",n,1.,rep,"rdc",1,projet,
                                           maximum,scene_preparee=sc)
            except GEOSException:
                continue
            if paquet and paquet[1].places_imposees is not None and paquet[1].logements:
                try:
                    valide = caler_acces(paquet[0],c,r,cotes,mesures,examiner)
                except GEOSException:
                    # Une intersection indécidable ne démontre aucun accès.
                    continue
                if not valide:
                    continue
                _, _, info = valide
                paquet[0].socle = info
                paquet[0].implantation_pente = "Socle semi-enterré" if info["semi_enterre"] else "Socle au RDC"
                paquet[0].conv_etude = c
                clef = moteur._clef(objectif,paquet[5],paquet[1],n,"barre",1.)
                candidats.append((clef,paquet,"barre",n,1.))
    # La sélection de trames est bornée, même après évaluation de sa liste.
    t.grille_complete = False
    return candidats


def voies(t, cv):
    """Trames de desserte indépendantes de la direction des façades latérales."""
    pw, pl, largeur = cv.place_largeur_m, cv.place_longueur_m, cv.allee_largeur_m
    for frame,demi in reperes(t,largeur):
        sc = geo.scene_depuis(t,frame)
        sc.terrain_etude = t
        libre = sc.assiette_local
        if sc.ppr_rouge_local is not None:
            libre = libre.difference(sc.ppr_rouge_local)
        disponible = prep(libre.buffer(1e-7))
        marge = geo.marge_rue(sc)
        cases = prep((libre.difference(marge) if marge is not None else libre).buffer(1e-7))
        for axe in axes(demi,pw/2):
            axe = int(axe*1000)/1000
            bas, haut = axe-largeur/2, axe+largeur/2
            origine = 4. if marge is not None else pw
            file = []
            for i in range(floor(libre.bounds[2]/pw)):
                x = origine+i*pw
                if not disponible.covers(box(0.,bas,x+pw,haut)):
                    break
                for y in (bas-pl,haut):
                    g = box(x,y,x+pw,y+pl)
                    if cases.covers(g):
                        file.append(g)
            if file:
                yield frame,bas,haut,file


def equiper(sc, trames):
    """Retenir le couloir qui dessert le plus de places sans traverser le noyau."""
    bati = sc.of("batiment_emprise")[0].geom_local
    obstacles = unary_union([o.geom_local for o in sc.objets if o.niveau==0 and o.kind!="module"])
    rang = (0,0)
    choix = None
    for frame,bas,haut,file in trames:
        projection = prep(frame.to_local(sc.frame.to_world(bati)))
        interdit = prep(frame.to_local(sc.frame.to_world(obstacles)).buffer(-1e-7))
        libres = []
        for g in file:
            if interdit.intersects(box(0,bas,g.bounds[2],haut)):
                break
            if not interdit.intersects(g):
                libres.append((projection.covers(g),g))
        couvertes = sum(k for k,_ in libres)
        if not couvertes or (len(libres),couvertes)<=rang:
            continue
        rang = len(libres),couvertes
        libres.sort(key=lambda i:not i[0])
        choix = frame, (bas,haut,[g for _,g in libres])
    if choix:
        sc.axe_socle,sc.trame_socle = choix
        return True
    return False


def laterales(t,r,c,rep,n,trames):
    """Le mur en limite peut être oblique par rapport à l'allée du socle."""
    from . import moteur
    for mit in moteur.variantes_mitoyennes(t,r.implantation_limite):
        if len(mit)!=1:
            continue
        tv = replace(t,mitoyennes=mit)
        rv,ra = moteur.reculs_pour_hauteur(tv,r,controles.sommet_m(c,n))
        zone = sol.zone_pour(tv,recul_voie_m=rv,reculs_autres=ra)
        if zone is None or zone.is_empty or zone.area<60:
            continue
        tv = replace(tv,zone_implantation=zone,aire_zone_m2=zone.area,zone_morceaux=())
        bord = tv.autres_edges[mit[0]]
        points = list(bord.simplify(1e-7).coords)
        for a,b in zip(points,points[1:]):
            longueur = min(LineString([a,b]).length, r.implantation_limite.get("longueur_max_m") or float("inf"))
            if longueur < 5:
                continue
            frame = geo.Frame(*a,degrees(atan2(b[1]-a[1],b[0]-a[0])))
            sc = geo.scene_depuis(tv,frame)
            z = sc.zone_local.buffer(1e-7)
            for d in sorted({c.profondeur_m,*c.profondeurs_essai}):
                cv = replace(c,profondeur_m=d)
                for y in (0,-d):
                    span = geo._bande_x(z,y,y+d,0.,LineString([a,b]).length,pas=.1,min_len=5.)
                    if not span:
                        continue
                    lo,hi = span
                    modules,_ = geo._tile_seq(cv,0.,min(longueur,hi-lo),rep,cycle=True)
                    modules = modules[:cv.max_logements_par_noyau]
                    if not modules:
                        continue
                    l = modules[-1][1]
                    for fin in dict.fromkeys((hi,lo+l)):
                        bati = box(fin-l,y,fin,y+d)
                        if not z.covers(bati):
                            continue
                        scene = etages((sc,bati,modules,0,0,[]),cv,n)
                        if equiper(scene,trames):
                            yield tv,cv,scene


def texte_acces(info):
    def m(k):
        return f"{info[k]:.2f}".replace(".",",")
    titre = "Socle semi-enterré côté amont" if info["semi_enterre"] else "Socle au rez-de-chaussée"
    rue = "voie supposée, alignement à confirmer" if info["voie_supposee"] else "voie"
    return (f"{titre} à {m('cote_m')} m. Entrée de {m('largeur_m')} m sur {rue} "
            f"entre {m('voie_min_m')} et {m('voie_max_m')} m. "
            f"Accès de {m('longueur_m')} m, pente maximale estimée {m('pente_pct')} % "
            f"pour une hypothèse limite de {m('limite_pct')} %. "
            "Cotes à vérifier par levé. Girations et structure à confirmer.")
