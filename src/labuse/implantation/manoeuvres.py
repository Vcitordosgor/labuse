"""Essai cinématique du véhicule de référence sur la rampe et dans l'allée dessinée."""
from __future__ import annotations

from heapq import heappop, heappush
from functools import lru_cache
from math import asin, atan2, ceil, cos, dist, hypot, pi, sin, tau

import numpy as np
from shapely import multipoints, polygons
from shapely.geometry import LineString, MultiPoint, Polygon
from shapely.prepared import prep

# Renault Clio IV 0.9 TCe 90. Brochure Renault, cotes et braquage, consultée le 11/12/2026.
SOURCE = "https://renault.nc/CountriesData/New_Caledonia/images/Uploads/Brochures/Presentations/Brochure-Presentation-CLIO.pdf"
SOURCE_LARGEUR = "https://www.garagegasquet-renault.fr/wp-content/uploads/2019/03/BROCHURE-CLIO.pdf"
EMPATTEMENT, AVANT, ARRIERE, LARGEUR, GARDE = 2.589, .853, .621, 1.945, .120
# Rayon d'essai à l'essieu arrière, volontairement supérieur au rayon minimal de
# cet essieu. Le diamètre publié de 10,6 m est mesuré entre trottoirs à la roue extérieure.
RAYON = 5.3
RACCORD = EMPATTEMENT
GABARIT = dict(nom="Renault Clio IV TCe 90", empattement_m=EMPATTEMENT, avant_m=AVANT,
               arriere_m=ARRIERE, largeur_m=LARGEUR, garde_m=GARDE, rayon_essai_m=RAYON,
               source=SOURCE, source_largeur=SOURCE_LARGEUR)


def profil_vertical(longueur, chute, pente_max):
    """Deux raccords paraboliques tangents aux paliers et à la pente centrale."""
    if longueur < 2*RACCORD or chute <= 0:
        return None
    pente = chute/(longueur-RACCORD)
    courbure = pente/RACCORD
    # Erreur maximale entre profil et droite d'appui des essieux pour |z''| <= K.
    # Borne également valable quand les roues chevauchent plusieurs portions.
    perte = courbure * max(EMPATTEMENT**2/8, AVANT*(AVANT+EMPATTEMENT)/2,
                            ARRIERE*(ARRIERE+EMPATTEMENT)/2)
    if 100*pente > pente_max + 1e-6 or perte >= GARDE:
        return None

    def hauteur(x):
        if x < RACCORD:
            return -courbure*x*x/2
        if x > longueur-RACCORD:
            return -chute+courbure*(longueur-x)**2/2
        return -pente*(x-RACCORD/2)

    distances = sorted({0., RACCORD, longueur-RACCORD, longueur,
                        *(longueur*i/24 for i in range(1, 24))})
    return dict(pente_pct=round(100*pente, 2), raccord_m=RACCORD,
                garde_residuelle_mm=int((GARDE-perte)*1000),
                profil=[[round(d, 3), round(hauteur(d), 4)] for d in distances])


def _coins(x, y, theta):
    u, v = cos(theta), sin(theta)
    return [(x+u*l-v*w, y+v*l+u*w) for l,w in
            ((-ARRIERE, -LARGEUR/2), (EMPATTEMENT+AVANT, -LARGEUR/2),
             (EMPATTEMENT+AVANT, LARGEUR/2), (-ARRIERE, LARGEUR/2))]


def _tangentes(depart, arrivee):
    """Arcs de rayon constant reliés par leur tangente commune, en marche avant."""
    x,y,a = depart
    u,v,b = arrivee
    chemins = []
    for i in (-1, 1):
        cx,cy = x-i*RAYON*sin(a), y+i*RAYON*cos(a)
        for j in (-1, 1):
            ex,ey = u-j*RAYON*sin(b), v+j*RAYON*cos(b)
            d = hypot(ex-cx,ey-cy)
            if d < 1e-6 or abs(j-i)*RAYON > d:
                continue
            t = atan2(ey-cy,ex-cx)-asin((j-i)*RAYON/d)
            z1,z2 = (i*(t-a)) % tau,(j*(b-t)) % tau
            z1 = 0 if tau-z1 < 1e-6 else z1
            z2 = 0 if tau-z2 < 1e-6 else z2
            if max(z1,z2) > pi:
                continue
            poses = [depart]
            for centre, signe, origine, arc in [((cx,cy),i,a,z1),((ex,ey),j,t,z2)]:
                # Les deux positions à angle t délimitent le segment droit.
                n = max(1, ceil(arc/(pi/36)))
                for k in range(n+1):
                    theta = origine+signe*arc*k/n
                    poses.append((centre[0]+signe*RAYON*sin(theta),
                                  centre[1]-signe*RAYON*cos(theta),theta))
            chemins.append(poses)
    return sorted(chemins, key=lambda ps: sum(dist(p[:2],q[:2]) for p,q in zip(ps,ps[1:])))


