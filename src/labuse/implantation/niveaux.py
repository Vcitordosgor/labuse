"""Une coupe par intersection avec les objets de chaque étage, dans le repère du plan."""
from __future__ import annotations

from collections import defaultdict
from html import escape
from math import isfinite

from shapely.geometry import LineString
from shapely.ops import unary_union


ETAGE = {"module", "noyau", "coursive", "rdc_activite"}


def _segments(g):
    if g.is_empty:
        return
    if g.geom_type == "LineString" and g.length > 0.01:
        yield g
    for part in getattr(g, "geoms", ()):
        yield from _segments(part)


def _axe(contexte):
    a = contexte.axe
    if not a or a["L"] <= 0:
        return None
    x, y = a["ox"], a["oy"]
    return LineString([(x, y), (x + a["ux"] * a["L"], y + a["uy"] * a["L"])])


def profil_toit(axe, ligne, ridge, demi, montee, croupes):
    """Minimum de plans affines, avec rupture de pente aux arêtiers."""
    a, b = ligne.boundary.geoms
    def hauteurs(point):
        d = ridge.project(point)
        h = montee*(1-point.distance(ridge)/demi)
        if not croupes:
            return [h]
        return [h, d-1, ridge.length-1-d]
    ds = [axe.project(a), axe.project(b)]
    intersection = ligne.intersection(ridge)
    if intersection.geom_type == "Point" and not intersection.is_empty:
        ds.insert(1, axe.project(intersection))
    points = set(ds)
    if croupes:
        for x,y in zip(ds,ds[1:]):
            p,q = hauteurs(axe.interpolate(x)), hauteurs(axe.interpolate(y))
            for i,j in ((0,1),(0,2),(1,2)):
                u,v = p[i]-p[j], q[i]-q[j]
                if u*v < 0:
                    points.add(x+(y-x)*u/(u-v))
    return [(x,max(0.,min(hauteurs(axe.interpolate(x))))) for x in sorted(points)]


