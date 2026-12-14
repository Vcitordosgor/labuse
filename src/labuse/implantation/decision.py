"""Lecture commune à l’écran et au document. Aucune optimisation ici."""
from collections import Counter


def libelle_signalement(valeur):
    """Les anciennes révisions ne prouvent pas que la commune n’a rien publié."""
    return str(valeur).replace("périmètre non publié par la commune", "périmètre absent des données consultées").replace(
        "non ingéré pour cette commune", "périmètre absent des données consultées")



def lecture_du_plan(variante):
    """Mesurer le contour effectivement transmis. Une voie proche ne vaut pas accès dessiné."""
    from shapely import set_precision
    from shapely.geometry import shape
    from shapely.ops import unary_union
    from labuse.gabarit._geom import to_metric

    objets = (variante.get("geojson") or {}).get("features") or []

    def contours(*kinds):
        return unary_union([to_metric(shape(f["geometry"])) for f in objets
                            if (f.get("properties") or {}).get("kind") in kinds and f.get("geometry")])

    zone = contours("zone")
    surfaces = sorted((round(g.area, 1) for g in getattr(zone, "geoms", [zone])
                       if g.geom_type == "Polygon" and not g.is_empty), reverse=True)
    resultat = {"implantation": round(zone.area, 1) if surfaces else None,
                "morceaux": surfaces, "acces_isole": None}
    rouge = contours("ppr_rouge")
    if rouge.is_empty:
        return resultat
    # La reprojection aller-retour peut ouvrir une fente de quelques nanomètres
    # au bord de l’assiette. Recaler les deux limites sur la même grille millimétrique.
    sol = set_precision(contours("assiette"), 0.001).difference(set_precision(rouge, 0.001))
    bati, reseau = contours("batiment_emprise"), contours("acces", "allee", "rampe")
    if sol.geom_type != "MultiPolygon" or bati.is_empty or reseau.is_empty:
        return resultat
    # Une bande rouge découpe le terrain. Chercher les secteurs bâtis sans contact
    # avec les allées représentées, sans conclure à l’interdiction d'un passage.
    secteurs = unary_union([g for g in sol.geoms if g.intersection(reseau).area < 0.01])
    isole = secteurs.intersection(bati).area
    if isole >= 1:
        resultat["acces_isole"] = (f"Le PPR rouge sépare {isole:.0f} m² d’emprise bâtie des accès "
                                   "et allées dessinés. Desserte distincte ou traversée à justifier.")
        modules = [o for o in (variante.get("modele_niveaux") or {}).get("objets", [])
                   if o.get("properties", {}).get("kind") == "module"]
        types = Counter(o["properties"].get("type_logement") for o in modules)
        if (modules and len(modules) == (variante.get("resume") or {}).get("logements")
                and types == Counter((variante.get("programme") or {}).get("par_type") or {})):
            dedans = 0
            for module in modules:
                if not module.get("geometry"):
                    break
                contour = to_metric(shape(module["geometry"]))
                if contour.area <= 0.01:
                    break
                aire = contour.intersection(secteurs).area
                if contour.area - aire <= 0.01:
                    dedans += 1
                elif aire > 0.01:
                    break
            else:
                if dedans:
                    groupe = "logement dessiné se trouve" if dedans == 1 else "logements dessinés se trouvent"
                    resultat["acces_isole"] += f" {dedans} {groupe} dans ce secteur."

    return resultat


def sous_sol_a_confier(variante, mode_demande=None):
    parking = variante.get("stationnement") or {}
    if (parking.get("mode") or mode_demande) != "sous_sol":
        return False
    # Le contrôle porte sur la continuité depuis la voie jusqu’au premier niveau.
    # Les trajets intérieurs seuls et un second niveau non vérifié ne suffisent pas.
    acces = [c for c in variante.get("controles") or [] if c.get("nom") == "Accès au sous-sol"]
    return not (parking.get("niveaux_sous_sol") == 1 and len(acces) == 1 and acces[0].get("resultat") == "Réussi")