def _passe(poses, libre):
    coins = _coins(*poses[0])
    for p,q in zip(poses,poses[1:]):
        fin = _coins(*q)
        if not libre.covers(Polygon(fin)):
            return False
        angle = abs((q[2]-p[2]+pi) % tau-pi)
        balayage = multipoints(coins + fin).convex_hull
        if angle > 1e-8:
            # La flèche de chaque coin borne l'écart à la corde entre deux poses.
            rayon_ext = RAYON+hypot(EMPATTEMENT+AVANT,LARGEUR/2)
            balayage = balayage.buffer(rayon_ext*(1-cos(angle/2)), join_style=2)
        if not libre.covers(balayage):
            return False
        coins = fin
    return True


def _explorer_allee(passage, origine, maximum=4500, subdivisions=24):
    """Propager des poses reliées dans les seules circulations communes.

    La grille sert au dédoublonnage. Chaque pose et chaque enveloppe sont
    contrôlées dans le repère métrique continu, sans déplacer le véhicule.
    """
    x0,y0,angle0 = origine
    libre = prep(passage.buffer(1e-6))
    pas_angle = tau/subdivisions
    maille = .7*24/subdivisions
    pas = RAYON*pas_angle

    @lru_cache(maxsize=432)
    def mouvement(indice, volant, sens):
        a = angle0 + indice*pas_angle
        delta = sens*volant*pas_angle
        if volant:
            def pose(f):
                t = a + delta*f
                return (volant*RAYON*(sin(t)-sin(a)), volant*RAYON*(cos(a)-cos(t)), t)
        else:
            def pose(f):
                return sens*f*pas*cos(a), sens*f*pas*sin(a), a
        points = [pose(i/3) for i in range(4)]
        enveloppe = multipoints([coin for p in points for coin in _coins(*p)]).convex_hull
        if volant:
            fleche = (RAYON+hypot(EMPATTEMENT+AVANT,LARGEUR/2))*(1-cos(pas_angle/6))
            enveloppe = enveloppe.buffer(fleche, join_style=2)
        return points[-1], np.asarray(enveloppe.exterior.coords)

    etats = [(x0,y0,0)]
    parents = [-1]
    frais = [(0,0)]
    file = [(0,0,0,0)]
    vus = {}
    while file and len(etats)<maximum:
        reprises, distance, precedent, sens_precedent = heappop(file)
        x,y,h = etats[precedent]
        for sens in (1,-1):
            nb = reprises + int(sens_precedent not in (0,sens))
            cout = (nb,distance+1)
            for volant in (0,-1,1):
                (dx,dy,_), env = mouvement(h,volant,sens)
                u,v,h2 = x+dx,y+dy,(h+sens*volant)%subdivisions
                cle = (round(u/maille),round(v/maille),h2,sens)
                if (cle in vus and vus[cle]<=cout) or not libre.covers(polygons(env + (x, y))):
                    continue
                vus[cle] = cout
                heappush(file,(nb,distance+1,len(etats),sens))
                etats.append((u,v,h2))
                parents.append(precedent)
                frais.append(cout)
    return [(x,y,angle0+h*pas_angle) for x,y,h in etats], parents, frais


def _derniere_manoeuvre(etats, parents, frais, arrivee, libre):
    # Une seconde recherche part de la case, entre ses voisines occupées.
    # Les deux arbres ne se rejoignent que par une trajectoire continue testée.
    depuis_case, precedents, sorties = _explorer_allee(libre.context, arrivee, maximum=1100, subdivisions=72)
    caps = {}
    for i,pose in enumerate(etats):
        caps.setdefault(round((pose[2]-arrivee[2])*12/pi)%24, []).append((i,pose))

    def jusqu_a(poses, liens, i):
        trajet = []
        while i >= 0:
            trajet.append(poses[i])
            i = liens[i]
        return trajet

    for j in sorted(range(len(depuis_case)),key=sorties.__getitem__):
        x,y,a = depuis_case[j]
        if dist((x,y), arrivee[:2]) < 2:
            continue
        ca,sa = cos(a),sin(a)
        candidats = []
        for i,(ex,ey,_) in caps.get(round((a-arrivee[2])*12/pi)%24, ()):
            dx,dy = ex-x,ey-y
            devant = dx*ca+dy*sa
            ecart = abs(dy*ca-dx*sa)
            if 1 < abs(devant) < 14 and ecart < .9:
                candidats.append((frais[i][0],ecart,-abs(devant),devant,i))
        for _,_,_,devant,i in sorted(candidats)[:6]:
            pose, q = etats[i], depuis_case[j]
            debut,fin = (q,pose) if devant>0 else (pose,q)
            for raccord in _tangentes(debut,fin):
                if _passe(raccord,libre):
                    return (list(reversed(jusqu_a(etats,parents,i))) +
                            (list(reversed(raccord)) if devant>0 else raccord) +
                            jusqu_a(depuis_case,precedents,j))
    return None


