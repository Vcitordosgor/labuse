"""Lecture commune à l’écran et au document. Aucune optimisation ici."""
from collections import Counter


def decision(payload, variante):
    demande = (payload.get("programme_saisi") or {}).get("demande") or {}
    plan = (variante.get("programme") or {}).get("par_type") or {}
    lignes = [{"type": k, "demande": demande.get(k, 0) if demande else None,
               "plan": plan.get(k, 0) if plan else None,
               "manque": max(0, demande.get(k, 0) - plan.get(k, 0)) if demande and plan else None}
              for k in sorted(set(demande) | set(plan))]
    manque = sum(l["manque"] for l in lignes) if demande and plan else None
    n = (variante.get("resume") or {}).get("logements")
    controles = Counter(c.get("resultat") or "Non effectué" for c in variante.get("controles") or [])
    coherence = bool(plan) and sum(plan.values()) == n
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
    statut = variante.get("verdict_affiche") or variante.get("verdict")
    if not coherence or controles["Échoué"]:
        statut = "À revoir"
    elif controles["Non effectué"] or controles["À confirmer"] or (payload.get("recherche") or {}).get("etat") == "partielle":
        statut = "À compléter"
    return {"lignes": lignes, "demande": sum(demande.values()) if demande else None,
            "plan": n, "manque": manque, "coherent": coherence, "verdict": verdict,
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
    brut = (round(clos + ouvertes + coursives, 1)
            if None not in (clos, ouvertes, coursives) else None)
    st = variante.get("stationnement") or {}
    return {"clos_estime": clos, "varangues": ouvertes, "coursives": coursives,
            "avec_ouverts": brut,
            "socle_enterre": st.get("emprise_dessinee_m2") if st.get("mode") == "sous_sol" else None}
