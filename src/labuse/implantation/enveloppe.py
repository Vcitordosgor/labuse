"""Potentiel non dessiné. Ce calcul ne reçoit ni plan ni prix."""
from dataclasses import replace
from math import ceil, floor
from shapely.ops import unary_union

from .hauteurs_terrain import reference
from shapely.ops import substring
from .regles import DESTINATION_PAR_PROJET
from .terrain import _zone_brute
from .uavap import _SECTEURS

DEFAUTS = dict(prudent=60, haut=85, rendement_bas=70, rendement_haut=80,
               ouvrage=22, surface=15, comble=60)


def parametres(hypotheses):
    valeurs = (hypotheses or {}).get("enveloppe", {})
    if not isinstance(valeurs, dict) or valeurs.keys() - DEFAUTS.keys():
        raise ValueError("Hypothèses d’enveloppe inconnues.")
    p = {**DEFAUTS, **valeurs}
    for k, v in p.items():
        minimum = 0 if k == "comble" else 12.5 if k in ("ouvrage","surface") else 1
        if type(v) not in (int,float) or not minimum <= v <= 100:
            raise ValueError(f"Hypothèse {k} hors intervalle de {minimum} à 100.")
    if p["prudent"] > p["haut"] or p["rendement_bas"] > p["rendement_haut"]:
        raise ValueError("L’hypothèse prudente doit rester inférieure ou égale à l’hypothèse haute.")
    return p


class Incomplet(ValueError):
    pass


def taux(regle, silence):
    if regle.validee and regle.article and regle.citation and regle.valeur is not None and 0<=regle.valeur<=100:
        return regle.valeur
    if regle.absent and regle.citation_complete:
        return silence
    raise Incomplet(f"Règle manquante — {regle.nom}.")


def composition(maximum, cv):
    if maximum.fixes or not maximum.parts:
        raise Incomplet("Programme avec quantités fixes à vérifier.")
    c = maximum.commande
    villas = c.villas / 1000 if c else 0
    poids = {k: v*(1-villas)/sum(maximum.parts.values()) for k,v in maximum.parts.items() if v}
    if villas:
        poids["Villa"] = villas
    if poids.keys() - cv.modules.keys():
        raise Incomplet("Surface de module non renseignée.")
    moyenne = sum(cv.modules[t].surface_m2*w for t,w in poids.items())
    if not moyenne > 0:
        raise Incomplet("Surface moyenne inconnue.")
    sources = " · ".join(f"{k} {cv.modules[k].surface_m2:g} m² " +
                         ("commandés" if c and k in c.surfaces else "du catalogue ou saisis")
                         for k in poids)
    return moyenne, sources


def besoin(n, maximum, cv, regles, projet, sdp, avap):
    if not n or avap and n <= 2:
        return 0
    c = maximum.commande
    villas = floor(n*c.villas/1000+.5) if c else 0
    quantites = maximum.cible(n-villas)
    if villas:
        quantites["Villa"] = villas
    modules = [cv.modules[t] for t,num in quantites.items() for _ in range(num)]
    if not regles.stationnement.validee:
        raise Incomplet("Barème de stationnement non validé.")
    dest = DESTINATION_PAR_PROJET[projet]
    ex = regles.stationnement.exiger(modules, destination=dest, sdp_total=sdp)
    if not ex or not ex.couvert or ex.places is None:
        raise Incomplet("Barème ou arrondi de stationnement à confirmer.")
    return ex.places