def _changements_de_sens(chemin):
    signes = []
    for (x,y,a),(u,v,_) in zip(chemin,chemin[1:]):
        avance = (u-x)*cos(a)+(v-y)*sin(a)
        if abs(avance)>1e-5:
            signe = 1 if avance>0 else -1
            if not signes or signes[-1]!=signe:
                signes.append(signe)
    return max(0,len(signes)-1)


def _schema(rampe, allee, places, reprises, chemin):
    """Plan métrique de l'essai, avec la même orientation et les mêmes obstacles."""
    x0,y0,x1,y1 = rampe.union(allee).union(MultiPoint([xy for g in places for xy in g.exterior.coords])).bounds
    echelle = min(556/max(.01,x1-x0), 300/max(.01,y1-y0))
    def xy(x,y):
        return f"{12+(x-x0)*echelle:.2f},{12+(y1-y)*echelle:.2f}"
    def contour(g, fond):
        anneaux = [g.exterior,*g.interiors]
        d = " ".join("M"+" L".join(xy(x,y) for x,y in a.coords)+" Z" for a in anneaux)
        return f'<path d="{d}" fill="{fond}" fill-rule="evenodd" stroke="#304943" stroke-width="1"/>'
    elements = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 580 330" role="img" aria-label="Manœuvre au sous-sol">',
                '<rect width="580" height="330" fill="#fafbf8"/>', contour(rampe,"#d1dce3"),contour(allee,"#ebece6")]
    for i, g in enumerate(places,1):
        couleur = "#ecebe8" if i not in reprises else ("#a9decb" if reprises[i] <= 3 else "#f0d7b3")
        elements.append(contour(g, couleur))
    if chemin:
        pts = " ".join(xy(x,y) for x,y in chemin)
        elements.append(f'<polyline points="{pts}" fill="none" stroke="#194c92" stroke-width="2.2"/>')
    return "".join(elements)+"</svg>"


def tester_places(rampe, allee, places):
    """Le véhicule démarre aligné au seuil. Les places voisines sont des obstacles."""
    p,q,r,s = list(rampe.exterior.coords)[:4]
    haut,bas = LineString([p,q]).centroid, LineString([r,s]).centroid
    a = atan2(bas.y-haut.y,bas.x-haut.x)
    # Partir avec le véhicule entier à l'intérieur, après le biais du seuil.
    avance = ARRIERE + abs((p[0]-q[0])*cos(a)+(p[1]-q[1])*sin(a))/2 + .01
    depart = (haut.x+avance*cos(a), haut.y+avance*sin(a),a)
    passage = rampe.union(allee)
    # Points d’arrêt où la voiture peut s’engager en marche arrière. Chaque
    # mouvement reste tangent au précédent et s'arrête avant le changement de sens.
    libre_commun = prep(passage.buffer(1e-6))
    etapes = []
    for d in (-4., -2., 0., 1., 2.5):
        pose = (bas.x+d*cos(a), bas.y+d*sin(a), a)
        if _passe([depart, pose], libre_commun) and d+haut.distance(bas)>avance:
            etapes.append((pose, [depart, pose]))
    # La recherche peut démarrer près du pied après une descente vérifiée en ligne droite.
    origine = (bas.x-2*cos(a), bas.y-2*sin(a), a)
    reseau = None
    exploration_possible = haut.distance(bas)>avance+2 and _passe([depart,origine],libre_commun)
    resultats, reprises, exemple = [], [], []
    for idx, place in enumerate(places):
        bords = list(place.minimum_rotated_rectangle.exterior.coords)
        u,v = max(zip(bords,bords[1:]),key=lambda paire:dist(*paire))
        ang = atan2(v[1]-u[1],v[0]-u[0])
        libre = prep(passage.union(place).buffer(1e-6))
        milieu = (EMPATTEMENT+AVANT-ARRIERE)/2
        for direction in (ang,ang+pi):
            arrivee = (place.centroid.x-milieu*cos(direction),place.centroid.y-milieu*sin(direction),direction)
            if not place.buffer(1e-6).covers(Polygon(_coins(*arrivee))):
                continue
            chemin = next((poses for poses in _tangentes(depart, arrivee) if _passe(poses,libre)),None)
            if chemin is None:
                for arret, approche in etapes:
                    sortie = next((ps for ps in _tangentes(arrivee, arret) if _passe(ps,libre)), None)
                    if sortie:
                        chemin = approche + list(reversed(sortie))
                        break
            if chemin is None and exploration_possible:
                if reseau is None:
                    reseau = _explorer_allee(passage, origine)
                manoeuvre = _derniere_manoeuvre(*reseau, arrivee, libre)
                if manoeuvre:
                    chemin = [depart] + manoeuvre
            if chemin:
                resultats.append(idx+1)
                reprises.append(_changements_de_sens(chemin))
                if not exemple:
                    exemple = [[x,y] for x,y,_ in chemin]
                break
    return dict(places_testees=len(places), places_avec_trajectoire=len(resultats),
                numeros=resultats, changements_de_sens=reprises, exemple=exemple, vehicule=GABARIT,
                schema_svg=_schema(rampe, allee, places, dict(zip(resultats,reprises)), exemple))
