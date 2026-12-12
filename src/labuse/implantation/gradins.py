"""Esquisse étagée à l’intérieur des emprises du plan. Toutes les cotes sont en mètres."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import replace
from math import ceil, floor
from statistics import median

from shapely.geometry import LineString, box
from shapely.ops import unary_union

from . import niveaux
from .capacite import _logements_par_type
from .plateformes import _points
from .terrassements import volumes


def _tranches(objets):
    """Séparer aux joints verticaux communs. Une coupe ne traverse ni logement ni noyau."""
    entiers = [o.geom_local for o in objets if o.kind != "coursive"]
    union = unary_union([o.geom_local for o in objets])
    x0, y0, x1, y1 = union.bounds
    choix = []
    for axe in (0, 1):
        intervals = [(g.bounds[axe], g.bounds[axe+2]) for g in entiers]
        lo, hi = union.bounds[axe], union.bounds[axe+2]
        joints = sorted({b for _, b in intervals if lo+.01 < b < hi-.01
                         and all(not (a+.000001 < b < fin-.000001) for a, fin in intervals)})
        if joints:
            # Au plus quatre plateformes par corps. Choisir les joints proches des quarts.
            candidats = {min(joints, key=lambda x: abs(x-(lo+(hi-lo)*i/4))) for i in (1, 2, 3)}
            choix.append((len(candidats), hi-lo, axe, sorted(candidats)))
    if not choix:
        return [union]
    _, _, axe, joints = max(choix)
    bornes = [union.bounds[axe], *joints, union.bounds[axe+2]]
    return [union.intersection(box(a, y0, b, y1) if axe == 0 else box(x0, a, x1, b))
            for a, b in zip(bornes, bornes[1:])]


def reserver_hauteur(plateformes, hauteur_etage, egout, faitage):
    """Essayer 10 cm de réserve sans perdre les raccordements entre dalles ni dépasser le déblai admis."""
    cible = 0.10
    groupes = defaultdict(list)
    pas = round(hauteur_etage * 1_000_000)
    if pas <= 0 or abs(pas / 1_000_000 - hauteur_etage) > 1e-10:
        return None

    def marge(p):
        libre = egout - p["egout_aval_m"]
        if faitage is not None:
            libre = min(libre, faitage - p["sommet_aval_m"])
        return libre

    for ref, plateforme in plateformes.items():
        # Si deux étages étaient de plain-pied, la translation doit leur être commune.
        groupes[round(plateforme["rdc_m"] * 1_000_000) % pas].append(ref)
    avant = min(marge(p) for p in plateformes.values())
    abaissements = {}
    for refs in groupes.values():
        libre = min(marge(plateformes[r]) for r in refs)
        deblai_restant = min(hauteur_etage/2 - plateformes[r]["max_m"] + plateformes[r]["rdc_m"] for r in refs)
        delta = max(0, floor(min(deblai_restant, cible-libre) * 100 + 1e-7)) / 100
        abaissements.update(dict.fromkeys(refs, delta))
    # Deux piles séparées ne doivent pas soudain partager une altitude sans
    # réexaminer les accès correspondants. Conserver alors le calage déjà testé.
    nouveaux_groupes = {round((p["rdc_m"] - abaissements[r]) * 1_000_000) % pas
                        for r, p in plateformes.items()}
    if len(nouveaux_groupes) != len(groupes):
        abaissements = dict.fromkeys(plateformes, 0)
    for ref, delta in abaissements.items():
        p = plateformes[ref]
        for cle in ("rdc_m", "egout_aval_m", "sommet_aval_m"):
            p[cle] = round(p[cle] - delta, 2)
    return {"cible_m": cible, "marge_initiale_m": round(avant, 2),
            "marge_finale_m": round(min(marge(p) for p in plateformes.values()), 2),
            "abaissement_max_m": max(abaissements.values())}


def proposer(cotes, scenario, feature):
    """Volumes de principe. Les accès entre plateformes devront être dessinés séparément."""
    scene, conv, regles = scenario.scene, scenario.conventions, scenario.regles
    egout, sommet = regles.hauteur_egout, regles.hauteur_faitage
    if not egout.validee or not egout.valeur or not scene.plateformes:
        return None
    # Une cellule commerciale du RDC ne peut pas être répétée en étage comme un logement.
    if scene.of("rdc_activite"):
        return None
    groupes = defaultdict(list)
    for o in scene.objets:
        if o.kind in niveaux.ETAGE and not o.comble:
            groupes[o.ref].append(o)
    if not groupes or any(not ref or ref not in scene.plateformes for ref in groupes):
        return None
    # Combles et duplex demandent une vérification par paire et par versant au changement de niveau.
    if any(getattr(conv.modules.get(o.type_logement), 'duplex', False)
           for objets in groupes.values() for o in objets):
        return None
    ecart = max(conv.hauteur_egout_m(max(o.niveau for o in objets)+1)
                + scene.plateformes[ref]["rdc_m"] - scene.plateformes[ref]["min_m"] - egout.valeur
                for ref, objets in groupes.items())
    if ecart <= 0:
        return None
    parties = []
    for ref, objets in groupes.items():
        # Recomposer les étages sur la trame du RDC : ne jamais couper un logement
        # existant à l'étage lors d'un décrochement. Aucun débord hors des dalles initiales.
        base = [o for o in objets if o.niveau == 0]
        if not base:
            return None
        superposes = list(base)
        portes = base
        for etage in range(1,max(o.niveau for o in objets)+1):
            dalle = unary_union([o.geom_local for o in objets if o.niveau == etage]).buffer(.000001)
            # Une cellule ne réapparaît jamais au-dessus d'un vide du niveau précédent.
            portes = [o for o in portes if dalle.covers(o.geom_local)]
            superposes.extend(replace(o, niveau=etage) for o in portes)
        for i, g in enumerate(_tranches(base), 1):
            if g.is_empty or g.area < .001:
                continue
            monde = scene.frame.to_world(g)
            pts = [] if getattr(cotes, "fond", None) is not None else list(_points(monde))
            parties.append((f"{ref}.{i}", superposes, g, monde, pts))
    emprises = {ref: monde for ref, _, _, monde, _ in parties}
    terrain = {}
    fond = getattr(cotes, "fond", None)
    if fond is not None:
        for ref, geom in emprises.items():
            zs = fond.sous_emprise(geom)
            if not zs:
                return None
            terrain[ref] = zs
    else:
        pts = [p for *_, points in parties for p in points]
        if not pts or len(pts) > 4000:
            return None
        zs = cotes.lire(pts)
        if len(zs) != len(pts) or any(z is None for z in zs):
            return None
        cumul = 0
        for ref, _, _, _, points in parties:
            terrain[ref] = zs[cumul:cumul+len(points)]
            cumul += len(points)
    axe = _axe_gradins(emprises, {r: {"rdc_m": median(z)} for r, z in terrain.items()},
                       scenario.terrain.assiette)
    if axe is None:
        return None
    longueur = axe.length
    npts = max(2, ceil(longueur/(fond.pas if fond is not None else 5)))
    distances = {i*longueur/npts for i in range(npts+1)}
    for g in emprises.values():
        for segment in niveaux._segments(axe.intersection(g)):
            distances.update(axe.project(p) for p in segment.boundary.geoms)
    distances = sorted(distances)
    points_coupe = [axe.interpolate(d) for d in distances]
    profil = cotes.lire(points_coupe)
    if len(profil) != len(points_coupe) or None in profil:
        return None
    dalles, plateformes = [], {}
    for ref, objets, g, monde, points in parties:
        altitudes = terrain[ref]
        le_long = [z for p, z in zip(points_coupe, profil) if monde.distance(p) < .000001]
        mesures = altitudes + le_long
        bas, haut = floor(min(mesures)*100)/100, ceil(max(mesures)*100)/100
        # Hypothèse de dessin : déblai en amont limité à un demi-étage.
        mini = ceil((haut-conv.hauteur_etage_m/2)*100)/100
        rdc = max(mini, ceil(median(altitudes)*100)/100)
        # Descendre la dalle avant de supprimer des logements, dans la limite de déblai annoncée.
        for n in range(max(o.niveau for o in objets)+1, 0, -1):
            limite = bas + egout.valeur - conv.hauteur_egout_m(n)
            if sommet.validee and sommet.valeur is not None:
                limite = min(limite, bas + sommet.valeur - conv.hauteur_sommet_m(n))
            if mini <= limite:
                rdc = min(rdc, floor(limite*100)/100)
                break
        retenus = []
        for o in objets:
            n = o.niveau+1
            if (conv.hauteur_egout_m(n)+rdc-bas > egout.valeur+1e-8 or
                (sommet.validee and sommet.valeur is not None
                 and conv.hauteur_sommet_m(n)+rdc-bas > sommet.valeur+1e-8)):
                continue
            if o.kind == "coursive":
                geom = o.geom_local.intersection(g)
                if geom.area < .000001:
                    continue
            elif g.buffer(.000001).covers(o.geom_local):
                geom = o.geom_local
            else:
                continue
            retenus.append(replace(o, ref=ref, geom_local=geom, geom_world=scene.frame.to_world(geom)))
        if not any(o.kind == "module" for o in retenus):
            continue
        n = max(o.niveau for o in retenus)+1
        plateformes[ref] = dict(min_m=bas, max_m=haut, rdc_m=rdc, points=len(mesures),
                                egout_aval_m=round(conv.hauteur_egout_m(n)+rdc-bas, 2),
                                sommet_aval_m=round(conv.hauteur_sommet_m(n)+rdc-bas, 2))
        dalles.extend(retenus)
    if len({c["rdc_m"] for c in plateformes.values()}) < 2:
        return None
    from .paliers import ajuster
    circulation = ajuster(dalles, plateformes, conv, egout.valeur, sommet.valeur if sommet.validee else None)
    reserve = (reserver_hauteur(plateformes, conv.hauteur_etage_m, egout.valeur,
                                sommet.valeur if sommet.validee else None) if fond is not None else None)
    from .contexte import Contexte
    debut, fin = points_coupe[0], points_coupe[-1]
    ctx = Contexte(axe=dict(ox=debut.x, oy=debut.y, ux=(fin.x-debut.x)/longueur,
                            uy=(fin.y-debut.y)/longueur, L=longueur),
                   tn_section=[dict(d_m=d, alt_m=z) for d, z in zip(distances, profil)])
    scn = replace(scenario, scene=replace(scene, objets=dalles, plateformes=plateformes))
    m = niveaux.modele(scn, ctx, feature)
    if not m['profil_complet'] or len({s['ref'] for s in m['sections']}) < 2:
        return None
    repartition = _logements_par_type([o for o in dalles if o.kind == "module"], conv)
    from .recoupement_sous_sol import comparer
    recoupement = comparer(scene, dalles, plateformes, axe)
    if recoupement:
        m["sous_sol_initial"] = recoupement
    return dict(sous_sol_initial=recoupement, reserve_hauteur=reserve, terre_plein=volumes(fond, dalles, plateformes),
                circulation=circulation, plateformes=plateformes, par_type=repartition, logements=sum(repartition.values()),
                egout_aval_m=max(p["egout_aval_m"] for p in plateformes.values()),
                ecart_rdc_aval_m=round(max(p["rdc_m"]-p["min_m"] for p in plateformes.values()), 2),
                plafond_m=egout.valeur, article=egout.article, page=egout.page_pdf,
                depassement_initial_m=round(ecart, 2), modele=m, coupe_svg=niveaux.coupe(m, gradins=True))


def _axe_gradins(emprises, plateformes, terrain):
    ref = list(emprises)
    resultat, score = None, (0, 0, 0)
    rayon = terrain.envelope.length
    for i, nom in enumerate(ref):
        a = emprises[nom].representative_point()
        for autre in ref[i+1:]:
            b = emprises[autre].representative_point()
            d = a.distance(b)
            if d < .1:
                continue
            x, y = (b.x-a.x)/d, (b.y-a.y)/d
            axe = LineString([(a.x-rayon*x, a.y-rayon*y), (a.x+rayon*x, a.y+rayon*y)])
            coupes = {k: g.intersection(axe).length for k, g in emprises.items()}
            z = [plateformes[k]['rdc_m'] for k, l in coupes.items() if l > .1]
            qualite = (len(z), max(z)-min(z) if z else 0, sum(coupes.values()))
            if qualite <= score:
                continue
            bord = axe.intersection(terrain)
            ds = [axe.project(pt) for seg in niveaux._segments(bord) for pt in seg.boundary.geoms]
            if ds:
                resultat = LineString([axe.interpolate(min(ds)), axe.interpolate(max(ds))])
                score = qualite
    return resultat
