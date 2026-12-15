"""Potentiel non dessiné. Ce calcul ne reçoit ni plan ni prix."""
from dataclasses import replace
from math import ceil, floor, isfinite
from shapely.ops import unary_union

from .hauteurs_terrain import reference
from .programme_maximum import repartir_total
from .regles import DESTINATION_PAR_PROJET
from .terrain import _zone_brute
from .uavap import _SECTEURS

DEFAUTS = dict(prudent=60, haut=85, rendement_bas=80, rendement_haut=90,
               ouvrage=25, surface=15, comble=60)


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
    if regle.validee and regle.valeur is not None:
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
        # Un niveau en ouvrage (enterré OU semi-enterré) et un RDC partiel.
        # Le second consomme la surface du programme, jamais comptée deux fois.
        ss = floor(min(bati,g["ss"])/p["ouvrage"]) if projet != "maisons" else 0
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
                            surface=max(0,requis-ss-rdc), avant_parking=initial)
            break
    if not meilleur:
        raise Incomplet("Aucun volume vérifiable avec ces hypothèses.")
    return meilleur


def volumes(t, r, cv, fond, p, secteur=None, voie=None):
    from .moteur import reculs_pour_hauteur
    from .capacite_terrain import limite_terrassement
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
        sol = taux(r.pleine_terre,0)
        if r.espaces_libres:
            sol = max(sol,r.espaces_libres.get("pct") or 0)
        if r.espaces_verts.validee and r.espaces_verts.hors_stationnement:
            sol = max(sol,r.espaces_verts.pct or 0)
        he = r.hauteur_egout.valeur if r.hauteur_egout.validee else None
        hf = r.hauteur_faitage.valeur if r.hauteur_faitage.validee else None
        if not (he or hf or (r.prospect_chiffre or {}).get("voie")):
            raise Incomplet("Hauteur non vérifiée.")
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
    capacites = []
    for n in range(1,etages+2):
        egout = cv.hauteur_egout_m(n)
        if he and egout>he+1e-8 or hf and cv.hauteur_sommet_m(n)>hf+1e-8:
            break
        for toit in (False,True):
            if toit and (not he or not hf or not p["comble"] or cv.toiture!="pente"):
                continue
            sommet = hf if toit else cv.hauteur_sommet_m(n)
            if secteur:
                distance = 3 if secteur=="S5" else 4 if n<=2 else 5
                rv = distance if secteur=="S3" else 0
                laterales = [i for i,nature in enumerate(t.autres_types)
                             if nature=="side" and t.autres_cadastrales[i]]
                if secteur=="S2" and len(laterales)!=2:
                    rv = 8.01
                ra = [0 if i in laterales[:2 if secteur=="S2" else 1] else distance
                      for i in range(len(t.autres_edges))]
            else:
                rv,ra = reculs_pour_hauteur(t,r,sommet)
                if r.insee=="97411" and r.zone.upper() in ("UM","UH","UJ","UD","UI"):
                    ra = [max(val,sommet/2) if i not in t.mitoyennes else val for i,val in enumerate(ra)]
            zone = _zone_brute(t,recul_voie_m=rv,reculs_autres=ra).intersection(logement)
            if zone.is_empty or zone.area<1:
                if not toit:
                    break
                continue
            zs = fond.sous_emprise(zone)
            if not zs or None in zs:
                raise Incomplet("Relief partiel dans la zone d’implantation.")
            # Gradins indépendants. Hypothèse d'une plateforme par tranche
            # de relief égale à un étage, et d'une cote au bas de la tranche.
            relief = max(zs)-min(zs)
            deniv = min(relief,cv.hauteur_etage_m)
            minimum = max([0.]+[h+.01 for z in t.ppr_zones for g,h in z.get("planchers",())
                               if g.intersection(zone).area>1e-6])
            surcote = max(0.,deniv-limite_terrassement(r,cv))
            if minimum:
                surcote = deniv+minimum
            if secteur:
                surcote = max(0.,max(zs)-2.99-voie)
            if he and egout+surcote>he+1e-7:
                continue
            if hf:
                sommet = min(sommet,hf-surcote)
            if sommet < cv.hauteur_sommet_m(n)-1e-7:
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
                                   limite=limite,niveaux=n,fraction=fraction,denivele=relief))
        else:
            continue
        break
    return capacites,reserve,source


def estimer(t,r,cv,maximum,projet,fond,hypotheses,*,secteur=None,voie=None):
    p = parametres(hypotheses)
    try:
        moyenne,sources = composition(maximum,cv)
        options,sol,source = volumes(t,r,cv,fond,p,secteur,voie)
        bornes = [borne(options,p,moyenne,maximum,cv,r,projet,t.aire_nette_m2,sol,secteur,h)
                  for h in (False,True)]
    except Incomplet as exc:
        return dict(motif=str(exc),hypotheses=p)
    return dict(prudent=bornes[0],haut=bornes[1],hypotheses=p,moyenne_m2=round(moyenne,2),
                surfaces=sources,source=source,sol_reserve_m2=round(sol,1),
                note="Gradins par tranches d’un étage. Ouvrage enterré ou semi-enterré sur un niveau, RDC déduit du plancher. Accès, prospects et calage à confirmer."+
                     (" Zone bleue sous prescriptions." if t.ppr_bleue_m2 else ""))