def borne(gabarits, p, moyenne, maximum, cv, regles, projet, assiette, permeable, avap, haut):
    part = p["haut" if haut else "prudent"]/100
    rendement = p["rendement_haut" if haut else "rendement_bas"]/100
    local = (cv.rdc_activite or {}).get("surface_m2", 0)
    if local and cv.rdc_activite["usage"] != "local_commun":
        raise Incomplet("Stationnement de l’activité à vérifier séparément.")
    meilleur = None
    cache = {}
    for g in gabarits:
        bati = g["utile"] * part
        if bati < local:
            continue
        niveaux = g["niveaux"] + g["fraction"]
        brut = bati*niveaux - local
        if avap and brut*.05 > assiette-bati:
            continue
        libre = max(0., assiette-bati-permeable)
        sol = floor(libre/p["surface"]) if not avap else 0
        # Un ou deux niveaux enterrés. Le semi-enterré remplace le premier.
        # Le second consomme la surface du programme, jamais comptée deux fois.
        par_niveau = floor(min(bati,g["ss"])/p["ouvrage"]) if projet != "maisons" else 0
        ss = par_niveau * (2 if haut else 1)
        maximum_rdc = floor((bati-local)/p["ouvrage"]) if projet != "maisons" else 0
        initial = floor(brut*rendement/moyenne)
        if initial > 10000:
            raise Incomplet("Opération trop grande pour vérifier le barème unitaire.")
        for n in range(initial,-1,-1):
            if meilleur and n <= meilleur["logements"]:
                break
            # Hypothèse de plancher consommé par le programme, sans locaux ni parking.
            sdp = n*moyenne/rendement
            cle = n, rendement
            if cle not in cache:
                cache[cle] = besoin(n,maximum,cv,regles,projet,sdp,avap)
            requis = cache[cle]
            b = regles.stationnement
            integre = (ceil(requis*b.integ_pct/100) if b.integ_pct and
                       b.integ_seuil_m2 is not None and brut>b.integ_seuil_m2 else 0)
            rdc = max(0,requis-ss-sol,integre-ss)
            plancher = brut-rdc*p["ouvrage"]
            if rdc > maximum_rdc or plancher+1e-8 < sdp:
                continue
            limite = "stationnement" if n < initial else g["limite"]
            meilleur = dict(logements=n, limite=limite, niveaux=g["niveaux"],
                            comble_pct=round(100*g["fraction"],1), implantation_m2=round(g["zone"],1),
                            utilisable_m2=round(g["utile"],1), bati_m2=round(bati,1),
                            plancher_m2=round(plancher,1), habitable_m2=round(plancher*rendement,1),
                            places=requis, ouvrage=min(ss,requis), rdc=rdc,
                            surface=max(0,requis-ss-rdc), avant_parking=initial,
                            denivele_m=round(g["denivele"],2), limites_jointes=g["limites"],
                            niveaux_parking=ceil(min(ss,requis)/par_niveau) if par_niveau else 0)
            break
    if not meilleur:
        raise Incomplet("Aucun volume vérifiable avec ces hypothèses.")
    return meilleur


