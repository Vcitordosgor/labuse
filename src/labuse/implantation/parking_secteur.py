"""Contrôle du pavage par niveau et contours métriques réutilisés pour la lecture AVAP."""
from shapely.geometry import box
from shapely.ops import unary_union


def controle_niveau(places, allees, emprises, cv):
    """Places et bande frontale entières. Ne présume ni entrée ni liaison entre niveaux."""
    if not places:
        return True
    if not allees or not emprises:
        return False
    dalle = unary_union(emprises).buffer(1e-6)
    voie = unary_union(allees)
    libre = voie.buffer(1e-6)
    plein = unary_union(places)
    if (not dalle.covers(plein) or not dalle.covers(voie)
            or sum(g.area for g in places)-plein.area > 1e-6 or voie.intersection(plein).area > 1e-6):
        return False
    d = cv.allee_largeur_m
    for g in places:
        x,y,u,v = g.bounds
        largeur, profondeur = sorted((u-x,v-y))
        if (largeur < cv.place_largeur_m-1e-6 or profondeur < cv.place_longueur_m-1e-6
                or g.envelope.area-g.area > 1e-6):
            return False
        bouts = ((box(x,v,u,v+d),box(x,y-d,u,y)) if u-x < v-y
                 else (box(u,y,u+d,v),box(x-d,y,x,v)))
        if not any(libre.covers(b) for b in bouts):
            return False
    return True


def lecture(scene, cap, cv):
    """Un seul plan local pour le tracé et le comptage. Refuser toute divergence."""
    etages = {}
    for niveau, attendu in ((-1,cap.places_niveau_moins1),(-2,cap.places_niveau_moins2)):
        def objets(kind):
            return [o.geom_local for o in scene.of(kind) if o.niveau==niveau]
        places = objets("place_ss")
        allees = objets("allee_ss")
        emprises = objets("sous_sol_emprise")
        if len(places)!=attendu or not controle_niveau(places,allees,emprises,cv):
            return None
        if places:
            etages[niveau] = places,allees,emprises
    sol = [o.geom_local for o in scene.of("place")]
    if len(sol)+sum(len(v[0]) for v in etages.values())!=cap.places:
        return None
    if sol:
        etages[0] = (sol,[o.geom_local for o in scene.objets if o.kind in ("allee","acces")],[])
    return etages


def contours(scene, etages):
    """Chemins SVG en mètres, y inversé, sans interpoler de forme absente."""
    def trace(geoms):
        def chemin(geom):
            if geom.geom_type=="Polygon" and not geom.is_empty:
                for anneau in [geom.exterior,*geom.interiors]:
                    yield "M"+" ".join(f"{x:.3f},{-y:.3f}" for x,y in anneau.coords)+"Z"
            else:
                for part in getattr(geom,"geoms",()):
                    yield from chemin(part)
        return " ".join(s for g in geoms for s in chemin(g))
    x,y,u,v = scene.assiette_local.bounds
    return dict(cadre=f"{x-1} {-v-1} {u-x+2} {v-y+2}", terrain=trace([scene.assiette_local]),
                bati=trace([o.geom_local for o in scene.of("batiment_emprise")]),
                niveaux=[dict(niveau=z,nombre=len(places),places=trace(places),
                              allees=trace(allees), dalle=trace(dalles))
                         for z,(places,allees,dalles) in sorted(etages.items(),reverse=True)])