def decision(payload, variante):
    demande = (payload.get("programme_saisi") or {}).get("demande") or {}
    plan = (variante.get("programme") or {}).get("par_type") or {}
    lignes = [{"type": k, "demande": demande.get(k, 0) if demande else None,
               "plan": plan.get(k, 0) if plan else None,
               "manque": max(0, demande.get(k, 0) - plan.get(k, 0)) if demande and plan else None}
              for k in sorted(set(demande) | set(plan))]
    manque = sum(l["manque"] for l in lignes) if demande and plan else None
    logements_dessines = (variante.get("resume") or {}).get("logements")
    controles = Counter(c.get("resultat") or "Non effectué" for c in variante.get("controles") or [])
    coherence = bool(plan) and sum(plan.values()) == logements_dessines
    niveaux = variante.get("distribution_niveaux") or []
    if niveaux:
        repartition = Counter()
        for niveau in niveaux:
            repartition.update(niveau.get("par_type") or {})
        coherence &= repartition == Counter(plan)
    if not coherence:
        verdict = "Décompte du plan à vérifier"
    elif manque:
        verdict = f"{manque} logement{'s' if manque > 1 else ''} de la demande manquant{'s' if manque > 1 else ''}"
    elif demande and demande == plan:
        verdict = "Programme retrouvé sur le plan"
    elif demande:
        verdict = "Programme différent de la demande"
    else:
        verdict = "Programme proposé"
    lecture = lecture_du_plan(variante)
    regles = payload.get("regles") or {}
    texte_uc = any(l.get("article") == "UC 10" and l.get("valeur") == 9
                   and (l.get("source_url") or "").endswith("/2019/03/3-RSglement.pdf#page=40")
                   for l in regles.get("lignes") or [])
    if manque and texte_uc and regles.get("insee") == "97409" and regles.get("zone") == "UC":
        ecart = " · ".join(f"{l['manque']} {l['type']}" for l in lignes if l["manque"])
        aire = (payload.get("terrain") or {}).get("aire_dessin_m2")
        lecture["objectif"] = (f"{sum(demande.values())} logements non démontrés. Il manque {ecart}. "
                               "Tester des ailes courtes à 9 m à l’égout. Justifier les retraits et les baies "
                               "principales en vis-à-vis (8 m entre ouvertures, UC 7 et 8 p. 39).")
        essais = variante.get("essais_ailes")
        if essais is not None and coherence:
            nb_essais = essais["examines"]
            resultat = (f"{nb_essais} plans à cage partagée examinés" if nb_essais else
                        "aucune paire d’ailes complète aux positions examinées")
            avant, apres = essais.get("maximum_avant_parking"), essais.get("maximum_apres_controles")
            if avant is not None:
                resultat += f", jusqu’à {avant} logements du programme avant stationnement"
            if apres is not None:
                resultat += f", {apres} après contrôle complet de ces essais"
            lecture["objectif_court"] = f"Il manque {ecart} sur ce plan pour atteindre {sum(demande.values())} logements."

            lecture["objectif"] = (f"Recherche à 9 m à l’égout · {resultat}. "
                                   "Justifier les retraits et les baies principales en vis-à-vis "
                                   "(8 m entre ouvertures, UC 7 et 8 p. 39).")
        if aire is not None and aire >= 4000:
            lecture["objectif"] += (" UC 10.2 p. 40 · 12 m à l’égout sur 40 % des constructions au plus "
                                     "si projet d’aménagement sur au moins 4 000 m². Éligibilité non établie.")
    statut = variante.get("verdict_affiche") or variante.get("verdict")
    if not coherence or controles["Échoué"]:
        statut = "À revoir"
    elif manque or (variante.get("programme") or {}).get("duplex") or (variante.get("stationnement") or {}).get("liaison") or lecture["acces_isole"] or controles["Non effectué"] or controles["À confirmer"] or (payload.get("recherche") or {}).get("etat") == "partielle":
        statut = "À compléter"
    if (payload.get("reserve_sol") or payload.get("reserve_terrain") or payload.get("reserve_activite")
            or (variante.get("programme") or {}).get("rdc_activite")):
        if statut != "À revoir":
            statut = "À compléter"
        if not demande and coherence and any(payload.get(k) for k in ("reserve_sol", "reserve_terrain", "reserve_activite")):
            verdict = "Esquisse géométrique uniquement"
    return {"sous_sol_a_confier": sous_sol_a_confier(variante, (payload.get("entrees") or {}).get("stationnement")),
            "lecture": lecture, "lignes": lignes, "demande": sum(demande.values()) if demande else None,
            "plan": logements_dessines, "manque": manque, "coherent": coherence, "verdict": verdict,
            "statut": statut, "controles": dict(controles)}


def perimetre(terrain):
    parties = [p.get("contenance_m2") for p in terrain.get("parcelles") or []]
    cadastre = sum(parties) if parties and all(v is not None for v in parties) else None
    return {"cadastre": cadastre, "part_etudiee": terrain.get("contenance_totale_m2"),
            "contour_mesure": terrain.get("aire_dessin_m2"),
            "implantation": terrain.get("zone_implantation_m2"),
            "hors_zone": terrain.get("aire_hors_zone_m2")}