def retrait(t, r, hauteur, logement, secteur, n):
    """Choix entre recul et contact autorisé, sans cumuler des solutions incompatibles."""
    from .moteur import reculs_pour_hauteur, variantes_mitoyennes
    if secteur:
        from .avap_capacite import limite_reelle
        from .geometrie import alignement_brise
        from itertools import combinations
        if t.assiette.geom_type!="Polygon":
            raise Incomplet("Assiette discontinue à étudier par îlot.")
        t = replace(t,autres_edges=[limite_reelle(t.assiette.exterior,e) for e in t.autres_edges])
        distance = 3 if secteur=="S5" else 4 if n<=2 else 5
        laterales = tuple(i for i,nature in enumerate(t.autres_types)
                          if nature=="side" and t.autres_cadastrales[i])
        eligibles = [i for i,g in enumerate(t.autres_edges) if t.autres_cadastrales[i] and g.length>=8.]
        contacts = [(),*((i,) for i in eligibles)]
        contacts.extend((i,j) for i,j in combinations(eligibles,2)
                        if alignement_brise(t.autres_edges[i],t.autres_edges[j]) is not None)
        # S2 en retrait au-delà de la bande des huit mètres, ou en continuité.
        choix = [(8.01 if secteur=="S2" else distance,mit) for mit in contacts]
        if len(laterales)==2:
            choix.append((distance,laterales))
            if secteur!="S3":
                choix.append((0.,laterales))
        if secteur not in ("S2","S3"):
            choix.extend((0.,mit) for mit in contacts)
        meilleur = (logement.difference(logement),())
        for rv,mit in choix:
            if len(mit)==len(t.autres_edges):
                continue
            ra = [0 if i in mit else distance for i in range(len(t.autres_edges))]
            tv = replace(t,mitoyennes=mit,inset_m=0. if rv==0 else t.inset_m)
            zone = _zone_brute(tv,recul_voie_m=rv,reculs_autres=ra).intersection(logement)
            if zone.area<=meilleur[0].area:
                continue
            if any(zone.intersection(t.autres_edges[i].buffer(1e-6)).length<1 for i in mit):
                continue
            if rv==0 and not any(zone.intersection(g.buffer(1e-6)).length>=1 for g in t.voie_edges):
                continue
            meilleur = zone,mit
        return meilleur
    il = r.implantation_limite or {}
    rv,ra = reculs_pour_hauteur(replace(t,mitoyennes=()),r,hauteur)
    if r.insee=="97411" and r.zone.upper() in ("UM","UH","UJ","UD","UI"):
        ra = [max(val,hauteur/2) for val in ra]
    base = _zone_brute(t,recul_voie_m=rv,reculs_autres=ra).intersection(logement)
    best,nb = base,()
    if il.get("hauteur_max_m") and hauteur>il["hauteur_max_m"]:
        return base,()
    for indices in variantes_mitoyennes(t,il):
        if not indices:
            continue
        zone = _zone_brute(t,recul_voie_m=rv,
                           reculs_autres=[0 if i in indices else v for i,v in enumerate(ra)]).intersection(logement)
        for i in indices:
            bord = t.autres_edges[i]
            longueur = il.get("longueur_max_m")
            if longueur and bord.length>longueur:
                # Tronçon centré, les autres portions gardent leur retrait entier.
                demi = longueur / (2*len(indices) if il.get("longueur_cumulee") else 2)
                milieu = bord.length/2
                contact = substring(bord,milieu-demi,milieu+demi)
                zone = zone.difference(bord.buffer(ra[i]).difference(contact.buffer(ra[i],cap_style=2)))
        if zone.area>best.area and all(zone.intersection(t.autres_edges[i].buffer(1e-6)).length>1 for i in indices):
            best,nb = zone,tuple(indices)
    return best,nb


def tranches(fond, g, amplitude):
    """Tranches altimétriques pour l'estimation, sans créer de bâtiments fictifs."""
    import numpy as np
    from rasterio.features import shapes
    from shapely.geometry import shape
    from shapely.ops import transform

    zs = fond.sous_emprise(g)
    if not zs or None in zs:
        raise Incomplet("Relief incomplet dans la zone d’implantation.")
    if max(zs)-min(zs) <= amplitude:
        return [(g,min(zs),max(zs))]
    masque = np.isfinite(fond.valeurs)
    couches = np.zeros(masque.shape,dtype=np.int32)
    couches[masque] = np.floor(fond.valeurs[masque]/amplitude).astype(np.int32)
    items = []
    for geo,_ in shapes(couches,mask=masque,transform=fond.transform):
        morceau = shape(geo)
        if fond.projection:
            morceau = transform(lambda x,y: fond.projection.transform(x,y,direction="INVERSE"),morceau)
        morceau = morceau.buffer(-.01).intersection(g)
        if morceau.area < 1:
            continue
        z = fond.sous_emprise(morceau)
        if z and None not in z:
            items.append((morceau,min(z),max(z)))
    return items


