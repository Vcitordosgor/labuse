"""Service d'étude d'implantation — orchestre le moteur pour l'API (IMPLANTATION-2).

Un SEUL point d'entrée : `etudier_payload(session, entree)`. Il
  1. construit les conventions (hypothèses surchargées éventuelles) et, si le programme est saisi,
     la répartition + la demande par type ;
  2. appelle `moteur.etudier_multi` (jusqu'à 3 scénarios distincts, classés par l'objectif) ;
  3. REPROJETTE la géométrie dessinée (EPSG:2975) en GeoJSON WGS84 pour le plan masse de la carte ;
  4. assemble le payload servi : scénarios (résumé 3 chiffres, contrôles 4 états, sections repliables,
     GeoJSON), terrain, règles citées, hypothèses modifiables, versions du moteur et des règles.

Aucun calcul ici n'échappe au moteur : les chiffres sont TIRÉS de la géométrie (cf. capacite.py).
"""
from __future__ import annotations

import logging
import re
from math import gcd
from typing import Any, Optional

from shapely.geometry import mapping

from labuse.geo import to_4326

from . import contexte as contexte_mod
from . import controles as ctrl_mod
from . import moteur as moteur_mod
from . import planche as planche_mod
from . import rendu as rendu_mod
from .conventions import avec_surcharges, charger as charger_conventions
from .controles import (A_CONFIRMER, ECHOUE, NON_APPLICABLE, NON_EFFECTUE, REUSSI,
                        verdict_global)
from .ppr_diagnostic import diagnostic as diagnostic_ppr
from .programme_maximum import ProgrammeMaximum, repartir_total
from .regles import quantifier_surface_m2
from .verdict_etude import annoter as annoter_verdicts_affiches

OBJECTIFS = {"equilibre", "plus_logements", "plus_surface", "plus_simple"}

def _regles_non_verifiees(regles) -> list[dict]:
    """ETUDE-V6-2 (Lot 3) — obligations d'aménagement (espaces verts, marge plantée) SEULEMENT si elles ne
    sont PAS calibrées pour la zone : là où elles le sont (ex. UA Étang-Salé, correction §2), elles passent
    par un contrôle VÉRIFIÉ et ne figurent plus ici."""
    out = []
    if not (getattr(regles, "espaces_verts", None) and regles.espaces_verts.validee):
        out.append({"nom": "Espaces verts (hors stationnement)",
                    "exemple": "ex. UA : part de la parcelle à végétaliser, hors aires de stationnement",
                    "statut": "non vérifié",
                    "note": "non calibré pour cette zone — à vérifier au règlement ; réduirait la capacité."})
    if not (getattr(regles, "marge_plantee", None) and regles.marge_plantee.validee):
        out.append({"nom": "Marge plantée périphérique",
                    "exemple": "ex. UA : bande plantée en limite, sur une fraction du linéaire",
                    "statut": "non vérifié",
                    "note": "non calibré pour cette zone — à vérifier au règlement ; réduirait la capacité."})
    return out
TYPES_LOGEMENT = ("T1", "T2", "T3", "T4")  # ETUDE-V6 — le programme saisi va du T1 au T4
_REFS = ["A", "B", "C"]


def _pente_pct(deg: float) -> int:
    from labuse.pente_fmt import pente_pct
    return pente_pct(deg)


def _pente_fiche_deg(session, idus) -> Optional[float]:
    """DOCS-COHERENCE-1 (A4) — pente de la FICHE (RGE ALTI, `parcel_terrain.pente_moy_deg`), source
    UNIQUE affichée par tous les documents ; prise sur la parcelle principale (plus grande) de
    l'assiette. None si absente (le document omet alors la ligne, jamais un faux chiffre)."""
    from sqlalchemy import text
    row = session.execute(text(
        "SELECT pt.pente_moy_deg FROM parcel_terrain pt JOIN parcels p ON p.idu = pt.idu "
        "WHERE pt.idu = ANY(:i) AND pt.pente_moy_deg IS NOT NULL "
        "ORDER BY ST_Area(p.geom_2975) DESC LIMIT 1"), {"i": list(idus or [])}).scalar()
    return float(row) if row is not None else None


# ------------------------------------------------------------------ GeoJSON (4326)
def _feature(geom_2975, props: dict) -> Optional[dict]:
    if geom_2975 is None or geom_2975.is_empty:
        return None
    g = to_4326(geom_2975)
    # La reprojection 2975→4326 (pyproj) peut, en flottant, rendre AUTO-SÉCANTE une géométrie
    # pourtant valide côté métrique. On la revalide pour que le GeoJSON servi soit toujours valide.
    if not g.is_valid:
        g = g.buffer(0)
    if g.is_empty:
        return None
    return {"type": "Feature", "properties": props, "geometry": mapping(g)}


def _fc(features: list) -> dict:
    return {"type": "FeatureCollection", "features": [f for f in features if f]}


def _geojson_scenario(scenario) -> dict:
    """Une FeatureCollection par scénario : contexte terrain (parcelles, zone/reculs, voie, PPR) +
    objets du plan masse (bâtiments, modules RDC, noyaux, coursives, places, allées, accès, espaces
    libres). Chaque feature porte `kind` (+ niveau/type) pour l'activation de couches côté carte."""
    t, sc = scenario.terrain, scenario.scene
    feats: list = []
    for p in t.parcelles:
        if p.geom_2975 is not None:
            feats.append(_feature(p.geom_2975, {"kind": "parcelle", "ref": p.numero}))
    feats.append(_feature(t.assiette, {"kind": "assiette"}))
    # ETUDE-REPRISE-2 (étape 4) — la zone dessinée comprend les AUTRES morceaux constructibles bâtis.
    feats.append(_feature(ctrl_mod.zone_totale(t), {"kind": "zone"}))
    if getattr(t, "ppr_rouge", None) is not None:
        feats.append(_feature(t.ppr_rouge, {"kind": "ppr_rouge"}))
    if getattr(t, "ppr_bleue", None) is not None:
        feats.append(_feature(t.ppr_bleue, {"kind": "ppr_bleue"}))
    for g in t.voie_edges:
        feats.append({"type": "Feature", "properties": {"kind": "voie"},
                      "geometry": mapping(to_4326(g))})
    # objets du plan (vue RDC : modules/noyaux/coursives niveau 0, le reste tel quel)
    for o in sc.objets:
        if o.kind in ("module", "noyau", "coursive") and o.niveau not in (0, None):
            continue
        g = o.geom_world if o.geom_world is not None else o.geom_local
        feats.append(_feature(g, {"kind": o.kind, "niveau": o.niveau,
                                  "type_logement": o.type_logement, "ref": o.ref}))
    return _fc(feats)


# ------------------------------------------------------------------ compteurs / résumés
def _compte_controles(controles) -> dict:
    c = {REUSSI: 0, ECHOUE: 0, NON_EFFECTUE: 0, NON_APPLICABLE: 0, A_CONFIRMER: 0}
    for ct in controles:
        if ct.resultat in c:
            c[ct.resultat] += 1
    return {"reussi": c[REUSSI], "echoue": c[ECHOUE], "non_effectue": c[NON_EFFECTUE],
            "non_applicable": c[NON_APPLICABLE], "a_confirmer": c[A_CONFIRMER]}


def _facteur_limitant_phrase(facteurs_limitants: list, variante: Optional[dict]) -> Optional[str]:
    """ETUDE-V6-4 (items 10/11/13) — LA phrase « ce qui limite », calculée UNE SEULE FOIS côté serveur
    pour que l'écran et le PDF disent exactement les mêmes mots. Reprend la logique de l'écran :
    1er facteur limitant, sinon la limite de capacité de la variante ; en sous-sol, si la hauteur limite
    et que le terrain est en pente, on nomme la pente."""
    # FAISA-REGLES-1 (D-002) — n'affirmer QUE la contrainte qui MORD réellement : on nomme le premier
    # facteur dont `limitant` est vrai (impact mesuré > 0), jamais un facteur à impact nul laissé en tête
    # par le tri (ex. « stationnement aérien » quand 0 place n'est dessinée et ne limite rien).
    f0 = next((f for f in (facteurs_limitants or []) if f.get("limitant")), None)
    phrase = f0.get("facteur") if f0 else None
    if phrase is None and variante is not None:
        phrase = variante.get("limite_capacite")
    if variante is not None and (variante.get("stationnement") or {}).get("mode") == "sous_sol" \
            and phrase and str(phrase).startswith("hauteur"):
        m = _relief_pente(variante)
        if m:
            # DOCS-1 (décision Vic) — décimale à la virgule, jamais au point (« relief 2,2 m »).
            phrase = f"hauteur sur la pente (relief {str(m).replace('.', ',')} m)"
    return phrase


def _relief_pente(variante: Optional[dict]) -> Optional[str]:
    """Relief mesuré (m) du contrôle « Hauteur sur terrain en pente », ou None."""
    if variante is None:
        return None
    pente = next((c for c in (variante.get("controles") or [])
                  if c.get("nom") == "Hauteur sur terrain en pente"), None)
    m = re.search(r"relief[^\d]*([\d.,]+)\s*m", (pente or {}).get("mesure") or "") if pente else None
    return m.group(1) if m else None


def _facteur_limitant_detail(facteur: Optional[str], variante: Optional[dict]) -> Optional[str]:
    """ETUDE-V6-4 (item 10) — en sous-sol, si c'est la HAUTEUR qui plafonne, une phrase qui dit POURQUOI.
    Notre modèle enterre le parking sans surélever le RDC : la hauteur ne limite donc pas À CAUSE du
    sous-sol, mais parce que le terrain est en pente — le stationnement enterré a libéré le sol et c'est
    alors le relief qui plafonne le nombre de niveaux. On l'écrit, à l'écran comme au PDF."""
    if variante is None or (variante.get("stationnement") or {}).get("mode") != "sous_sol":
        return None
    if not (facteur and str(facteur).startswith("hauteur")):
        return None
    relief = _relief_pente(variante)
    niv = variante.get("niveaux_label")
    base = ("En sous-sol, le stationnement enterré libère le sol ; c'est alors le relief du terrain "
            f"qui plafonne la hauteur")
    if relief:
        base += f" (dénivelé {relief} m)"
    if niv:
        base += f", d'où un bâtiment limité à {niv}"
    return base + ". Le sous-sol est modélisé entièrement enterré, sans RDC surélevé."


COMBLES_PHRASE = "volume entre la hauteur à l'égout et la hauteur au faîtage"


def combles_affiches(scenario) -> Optional[dict]:
    """ETUDE-FORMES-3 (point 2) — les logements en combles DITS À PART : « dont N logements en combles », l'article
    et la page (citation du contrôle « Combles habitables », dédoublonnée) et la phrase du volume utilisé. Lecture
    seule du plan : N = modules du niveau combles de la distribution ; aucun chiffre ne change. None sans combles."""
    dist = getattr(getattr(scenario, "capacite", None), "distribution_niveaux", None) or []
    n = sum(sum((d.get("par_type") or {}).values()) for d in dist if d.get("combles"))
    if not n:
        return None
    ctrl = next((c for c in (getattr(scenario, "controles", None) or [])
                 if getattr(c, "nom", "") == "Combles habitables"), None)
    morceaux = []
    for m in ((getattr(ctrl, "citation", None) or "").split(" ; ")):
        if m.strip() and m.strip() not in morceaux:
            morceaux.append(m.strip())
    cit = " ; ".join(morceaux) or None
    pluriel = "s" if n > 1 else ""
    texte = (f"dont {n} logement{pluriel} en combles — {COMBLES_PHRASE}"
             + (f" ({cit})" if cit else " (article non cité)"))
    return {"logements": n, "citation": cit, "phrase": COMBLES_PHRASE, "texte": texte}


LIGNE_SECOURS = ("À vérifier : accès aux escaliers à moins de 50 m d'une voie praticable par les secours "
                 "(arrêté du 31/01/1986, art. 3)")


def a_verifier_secours(scenario) -> Optional[str]:
    """ETUDE-FORMES-4 (point 2) — texte seul, aucun calcul. Bâtiment de 3e famille (au-delà de R+3, combles comptés,
    `incendie.famille`) : la 3e famille A exige notamment des escaliers atteints par la voie échelles, que LABUSE ne
    vérifie pas ; la B ne peut donc pas être écartée et l'art. 3 lui impose des accès aux escaliers à moins de 50 m
    d'une voie engins. On le signale à vérifier. Rien en 2e famille."""
    from .incendie import famille
    dist = getattr(getattr(scenario, "capacite", None), "distribution_niveaux", None) or []
    combles = any(d.get("combles") for d in dist)
    return LIGNE_SECOURS if famille(int(scenario.niveaux) + (1 if combles else 0)) >= 3 else None


def _scenario_public(scenario, ref: str, conv=None) -> dict:
    """Vue servie d'un scénario : résumé (3 chiffres clés), sections repliables, contrôles, GeoJSON."""
    conv = getattr(scenario, "conventions", None) or conv   # ETUDE-FORMES-2 — profondeur DE CE scénario
    cap = scenario.capacite
    sd = rendu_mod.scenario_dict(scenario)
    controles = sd["controles_reglementaires"]
    ppr_detail = diagnostic_ppr(scenario.scene, getattr(scenario.terrain, "ppr_zones", []))
    for c, d in zip((c for c in controles if c["nom"] == "PPR — instruction par zone"), ppr_detail):
        noms = {"lots": "Lots", "batiment": "Bâtiments", "sous_sol": "Sous-sol",
                "places_surface": "Places au sol", "places_enterrees": "Places enterrées", "desserte": "Desserte"}
        mesures = d["intersections_m2"]
        c["mesure"] = " · ".join(f"{lib} {mesures[k]:.2f} m²" for k, lib in noms.items()
                                 if mesures.get(k)) or "Aucune emprise dessinée dans cette zone"
        if d.get("lecture_bleue"):
            c["mesure"] = f'{d["code"]} · {d["lecture_bleue"]["sous_sol"]}. ' + c["mesure"]
        if d.get("lecture_bleue") or d["etat"].startswith("§ 9.2"):
            c["detail"] = d["etat"] + ". " + " ".join(d["a_obtenir"]) + " Source : " + d["source_url"]
    # ETUDE-V6-7 (item 2) — SURFACE TENUE = Σ (logements DESSINÉS par type × surface saisie du type). Une
    # seule vérité (le plan), jamais la surface de la demande. `conv.modules[t].surface_m2` = surface saisie.
    surface_tenue = None
    if getattr(conv, "commande", None):
        # Le catalogue ne donne qu’une cible lorsque la surface n’a pas été imposée.
        surface_tenue = cap.shab_estimee_m2
    elif conv is not None and all(t in conv.modules for t in (cap.par_type or {})):
        surface_tenue = round(sum(n * conv.modules[t].surface_m2 for t, n in (cap.par_type or {}).items()), 1)
    return {
        "ref": ref,
        "forme": scenario.forme,
        "niveaux": scenario.niveaux,
        "niveaux_label": f"R+{max(0, scenario.niveaux - 1)}",
        "statut_etude": scenario.statut,
        "resume": {
            "logements": cap.logements,
            **({"villas": scenario.scene.villas} if getattr(scenario.scene, "villas", 0) else {}),
            "places": cap.places,
            "sdp_m2": cap.sdp_m2,
        },
        # recette Vic — en une ligne, ce qui plafonne la capacité (pas plus de logements / pas plus haut).
        "limite_capacite": moteur_mod.limite_capacite(scenario, scenario.regles),
        "controles_compte": _compte_controles(scenario.controles),
        "programme": {
            "par_type": cap.par_type,
            "shab_par_type_m2": cap.shab_par_type_m2,
            "shab_estimee_m2": cap.shab_estimee_m2,
            "ratio_shab_sdp": cap.ratio_shab_sdp,
            "mixite_applicable": cap.mixite_applicable,
            "logements_aides_imposes": cap.logements_aides_imposes,
            # ETUDE-REPRISE-4 (étape 10) — programme réel : logements aidés SAISIS (lignes « social ») et
            # rez-de-chaussée réservé (commerce / local commun).
            "logements_sociaux_saisis": getattr(cap, "logements_sociaux", 0),
            # ETUDE-REPRISE-4 (étape 9) — logements retirés au dernier niveau pour que le stationnement dessiné
            # les serve (le plan n'est plus jeté).
            "logements_retires_stationnement": getattr(cap, "logements_retires_stationnement", 0),
            "rdc_activite": ({"usage": cap.rdc_usage, "surface_m2": cap.rdc_activite_m2,
                              "stationnement": getattr(cap, "stationnement_local", None)}
                             if getattr(cap, "rdc_activite_m2", 0) else None),
            "sdp_aidee_imposee_m2": cap.sdp_aidee_imposee_m2,
            "surface_tenue_m2": surface_tenue,
            "duplex": getattr(cap, "duplex", None),
        },
        "distribution_niveaux": cap.distribution_niveaux,
        "combles": combles_affiches(scenario),             # ETUDE-FORMES-3 (point 2) — dits à part
        "a_verifier_secours": a_verifier_secours(scenario),   # ETUDE-FORMES-4 (point 2)
        "stationnement": {
            "places": cap.places,
            "places_imposees": cap.places_imposees,
            "residents": cap.places_imposees_residents,
            "visiteurs": cap.places_imposees_visiteurs,
            "publiques": cap.places_publiques_imposees,
            "conditions": list(cap.stationnement_conditions) + _reserve_hebergement(cap.type_projet),
            "page_arrondi": getattr(scenario.regles.stationnement, "page_arrondi", None),
            "details_places": cap.details_places,
            "m2_par_place": cap.m2_par_place,
            "surface_stationnement_m2": cap.surface_stationnement_m2,
            "note": scenario.scene.stationnement_note,
            "acces": sd["scenario"].get("acces"),
            # ETUDE-V6-2 (Lot 3) — parking enterré : mode, places au −1, emprise du sous-sol, rampe au sol.
            "mode": cap.stationnement_mode,
            "places_sous_immeuble": getattr(scenario.scene, "places_sous_immeuble", 0),
            **({"socle": scenario.scene.socle} if getattr(scenario.scene, "socle", None) else {}),
            "places_sous_sol": cap.places_sous_sol,
            "emprise_sous_sol_m2": cap.emprise_sous_sol_m2,
            # ETUDE-V6-7 (item 3) — emprise AFFICHÉE = emprise DESSINÉE (le contour tracé), source unique.
            "emprise_dessinee_m2": cap.emprise_sous_sol_m2,
            "surface_cumulee_m2": (scenario.scene.sous_sol or {}).get("surface_cumulee_m2"),
            "rampe_m2": cap.rampe_m2,
            "liaison": (scenario.scene.sous_sol or {}).get("liaison"),
            # ETUDE-V6-4/5 (item 9) — plan du niveau −1 (et −2) : capacité d'un niveau + niveaux CHOISIS +
            # répartition dessinée par niveau.
            "places_sous_sol_par_niveau": cap.places_sous_sol_par_niveau,
            "niveaux_sous_sol": cap.niveaux_sous_sol,
            "places_niveau_moins1": cap.places_niveau_moins1,
            "places_niveau_moins2": cap.places_niveau_moins2,
            # ETUDE-V6-2 (Lot 3, correction §3) — calcul de la rampe : profondeur / pente → longueur × largeur.
            "rampe_detail": ({k: (scenario.scene.sous_sol or {}).get(k) for k in
                              ("rampe_profondeur_m", "rampe_pente_pct", "rampe_longueur_m", "rampe_largeur_m")}
                             if scenario.scene.sous_sol else None),
            # ETUDE-V6-2 (Lot 3, correction) — surface au-dessus du sous-sol RETRANCHÉE de la pleine terre.
            "sur_dalle_m2": cap.sur_dalle_m2,
        },
        "surfaces_mesurees_m2": sd["tableau_capacite"]["surfaces_mesurees_m2"],
        "emprise_sol_m2": cap.emprise_sol_m2,
        "pleine_terre_m2": cap.pleine_terre_m2,
        "controles": controles,
        "checks_geometriques": sd["controles_geometriques"],
        "geojson": _geojson_scenario(scenario),
        "diagnostic_ppr": ppr_detail,
    }


