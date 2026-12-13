"""Tableau de capacité — TIRÉ de la géométrie dessinée (jamais l'inverse).

Surfaces MESURÉES séparément sur la géométrie (bâti, places, allées, accès, pleine terre, reste
non affecté) ; leur somme = l'assiette. m² par place = (places + allées + accès) / nb places.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Optional

from shapely.ops import unary_union

from .conventions import Conventions
from .geometrie import Scene
from .regles import ReglesZone


@dataclass
class Capacite:
    logements: int
    par_type: dict[str, int]
    niveaux: int
    sdp_m2: float
    shab_estimee_m2: float
    shab_par_type_m2: dict[str, float]
    # surfaces mesurées séparément (somme = assiette)
    bati_m2: float
    places_m2: float
    allees_m2: float
    acces_m2: float
    pleine_terre_m2: float
    reste_non_affecte_m2: float
    surface_stationnement_m2: float
    m2_par_place: Optional[float]
    emprise_sol_m2: float
    places: int
    places_imposees: Optional[int]
    distribution_niveaux: list[dict]
    mixite_applicable: Optional[bool]
    logements_aides_imposes: Optional[int]
    sdp_aidee_imposee_m2: Optional[float]
    duplex: Optional[dict] = None
    ratio_shab_sdp: Optional[float] = None
    ratio_shab_sdp_par_batiment: dict = field(default_factory=dict)
    details_places: dict = field(default_factory=dict)
    # PLU-CALIBRAGE-10 LOT D : la coursive extérieure OUVERTE n'est pas close et couverte → hors
    # surface de plancher (art. R111-22 c. urb.). On la MESURE quand même, pour transparence.
    coursive_m2: float = 0.0           # plancher de coursive ouverte (TOUS niveaux), HORS SDP
    noyau_m2: float = 0.0              # plancher des noyaux (TOUS niveaux), DANS la SDP
    noyaux_par_batiment: dict = field(default_factory=dict)   # ref -> {m2_par_niveau, niveaux, m2_total}
    # ETUDE-V6-2 (Lot 3) — stationnement en SOUS-SOL (niveau −1) : places enterrées + emprise du parking
    # enterré (confrontée à l'emprise réglementaire) + rampe au sol. "aerien" par défaut.
    stationnement_mode: str = "aerien"
    places_sous_sol: int = 0
    emprise_sous_sol_m2: float = 0.0
    rampe_m2: float = 0.0
    sur_dalle_m2: float = 0.0           # surface au-dessus du sous-sol (sur dalle) retranchée de la pleine terre
    # ETUDE-V6-4 (item 9) — plan du niveau −1 DESSINÉ : places tenant sur UN niveau enterré réel + nombre de
    # niveaux nécessaires pour loger toutes les places (terrain étroit ⇒ plusieurs niveaux).
    places_sous_sol_par_niveau: int = 0
    niveaux_sous_sol: int = 0
    places_niveau_moins1: int = 0
    places_niveau_moins2: int = 0
    # ETUDE-STATIONNEMENT-FIX-1 (LOT 1) — traçabilité de l'exigence appliquée AU PROGRAMME dessiné :
    # la formule retenue (la plus exigeante), la part visiteur, les conditions non modélisables à
    # vérifier, et si la règle COUVRE bien le programme (sinon « Non vérifié », jamais « Réussi »).
    places_imposees_residents: Optional[int] = None
    places_imposees_visiteurs: Optional[int] = None
    stationnement_local: Optional[str] = None
    stationnement_formule: Optional[str] = None
    stationnement_formules_ecartees: tuple = ()
    stationnement_conditions: tuple = ()
    stationnement_couvert: bool = True
    type_projet: str = "collectif"
    places_publiques_imposees: Optional[int] = None   # places PUBLIQUES exigées (hors parcelle, non dessinées)
    # ETUDE-REPRISE-4 (étape 10) — programme réel : logements aidés saisis, surface réservée en RDC.
    logements_sociaux: int = 0
    logements_retires_stationnement: int = 0   # étape 9 : retirés au dernier niveau, faute de places dessinées
    rdc_activite_m2: float = 0.0
    rdc_usage: Optional[str] = None


def _sdp_logement(conv: Conventions, type_logement: str) -> float:
    m = conv.modules.get(type_logement)
    return m.surface_m2 if m else 0.0


def _sdp_objet(o, conv: Conventions) -> float:
    """Surface de plancher d'un objet dessiné : un module compte SANS sa varangue (ouverte, comme la coursive,
    R111-22) ; un noyau compte entier. ETUDE-REPRISE-4 (étape 9)."""
    a = o.geom_local.area
    if o.kind == "module":
        return max(0.0, a - conv.varangue_module_m2(o.type_logement))
    return a


def paires_duplex(modules):
    """Associer une fois deux contours superposés de même type sur deux niveaux consécutifs."""
    from shapely import set_precision

    piles = {}
    for o in modules:
        if o.niveau is None or not o.ref or o.geom_local.is_empty:
            continue
        contour = set_precision(o.geom_local, 0.001).normalize()
        if contour.is_empty:
            continue
        cle = (o.ref, getattr(o, "type_logement", None), contour.wkb)
        piles.setdefault(cle, {}).setdefault(o.niveau, []).append(o)

    paires = []
    for niveaux in piles.values():
        dernier_haut = None
        for niveau, objets in sorted(niveaux.items()):
            suivants = niveaux.get(niveau + 1, [])
            if niveau != dernier_haut and len(objets) == 1 and len(suivants) == 1:
                paires.append((objets[0], suivants[0]))
                dernier_haut = niveau + 1
    return sorted(paires, key=lambda paire: (paire[0].niveau, *paire[0].geom_local.bounds, paire[0].ref))


def _affecter_duplex(modules, conv):
    specs = getattr(conv, "modules", {})
    if not any(spec.duplex for spec in specs.values()):
        return {}
    demi_modules = [o for o in modules if o.type_logement in specs and specs[o.type_logement].duplex]
    roles = {id(o): "sans_paire" for o in demi_modules}
    for bas, haut in paires_duplex(demi_modules):
        roles[id(bas)], roles[id(haut)] = "bas", "haut"
    return roles


def _logements_par_type(modules, conv: Conventions, roles=None) -> dict[str, int]:
    if roles is None:
        roles = _affecter_duplex(modules, conv)
    nombres = {}
    for o in modules:
        compte = roles.get(id(o)) in (None, "bas")
        nombres[o.type_logement] = nombres.get(o.type_logement, 0) + int(compte)
    return nombres


def _places_imposees(scene: Scene, conv: Conventions, regles: ReglesZone,
                     type_projet: str = "collectif"):
    """ETUDE-STATIONNEMENT-FIX-1 (LOT 1) — exigence du barème pour le PROGRAMME dessiné, destination lue
    dans le TYPE DE PROJET (plus de « collectif » codé en dur). Renvoie (places, detail, exigence).
    `places` = None si le barème n'est pas validé OU ne couvre pas le programme (→ « Non vérifié »,
    jamais « Réussi »)."""
    from types import SimpleNamespace

    from .regles import DESTINATION_PAR_PROJET
    bareme = regles.stationnement
    if not bareme.validee:
        return None, {}, None
    destination = DESTINATION_PAR_PROJET.get(type_projet, "collectif")
    # ETUDE-REPRISE-4 (étape 10) — libres et aidés dans la même étude : chaque logement relève de SA destination
    # (ligne « social » → règle du logement aidé). Un duplex compte pour UN logement.
    n_par_type = _logements_par_type(scene.of("module"), conv)
    groupes: dict[str, list] = {}
    detail: dict[str, tuple[int, Optional[float]]] = {}
    for t, m in conv.modules.items():
        n = n_par_type.get(t, 0)
        if n == 0:
            continue
        dest = "social" if getattr(m, "social", False) else destination
        unit = bareme.places_pour(pieces=m.pieces, sdp_m2=m.surface_m2, destination=dest)
        detail[t] = (n, unit)
        groupes.setdefault(dest, []).extend(SimpleNamespace(pieces=m.pieces, surface_m2=m.surface_m2)
                                            for _ in range(n))
    if not groupes:
        return 0, {}, None
    # Surface de plancher RÉELLE (modules + noyaux, parties closes et couvertes) pour les formules
    # « par tranche de m² de surface de plancher » — pas la seule somme nominale des logements.
    sdp_total = sum(_sdp_objet(o, conv) for o in scene.objets if o.kind in ("module", "noyau"))
    if len(groupes) == 1:
        (dest, mods), = groupes.items()
        ex = bareme.exiger(mods, destination=dest, sdp_total=sdp_total)
        if ex is None or not ex.couvert:
            # règle validée mais ne couvrant pas le programme dessiné → on ne force pas « Réussi ».
            return None, detail, ex
        from .activite import completer
        ex = completer(scene, conv, ex)
        return ex.places, detail, ex
    # plusieurs destinations : somme des exigences (SDP répartie au prorata des logements) — lecture prudente
    # (chaque part garde ses visiteurs et son arrondi).
    from dataclasses import replace as _rep
    n_tot = sum(len(v) for v in groupes.values())
    exs = []
    for dest, mods in groupes.items():
        ex = bareme.exiger(mods, destination=dest, sdp_total=sdp_total * len(mods) / n_tot)
        if ex is None or (not ex.couvert and not (bareme.verifier_cumul_aide and ex.details.get("reserve"))):
            return None, detail, ex
        exs.append((dest, ex))
    base = exs[0][1]
    tot = _rep(base, conditions=tuple(dict.fromkeys(c for _, e in exs for c in e.conditions)),
               places=sum(e.places for _d, e in exs),
               places_residents=sum(e.places_residents for _d, e in exs),
               places_visiteurs=sum(e.places_visiteurs for _d, e in exs),
               formule=" + ".join(f"{e.formule}" for _d, e in exs),
               places_publiques=sum(getattr(e, "places_publiques", 0) or 0 for _d, e in exs))
    if bareme.verifier_cumul_aide and "social" in groupes:
        motif = "Logements libres et aidés. L’assiette des visiteurs et l’arrondi du programme mixte restent à confirmer."
        return None, detail, _rep(tot, couvert=False, conditions=tot.conditions + (motif,))
    return tot.places, detail, tot


def _sol_sur_dalle(scene):
    """Intersection réelle du sol libre et de la projection des sous-sols, sans double compte."""
    dalles = [o.geom_local for o in scene.of("sous_sol_emprise")]
    libres = [o.geom_local for o in scene.of("espace_libre")]
    return unary_union(libres).intersection(unary_union(dalles)).area if dalles and libres else 0.0


def calculer(scene: Scene, conv: Conventions, regles: ReglesZone, terrain=None,
             type_projet: str = "collectif") -> Capacite:
    modules = scene.of("module")
    # ETUDE-REPRISE-3 (étape 7) — les combles ne sont pas un niveau droit (hauteur à l'égout).
    niveaux = (max((o.niveau for o in modules if not getattr(o, "comble", False)), default=-1) + 1)
    roles = _affecter_duplex(modules, conv)
    par_type = _logements_par_type(modules, conv, roles)
    attribues = [o for o in modules if roles.get(id(o)) != "sans_paire"] if roles else modules
    shab_par_type: dict[str, float] = {}
    for o in attribues:
        shab_par_type[o.type_logement] = shab_par_type.get(o.type_logement, 0.0) + \
            conv.shab_module_m2(o.type_logement, o.geom_local.area)

    # PLU-CALIBRAGE-10 LOT D : SDP = modules + noyaux (parties closes et couvertes). La coursive
    # extérieure OUVERTE n'entre PAS dans la surface de plancher (art. R111-22 c. urb.).
    # ETUDE-REPRISE-4 (étape 9) — la varangue d'un module, ouverte, n'est pas du plancher (même règle).
    sdp = sum(_sdp_objet(o, conv) for o in scene.objets if o.kind in ("module", "noyau"))
    coursive = sum(o.geom_local.area for o in scene.of("coursive"))
    shab = sum(shab_par_type.values())

    def aire(kind):
        gs = [o.geom_local for o in scene.of(kind)]
        return float(unary_union(gs).area) if gs else 0.0

    bati = aire("batiment_emprise")
    places_m2 = aire("place")
    allees_m2 = aire("allee")
    acces_m2 = aire("acces")
    rampe_dessinee_m2 = aire("rampe")          # polygone DESSINÉ (clippé à l'espace libre) — pour le bilan
    pleine_terre = aire("espace_libre")
    assiette = scene.assiette_local.area
    reste = assiette - (bati + places_m2 + allees_m2 + acces_m2 + rampe_dessinee_m2 + pleine_terre)
    if getattr(scene, "parking_rdc", False):
        projection = unary_union([o.geom_local for o in scene.of("batiment_emprise")])
        reste += sum(o.geom_local.intersection(projection).area for o in scene.objets
                     if o.kind in ("place", "allee", "acces"))
    stat = places_m2 + allees_m2 + acces_m2
    # ETUDE-V6-2 (Lot 3) — sous-sol : les places sont au niveau −1 (aucun objet « place » au sol) ; on lit
    # leur nombre et l'emprise enterrée dans scene.sous_sol. Le sol n'est PAS entamé par le parking.
    ss = scene.sous_sol
    mode_ss = bool(ss)
    # ETUDE-PRO-1 (essai 5) — en sous-sol, le complément AÉRIEN dessiné (places au sol) s'ajoute aux places
    # enterrées (T06 : l'architecte loge 14 places en sous-sol et 8 au sol).
    places = (ss["places"] + len(scene.of("place"))) if mode_ss else len(scene.of("place"))
    # ETUDE-V6-2 (Lot 3, correction) — la surface AU-DESSUS du sous-sol n'est JAMAIS de la pleine terre
    # (dalle sous le sol → non perméable). On RETRANCHE de la pleine terre la part de l'emprise enterrée
    # qui DÉBORDE le bâti (le reste est déjà sous le bâtiment, donc déjà non perméable). Le contrôle des
    # 30 % (UA 2.6) s'applique alors sur la pleine terre RÉELLE → l'emprise du sous-sol s'en trouve limitée.
    sur_dalle = 0.0
    if mode_ss:
        sur_dalle = min(pleine_terre, _sol_sur_dalle(scene))
        pleine_terre = pleine_terre - sur_dalle

    nette = getattr(terrain, "constructible", None)
    if nette is not None and nette.area < terrain.aire_dessin_m2 - 1e-8:
        libres = unary_union([o.geom_local for o in scene.of("espace_libre")])
        # Le scénario vide ne contient aucun espace libre. GEOS ne peut
        # déterminer la dimension de l’intersection d’une collection vide.
        if not libres.is_empty:
            libres = libres.intersection(scene.frame.to_local(nette))
        dalles = [o.geom_local for o in scene.of("sous_sol_emprise")]
        sur_dalle = libres.intersection(unary_union(dalles)).area if dalles and not libres.is_empty else 0.0
        pleine_terre = max(0.0, libres.area - sur_dalle)

    places_imp, details, exig = _places_imposees(scene, conv, regles, type_projet)

    # ratio SHAB / SDP par bâtiment (et global) : part habitable du plancher construit (SDP = modules
    # + noyaux, coursive ouverte exclue). Surface des NOYAUX exposée par niveau et par bâtiment.
    refs = sorted({o.ref for o in scene.objets if o.kind in ("module", "noyau", "coursive") and o.ref})
    ratio_bat = {}
    noyaux_bat: dict[str, dict] = {}
    for ref in refs:
        shab_ref = sum(conv.shab_module_m2(o.type_logement, o.geom_local.area) for o in attribues if o.ref == ref)
        sdp_ref = sum(_sdp_objet(o, conv) for o in scene.objets
                      if o.kind in ("module", "noyau") and o.ref == ref)
        if sdp_ref > 0:
            ratio_bat[ref] = round(shab_ref / sdp_ref, 3)
        noy_ref = [o for o in scene.of("noyau") if o.ref == ref]
        niv_ref = sorted({o.niveau for o in noy_ref})
        if noy_ref and niv_ref:
            m2_niv = round(sum(o.geom_local.area for o in noy_ref if o.niveau == niv_ref[0]), 1)
            noyaux_bat[ref] = {"m2_par_niveau": m2_niv, "niveaux": len(niv_ref),
                               "m2_total": round(sum(o.geom_local.area for o in noy_ref), 1)}
    ratio_global = round(shab / sdp, 3) if sdp > 0 else None

    distribution = []
    # ETUDE-REPRISE-3 (étape 7) — les COMBLES forment une ligne de la répartition (« combles »), sans compter
    # comme un niveau droit : la somme imprimée des logements reste égale au total.
    _niv_comble = sorted({o.niveau for o in modules if getattr(o, "comble", False)})
    for n in list(range(niveaux)) + [c for c in _niv_comble if c >= niveaux]:
        mods_n = [o for o in modules if o.niveau == n]
        pt = {}
        for o in mods_n:
            if roles.get(id(o)) in (None, "bas"):
                pt[o.type_logement] = pt.get(o.type_logement, 0) + 1
        sdp_n = sum(_sdp_objet(o, conv) for o in scene.objets
                    if o.kind in ("module", "noyau") and o.niveau == n)
        noyau_n = sum(o.geom_local.area for o in scene.of("noyau") if o.niveau == n)
        coursive_n = sum(o.geom_local.area for o in scene.of("coursive") if o.niveau == n)
        distribution.append({"niveau": n, "par_type": pt, "sdp_m2": round(sdp_n, 1),
                             "noyau_m2": round(noyau_n, 1), "coursive_m2": round(coursive_n, 1),
                             **({"duplex_hauts": sum(roles.get(id(o)) == "haut" for o in mods_n),
                                 "duplex_sans_paire": sum(roles.get(id(o)) == "sans_paire" for o in mods_n)}
                                if roles else {}),
                             **({"combles": True} if n >= niveaux else {})})

    # mixité : applicable si seuil en SDP franchi, OU seuil en nombre de logements franchi, OU
    # quota validé sans seuil (s'applique à tout). Quota appliqué à la SDP d'habitation.
    mix = regles.mixite
    mix_app = aides = sdp_aidee = None
    if mix.validee and mix.quota_pct is not None:
        if mix.seuil_m2 is not None:
            mix_app = sdp > mix.seuil_m2
        elif mix.seuil_logements is not None:
            mix_app = sum(par_type.values()) >= mix.seuil_logements
        else:
            mix_app = True
        if mix_app:
            sdp_aidee = sdp * mix.quota_pct / 100.0
            aides = math.ceil(sum(par_type.values()) * mix.quota_pct / 100.0)
        else:
            sdp_aidee, aides = 0.0, 0

    _rdc = scene.of("rdc_activite")
    return Capacite(
        logements=sum(par_type.values()), par_type=par_type, niveaux=niveaux,
        sdp_m2=round(sdp, 1), shab_estimee_m2=round(shab, 1),
        shab_par_type_m2={k: round(v, 1) for k, v in shab_par_type.items()},
        bati_m2=round(bati, 1), places_m2=round(places_m2, 1), allees_m2=round(allees_m2, 1),
        acces_m2=round(acces_m2, 1), pleine_terre_m2=round(pleine_terre, 1),
        reste_non_affecte_m2=round(reste, 1), surface_stationnement_m2=round(stat, 1),
        m2_par_place=(round(stat / places, 1) if places else None),
        emprise_sol_m2=round(bati, 1), places=places, places_imposees=places_imp,
        distribution_niveaux=distribution,
        duplex=({"apparies": sum(r == "bas" for r in roles.values()),
                 "demi_modules_sans_paire": sum(r == "sans_paire" for r in roles.values()),
                 "varangues_sans_paire_m2": round(sum(conv.varangue_module_m2(o.type_logement)
                                                     for o in modules if roles.get(id(o)) == "sans_paire"), 1),
                 "surface_sans_paire_m2": round(sum(conv.shab_module_m2(o.type_logement, o.geom_local.area)
                                                    for o in modules if roles.get(id(o)) == "sans_paire"), 1)}
                if roles else None),
        mixite_applicable=mix_app, logements_aides_imposes=aides,
        sdp_aidee_imposee_m2=(round(sdp_aidee, 1) if sdp_aidee is not None else None),
        ratio_shab_sdp=ratio_global, ratio_shab_sdp_par_batiment=ratio_bat,
        details_places={k: {"nb": v[0], "places_unitaires": v[1]} for k, v in details.items()},
        coursive_m2=round(coursive, 1),
        noyau_m2=round(sum(o.geom_local.area for o in scene.of("noyau")), 1),
        noyaux_par_batiment=noyaux_bat,
        stationnement_mode=("sous_sol" if mode_ss else "rdc" if getattr(scene, "parking_rdc", False) else "aerien"),
        places_sous_sol=(ss["places"] if mode_ss else 0),
        emprise_sous_sol_m2=(ss["emprise_m2"] if mode_ss else 0.0),
        rampe_m2=(ss.get("rampe_m2", 0.0) if mode_ss else 0.0),   # surface RÉELLE de la rampe (non clippée)
        sur_dalle_m2=round(sur_dalle, 1),
        places_sous_sol_par_niveau=(ss.get("places_par_niveau", 0) if mode_ss else 0),
        niveaux_sous_sol=(ss.get("niveaux_sous_sol", 0) if mode_ss else 0),
        places_niveau_moins1=(ss.get("places_niveau_moins1", 0) if mode_ss else 0),
        places_niveau_moins2=(ss.get("places_niveau_moins2", 0) if mode_ss else 0),
        places_imposees_residents=(exig.places_residents if exig and not exig.details.get("arrondi_incertain") else None),
        places_imposees_visiteurs=(exig.places_visiteurs if exig and not exig.details.get("arrondi_incertain") else None),
        stationnement_local=exig.details.get("local") if exig else None,
        stationnement_formule=(exig.formule if exig is not None else None),
        stationnement_formules_ecartees=(exig.formules_ecartees if exig is not None else ()),
        stationnement_conditions=(exig.conditions if exig is not None else ()),
        stationnement_couvert=(exig.couvert if exig is not None else True),
        type_projet=type_projet,
        places_publiques_imposees=(exig.places_publiques if exig and not exig.details.get("publiques_incertaines") else None),
        logements_retires_stationnement=int(getattr(scene, "logements_retires_stationnement", 0) or 0),
        logements_sociaux=sum(n for t, n in par_type.items() if getattr(conv.modules.get(t), "social", False)),
        rdc_activite_m2=round(sum(o.geom_local.area for o in _rdc), 6 if exig and exig.details.get("local") else 1),
        rdc_usage=((conv.rdc_activite or {}).get("usage") if _rdc else None),
    )
