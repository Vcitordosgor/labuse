"""Confronter deux dossiers déjà instruits pour une seule demande, sans panacher leurs chiffres."""
import os

from .decision import decision

# Le sélecteur est figé au démarrage, identique pour la clé de cache et pour le solveur.
VERSION = "refonte-2-corps" if os.environ.get("LABUSE_ETUDE_REFONTE") == "1" else None


def applicable(entree):
    programme = entree.get("programme") or {}
    return (VERSION and programme.get("mode") == "maximum"
            and entree.get("stationnement") == "rdc" and not programme.get("rdc")
            and not programme.get("fixes")
            and entree.get("type_projet") not in {"maisons", "collectif_villas", "foyers", "lotissement"})


def comparer_corps(entree):
    programme = entree.get("programme") or {}
    return (VERSION and programme.get("mode") == "maximum" and programme.get("commande")
            and entree.get("stationnement") in {"sous_sol", "aerien"} and not programme.get("rdc")
            and not programme.get("fixes") and not programme.get("part_villas")
            and entree.get("type_projet") in {"collectif", "social", "etudiante"})


def lire(dossier):
    v = next((v for v in dossier.get("variantes") or ()
              if not v.get("absente") and v.get("role") == "votre_programme"), None)
    if not v:
        return {"logements": None, "motif": dossier.get("message") or "Aucun plan établi."}
    d = decision(dossier, v)
    stationnement = v.get("stationnement") or {}
    places = stationnement.get("places")
    minimum = stationnement.get("places_imposees")
    releve = dict(dessin=d["plan"], logements=None, par_type=v["programme"]["par_type"],
                  places=places, minimum=minimum, statut=d["statut"],
                  socle=stationnement.get("socle"), plancher_m2=v["resume"].get("sdp_m2"))
    reserve = next((dossier[k] for k in ("reserve_terrain", "reserve_sol", "reserve_activite")
                    if dossier.get(k)), None)
    terrain = dossier.get("comparaison_terrain") or {}
    if reserve:
        releve["motif"] = reserve
    elif (d["statut"] == "À revoir" or not d["coherent"] or d["manque"]
          or not d["plan"] or terrain.get("capacite_terrain") != d["plan"]
          or not terrain.get("retenu") or any(not b.get("hauteurs") or
              any(not h.get("conforme") for h in b["hauteurs"]) for b in terrain["retenu"])):
        releve["motif"] = "Dessin, relief ou contrôles insuffisants."
    elif minimum is None or places is None or places < minimum:
        releve["motif"] = "Barème ou places non démontrés."
    else:
        releve["logements"] = d["plan"]
    return releve


def choisir(ancien, nouveau):
    if ancien["study_id"] != nouveau["study_id"]:
        raise ValueError("Comparaison impossible entre deux demandes différentes.")
    a, b = lire(ancien), lire(nouveau)
    enveloppe = ancien.get("enveloppe") or nouveau.get("enveloppe") or {}
    haut = (enveloppe.get("haut") or {}).get("logements")
    if b["logements"] and (haut is None or b["logements"] > haut):
        b.update(logements=None, motif="Enveloppe non établie ou dépassée. Dessin écarté.")
    gagne = (b["logements"] or 0) > (a["logements"] or 0)
    retenu = "nouveau" if gagne else "ancien" if a["logements"] else None
    synthese = dict(version=VERSION, ancien=a, nouveau=b, retenu=retenu)
    return {**(nouveau if gagne else ancien), "recherche_conjointe": synthese}


def choisir_secteurs(avap, autres):
    """Les secteurs sont des hypothèses alternatives. Ne jamais agréger leurs programmes."""
    par_secteur = {ligne["secteur"]: ligne for ligne in autres["capacites"]}
    bilan = []
    for ligne in avap["capacites"]:
        code = ligne["secteur"]
        essai = par_secteur[code]
        a, b = ligne["logements"], essai["logements"]
        plafond = (ligne["enveloppe"].get("haut") or {}).get("logements")
        valide = b and plafond and b <= plafond and essai["places"] >= essai["minimum_places"]
        gagne = valide and b > (a or 0)
        bilan.append(dict(secteur=code, ancien=a, nouveau=b if valide else None,
                          motif=essai.get("motif") if not b else None if valide else "Borne ou places insuffisantes.",
                          retenu="nouveau" if gagne else "ancien" if a else None))
        if gagne:
            enveloppe = ligne["enveloppe"]
            ligne.clear()
            ligne.update(essai, enveloppe=enveloppe)
    return dict(version=VERSION, secteurs=bilan)