def modele(scenario, contexte, feature):
    """Les cotes de projet sont des hypothèses. Le profil de terrain reste une série de mesures."""
    scene, conv = scenario.scene, scenario.conventions
    axe = _axe(contexte)
    profil = sorted((p["d_m"], p["alt_m"]) for p in contexte.tn_section or []
                    if p.get("alt_m") is not None and isfinite(p["alt_m"]))
    complet = (axe is not None and len(profil) >= 2 and len(profil) == len(contexte.tn_section)
               and profil[0][0] <= 0.05 and profil[-1][0] >= axe.length - 0.05
               and all(x[0] < y[0] for x, y in zip(profil, profil[1:])))
    # Une seule cote de référence pour une dalle donnée. Aucune extrapolation latérale du relief.
    def altitude(d):
        for (x0, y0), (x1, y1) in zip(profil, profil[1:]):
            if x0 <= d <= x1:
                return y0 + (y1 - y0) * (d - x0) / (x1 - x0)
        return None

    combles = sorted({o.niveau for o in scene.objets if o.comble and o.niveau is not None})
    niveaux = defaultdict(list)
    for o in scene.objets:
        if o.kind in ETAGE and o.geom_world is not None and o.niveau is not None:
            niveaux[o.ref, o.niveau].append(o.geom_world)
    dalles = {cle: unary_union(gs) for cle, gs in niveaux.items()}
    segments = []
    for (ref, n), g in dalles.items():
        if not complet:
            break
        for line in _segments(g.intersection(axe)):
            xs = [axe.project(line.interpolate(d)) for d in (0, line.length)]
            segments.append((min(xs), max(xs), ref, n))
    # La plateforme horizontale est calée au milieu de l'emprise traversée.
    bas = [s for s in segments if s[3] == 0]
    cote = altitude((min(s[0] for s in bas) + max(s[1] for s in bas)) / 2) if bas else None
    plateformes = getattr(scene, "plateformes", {})
    # Plan, coupe et volumes utilisent la même hypothèse. Si un corps manque,
    # ne lui attribuer ni la cote du voisin, ni une altitude nulle.
    if plateformes:
        cote = min(p["rdc_m"] for p in plateformes.values())

    def depart(ref):
        return plateformes.get(ref, {}).get("rdc_m") if plateformes else cote

    def decalage(ref):
        z = depart(ref)
        return round(z-cote, 3) if z is not None and cote is not None else None

    h = conv.hauteur_etage_m
    objets = []
    from .capacite import _affecter_duplex
    roles = _affecter_duplex([o for o in scene.objets if o.kind == "module"], conv)
    for o in scene.objets:
        if o.kind not in ETAGE or o.geom_world is None or o.niveau is None:
            continue
        props = {"kind": o.kind, "ref": o.ref, "niveau": o.niveau, "type_logement": o.type_logement,
                 "decalage_m": decalage(o.ref), "comble": o.comble, "z_relatif_m": round(o.niveau * h, 3),
                 "surface_dessinee_m2": round(o.geom_local.area, 3)}
        if id(o) in roles:
            props["partie_duplex"] = roles[id(o)]
        objets.append(feature(o.geom_world, props))
    for (ref, n), g in dalles.items():
        for poly in getattr(g, "geoms", [g]):
            if poly.geom_type == "Polygon":
                objets.append(feature(poly, {"kind": "dalle", "ref": ref, "niveau": n,
                                             "decalage_m": decalage(ref), "z_relatif_m": round(n * h, 3)}))
    if axe is not None:
        objets.append(feature(axe, {"kind": "axe_coupe"}))
    pans = []
    for ref, (ridge, demi, egout, sommet) in getattr(scene, "versants", {}).items():
        if not complet or ref not in plateformes:
            continue
        origine = plateformes[ref]["rdc_m"]
        for ligne in _segments(dalles[ref, 0].intersection(axe)) if (ref, 0) in dalles else ():
            points = profil_toit(axe, ligne, ridge, demi, sommet-egout, ref in getattr(scene, "croupes", ()))
            pans.append({"ref": ref, "base": origine+egout, "points": [
                (x, origine+egout+h) for x,h in points]})
    return {"toitures": pans, "plateformes": plateformes, "combles": combles, "objets": [x for x in objets if x], "profil_m": profil, "profil_complet": complet,
            "longueur_m": axe.length if axe is not None else None,
            "niveau_zero_estime_m": round(cote, 2) if cote is not None else None, "hauteur_etage_m": h,
            "sections": [{"de": round(x, 3), "a": round(y, 3), "ref": ref, "niveau": n}
                         for x, y, ref, n in segments]}