def corriger_relief(t, r, cv, fond, zone, mit, egout, sommet, he, hf, mode, voie, cache):
    """Couper les parties trop hautes ou trop proches d'une limite plus basse."""
    from .capacite_terrain import limite_terrassement
    cle = zone.wkb
    if cle not in cache:
        cache[cle] = tranches(fond,zone,cv.hauteur_etage_m)
    retenus = []
    for bande,bas,haut in cache[cle]:
        # Pas de bonus de hauteur lié au déblai. Le point bas est aussi une
        # borne prudente pour une règle mesurée au milieu de tronçons.
        cote = max(bas,haut-limite_terrassement(r,cv))
        if mode=="voie" and voie is not None:
            # Même cote minimale que le calage AVAP, jamais un déblai de 3 m.
            cote = ceil((haut-2.99)*100)/100
            if cote>bas+3:
                continue
        morceaux = [(bande,cote)]
        for z in t.ppr_zones:
            for g,h in z.get("planchers",()):
                suivants = []
                for terrain,alt in morceaux:
                    touche = terrain.intersection(g)
                    if touche.area <= 1e-6:
                        suivants.append((terrain,alt))
                        continue
                    suivants.append((terrain.difference(g),alt))
                    suivants.append((touche,max(alt,haut+h+.01)))
                morceaux = suivants
        for morceau,rdc in morceaux:
            if morceau.area <= 1e-6:
                continue
            origine = voie if mode=="voie" else min(rdc,bas)
            if (he and rdc+egout>origine+he+1e-7) or (hf and rdc+sommet>origine+hf+1e-7):
                continue
            if mode!="voie" and r.insee=="97411":
                for i,bord in enumerate(t.autres_edges):
                    if i in mit:
                        continue
                    if bord.wkb not in cache:
                        vals = fond.sous_emprise(bord.buffer(1e-5))
                        if not vals or None in vals:
                            raise Incomplet("Altitude de limite non mesurée.")
                        cache[bord.wkb] = min(vals)
                    retrait = max(4.,(rdc+sommet-cache[bord.wkb])/2)
                    if morceau.distance(bord) < retrait:
                        morceau = morceau.difference(bord.buffer(retrait))
            if morceau.area > 1e-6:
                retenus.append(morceau)
    return unary_union(retenus)