# ------------------------------------------------------------------ ETUDE-V6 (Lot B) : variantes
_ROLE_LABELS = {"votre_programme": "Votre programme", "optimisation": "Optimisation",
                "alternative": "Alternative"}


def _grandeurs(terrain, regles, conv, scenario) -> dict:
    """Les QUATRE grandeurs du mandat, JAMAIS confondues : sol restant au sol, emprise encore
    mobilisable, SDP autorisée (plafond réglementaire), m² de programme (plancher) envisageables.
    Chacune porte un statut : mesuré (sur le dessin), dérivé (d'une règle), non vérifié (règle absente)."""
    conv = getattr(scenario, "conventions", None) or conv   # ETUDE-FORMES-2 — profondeur DE CE scénario
    cap = scenario.capacite
    # FAISA-REGLES-1 (E-058) — MÊME base que le dessin : l'emprise et le stationnement sont MESURÉS sur la
    # géométrie, donc les grandeurs dérivées (sol restant, emprise mobilisable, SDP autorisée) se calculent
    # sur la surface DESSINÉE constructible, comme le contrôle d'emprise (contrôles.py), jamais la contenance.
    contenance = getattr(terrain, "aire_nette_m2", terrain.aire_dessin_m2)
    emprise = cap.emprise_sol_m2 or 0.0
    stat = cap.surface_stationnement_m2 or 0.0
    sol_restant = max(0.0, contenance - emprise - stat)
    out = {
        "sol_restant": {"valeur_m2": round(sol_restant, 1), "statut": "mesuré",
                        "detail": f"{contenance:.0f} m² − {emprise:.0f} bâti − {stat:.0f} stationnement"},
    }
    ces = regles.emprise_ces
    if ces.validee and ces.valeur is not None:
        emprise_max = contenance * ces.valeur / 100.0
        out["emprise_mobilisable"] = {"valeur_m2": round(max(0.0, emprise_max - emprise), 1), "statut": "dérivé",
                                      "detail": f"CES {ces.valeur:.0f} % = {emprise_max:.0f} m² max − {emprise:.0f} m² dessinés"}
        h = regles.hauteur_plafond
        if h.validee and h.valeur is not None and conv.hauteur_etage_m > 0:
            # ETUDE-REPRISE-2 (étape 3) — niveaux sous le plafond selon les hypothèses (toiture comprise).
            niv_max = max(1, ctrl_mod.niveaux_sous_plafond(conv, regles) or 0)
            out["sdp_autorisee"] = {"valeur_m2": round(emprise_max * niv_max, 1), "statut": "dérivé",
                                    "detail": f"{emprise_max:.0f} m² × R+{niv_max - 1} (plafond {ctrl_mod._fr(h.valeur)} m)"}
        else:
            out["sdp_autorisee"] = {"valeur_m2": None, "statut": "non vérifié", "detail": "hauteur non chiffrée"}
    else:
        out["emprise_mobilisable"] = {"valeur_m2": None, "statut": "non vérifié", "detail": "CES non servi"}
        out["sdp_autorisee"] = {"valeur_m2": None, "statut": "non vérifié", "detail": "CES non servi"}
    out["programme_envisageable"] = {"valeur_m2": round(cap.sdp_m2, 1), "statut": "mesuré",
                                     "detail": "SDP (plancher) dessinée de la variante"}
    return out


def _variante_absente(role: str, reason: str) -> dict:
    """Une variante ABSENTE garde son onglet et DIT pourquoi (mandat §C : une variante vide s'explique)."""
    return {"ref": role, "role": role, "role_label": _ROLE_LABELS.get(role, role),
            "absente": True, "raison": reason}


def _variante_public(role: str, scenario, terrain, conv, regles, demande: dict) -> dict:
    """Vue servie d'une variante : le scénario public + rôle (mandat), verdict global (3 libellés),
    les 4 grandeurs, et l'écart CHIFFRÉ demande ↔ variante dessinée (donc prouvé)."""
    conv = getattr(scenario, "conventions", None) or conv   # ETUDE-FORMES-2 — profondeur DE CE scénario
    pub = _scenario_public(scenario, role, conv)
    pub["absente"] = False
    pub["raison"] = None
    pub["role"] = role
    pub["role_label"] = _ROLE_LABELS.get(role, role)
    pub["verdict"] = verdict_global(scenario.controles, statut_base=scenario.statut, terrain=terrain)
    pub["grandeurs"] = _grandeurs(terrain, regles, conv, scenario)
    cap = scenario.capacite
    if demande:
        dem_tot = sum(n for n in demande.values() if n > 0)
        pub["ecart"] = {
            "demande_total": dem_tot, "variante_total": cap.logements,
            "reserve_logements": cap.logements - dem_tot,
            "par_type_demande": {t: n for t, n in demande.items() if n > 0},
            "par_type_variante": cap.par_type, "prouve": True,
        }
    else:
        pub["ecart"] = None
    # ETUDE-V6-7 (item 4) — en SOUS-SOL, le sol libéré (plus de parking au sol) sert à bâtir plus : une phrase
    # dit comment il est utilisé, CHIFFRÉE si le bâtiment reste sous le plafond de hauteur (R+k < R+max).
    pub["sol_libere_note"] = _sol_libere_note(scenario, conv, regles)
    # ETUDE-V6-7 (suite) — si le plan dévie du PRORATA EXACT pour tenir dans les places du −1, on l'explique.
    pub["prorata_note"] = _prorata_note(scenario, demande, conv, regles)
    return pub


def _modules_retenus(modules, nombre, duplex):
    """Sélection stable par niveau. Un duplex garde deux demi-modules superposés."""
    if not duplex:
        return sorted(modules, key=lambda o: (o.niveau or 0, *o.geom_local.bounds))[:nombre]
    from .capacite import paires_duplex

    return [module for paire in paires_duplex(modules)[:nombre] for module in paire]


def _appliquer_programme_au_scenario(scenario, demande: dict, conv, regles) -> bool:
    """ETUDE-V6-8 (item 1) — UNE SEULE implantation : celle du programme du client. Quand le plan dessiné
    COUVRE la demande (overshoot au maximum du terrain), on rogne le SCÉNARIO LUI-MÊME (sa géométrie), puis
    on RECALCULE capacité + contrôles depuis le plan rogné. Ainsi plan masse, planche, répartition par
    niveau, coupe, SDP, places, contrôles et SHAB viennent TOUS du même plan (plus de patch de façade sur
    la vue servie). Renvoie True si le scénario a été rogné, False sinon (la demande ne couvre pas → prorata
    déjà dessiné par le moteur)."""
    conv = getattr(scenario, "conventions", None) or conv   # ETUDE-FORMES-2 — profondeur DE CE scénario
    from . import capacite as cap_mod
    cap = scenario.capacite
    par = cap.par_type or {}
    dem = {t: int(n) for t, n in demande.items() if n > 0}
    if not dem or any(par.get(t, 0) < n for t, n in dem.items()):
        return False                                             # ne couvre pas → prorata déjà appliqué
    # OVERSHOOT seulement : si le plan dessiné est DÉJÀ la demande exacte (aucun type en trop), on NE TOUCHE
    # PAS à la géométrie (la redessiner perturberait un plan déjà propre). Rien à rogner → rien à faire.
    if not (any(par.get(t, 0) > dem.get(t, 0) for t in par) or sum(par.values()) > sum(dem.values())):
        return False
    scene = scenario.scene
    # 1) retirer les modules EN TROP, en vidant les niveaux les plus HAUTS d'abord (étage du haut partiel) ;
    #    on garde `dem[t]` modules de chaque type, pris sur les niveaux les plus BAS (plan le plus compact).
    from collections import defaultdict
    par_type_mods: dict = defaultdict(list)
    for o in scene.of("module"):
        par_type_mods[o.type_logement].append(o)
    a_retirer: set = set()
    for t, lst in par_type_mods.items():
        garder = _modules_retenus(lst, dem.get(t, 0), conv.modules[t].duplex)
        a_retirer.update({id(o) for o in lst} - {id(o) for o in garder})
    scene.objets = [o for o in scene.objets if not (o.kind == "module" and id(o) in a_retirer)]
    # 2) stationnement rogné à la demande (barème PLU) : aérien → on retire les places EN TROP ;
    #    sous-sol → on redessine le niveau −1 à la cible (le sol reste libre, pleine terre en hausse).
    # Même règle et même assiette que le contrôle final, visiteurs et aide compris.
    # En cas d'incertitude, conserver le dessin existant sans inventer de cible.
    places_cible, _, _ = cap_mod._places_imposees(scene, conv, regles, cap.type_projet)
    if places_cible is None:
        places_cible = cap.places
    if cap.stationnement_mode == "sous_sol":
        places_cible = max(0, places_cible - len(scene.of("place")))
    if cap.stationnement_mode == "sous_sol":
        from .geometrie import poser_sous_sol
        for k in ("rampe", "sous_sol_emprise", "allee_ss", "place_ss"):
            scene.objets = [o for o in scene.objets if o.kind != k]
        poser_sous_sol(scene, conv, cible=places_cible, niveaux=cap.niveaux_sous_sol or 1)
    else:
        # on REDESSINE proprement le stationnement aérien à la cible (allée coupée au droit des places,
        # aucun tronçon mort — garanti par poser_stationnement) plutôt que de retirer des places une à une.
        from .geometrie import poser_stationnement, raccorder_acces_voie
        for k in ("place", "allee", "acces"):
            scene.objets = [o for o in scene.objets if o.kind != k]
        poser_stationnement(scene, conv, cible=places_cible)
        # ETUDE-REPRISE-4 — même chaîne que le moteur (`_finir`) : bouche d'accès prolongée jusqu'à la voie.
        raccorder_acces_voie(scene, conv)
    _actualiser_scenario(scenario, conv, regles)
    return True


def _actualiser_scenario(scenario, conv, regles):
    from . import capacite as cap_mod
    scene = scenario.scene
    # 3) espaces libres RECALCULÉS sur le plan rogné (le sol libéré par les objets retirés redevient libre),
    #    puis RECALCUL de tout depuis la MÊME géométrie.
    from .geometrie import poser_espaces_libres
    a_recalculer = {"espace_libre", "sol_couvert"} if scene.parking_rdc else {"espace_libre"}
    scene.objets = [o for o in scene.objets if o.kind not in a_recalculer]
    poser_espaces_libres(scene)
    scene.finaliser_monde()
    newcap = cap_mod.calculer(scene, conv, regles, scenario.terrain,
                              getattr(scenario.capacite, "type_projet", "collectif"))
    scenario.capacite = newcap
    scenario.checks_geo = ctrl_mod.verifier_geometrie(scene, scenario.terrain, conv, newcap, regles)
    scenario.controles = ctrl_mod.controles_reglementaires(scene, scenario.terrain, conv, newcap, regles)
    # ETUDE-V6-8b (bug 1) — le STATUT est recalculé sur le plan rogné : « simulation impossible » ne vaut que
    # si le plan est géométriquement INVALIDE (recouvrement ou surfaces ≠ assiette). Un bâtiment rogné garde
    # un RDC pleine largeur → l'allée peut laisser un court tronçon mort (contrôle de propreté) : cela ne rend
    # pas l'étude impossible. On ne force donc « impossible » que sur les contrôles d'INTÉGRITÉ.
    _integrite = [c for c in scenario.checks_geo
                  if any(k in c.nom for k in ("chevauchement", "somme des surfaces"))]
    geo_ok = all(c.ok for c in _integrite) if _integrite else ctrl_mod.geometrie_valide(scenario.checks_geo)
    scenario.statut = (ctrl_mod.statut_etude(scenario.controles, geo_ok, scene=scene,
                                             terrain=scenario.terrain, regles=regles)
                       if geo_ok else "simulation impossible")
    # CAPACITE-1 (D1) — AFFICHAGE : programme SAISI rogné → on réaligne la ligne de stationnement
    # (barème par logement → « À confirmer »), comme le scénario proposé. La capacité ne bouge pas.
    ctrl_mod.afficher_stationnement_a_confirmer(scenario.controles, regles)


def _raccorder_sous_sol(scenario, regles, session=None):
    from .liaisons import liaison
    scene, conv = scenario.scene, scenario.conventions
    ss = scene.sous_sol
    if not ss:
        return
    regle_sol = getattr(regles, "pleine_terre", None)
    aire = getattr(scenario.terrain, "aire_nette_m2", getattr(scenario.terrain, "aire_dessin_m2", None))
    minimum_sol = None
    if (aire is not None and regle_sol and regle_sol.validee and regle_sol.valeur is not None
            and (getattr(regles, "espaces_libres", None) or {}).get("pct") is None):
        minimum_sol = aire * regle_sol.valeur / 100
    diagnostic = liaison(scene, conv, session=session, desserte=regles.desserte,
                         logements=scenario.capacite.logements, minimum_sol=minimum_sol) or {
        "reliees": None, "total": ss.get("places_niveau_moins1", 0),
        "motif": "L’accès direct par l’aval reste à établir sur le terrain." if ss.get("places")
                 else "Aucun emplacement dessiné au sous-sol."}
    # Le rectangle tronqué pendant la recherche ne représente pas un accès.
    scene.objets = [o for o in scene.objets if o.kind != "rampe"]
    rampe = diagnostic.pop("rampe", None)
    if rampe is not None:
        scene.ajouter(rampe)
        ss["rampe_profondeur_m"] = max(ss["rampe_profondeur_m"], conv.hauteur_sous_sol_m)
        ss["rampe_m2"] = round(rampe.geom_local.area, 1)
        ss["rampe_longueur_m"] = diagnostic["longueur_m"]
        ss["rampe_pente_pct"] = (diagnostic.get("pente_pct") or
                                  round(100 * ss["rampe_profondeur_m"] / diagnostic["longueur_m"], 2))
        if diagnostic.get("palier_haut_m") and getattr(session, "session", None) is not None:
            from sqlalchemy.exc import SQLAlchemyError
            from shapely.errors import GEOSException
            from .raccord_voirie import lire_approche
            try:
                diagnostic["approche_voie"] = lire_approche(
                    session.session, session.fond, scene.frame.to_world(rampe.geom_local),
                    [p.idu for p in scenario.terrain.parcelles], assiette=scene.frame.to_world(scene.assiette_local),
                    palier_haut=diagnostic["palier_haut_m"])
            except (SQLAlchemyError, GEOSException):
                diagnostic["approche_voie"] = None
    elif diagnostic.get("longueur_m"):
        ss["rampe_profondeur_m"] = max(ss["rampe_profondeur_m"], conv.hauteur_sous_sol_m)
        ss["rampe_longueur_m"] = diagnostic["longueur_m"]
        ss["rampe_m2"] = round(ss["rampe_largeur_m"] * diagnostic["longueur_m"], 1)
    if ss.get("places_niveau_moins2"):
        diagnostic["motif"] += " La liaison au second sous-sol n’est pas étudiée."
    ss["liaison"] = diagnostic
    _actualiser_scenario(scenario, conv, regles)
    if ss.get("places") or ss.get("places_niveau_moins1") or ss.get("places_niveau_moins2"):
        _reserver_acces(scenario.controles, diagnostic)


def _reserver_acces(controles, diagnostic):
    """Le comptage ne prouve pas le raccord à la chaussée, même avec un tracé en plan."""
    for ligne in controles:
        if ligne.nom == "Stationnement" and ligne.resultat == REUSSI:
            ligne.resultat = A_CONFIRMER
            ligne.detail = " ".join(filter(None, [
                "Nombre de places respecté. Rampe d'accès à confirmer par l'architecte.",
                diagnostic.get("motif"), ligne.detail]))


def _sol_libere_note(scenario, conv, regles) -> Optional[str]:
    conv = getattr(scenario, "conventions", None) or conv   # ETUDE-FORMES-2 — profondeur DE CE scénario
    cap = scenario.capacite
    if cap.stationnement_mode != "sous_sol":
        return None
    niv = scenario.niveaux
    h = regles.hauteur_plafond
    niv_max = (ctrl_mod.niveaux_sous_plafond(conv, regles) or 0) if (h.validee and h.valeur and conv.hauteur_etage_m) else niv
    nb_bat = len({o.ref for o in scenario.scene.of("batiment_emprise")}) or 1
    forme = str(scenario.forme).replace("_", " ")
    base = (f"Le stationnement enterré libère le sol : {cap.logements} logements bâtis "
            f"({forme}, {nb_bat} bâtiment{'s' if nb_bat > 1 else ''})")
    if niv < niv_max:
        return (base + f", mais le bâtiment s'arrête à R+{max(0, niv - 1)} sous le plafond R+{max(0, niv_max - 1)} "
                f"— la hauteur réglementaire (ou le relief) borne la montée.")
    return base + f" au maximum réglementaire (R+{max(0, niv - 1)})."


def _prorata_note(scenario, demande: dict, conv, regles) -> Optional[str]:
    """Si le plan dessiné dévie du PRORATA EXACT de la demande POUR tenir dans les places du −1 (le prorata
    exact exigerait plus de places que le sous-sol n'en offre), on l'explique en une phrase : types retirés
    remplacés par des types plus sobres en places, pour tenir dans les N places du sous-sol. Sinon None."""
    conv = getattr(scenario, "conventions", None) or conv   # ETUDE-FORMES-2 — profondeur DE CE scénario
    cap = scenario.capacite
    if cap.stationnement_mode != "sous_sol" or not demande:
        return None
    drawn = {t: int(n) for t, n in (cap.par_type or {}).items() if n > 0}
    tenus = sum(drawn.values())
    if tenus <= 0:
        return None
    dem = {t: int(n) for t, n in demande.items() if n > 0}
    from .geometrie import _repartir_prorata
    ideal = _repartir_prorata(dem, tenus)                        # prorata exact (plus grand reste)
    ideal = {t: n for t, n in ideal.items() if n > 0}
    if ideal == drawn:
        return None                                              # pas de déviation
    # Le programme théorique ne donne pas les surfaces de ses noyaux.
    # N'attribuer un écart au parking que si les deux exigences sont chiffrées.
    b = regles.stationnement
    if (not b.validee or b.m2_par_place or (b.visiteurs and b.visiteurs.par_m2_sdp)
            or any(l.par_m2 or l.m2_tranche for l in b.lignes)
            or any(t not in conv.modules or conv.modules[t].social for t in ideal)):
        return None
    from .regles import DESTINATION_PAR_PROJET
    ex = b.exiger([conv.modules[t] for t, n in ideal.items() for _ in range(n)],
                  destination=DESTINATION_PAR_PROJET.get(cap.type_projet, "collectif"))
    cap_niveau = cap.places_sous_sol_par_niveau or cap.places
    if (not ex or not ex.couvert or cap.places_imposees is None or not cap_niveau
            or cap.niveaux_sous_sol != 1 or cap.places != cap.places_sous_sol
            or cap.places_imposees > cap_niveau or ex.places <= cap_niveau):
        return None

    retires = {t: ideal.get(t, 0) - drawn.get(t, 0) for t in set(ideal) | set(drawn) if ideal.get(t, 0) > drawn.get(t, 0)}
    ajoutes = {t: drawn.get(t, 0) - ideal.get(t, 0) for t in set(ideal) | set(drawn) if drawn.get(t, 0) > ideal.get(t, 0)}
    if not retires or not ajoutes:
        return None

    def _fmt(d: dict) -> str:
        return " et ".join(f"{n} {t}" for t, n in sorted(d.items()))

    return (f"{_fmt(retires)} remplacé{'s' if sum(retires.values()) > 1 else ''} par {_fmt(ajoutes)} "
            f"pour tenir dans les {cap_niveau} places du sous-sol.")


