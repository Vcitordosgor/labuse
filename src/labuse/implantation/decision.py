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