def volumes(t, r, cv, fond, p, secteur=None, voie=None):
    if fond is None:
        raise Incomplet("Relief non disponible.")
    a = t.aire_nette_m2
    if secteur:
        ces, he, hf, etages = _SECTEURS[secteur]
        if voie is None:
            raise Incomplet("Cote de voie non établie.")
        if secteur != "S6" and 0 < (t.aire_union_m2 or t.aire_dessin_m2) < 200 and 0 < t.contenance_totale_m2 < 200:
            ces += 10
        # Le sol libre reste intégralement réservé, aucune voiture en front de rue.
        sol, mode, source = 100-ces, "voie", "AVAP art. 2, 4 et 5, p. 58 à 63 · Uavap.12 et 13"
    else:
        if not reference(r):
            raise Incomplet("Référence de hauteur non vérifiée.")
        mode, source = reference(r)
        ces = taux(r.emprise_ces,100)
        from .decision import reserve_sol
        manque = reserve_sol(r,a)
        if manque:
            raise Incomplet(manque["message"])
        sol = taux(r.pleine_terre,0) if not r.espaces_libres or r.pleine_terre.validee else 0
        if r.espaces_libres:
            sol = max(sol,r.espaces_libres.get("pct") or 0)
        if r.espaces_verts.validee and r.espaces_verts.hors_stationnement:
            sol = max(sol,r.espaces_verts.pct or 0)
        he = r.hauteur_egout.valeur if r.hauteur_egout.validee else None
        hf = r.hauteur_faitage.valeur if r.hauteur_faitage.validee else None
        if not (he or hf or (r.prospect_chiffre or {}).get("voie")):
            raise Incomplet("Hauteur non vérifiée.")
        if any(not (reg.validee or reg.absent) for reg in (r.recul_voie, r.recul_separatives)):
            raise Incomplet("Retraits non établis.")
        etages = 29
    reserve = a*sol/100
    logement = t.constructible if t.constructible is not None else t.assiette
    if logement.is_empty:
        raise Incomplet("Assiette vide.")
    interdits = [z["interdit_ss"] for z in t.ppr_zones if "interdit_ss" in z]
    connus = [z["geom"] for z in t.ppr_zones if z.get("lecture_bleue") and "geom" in z]
    if t.ppr_bleue is not None and not t.ppr_bleue.is_empty:
        interdits.append(t.ppr_bleue.difference(unary_union(connus)))
    exclusion = unary_union(interdits)
    capacites, cache = [], {}
    for n in range(1,etages+2):
        egout = cv.hauteur_egout_m(n)
        if not secteur and (he and egout>he+1e-8 or hf and cv.hauteur_sommet_m(n)>hf+1e-8):
            break
        for toit in (False,True):
            if toit and (not he or not hf or not p["comble"] or cv.toiture!="pente" or hf-egout<=2.1):
                continue
            sommet = hf if toit else cv.hauteur_sommet_m(n)
            zone,mit = retrait(t,r,sommet,logement,secteur,n)
            if zone.is_empty or zone.area<1:
                if not toit:
                    break
                continue
            zs = fond.sous_emprise(zone)
            if not zs or None in zs:
                raise Incomplet("Relief partiel dans la zone d’implantation.")
            relief = max(zs)-min(zs)
            zone = corriger_relief(t,r,cv,fond,zone,mit,egout,sommet,he,hf,mode,voie,cache)
            if zone.area < 1:
                continue
            fraction = 0.
            if toit:
                if secteur:
                    fraction = p["comble"]/100
                else:
                    # Hauteur résiduelle à la ligne de faîtage, hors plancher.
                    fraction = min(p["comble"]/100,max(0.,1-2.1/(sommet-egout)))
                if fraction<=0:
                    continue
            limites = {"reculs et hauteur":zone.area,"emprise":a*ces/100,"pleine terre":a-reserve}
            limite = min(limites,key=limites.get)
            capacites.append(dict(utile=limites[limite],zone=zone.area,ss=zone.difference(exclusion).area,
                                   limite=limite,niveaux=n,fraction=fraction,denivele=relief,limites=len(mit)))
        else:
            continue
        break
    return capacites,reserve,source


def estimer(t,r,cv,maximum,projet,fond,hypotheses,*,secteur=None,voie=None,zones_tri=()):
    from .inondation_tri import reduire
    p = parametres(hypotheses)
    t, note_tri = reduire(t, zones_tri)
    if t is None:
        return dict(motif=note_tri,hypotheses=p)
    try:
        moyenne,sources = composition(maximum,cv)
        options,sol,source = volumes(t,r,cv,fond,p,secteur,voie)
        bornes = [borne(options,p,moyenne,maximum,cv,r,projet,t.aire_nette_m2,sol,secteur,h)
                  for h in (False,True)]
    except Incomplet as exc:
        return dict(motif=(note_tri+" "+str(exc)).strip(),hypotheses=p)
    if bornes[1]["logements"] < bornes[0]["logements"]:
        return dict(motif="Le stationnement inverse les deux hypothèses. Revoir les taux.",hypotheses=p)
    return dict(prudent=bornes[0],haut=bornes[1],hypotheses=p,moyenne_m2=round(moyenne,2),
                surfaces=sources,source=source,sol_reserve_m2=round(sol,1),
                etage_m=cv.hauteur_etage_m,
                note=(note_tri+" " if note_tri else "")+"Gradins par tranches d’un étage. Jusqu’à un niveau enterré en prudent, deux en haut, premier niveau éventuellement semi-enterré. Parking au RDC déduit du plancher. Accès, prospects et calage à confirmer."+
                     (" Alignement à confirmer." if t.voie_hypothese else "")+
                     (" Zone bleue sous prescriptions." if t.ppr_bleue_m2 else ""))