# ------------------------------------------------------------------ règles citées (affichage)
def _regles_affichables(sd: dict) -> list[dict]:
    """Lignes de règles pour l'affichage (nom, valeur, unité, citation) — depuis version_regles."""
    vr = sd["version_regles"]
    out = []
    for cle in ("recul_voie", "recul_separatives", "emprise_ces", "hauteur_egout",
                "hauteur_faitage", "pleine_terre"):
        r = vr.get(cle)
        if r:
            out.append({"nom": r["nom"], "valeur": r["valeur"], "unite": r["unite"],
                        "validee": r["validee"], "article": r["article"],
                        "page_pdf": r["page_pdf"], "citation": r["citation"]})
    mx = vr.get("mixite") or {}
    if mx.get("validee"):
        out.append({"nom": "mixité sociale", "valeur": mx.get("quota_pct"), "unite": "%",
                    "validee": True, "article": mx.get("article"), "page_pdf": mx.get("page_pdf"),
                    "citation": mx.get("citation"), "seuil_m2": mx.get("seuil_m2")})
    st = vr.get("stationnement_bareme") or {}
    if st.get("validee"):
        out.append({"nom": "stationnement (barème)", "valeur": None, "unite": None,
                    "validee": True, "article": st.get("article"), "page_pdf": st.get("page_pdf"),
                    "citation": st.get("citation")})
    return out


def _plu_doc_url(insee: str, zone: str | None = None) -> Optional[str]:
    """ETUDE-AUDIT-FIX-1 LOT 4 (défaut 10) — URL du PDF du RÈGLEMENT OFFICIEL (méta du document calibré),
    pour un lien profond « Lire l'article » à la BONNE PAGE (vs l'ancien viewer Géoportail sans page)."""
    from ..faisabilite.zonage import reglement_source
    return (reglement_source(insee, zone) or {}).get("url")


def _decore_regles(lignes: list[dict], source_url: Optional[str], millesime: Optional[str]) -> list[dict]:
    """ETUDE-V6-4 (item 3) — chaque règle porte le lien du document PLU officiel et son millésime, pour que
    « Lire l'article » affiche l'extrait exact (texte, article, page, millésime) avec le lien, partout.
    ETUDE-AUDIT-FIX-1 LOT 4 (défaut 10) — le lien pointe la BONNE PAGE du PDF officiel (`#page=N`)."""
    for l in lignes:
        pg = l.get("page_pdf")
        l.setdefault("source_url", f"{source_url}#page={pg}" if (source_url and pg) else source_url)
        l.setdefault("millesime", millesime)
    return lignes


# ------------------------------------------------------------------ programme saisi → demande/répartition
# ETUDE-REPRISE-4 (étape 10) — types de base acceptés dans une ligne de programme. T1–T4 : types du moteur ;
# Studio et T5 : types OPTIONNELS du catalogue (ajoutés seulement si le client les saisit).
_BASES_PROGRAMME = {"STUDIO": "Studio", "T1": "T1", "T2": "T2", "T3": "T3", "T4": "T4", "T5": "T5"}
_PIECES_BASE = {"Studio": 1, "T1": 1, "T2": 2, "T3": 3, "T4": 4, "T5": 5}


def specs_programme(programme: dict | None) -> dict[str, dict]:
    """ETUDE-REPRISE-4 (étape 10) — une ligne saisie = un TYPE DE MODULE : {clé: {base, pieces, surface_m2,
    varangue_m2, social, duplex}}. La clé reste le type nu (« T2 ») quand le type n'a qu'une variante ordinaire ;
    sinon elle porte ce qui la distingue (« T2 45 m² », « T2 social », « T5 duplex »). Duplex : T4 ou T5 seulement
    (ValueError sinon). Rien n'est ajouté que le client n'ait saisi."""
    lignes = []
    for ligne in (programme or {}).get("lignes", []) or []:
        base = _BASES_PROGRAMME.get(str(ligne.get("type", "")).strip().upper())
        if base is None:
            continue
        duplex = bool(ligne.get("duplex"))
        if duplex and base not in ("T4", "T5"):
            raise ValueError(f"duplex : réservé aux T4 et T5 (ligne {base})")
        s = ligne.get("surface_m2")
        v = ligne.get("varangue_m2")
        lignes.append({"base": base, "pieces": _PIECES_BASE[base],
                       "surface_m2": quantifier_surface_m2(s) if s else None,
                       "varangue_m2": float(v) if isinstance(v, (int, float)) else None,
                       "social": bool(ligne.get("social")), "duplex": duplex,
                       "nombre": int(ligne.get("nombre") or 0)})
    # variantes distinctes par type de base
    par_base: dict[str, list] = {}
    for l in lignes:
        sig = (l["surface_m2"], l["social"], l["duplex"])
        if sig not in [(x["surface_m2"], x["social"], x["duplex"]) for x in par_base.setdefault(l["base"], [])]:
            par_base[l["base"]].append(l)
    out: dict[str, dict] = {}
    for base, vs in par_base.items():
        surfaces_distinctes = len({x["surface_m2"] for x in vs}) > 1
        for x in vs:
            cle = base
            if surfaces_distinctes and x["surface_m2"] is not None:
                cle += f" {x['surface_m2']:g} m²".replace(".", ",")
            if x["social"]:
                cle += " social"
            if x["duplex"]:
                cle += " duplex"
            out[cle] = {k: x[k] for k in ("base", "pieces", "surface_m2", "varangue_m2", "social", "duplex")}
    return out


def _cle_ligne(ligne: dict, specs: dict[str, dict]) -> str | None:
    base = _BASES_PROGRAMME.get(str(ligne.get("type", "")).strip().upper())
    if base is None:
        return None
    s = ligne.get("surface_m2")
    s = quantifier_surface_m2(s) if s else None
    for cle, sp in specs.items():
        if (sp["base"] == base and sp["social"] == bool(ligne.get("social")) and sp["duplex"] == bool(ligne.get("duplex"))
                and (sp["surface_m2"] == s or sum(1 for x in specs.values() if x["base"] == base
                                                    and x["social"] == sp["social"] and x["duplex"] == sp["duplex"]) == 1)):
            return cle
    return None


def conventions_programme(conv, specs: dict[str, dict], programme: dict | None = None):
    """ETUDE-REPRISE-4 (étape 10) — conventions augmentées des types de module saisis (variantes de taille,
    Studio/T5 du catalogue, aidé, duplex) et du rez-de-chaussée réservé. Un programme T1–T4 ordinaire rend les
    conventions INCHANGÉES (mêmes clés, aucun RDC)."""
    from dataclasses import replace as _rep

    from .conventions import Module
    mods = dict(conv.modules)
    opt = conv.modules_optionnels or {}
    for cle, sp in specs.items():
        base = sp["base"]
        ref = mods.get(base) if base in mods else None
        cat = opt.get(base) or {}
        surf = sp["surface_m2"] or (ref.surface_m2 if ref else cat.get("surface_m2"))
        if surf is None:
            continue
        var_def = ref.varangue_m2 if ref else float(cat.get("varangue_m2", 0.0))
        var = sp["varangue_m2"] if sp["varangue_m2"] is not None else var_def
        mods[cle] = Module(type=cle, surface_m2=float(surf), pieces=int(sp["pieces"]),
                           varangue_m2=max(0.0, min(float(surf), float(var))), base=base,
                           social=bool(sp["social"]), duplex=bool(sp["duplex"]))
    rdc = (programme or {}).get("rdc") if programme else None
    rdc_activite = None
    if isinstance(rdc, dict) and rdc.get("usage") in ("commerce", "bureaux", "local_commun") and (rdc.get("surface_m2") or 0) > 0:
        rdc_activite = {"usage": rdc["usage"], "surface_m2": float(rdc["surface_m2"])}
    return _rep(conv, modules=mods, rdc_activite=rdc_activite)