def coupe(m, *, gradins=False):
    """Échelles horizontale et verticale identiques. Ne pas combler un trou dans le profil."""
    def message(t):
        return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 760 100">'
                f'<text x="20" y="52" font-size="15">{escape(t)}</text></svg>')
    if not m["profil_complet"]:
        return message("Coupe indisponible · profil altimétrique incomplet.")
    base = m["niveau_zero_estime_m"]
    if not m["sections"] or base is None:
        return message("La coupe A–A′ ne traverse pas de rez-de-chaussée mesuré.")
    h = m["hauteur_etage_m"]
    profil, corps = m["profil_m"], m["sections"]
    plateformes = m.get("plateformes") or {}
    if plateformes and any(s["ref"] not in plateformes for s in corps):
        return message("Coupe indisponible · cote manquante sur un bâtiment traversé.")

    def zero(s):
        return plateformes[s["ref"]]["rdc_m"] if plateformes else base

    bas = min([zero(s) for s in corps] + [y for _, y in profil])
    precedent = m.get("sous_sol_initial") if gradins else None
    if precedent and precedent["segments"]:
        bas = min(bas, precedent["plancher_m"])
    haut = max([zero(s) + (s["niveau"] + 1) * h for s in corps] + [y for _, y in profil])
    pans = m.get("toitures") or []
    haut = max([haut] + [z for pan in pans for _,z in pan["points"]])
    sc = min(780 / m["longueur_m"], 245 / (haut - bas))
    x0 = 450 - m["longueur_m"] * sc / 2

    def x(d):
        return x0 + d * sc

    def y(z):
        return 301 - (z - bas) * sc
    titre = "B–B′ · Implantation en gradins" if gradins else "A–A′ · Volumes traversés par le profil"
    b = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 385" font-family="Inter, sans-serif">',
         '<rect width="900" height="385" fill="white"/>',
         f'<text x="25" y="26" font-size="17" font-weight="600">{titre}</text>']
    for pan in pans:
        pts = pan["points"]
        ligne = [(pts[0][0], pan["base"]), *pts, (pts[-1][0], pan["base"])]
        trace = " ".join(f"{x(d):.1f},{y(z):.1f}" for d,z in ligne)
        b.append(f'<polygon points="{trace}" fill="#b9dcd5" stroke="#255749"/>')
    for s in corps:
        n = s["niveau"]
        if n in m.get("combles", []) and any(p["ref"] == s["ref"] for p in pans):
            continue
        w = (s["a"] - s["de"]) * sc
        b.append(f'<rect x="{x(s["de"]):.1f}" y="{y(zero(s) + (n+1)*h):.1f}" width="{w:.1f}" '
                 f'height="{h*sc:.1f}" fill="#d9eee8" stroke="#255749" stroke-width="1.2"/>')
        if w > 55 and h * sc >= 16:
            lib = "Combles" if n in m.get("combles", []) else (f"R+{n}" if n else "RDC")
            if n == 0 and plateformes and w > 96:
                lib = f'{escape(str(s["ref"]))} · {zero(s):.2f} m'
            b.append(f'<text x="{x((s["de"] + s["a"])/2):.1f}" y="{y(zero(s)+(n+0.5)*h)+4:.1f}" '
                     f'font-size="13" text-anchor="middle">{lib}</text>')
    if precedent:
        for de, fin in precedent["segments"]:
            b.append(f'<line x1="{x(de):.1f}" x2="{x(fin):.1f}" y1="{y(precedent["plancher_m"]):.1f}" '
                     f'y2="{y(precedent["plancher_m"]):.1f}" stroke="#345a91" stroke-width="2" stroke-dasharray="6 3"/>')
    points = " ".join(f"{x(d):.1f},{y(z):.1f}" for d, z in profil)
    b.append(f'<polyline points="{points}" fill="none" stroke="#b8422f" stroke-width="2.5"/>')
    for lib, (d, z) in zip(("B", "B′") if gradins else ("A", "A′"), (profil[0], profil[-1])):
        b.append(f'<text x="{x(d):.1f}" y="327" font-size="14" text-anchor="middle">{lib} · {z:.1f} m</text>')
    hypothese = ("RDC supposés par bâtiment" if plateformes else f"Niveau zéro supposé à {base:.2f} m")
    b.append(f'<text x="25" y="356" font-size="14">Profil du terrain en rouge · {hypothese} · Hauteur d’étage {h:g} m</text>')
    if gradins:
        legende = ("Pointillé bleu · plancher du parking initial à titre de comparaison. Accès et structure à reprendre."
                   if precedent and precedent["segments"] else "Hors toiture et sous-sol. Accès aux paliers et soutènements à dimensionner.")
        b.append(f'<text x="25" y="376" font-size="13">{legende}</text></svg>')
        return "".join(b)
    b.append('<text x="25" y="376" font-size="13">Hors toiture et sous-sol. Terrassements, gradins et adaptation au terrain à vérifier.</text></svg>')
    if pans:
        b[-1] = b[-1].replace("Hors toiture et sous-sol.", "Toitures coupées au droit de l’axe. Hors sous-sol.")
    return "".join(b).replace(f"{base:.2f} m", f"{base:.2f} m".replace(".", ","))