def surfaces_plan(payload, variante):
    """Même contour que le calcul, avec ou sans les parties ouvertes.
    Les varangues sont des hypothèses par logement, les coursives sont dessinées.
    Aucune extrapolation des niveaux ou du socle enterré.
    """
    prog = variante.get("programme") or {}
    types = prog.get("par_type") or {}
    var = (payload.get("hypotheses") or {}).get("varangues") or {}
    niveaux = variante.get("distribution_niveaux") or []
    clos = (variante.get("resume") or {}).get("sdp_m2")
    coursives = (round(sum(l["coursive_m2"] for l in niveaux), 1)
                 if niveaux and all(l.get("coursive_m2") is not None for l in niveaux) else None)
    ouvertes = (round(sum(n * var[k] for k, n in types.items()), 1)
                if types and all(var.get(k) is not None for k in types) else None)
    duplex = prog.get("duplex") or {}
    if ouvertes is not None and duplex.get("demi_modules_sans_paire"):
        hors_logements = duplex.get("varangues_sans_paire_m2")
        ouvertes = round(ouvertes + hors_logements, 1) if hors_logements is not None else None
    brut = (round(clos + ouvertes + coursives, 1)
            if None not in (clos, ouvertes, coursives) else None)
    st = variante.get("stationnement") or {}
    return {"clos_estime": clos, "varangues": ouvertes, "coursives": coursives,
            "avec_ouverts": brut,
            "socle_enterre": st.get("emprise_dessinee_m2") if st.get("mode") == "sous_sol" else None}


def bilan_assiette(terrain):
    """Réconcilier les surfaces affichées au dixième sans déduire deux fois un recouvrement."""
    if terrain.get("aire_nette_m2") is None:
        return []
    contour = terrain["aire_dessin_m2"]
    nette = terrain["aire_nette_m2"]
    rouge = terrain.get("ppr_rouge_m2") or 0
    prescriptions = terrain.get("prescriptions_retirees_m2") or 0
    hors_rouge = max(0, round(contour - nette - rouge, 1))
    commun = max(0, round(prescriptions - hors_rouge, 1))
    lignes = []
    union = terrain.get("aire_union_m2")
    if union is not None and union > contour + 0.05:
        lignes.extend([("Union géométrique initiale", union),
                       ("Hors zone ou périmètre retenu", -round(union - contour, 1))])
    if rouge:
        lignes.append(("Zone rouge retirée", -rouge))
    if prescriptions:
        libelle = f"Prescriptions hors zone rouge ({prescriptions:g} m² au total"
        if commun:
            libelle += f", dont {commun:g} m² déjà retirés"
        if "ebc_hors_rouge_m2" in terrain:
            for cle, nom in (("ebc_hors_rouge_m2", "Espace boisé classé"),
                             ("reserve_hors_rouge_ebc_m2", "Emplacement réservé")):
                if terrain.get(cle):
                    lignes.append((nom + " hors déductions précédentes", -terrain[cle]))
            if commun:
                lignes.append(("Intersection rouge et prescriptions déjà déduite (rappel)", commun))
        else:
            lignes.append((libelle.replace(".", ",") + ")", -hors_rouge))
    lignes.append(("Base nette pour l’emprise et la perméabilité", nette))
    return [{"libelle": nom, "surface_m2": valeur} for nom, valeur in lignes]


def reserve_sol(regles, aire_nette):
    """Sans seuil cité, aucun nombre de logements ne peut servir d'engagement."""
    def connue(r):
        if not all(str(getattr(r, key, "") or "").strip() for key in ("article", "citation")):
            return False
        return r.absent or (r.validee and r.valeur is not None and 0 <= r.valeur <= 100)

    manque = []
    if not connue(getattr(regles, "emprise_ces", None)):
        manque.append("emprise au sol")
    el = getattr(regles, "espaces_libres", None) or {}
    deux_volets = (el.get("article") and el.get("citation") and el.get("statut", "valide") == "valide"
                   and isinstance(el.get("pct"), (float, int)) and 0 <= el["pct"] <= 100
                   and isinstance(el.get("part_permeable_fraction"), (float, int))
                   and 0 < el["part_permeable_fraction"] <= 1)
    if not deux_volets and not connue(getattr(regles, "pleine_terre", None)):
        manque.append("perméabilité")
    if not manque:
        return None
    return {"manque": manque, "base_m2": round(aire_nette, 1),
            "message": "Étude incomplète · " + " et ".join(manque)
                       + " à vérifier. Le dessin ne fixe ni capacité réglementaire ni base de prix."}