def _programme_vers_demande(programme: dict) -> tuple[dict[str, int], list[str], dict[str, float]]:
    """{'lignes':[{'type':'T2','nombre':12,'surface_m2':50}]} → (demande, répartition, surfaces).
    La répartition reproduit la PROPORTION demandée (réduite par le PGCD) pour que le pavage du
    moteur suive le programme ; la demande sert à filtrer les candidats qui le CONTIENNENT.
    ETUDE-REPRISE-4 (étape 10) — les clés sont celles de `specs_programme` (type nu pour un programme T1–T4
    ordinaire, donc INCHANGÉ ; « T2 45 m² », « Studio », « T5 duplex »… pour un programme réel)."""
    demande: dict[str, int] = {}
    surfaces: dict[str, float] = {}
    specs = specs_programme(programme)
    for ligne in programme.get("lignes", []):
        t = _cle_ligne(ligne, specs)
        if t is None:
            continue
        n = int(ligne.get("nombre") or 0)
        if n > 0:
            demande[t] = demande.get(t, 0) + n
        s = ligne.get("surface_m2")
        if s:
            # ETUDE-STATIONNEMENT-FIX-9 (point 3) — on QUANTIFIE la surface saisie au millième UNE FOIS, à
            # l'entrée : cette même valeur sert ensuite à détecter la borne, calculer et afficher.
            surfaces[t] = quantifier_surface_m2(s)
    if not demande:
        return {}, [], surfaces
    # Le programme et les barèmes comptent des logements. La séquence de pose
    # et sa réduction pour le parking comparent des modules de plancher.
    modules_a_poser = {t: n * (2 if specs[t]["duplex"] else 1) for t, n in demande.items()}
    diviseur = gcd(*modules_a_poser.values())
    counts = {t: n // diviseur for t, n in modules_a_poser.items()}
    # ETUDE-V6-7 (item 1) — répartition ENTRELACÉE (proportionnelle) et non par blocs : quand le pavage
    # tronque la séquence (le programme ne tient pas en entier), les types restent dans LA PROPORTION
    # demandée — jamais « tous les T1 d'abord » (ce qui mettait des T1 à la place des T4).
    repartition = _entrelacer(counts)
    return demande, repartition, surfaces


def _entrelacer(counts: dict[str, int]) -> list[str]:
    """Séquence entrelacée reproduisant les proportions `counts` : à chaque pas on pose le type le plus en
    retard sur sa part cible (plus grand reste). Déterministe (départage par effectif puis ordre T1..T4)."""
    total = sum(counts.values())
    if total <= 0:
        return []
    ordre = {t: i for i, t in enumerate(TYPES_LOGEMENT)}
    for t in counts:   # ETUDE-REPRISE-4 (étape 10) — types du programme réel : après T1..T4, ordre de saisie
        ordre.setdefault(t, len(ordre))
    placed = {t: 0 for t in counts}
    seq: list[str] = []
    for k in range(total):
        best = max(counts, key=lambda t: (counts[t] * (k + 1) - placed[t] * total, counts[t], -ordre[t]))
        seq.append(best)
        placed[best] += 1
    return seq


# ------------------------------------------------------------------ ETUDE-REPRISE-2 (étape 3) : hauteurs
def phrase_potentiel(total_demande: int | None, total_tiennent: int | None, cap_max: int | None,
                     par_type_max: dict | None = None) -> str | None:
    """ETUDE-REPRISE-4 (étape 9) — LA phrase (source unique écran + PDF) qui dit au client quand le terrain porte
    PLUS que ce qui est retenu de son programme :
    * programme qui tient, maximum supérieur : « Votre programme tient (N). Ce terrain peut en porter davantage :
      jusqu'à K logements … » ;
    * programme qui ne tient pas en entier, maximum supérieur à ce qui tient : « M des N logements demandés
      tiennent tels que demandés ; le terrain en porte jusqu'à K avec une autre répartition (…) ».
    Rien sinon (pas de « plus » à annoncer)."""
    if not total_demande or cap_max is None:
        return None
    rep = ""
    if par_type_max:
        rep = " · ".join(f"{t} {n}" for t, n in sorted(par_type_max.items()) if n)
    if total_tiennent is None or total_tiennent >= total_demande:
        if cap_max > total_demande:
            return (f"Votre programme tient ({total_demande} logements). Ce terrain peut en porter davantage : "
                    f"jusqu'à {cap_max} logements" + (f" ({rep})" if rep else "") + " — voir « Capacité maximale ».")
        return None
    if cap_max > total_tiennent:
        return (f"{total_tiennent} des {total_demande} logements demandés tiennent tels que demandés ; le terrain en "
                f"porte jusqu'à {cap_max} avec une autre répartition" + (f" ({rep})" if rep else "")
                + " — voir « Capacité maximale ».")
    return None


def conventions_depuis_hypotheses(hyp: dict | None, insee: str | None = None):
    """Conventions du moteur surchargées par les hypothèses saisies (profondeur, plancher→habitable, surfaces,
    hauteur d'étage courant, type de toiture). Toiture inconnue → ValueError (→ 400)."""
    hyp = hyp or {}
    conv = charger_conventions(insee=insee)   # ETUDE-REPRISE-5 — coef du module lu comme le Bilan, pour la commune
    if not hyp:
        return conv
    etage = hyp.get("hauteur_etage_m")
    if hyp.get("profondeur_m") is not None:          # ETUDE-FORMES-2 — profondeur saisie : le moteur n'en essaie pas d'autre
        from dataclasses import replace as _rep
        conv = _rep(conv, profondeurs_essai=())
    return avec_surcharges(
        conv,
        profondeur_m=hyp.get("profondeur_m"),
        coef_plancher_habitable=hyp.get("coef_plancher_habitable"),
        surfaces=hyp.get("surfaces"),
        # ETUDE-REPRISE-4 (étape 9) — les varangues saisies sont enfin LUES par le moteur (avant : renvoyées
        # seulement) : la varangue sort du plancher clos.
        varangues=hyp.get("varangues"),
        hauteur_etage_m=float(etage) if isinstance(etage, (int, float)) and etage > 0 else None,
        toiture=hyp.get("toiture") or None,
    )


def _m(x: float) -> str:
    return f"{x:.2f}".replace(".", ",")


def hypotheses_hauteur_publiques(conv) -> dict:
    """Hypothèses de hauteur servies à l'écran et au PDF (même source) : valeurs + libellés."""
    if conv.toiture == "terrasse":
        lib = f"toiture-terrasse — acrotère à {_m(conv.acrotere_m)} m au-dessus du dernier plafond (égout = sommet)"
    else:
        lib = f"en pente — faîtage à {_m(conv.toiture_pente_m)} m au-dessus du dernier plafond (égout = haut des murs)"
    return {
        "hauteur_etage_m": round(conv.hauteur_etage_m, 2),
        "toiture": conv.toiture,
        "toiture_m": round(conv.toiture_m, 2),
        "toiture_libelle": lib,
        "hauteur_note": ("hypothèse modifiable (Estimé, jamais une règle du PLU) : les hauteurs à l'égout, au "
                         "faîtage et du prospect se mesurent sur niveaux × étage + toiture"),
    }


# ------------------------------------------------------------------ ETUDE-V6 (Lot E) : study_id + bilan
def _study_id(entree: dict) -> str:
    """Identifiant STABLE de l'étude : empreinte de la configuration (idus + type + programme +
    hypothèses). Même config → même study_id → l'écran et le PDF portent le même identifiant et, le
    PDF étant rendu de la MÊME donnée, les mêmes chiffres (verrou `nombres_hors_payload`)."""
    import hashlib
    import json
    cle = {k: entree.get(k) for k in ("idus", "type_projet", "objectif", "programme", "hypotheses",
                                      "stationnement", "niveaux_sous_sol", "terrain")}
    from .refonte import VERSION
    if VERSION:
        cle["recherche_conjointe"] = VERSION
    brut = json.dumps(cle, sort_keys=True, ensure_ascii=False, default=str)
    return "EF-" + hashlib.sha1(brut.encode("utf-8")).hexdigest()[:12]


def _bilan_collectif(terrain_pub: dict, variante: Optional[dict]) -> dict:
    """Bilan surfacique CLOS d'un collectif. Deux garanties distinctes, pas une somme fallacieuse des 4
    grandeurs (qui sont volontairement séparées) : (1) la DÉCOMPOSITION DU TERRAIN est close — contenance
    = zone constructible + hors-zone (A/N, reculs, PPR) ; (2) le PLAN tile l'assiette SANS CHEVAUCHEMENT
    (contrôles géométriques verts) → aucune double comptabilisation."""
    contenance = terrain_pub["contenance_totale_m2"]
    zone = terrain_pub["zone_implantation_m2"]
    hors = round(max(0.0, contenance - zone), 1)
    decomp = abs((zone + hors) - contenance) <= 0.02 * max(1.0, contenance)
    out = {"contenance_m2": contenance, "zone_constructible_m2": zone, "hors_zone_m2": hors,
           "decomposition_close": decomp}
    if variante:
        out["emprise_batie_m2"] = round(variante["emprise_sol_m2"] or 0.0, 1)
        out["stationnement_m2"] = round(variante["stationnement"]["surface_stationnement_m2"] or 0.0, 1)
        out["pleine_terre_m2"] = round(variante["pleine_terre_m2"] or 0.0, 1)
        # « sans chevauchement » = AUCUNE double comptabilisation : pas de recouvrement entre objets ET la
        # somme des surfaces mesurées = l'assiette. (Les autres contrôles géométriques — tidiness d'allée,
        # largeur, dimensions — relèvent de la qualité du plan, pas du bilan surfacique.)
        _cle_bilan = ("chevauchement", "somme des surfaces")
        _pertinents = [c for c in (variante.get("checks_geometriques") or [])
                       if any(k in (c.get("nom") or "") for k in _cle_bilan)]
        geo = bool(_pertinents) and all(c.get("ok") for c in _pertinents)
        out["plan_sans_chevauchement"] = geo
        out["clos"] = bool(decomp and geo)
    else:
        out["clos"] = bool(decomp)
    return out


# ------------------------------------------------------------------ ETUDE-V6 (Lot C) : stationnement
_TYPES_PROJET = {"foyers", "collectif_villas", "maisons", "collectif", "etudiante", "senior", "social", "lotissement"}

# Destinations ouvrant une catégorie L151-34 (donc un plafond national L151-35 « sous condition
# d'éligibilité ») : le NOM commercial ne prouve pas la catégorie juridique → toujours « À confirmer ».
_L15134 = moteur_mod._CAT_L15134


def _reserve_hebergement(type_projet):
    if type_projet not in ("senior", "etudiante"):
        return []
    return [
        f"Hypothèse à confirmer pour la catégorie {_L15134[type_projet]}. "
        "L151-35 plafonne à 0,5 place par logement indépendamment de la desserte. "
        "En EHPAD ou résidence universitaire, R151-46 compte un logement par groupe entier de trois "
        "places d’hébergement. Effectif non renseigné, plafond total non établi."
    ]


_RAYON_TCSP_M = 800


def _ratio_l15135(sous_rayon: bool, type_projet: str = "social") -> float:
    # ETUDE-STATIONNEMENT-FIX-3/4 — univ/âgées : 0,5 place/logt (règle d'usage, pas de desserte). Logement
    # AIDÉ : 1 /logt PAR DÉFAUT ; le 0,5 < 800 m dépend de la QUALITÉ de la desserte (non connue de LABUSE)
    # → conditionnel, affiché « possible si desserte établie », PAS appliqué d'office. L'affiché colle à
    # l'appliqué (`moteur._plafond_l151` : cap=0,5 univ/âgées, 1 aidé ; 0,5 aidé = `conditionnel`).
    if type_projet in ("senior", "etudiante"):
        return 0.5
    return 1.0


def _tcsp_sous_rayon(session, idus: list[str]) -> tuple[bool, Optional[int]]:
    """Condition géographique des plafonds L151-35/36 : distance au plus proche TCSP (< 800 m, loi 2025-1129).
    On réutilise `moteur._tcsp_dist_m` (STATIONS en site propre `tcsp_station` SEULEMENT — un simple arrêt de
    bus ne déclenche pas le plafond) → l'affichage et le calcul appliqué partagent la MÊME distance/seuil."""
    from .moteur import _tcsp_dist_m
    d = _tcsp_dist_m(session, idus)
    return (d is not None and d < _RAYON_TCSP_M), (int(d) if d is not None else None)


def _plu_millesime(session, insee: str, zone: str | None = None) -> Optional[str]:
    from ..plu.destinations import reglement_meta
    if zone and (reglement_meta(insee) or {}).get("documents_par_zone"):
        return (reglement_meta(insee, zone) or {}).get("millesime")
    from sqlalchemy import text
    try:
        m = session.execute(text("SELECT max(millesime) FROM plu_reglement_extrait WHERE insee = :i"),
                            {"i": insee}).scalar()
        return str(m) if m else None
    except Exception:  # noqa: BLE001
        return None


def _plu_gpu_url(session, insee: str) -> Optional[str]:
    """ETUDE-V6-7 (item 9) — URL du règlement sur le GÉOPORTAIL DE L'URBANISME, construite depuis l'idurba
    (identifiant du document d'urbanisme) du PLU calibré : page officielle de consultation du document. None
    si aucun idurba (donc aucun document en ligne) → « non disponible en lien direct » côté écran."""
    from sqlalchemy import text
    try:
        idurba = session.execute(text("SELECT idurba FROM plu_reglement_extrait "
                                      "WHERE insee = :i AND idurba IS NOT NULL LIMIT 1"),
                                 {"i": insee}).scalar()
    except Exception:  # noqa: BLE001
        idurba = None
    return f"https://www.geoportail-urbanisme.gouv.fr/document/{idurba}" if idurba else None


def _plu_source_url(session, insee: str, zone: str | None = None) -> Optional[str]:
    """ETUDE-V6-7 (item 9) — lien « Lire l'article » = le document sur le Géoportail de l'urbanisme (source
    officielle), remplace l'ancien lien de téléchargement geopf. La page figure dans le texte « p. N »."""
    from ..plu.destinations import reglement_meta
    if (reglement_meta(insee) or {}).get("documents_par_zone"):
        return _plu_doc_url(insee, zone)
    return _plu_gpu_url(session, insee)


def _regle_stationnement_courte(b, destination: str = "collectif") -> Optional[str]:
    """ETUDE-V6-3 (item 3) — la règle de stationnement en clair et courte. Par logement → « N place/logt » ;
    par typologie → « p pl. Tx–Ty » par tranche de pièces (Tn = n pièces principales).
    ETUDE-AUDIT-FIX-1 (relecture) — on décrit la ligne RÉELLEMENT APPLIQUÉE par le calcul : celle de la
    `destination` (social, individuel…) si le barème porte une ligne dédiée, sinon la ligne collectif. Une
    seule source : l'affichage = ce que `capacite.places_pour(..., destination=…)` retient."""
    if not b.validee:
        return None
    # ligne dédiée à la destination (ex. UA 2.7.3 « social » : 1 place/logement à plat), sinon collectif.
    # `has_destination` peut manquer sur un barème synthétique (tests) → repli collectif, sûr.
    _has = getattr(b, "has_destination", None)
    _dest = destination if (callable(_has) and _has(destination)) else "collectif"
    if _dest != "collectif":
        _base = [lg for lg in b.lignes if (lg.destination or "collectif") == _dest
                 and lg.role == "base" and lg.places is not None]
        if len(_base) == 1 and _base[0].pieces_min is None and _base[0].pieces_max is None:
            _p = _base[0].places
            return f"{f'{_p:g}'.replace('.', ',')} place{'s' if _p >= 2 else ''} / logement"
    def nb(x):
        return f"{x:g}".replace(".", ",")
    if b.mode == "par_logement" and b.flat_places is not None:
        # ETUDE-STATIONNEMENT-FIX-6 (point 2) — barème À SEUIL DE SURFACE (La Plaine Ub12.2 : 1 place < 30 m²,
        # 1,5 place ≥ 30 m²) : on affiche la RÈGLE À SEUIL, pas un « 1,5 place / logement » tronqué qui cachait
        # la moitié basse. Le résumé dit donc exactement ce que le moteur applique par logement selon sa surface.
        _seuil = getattr(b, "seuil_surface_m2", None)
        _sous = getattr(b, "places_sous_seuil", None)
        if _seuil is not None and _sous is not None:
            return (f"{nb(_sous)} place{'s' if _sous >= 2 else ''} / logement "
                    f"< {nb(_seuil)} m² · {nb(b.flat_places)} place"
                    f"{'s' if b.flat_places >= 2 else ''} / logement ≥ {nb(_seuil)} m²")
        # DOCS-COHERENCE-1 (F9/A6) — format client « 2 places / logement » (jamais « 2 place/logt »).
        return f"{nb(b.flat_places)} place{'s' if b.flat_places >= 2 else ''} / logement"
    # ETUDE-STATIONNEMENT-FIX-2 (LOT 4) — barème « par tranche de m² de SDP » : règle courte DÉCRITE (sinon
    # None → l'Étude le déclarait « non vérifié » tout en affichant sa citation validée — HT0538/Ud6).
    if b.mode == "par_m2_sdp" and b.m2_par_place:
        return f"1 place / {nb(b.m2_par_place)} m² de surface de plancher"
    # ETUDE-STATIONNEMENT-FIX-2 (reliquat #6) — forme COMPLÈTE : par type de logement ET par taille d'opération,
    # pour que le Dossier lise la MÊME règle que l'Étude (Le Tampon : « 0,5 pl. ≤T1 · 1 pl. T2 · 1,5 pl. T3+ ·
    # 1,5 pl./logt si opération > 5 logts », JAMAIS un « 1 place / logement » tronqué). Les lignes d'OPÉRATION
    # portent leur condition de seuil ; les lignes de base, leur tranche de pièces (Tn = n pièces principales).
    parts = []
    for lg in b.lignes:
        if (lg.destination or "collectif") != _dest:
            continue
        _pm = getattr(lg, "par_m2", None)   # ligne « 1 place / N m² de SDP » : places est None (FIX-5 : NE PLUS
        #                                     la formater comme un par-logement → crash AH0853/Trois-Bassins)
        if lg.role == "operation":
            seuil = f" si opération > {lg.logements_min - 1} logts" if lg.logements_min else " (opération)"
            _arr = " (arrondi à l'entier inférieur)" if getattr(lg, "arrondi", None) == "inferieur" else ""
            if _pm:
                parts.append(f"1 pl./{nb(_pm)} m²{seuil}{_arr}")
            elif lg.places is not None:
                parts.append(f"{nb(lg.places)} pl./logt{seuil}{_arr}")
            continue
        pmin, pmax = lg.pieces_min, lg.pieces_max
        if pmin and pmax and pmin != pmax:
            lab = f"T{pmin}–T{pmax}"
        elif pmin and pmax and pmin == pmax:
            lab = f"T{pmin}"
        elif pmin and not pmax:
            lab = f"T{pmin}+"
        elif pmax and not pmin:
            lab = f"≤T{pmax}"
        else:
            lab = "logt"
        if _pm:
            parts.append(f"1 pl./{nb(_pm)} m² ({lab})")
        elif lg.places is not None:
            parts.append(f"{nb(lg.places)} pl. {lab}")
    if not parts:
        return None
    # ETUDE-STATIONNEMENT (merge moteur-verite / chirurgical LOT J pt3a) — paliers SÉPARÉS PAR « ; » : c'est
    # ce séparateur qui signale au Dossier un barème MULTI-PALIERS (par type de logement ET taille d'opération),
    # qui RENVOIE alors à l'article au lieu d'afficher un nombre partiel. Le barème à SEUIL de surface (La Plaine)
    # reste séparé par « · » (sa branche dédiée) et garde donc son détail — les deux lectures ne se mélangent pas.
    rule = "; ".join(parts)
    # ETUDE-STATIONNEMENT-FIX-5 (point 2) — la règle SERVIE au Dossier doit être ENTIÈRE, comme l'Étude :
    # l'ARRONDI (inférieur) et la clause des PLACES HORS ESPACES PRIVATISÉS en font partie (Le Tampon Ud12.2).
    if getattr(b, "arrondi", None) == "inferieur":
        rule += " (arrondi à l'entier inférieur)"
    for c in (getattr(b, "conditions", ()) or ()):
        if "privatis" in c.lower():
            rule += " · " + c
            break
    return rule


def _stationnement_regimes(session, idus: list[str], type_projet: str, regles, insee: str) -> dict:
    """Les deux régimes de stationnement du mandat : la RÈGLE GÉNÉRALE du PLU (appliquée, sourcée) et,
    pour une destination L151-34, le PLAFOND NATIONAL L151-35 « sous condition d'éligibilité » (À confirmer).
    On ne préremplit jamais un ratio réduit comme s'il était la règle du PLU."""
    b = regles.stationnement
    # ETUDE-AUDIT-FIX-1 (relecture) — la règle AFFICHÉE doit être celle APPLIQUÉE : on résout la destination
    # du calcul (social, individuel…) comme `capacite` et on décrit SA ligne (une seule source).
    from .regles import DESTINATION_PAR_PROJET
    _dest_calc = DESTINATION_PAR_PROJET.get(type_projet, "collectif")
    general = {
        "mode": b.mode, "validee": b.validee,
        "ratio_par_logement": b.flat_places if b.mode == "par_logement" else None,
        "article": b.article, "page_pdf": b.page_pdf, "millesime": _plu_millesime(session, insee, getattr(regles, "zone", None)),
        # ETUDE-V6-4 (item 3) — lien doc officiel pour « Lire l'article » dans le bloc stationnement.
        "source_url": _plu_source_url(session, insee, getattr(regles, "zone", None)),
        "citation": b.citation, "applique": True,
        "etat": ("règle vérifiée" if b.validee else "document manquant — à confirmer"),
        # ETUDE-V6-3 (item 3) — la RÈGLE en clair, pour la DESTINATION réellement appliquée (ex. social :
        # « 1 place / logement » ; collectif : « 1 pl. T1–T2 ; 1,5 pl. T3–T4 »).
        "regle_courte": _regle_stationnement_courte(b, _dest_calc),
        # ETUDE-STATIONNEMENT-FIX-9 (point 3) — bornes de surface (seuils) pour l'affichage décimal près d'un seuil.
        "bornes_surface_m2": (b.bornes_surface_m2() if hasattr(b, "bornes_surface_m2") else []),
        # OUTIL-PLU-FIX-7 (point 2) — ÉCRAN SEULEMENT : le barème du PLU distingue d'AUTRES cas (logement
        # social/aidé, senior, étudiant, opération, seuils publics…) au-delà de la valeur « logement
        # ordinaire » affichée. On le SIGNALE (la fiche renvoie alors à l'article + page), sans changer le
        # calibrage : Saint-Louis UA 12.2 (1 social / 2 autres / 0,5 public), Saint-Pierre Ud6 (locatif social).
        "distingue_autres_cas": bool(
            len(getattr(b, "lignes", ()) or ()) > 1
            or (getattr(b, "conditions", ()) or ())
            or any(getattr(l, "role", None) == "operation"
                   or getattr(l, "destination", None) not in (None, "collectif", "individuel", "logement")
                   for l in (getattr(b, "lignes", ()) or ()))),
    }
    sous_rayon, dist = _tcsp_sous_rayon(session, idus)
    cat = _L15134.get(type_projet)
    plafond = None
    if cat:
        hebergement = _reserve_hebergement(type_projet)
        ratio = _ratio_l15135(sous_rayon, type_projet)
        # ETUDE-STATIONNEMENT-FIX-4 (LOT 2) — plafond CONDITIONNEL de 0,5 : pour un logement aidé à moins de
        # 800 m, le 0,5 n'est possible QUE si la qualité de la desserte est établie → affiché « possible »,
        # jamais imposé d'office (univ/âgées : 0,5 ferme, pas de condition).
        ratio_cond = 0.5 if (type_projet == "social" and sous_rayon) else None
        plafond = {
            "categorie": cat, "reference": "L151-35", "ratio_plafond": ratio,
            "ratio_conditionnel": ratio_cond,
            # clé historique (lue par l'écran) conservée ; le seuil est désormais 800 m (loi 2025-1129).
            "condition_tcsp_sous_500m": sous_rayon, "rayon_tcsp_m": _RAYON_TCSP_M, "distance_tcsp_m": dist,
            "eligibilite_categorie": "À confirmer", "statut": "À confirmer",
            "applicable_si_eligible": bool(hebergement) or sous_rayon,
            "reduction_sous_500m": bool(ratio_cond),
            "citation": (
                f"Code de l'urbanisme L151-35 : pour un(e) {cat}, il ne peut être exigé plus de {ratio:g} "
                f"aire de stationnement par logement"
                + (f" ; plafond de 0,5 place/logement POSSIBLE si la qualité de la desserte (transport collectif "
                   "en site propre bien desservi, < 800 m, loi 2025-1129) est ÉTABLIE — non imposé d'office"
                   if ratio_cond else "")
                + " — le PLU ne s'applique que s'il est plus favorable."),
            "note": hebergement[0] if hebergement else (
                "Plafond légal distinct du barème local. Éligibilité du logement aidé à confirmer. "
                "La réduction à 0,5 nécessite une distance inférieure à 800 m et une qualité de desserte établie."),

        }
    elif type_projet == "collectif" and sous_rayon:
        # L151-36 — autres logements : au plus 1 place/logt, SEULEMENT à moins de 800 m d'un TCSP.
        # Au-delà de 800 m, L151-36 N'EXISTE PAS → aucun plafond national (seule la règle PLU s'applique).
        plafond = {
            "categorie": "autres logements (hors L151-34)", "reference": "L151-36",
            "ratio_plafond": 1.0,
            "condition_tcsp_sous_500m": True, "rayon_tcsp_m": _RAYON_TCSP_M, "distance_tcsp_m": dist,
            "eligibilite_categorie": "catégorie de droit commun",
            "statut": "À confirmer",
            "applicable_si_eligible": True,   # L151-36 n'existe QU'À moins de 800 m (donc applicable ici)
            "reduction_sous_500m": True,
            "citation": (
                "Code de l'urbanisme L151-36 : à moins de 800 m d'un transport collectif en site propre "
                "bien desservi (loi 2025-1129), il ne peut être exigé plus de 1 aire de stationnement par logement pour les "
                "logements autres que ceux de L151-34 — le PLU ne s'applique que s'il est plus favorable."),
            "note": "S'applique aux logements de droit commun (hors aidé / senior / résidence universitaire).",
        }
    return {"general": general, "plafond_national": plafond}


def _besoin_saisi(bareme, conv, programme, type_projet):
    """Même barème que le dessin. Ne pas inventer la SDP des noyaux avant l'implantation."""
    from .regles import DESTINATION_PAR_PROJET
    if not programme or not bareme.validee or programme.get("mode") != "saisi":
        return None
    lignes = programme.get("lignes") or []
    if not isinstance(lignes, list) or not lignes or any(
        not isinstance(l, dict) or not isinstance(l.get("nombre"), int) or l["nombre"] < 1
        or not isinstance(l.get("surface_m2"), (int, float)) or not 0 < l["surface_m2"] < 10000
        or l.get("social") or str(l.get("type", "")).upper() not in _BASES_PROGRAMME for l in lignes
    ) or sum(l["nombre"] for l in lignes) > 5000 or programme.get("rdc"):
        return None
    dest = DESTINATION_PAR_PROJET.get(type_projet)
    if not dest or bareme.m2_par_place or (bareme.visiteurs and bareme.visiteurs.par_m2_sdp):
        return None
    if any((l.par_m2 or l.m2_tranche) and l.destination in (dest, "collectif") for l in bareme.lignes):
        return None
    specs = specs_programme(programme)
    modules = conventions_programme(conv, specs, programme).modules
    demande, _, _ = _programme_vers_demande(programme)
    if sum(demande.values()) != sum(l["nombre"] for l in lignes) or not demande.keys() <= modules.keys():
        return None
    ex = bareme.exiger([modules[k] for k, n in demande.items() for _ in range(n)], destination=dest)
    if not ex or (not ex.couvert and not ex.details.get("reserve")):
        return None
    return {"places": ex.places if ex.couvert else None, "residents": None if ex.details.get("arrondi_incertain") else ex.places_residents,
            "visiteurs": None if ex.details.get("arrondi_incertain") else ex.places_visiteurs,
            "publiques": None if ex.details.get("publiques_incertaines") else ex.places_publiques, "conditions": list(ex.conditions) + _reserve_hebergement(type_projet),
            "arrondi": bareme.arrondi if bareme.page_arrondi else None, "page_arrondi": bareme.page_arrondi}


def stationnement_payload(session, idus: list[str], type_projet: str, programme: dict | None = None) -> dict:
    """ETUDE-V6 (Lot C, étape 2) — la règle de stationnement applicable, SANS lancer le moteur : règle
    générale du PLU (commune/zone/destination : unité, article, millésime, état) + plafond L151-35
    « sous condition d'éligibilité » pour les destinations L151-34. Rapide (pas de recherche)."""
    idus = [str(i).strip() for i in (idus or []) if str(i).strip()]
    if not idus:
        raise ValueError("au moins une parcelle est requise")
    if type_projet not in _TYPES_PROJET:
        raise ValueError(f"type de projet inconnu : {type_projet}")
    conv = charger_conventions()
    terrain, regles, _zone = moteur_mod._charger(session, idus, None, conv, avec_pente=False)
    besoin = None
    if programme:
        regles_s = moteur_mod.attacher_plafond_national(session, idus, type_projet, regles)
        besoin = _besoin_saisi(regles_s.stationnement, conv, programme, type_projet)
    mx = regles.mixite
    return {"besoin": besoin, "commune": terrain.commune, "insee": terrain.insee, "zone": regles.zone,
            "type_projet": type_projet,
            "regimes": _stationnement_regimes(session, idus, type_projet, regles, terrain.insee),
            # ETUDE-V6-4 (item 5) — mixité sociale servie dès l'étape 2 (comme dans le résultat et le PDF).
            # (item 3) — lien doc officiel + millésime pour « Lire l'article » dès cette étape.
            "mixite": ({"quota_pct": mx.quota_pct, "seuil_m2": mx.seuil_m2, "article": mx.article,
                        "page_pdf": mx.page_pdf, "citation": mx.citation,
                        "source_url": _plu_source_url(session, terrain.insee, regles.zone),
                        "millesime": _plu_millesime(session, terrain.insee, regles.zone)} if mx.validee else None)}


# ------------------------------------------------------------------ ETUDE-V6-2 (Lot 4) : jauge d'enveloppe
_M2_PAR_PLACE_AERIEN = 18.0   # place + quote-part d'allée/accès (observé sur les plans aériens, Estimé)


def bande_batie_m2(l_zone: float, w_zone: float, zone_m2: float, conv) -> float:
    """ETUDE-REPRISE-5 — surface BÂTIE de la jauge : deux barres (2 × profondeur) si la largeur porte deux barres et
    leur écart, sinon une barre (profondeur), sinon la largeur ; l'écart entre barres (cour) n'est JAMAIS compté comme
    bâti (avant : min(largeur, 2 × profondeur + écart), cour comprise). Jamais plus que la zone."""
    D, g = conv.profondeur_m, conv.retrait_inter_barre_m
    w = 2 * D if w_zone >= 2 * D + g else (D if w_zone >= D else w_zone)
    return round(min(zone_m2, l_zone * w), 1)


def jauge_payload(session, idus: list[str], type_projet: str, hypotheses: dict | None = None) -> dict:
    """ETUDE-V6-2 (Lot 4, étape 3) — ENVELOPPE ESTIMÉE avant le calcul, SANS lancer le moteur (rapide :
    même chargement que la règle de stationnement, sans LiDAR ni recherche). Fournit au client de quoi
    calculer en direct : enveloppe ≈ (zone d'implantation − sol du stationnement) × niveaux (hauteur PLU)
    × coef plancher. « estimable=false » si une donnée manque (zone ou hauteur) → jauge grise côté écran."""
    idus = [str(i).strip() for i in (idus or []) if str(i).strip()]
    if not idus:
        raise ValueError("au moins une parcelle est requise")
    if type_projet not in _TYPES_PROJET:
        raise ValueError(f"type de projet inconnu : {type_projet}")
    # ETUDE-REPRISE-2 (étape 3) — la jauge suit les hypothèses de hauteur saisies à l'étape 3.
    conv = conventions_depuis_hypotheses(hypotheses, insee=(str(idus[0])[:5] if idus else None))
    try:
        terrain, regles, _zone = moteur_mod._charger(session, idus, None, conv, avec_pente=False)
    except ValueError:
        raise
    except Exception:  # noqa: BLE001 — assiette indisponible → jauge non estimable, jamais une erreur dure
        logging.getLogger("labuse").exception("étude v6 : jauge indisponible")
        return {"estimable": False, "manquant": ["assiette"], "etiquette": "estimé",
                "note": "Assiette indisponible — enveloppe non estimable."}
    manquant: list[str] = []
    zone_m2 = round(terrain.aire_zone_m2 or 0.0, 1)
    if zone_m2 < 1.0:
        manquant.append("zone d'implantation (reculs / PPR)")
    # ETUDE-V6-7 (item 6) — la jauge compte la VRAIE FORME : une BANDE de bâtiment (profondeur hypothèse,
    # des deux côtés d'une circulation) DANS la zone, pas toute la zone (une barre ne remplit pas une zone
    # profonde). Et la capacité des places au −1 (packing géométrique réel) pour borner le sous-sol.
    bande_m2 = per_niveau_ss = None
    if zone_m2 >= 1.0 and not terrain.zone_implantation.is_empty:
        from .geometrie import Frame, scene_depuis, _footprint_sous_sol, _capacite_niveau
        try:
            frame = Frame.depuis(terrain.zone_implantation)
            scene = scene_depuis(terrain, frame)
            # ETUDE-REPRISE-5 — la VRAIE bande posable dans la zone (même fonction que le moteur, `_meilleure_bande`),
            # pas le rectangle englobant ; deux barres seulement si la largeur porte deux barres et leur écart ; la
            # coursive (non habitable) est déduite : la jauge compte l'emprise des LOGEMENTS.
            from .geometrie import _meilleure_bande
            _zl = scene.zone_local
            _x0, _y0, _x1, _y1 = _zl.bounds
            _D, _g = conv.profondeur_m, conv.retrait_inter_barre_m
            _b1 = _meilleure_bande(_zl, _y0, _y1, _D, _x0, _x1, plaquer_bas=True)
            bande_m2 = 0.0
            if _b1 is not None:
                _bati = (_b1[1] - _b1[0]) * _D
                if (_y1 - _b1[3]) >= _g + _D:
                    _b2 = _meilleure_bande(_zl, _b1[3] + _g, _y1, _D, _x0, _x1, plaquer_bas=True)
                    if _b2 is not None:
                        _bati += (_b2[1] - _b2[0]) * _D
                plafond_bande = bande_batie_m2(_x1 - _x0, _y1 - _y0, zone_m2, conv)
                bande_m2 = round(min(plafond_bande, _bati) * (_D - conv.largeur_coursive_m) / _D, 1)
            per_niveau_ss = _capacite_niveau(_footprint_sous_sol(scene), conv)
        except Exception:  # noqa: BLE001 — un incident du dessin laisse la jauge indisponible
            logging.getLogger("labuse").exception("étude : dimensions de la jauge indisponibles")
    if bande_m2 is None:
        manquant.append("bande de bâtiment mesurée")
    elif bande_m2 == 0:
        manquant.append("aucune bande posable aux positions testées")
    he = regles.hauteur_plafond
    niveaux = (ctrl_mod.niveaux_sous_plafond(conv, regles) or 0) if (he.validee and he.valeur) else 0
    if niveaux < 1:
        manquant.append("hauteur réglementaire")
    # places imposées par type (barème de la zone) — pour estimer le sol du stationnement aérien
    # ETUDE-REPRISE-5 (décision du 01/12) — places par logement par la MÊME chaîne que le calcul : barème + plafond
    # national (`moteur.attacher_plafond_national`), puis `exiger` avec la destination du projet (visiteurs et
    # arrondis compris), sur 100 logements du type (ratio moyen).
    from types import SimpleNamespace as _NS

    from .regles import DESTINATION_PAR_PROJET
    regles_s = moteur_mod.attacher_plafond_national(session, idus, type_projet, regles)
    b = regles_s.stationnement
    _dest = DESTINATION_PAR_PROJET.get(type_projet, "collectif")
    places_par_type = {}
    for t, m in conv.modules.items():
        ex = b.exiger([_NS(pieces=m.pieces, surface_m2=m.surface_m2)] * 100, destination=_dest) if b.validee else None
        if ex is not None and ex.couvert and ex.places is not None:
            places_par_type[t] = float(ex.places) / 100.0
    return {
        "estimable": bool(bande_m2 and niveaux >= 1),
        "commune": terrain.commune, "zone": regles.zone,
        "zone_implantation_m2": zone_m2,
        "niveaux": niveaux, "niveaux_label": f"R+{max(0, niveaux - 1)}",
        "coef_plancher": conv.coef_plancher_habitable,
        # ETUDE-REPRISE-4 (étape 9) — varangues par type : la varangue (ouverte) n'est pas divisée par le coef ;
        # emprise d'un logement = (surface − varangue) ÷ coef + varangue, MÊME règle que le moteur.
        "varangues": {t: m.varangue_m2 for t, m in conv.modules.items()},
        "m2_par_place_aerien": _M2_PAR_PLACE_AERIEN,
        # ETUDE-V6-7 (item 6) — bande de bâtiment (vraie forme) + capacité des places au −1 (borne sous-sol).
        "bande_batiment_m2": bande_m2,
        "sous_sol_places_par_niveau": per_niveau_ss,
        "places_par_type": places_par_type,
        "hauteur_egout_m": (he.valeur if he.validee else None),
        "ces_pct": (regles.emprise_ces.valeur if regles.emprise_ces.validee else None),
        # ETUDE-V6-7 (item 3) — disponibilité du sous-sol (option grisée + raison si indisponible).
        "sous_sol_dispo": _sous_sol_dispo(session, idus, terrain.insee, regles.zone),
        "manquant": manquant, "etiquette": "estimé",
        "note": ("Estimation rapide avant calcul : (zone d'implantation − sol du stationnement aérien) "
                 "× niveaux (hauteur PLU) × coef plancher. Le calcul complet affine ce chiffre."),
    }


def _sous_sol_dispo(session, idus: list[str], insee: str, zone: Optional[str]) -> dict:
    """ETUDE-V6-7 (item 3) — le sous-sol est-il possible ? Indisponible si le terrain touche un PPR en zone
    rouge (interdiction — aléa inondation/mouvement : sous-sol à proscrire) OU si le règlement de la zone
    mentionne « sous-sol » (restriction à lire) ; sinon disponible « à confirmer : géotechnique, nappe »."""
    from sqlalchemy import text
    try:
        ppr = session.execute(text(
            "SELECT count(*) FROM spatial_layers s JOIN parcels p ON ST_Intersects(s.geom_2975, p.geom_2975) "
            "WHERE p.idu = ANY(:i) AND s.kind = 'ppr' AND lower(coalesce(s.subtype,'')) IN ('interdiction','i')"
        ), {"i": idus}).scalar() or 0
    except Exception:  # noqa: BLE001
        ppr = 0
    if ppr:
        return {"disponible": False,
                "raison": "Le terrain touche un PPR en zone rouge (interdiction) : un sous-sol est à proscrire "
                          "(aléa inondation / mouvement de terrain) — à confirmer au règlement du PPR."}
    try:
        n = session.execute(text(
            "SELECT count(*) FROM plu_reglement_extrait WHERE insee = :i AND (zone = :z OR zone IS NULL) "
            "AND texte_verbatim ILIKE '%sous-sol%'"), {"i": insee, "z": zone}).scalar() or 0
    except Exception:  # noqa: BLE001
        n = 0
    if n:
        return {"disponible": False,
                "raison": f"Le règlement de la zone {zone} mentionne le sous-sol (restriction possible) — "
                          "à vérifier au PLU avant d'enterrer le stationnement."}
    return {"disponible": True,
            "raison": "À confirmer : étude géotechnique et niveau de la nappe (sous-sol a priori possible)."}


# ------------------------------------------------------------------ ETUDE-V6 (Lot D) : lotissement
def _lotissement_payload(session, idus: list[str], entree: dict) -> dict:
    """Plan de division servi pour le type « Lotissement ». Les T1–T4 saisis = hypothèses de
    constructions futures (affichées), JAMAIS le nombre de lots. ValueError → 400 (comme l'Étude)."""
    from .lotissement import etudier_lotissement

    programme = entree.get("programme")
    demande = {}
    if isinstance(programme, dict) and programme.get("mode") == "saisi":
        demande, _rep, _surf = _programme_vers_demande(programme)
    # ETUDE-V6-6 (item 3) — hypothèses du LOTISSEMENT : taille de lot visée + largeur de voirie (jamais les
    # surfaces T1–T4). Lues de `entree.hypotheses` ; entrent dans le study_id (→ même PDF).
    hyp = entree.get("hypotheses") or {}
    from .lotissement import LOT_CIBLE_M2, VOIRIE_LARGEUR_M
    lot_cible = hyp.get("lot_cible_m2")
    voirie_l = hyp.get("voirie_largeur_m")
    lot = etudier_lotissement(
        session, idus, perimetre_geojson=hyp.get("perimetre_geojson"),
        lot_cible_m2=float(lot_cible) if isinstance(lot_cible, (int, float)) and lot_cible > 0 else LOT_CIBLE_M2,
        voirie_largeur_m=float(voirie_l) if isinstance(voirie_l, (int, float)) and voirie_l > 0 else VOIRIE_LARGEUR_M)
    # ETUDE-V6-6 (item 2) — 0 lot n'est jamais muet : la raison remonte comme message de l'étude.
    nb = lot["tableau_lots"]["nombre"]
    return {
        "moteur": {"livrable": "ETUDE-V6-LOTISSEMENT", "version_conventions": "lotissement-1",
                   "etiquette": "Estimé", "crs_dessin": "EPSG:2975", "crs_carte": "EPSG:4326"},
        "entrees": {"idus": idus, "commune": lot["commune"], "insee": lot["insee"], "zone": lot["zone"],
                    "type_projet": "lotissement", "objectif": "division", "programme_mode": "saisi" if demande else "propose",
                    "stationnement": "aerien", "terrain": "libere"},
        "type_projet": "lotissement",
        "study_id": _study_id(entree),
        "lotissement": lot,
        "logements_hypothese": ({"demande": demande} if demande else None),
        "statut_global": "à compléter" if nb > 0 else "aucun lot",
        "verdict": lot["verdict"],
        "message": lot.get("raison"),
    }


# ------------------------------------------------------------------ FAISA-REGLES-1 (E-055, D-004)
def _refus_constructibilite(session, idus: list[str]):
    """ETUDE-STATIONNEMENT-FIX-1 — verdict partagé `potentiel_batir` : si AUCUNE parcelle de l'assiette n'est
    constructible, renvoie (zone_lib, motif) pour un REFUS immédiat de l'Étude ; sinon None (on étudie).
    Lit le même verdict que les autres documents — jamais un re-calcul divergent."""
    from labuse.faisabilite.potentiel_batir import potentiel_batir_batch
    fermer = False
    if session is None:
        from labuse.db import session_scope
        _cm = session_scope(); session = _cm.__enter__(); fermer = True
    try:
        verdicts = potentiel_batir_batch(session, idus)
    finally:
        if fermer:
            _cm.__exit__(None, None, None)
    construct = [(i, v) for i, v in verdicts.items() if v.get("constructible")]
    if construct:
        # ETUDE-STATIONNEMENT-FIX-1 — « habitat secondaire » : si le logement n'est permis dans la zone que
        # comme LOGEMENT DE FONCTION (employés, gardiennage, personnel…), ce n'est PAS un programme
        # d'habitation chiffrable → l'Étude refuse avec ce motif (au lieu de dessiner un immeuble de logements).
        # FIX-2 (LOT 2) — ne refuser QUE si TOUTES les parcelles constructibles sont en logement de fonction :
        # une seule parcelle « fonction » ne doit pas condamner un projet multi-parcelles dont d'autres
        # parcelles portent un vrai programme d'habitation.
        non_fonction = [(idu, v) for idu, v in construct
                        if not (v.get("zone_lib") and _logement_fonction_seulement(idu[:5], v.get("zone_lib")))]
        if non_fonction:
            return None   # au moins une parcelle porte un vrai programme d'habitation → on étudie
        zone = construct[0][1].get("zone_lib")
        return (zone, "Logement de fonction uniquement (employés / gardiennage) — pas un programme "
                      "d'habitation chiffrable dans cette zone")
    # toutes fermées : motif de celle qui porte le plus de contexte (zone connue), sinon la première
    principal = max(verdicts.values(), key=lambda v: (v.get("zone_lib") is not None, v.get("sdp_restante_m2") or 0))
    return (principal.get("zone_lib"), principal.get("motif") or "Parcelle non constructible")


_FONCTION_MARQ = ("de fonction", "gardien", "surveillance", "personnel", "employé", "usagers des équipement",
                  "fonctionnement", "nécessaires à la direction", "indispensable au fonctionnement")
# FIX-2 (LOT 2) — marques d'une VRAIE ouverture de l'habitation ordinaire (≠ logement de fonction). Si l'une
# figure, la zone n'est PAS « fonction seulement » : Saint-Louis UZ (« maximum 1 logement individuel » dans les
# espaces d'habitat) et Saint-Paul U1a (quota de logements locatifs sociaux) ouvrent un programme d'habitation.
_HABITAT_OUVERT = ("logement individuel", "logements individuels", "logement collectif", "logements collectifs",
                   "locatifs sociaux", "logements aidés", "logement aidé", "accession", "mixité sociale",
                   "llts", "lls", "pls", "habitat dominant", "dominantes en habitat")


def _zone_doc(insee: str, zone: str, _prof: int = 0):
    """Résout la définition d'une zone en SUIVANT les renvois (une sous-zone ex. Uac/1AUe hérite du barème ET
    des restrictions de sa zone parente ex. Ua/Ue). Renvoie (zv, zone_effective) ou (None, None)."""
    from labuse.plu import destinations as D
    doc = D._doc(insee) or {}
    zones = doc.get("zones") or {}
    zv = zones.get(zone)
    if not isinstance(zv, dict):
        norm = {str(k).lower(): k for k in zones}
        hit = norm.get(str(zone).lower())
        zv = zones.get(hit) if hit else None
        zone = hit or zone
    if not isinstance(zv, dict):
        return None, None
    # renvoi vers une zone parente : hériter si la zone elle-même n'exprime pas le logement.
    ren = zv.get("renvoi") or zv.get("parent") or zv.get("ref_zone")
    if ren and _prof < 4 and not (zv.get("sous_destinations") or {}).get("logement"):
        parent, pz = _zone_doc(insee, ren, _prof + 1)
        if isinstance(parent, dict):
            return parent, pz
    return zv, zone


def _logement_fonction_seulement(insee: str, zone: str) -> bool:
    """Le logement n'est admis dans la zone QUE comme logement de fonction (pas un programme d'habitation) :
    sous-destination `logement` sous condition, condition citant fonction/gardiennage/surveillance/direction,
    ET aucune ouverture de l'habitation ordinaire. Suit les renvois vers la zone parente (Uac→Ua, 1AUe→Ue)."""
    zv, _z = _zone_doc(insee, zone)
    if not isinstance(zv, dict):
        return False
    lg = (zv.get("sous_destinations") or {}).get("logement")
    if not isinstance(lg, dict) or lg.get("statut") != "sous_condition":
        return False
    txt = f"{lg.get('condition') or ''} {lg.get('citation') or ''}".lower()
    if any(m in txt for m in _HABITAT_OUVERT):
        return False   # la zone ouvre un VRAI programme d'habitation (social, individuel, habitat dominant)
    return any(m in txt for m in _FONCTION_MARQ)


def _habitat_sous_schema(insee: str, zone: str) -> Optional[dict]:
    """ETUDE-STATIONNEMENT-FIX-3 (reliquat) — l'habitat est admis SOUS CONDITION d'un schéma d'affectation en
    ANNEXE non lu (ex. Saint-Louis UZ : selon le schéma, l'espace est « activités tertiaires » — logement de
    gardiennage seulement — ou « affectations dominantes en habitat ») : on ne peut pas statuer sur l'admission
    de la zone entière → « à vérifier ». Renvoie {article, page_pdf, citation} ou None. Suit les renvois."""
    zv, _z = _zone_doc(insee, zone)
    if not isinstance(zv, dict):
        return None
    lg = (zv.get("sous_destinations") or {}).get("logement")
    if not isinstance(lg, dict) or lg.get("statut") != "sous_condition":
        return None
    txt = f"{lg.get('condition') or ''} {lg.get('citation') or ''}".lower()
    if any(m in txt for m in ("schéma", "schema", "annexe")):
        return {"article": lg.get("article"), "page_pdf": lg.get("page_pdf"), "citation": lg.get("citation")}
    return None


def _payload_hors_perimetre(session, idus: list[str], entree: dict, exc) -> dict:
    """Payload de REFUS quand la zone ne permet pas de chiffrer un programme : RNU (aucune zone PLU
    opposable, E-055) ou zone A/N non constructible (D-004). Aucun logement chiffré ; le motif est DIT.
    Même forme de haut niveau que le payload normal (clés présentes, listes vides) pour que l'écran rende
    proprement (bloc « verdict + message », aucune variante). Le moteur n'a rien inventé."""
    from sqlalchemy import text
    row = session.execute(text(
        "SELECT commune, left(idu, 5) AS insee FROM parcels WHERE idu = ANY(:i) LIMIT 1"),
        {"i": list(idus)}).mappings().first()
    commune = row["commune"] if row else None
    insee = (row["insee"] if row else (idus[0][:5] if idus else None))
    zone_dom = getattr(exc, "zone_dominante", None)
    secteurs = None
    if insee == "97411" and (zone_dom or "").casefold() == "uavap" and exc.code == "regles_non_validees":
        from .uavap import lecture, secteur_declare, enveloppe
        secteur = secteur_declare(entree.get("hypotheses"))
        secteurs = enveloppe(secteur, getattr(exc, "terrain", None)) if secteur else lecture()
    verdict = "Étude hors périmètre"
    statut = "hors périmètre"
    if getattr(exc, "code", None) == "regles_non_validees":
        # ETUDE-REPRISE-1 — la zone a un règlement, mais ses règles d'enveloppe ne sont pas validées dans LABUSE.
        verdict = "Capacité non chiffrée — règles à valider"
        statut = "règles à valider"
    return {
        "moteur": {"livrable": "IMPLANTATION-2", "crs_dessin": "EPSG:2975", "crs_carte": "EPSG:4326"},
        "entrees": {"idus": idus, "commune": commune, "insee": insee, "zone": zone_dom,
                    "type_projet": entree.get("type_projet") or "collectif",
                    "objectif": entree.get("objectif") or "equilibre"},
        "regles": {"zone": zone_dom, "insee": insee, "commune": commune, "lignes": []},
        # FIX-FINAL-1 (régression NU-E-055 / NU-D-001) — le refus hors périmètre porte un `terrain`
        # DICT (jamais None) : un None était un piège — les enrichissements aval (_attach_contraintes_
        # signalees, _attach_zone_gabarit) et le PDF font `terrain[...]`/`payload["terrain"]` et levaient
        # un TypeError ressorti en 500 dès qu'une parcelle RNU/zone rouge portait un aléa. Le refus n'est
        # PAS une étude : aucune capacité, listes vides ; le `terrain` n'expose que les faits connus et
        # reste clairement « hors périmètre ». Les consommateurs sont par ailleurs durcis (défense en
        # profondeur). L'absence d'étude se LIT sur `scenarios`/`variantes`/`capacite_maximale` (vides),
        # jamais sur `terrain`.
        "terrain": {
            "commune": commune, "insee": insee, "zone": zone_dom,
            "parcelles": [], "contraintes": [], "hors_perimetre": True,
        },
        "study_id": _study_id(entree),
        "statut_global": statut,
        "verdict": verdict,
        **({"secteurs_avap": secteurs} if secteurs else {}),
        "message": (f"{secteurs['secteur']} · secteur déclaré par l'utilisateur, à vérifier sur le plan de l'AVAP. "
                    "Capacité non chiffrée tant que la hauteur depuis la voie au point défavorable "
                    "et les prescriptions patrimoniales ne sont pas vérifiées."
                    if secteurs and secteurs.get("secteur") else
                    "Capacité non chiffrée en Uavap. Le secteur patrimonial du terrain reste à identifier "
                    "sur le plan annexé avant de choisir les règles." if secteurs else str(exc)),
        "hors_perimetre": True,
        "motif_hors_perimetre": getattr(exc, "code", None),   # 'rnu' | 'zone_non_constructible'
        "scenarios": [],
        "variantes": [],
        "depassement": None,
        "capacite_maximale": None,
        "facteurs_limitants": [],
        "facteur_limitant": None,
        "facteur_limitant_detail": None,
        "confrontation": None,
        "stationnement_regimes": None,
        "capacite_reduite": None,
        "regles_non_verifiees": [],
        "programme_saisi": None,
        "bilan_surfacique": None,
    }


def _etat_recherche(*, garde_fou: bool, complete: bool, a_un_resultat: bool) -> str:
    """ÉTAT de la recherche d'implantation, servi À L'IDENTIQUE à l'écran et au PDF. Décision SOURCE
    UNIQUE (testable) — l'ordre des branches compte :
      · « partielle » dès que la recherche a été INTERROMPUE (filet temps du 1ᵉʳ passage, OU 2ᵉ passage
        de récupération SAUTÉ faute de temps sous l'enveloppe) : le résultat servi est un PLANCHER,
        machine-dépendant — une machine plus rapide (ou le 2ᵉ passage non sauté) peut faire mieux. On
        ne dit JAMAIS « complete » NI « non_aboutie » (= impossible établie) quand la recherche a été
        coupée, même si rien n'a encore été trouvé (ETUDE-PLAFOND-1).
      · « non_aboutie » UNIQUEMENT si la recherche s'est déroulée JUSQU'AU BOUT (grille complète, aucune
        coupe) sans aucune implantation faisable → « impossible sur cette assiette » honnête.
      · « complete » sinon (recherche entière + au moins un résultat)."""
    if garde_fou or not complete:
        return "partielle"
    if not a_un_resultat:
        return "non_aboutie"
    return "complete"


def libelle_recherche(*, etat: str, candidats_examines: int, candidats_prevus: int,
                      logements_dessines: int | None) -> Optional[str]:
    """ETUDE-AUDIT-FIX-1 LOT 2 (défaut 2) — SOURCE UNIQUE du libellé d'état de recherche, lu À L'IDENTIQUE
    par l'écran et le PDF. Une recherche interrompue dit « recherche partielle · n sur N candidats » (N =
    150 par défaut) et NE PARLE JAMAIS de maximum : le chiffre servi est le MEILLEUR trouvé à ce stade, pas
    un plafond. None si complète (rien à signaler)."""
    if etat == "complete":
        return None
    if etat == "non_aboutie":
        # le libellé « Recherche non aboutie » est déjà posé par l'écran et le PDF : la note ne porte QUE le
        # détail (sinon doublon « Recherche non aboutie — Recherche non aboutie — … »).
        return "aucune implantation réglementaire n'a été trouvée sur cette assiette (recherche menée jusqu'au bout)."
    n, tot = int(candidats_examines or 0), int(candidats_prevus or 0)
    base = f"Recherche partielle · {n} sur {tot} candidats examinés"
    if logements_dessines:
        return (base + f" — meilleure implantation trouvée à ce stade : {logements_dessines} logements "
                "(le calcul s'est arrêté avant d'examiner tous les candidats).")
    return base + " — aucune implantation trouvée à ce stade."


def programme_depuis_repartition(programme: dict) -> tuple[dict, dict]:
    """ETUDE-PRO-1 (phase 2a) — saisie EN POURCENTAGES : `{"mode": "repartition", "parts": {"T2": 40, …} (somme 100),
    "total": N | None, "lignes": [{type, surface_m2, varangue_m2}…] (surfaces facultatives), "rdc": …}`.
    * `total` = N > 0 → programme SAISI en nombres entiers (plus fort reste, somme exacte = N) ;
    * `total` absent ou None → recherche du MAXIMUM qui respecte la répartition.
    Renvoie (programme converti, écho {parts, total, nombres}) ; ValueError sur une saisie invalide."""
    lu = ProgrammeMaximum.lire({"parts": programme.get("parts") or {}, "fixes": programme.get("fixes") or {}})
    total = programme.get("total")
    if total is not None and (type(total) is not int or not 1 <= total <= 500):
        raise ValueError("Nombre total de logements : un entier entre 1 et 500, ou vide pour le maximum.")
    if total is not None and total < sum(lu.fixes.values()):
        raise ValueError("Le nombre total est inférieur aux quantités imposées.")
    surfaces = {}
    for ligne in programme.get("lignes") or []:
        base = _BASES_PROGRAMME.get(str(ligne.get("type", "")).strip().upper())
        if base:
            surfaces[base] = {k: ligne[k] for k in ("surface_m2", "varangue_m2") if ligne.get(k) is not None}
    extra = {k: programme[k] for k in ("rdc",) if programme.get(k) is not None}
    if total is None:
        converti = {"mode": "maximum", "parts": lu.parts, "fixes": lu.fixes,
                    "lignes": [{"type": t, "nombre": 0, **surfaces.get(t, {})} for t in {**lu.fixes, **lu.parts}],
                    **extra}
        return converti, {"parts": lu.parts, "fixes": lu.fixes, "total": None, "nombres": None}
    nombres = lu.cible(total) if lu.fixes else repartir_total(lu.parts, total)
    converti = {"mode": "saisi", **extra,
                "lignes": [{"type": t, "nombre": n, **surfaces.get(t, {})} for t, n in nombres.items() if n > 0]}
    return converti, {"parts": lu.parts, "fixes": lu.fixes, "total": total, "nombres": nombres}


def valider_entree_etude(entree: dict) -> None:
    """ETUDE-AUDIT-FIX-1 LOT 2 — validations BON MARCHÉ (sans base) de l'entrée d'une étude, pour un refus
    IMMÉDIAT (400) au lancement async comme à la route sync : nombre de parcelles, objectif, type. Mêmes
    règles et mêmes messages que le début d'`etudier_payload`. Lève ValueError sur entrée refusée."""
    from .uavap import secteur_declare
    secteur_declare(entree.get("hypotheses"))
    from .enveloppe import parametres
    parametres(entree.get("hypotheses"))
    idus = [str(i).strip() for i in (entree.get("idus") or []) if str(i).strip()]
    if not idus:
        raise ValueError("au moins une parcelle est requise")
    if len(idus) > 8:
        raise ValueError("8 parcelles maximum (comme l'Assemblage)")
    if len(set(idus)) != len(idus):
        raise ValueError("Une même parcelle figure plusieurs fois dans l’assiette. Gardez une seule occurrence.")
    objectif = entree.get("objectif") or "equilibre"
    if objectif not in OBJECTIFS:
        raise ValueError(f"objectif inconnu : {objectif}")
    type_projet = entree.get("type_projet") or "collectif"
    if type_projet not in _TYPES_PROJET:
        raise ValueError(f"type de projet inconnu : {type_projet}")
    programme = entree.get("programme") or {}
    if "commande" in programme and type(programme["commande"]) is not bool:
        raise ValueError("Indiquez si le programme est commandé.")
    if programme.get("commande") and (programme.get("mode") != "maximum" or
                                       type_projet not in ("collectif", "collectif_villas", "social", "senior", "etudiante")):
        raise ValueError("Choisissez une opération collective pour la recherche sur commande.")
    if type_projet == "foyers":
        if not entree.get("idus") or any(not idu.startswith("97411") for idu in entree["idus"]):
            raise ValueError("Barème des foyers vérifié seulement à Saint-Denis.")
        if (programme.get("mode") != "maximum" or programme.get("parts") != {"Studio": 100}
                or programme.get("fixes") or programme.get("lignes") or entree.get("stationnement") == "rdc"
                or (programme.get("rdc") or {}).get("usage", "local_commun") != "local_commun"):
            raise ValueError("Foyer en studios avec local commun en rez-de-chaussée uniquement.")
    if type_projet == "collectif_villas":
        if not entree.get("idus") or any(not idu.startswith("97411") for idu in entree["idus"]):
            raise ValueError("Collectif avec villas disponible seulement à Saint-Denis pour le barème commun de stationnement.")
        if (programme.get("mode") != "maximum" or (not programme.get("commande") and programme.get("parts") != {"T2": 30, "T3": 40, "T4": 30})
                or programme.get("rdc") or programme.get("fixes") or programme.get("lignes")
                or entree.get("stationnement") == "rdc"):
            raise ValueError("Collectif avec villas T4 uniquement en capacité maximale, hors stationnement sous immeuble au RDC.")
    if type_projet == "maisons" and (programme.get("mode") != "maximum" or programme.get("parts") != {"T4": 100}
            or programme.get("fixes") or programme.get("rdc") or programme.get("lignes")
            or entree.get("stationnement", "aerien") != "aerien"):
        raise ValueError("Maisons de plain-pied ou à étage, capacité maximale en T4 et stationnement en surface.")
    if programme.get("rdc") is not None:
        from math import isfinite
        local = programme["rdc"]
        if not isinstance(local, dict) or local.get("usage") not in ("commerce", "bureaux", "local_commun"):
            raise ValueError("Précisez la destination du rez-de-chaussée.")
        surface = local.get("surface_m2")
        if type(surface) not in (int, float) or not isfinite(surface) or surface <= 0:
            raise ValueError("Indiquez une surface positive pour le local en rez-de-chaussée.")
        if type_projet == "lotissement" or programme.get("mode") not in ("saisi", "maximum", "repartition"):
            raise ValueError("Un local nécessite un programme de logements ou une recherche de capacité.")
        if entree.get("stationnement") == "rdc":
            raise ValueError("Ce calcul ne superpose pas le parking et le local au rez-de-chaussée.")
    if programme.get("mode") == "repartition":
        if type_projet == "lotissement":
            raise ValueError("La répartition en pourcentages concerne les projets de logements collectifs.")
        programme, _ = programme_depuis_repartition(programme)
    if programme.get("mode") == "saisi":
        specs_programme(programme)   # ETUDE-REPRISE-4 (étape 10) — duplex hors T4/T5 → 400 immédiat
    if programme.get("mode") == "maximum":
        if type_projet == "lotissement":
            raise ValueError("Le maximum de logements concerne les projets de logements collectifs.")
        lu = ProgrammeMaximum.lire(programme)
        if lu.commande and bool(lu.commande.villas) != (type_projet == "collectif_villas"):
            raise ValueError("La part des villas est réservée au collectif avec villas et doit y être précisée.")



# Recherche bornée par le nombre d'implantations, sans découper l'unité
# foncière ni appliquer les droits de la parcelle à chaque bâtiment.
SURFACE_MAX_ETUDE_AUTO_M2 = 50000.0
MESSAGE_TERRAIN_TROP_GRAND = ("Terrain de plus de 5 hectares : l'étude automatique n'est pas encore disponible "
                              "pour cette surface")


def _surface_assiette_m2(session, idus: list[str]) -> float:
    """Somme des contenances cadastrales de l'assiette (lecture seule)."""
    from sqlalchemy import text
    return float(session.execute(text("SELECT COALESCE(SUM(surface_m2), 0) FROM parcels WHERE idu = ANY(:i)"),
                                 {"i": list(idus)}).scalar() or 0.0)


def terrain_trop_grand(surface_m2: float) -> bool:
    return float(surface_m2 or 0.0) > SURFACE_MAX_ETUDE_AUTO_M2


def etudier_payload(session, entree: dict) -> dict:
    """Payload d'étude servi par l'API. `entree` = {idus, type_projet, objectif, programme,
    stationnement, terrain, hypotheses}. Lève ValueError sur entrée invalide (→ 400 côté route)."""
    from contextlib import ExitStack
    from .plateformes import CotesEtude

    with ExitStack() as ressources:
        from .refonte import applicable, choisir, comparer_corps
        ancien = _calculer_payload(session, entree, CotesEtude(session, ressources, grille_requise=True))
        if not (applicable(entree) or comparer_corps(entree)) or ancien.get("hors_perimetre") or ancien.get("secteurs_avap"):
            return ancien
        cotes = CotesEtude(session, ressources, grille_requise=True)
        cotes.recherche_conjointe = True
        nouveau = _calculer_payload(session, entree, cotes)
        return choisir(ancien, nouveau)


def _calculer_payload(session, entree, cotes):
    valider_entree_etude(entree)
    idus = [str(i).strip() for i in (entree.get("idus") or []) if str(i).strip()]
    objectif = entree.get("objectif") or "equilibre"
    type_projet = entree.get("type_projet") or "collectif"
    stationnement = entree.get("stationnement") or "aerien"
    terrain_mode = entree.get("terrain") or "libere"
    recherche = (entree.get("programme") or {}).get("mode") == "maximum"
    niveaux_sous_sol = 2 if recherche and entree.get("niveaux_sous_sol") == 2 else 1
    if stationnement == "rdc" and not recherche:
        raise ValueError("Le parking sous immeuble nécessite une recherche de capacité.")

    # ETUDE-V6 (Lot D) — le LOTISSEMENT n'est pas un collectif : on branche la division foncière de
    # l'assiette (division-or à la demande, pas le batch île) et on sert un plan de division, pas des
    # scénarios d'implantation. Même borne de temps (la route 30 s enveloppe cet appel) et même message.
    if type_projet == "lotissement":
        try:
            return _lotissement_payload(session, idus, entree)
        except moteur_mod.EtudeHorsPerimetre as exc:
            return _payload_hors_perimetre(session, idus, entree, exc)

    # ETUDE-STATIONNEMENT-FIX-1 — l'Étude lit le MÊME verdict de constructibilité que tous les autres
    # documents (`potentiel_batir`, un seul verdict partout) et REFUSE immédiatement, avec le motif, SANS
    # lancer le solveur, pour toute parcelle NON CONSTRUCTIBLE quelle qu'en soit la cause (habitat interdit,
    # zone rouge du PPR, zone fermée, A/N…). Évite le « au mieux ~N logements » après 108 s sur une parcelle
    # que le Dossier/Gabarit/pré-dossier refusent déjà (audit écrans 97404000AM0838, zone UE habitat interdit).
    _ferme = _refus_constructibilite(session, idus)
    if _ferme is not None:
        return _payload_hors_perimetre(session, idus, entree,
                                       moteur_mod.EtudeHorsPerimetre("non_constructible", _ferme[1],
                                                                     zone_dominante=_ferme[0]))

    _surf = _surface_assiette_m2(session, idus)
    if terrain_trop_grand(_surf):
        return _payload_hors_perimetre(session, idus, entree, moteur_mod.EtudeHorsPerimetre(
            "terrain_trop_grand", MESSAGE_TERRAIN_TROP_GRAND))

    # hypothèses modifiables → conventions surchargées
    hyp = entree.get("hypotheses") or {}
    conv = conventions_depuis_hypotheses({k:v for k,v in hyp.items() if k != "enveloppe"},
                                        insee=(idus[0][:5] if idus else None))

    # programme : LABUSE propose (None) ou saisi
    programme = entree.get("programme")
    # ETUDE-PRO-1 (phase 2a) — pourcentages + total (→ nombres entiers affichés) ou pourcentages + maximum.
    repartition_saisie = None
    if isinstance(programme, dict) and programme.get("mode") == "repartition":
        programme, repartition_saisie = programme_depuis_repartition(programme)
    demande: dict[str, int] = {}
    repartition = None
    maximum = None
    if programme and programme.get("mode") == "maximum":
        maximum = ProgrammeMaximum.lire(programme)
        div = gcd(*maximum.parts.values()) if maximum.commande else 1
        repartition = _entrelacer({k:n//div for k,n in maximum.parts.items()})
        objectif = "plus_logements"
        _, _, surfaces = _programme_vers_demande(programme)
        if surfaces:
            conv = avec_surcharges(conv, surfaces=surfaces)
        # ETUDE-REPRISE-4 (étape 10) — rez-de-chaussée réservé (commerce / local commun) si le client l'a saisi.
        # ETUDE-PRO-1 (phase 2b) — un Studio dans la répartition entre au catalogue des modules (surface saisie ou
        # défaut `modules_optionnels`) ; un programme T1–T4 ordinaire laisse les conventions inchangées.
        _specs_max = {k: v for k, v in specs_programme(programme).items() if v["base"] == "Studio"}
        if (maximum.parts.get("Studio") or maximum.fixes.get("Studio")) and not _specs_max:
            _specs_max = specs_programme({"lignes": [{"type": "Studio"}]})
        conv = conventions_programme(conv, _specs_max, programme)
        if maximum.commande:
            conv = maximum.commande.conventions(conv)
        if type_projet == "foyers" and not conv.rdc_activite:
            from dataclasses import replace
            conv = replace(conv, rdc_activite={"usage": "local_commun",
                                              "surface_m2": round(conv.empreinte_module_m2("Studio"), 1)})
    if isinstance(programme, dict) and programme.get("mode") == "saisi":
        demande, repartition, surfaces = _programme_vers_demande(programme)
        if surfaces:                      # les surfaces saisies surchargent aussi les modules
            conv = avec_surcharges(conv, surfaces=surfaces)
        # ETUDE-REPRISE-4 (étape 10) — programme réel : chaque ligne saisie est un type de module (tailles,
        # Studio/T5, aidé, duplex) ; RDC réservé. Programme T1–T4 ordinaire : conventions inchangées.
        conv = conventions_programme(conv, specs_programme(programme), programme)
        if not demande:
            raise ValueError("programme saisi vide : indiquez au moins un type et un nombre")

    # La fourchette part des conventions du programme, avant choix de la forme ou du stationnement.
    cv_programme = conv
    # ETUDE-V6 (Lot B) — UN SEUL passage de recherche → vue historique (scenarios) + 3 variantes mandat.
    # ETUDE-V6-2 (Lot 3) — `stationnement` ∈ {aerien, sous_sol} pilote l'implantation du parking.
    # FAISA-REGLES-1 (E-055, D-004) — le moteur n'invente jamais une zone : RNU / zone A-N → refus net.
    try:
        scenarios, variantes, depassement, message, terrain, regles, conv, scn_max = moteur_mod.etudier_complet(
            session=session, idus=idus, objectif=objectif, conv=conv,
            programme=demande or None, repartition=repartition, max_scenarios=3,
            stationnement_mode=stationnement, niveaux_sous_sol=niveaux_sous_sol,
            type_projet=type_projet, maximum=maximum, **({"cotes": cotes} if maximum else {}),   # DOCS-COHERENCE-1 (F6) — plafond L151-35/36 appliqué si + restrictif que le PLU
        )
    except moteur_mod.EtudeHorsPerimetre as exc:
        payload = _payload_hors_perimetre(session, idus, entree, exc)
        if (payload.get("secteurs_avap") and maximum and not maximum.fixes and exc.terrain is not None
                and type_projet == "collectif" and not conv.rdc_activite):
            from .avap_capacite import publier
            return publier(payload, session, exc.terrain, conv, repartition, maximum, hypotheses=hyp)
        return payload

    # entêtes partagés (terrain / règles / versions) — depuis le 1er scénario/variante PRÉSENT, sinon un
    # scénario vide (même terrain/règles, scène vide) : aucune 2e recherche coûteuse.
    premiere_var = next((s for _r, s, _raison in variantes if s is not None), None)
    ref_scn = (scenarios[0] if scenarios else premiere_var) \
        or moteur_mod._scenario_vide(terrain, conv, regles, objectif, [])
    sd0 = rendu_mod.scenario_dict(ref_scn)
    t = ref_scn.terrain

    # ETUDE-V6-8 (item 1) — UNE SEULE implantation : on rogne le SCÉNARIO « votre programme » à la demande du
    # client AVANT de construire la vue servie ET les planches/coupe, pour que TOUT (plan, répartition, coupe,
    # SDP, places, contrôles, SHAB) vienne du même plan rogné. Le moteur a pu dessiner jusqu'au maximum du
    # terrain ; ici on ramène à la demande exacte quand elle tient.
    if demande:
        for role, s, _raison in variantes:
            if role == "votre_programme" and s is not None:
                _appliquer_programme_au_scenario(s, demande, conv, regles)

    retenus = [*scenarios, *(s for _, s, _ in variantes if s is not None)]
    from .plateformes import caler, controler_calage
    from .relief_terrain import charger_projet as charger_relief
    if not hasattr(cotes, "comparaison"):
        cotes.fond = charger_relief(session, t)
    calages = {}
    for scn in {id(s): s for s in retenus}.values():
        cle = tuple((o.ref, o.geom_world.wkb) for o in scn.scene.of("batiment_emprise")
                    if o.geom_world is not None)
        if cle not in calages:
            calages[cle] = caler(cotes, scn.scene)
        scn.scene.plateformes = getattr(scn.scene, "plateformes_retenues", None) or calages[cle]
        _raccorder_sous_sol(scn, regles, session=cotes)
        controler_calage(scn, cotes.fond)
    scenarios_pub = [_scenario_public(s, _REFS[i], conv) for i, s in enumerate(scenarios)]
    variantes_pub = [(_variante_public(role, s, terrain, conv, regles, demande) if s is not None
                      else _variante_absente(role, raison))
                     for role, s, raison in variantes]

    # ETUDE-AUDIT-FIX-1 (relecture pt5) — en LOGEMENT SOCIAL, la mixité (quota de logements aidés, L151-36)
    # est satisfaite PAR NATURE (le programme est 100 % aidé) : on le signale, et le compteur « logements
    # aidés imposés » n'a pas de sens (il imposerait un sous-quota dans un programme déjà 100 % aidé). Les
    # autres types ne changent pas. L'affichage (écran + PDF) lit ce drapeau.
    for _v in variantes_pub:
        _pg = _v.get("programme") if not _v.get("absente") else None
        if isinstance(_pg, dict):
            _pg["mixite_satisfaite_social"] = (type_projet == "social")
            if maximum and maximum.commande:
                _pg["commande"] = maximum.commande.bilan(_pg["par_type"], _pg["shab_par_type_m2"])
            if maximum and stationnement == "sous_sol" and _v["stationnement"]["places_sous_sol"]:
                _v["stationnement"]["prix_sous_reserve"] = not any(
                    c["resultat"] == "Échoué" for c in _v["controles"])

    # ETUDE-V6-7 (item 2) — le DÉPASSEMENT parle du PLAN DESSINÉ (« votre programme »), pas d'un optimum par
    # type pris sur des scénarios différents : « tiennent » = la typologie réellement dessinée (vérité unique).
    if depassement and demande:
        _vp = next((v for v in variantes_pub if v.get("ref") == "votre_programme" and not v.get("absente")), None)
        if _vp:
            plan = _vp["programme"]["par_type"] or {}
            tiennent = {t: min(demande[t], plan.get(t, 0)) for t in demande if demande[t] > 0}
            manquent = {t: demande[t] - tiennent.get(t, 0) for t in demande if demande[t] - tiennent.get(t, 0) > 0}
            # ETUDE-FIABLE-1 (LOT C3) — « logements tenus » = ce qui satisfait la DEMANDE, compté PAR TYPE
            # demandé (plafonné à la demande de chaque type). L'ancien `sum(plan.values())` comptait aussi
            # les logements dessinés AU-DELÀ de la demande d'un type (ex. L'Étang-Salé : plan 24 T2 + 4 T3,
            # demande 23 T2 + 6 T3 → tenus = 23 + 4 = 27, pas 28). Vérité unique : la somme des « tiennent ».
            depassement = {"demande": {t: n for t, n in demande.items() if n > 0}, "tiennent": tiennent,
                           "manquent": manquent, "total_demande": sum(n for n in demande.values() if n > 0),
                           "total_tiennent": sum(tiennent.values())}

    # ETUDE-V6-2 (Lot 2/3) — CAPACITÉ MAXIMALE = le meilleur candidat FAISABLE de la MÊME recherche (via
    # etudier_complet, répartition de la demande) : donc ≥ toute variante dessinée, et stable (deux demandes
    # de même répartition → même maximum). Aucune 2ᵉ recherche → budget tenu (< 20 s, Saint-Denis compris).
    # + FACTEURS LIMITANTS classés par impact, le stationnement prouvé par contrefactuel « sans places »
    # (lu dans la trace de cette recherche). La demande est ensuite CONFRONTÉE à ce maximum.
    capacite_maximale = None
    facteurs_limitants: list = []
    confrontation = None
    if scn_max is not None:
        cmax = scn_max.capacite
        capacite_maximale = {
            "logements": cmax.logements, "par_type": cmax.par_type, "sdp_m2": cmax.sdp_m2,
            "niveaux": scn_max.niveaux, "niveaux_label": f"R+{max(0, scn_max.niveaux - 1)}",
            "forme": scn_max.forme, "places": cmax.places,
            "combles": combles_affiches(scn_max),          # ETUDE-FORMES-3 (point 2)
            "surface_stationnement_m2": cmax.surface_stationnement_m2,
            "stationnement_mode": cmax.stationnement_mode,
            # ETUDE-V6-3 (item 11) — libellé propre (l'écran préfixe « répartition … », pas de doublon).
            "repartition": (maximum.description() if maximum else "de votre demande" if demande else "équilibrée (proposée)"),
            # ETUDE-FIABLE-1 (LOT C1) — ce n'est PAS un maximum réglementaire : c'est la MEILLEURE
            # capacité que la recherche déterministe a TROUVÉE sous ces hypothèses (profondeur, étage,
            # stationnement, répartition). Deux demandes de même répartition donnent la même valeur.
            "note": ("Meilleure implantation trouvée avec la composition choisie." if maximum else
                     "Meilleure capacité trouvée avec ces hypothèses sous cette répartition — indépendante "
                     "du NOMBRE demandé (deux demandes de même répartition donnent la même valeur). "
                     "La demande y est ensuite confrontée."),
        }
        facteurs_limitants = moteur_mod.facteurs_limitants(
            terrain, regles, conv, scn_max, stationnement_mode=stationnement)
        # Sans programme saisi, le premier scénario peut déjà être au dernier
        # étage testé. La trace des étages supérieurs est alors muette. Reporter
        # uniquement le contrefactuel prouvé, sur les plans au maximum étudié.
        if not demande:
            preuve = next((f for f in facteurs_limitants if f.get("limitant")
                           and f.get("impact_logements", 0) > 0
                           and f.get("preuve") == "contrefactuel sans stationnement imposé"), None)
            for public in scenarios_pub:
                if preuve and public["resume"]["logements"] == cmax.logements:
                    public["limite_capacite"] = f'{preuve["facteur"]} · {preuve["detail"]}'
        if demande:
            dem_tot = sum(n for n in demande.values() if n > 0)
            cap_tot = capacite_maximale["logements"]
            confrontation = {"demande_logements": dem_tot, "capacite_maximale_logements": cap_tot,
                             "tient": dem_tot <= cap_tot, "reserve_logements": cap_tot - dem_tot}

    # ETUDE-AUDIT-FIX-1 (relecture) — le MEILLEUR candidat « faisable » est DÉGÉNÉRÉ : ≤ 1 logement pour un
    # programme collectif (une barre réduite à un seul module, le plus souvent sans place faute de largeur pour
    # l'allée de 5 m). Ce n'est PAS une implantation crédible. L'Étude ne se replie plus sur « 1 logement R+0 » :
    # on efface la capacité, les scénarios et les variantes, et on dit honnêtement « Aucune implantation trouvée
    # avec ces hypothèses » (nombre de candidats examinés + contrainte dominante, lue dans la trace). Statut
    # « À compléter », jamais de capacité affichée. Le LOTISSEMENT, lui, peut légitimement dessiner un seul lot :
    # on l'exclut de cette règle.
    aucune_implantation = bool(maximum and scn_max is None)
    if aucune_implantation:
        if type_projet == "collectif_villas":
            cotes.comparaison = None
            message = "Aucun plan combinant collectif et villas avec stationnement n’a été trouvé."
        else:
            message = "Aucune implantation trouvée avec la composition et les hypothèses choisies."
        if maximum.commande:
            message = "Aucun plan trouvé avec les surfaces et la répartition commandées à cinq points près."
    if (type_projet not in ("lotissement", "maisons") and capacite_maximale is not None
            and (capacite_maximale.get("logements") or 0) <= 1):
        aucune_implantation = True
        message = moteur_mod.message_aucune_implantation(scn_max)
        capacite_maximale = None
        facteurs_limitants = []
        confrontation = None
        depassement = None
        scenarios = []
        scenarios_pub = []
        variantes = [(role, None, message) for role, _s, _raison in variantes]
        for v in variantes_pub:
            v["absente"] = True
            v["resume"] = None
            # la variante « votre programme » porte le message complet (N candidats + contrainte dominante) ;
            # les autres rôles gardent leur raison « non proposée » propre.
            if v.get("role") == "votre_programme" or v.get("ref") == "votre_programme":
                v["raison"] = message

    # IMPLANTATION-4 (planche plan masse) — UN SEUL SVG par scénario, le même à l'écran et dans le PDF,
    # DESSINÉ depuis la géométrie (contexte cadastre/bâti/voies + TN LiDAR chargé UNE fois pour l'assiette).
    # Robuste : toute panne de contexte/dessin laisse `planche_svg` vide (l'écran retombe sur le plan
    # schématique) — l'étude est toujours servie.
    terrain_suppose_libere = False   # ETUDE-FIABLE-1 (LOT C2) — posé True si du bâti existant touche l'assiette
    paires = list(zip(scenarios_pub, scenarios)) + [(p, s) for p, (_r, s, _raison) in zip(variantes_pub, variantes) if s is not None]
    if paires:
        try:
            from labuse.tz import today_reunion
            genere_le = today_reunion().strftime("%d/%m/%Y")
        except Exception:
            genere_le = ""
        # ETUDE-V6-8 (item 2) — UN SEUL n° de document partout : la planche et la coupe portent le MÊME
        # numéro que la page 1 / le cartouche / le pied de page, dérivé du study_id (EF-<8>), pas un numéro
        # daté distinct. L'écran et le PDF affichent donc l'unique « EF-… ».
        _sid = _study_id(entree)
        numero = _sid[:11] if _sid.startswith("EF-") else planche_mod.numero_etude(idus, genere_le)
        ent_planche = {"commune": t.commune or entree.get("commune") or "",
                       "zone": ref_scn.regles.zone, "idus": idus,
                       # DOCS-COHERENCE-1 (F1) — le mode terrain pilote le dessin « supposé démoli ».
                       "terrain": entree.get("terrain") or "libere"}
        try:
            ctx = contexte_mod.charger_contexte(session, t.assiette, idus, avec_tn=True,
                                                voie_edges=t.voie_edges, cotes=cotes)
        except Exception:
            ctx = contexte_mod.Contexte()
        # ETUDE-FIABLE-1 (LOT C2) — PARCELLE BÂTIE : l'étude raisonne « terrain supposé libéré » (le bâti
        # existant est supposé démoli). Si du bâti touche l'assiette (BD TOPO), on le DIT à côté du résultat.
        if terrain_mode == "libere" and len(getattr(ctx, "batis_assiette", []) or []) > 0:
            terrain_suppose_libere = True
        contexte_commun = ctx
        for pub, scn in paires:
            ailes = [c for c in scn.candidats if c.forme == "ailes_cage_partagee"]
            if ailes or hasattr(scn.terrain, "essais_ailes"):
                pub["essais_ailes"] = {"examines": len(ailes),
                                      "maximum_avant_parking": max((c.programme_avant_parking for c in ailes), default=None),
                                      "maximum_apres_controles": max((c.programme_apres_controles for c in ailes
                                                                     if c.programme_apres_controles is not None), default=None)}
            if cotes.fond is not None:
                pub["source_relief"] = {"produit": cotes.fond.source, "maille_m": cotes.fond.pas,
                                        "libelle": cotes.fond.libelle(),
                                        "empreinte": cotes.fond.empreinte, "acquisition": cotes.fond.acquisition}
            ctx = contexte_commun
            if pub.get("role"):
                try:
                    ctx = contexte_mod.coupe_sur_bati(session, contexte_commun, scn, cotes=cotes)
                except Exception:
                    logging.getLogger(__name__).exception("Axe central conservé pour %s", pub["ref"])
            ref_aff = pub["ref"] if pub["ref"] in _REFS else "retenu"
            try:
                pub["planche_svg"] = planche_mod.planche_svg(
                    scn, ctx, ref=ref_aff, genere_le=genere_le, numero=numero, entrees=ent_planche)
            except Exception:
                pub["planche_svg"] = ""
            try:
                if pub.get("role"):
                    from . import niveaux
                    pub["modele_niveaux"] = niveaux.modele(scn, ctx, _feature)
                    pub["coupe_svg"] = niveaux.coupe(pub["modele_niveaux"])
                else:
                    pub["coupe_svg"] = planche_mod.coupe_svg(
                        scn, ctx, ref=ref_aff, genere_le=genere_le, numero=numero, entrees=ent_planche)
            except Exception:
                logging.getLogger(__name__).exception("Coupe indisponible pour %s", pub["ref"])
                pub["coupe_svg"] = ""
            if pub.get("modele_niveaux"):
                try:
                    from .gradins import proposer
                    gradins = proposer(cotes, scn, _feature)
                    if gradins and demande:
                        gradins["demande_satisfaite"] = sum(min(n,gradins["par_type"].get(t,0)) for t,n in demande.items())
                        gradins["demande_totale"] = sum(demande.values())
                    pub["gradins"] = gradins
                except Exception:
                    logging.getLogger(__name__).exception("Gradins indisponibles pour %s", pub["ref"])

    if aucune_implantation:
        # ETUDE-AUDIT-FIX-1 — aucune implantation crédible : statut « À compléter », jamais une capacité.
        statut_global = "À compléter"
    elif scenarios_pub:
        statut_global = scenarios_pub[0]["statut_etude"]
    elif demande:
        statut_global = "ne tient pas"
    else:
        statut_global = "simulation impossible"

    # ETUDE-FIABLE-1 (LOT B5) + ETUDE-PLAFOND-1 — ÉTAT DE LA RECHERCHE, servi tel quel à l'écran et au PDF.
    # Décision dans `_etat_recherche` (SOURCE UNIQUE testable) : « partielle » DÈS QUE la recherche a été
    # interrompue (filet temps OU 2ᵉ passage de récupération sauté faute de temps) — jamais « complete » ni
    # « non_aboutie » dans ce cas, même sans résultat (le plancher est machine-dépendant).
    # FAISA-REGLES-1 (D-003/E-057) — `grille_note` conservée (compat) : grille simplifiée (grande assiette).
    _reduite = getattr(terrain, "grille_reduite", False)
    _garde_fou = getattr(terrain, "grille_garde_fou_temps", False)
    _complete = getattr(terrain, "grille_complete", False)
    _n_dessines = (capacite_maximale or {}).get("logements")
    _a_un_resultat = bool(scenarios_pub or any(not v.get("absente") for v in variantes_pub) or _n_dessines)
    _etat = _etat_recherche(garde_fou=_garde_fou, complete=_complete, a_un_resultat=_a_un_resultat)
    recherche = {
        "etat": _etat,
        "candidats_prevus": getattr(terrain, "grille_candidats_prevus", 0),
        "candidats_examines": getattr(terrain, "grille_candidats_examines", 0),
        "grille_simplifiee": bool(_reduite),
        "garde_fou_temps": bool(_garde_fou),
        "logements_dessines": _n_dessines,
        # ETUDE-AUDIT-FIX-1 LOT 2 (défaut 2) — libellé SOURCE UNIQUE (« n sur 150 », jamais « maximum »).
        "note": libelle_recherche(etat=_etat,
                                  candidats_examines=getattr(terrain, "grille_candidats_examines", 0),
                                  candidats_prevus=getattr(terrain, "grille_candidats_prevus", 0),
                                  logements_dessines=_n_dessines),
    }
    if getattr(cotes, "recherche_conjointe", False):
        sujet = "socles" if stationnement == "rdc" else "corps et de paliers"
        recherche["note"] = (f"Recherche de {sujet} · {recherche['candidats_examines']} implantations examinées. "
                             "Sélection limitée aux configurations dessinées, sans garantie de maximum.")
    grille_note = None
    if _reduite:
        grille_note = ("Recherche sur grille simplifiée (grande assiette) — le maximum servi est un plancher, "
                       "la capacité réelle peut être légèrement supérieure.")

    # ETUDE-V6 (Lot B) — verdict GLOBAL de l'étude, sur la 1ʳᵉ variante PRÉSENTE (votre programme en tête).
    # ETUDE-STATIONNEMENT-FIX-4 (LOT 2) — si AUCUNE variante n'est faisable alors que la ZONE EST
    # CONSTRUCTIBLE (on est passé après le refus « hors périmètre » : la non-constructibilité réglementaire est
    # déjà traitée là), on ne conclut PAS à une « Impossible pour cause établie » (qui dirait une interdiction
    # du PLU) : la recherche n'a simplement trouvé aucun plan sous ces hypothèses (assiette trop étroite,
    # reculs, stationnement). Cas des assemblages dont la part d'habitat (UB) est une bande étroite.
    verdict = ("À compléter" if aucune_implantation
               else next((v["verdict"] for v in variantes_pub if not v.get("absente")),
                         "Aucun plan trouvé sous ces hypothèses"))
    # ETUDE-STATIONNEMENT-FIX-5 (point 3) — UN SEUL message, cohérent avec le titre : quand le verdict est
    # « Aucun plan trouvé sous ces hypothèses », le message ne doit PLUS commencer par « simulation impossible »
    # (le titre et le texte se contredisaient). On ne garde que la RAISON, capitalisée.
    if verdict == "Aucun plan trouvé sous ces hypothèses" and isinstance(message, str):
        _m = message.strip()
        if _m.lower().startswith("simulation impossible"):
            _m = _m.split(":", 1)[1].strip() if ":" in _m else ""
            message = (_m[:1].upper() + _m[1:]) if _m else "Aucune implantation n'a pu être dessinée sous ces hypothèses."

    # ETUDE-STATIONNEMENT-FIX-6 (point 1, option A) — quand le stationnement AÉRIEN ne donne AUCUN plan sous
    # ces hypothèses (ex. L'Étang-Salé, grand programme sur terrain étroit : le pavage dense ne sait pas
    # raccorder l'accès à la voie), on CALCULE et PRÉSENTE la variante en SOUS-SOL, qui tient (places au −1,
    # sol libéré), avec ses chiffres et ses contrôles. Second passage en mode sous-sol, uniquement en repli :
    # ne touche NI à la recherche aérienne NI au placement.
    repli_sous_sol = None
    if (verdict == "Aucun plan trouvé sous ces hypothèses" and stationnement == "aerien"
            and demande and type_projet != "lotissement"):
        try:
            r_sc, r_var, _rd, _rm, r_ter, r_reg, r_cv, _rsx = moteur_mod.etudier_complet(
                session=session, idus=idus, objectif=objectif, conv=conv,
                programme=demande or None, repartition=repartition, max_scenarios=1,
                stationnement_mode="sous_sol", niveaux_sous_sol=niveaux_sous_sol, type_projet=type_projet)
            _best_ss = next((s for _r, s, _rz in r_var if _r == "votre_programme" and s is not None),
                            (r_sc[0] if r_sc else next((s for _r, s, _rz in r_var if s is not None), None)))
            if _best_ss is not None:
                if demande:
                    _appliquer_programme_au_scenario(_best_ss, demande, conv, r_reg)
                repli_sous_sol = _variante_public("sous_sol_repli", _best_ss, r_ter, r_cv, r_reg, demande)
                from .decision import decision
                bilan_repli = decision({"programme_saisi": {"demande": demande}}, repli_sous_sol)
                lecture_repli = "Le décompte par type du repli en sous-sol reste à vérifier."
                if bilan_repli["coherent"] and bilan_repli["manque"] is not None:
                    retrouves = bilan_repli["demande"] - bilan_repli["manque"]
                    lecture_repli = (f"L’essai en sous-sol retrouve {retrouves} des {bilan_repli['demande']} "
                                     "logements demandés par type.")
                places = repli_sous_sol["resume"].get("places")
                if places is not None:
                    lecture_repli += f" Le plan dessine {places} places."
                message = " ".join(filter(None, (message, lecture_repli, "L’accès au garage reste à étudier.")))
        except Exception:  # noqa: BLE001 — le repli sous-sol est un bonus, jamais bloquant
            logging.getLogger("labuse").exception("étude v6 : repli sous-sol impossible")

    # ETUDE-V6 (Lot C) — régimes de stationnement (règle générale PLU + plafond national à confirmer),
    # et capacité SOUS le régime réduit (2ᵉ passage moteur au ratio plafonné), seulement si le plafond est
    # géographiquement applicable (< 800 m d'un TCSP, loi 2025-1129) — jamais présenté comme acquis. REMISE-1 : on prend le
    # ratio ET l'article DEPUIS le régime calculé (L151-35 à 0,5 pour aidé/senior/étudiant ; L151-36 à 1
    # pour les autres), plus de 0,5 « L151-35 » codé en dur au mauvais seuil.
    stationnement_regimes = _stationnement_regimes(session, idus, type_projet, ref_scn.regles, t.insee)
    capacite_reduite = None
    pf = stationnement_regimes["plafond_national"]
    _pf_ratio = pf.get("ratio_plafond") if pf else None
    _pf_ref = pf.get("reference") if pf else None
    # on ne lance le 2ᵉ passage (coûteux) QUE si le stationnement PLAFONNE réellement la capacité —
    # sinon le régime réduit ne change rien (et on l'écrit), et l'étude reste dans le budget de 30 s.
    # ETUDE-V6-2 (Lot 2) — « le stationnement limite » n'est affirmé que PROUVÉ (contrefactuel sans places).
    stat_limitante = any(f.get("facteur", "").startswith("stationnement") and f.get("limitant")
                         for f in facteurs_limitants)
    # Pas de seconde simulation fondée sur la distance pour les hébergements.
    # Leur plafond par logement ne dépend pas du transport. Aucun lit n’est déduit des modules.
    if stationnement == "sous_sol" or type_projet in ("senior", "etudiante"):
        pf = None
    if pf and pf["applicable_si_eligible"] and _pf_ratio is not None and demande and not stat_limitante:
        capacite_reduite = {"logements": None, "places": None, "ratio_par_logement": _pf_ratio,
                            "reference": _pf_ref, "statut": "sans effet",
                            "note": "Le stationnement n'est pas le facteur limitant ici : le plafond réduit "
                                    "ne changerait pas la capacité."}
    elif pf and pf["applicable_si_eligible"] and _pf_ratio is not None and demande:
        try:
            r_sc, r_var, r_dep, _m, _ter, _reg, _cv, _smax = moteur_mod.etudier_complet(
                session=session, idus=idus, objectif=objectif, conv=conv,
                programme=demande or None, repartition=repartition, max_scenarios=1,
                stationnement_ratio=_pf_ratio)
            best = (r_sc[0] if r_sc else next((s for _r, s, _rz in r_var if s is not None), None))
            if best is not None:
                capacite_reduite = {
                    "logements": best.capacite.logements, "places": best.capacite.places,
                    "ratio_par_logement": _pf_ratio, "reference": _pf_ref,
                    "statut": "À confirmer",
                    "note": (f"Capacité SI le projet est éligible au plafond {_pf_ref} "
                             f"({_pf_ratio:g} place / logement, terrain à moins de 800 m d'un transport "
                             "collectif, loi 2025-1129) — éligibilité juridique à confirmer ; la règle générale du PLU "
                             "(appliquée ci-dessus) reste la base servie."),
                }
        except Exception:  # noqa: BLE001 — la capacité réduite est un bonus, jamais bloquante
            logging.getLogger("labuse").exception("étude v6 : passage stationnement réduit impossible")

    _payload = {
        "moteur": {"livrable": "IMPLANTATION-2",
                   "version_conventions": conv.version, "etiquette": conv.etiquette,
                   "crs_dessin": "EPSG:2975", "crs_carte": "EPSG:4326"},
        "entrees": {
            "idus": idus, "commune": t.commune, "insee": t.insee, "zone": ref_scn.regles.zone,
            "type_projet": type_projet, "objectif": objectif,
            "programme_mode": "maximum" if maximum else "saisi" if demande else "propose",
            "programme_maximum": maximum.description() if maximum else None,
            # ETUDE-PRO-1 (phase 2a) — écho de la saisie en pourcentages : parts, total (None = maximum) et nombres
            # entiers retenus (plus fort reste), affichés tels quels à l'écran et au PDF.
            "programme_repartition": repartition_saisie,
            "stationnement": stationnement, "terrain": terrain_mode,
            # ETUDE-V6-5 — niveau(x) de sous-sol CHOISI (1 par défaut ; sans objet en aérien).
            "niveaux_sous_sol": (niveaux_sous_sol if stationnement == "sous_sol" else None),
        },
        "regles": {
            "zone": ref_scn.regles.zone, "insee": ref_scn.regles.insee,
            # ETUDE-V6-3 (item 2) — toute règle affichée commence par « PLU de [commune] · zone [X] · … · millésime ».
            "commune": t.commune, "millesime": _plu_millesime(session, t.insee, ref_scn.regles.zone),
            # ETUDE-V6-4 (item 3) — lien doc officiel + millésime portés sur CHAQUE règle (« Lire l'article »
            # partout : étapes 1/2, stationnement, contrôles, annexe PDF).
            # ETUDE-AUDIT-FIX-1 LOT 4 (défaut 10) — lien vers le PDF du règlement officiel (par page), plus
            # le viewer Géoportail générique sans page.
            "source_url": _plu_doc_url(t.insee, ref_scn.regles.zone),
            "lignes": _decore_regles(_regles_affichables(sd0),
                                     _plu_doc_url(t.insee, ref_scn.regles.zone), _plu_millesime(session, t.insee, ref_scn.regles.zone)),
        },
        "terrain": {
            "contenance_totale_m2": sd0["terrain"]["contenance_totale_m2"],
            "aire_dessin_m2": sd0["terrain"]["aire_dessin_m2"],
            "aire_nette_m2": round(t.aire_nette_m2, 1),
            "aire_union_m2": round(t.aire_union_m2, 1) if t.aire_union_m2 is not None else None,
            "ebc_hors_rouge_m2": round(t.ebc_hors_rouge_m2, 1),
            "reserve_hors_rouge_ebc_m2": round(t.reserve_hors_rouge_ebc_m2, 1),
            # Le pointillé du plan comprend tous les morceaux retenus, y compris au-delà du PPR.
            "zone_implantation_m2": round(ctrl_mod.zone_totale(t).area, 1),
            "zone_principale_m2": sd0["terrain"]["zone_implantation_m2"],
            "aire_hors_zone_m2": sd0["terrain"]["aire_hors_zone_m2"],
            "pct_constructible": sd0["terrain"]["pct_constructible"],
            "note_constructibilite": sd0["terrain"]["note_constructibilite"],
            "has_voie": t.has_voie, "voie_hypothese": t.voie_hypothese, "note_limites": t.note_limites,
            # ETUDE-REPRISE-4 (étape 11) — aucune voie classée : ce que cela ferme, dit au client (écran + PDF).
            "voie_non_classee": (ctrl_mod.ce_que_ferme_sans_voie(regles) if t.voie_hypothese else None),
            "contraintes": sd0["terrain"]["contraintes"],
            "ppr_rouge_m2": sd0["terrain"]["ppr_rouge_m2"],
            "ppr_bleue_m2": sd0["terrain"]["ppr_bleue_m2"],
            "prescriptions_retirees_m2": sd0["terrain"].get("prescriptions_retirees_m2", 0.0),
            "prescriptions_libelles": sd0["terrain"].get("prescriptions_libelles", []),
            "pente_lidar": sd0["terrain"]["pente_lidar"],
            # DOCS-COHERENCE-1 (A4) — pente de la FICHE (RGE ALTI, parcel_terrain.pente_moy_deg) : la
            # SEULE pente affichée dans les documents (format « 9,7° (17 %) »). La pente LiDAR du profil
            # ci-dessus sert le MOTEUR (hauteur sur terrain en pente), jamais l'affichage client.
            "pente_fiche_deg": (_pfd := _pente_fiche_deg(session, idus)),
            "pente_fiche_pct": (_pente_pct(_pfd) if _pfd is not None else None),
            "parcelles": sd0["terrain"]["parcelles"],
        },
        "hypotheses": {
            # ETUDE-FORMES-2 (point 2) — profondeur DU PLAN servi (le moteur en essaie plusieurs, Estimé), et la liste
            # des profondeurs essayées (vide quand le client l'a saisie).
            "profondeur_m": getattr(getattr(ref_scn, "conventions", None), "profondeur_m", None) or conv.profondeur_m,
            "profondeurs_essayees_m": sorted({conv.profondeur_m, *(getattr(conv, "profondeurs_essai", ()) or ())}),
            "coef_plancher_habitable": conv.coef_plancher_habitable,
            # ETUDE-REPRISE-7 — valeurs AFFICHÉES servies par le payload (écran = PDF) : coefficient arrondi au
            # centième et sa source, le coefficient du Bilan (plancher ≈ habitable × 1,15).
            "coef_plancher_habitable_arrondi": round(conv.coef_plancher_habitable, 2),
            "coef_plancher_bilan": round(1.0 / conv.coef_plancher_habitable, 2),
            "surfaces": {k: m.surface_m2 for k, m in conv.modules.items()},
            # ETUDE-V6-2 (Lot 1) / ETUDE-REPRISE-4 — varangues ANALYSÉES (défauts + saisies), lues par le moteur :
            # source unique de ce qui a été analysé (« Votre demande », PDF).
            "varangues": {k: m.varangue_m2 for k, m in conv.modules.items()},
            "largeur_coursive_m": conv.largeur_coursive_m,
            # ETUDE-REPRISE-2 (étape 3) — hauteur d'étage et toiture : hypothèses AFFICHÉES et modifiables.
            **hypotheses_hauteur_publiques(conv),
            "place_m": [conv.place_largeur_m, conv.place_longueur_m],
            "allee_largeur_m": conv.allee_largeur_m,
            "etiquette": conv.etiquette,
        },
        "study_id": _study_id(entree),
        "bilan_surfacique": _bilan_collectif(
            sd0["terrain"], next((v for v in variantes_pub if not v.get("absente")), None)),
        "programme_saisi": ({"demande": demande} if demande else None),
        "statut_global": statut_global,
        "verdict": verdict,
        "message": message,
        # ETUDE-AUDIT-FIX-1 (relecture) — True quand aucune implantation crédible n'a été trouvée (le seul
        # candidat « faisable » était dégénéré) : l'écran et le PDF affichent LE message (ci-dessus), jamais
        # une capacité « 1 logement R+0 ». Source unique lue par les deux rendus.
        "aucune_implantation": aucune_implantation,
        "scenarios": scenarios_pub,
        "variantes": variantes_pub,
        "depassement": depassement,
        "capacite_maximale": capacite_maximale,
        # ETUDE-STATIONNEMENT-FIX-6 (point 1, option A) — variante SOUS-SOL présentée quand l'aérien ne tient
        # pas (None sinon) : la solution qui tient, avec ses chiffres et ses contrôles.
        "repli_sous_sol": repli_sous_sol,
        # FAISA-REGLES-1 (D-003/E-057) — note si la grille a été simplifiée (grande assiette) ; None sinon.
        "grille_note": grille_note,
        # ETUDE-FIABLE-1 (LOT B5) — état de la recherche (complete / partielle / non_aboutie) + libellé.
        "recherche": recherche,
        # ETUDE-FIABLE-1 (LOT C2) — True si la parcelle est bâtie (bâti existant supposé démoli) : l'écran
        # et le PDF affichent « Terrain supposé libéré » à côté du résultat.
        "terrain_suppose_libere": terrain_suppose_libere,
        "facteurs_limitants": facteurs_limitants,
        # ETUDE-V6-4 (items 10/11/13) — LA phrase « ce qui limite », une seule fois : écran et PDF la lisent.
        "facteur_limitant": _facteur_limitant_phrase(
            facteurs_limitants, next((v for v in variantes_pub if not v.get("absente")), None)),
        # ETUDE-V6-4 (item 10) — en sous-sol, si c'est la hauteur qui plafonne, POURQUOI, en une phrase.
        "facteur_limitant_detail": _facteur_limitant_detail(
            _facteur_limitant_phrase(facteurs_limitants, next((v for v in variantes_pub if not v.get("absente")), None)),
            next((v for v in variantes_pub if not v.get("absente")), None)),
        "confrontation": confrontation,
        # ETUDE-REPRISE-4 (étape 9) — « on peut faire plus » dit en clair (source unique écran + PDF).
        "potentiel": (phrase_potentiel(
            confrontation["demande_logements"],
            (depassement or {}).get("total_tiennent") if depassement else confrontation["demande_logements"],
            (capacite_maximale or {}).get("logements"), (capacite_maximale or {}).get("par_type"))
            if confrontation and capacite_maximale else None),
        "stationnement_regimes": stationnement_regimes,
        "capacite_reduite": capacite_reduite,
        # ETUDE-V6-2 (Lot 3) — règles d'aménagement NON calibrées pour cette zone (là où elles le sont,
        # ex. UA Étang-Salé, elles passent par un contrôle vérifié et ne figurent plus ici).
        "regles_non_verifiees": _regles_non_verifiees(ref_scn.regles),
    }
    # ETUDE-AUDIT-FIX-1 LOT 1 (défaut 1) — verdict AFFICHÉ + réserves posés UNE fois sur le payload
    # (variantes), lus à l'identique par l'écran et le PDF. Fin des verdicts divergents à l'export.
    from .marche_etude import repere_vefa
    from .decision import bilan_assiette, reserve_sol
    reserve = reserve_sol(ref_scn.regles, t.aire_nette_m2)
    if (conv.rdc_activite and type_projet != "foyers"
            and (not getattr(ref_scn.capacite, "stationnement_local", None)
                 or any(not (v.get("programme", {}).get("rdc_activite") or {}).get("stationnement")
                        for v in _payload.get("variantes") or [] if not v.get("absente")))):
        _payload["reserve_activite"] = (
            "Le plan réserve le local. Les places indiquées concernent les logements seuls. "
            "Destination, accès et stationnement du local à vérifier avant de chiffrer.")
        _payload["capacite_maximale"] = None
        _payload["statut_global"] = "À compléter"
    comparaison = getattr(cotes, "comparaison", None)
    if comparaison:
        comparaison["rouge_m2"] = _payload["terrain"].get("ppr_rouge_m2") or 0
        if reserve:
            comparaison.update(maximum_reglementaire=None, capacite_terrain=None, hors_bleu=None)
        _payload["comparaison_terrain"] = comparaison
        if not reserve and comparaison["capacite_terrain"] is None:
            _payload["reserve_terrain"] = comparaison["motif"] + " Calcul du prix refusé pour le plan à plat."
            _payload["capacite_maximale"] = None
            _payload["statut_global"] = "À compléter"
    if reserve:
        _payload["reserve_sol"] = reserve
        _payload["capacite_geometrique"] = _payload.pop("capacite_maximale", None)
        _payload["capacite_maximale"] = None
        if not depassement and scenarios_pub and statut_global not in ("ne tient pas", "simulation impossible"):
            _payload["statut_global"] = "À compléter"
        for v in _payload.get("variantes") or []:
            if v.get("absente") or not t.aire_nette_m2:
                continue
            # La capacité publie des m² arrondis au dixième. Prendre le bord
            # défavorable de cet intervalle avant d'arrondir les taux.
            import math
            v["conditions_sol"] = {
                "ces_min_pct": math.ceil(1000 * (v["emprise_sol_m2"] + .05) / t.aire_nette_m2) / 10,
                "permeabilite_max_pct": math.floor(1000 * max(0, v["pleine_terre_m2"] - .05) / t.aire_nette_m2) / 10}

    if maximum and terrain is not None:
        from .enveloppe import estimer
        fond = cotes.fond if cotes.fond is not None else charger_relief(session, terrain)
        from .inondation_tri import lire, reduire
        tri = lire(session, terrain.assiette)
        _payload["enveloppe"] = estimer(terrain, regles, cv_programme, maximum, type_projet, fond, hyp,
                                        zones_tri=tri)
        if tri:
            # La simulation dessinée reste consultable pour diagnostic. Aucun prix
            # si le bâti ou le parking occupent un polygone écarté de l'estimation.
            _, note = reduire(terrain, tri)
            conflit = any(o.geom_world.intersection(g).area > 1e-6
                          for _, sc in paires for o in sc.scene.objets
                          if o.kind in ("batiment_emprise", "place", "place_ss", "sous_sol_emprise", "rampe", "allee", "acces")
                          and o.geom_world is not None for _,g in tri)
            if conflit:
                _payload["reserve_terrain"] = "Dessin en zone inondable TRI, hors prix. " + note
                _payload["capacite_maximale"] = None
                _payload["statut_global"] = "À compléter"
                if comparaison:
                    comparaison.update(capacite_terrain=None, avant_tri=True, motif=_payload["reserve_terrain"])
    _payload["terrain"]["bilan_assiette"] = bilan_assiette(_payload["terrain"])
    _payload["marche_vefa"] = repere_vefa(session, idus)
    annoter_verdicts_affiches(_payload)
    return _payload
