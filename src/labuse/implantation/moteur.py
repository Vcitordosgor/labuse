"""Moteur d'implantation — recherche déterministe du meilleur scénario.

Parcours ORDONNÉ de longueurs, orientations, bâtiments simples ou doubles et niveaux. Pour chaque
candidat : on dessine la géométrie, on en TIRE la capacité, on pose le stationnement minimal imposé,
on vérifie la géométrie et les contrôles réglementaires. On garde le meilleur candidat FAISABLE
(tous contrôles durs Réussi + géométrie valide), en PRÉFÉRANT un scénario « exploitable » (un seul
bâtiment, sans PPR bleue sur le bâti) à un « à compléter », puis à capacité maximale. Déterministe.

Aucun réglage par terrain : la zone, les règles et les contraintes viennent des données.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from itertools import chain, islice, product
from typing import Optional

from . import capacite as cap_mod
from . import controles as ctrl_mod
from . import regles as regles_mod
from . import terrain as terrain_mod
from .conventions import Conventions, charger as charger_conventions
from .geometrie import (ajuster_facades, etendue_libre, poser_aile, poser_dans_morceau,  # ETUDE-REPRISE-2 (étape 4)
                        poser_combles, reserver_rdc,                       # ETUDE-REPRISE-3 (étape 7) · 4 (étape 10)
                        _meilleure_bande,                                  # ETUDE-REPRISE-3 (étape 5)
                        _entrelacer_counts, Frame, Scene, poser_barre, poser_espaces_libres,
                        poser_sous_sol, poser_stationnement, raccorder_acces_voie, scene_depuis)

IDUS_ETANG_SALE = ["97404000AW0099", "97404000AW0451", "97404000AW0624", "97404000AW0625"]
IDUS_SAINT_ANDRE = ["97409000AX0255", "97409000AX0256"]
IDUS_SAINT_DENIS = ["97411000DL0247", "97411000DL0248"]

_NIVEAUX = [1, 2, 3, 4, 5, 6]   # FAISA-REGLES-1 (D-005) — on essaie AUSSI R+0 (niveau unique) : une zone
                                # plafonnée sous 6 m peut autoriser un rez-de-chaussée.
_FRACTIONS = [round(1.0 - 0.05 * k, 2) for k in range(0, 15)]   # 1.00 .. 0.30
# FAISA-REGLES-1 (D-003/E-057) — grille GROSSIÈRE pour les grandes assiettes (> _SEUIL_GRANDE_M2) : pas de
# fraction 0,10 au lieu de 0,05 → moitié moins de candidats, pour tenir la borne de temps sans 503. La grille
# reste ORDONNÉE (grande fraction d'abord = capacité maximale en tête), et un budget de temps (cf. _rechercher)
# borne toujours la recherche.
_FRACTIONS_GROSSIERES = [round(1.0 - 0.10 * k, 2) for k in range(0, 8)]   # 1.00 .. 0.30 par 0,10
_SEUIL_GRANDE_M2 = 5000.0
_IMPLANTATIONS = (("barre", 0), ("barre", 90), ("barre", 180), ("barre", 270), ("deux_barres", 0),
                  ("barres_paralleles", 0), ("barres_paralleles", 180))
# ETUDE-REPRISE-2 (étape 4) — COMPOSITIONS : formes à plusieurs ailes ou bâtiments (L, U, plots autour d'un
# cœur d'îlot, trois barres ou plus), examinées dans un 2ᵉ passage À BUDGET PROPRE (nombre de candidats fixe,
# déterministe) après la grille d'origine : la grille d'origine et ses chiffres restent identiques, les
# compositions ne peuvent qu'AJOUTER des implantations faisables.
_COMPOSITIONS = (("en_L", 0), ("en_L", 180), ("en_U", 0), ("en_U", 180), ("plots", 0), ("barres_multiples", 0))
_FRACTIONS_COMPOSITIONS = (1.0, 0.8)
_BUDGET_COMPOSITIONS = 48
# Nombre de meilleurs candidats d'origine rejoués AVEC les autres morceaux constructibles du terrain.
_REJEU_MORCEAUX = 6
# ETUDE-FORMES-2 (point 2) — meilleures implantations rejouées à chaque profondeur d'essai (en plus des compositions).
_REJEU_PROFONDEUR = 3


@dataclass
class Candidat:
    forme: str
    niveaux: int
    fraction: float
    faisable: bool
    statut: str
    logements: int
    shab_m2: float
    places: int
    places_imposees: Optional[int]
    motif: str = ""
    # ETUDE-V6-2 (Lot 2) — faisable SI l'on IGNORE le contrôle de stationnement (tous les autres
    # contrôles durs + géométrie passent). Sert à prouver, SANS 2ᵉ recherche, l'impact du stationnement
    # sur la capacité (contrefactuel « sans places »).
    faisable_sans_stationnement: bool = False
    # Quantités du programme retrouvé par type dans les essais à noyau partagé.
    programme_avant_parking: Optional[int] = None
    programme_apres_controles: Optional[int] = None



@dataclass
class Scenario:
    terrain: terrain_mod.Terrain
    conventions: Conventions
    regles: regles_mod.ReglesZone
    scene: Scene
    capacite: cap_mod.Capacite
    controles: list
    checks_geo: list
    statut: str
    forme: str
    niveaux: int
    objectif: str
    candidats: list[Candidat] = field(default_factory=list)
    note_limites: Optional[str] = None


def _construire(forme: str, scene: Scene, conv: Conventions, *, niveaux: int, fraction: float,
                repartition: Optional[list[str]] = None, distance_min_m: float = 0.0,
                morceaux: bool = False) -> int:
    """Pose la forme dans la zone (plus grand morceau). ETUDE-REPRISE-2 (étape 4) — `morceaux` : pose AUSSI une
    barre dans chaque autre morceau constructible, à la distance entre bâtiments du règlement (ou de convention)."""
    n = _construire_forme(forme, scene, conv, niveaux=niveaux, fraction=fraction, repartition=repartition,
                          distance_min_m=distance_min_m)
    if n > 0 and morceaux and scene.morceaux_local:
        n += _construire_morceaux(scene, conv, niveaux=niveaux, repartition=repartition or conv.repartition_equilibre,
                                  ecart_m=max(conv.retrait_inter_barre_m, distance_min_m))
    return n


def _construire_morceaux(scene: Scene, conv: Conventions, *, niveaux: int, repartition: list[str],
                         ecart_m: float) -> int:
    from shapely.ops import unary_union as _uu
    total = 0
    for i, part in enumerate(sorted(scene.morceaux_local, key=lambda g: g.area, reverse=True)):
        bati = _uu([o.geom_local for o in scene.of("batiment_emprise")])
        libre = part.difference(bati.buffer(ecart_m)) if not bati.is_empty else part
        if libre.is_empty:
            continue
        libre = max(getattr(libre, "geoms", [libre]), key=lambda g: g.area)
        if libre.area < 60.0:
            continue
        total += poser_dans_morceau(scene, conv, libre, repartition=repartition, niveaux=niveaux, ref=f"M{i + 1}")
    return total


def _composer_fragments(scene: Scene, conv: Conventions, *, niveaux: int,
                        repartition: list[str], ecart_m: float, maximum: int) -> int:
    """Compose plusieurs volumes dans les vides restants, sans traverser les exclusions.

    Chaque volume conserve ses modules, noyaux et coursives. Les bâtiments déjà
    placés sont soustraits avec leur distance réglementaire avant chaque essai.
    Les contraintes globales (parking compris) restent évaluées par _evaluer.
    """
    from copy import copy
    from shapely.ops import unary_union
    zone = unary_union([scene.zone_local, *scene.morceaux_local])
    total = 0
    for i in range(maximum):
        bati = unary_union([o.geom_local for o in scene.of("batiment_emprise")])
        libre = zone.difference(bati.buffer(ecart_m)) if not bati.is_empty else zone
        parts = sorted((g for g in getattr(libre, "geoms", [libre])
                        if g.geom_type == "Polygon" and g.area >= 60),
                       key=lambda g: (-g.area, g.bounds))
        meilleur = None
        for part in parts:
            essai = copy(scene)
            essai.objets = []
            n = poser_dans_morceau(essai, conv, part, repartition=repartition,
                                  niveaux=niveaux, ref=f"C{i + 1}")
            if n and (meilleur is None or n > meilleur[0]):
                meilleur = (n, essai.objets)
            if maximum >= 5:
                # Une aile accolée partage la référence du bâtiment : elle ne
                # consomme pas artificiellement un retrait entre ses deux bras.
                for forme in ("en_L", "en_U"):
                    aile = copy(scene)
                    aile.objets = []
                    aile.zone_local = part
                    aile.morceaux_local = []
                    k = _construire_forme(forme, aile, conv, niveaux=niveaux,
                                         fraction=1.0, repartition=repartition,
                                         distance_min_m=ecart_m)
                    if k and (meilleur is None or k > meilleur[0]):
                        for objet in aile.objets:
                            objet.ref = f"C{i + 1}"
                        meilleur = (k, aile.objets)
        if meilleur is None:
            break
        total += meilleur[0]
        scene.objets.extend(meilleur[1])
    return total


def _aile_vers_cour(scene: Scene, conv: Conventions, emprise, *, cote: str, fraction: float,
                    repartition: list[str], niveaux: int, ref: str) -> int:
    """Aile perpendiculaire accrochée à l'extrémité `cote` (« debut »/« fin » de x) de la barre `emprise`,
    dirigée vers l'intérieur de la zone (côté opposé à celui où la barre est plaquée)."""
    D = conv.profondeur_m
    bx0, by0, bx1, by1 = emprise.bounds
    zy0, zy1 = scene.zone_local.bounds[1], scene.zone_local.bounds[3]
    vers_bas = (by0 + by1) / 2.0 > (zy0 + zy1) / 2.0
    xa, xb = (bx1 - D, bx1) if cote == "fin" else (bx0, bx0 + D)
    y_dep = by0 if vers_bas else by1
    Lmax = etendue_libre(scene.zone_local, xa, xb, y_dep, -1 if vers_bas else 1)
    Lw = Lmax * fraction
    if Lw < 8.0:
        return 0
    r = (xa, y_dep - Lw, xb, y_dep) if vers_bas else (xa, y_dep, xb, y_dep + Lw)
    # coursive côté cour (intérieur du L/U) ; pavage accroché à la barre
    return poser_aile(scene, conv, rect_xy=r, axe="y", coursive_min=(cote == "fin"), repartition=repartition,
                      niveaux=niveaux, ref=ref, ancre_fin=vers_bas)


def _construire_forme(forme: str, scene: Scene, conv: Conventions, *, niveaux: int, fraction: float,
                      repartition: Optional[list[str]] = None, distance_min_m: float = 0.0) -> int:
    zx0, _zy0, zx1, _zy1 = scene.zone_local.bounds
    L = zx1 - zx0
    x_end = zx0 + fraction * L
    rep = repartition or conv.repartition_equilibre
    ecart = max(conv.retrait_inter_barre_m, distance_min_m)
    if forme == "composition_fragments":
        return _composer_fragments(scene, conv, niveaux=niveaux, repartition=rep,
                                    ecart_m=ecart, maximum=3 if fraction < 1 else 5)
    if forme in ("en_L", "en_U"):
        # ETUDE-REPRISE-2 (étape 4) — barre plaquée (comme « barre ») + aile(s) perpendiculaire(s) contiguë(s) vers
        # la cour : UN bâtiment (même `ref`). En U, les deux ailes se font face : la cour garde au moins la
        # distance entre bâtiments du règlement (ou de convention).
        n0 = poser_barre(scene, conv, x_start=zx0, x_end=zx1, repartition=rep, niveaux=niveaux, ref="B")
        if not n0:
            return 0
        emp = scene.of("batiment_emprise")[-1].geom_local
        if forme == "en_U":
            bx0, _by0, bx1, _by1 = emp.bounds
            if (bx1 - bx0) - 2 * conv.profondeur_m < ecart - 1e-9:
                return 0
        cotes = ("fin",) if forme == "en_L" else ("debut", "fin")
        ailes = [_aile_vers_cour(scene, conv, emp, cote=c, fraction=fraction, repartition=rep,
                                 niveaux=niveaux, ref="B") for c in cotes]
        return n0 + sum(ailes) if all(ailes) else 0
    if forme == "traversante":
        # ETUDE-REPRISE-3 (étape 5) — barre D'UNE LIMITE MITOYENNE À L'AUTRE : la bande occupe TOUTE la longueur
        # de la zone (les deux bouts touchent les limites posées en mitoyenneté) ; le reliquat du pavage des
        # logements devient de la circulation (palier, local), jamais du logement.
        _, bas, _, haut = scene.zone_local.bounds
        plaquer_bas = not scene.voie_bas
        b = _meilleure_bande(scene.zone_local, bas, haut, conv.profondeur_m, zx0, zx1, plaquer_bas=plaquer_bas)
        if b is None:
            return 0
        x0, x1, yb0, yb1 = b
        # ETUDE-REPRISE-4 (étape 11) — « d'une limite à l'autre » = les deux bouts TOUCHENT les deux limites posées
        # en mitoyenneté (≤ 0,6 m), pas les bords de la boîte englobante de la zone : sur une zone non
        # rectangulaire (coin d'accès, côté découpé entre plusieurs voisins — DH 232), la barre était toujours
        # refusée. Sans limites connues (scène de test), on garde l'ancienne condition.
        _t = scene.__dict__.get("terrain_etude")
        _mit = tuple(getattr(_t, "mitoyennes", ()) or ()) if _t is not None else ()
        if len(_mit) >= 2:
            from shapely.geometry import box as _box
            # Le balayage au pas de 25 cm laisse jusqu’à un pas vide à
            # chaque bout. Étendre uniquement les rectangles entièrement
            # couverts par la zone réelle, en respectant les trous.
            for gauche in (True, False):
                lo, hi = 0.0, 0.25
                for _ in range(12):
                    ajout = (lo + hi) / 2
                    rect = _box(x0 - ajout if gauche else x0, yb0,
                                x1 if gauche else x1 + ajout, yb1)
                    if scene.zone_local.covers(rect):
                        lo = ajout
                    else:
                        hi = ajout
                if gauche:
                    x0 -= lo
                else:
                    x1 += lo
            _r = _box(x0, yb0, x1, yb1)
            _lims = [scene.frame.to_local(_t.autres_edges[i]) for i in _mit[:2]]
            if not all(_r.distance(g) <= 0.6 + conv.inset_zone_m for g in _lims):
                return 0
        elif (x1 - x0) < (zx1 - zx0) - 0.6:
            return 0
        return poser_aile(scene, conv, rect_xy=(x0, yb0, x1, yb1), axe="x", coursive_min=scene.voie_bas,
                          repartition=rep, niveaux=niveaux, ref="B", remplir=True)
    if forme == "deux_barres_limites":
        # ETUDE-REPRISE-3 (étape 6) — DEUX barres, chacune COLLÉE à l'une des deux limites mitoyennes face à
        # face (parallèles à x dans ce repère), autour d'une COUR qui garde au moins la distance entre
        # bâtiments du règlement (ou de convention). Coursives côté cour.
        _, bas, _, haut = scene.zone_local.bounds
        D = conv.profondeur_m
        if (haut - bas) - 2 * D < ecart - 1e-9:
            return 0
        poses = []
        for ref, (y0, y1), cours_bas in (("B1", (bas, bas + D), False), ("B2", (haut - D, haut), True)):
            b = _meilleure_bande(scene.zone_local, y0, y1, D, zx0, x_end, plaquer_bas=True)
            if b is None:
                return 0
            xa, xb, yb0, yb1 = b
            poses.append(poser_aile(scene, conv, rect_xy=(xa, yb0, xb, yb1), axe="x", coursive_min=cours_bas,
                                    repartition=rep, niveaux=niveaux, ref=ref))
        return sum(poses) if all(poses) else 0
    if forme == "plots":
        # ETUDE-REPRISE-2 (étape 4) — PLOTS autour d'un cœur d'îlot : courts bâtiments (un noyau + 4 logements
        # de la répartition) sur une ou deux rangées, espacés de la distance entre bâtiments.
        _, bas, _, haut = scene.zone_local.bounds
        D = conv.profondeur_m
        P = conv.largeur_noyau_m() + sum(conv.largeur_module(t) for t in (rep * 4)[:4])
        rangs = ([(bas, haut)] if (haut - bas) < 2 * D + ecart
                 else [(bas, (bas + haut) / 2 - ecart / 2), ((bas + haut) / 2 + ecart / 2, haut)])
        total, k = 0, 0
        for lo, hi in rangs:
            x = zx0
            while x + 8.0 <= x_end:
                m = poser_barre(scene, conv, x_start=x, x_end=min(x + P, x_end), repartition=rep,
                                niveaux=niveaux, ref=f"P{k + 1}", intervalle_y=(lo, hi))
                if m:
                    total += m
                    k += 1
                    x = scene.of("batiment_emprise")[-1].geom_local.bounds[2] + ecart
                else:
                    x += 2.0
        return total if k >= 3 else 0
    if forme == "barres_multiples":
        # ETUDE-REPRISE-2 (étape 4) — TROIS barres parallèles ou plus, espacées de la distance entre bâtiments.
        _, bas, _, haut = scene.zone_local.bounds
        D = conv.profondeur_m
        nb = int(((haut - bas) + ecart) // (D + ecart))
        if nb < 3:
            return 0
        h = ((haut - bas) - (nb - 1) * ecart) / nb
        poses = [poser_barre(scene, conv, x_start=zx0, x_end=x_end, repartition=rep, niveaux=niveaux,
                             ref=f"B{k + 1}", intervalle_y=(bas + k * (h + ecart), bas + k * (h + ecart) + h))
                 for k in range(nb)]
        return sum(poses) if sum(1 for p in poses if p) >= 3 else 0
    if forme == "barre":
        return poser_barre(scene, conv, x_start=zx0, x_end=x_end, repartition=rep, niveaux=niveaux, ref="B")
    if forme == "deux_barres":
        gap = max(conv.retrait_inter_barre_m, distance_min_m)
        xm = (zx0 + x_end) / 2.0
        n1 = poser_barre(scene, conv, x_start=zx0, x_end=xm - gap / 2.0, repartition=rep, niveaux=niveaux, ref="B1")
        n2 = poser_barre(scene, conv, x_start=xm + gap / 2.0, x_end=x_end, repartition=rep, niveaux=niveaux, ref="B2")
        return n1 + n2 if n1 and n2 else 0
    if forme == "barres_paralleles":
        _, bas, _, haut = scene.zone_local.bounds
        milieu = (bas + haut) / 2
        demi_retrait = max(conv.retrait_inter_barre_m, distance_min_m) / 2
        nombres = [poser_barre(scene, conv, x_start=zx0, x_end=x_end, repartition=rep,
                               niveaux=niveaux, ref=ref, intervalle_y=bande)
                   for ref, bande in (("B1", (bas, milieu - demi_retrait)),
                                      ("B2", (milieu + demi_retrait, haut)))]
        return sum(nombres) if all(nombres) else 0

    return 0


def retirer_pour_stationnement(scene, conv, regles, type_projet: str, places_dessinees: int,
                               repartition: Optional[list] = None) -> int:
    """ETUDE-REPRISE-4 (étape 9) — retire des modules du niveau le plus haut (combles d'abord), un à un, tant que
    les places imposées dépassent les places DESSINÉES (> 0). Le module retiré est du type le plus EN SURPLUS par
    rapport à la répartition demandée (la composition du programme est préservée), puis le plus au bout de la
    barre. Jamais au rez-de-chaussée (il pave le plan de sol) : s'il ne reste que lui, le plan échoue comme avant.
    Renvoie le nombre de logements retirés."""
    from collections import Counter
    if places_dessinees <= 0:
        return 0
    cible = Counter(repartition or [])
    tot_c = sum(cible.values())
    modules_avant = scene.of("module")
    while True:
        imp, _det, _e = cap_mod._places_imposees(scene, conv, regles, type_projet)
        mods = scene.of("module")
        # jamais au rez-de-chaussée : il pave le plan de sol sous l'emprise dessinée (un trou y serait faux)
        etages = [o for o in mods if getattr(o, "comble", False) or (o.niveau or 0) >= 1]
        if imp is None or imp <= places_dessinees or not etages:
            break
        haut = max((bool(getattr(o, "comble", False)), o.niveau or 0) for o in etages)
        cand = [o for o in etages if (bool(getattr(o, "comble", False)), o.niveau or 0) == haut]
        # ETUDE-REPRISE-6 — d'abord le type qui LIBÈRE LE PLUS DE PLACES (moins de logements perdus pour servir le
        # stationnement), puis le plus en surplus de composition. Mesuré sur AW 8 : un surplus au millième faisait
        # retirer un T2 (1 place) avant un T3 (1,5) → 17 au lieu de 18.
        _unite = {t: float(u) for t, (_n, u) in (_det or {}).items() if u is not None}
        cpt = Counter(o.type_logement for o in mods)
        n = len(mods)
        surplus = ({t: cpt[t] / n - cible.get(t, 0) / tot_c for t in cpt} if tot_c else {})
        t_max = max((o.type_logement for o in cand),
                    key=lambda t: (_unite.get(t, 0.0), surplus.get(t, 0.0), t))
        cand = [o for o in cand if o.type_logement == t_max]
        dernier = max(cand, key=lambda o: (o.geom_local.bounds[0], o.geom_local.bounds[1]))
        scene.objets.remove(dernier)
    # circulations d'un niveau devenu vide (même bâtiment) : retirées aussi
    occupes = {(o.ref, o.niveau, bool(getattr(o, "comble", False))) for o in scene.objets
               if o.kind in ("module", "rdc_activite")}
    for o in [o for o in scene.objets if o.kind in ("noyau", "coursive")]:
        if (o.ref, o.niveau, bool(getattr(o, "comble", False))) not in occupes:
            # Un étage sans logement peut encore porter l'escalier vers un étage
            # occupé : l'allocation par étage ne doit jamais couper cette desserte.
            dessert_plus_haut = any(ref == o.ref and (niv or 0) > (o.niveau or 0)
                                   for ref, niv, _ in occupes)
            if not dessert_plus_haut:
                scene.objets.remove(o)
    modules_apres = scene.of("module")
    retraits = len(modules_avant) - len(modules_apres)
    if retraits and any(m.duplex for m in getattr(conv, "modules", {}).values()):
        logements_avant = sum(cap_mod._logements_par_type(modules_avant, conv).values())
        logements_apres = sum(cap_mod._logements_par_type(modules_apres, conv).values())
        return logements_avant - logements_apres
    return retraits


def _evaluer(terrain, frame, conv, regles, forme, niveaux, fraction, repartition=None,
             stationnement_mode="aerien", niveaux_sous_sol=1, type_projet="collectif", maximum=None,
             morceaux=False, combles=False, scene_preparee=None):
    # ETUDE-FORMES-3 (point 3) — distance porte la plus éloignée → escalier selon la FAMILLE (arrêté du 31/01/1986) :
    # au-delà de R+3 (combles comptés), 3ᵉ famille → coursive à l'air libre de 25 m au plus par escalier (art. 30).
    # 2ᵉ famille : rien d'établi, convention inchangée. Voir `incendie.py`.
    from .incendie import conv_pour_famille
    if combles and maximum:
        from .combles import applicable
        if applicable(regles):
            return None, Candidat(forme, niveaux, fraction, False, "—", 0, 0., 0, None,
                                  "Combles étudiés sur le plan calé sur le relief")
    conv = conv_pour_famille(conv, niveaux + (1 if combles else 0))
    # hauteur : nb de niveaux borné par la hauteur réglementaire. FAISA-REGLES-1 (E-059) — on compare la
    # hauteur RÉELLE du projet (rez + étages, toiture comptée si la règle se mesure au faîtage), pas le seul
    # niveaux × étage.
    r = regles.hauteur_plafond
    if r.validee and r.valeur is not None:
        _h_proj, _b, _e = ctrl_mod.hauteur_projet_m(conv, regles, niveaux)
        if _h_proj > r.valeur + 1e-9:
            return None, Candidat(forme, niveaux, fraction, False, "—", 0, 0.0, 0, None, "dépasse la hauteur")
    # ETUDE-REPRISE-1 (étape 2) — zone d'implantation SELON LA HAUTEUR (prospect chiffré) et la variante de
    # mitoyenneté : recalculée par la même chaîne que le terrain, mise en cache par (niveaux, limites).
    if getattr(regles, "prospect_chiffre", None) or getattr(terrain, "mitoyennes", ()):
        _H = ctrl_mod.sommet_m(conv, niveaux)
        _cache = terrain.__dict__.setdefault("_zones_hauteur", {})
        _cle = (niveaux, tuple(getattr(terrain, "mitoyennes", ()) or ()))
        if _cle not in _cache:
            _rv, _ra = reculs_pour_hauteur(terrain, regles, _H)
            _cache[_cle] = (terrain_mod.zone_pour(terrain, recul_voie_m=_rv, reculs_autres=_ra),
                            terrain_mod.morceaux_pour(terrain, recul_voie_m=_rv, reculs_autres=_ra))
        _z, _morx = _cache[_cle]
        if _z is None or _z.is_empty or _z.area < 60:
            return None, Candidat(forme, niveaux, fraction, False, "—", 0, 0.0, 0, None,
                                  "zone trop étroite à cette hauteur (prospect)")
        terrain = replace(terrain, zone_implantation=_z, aire_zone_m2=float(_z.area), zone_morceaux=_morx)
    scene = scene_depuis(terrain, frame)
    scene.__dict__["terrain_etude"] = terrain
    scene.chercher_etroit = bool(maximum and forme == "barre")
    if len(getattr(terrain, "mitoyennes", ()) or ()) == 2 and forme == "barre":
        from .geometrie import alignement_brise
        scene.alignement_brise = alignement_brise(*(terrain.autres_edges[i] for i in terrain.mitoyennes))
    _mit = tuple(getattr(terrain, "mitoyennes", ()) or ())
    if _mit and forme not in ("traversante", "deux_barres_limites"):   # étapes 5-6 : position propre
        # variante EN LIMITE : la barre est plaquée contre la limite mitoyenne (et non à l'opposé de la voie).
        _ey = frame.to_local(terrain.autres_edges[_mit[0]]).centroid.y
        _zy0, _zy1 = scene.zone_local.bounds[1], scene.zone_local.bounds[3]
        scene.plaquer_bas_force = _ey < (_zy0 + _zy1) / 2.0
    distance_min_m = 0.0
    dc = regles.distance_constructions
    # ETUDE-REPRISE-2 (étape 4) — une barre + bâtiments dans les autres morceaux = plusieurs bâtiments.
    if (forme != "barre" or morceaux) and dc.est_chiffrable:
        distance_min_m = ctrl_mod.distance_requise(dc, niveaux, conv)[0]
    if scene_preparee is None:
        n_mod = _construire(forme, scene, conv, niveaux=niveaux, fraction=fraction,
                            repartition=repartition, distance_min_m=distance_min_m, morceaux=morceaux)
    else:
        scene = scene_preparee
        n_mod = len(scene.of("module"))
    if n_mod <= 0:
        motif = "configuration sans bâtiment complet" if forme != "barre" else "aucun module implantable"
        return None, Candidat(forme, niveaux, fraction, False, "—", 0, 0.0, 0, None, motif)
    def _finir(scene, complement=True, decaler=True, mixte=False, part_sol=0.):
        # Une scène reconstruite pour la répartition exacte garde ses retraits et sa mitoyenneté.
        scene.terrain_etude = terrain
        ajuster_facades(scene, terrain)
        # ETUDE-REPRISE-4 (étape 10) — commerce / local commun en rez-de-chaussée, sur choix du client.
        if getattr(conv, "rdc_activite", None):
            reserve = reserver_rdc(scene, conv)
            if reserve + 1e-6 < conv.rdc_activite["surface_m2"]:
                return None, Candidat(forme, niveaux, fraction, False, "—", 0, 0., 0, None,
                                      "surface du local en rez-de-chaussée insuffisante")
        # ETUDE-REPRISE-3 (étape 7) — combles habitables sous le faîtage permis (règle citée, ratio mesuré).
        if combles:
            _r, _hc = ctrl_mod.ratio_combles(conv, regles, niveaux)
            if _r <= 0 or not poser_combles(scene, conv, niveau=niveaux, ratio=_r):
                return None, Candidat(forme, niveaux, fraction, False, "—", 0, 0.0, 0, None,
                                      "combles non habitables sous ce faîtage")
        # ETUDE-REPRISE-3 (étape 7) — relief sous le bâti, pour le parking semi-enterré (rampe raccourcie).
        # L'accès « depuis l'aval » n'est vrai que si la VOIE est du côté aval : ce n'est appliqué que si la
        # donnée le dit (`voie_en_aval`) — le profil LiDAR actuel ne donne que des amplitudes → non appliqué.
        _pente = getattr(terrain, "pente", None)
        if isinstance(_pente, dict) and _pente.get("disponible") and _pente.get("voie_en_aval") is True:
            from shapely.ops import unary_union as _uu
            _b = [o.geom_local for o in scene.of("batiment_emprise")]
            if _b:
                _x0, _y0, _x1, _y1 = _uu(_b).bounds
                scene.relief_sous_bati_m = round(min(float(_pente.get("denivele_m") or 0.0),
                                                     float(_pente.get("pente_moyenne_pct") or 0.0) / 100.0
                                                     * max(_x1 - _x0, _y1 - _y0)), 1)
        if stationnement_mode == "rdc" or mixte:
            if niveaux < 2 or conv.rdc_activite or getattr(scene, "stationnement_reserve", False):
                return None, Candidat(forme, niveaux, fraction, False, "—", 0, 0.0, 0, None,
                                      "rez-de-chaussée indisponible pour le stationnement")
            scene.parking_rdc = True
            if getattr(scene, "plateau_urbain", False):
                from .urbain import hall_pied_de_cage
                hall_pied_de_cage(scene)
            scene.objets = [o for o in scene.objets if not (o.kind == "module" and o.niveau == 0)]
        commande = getattr(conv, "commande", None)
        mixte_final = commande and any(o.type_logement in ("Villa", "Villa duplex") for o in scene.of("module"))
        if commande and not mixte_final:
            initial_rdc = [o.geom_local for o in scene.of("module") if o.niveau == 0]
            commande.redistribuer(scene, conv)
            if not commande.ajuster(scene):
                return None, Candidat(forme, niveaux, fraction, False, "—", 0, 0., 0, None,
                                      "Répartition commandée hors tolérance")
        objets_batiment = [o for o in scene.objets if o.kind not in ("place", "allee", "acces")]
        cible = cap_mod._places_imposees(scene, conv, regles, type_projet)[0] or 0
        # ETUDE-V6-2 (Lot 3) — sous-sol : places au niveau −1 (le sol reste libre → plus de logements) ;
        # aérien par défaut (places + allée + accès au sol).
        if stationnement_mode == "sous_sol":
            a_enterrer = max(1, cible - max(1, int(cible*part_sol))) if cible and part_sol else cible
            _ss = poser_sous_sol(scene, conv, cible=a_enterrer, niveaux=niveaux_sous_sol, decaler=decaler)
            # ETUDE-PRO-1 (essai 5) — le sous-sol choisi ne loge pas toutes les places imposées : le reste est
            # DESSINÉ au sol (allée, accès, places), hors bâti et hors rampe, comme les architectes du banc
            # (T06 14 + 8, T07 21 + 3, T09/T10 + 6). Rien n'est compté sans être posé ; tout est recontrôlé.
            if complement and cible > _ss:
                poser_stationnement(scene, conv, cible=cible - _ss)
                if scene.of("place"):
                    raccorder_acces_voie(scene, conv)
        else:
            if getattr(scene, "trame_socle", None):
                from .socle import garer
                garer(scene, cible)
            elif not getattr(scene, "stationnement_reserve", False):
                poser_stationnement(scene, conv, cible=cible)
            # ETUDE-STATIONNEMENT-FIX-6 (point 1) — APRÈS le pavage, AVANT le contrôle : on prolonge la bouche de
            # chaque accès jusqu'à la limite sur voie (le dernier demi-mètre, marge interne du couloir) → le plan
            # DESSINÉ touche réellement la voie. La recherche et l'ordre des candidats sont inchangés ; le contrôle
            # de passage reste STRICT (contact réel ≥ passage). Un accès arrêté trop loin n'est pas prolongé → refusé.
            raccorder_acces_voie(scene, conv)
        # ETUDE-REPRISE-4 (étape 9) — le stationnement DESSINÉ plafonne : au lieu de jeter le plan, on retire des
        # logements au dernier niveau (combles d'abord, depuis le bout de la barre) jusqu'à ce que les places
        # dessinées les servent. Le nombre retiré est dit (réserve). Mesuré sur L'Étang-Salé : la barre R+3 passait
        # de 32 à 36 logements par palier de 4 et 36 demandait 40 places pour 39 → plan jeté, retombée à 32.
        _places_ok = (((scene.sous_sol or {}).get("places") or 0) + len(scene.of("place"))
                      if stationnement_mode == "sous_sol" else len(scene.of("place")))
        if stationnement_mode == "rdc" or mixte:
            from shapely.ops import unary_union
            projection = unary_union([o.geom_local for o in scene.of("batiment_emprise")])
            scene.places_sous_immeuble = sum(projection.covers(o.geom_local) for o in scene.of("place"))
            if not scene.places_sous_immeuble or (mixte and not scene.of("place_ss")):
                return None, Candidat(forme, niveaux, fraction, False, "—", 0, 0.0, 0, None,
                                      "aucune place entière sous le bâtiment")
        scene.logements_retires_stationnement = retirer_pour_stationnement(scene, conv, regles, type_projet,
                                                                          _places_ok or 0, repartition)
        if commande and not mixte_final and not commande.ajuster(scene):
            return None, Candidat(forme, niveaux, fraction, False, "—", 0, 0., 0, None,
                                  "Répartition non tenue après stationnement")
        if commande and not mixte_final:
            from .commande import conserver_sol_couvert
            conserver_sol_couvert(scene, initial_rdc)
        poser_espaces_libres(scene)
        scene.finaliser_monde()
        if getattr(terrain, "mitoyennes", ()) and not batiment_en_limite(
                [o.geom_world for o in scene.of("batiment_emprise") if o.geom_world is not None], terrain):
            return None, Candidat(forme, niveaux, fraction, False, "—", 0, 0.0, 0, None,
                                  "variante en limite sans bâtiment posé sur la limite")
        cap = cap_mod.calculer(scene, conv, regles, terrain, type_projet)
        if commande and not commande.conforme(cap, scene, conv, final=mixte_final):
            return None, Candidat(forme, niveaux, fraction, False, "—", 0, 0., 0, None,
                                  "Surfaces ou répartition hors commande")
        checks = ctrl_mod.verifier_geometrie(scene, terrain, conv, cap, regles)
        controles = ctrl_mod.controles_reglementaires(scene, terrain, conv, cap, regles)
        geo_ok = ctrl_mod.geometrie_valide(checks)
        # ETUDE-STATIONNEMENT-FIX-3 (reliquat) — l'ÉCHEC de HAIE paysagère (aire de stationnement trop proche du
        # bâti) est un défaut d'AMÉNAGEMENT du pourtour, pas une impossibilité d'implantation : on le MONTRE en
        # échec mesuré (rouge) sur le scénario dessiné, sans annuler la capacité (comme le contrôle de comptage du
        # stationnement). Le verdict global le répercute (jamais « Exploitable » avec une haie en échec).
        _HAIE_NOM = "Stationnement — haie paysagère"
        # FIX-4 (LOT 1) — la LARGEUR DE DESSERTE (accès dessiné trop étroit) est, comme la haie, un défaut
        # d'aménagement montré en rouge sans annuler la capacité (le scénario reste dessiné, verdict « À compléter »).
        _ECHEC_HORS_FAIS = {_HAIE_NOM, "Largeur de desserte"}
        sans_echec = not any(c.resultat == ctrl_mod.ECHOUE and c.nom not in _ECHEC_HORS_FAIS for c in controles)
        faisable = geo_ok and sans_echec
        if maximum:
            faisable = faisable and not any(c.resultat == ctrl_mod.ECHOUE for c in controles)
            faisable = faisable and (cap.places_imposees is None or cap.places >= cap.places_imposees)
        # Mesurer séparément le même bâtiment sans parking. Une allée défectueuse ou
        # de la pleine terre consommée par les places ne décrit pas cette seconde scène.
        faisable_sans_stat = faisable
        if not faisable:
            bati = replace(scene, objets=objets_batiment, stationnement_note=None,
                           sous_sol=None, acces_ppr_rouge_m2=0.0)
            poser_espaces_libres(bati)
            bati.finaliser_monde()
            cap_bati = cap_mod.calculer(bati, conv, regles, terrain, type_projet)
            geo_bati = ctrl_mod.verifier_geometrie(bati, terrain, conv, cap_bati, regles)
            reg_bati = ctrl_mod.controles_reglementaires(bati, terrain, conv, cap_bati, regles)
            faisable_sans_stat = (ctrl_mod.geometrie_valide(geo_bati)
                                  and not any(c.resultat == ctrl_mod.ECHOUE and c.nom != "Stationnement"
                                              for c in reg_bati))
        statut = (ctrl_mod.statut_etude(controles, geo_ok, scene=scene, terrain=terrain, regles=regles)
                  if geo_ok else "simulation impossible")
        motif = "" if faisable else "; ".join(
            [c.nom for c in checks if not c.ok] + [c.nom for c in controles if c.resultat == ctrl_mod.ECHOUE])
        candidat = Candidat(forme, niveaux, fraction, faisable, statut, cap.logements, cap.shab_estimee_m2,
                            cap.places, cap.places_imposees, motif, faisable_sans_stationnement=faisable_sans_stat)
        paquet = (scene, cap, controles, checks, geo_ok, statut) if faisable else None
        return paquet, candidat

    def _finir_meilleur(scene):
        # ETUDE-PRO-1 (essai 5) — en sous-sol, le plan est essayé AVEC le complément aérien et SANS (places au sol
        # qui consomment la pleine terre, par exemple) ; on garde le faisable qui loge le plus de logements.
        if stationnement_mode != "sous_sol":
            if (stationnement_mode != "aerien" or getattr(scene, "stationnement_reserve", False)
                    or getattr(terrain, "aire_nette_m2", 0) >= getattr(terrain, "aire_dessin_m2", 0) - 1e-6):
                return _finir(scene)
            from copy import copy
            autre = copy(scene)
            autre.objets = [copy(o) for o in scene.objets]
            premier = _finir(scene)
            if premier[0] is not None or not premier[1].faisable_sans_stationnement:
                return premier
            autre.parking_compact = True
            # Le plateau complet peut imposer une place de trop pour la
            # pleine terre. Essayer aussi le palier précédent du barème.
            from collections import Counter
            reduit = copy(autre)
            reduit.objets = [copy(o) for o in autre.objets]
            second = _finir(autre)
            if second[0] is not None:
                return second
            c = second[1]
            if ("Perméabilité" in c.motif and c.places_imposees and c.places_imposees > 1
                    and retirer_pour_stationnement(reduit, conv, regles, type_projet,
                                                   c.places_imposees - 1, repartition)):
                if not maximum or maximum.couvre_fixes(
                        Counter(o.type_logement for o in reduit.of("module"))):
                    essai = _finir(reduit)
                    if essai[0] is not None:
                        return essai
            return premier
        # ETUDE-PRO-1 (essai 6) — et le sous-sol pavé avec ou sans décalage de grille : plus de places n'est pas
        # toujours un meilleur plan (T05 maximum : sans retrait de logements faute de places, le plan R+4 échoue).
        from copy import copy as _cp
        def score(resultat):
            paquet, candidat = resultat
            return paquet is not None, candidat.logements

        res = []
        for decaler in (False, True):
            for complement in (True, False):   # même ordre que l essai 5 à égalité
                sc = _cp(scene)            # copie superficielle : garde les attributs posés (terrain_etude…)
                sc.objets = [_cp(o) for o in scene.objets]   # objets propres à chaque version
                essai = _finir(sc, complement=complement, decaler=decaler)
                res.append(essai)
                if essai[0] is not None and not sc.logements_retires_stationnement:
                    # Même bâtiment avant parking. Aucun autre pavage ne peut
                    # ajouter de logements ; à égalité, le premier essai prévaut.
                    return max(res, key=score)
                if complement and not sc.of("place"):
                    # Sans place complémentaire, rejouer sans le complément
                    # construirait exactement les mêmes objets dans le même ordre.
                    break
        # Si le parking limite la capacité, comparer la perte du RDC à celle
        # des logements retirés faute de places. Ne jamais additionner deux plans.
        if (maximum and not maximum.fixes and niveaux >= 2 and niveaux_sous_sol == 1
                and not conv.rdc_activite and not getattr(scene, "stationnement_reserve", False)
                and sum(o.niveau != 0 for o in scene.of("module")) >
                max((c.logements for paquet, c in res if paquet), default=0)):
            for decalage in (False, True):
                sc = _cp(scene)
                sc.objets = [_cp(o) for o in scene.objets]
                res.append(_finir(sc, decaler=decalage, mixte=True))
        return max(res, key=score)        # à égalité, le premier : sans décalage (l existant)

    if getattr(scene, "mixte_urbain", False):
        from copy import copy
        essais = []
        # Réserver des places au RDC et recalculer les deux plans ensemble.
        for part in (.5, .25, .75):
            candidat = copy(scene)
            candidat.objets = [copy(o) for o in scene.objets]
            essai = _finir(candidat, mixte=True, part_sol=part)
            essais.append(essai)
            if essai[0] and not essai[0][0].logements_retires_stationnement:
                break
        return max(essais, key=lambda e: (e[0] is not None, e[1].logements))

    if maximum:
        if maximum.fixes:
            total = sum(o.kind == "module" for o in scene.objets)
            scene = scene_depuis(terrain, frame)
            n_mod = _construire(forme, scene, conv, niveaux=niveaux, fraction=fraction,
                                repartition=_entrelacer_counts(maximum.cible(total)),
                                distance_min_m=distance_min_m, morceaux=morceaux)
        if not n_mod:
            return None, Candidat(forme, niveaux, fraction, False, "—", 0, 0.0, 0, None,
                                  "composition demandée non implantée")
        # ETUDE-REPRISE-1 — RÉPARTITION SOUPLE : on garde d'abord la composition DESSINÉE (proportions = guide
        # du pavage) dès que les quantités imposées sont tenues — plus jamais 22 logements quand 30 tiennent
        # parce que le type le plus rare bride une proportion exacte. Si ce plan complet échoue (ex. trop de
        # places à loger), on retombe sur l'ajustement EXACT historique (modules retirés aux étages).
        par_type = {}
        for o in scene.objets:
            if o.kind == "module":
                par_type[o.type_logement] = par_type.get(o.type_logement, 0) + 1
        if maximum.couvre_fixes(par_type):
            souple = _finir_meilleur(scene)
            if souple[0] is not None or getattr(conv, "commande", None):
                return souple
        scene = scene_depuis(terrain, frame)
        n_mod = _construire(forme, scene, conv, niveaux=niveaux, fraction=fraction,
                            repartition=(_entrelacer_counts(maximum.cible(total)) if maximum.fixes else repartition),
                            distance_min_m=distance_min_m, morceaux=morceaux)
        if not n_mod or not maximum.ajuster(scene):
            return None, Candidat(forme, niveaux, fraction, False, "—", 0, 0.0, 0, None,
                                  "composition demandée non implantée")
    return _finir_meilleur(scene)


def _regle_connue(r) -> bool:
    """Une règle est CONNUE si elle est validée (valeur citée) OU si son silence est PROUVÉ (« sans objet » cité)."""
    return bool(r is not None and (getattr(r, "validee", False) or getattr(r, "absent", False)))


def reculs_pour_hauteur(terrain, regles, hauteur_m: float) -> tuple[float, list]:
    """ETUDE-REPRISE-1 (étape 2) — reculs effectifs pour une hauteur donnée : recul de la règle, porté par le
    prospect chiffré (voie : H − ligne ; séparatives : max(min, fraction × H)), 0 sur une limite MITOYENNE."""
    rv = float(getattr(regles.recul_voie, "valeur", None) or 0.0)
    rs = float(getattr(regles.recul_separatives, "valeur", None) or 0.0)
    pc = getattr(regles, "prospect_chiffre", None) or {}
    if pc.get("voie"):
        rv = max(rv, hauteur_m - float(pc["voie"]["ligne_m"]))
    if pc.get("separatives"):
        rs = max(rs, float(pc["separatives"]["min_m"]), float(pc["separatives"]["fraction"]) * hauteur_m)
    mit = set(getattr(terrain, "mitoyennes", ()) or ())
    ra = [0.0 if i in mit else round(rs, 3) for i in range(len(terrain.autres_edges))]
    # Décision du 30/11/2026 — recul PAR limite sur voie (largeur mesurée) : chaque limite garde le plus grand de
    # son recul et du prospect.
    par_arete = tuple(getattr(terrain, "recul_voie_aretes", ()) or ())
    if par_arete and len(par_arete) == len(getattr(terrain, "voie_edges", []) or []):
        h_pros = (hauteur_m - float(pc["voie"]["ligne_m"])) if pc.get("voie") else 0.0
        return [round(max(r, h_pros), 3) for r in par_arete], ra
    return round(rv, 3), ra


def variantes_mitoyennes(terrain, il: Optional[dict]) -> list[tuple]:
    """ETUDE-REPRISE-1 (étape 2) — limites posées en mitoyenneté à essayer : côtés CADASTRAUX admis par la
    règle (latéraux seuls, ou tous les côtés séparatifs), les plus longs d'abord ; au plus 2 variantes à une
    limite et 1 à deux limites (si la règle en admet deux) — budget de calcul borné."""
    if not il or not getattr(terrain, "voie_edges", None):
        return []
    types = list(getattr(terrain, "autres_types", []) or [])
    cad = list(getattr(terrain, "autres_cadastrales", []) or [])
    if getattr(terrain, "voie_hypothese", False):
        # Comme dans classify_edges, une latérale aboutit à la voie.
        types = ["side" if any(edge.boundary.intersects(voie.boundary) for voie in terrain.voie_edges)
                 else "rear" for edge in terrain.autres_edges]
        if len(cad) != len(types):
            return []
    ok = ("side",) if il.get("cotes") == "laterales" else ("side", "rear")
    elig = [i for i, g in enumerate(terrain.autres_edges)
            if i < len(types) and types[i] in ok and (cad[i] if i < len(cad) else True) and g.length >= 3.0]
    # ETUDE-REPRISE-3 (étape 6) — « le choix de la limite séparative portera sur celle qui accueille déjà une
    # construction riveraine contiguë » (ex. Saint-Paul U1 7.2) : seules les limites où un bâtiment voisin est
    # posé (≤ 0,5 m, couche bâti) sont éligibles. Inconnu (non mesuré) → aucune.
    if il.get("riveraine_contigue"):
        riv = tuple(getattr(terrain, "limites_riveraines", ()) or ())
        elig = [i for i in elig if i < len(riv) and riv[i]]
    elig.sort(key=lambda i: terrain.autres_edges[i].length, reverse=True)
    top = elig[:2]
    out = [(i,) for i in top]
    if il.get("limites_max", 1) >= 2 and len(top) == 2:
        out.append(tuple(top))
    # ETUDE-REPRISE-3 (étape 5) — deux limites FACE À FACE (sensiblement parallèles, assez écartées pour un
    # bâtiment) : la variante qui permet un bâtiment D'UNE LIMITE À L'AUTRE, ou deux bâtiments chacun sur sa
    # limite autour d'une cour. Avant, seules les deux plus longues limites étaient essayées (souvent un côté
    # et le fond, jamais deux côtés opposés).
    if il.get("limites_max", 1) >= 2:
        paire = paire_face_a_face(terrain, elig)
        if paire and paire not in out and tuple(reversed(paire)) not in out:
            out.append(paire)
        # ETUDE-REPRISE-4 (étape 11) — aussi la paire face à face la PLUS ÉCARTÉE dont chaque limite peut recevoir
        # le bout d'un bâtiment (longueur ≥ profondeur) : c'est elle qui porte la barre la plus longue d'une limite
        # à l'autre. Mesuré sur DH 232 (architecte : barre posée sur les limites ouest et est, ≈ 55 m) : seule la
        # paire nord-sud était essayée.
        _prof = float(getattr(getattr(terrain, "conv_etude", None), "profondeur_m", 0.0) or 13.0)
        loin = paire_face_a_face(terrain, [i for i in elig if terrain.autres_edges[i].length >= _prof],
                                 critere="ecart")
        if loin and loin not in out and tuple(reversed(loin)) not in out:
            out.append(loin)
        from .geometrie import alignement_brise
        from itertools import combinations
        for i, j in combinations(elig, 2):
            if (i, j) not in out and alignement_brise(terrain.autres_edges[i], terrain.autres_edges[j]) is not None:
                out.append((i, j))
                break
    return out


def paire_face_a_face(terrain, elig: list, angle_max_deg: float = 25.0, ecart_min_m: float = 8.0,
                      critere: str = "longueur"):
    """Les deux limites éligibles les plus longues qui se font face : directions à moins de `angle_max_deg`,
    écart (distance entre elles) d'au moins `ecart_min_m`. None s'il n'y en a pas. `critere="ecart"`
    (ETUDE-REPRISE-4) : la paire la plus écartée (barre d'une limite à l'autre la plus longue)."""
    import math
    def _dir(g):
        (x0, y0), (x1, y1) = g.coords[0], g.coords[-1]
        return math.degrees(math.atan2(y1 - y0, x1 - x0)) % 180.0
    meilleur = None
    for a in range(len(elig)):
        for b in range(a + 1, len(elig)):
            ga, gb = terrain.autres_edges[elig[a]], terrain.autres_edges[elig[b]]
            d = abs(_dir(ga) - _dir(gb))
            d = min(d, 180.0 - d)
            if d > angle_max_deg or ga.distance(gb) < ecart_min_m:
                continue
            cle = ga.distance(gb) if critere == "ecart" else min(ga.length, gb.length)
            if meilleur is None or cle > meilleur[0]:
                meilleur = (cle, (elig[a], elig[b]))
    return meilleur[1] if meilleur else None


def axe_traversant(bord_a, bord_b, profondeur):
    """Répartir le faux équerrage entre les deux pignons, indépendamment du sens de numérisation."""
    import math

    def axe(bord):
        a, b = bord.coords[0], bord.coords[-1]
        return math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))

    a = axe(bord_a)
    delta = (axe(bord_b) - a + 90) % 180 - 90
    if abs(delta) < 1e-6 or profondeur * math.tan(math.radians(abs(delta) / 2)) > 0.25:
        return None
    return (a + delta / 2 + 90) % 180


def batiment_en_limite(batiments, terrain) -> bool:
    """ETUDE-REPRISE-1 (étape 2) — un bâtiment est-il réellement POSÉ sur une limite mitoyenne (contact d'au
    moins 1 m le long de la limite) ? Une variante « en limite » qui n'y pose rien n'est pas retenue."""
    for i in getattr(terrain, "mitoyennes", ()) or ():
        e = terrain.autres_edges[i]
        for b in batiments:
            if ctrl_mod.contact_limite_m(b, e) >= 1.0:
                return True
    return False


def regles_manquantes_pour_chiffrer(regles) -> list[str]:
    """ETUDE-REPRISE-1 — règles SANS LESQUELLES aucune capacité n'est chiffrée : la hauteur maximale (égout ou
    faîtage validé) et les deux reculs (voie, limites séparatives ; validés ou silence prouvé). Sans elles le
    moteur dessinerait jusqu'au R+5 de sa grille : un chiffre inventé. Renvoie les libellés manquants (ordre fixe)."""
    manque = []
    _pcv = (getattr(regles, "prospect_chiffre", None) or {}).get("voie")
    if not getattr(regles.hauteur_plafond, "validee", False) and not _pcv:
        manque.append("hauteur maximale")
    if not _regle_connue(regles.recul_voie):
        manque.append("recul sur voie")
    if not _regle_connue(regles.recul_separatives):
        manque.append("recul sur limites séparatives")
    return manque


class EtudeHorsPerimetre(ValueError):
    """FAISA-REGLES-1 — la zone PLU ne permet PAS de chiffrer un programme de logements : commune au RNU
    (aucune zone opposable, E-055) ou zone entièrement A/N non constructible (D-004). Le moteur REFUSE et
    le DIT, au lieu d'inventer une zone « UA » ou de dessiner des logements. Sous-classe de ValueError pour
    rester compatible avec le mapping 400 de la route, mais interceptée en amont (service) pour un message net."""
    def __init__(self, code: str, message: str, zone_dominante: Optional[str] = None, *, terrain=None):
        self.terrain = terrain
        self.code = code                       # 'rnu' | 'zone_non_constructible'
        self.zone_dominante = zone_dominante
        super().__init__(message)


def _resoudre_zone(session, idus: list[str]) -> str:
    """FAISA-REGLES-1 (E-055, D-004) — LA zone dont le moteur lit les règles : la zone CONSTRUCTIBLE (U/AU)
    dominante par surface sur la parcelle principale (la plus grande de l'assiette). C'est sur cette portion
    que `terrain.charger` implante (il clippe l'assiette à l'U/AU) → on lit les règles de CETTE zone, pas de
    la zone dominante qui peut être A/N (cas parcelle à cheval).

    Le moteur n'invente JAMAIS « UA ». Lève `EtudeHorsPerimetre` si aucune zone PLU n'est opposable (RNU)
    ou si la parcelle est entièrement A/N (rien de constructible)."""
    from sqlalchemy import text

    from labuse.faisabilite.zone_servie import FAMILLES_CONSTRUCTIBLES, zone_dominante
    pid = session.execute(text(
        "SELECT id FROM parcels WHERE idu = ANY(:i) ORDER BY ST_Area(geom_2975) DESC NULLS LAST LIMIT 1"),
        {"i": list(idus)}).scalar()
    zs = zone_dominante(session, pid) if pid is not None else None
    if zs is None or zs.zone is None:
        raise EtudeHorsPerimetre(
            "rnu",
            "Commune au RNU : aucune zone PLU opposable sur cette parcelle — étude hors périmètre, "
            "aucun programme de logements n'est chiffrable.")
    cons = [p for p in (zs.parts or []) if p.get("fam") in FAMILLES_CONSTRUCTIBLES]
    if not cons:
        raise EtudeHorsPerimetre(
            "zone_non_constructible",
            f"Zone {zs.zone} (famille {zs.zone_fam}) non constructible : aucun programme de logements "
            "n'est chiffrable en zone A ou N.",
            zone_dominante=zs.zone)
    cons.sort(key=lambda p: p.get("pct") or 0.0, reverse=True)
    # ETUDE-STATIONNEMENT-FIX-3 (LOT 2, assemblage) — sur un assemblage de zones, on lit les règles et on
    # implante sur la partie où l'HABITAT ORDINAIRE est admis, pas sur la plus grande part : UE/UT (habitat
    # réservé au gardiennage/fonction) + UB → on retient UB. Sinon (aucune part n'admet un vrai programme
    # d'habitation) on garde la part dominante (le refus « logement de fonction » est géré en aval).
    insee = idus[0][:5]
    from .service import _logement_fonction_seulement
    habitat = [p for p in cons if p.get("zone") and not _logement_fonction_seulement(insee, p["zone"])]
    return (habitat or cons)[0]["zone"]


def _simplicite_forme(forme: str) -> int:
    """Projet « plus simple » : une barre > un L > deux barres (moins d'ouvrages, plus lisible)."""
    return {"barre": 2, "L": 1, "en_L": 1, "deux_barres": 0}.get(forme, 0)


def _clef(objectif: str, statut: str, cap: cap_mod.Capacite, niveaux: int, forme: str,
          fraction: float) -> tuple:
    """Clef de tri du meilleur candidat, PILOTÉE par l'objectif. Un scénario « exploitable » passe
    toujours avant un « à compléter » (rank). Départage stable et déterministe ensuite.

    - equilibre     : max logements, puis SHAB, puis moins de niveaux  (défaut historique, inchangé)
    - plus_logements: max logements d'abord, en acceptant de monter (niveaux)
    - plus_surface  : max surface habitable (SHAB) d'abord
    - plus_simple   : le moins de niveaux et la forme la plus simple d'abord
    """
    rank = 1 if statut.startswith("exploitable") else 0
    if objectif == "plus_logements":
        return (rank, cap.logements, niveaux, cap.shab_estimee_m2, fraction)
    if objectif == "plus_surface":
        return (rank, cap.shab_estimee_m2, cap.logements, -niveaux, fraction)
    if objectif == "plus_simple":
        return (rank, -niveaux, _simplicite_forme(forme), cap.logements, cap.shab_estimee_m2, fraction)
    # equilibre (défaut) — clef historique de `etudier`, préservée à l'identique
    return (rank, cap.logements, cap.shab_estimee_m2, -niveaux, fraction)


def _charger(session, idus, zone, conv, avec_pente, *, perimetre_projet=None):
    """(terrain, regles, zone) — résout la zone dominante puis charge règles + terrain. Gère la
    session elle-même si aucune n'est fournie."""
    insee = idus[0][:5]
    fermer = False
    if session is None:
        from labuse.db import session_scope
        _cm = session_scope()
        session = _cm.__enter__()
        fermer = True
    try:
        if zone is None:
            # FAISA-REGLES-1 — jamais de zone « UA » inventée : _resoudre_zone lève EtudeHorsPerimetre
            # (RNU / zone A/N) plutôt que de retomber sur un défaut.
            zone = _resoudre_zone(session, idus)
        regles = regles_mod.charger(insee, zone)
        # ETUDE-STATIONNEMENT-FIX-3 (reliquat) — habitat admis sous condition d'un schéma d'affectation non lu
        # (Saint-Louis UZ) : on marque l'admission « à vérifier » sur les règles (le contrôle la rendra visible).
        from dataclasses import replace as _replace
        from .service import _habitat_sous_schema
        _hv = _habitat_sous_schema(insee, zone)
        if _hv is not None:
            regles = _replace(regles, habitat_a_verifier=_hv)
        terrain = terrain_mod.charger(
            session, idus,
            recul_voie_m=regles.recul_voie.valeur or 0.0,
            recul_voie_par_largeur=getattr(regles, "recul_voie_par_largeur", None),
            recul_separative_m=regles.recul_separatives.valeur or 0.0,
            inset_m=conv.inset_zone_m, avec_pente=avec_pente,
            # assemblage : l'implantation se trace sur la part de la zone RETENUE (habitat admis), pas sur
            # toute la famille U (sinon des logements se dessinent en UE/économique — cf. L'Étang-Salé).
            zone_cible=zone,
            **({"perimetre_projet": perimetre_projet} if perimetre_projet is not None else {}),
        )
        if (insee == "97411" and getattr(conv, "rdc_activite", None)
                and conv.rdc_activite["usage"] in ("commerce", "bureaux")):
            from .activite import secteur
            terrain.secteur_pdu = secteur(session, terrain.assiette)
    finally:
        if fermer:
            _cm.__exit__(None, None, None)
    return terrain, regles, zone


def _rechercher(terrain, regles, conv, objectif, *, repartition=None, stationnement_mode="aerien",
                niveaux_sous_sol=1, ordre="objectif", budget_override=None, type_projet="collectif", maximum=None):
    """Parcourt la grille ORDONNÉE forme×niveaux×fraction et renvoie (ranked, candidats) :
    `ranked` = liste des candidats FAISABLES, triée par la clef d'objectif décroissante, chaque
    item = (clef, paquet, forme, niveaux, fraction). `candidats` = la trace complète.
    `stationnement_mode` ∈ {aerien, sous_sol} (Lot 3).

    FAISA-REGLES-1 (D-003/E-057) — deux garde-fous pour qu'une GRANDE assiette rende un RÉSULTAT dans la
    borne au lieu d'un 503 : (1) grille de fractions GROSSIÈRE au-delà de `_SEUIL_GRANDE_M2` (moitié moins de
    candidats) ; (2) BUDGET DE TEMPS (`LABUSE_ETUDE_GRILLE_BUDGET_S`) — la grille étant ordonnée meilleur
    d'abord, on garde le meilleur candidat FAISABLE trouvé à l'échéance. On le DIT (`terrain.grille_*`).

    DOCS-1 (décision Vic) — `ordre` :
      · « objectif » (défaut, INCHANGÉ) : plus grosse emprise d'abord (meilleur objectif) ;
      · « faisable_probable » : PETITE emprise d'abord (plus susceptible de tenir reculs + stationnement) —
        garantit qu'une implantation faisable est TROUVÉE sur une grande assiette avant l'échéance, là où
        l'ordre objectif épuisait le budget sur des configurations trop grosses qui échouaient. Le classement
        FINAL reste par objectif (on garde le meilleur faisable trouvé). `budget_override` : budget adapté."""
    import os
    import time
    grande = (terrain.aire_zone_m2 or 0.0) > _SEUIL_GRANDE_M2
    fractions = _FRACTIONS_GROSSIERES if grande else _FRACTIONS
    if ordre == "faisable_probable":
        fractions = sorted(fractions)          # petite emprise d'abord → faisable trouvé tôt
    terrain.grille_reduite = grande
    # La grille peut explorer moins de formes sur une grande assiette. Toutes les
    # implantations utilisent la zone exacte, y compris les encoches et les trous.
    frame = Frame.depuis(terrain.zone_implantation)
    # ETUDE-REPRISE-1 (étape 2) — variante EN LIMITE : le repère suit la limite mitoyenne (grand axe parallèle
    # à elle) ; les rotations de la grille (0/90/180/270°) posent alors la barre contre elle, ou en bout.
    _mit = tuple(getattr(terrain, "mitoyennes", ()) or ())
    if _mit:
        import math as _m
        _xy = list(terrain.autres_edges[_mit[0]].coords)
        if len(_mit) == 2:
            from .geometrie import alignement_brise
            ligne = alignement_brise(*(terrain.autres_edges[i] for i in _mit))
            if ligne is not None:
                _xy = list(ligne.coords)
        _ang = _m.degrees(_m.atan2(_xy[-1][1] - _xy[0][1], _xy[-1][0] - _xy[0][0]))
        frame = replace(frame, angle_deg=_ang)
    # ETUDE-FIABLE-1 (LOT A) — le RÉSULTAT est décidé par un NOMBRE de candidats (constante de config).
    # ETUDE-FORMES-3 (point 1) — le TEMPS ne décide plus RIEN : l'ancien garde-fou (`etude_grille_garde_fou_s`)
    # coupait la recherche selon la charge de la machine (Saint-André 36 sous charge, 38 seul). Chaque passage est
    # borné par des NOMBRES fixes (grille ≤ max_candidats, compositions ≤ _BUDGET_COMPOSITIONS, combles et
    # profondeurs ≤ _REJEU_*) : mêmes saisies → mêmes essais → même chiffre, sur toute machine, chargée ou non.
    from ..config import get_settings
    _s = get_settings()
    max_candidats = int(_s.etude_grille_max_candidats)
    # Le 2ᵉ passage « faisable-probable » (repli) garde son early-stop à 3 faisables ; `budget_override` est
    # désormais un NOMBRE de candidats (plus des secondes).
    if budget_override is not None:
        max_candidats = int(budget_override)
    # grille PLANIFIÉE : nb de candidats que la grille complète contient, borné par la constante de config.
    # Les hauteurs impossibles sont connues avant de dessiner. Elles ne doivent
    # pas consommer le budget réservé aux implantations distinctes.
    plafond = regles.hauteur_plafond
    etages = [n for n in reversed(_NIVEAUX)
              if not plafond.validee or plafond.valeur is None
              or ctrl_mod.hauteur_projet_m(conv, regles, n)[0] <= plafond.valeur + 1e-9]
    # Conserver une trace explicite du refus de hauteur si aucun niveau ne tient.
    etages = etages or [1]
    # Sonder plusieurs longueurs dès le début, puis affiner les intervalles.
    principales = fractions[::3]
    intermediaires = [f for f in fractions if f not in principales]
    orientations = [(forme, replace(frame, angle_deg=frame.angle_deg + angle))
                    for forme, angle in _IMPLANTATIONS]
    ilots = getattr(terrain, "aire_dessin_m2", 0) > 10_000
    if ilots:
        # Chercher des ensembles sur plusieurs axes avant les barres isolées.
        # Chaque proposition repasse par les contrôles sur toute l'unité.
        orientations = [(forme, replace(frame, angle_deg=frame.angle_deg + angle))
                        for forme in ("barres_multiples", "composition_fragments",
                                      "barres_paralleles", "deux_barres", "barre")
                        for angle in (0, 90, 180, 270)]
        fractions = principales = [1.0, 0.7]
        intermediaires = []
        max_candidats = min(max_candidats, 80)
        terrain.grille_reduite = True
    total_grille = len(orientations) * len(etages) * len(fractions)
    prevu = min(max_candidats, total_grille)
    terrain.grille_candidats_prevus = prevu
    candidats: list[Candidat] = []
    faisables: list = []
    garde_fou = False                      # plus jamais vrai : aucun filet de temps (compat. des drapeaux)
    # D'abord toutes les hauteurs sur la grille large. Pour les longueurs
    # intermédiaires, couvrir toutes les formes au niveau préféré de l'objectif
    # avant de consacrer le budget à un autre étage de la même implantation.
    essais = product(principales, orientations, etages)
    niveaux_fins = sorted(etages) if objectif == "plus_simple" else etages
    affinements = ((f, orientation, n) for n in niveaux_fins
                   for f in intermediaires for orientation in orientations)
    for fraction, (forme, repere), niveaux in islice(chain(essais, affinements), prevu):
        paquet, cand = _evaluer(terrain, repere, conv, regles, forme, niveaux, fraction,
                                repartition=repartition, stationnement_mode=stationnement_mode,
                                niveaux_sous_sol=niveaux_sous_sol, type_projet=type_projet, maximum=maximum)
        candidats.append(cand)
        if paquet is not None:
            _scene, cap, _ctrl, _chk, _geo, statut = paquet
            clef = _clef(objectif, statut, cap, niveaux, forme, fraction)
            faisables.append((clef, paquet, forme, niveaux, fraction))
            # DOCS-1 (décision Vic) — en 2ᵉ passage « faisable-probable », on cherche à PROUVER
            # qu'une implantation TIENT (jamais un faux « impossible »), pas à maximiser : dès
            # quelques faisables trouvés, on s'arrête → temps borné SOUS le timeout API.
            if ordre == "faisable_probable" and len(faisables) >= 3:
                break
    # ETUDE-REPRISE-2 (étape 4) — 2ᵉ passage à BUDGET PROPRE (déterministe) : (1) les meilleurs candidats
    # d'origine rejoués avec les AUTRES morceaux constructibles ; (2) les COMPOSITIONS (L, U, plots, trois barres
    # ou plus) aux hauteurs des meilleurs candidats. La grille d'origine est intacte : on ne fait qu'ajouter.
    n_origine = len(candidats)
    if ordre == "objectif" and not garde_fou and not ilots:
        a_morceaux = bool(getattr(terrain, "zone_morceaux", ()))
        tete = sorted(faisables, key=lambda it: it[0], reverse=True)
        essais2 = []
        if a_morceaux:
            essais2 += [(it[2], it[1][0].frame, it[3], it[4], True) for it in tete[:_REJEU_MORCEAUX]]
        nivs = []
        for it in tete:
            if it[3] not in nivs:
                nivs.append(it[3])
            if len(nivs) >= 2:
                break
        nivs = nivs or etages[:2]
        # ETUDE-REPRISE-3 (étape 5) — deux limites mitoyennes : barre traversante (perpendiculaire à la première
        # limite, d'un bout à l'autre), à TOUTES les hauteurs possibles (c'est elle qui porte la capacité).
        if len(tuple(getattr(terrain, "mitoyennes", ()) or ())) >= 2:
            for n in etages:
                for angle in (90, 270):
                    essais2.append(("traversante", replace(frame, angle_deg=frame.angle_deg + angle), n, 1.0, False))
                # ETUDE-REPRISE-3 (étape 6) — deux barres, une sur chaque limite face à face (repère de la limite).
                for f in _FRACTIONS_COMPOSITIONS:
                    essais2.append(("deux_barres_limites", frame, n, f, False))
        for n in nivs:
            for f in _FRACTIONS_COMPOSITIONS:
                for forme, angle in _COMPOSITIONS:
                    essais2.append((forme, replace(frame, angle_deg=frame.angle_deg + angle), n, f, a_morceaux))
        # ETUDE-REPRISE-3 (étape 7) — les meilleurs candidats d'origine rejoués AVEC combles habitables, quand le
        # faîtage permis le permet (ratio > 0).
        _comb = []
        for it in tete[:_REJEU_MORCEAUX]:
            if ctrl_mod.ratio_combles(conv, regles, it[3])[0] > 0:
                _comb.append((it[2], it[1][0].frame, it[3], it[4], a_morceaux, True))
        # budget PROPRE des combles (≤ _REJEU_MORCEAUX), AJOUTÉ après les compositions : il ne leur prend rien.
        essais2 = [(*e, False) for e in essais2][:_BUDGET_COMPOSITIONS] + _comb
        n_fais_avant = len(faisables)

        def _jouer(essais, conv_j=conv) -> bool:
            for forme, repere, niveaux, fraction, avec_m, avec_c in essais:
                forme = forme.replace("_et_morceaux", "")
                paquet, cand = _evaluer(terrain, repere, conv_j, regles, forme, niveaux, fraction,
                                        repartition=repartition, stationnement_mode=stationnement_mode,
                                        niveaux_sous_sol=niveaux_sous_sol, type_projet=type_projet,
                                        maximum=maximum, morceaux=avec_m, combles=avec_c)
                candidats.append(cand)
                if paquet is not None:
                    _scene, cap, _ctrl, _chk, _geo, statut = paquet
                    if conv_j is not conv:       # ETUDE-FORMES-2 — la scène garde SA profondeur (plan = contrôles)
                        _scene.conv_etude = conv_j
                    # forme AFFICHÉE : « … et morceaux » quand les autres morceaux du terrain sont bâtis
                    forme_aff = forme + ("_et_morceaux" if avec_m else "") + ("_et_combles" if avec_c else "")
                    faisables.append((_clef(objectif, statut, cap, niveaux, forme_aff, fraction), paquet,
                                      forme_aff, niveaux, fraction))
            return False

        garde_fou = _jouer(essais2)
        # ETUDE-FORMES-2 (point 1) — les combles n'étaient rejoués que sur la grille d'origine (barres), jamais sur
        # les COMPOSITIONS (L, U, plots…) : sur BV 220 (U1f), le U gagnant restait sans combles alors que la règle
        # lue (hé + hf validées, ratio > 0) les permet. Les meilleures implantations FAISABLES du 2ᵉ passage sont
        # rejouées avec combles, même règle, même contrôle cité, à budget PROPRE (≤ _REJEU_MORCEAUX) ajouté après
        # tout le reste : aucune implantation existante ne disparaît, on ne fait qu'ajouter.
        if not garde_fou:
            _deux = sorted((it for it in faisables[n_fais_avant:] if not it[2].endswith("_et_combles")),
                           key=lambda it: it[0], reverse=True)
            _comb_compo = [(it[2], it[1][0].frame, it[3], it[4], "_et_morceaux" in it[2], True)
                           for it in _deux[:_REJEU_MORCEAUX]
                           if ctrl_mod.ratio_combles(conv, regles, it[3])[0] > 0]
            garde_fou = _jouer(_comb_compo)
        # ETUDE-FORMES-2 (point 2) — PROFONDEURS : les architectes du banc dessinent des corps de 9,6 à 14 m, LABUSE
        # toujours `profondeur_m`. Les meilleures implantations faisables (toutes formes) et les compositions à la
        # hauteur des meilleures sont rejouées à chaque profondeur d'essai (Estimé), avec TOUTES les règles et le
        # stationnement (même `_evaluer`) ; le classement garde la meilleure. Budget PROPRE, ajouté après le reste.
        _profs = [d for d in (getattr(conv, "profondeurs_essai", ()) or ()) if abs(d - conv.profondeur_m) > 1e-6]
        if _profs and not garde_fou:
            _tete2 = sorted(faisables, key=lambda it: it[0], reverse=True)
            # ETUDE-PRO-1 (essai 9) — en plus des 3 meilleurs toutes hauteurs confondues, le MEILLEUR de chacune
            # des deux meilleures hauteurs : un plan plus haut devenu faisable (même un peu moins dense) ne doit
            # pas priver la hauteur inférieure de son essai de profondeur (T05 : R+4 à 26 masquait R+3 à 28).
            _sel = list(_tete2[:_REJEU_PROFONDEUR])
            _hauteurs = []
            for it in _tete2:
                if it[3] not in _hauteurs:
                    _hauteurs.append(it[3])
                    if it not in _sel:
                        _sel.append(it)
                if len(_hauteurs) >= 2:
                    break
            _base = [(it[2].replace("_et_combles", ""), it[1][0].frame, it[3], it[4], "_et_morceaux" in it[2],
                      it[2].endswith("_et_combles")) for it in _sel]
            _n_best = _tete2[0][3] if _tete2 else (etages[0] if etages else 1)
            _base += [(f, replace(frame, angle_deg=frame.angle_deg + a), _n_best, 1.0, a_morceaux, False)
                      for f, a in _COMPOSITIONS]
            from dataclasses import replace as _rep_conv
            for d in _profs:
                conv_d = _rep_conv(conv, profondeur_m=d, profondeurs_essai=())
                ess = [e for e in _base if not e[5] or ctrl_mod.ratio_combles(conv_d, regles, e[2])[0] > 0]
                if _jouer(ess, conv_d):
                    garde_fou = True
                    break
        # Budget indépendant : aucune ancienne variante n'est remplacée. Les deux
        # nombres de volumes laissent au parking une chance de retenir la version moins dense.
        if not garde_fou:
            meilleurs = sorted(faisables, key=lambda it: it[0], reverse=True)
            n = meilleurs[0][3] if meilleurs else (etages[0] if etages else 1)
            for d in dict.fromkeys((conv.profondeur_m, *conv.profondeurs_essai)):
                conv_c = replace(conv, profondeur_m=d, profondeurs_essai=())
                essais = [("composition_fragments", replace(frame, angle_deg=frame.angle_deg + a),
                           n, f, False, combles)
                          for a in (0, 180) for f in (0.8, 1.0)
                          for combles in (False, True)
                          if not combles or ctrl_mod.ratio_combles(conv_c, regles, n)[0] > 0]
                _jouer(essais, conv_c)
        # Une barre profonde peut échouer dès que le prospect réduit la largeur.
        # Réessayer chaque hauteur avec la profondeur minimale du catalogue,
        # y compris quand aucune barre de la profondeur courante ne passait.
        if maximum and _profs:
            profondeur = min(_profs)
            mince = replace(conv, profondeur_m=profondeur, profondeurs_essai=())
            for niveau in etages:
                essais_minces = [
                    ("barre", replace(frame, angle_deg=frame.angle_deg + angle),
                     niveau, fraction, False, combles)
                    for angle in (0, 90, 180, 270)
                    for fraction in (1.0, 0.75)
                    for combles in (False, True)
                    if not combles or ctrl_mod.ratio_combles(mince, regles, niveau)[0] > 0
                ]
                _jouer(essais_minces, mince)
        # Lorsque chaque palier ne loge qu'un seul logement, une barre plus
        # profonde réduit la largeur requise sans changer le programme.
        if maximum and _profs and max((it[1][1].logements for it in faisables), default=0) <= max(etages, default=1):
            for d in sorted(set(_profs) - {min(_profs)}):
                cv = replace(conv, profondeur_m=d, profondeurs_essai=())
                _jouer([("barre", replace(frame, angle_deg=frame.angle_deg + angle), n, 1., False, False)
                        for n in etages for angle in (0, 90, 180, 270)], cv)
        # Une barre alignée sur un seul pignon peut rater le bord d’en face.
        # Essayer également l’axe médian, sans retirer aucun essai précédent.
        if maximum and len(_mit) == 2:
            a, b = (terrain.autres_edges[i] for i in _mit)
            for d in sorted({conv.profondeur_m, *_profs}):
                axe = axe_traversant(a, b, d)
                if axe is None or min(a.length, b.length) < d:
                    continue
                cv = replace(conv, profondeur_m=d, profondeurs_essai=())
                _jouer([("traversante", replace(frame, angle_deg=axe + sens), niveau, 1.0, False, False)
                        for sens in (0, 180) for niveau in etages], cv)
        # Le rectangle englobant peut être oblique aux façades utilisables.
        # Tester les deux plus longs côtés distincts de la zone après retraits.
        if maximum and not _mit:
            import math
            sommets = list(terrain.zone_implantation.exterior.coords)
            axes = []
            for a, b in sorted(zip(sommets, sommets[1:]),
                               key=lambda segment: math.dist(*segment), reverse=True):
                angle = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])) % 180
                if any(abs((angle - autre + 90) % 180 - 90) < 1 for autre in [frame.angle_deg, *axes]):
                    continue
                axes.append(angle)
                if len(axes) == 2:
                    break
            for profondeur in sorted({conv.profondeur_m, min(_profs, default=conv.profondeur_m)}):
                cv = replace(conv, profondeur_m=profondeur, profondeurs_essai=())
                _jouer([("barre", replace(frame, angle_deg=axe + sens), niveau, fraction, False, False)
                        for axe in axes for sens in (0, 180) for niveau in etages
                        for fraction in (1.0, 0.65)], cv)
    # état de recherche : complète = on a examiné tous les candidats PRÉVUS sans que le filet temps coupe.
    examines = n_origine
    terrain.grille_candidats_examines = examines
    # grille NON épuisée (plafond de candidats atteint avant la fin) : on ne SAIT pas que rien ne tient → c'est
    # ce drapeau, compté et non chronométré, qui autorise le repli « faisable-probable » si rien n'est trouvé.
    if ordre == "objectif" and prevu < total_grille:
        terrain.grille_budget_atteint = True
    if ordre == "objectif":
        terrain.grille_complete = (examines >= prevu) and not garde_fou
    faisables.sort(key=lambda it: it[0], reverse=True)
    return faisables, candidats


# ENVELOPPE DE CALCUL GLOBALE (1ᵉʳ passage + repli), bornée bien SOUS le timeout API (etude_timeout_s=120) :
# il reste ~20 s pour le chargement LiDAR, l'assemblage du payload et le rendu des planches. Sur un très gros
# contour, une SEULE évaluation peut coûter ~10 s ; le repli ne démarre que s'il reste de la marge, et son
# budget est plafonné par ce qui RESTE sous l'enveloppe — jamais un 2ᵉ budget plein qui empilerait les
# dépassements et ferait franchir la borne (c'était la cause du 57,9 s mesuré).
# ETUDE-PLAFOND-1 — enveloppe portée de 40 à 100 s en même temps que la borne (60→120) et le filet (57→100) :
# à 40 s elle devenait une limite BASSE orpheline qui AFFAMAIT le 2ᵉ passage (repli de récupération) sur la
# prod ~1,7× plus lente, alors que la borne autorise désormais 120 s. Le repli ne fait qu'AJOUTER des
# faisables quand le 1ᵉʳ passage n'en a trouvé aucun → le résultat ne peut pas BAISSER. On garde ~20 s de
# marge sous la borne (100 vs 120) pour le post-traitement, comme l'ancien ratio 40 vs 60.
_ENVELOPPE_CALCUL_S = 100.0


def _budget_repli(terrain, restant: float | None = None) -> int:
    """Budget du 2ᵉ passage « faisable-probable », ADAPTÉ à la taille d'assiette MAIS plafonné par le temps
    `restant` sous l'enveloppe globale. Le repli s'arrête de toute façon dès 3 faisables (early-stop) : ce
    budget ne borne QUE les assiettes vraiment non récupérables, qu'on veut faire échouer VITE et proprement
    (libellé honnête), sans empiler un 2ᵉ budget plein sur le 1er."""
    # ETUDE-FORMES-3 — NOMBRE de candidats (déterministe), plus des secondes : la grille entière du repli,
    # plafonnée comme le 1ᵉʳ passage ; l'early-stop à 3 faisables l'arrête bien avant sur les assiettes qui tiennent.
    from ..config import get_settings
    return int(get_settings().etude_grille_max_candidats)


def _rechercher_avec_repli(terrain, regles, conv, objectif, **kw):
    """DOCS-1 (décision Vic) — corrige le FAUX « simulation impossible » sur les grandes assiettes. La
    recherche objectif (INCHANGÉE) tourne d'abord : une parcelle qui réussit garde EXACTEMENT son scénario
    (zéro régression). Si — et seulement si — elle épuise le budget SANS aucun faisable sur une assiette
    NON étroite (le défaut : le budget manque pour atteindre les configurations qui tiennent), un 2ᵉ passage
    « faisable-probable » (petite emprise d'abord, budget adapté à la taille) récupère l'implantation.
    Le repli ne démarre QUE s'il reste assez de temps sous l'enveloppe globale (sinon la parcelle est trop
    lourde pour tenir dans la borne : on rend le libellé honnête « recherche non aboutie »)."""
    import os
    faisables, candidats = _rechercher(terrain, regles, conv, objectif, **kw)
    repli_actif = os.environ.get("LABUSE_ETUDE_REPLI", "1") != "0"  # kill-switch (1 = actif, défaut)
    # Le repli se déclenche sur le CRITÈRE DE TEMPS (budget atteint sans faisable), pas sur la taille :
    # une assiette de 1 200 m² peut aussi être affamée par la grille fine. Seule garde : qu'il reste assez
    # de marge sous l'enveloppe globale pour tenter le 2ᵉ passage sans franchir la borne API.
    if repli_actif and not faisables and getattr(terrain, "grille_budget_atteint", False):
        terrain.repli_faisable_probable = True
        f2, c2 = _rechercher(terrain, regles, conv, objectif,
                             ordre="faisable_probable", budget_override=_budget_repli(terrain), **kw)
        if f2:
            faisables, candidats = f2, candidats + c2
    return faisables, candidats


def _scenario_vide(terrain, conv, regles, objectif, candidats) -> Scenario:
    frame = Frame.depuis(terrain.zone_implantation)
    scene = scene_depuis(terrain, frame)
    scene.finaliser_monde()
    cap = cap_mod.calculer(scene, conv, regles, terrain)
    controles = ctrl_mod.controles_reglementaires(scene, terrain, conv, cap, regles)
    checks = ctrl_mod.verifier_geometrie(scene, terrain, conv, cap, regles)
    return Scenario(terrain, conv, regles, scene, cap, controles, checks,
                    "simulation impossible", "—", 0, objectif, candidats, terrain.note_limites)


def _paquet_en_scenario(terrain, conv, regles, objectif, candidats, item) -> Scenario:
    _clef_, paquet, forme, niveaux, _frac = item
    scene, cap, controles, checks, _geo, statut = paquet
    # ETUDE-FORMES-2 (point 2) — le scénario porte la profondeur DE SA scène (essai de profondeur).
    conv = getattr(scene, "__dict__", {}).get("conv_etude") or conv
    # ETUDE-REPRISE-1 (étape 2) — le scénario porte le terrain DE SON candidat (zone selon la hauteur,
    # limites posées en mitoyenneté) : plan, contrôles et légende décrivent la même implantation.
    terrain = getattr(scene, "__dict__", {}).get("terrain_etude") or terrain
    # CAPACITE-1 (D1) — AFFICHAGE : la faisabilité/le statut ci-dessus sont DÉJÀ décidés (verdict
    # géométrique du moteur) ; on n'ajuste QUE la ligne affichée du contrôle de stationnement (barème
    # par logement → « À confirmer », jamais « Réussi » avec une règle qui ne s'applique pas).
    ctrl_mod.afficher_stationnement_a_confirmer(controles, regles)
    return Scenario(terrain, conv, regles, scene, cap, controles, checks, statut, forme, niveaux,
                    objectif, candidats, terrain.note_limites)


def etudier(session=None, *, idus: Optional[list[str]] = None, zone: Optional[str] = None,
            objectif: str = "equilibre", conv_path=None, conv: Optional[Conventions] = None,
            avec_pente: bool = True) -> Scenario:
    """Le MEILLEUR scénario (API historique, utilisée par les tests `reel`). `conv` permet de
    passer des conventions déjà construites (hypothèses surchargées) ; sinon chargées du YAML."""
    idus = idus or IDUS_ETANG_SALE
    conv = conv or charger_conventions(conv_path)
    terrain, regles, _zone = _charger(session, idus, zone, conv, avec_pente)
    faisables, candidats = _rechercher(terrain, regles, conv, objectif)
    if not faisables:
        return _scenario_vide(terrain, conv, regles, objectif, candidats)
    return _paquet_en_scenario(terrain, conv, regles, objectif, candidats, faisables[0])


def etudier_multi(session=None, *, idus: Optional[list[str]] = None, zone: Optional[str] = None,
                  objectif: str = "equilibre", conv_path=None, conv: Optional[Conventions] = None,
                  avec_pente: bool = True, programme: Optional[dict[str, int]] = None,
                  repartition: Optional[list[str]] = None, max_scenarios: int = 3):
    """Jusqu'à `max_scenarios` scénarios FAISABLES, GÉOMÉTRIQUEMENT DISTINCTS (signature forme+niveaux)
    et classés par l'objectif. Renvoie (scenarios, message, terrain, regles, conv).

    - Aucun faisable            → ([], "simulation impossible : …", terrain, regles, conv).
    - `programme` (demande par type) : ne garde que les candidats qui CONTIENNENT la demande ; si
      aucun ne la contient → ([], "ne tient pas : …", terrain, regles, conv) en nommant ce qui plafonne.
    """
    idus = idus or IDUS_ETANG_SALE
    conv = conv or charger_conventions(conv_path)
    terrain, regles, _zone = _charger(session, idus, zone, conv, avec_pente)
    # zone d'implantation vide ou minuscule (après reculs/PPR) : rien à chercher, pas de crash.
    # ETUDE-REPRISE-1 — jamais de capacité sans règle validée : hauteur ou recul non validés → refus motivé.
    _manque = regles_manquantes_pour_chiffrer(regles)
    if _manque:
        raise EtudeHorsPerimetre(
            "regles_non_validees",
            f"Capacité non chiffrée : vérification manquante pour la zone {regles.zone} ({', '.join(_manque)}) "
            f"(règlement non encore lu article par article). LABUSE ne dessine pas de programme sans ces règles.",
            zone_dominante=regles.zone, terrain=terrain)
    zi = terrain.zone_implantation
    if zi is None or zi.is_empty or terrain.aire_zone_m2 < 60:
        return [], _message_impossible(terrain, regles, [], conv), terrain, regles, conv
    faisables, candidats = _rechercher_avec_repli(terrain, regles, conv, objectif, repartition=repartition)

    if not faisables:
        return [], _message_impossible(terrain, regles, candidats, conv), terrain, regles, conv

    if programme:
        couvrants = [it for it in faisables if _contient(it[1][1], programme)]
        if not couvrants:
            return [], _message_ne_tient_pas(faisables, programme, regles, conv), terrain, regles, conv
        faisables = couvrants

    # IMPLANTATION-4 (scénarios dominés) — ne proposer que des scénarios NON DOMINÉS (filtre de Pareto
    # sur logements, surface habitable, simplicité=moins de bâtiments ; les places ne comptent pas).
    # `faisables` est déjà trié par l'objectif (meilleur d'abord) → A reste le meilleur pour l'objectif.
    survivants = _pareto(faisables)

    choisis = [_paquet_en_scenario(terrain, conv, regles, objectif, candidats, it)
               for it in survivants[:max_scenarios]]
    return choisis, None, terrain, regles, conv


def _n_batiments(scene) -> int:
    """Nombre de bâtiments DESSINÉS (emprises). Sert la « simplicité » (moins de bâtiments = plus
    simple) du filtre de Pareto et la règle de distance mono-bâtiment."""
    return sum(1 for o in scene.objets if o.kind == "batiment_emprise")


def _logts_it(it) -> int:
    return it[1][1].logements


def _depassement(faisables, programme: dict[str, int]) -> dict:
    """La demande ne tient pas entièrement : combien de logements tiennent par type, lesquels manquent
    (au MIEUX atteignable sur l'ensemble des candidats faisables). Jamais « impossible » sans ce chiffre."""
    max_par_type: dict[str, int] = {}
    for it in faisables:
        for t, n in it[1][1].par_type.items():
            max_par_type[t] = max(max_par_type.get(t, 0), n)
    tiennent = {t: min(programme[t], max_par_type.get(t, 0)) for t in programme if programme[t] > 0}
    manquent = {t: programme[t] - tiennent.get(t, 0) for t in programme if programme[t] - tiennent.get(t, 0) > 0}
    return {
        "demande": {t: n for t, n in programme.items() if n > 0},
        "tiennent": tiennent,
        "manquent": manquent,
        "total_demande": sum(n for n in programme.values() if n > 0),
        "total_tiennent": sum(tiennent.values()),
    }


def _metrique_it(it) -> tuple:
    """Métrique de Pareto d'un candidat : (logements, SHAB, nb de bâtiments)."""
    return (it[1][1].logements, it[1][1].shab_estimee_m2, _n_batiments(it[1][0]))


def _sig_it(it) -> tuple:
    return (it[2], it[3])   # (forme, niveaux)


def _roles(base: list, programme: Optional[dict[str, int]]) -> list[tuple[str, object, Optional[str]]]:
    """Les 3 rôles mandat, chacun = (role, candidat ou None, raison d'absence ou None).

    votre_programme = le plus serré qui tient la demande (au mieux si dépassement). optimisation =
    max logements, DISTINCT de votre_programme. alternative = un candidat DISTINCT, **jamais dominé**
    par optimisation ni votre_programme, et jamais un doublon de l'optimisation ; s'il n'en existe pas
    d'utile, l'onglet reste mais dit pourquoi. Même logique pour une variante absente. Pas de 2ᵉ recherche."""
    if not base:
        return [("votre_programme", None, "Aucune implantation ne passe les contrôles sur cette assiette."),
                ("optimisation", None, None), ("alternative", None, None)]
    by_max = sorted(base, key=lambda it: (_logts_it(it), -_n_batiments(it[1][0]), -it[3]), reverse=True)
    if programme:
        couvr = [it for it in base if _contient(it[1][1], programme)]
        # ETUDE-PRO-1 (essai 3) — aucune implantation ne tient toute la demande : « votre programme » est celle
        # qui en TIENT le plus (type par type, min(demandé, dessiné)), puis le plus de logements — et non plus
        # le plus grand total, qui pouvait remplacer les T4 demandés par des T2 (le banc mesure les « tenus »).
        votre = (sorted(couvr, key=lambda it: (_logts_it(it), _n_batiments(it[1][0]), it[3]))[0]
                 if couvr else max(base, key=lambda it: (_tenus(it[1][1], programme), _logts_it(it),
                                                         -_n_batiments(it[1][0]), -it[3])))
    else:
        votre = base[0]
    out: list[tuple[str, object, Optional[str]]] = [("votre_programme", votre, None)]
    seen = {_sig_it(votre)}
    m_votre = _metrique_it(votre)

    # Optimisation : la MEILLEURE occupation, distincte et STRICTEMENT meilleure que « votre programme »
    # (ni doublon, ni dominée par lui) — sinon il n'y a rien à optimiser, et on le dit.
    # ETUDE-REPRISE-1 — une « Optimisation » a STRICTEMENT plus de logements que « Votre programme » (la
    # demande quand elle tient, sinon le plan retenu) : jamais un plan plus petit sous ce nom.
    seuil = (sum(n for n in programme.values() if n > 0)
             if (programme and _contient(votre[1][1], programme)) else _logts_it(votre))
    optim = next((it for it in by_max if _sig_it(it) not in seen and _logts_it(it) > seuil
                  and _metrique_it(it) != m_votre and not _domine(m_votre, _metrique_it(it))), None)
    if optim is not None:
        out.append(("optimisation", optim, None)); seen.add(_sig_it(optim))
    else:
        out.append(("optimisation", None, "Votre programme atteint déjà le maximum sur ce terrain."))

    # Alternative : distincte, NON dominée par optimisation NI par votre programme, et NON un doublon
    # (mêmes logements/SHAB/bâtiments) de l'une ou l'autre — sinon elle n'apporte rien.
    m_optim = _metrique_it(optim) if optim is not None else None
    utiles = [it for it in by_max if _sig_it(it) not in seen
              and _metrique_it(it) != m_votre and _metrique_it(it) != m_optim
              and not _domine(m_votre, _metrique_it(it))
              and not (m_optim and _domine(m_optim, _metrique_it(it)))]
    if utiles:
        # on préfère une AUTRE FORME que « votre programme », puis le plus de logements.
        alt = sorted(utiles, key=lambda it: (it[2] != votre[2], _logts_it(it)), reverse=True)[0]
        out.append(("alternative", alt, None))
    else:
        out.append(("alternative", None, "Aucune autre forme ne fait mieux que l'optimisation sur ce terrain."))
    return out


# DOCS-COHERENCE-1 (F6) — destinations ouvrant le plafond L151-35 (1° à 3° de L151-34).
_L15134_F6 = {"social", "senior", "etudiante"}
_CAT_L15134 = {"social": "logement locatif aidé (L151-34, 1°)",
               "senior": "établissement pour personnes âgées (L151-34, 2°)",
               "etudiante": "résidence universitaire (L151-34, 3°)"}


def _tcsp_dist_m(session, idus) -> Optional[int]:
    """Distance (m) à la plus proche STATION de transport collectif en site propre (TCSP). L151-35/36
    visent une gare / un transport guidé / un site propre « bien desservi » — PAS un simple arrêt de bus
    (`transport_arret`), qui ne déclenche donc pas le plafond. None si inconnu."""
    if session is None or not idus:
        return None
    try:
        from sqlalchemy import text
        return session.execute(text(
            "SELECT min(round(ST_Distance(s.geom_2975, p.geom_2975))::int) FROM parcels p, spatial_layers s "
            "WHERE p.idu = ANY(:i) AND s.kind = 'tcsp_station' AND s.geom_2975 IS NOT NULL"),
            {"i": list(idus)}).scalar()
    except Exception:  # noqa: BLE001
        return None


def attacher_plafond_national(session, idus, type_projet, regles):
    """ETUDE-REPRISE-5 — barème APPLIQUÉ par le calcul : le plafond national (L151-35) est attaché au barème local
    validé quand il s'applique d'office (univ/âgées 0,5, aidé 1). Fonction UNIQUE, appelée par le calcul
    (`etudier_complet`) ET par la jauge rapide (`service.jauge_payload`)."""
    if not (type_projet and regles.stationnement.validee):
        return regles
    r = _plafond_l151(session, idus, type_projet, regles.stationnement)
    if r is None or r[0] is None:
        return regles
    plaf = {"ratio": r[0], "article": r[1], "citation": r[2]}
    return replace(regles, stationnement=replace(regles.stationnement, plafond_national=plaf))


def _plafond_l151(session, idus, type_projet, bareme):
    """F6 — plafond de stationnement du Code de l'urbanisme s'il est PLUS restrictif que le PLU. Rend
    (ratio, article, citation) ou None. L151-35 (résid. univ/social/RPA) : ≤ 1 /logt, ≤ 0,5 si < 800 m
    d'un transport collectif bien desservi. L151-36 (autres logements) : ≤ 1 si < 800 m.
    FAISA-REGLES-1 (E-056) — rayon porté de 500 à 800 m par la loi n° 2025-1129 du 26 novembre 2025."""
    dist = _tcsp_dist_m(session, idus)
    sous_800 = dist is not None and dist < 800
    if type_projet in _L15134_F6:
        # ETUDE-STATIONNEMENT-FIX-3 (LOT 3) — L151-35 distingue les catégories : le logement locatif AIDÉ est
        # plafonné à 1 place/logt (0,5 si < 800 m d'un TCSP BIEN DESSERVI) ; les RÉSIDENCES UNIVERSITAIRES et
        # les établissements pour PERSONNES ÂGÉES sont plafonnés à 0,5 place/logt (règle propre à ces usages).
        # ETUDE-STATIONNEMENT-FIX-4 (LOT 2) — le 0,5 du logement AIDÉ dépend de la QUALITÉ de la desserte, que
        # LABUSE ne connaît pas (seule la distance est mesurée) : il n'est PLUS appliqué d'office. Par défaut le
        # plafond aidé reste à 1 /logt (base L151-35) ; le 0,5 est porté comme POSSIBLE « si la desserte le
        # permet » (champ `conditionnel`), affiché mais non imposé. Univ/âgées : 0,5 ferme (usage, pas desserte).
        if type_projet in ("senior", "etudiante"):
            cap, conditionnel = 0.5, None
        else:
            cap = 1.0
            conditionnel = 0.5 if sous_800 else None
        art = "L151-35"
        cat = _CAT_L15134.get(type_projet, "catégorie L151-34")
        _cond = (f" ; plafond de 0,5 place/logement POSSIBLE si la qualité de la desserte (transport collectif "
                 f"bien desservi, < 800 m, loi 2025-1129) est ÉTABLIE — non imposé d'office"
                 if conditionnel else "")
        cite = (f"Code de l'urbanisme L151-35 : pour une {cat}, il ne peut être exigé plus de {cap:g} "
                f"aire de stationnement par logement" + _cond
                + " — le PLU ne s'applique que s'il est plus favorable ; éligibilité de la catégorie à confirmer.")
    elif type_projet == "collectif" and sous_800:
        # L151-36 collectif : le plafond de 1 /logt tient à la seule desserte (< 800 m bien desservie) → lui
        # aussi CONDITIONNEL (qualité non établie par LABUSE) : non imposé d'office, affiché comme possible.
        cap, conditionnel, art = None, 1.0, "L151-36"
        cite = ("Code de l'urbanisme L151-36 : à moins de 800 m d'un transport collectif bien desservi (loi "
                "2025-1129 du 26/11/2025), il ne peut être exigé plus de 1 aire de stationnement par logement "
                "— plafond POSSIBLE si la qualité de la desserte est établie, non imposé d'office.")
    else:
        return None
    return cap, art, cite, conditionnel


def _optimiser_collectif(faisables, programme, conv, objectif, regles_courantes, *, stationnement_mode,
                         niveaux_sous_sol, type_projet, repartition):
    """Budget propre d'allocation globale et de co-conception avec le parking.

    Ajoute des candidats ; ne remplace ni les règles ni les variantes historiques.
    Les programmes spécialisés (duplex, RDC d'activité) restent à leur moteur.
    """
    from copy import copy
    from .collectif import optimiser_plateaux, variantes_enveloppes, enveloppes_parking
    from .geometrie import Objet
    from .incendie import conv_pour_famille
    if not faisables or conv.rdc_activite or any(conv.modules[t].duplex for t in programme):
        return [], []
    nouveaux, candidats = [], []
    vus = set()
    graines = []
    for it in sorted(faisables, key=lambda x:x[0], reverse=True):
        sc = it[1][0]
        if any(o.comble for o in sc.of("module")):
            continue
        cv = getattr(sc, "conv_etude", conv)
        signature = (it[3], cv.profondeur_m, tuple(o.geom_local.wkb for o in sc.of("batiment_emprise")))
        if signature in vus:
            continue
        vus.add(signature)
        graines.append((it, cv))
        if len(graines) >= 3:
            break

    def jouer(env, cv, it, parking=None):
        sc = it[1][0]
        terrain = sc.terrain_etude
        regles = regles_courantes
        cv = conv_pour_famille(cv, it[3])
        preparee = optimiser_plateaux(env, cv, programme, it[3])
        if preparee is None:
            return
        if parking is not None:
            preparee.objets.extend(parking.objets)
            preparee.stationnement_reserve = True
            preparee.stationnement_note = parking.stationnement_note
            preparee.acces_ppr_rouge_m2 = parking.acces_ppr_rouge_m2
        paquet, cand = _evaluer(terrain, sc.frame, cv, regles, "composition_conjointe", it[3], 1.0,
                               repartition=repartition, stationnement_mode=stationnement_mode,
                               niveaux_sous_sol=niveaux_sous_sol, type_projet=type_projet,
                               scene_preparee=preparee)
        candidats.append(cand)
        if paquet is not None and not any(c.resultat == ctrl_mod.ECHOUE for c in paquet[2]):
            paquet[0].conv_etude = cv
            nouveaux.append((_clef(objectif, paquet[-1], paquet[1], it[3], "composition_conjointe", 1.0),
                             paquet, "composition_conjointe", it[3], 1.0))

    for it, cv in graines:
        sc = it[1][0]
        ecart = max(cv.retrait_inter_barre_m, ctrl_mod.distance_requise(
                    regles_courantes.distance_constructions, it[3], cv)[0]) if regles_courantes.distance_constructions.est_chiffrable else cv.retrait_inter_barre_m
        jouer(sc, cv, it)
        for env in variantes_enveloppes(sc, cv, ecart):
            jouer(env, cv, it)
    if stationnement_mode == "aerien" and graines:
        it, _ = graines[0]
        sc = it[1][0]
        for d in dict.fromkeys((conv.profondeur_m, *conv.profondeurs_essai)):
            cv = conv_pour_famille(replace(conv, profondeur_m=d, profondeurs_essai=()), it[3])
            ecart = max(cv.retrait_inter_barre_m, ctrl_mod.distance_requise(
                        regles_courantes.distance_constructions, it[3], cv)[0]) if regles_courantes.distance_constructions.est_chiffrable else cv.retrait_inter_barre_m
            demande = copy(sc)
            demande.objets = [Objet("module", sc.zone_local, niveau=0, type_logement=t)
                              for t,n in programme.items() for _ in range(n)]
            cible = cap_mod._places_imposees(demande, cv, regles_courantes, type_projet)[0]
            if not cible:
                continue
            options = list(enveloppes_parking(sc, cv, it[3], repartition, ecart, cible))
            # Présélection géométrique par profondeur : aucune capacité annoncée à ce stade.
            # Les candidats sélectionnés sont alloués puis contrôlés intégralement.
            options.sort(key=lambda ep: sum(o.geom_local.area for o in ep[0].of("batiment_emprise")), reverse=True)
            distincts = set()
            retenus = 0
            for env, parking in options:
                sig = tuple(o.geom_local.wkb for o in env.of("batiment_emprise"))
                if sig in distincts:
                    continue
                distincts.add(sig)
                jouer(env, cv, it, parking)
                retenus += 1
                if retenus >= 4:
                    break
    if stationnement_mode == "aerien" and graines:
        from .ailes import essais as essais_ailes

        def couverture(item):
            repart = item[1][1].par_type
            return sum(min(n, repart.get(t, 0)) for t, n in programme.items())

        depart = max([*faisables, *nouveaux], key=couverture)
        sc = depart[1][0]
        if sc.morceaux_local and couverture(depart) < sum(programme.values()) and not sc.of("rdc_activite"):
            niv = depart[3]
            cv = conv_pour_famille(getattr(sc, "conv_etude", conv), niv)
            dc = regles_courantes.distance_constructions
            ecart = max(cv.retrait_inter_barre_m, ctrl_mod.distance_requise(dc, niv, cv)[0]
                        if dc.est_chiffrable else 0)
            forme = "ailes_cage_partagee"
            for essai in essais_ailes(sc, cv, programme, niv, ecart):
                modules = cap_mod._logements_par_type(essai.of("module"), cv)
                avant = sum(min(n, modules.get(t,0)) for t,n in programme.items())
                paquet, cand = _evaluer(sc.terrain_etude, sc.frame, cv, regles_courantes, forme, niv, 1.,
                                        repartition=repartition, stationnement_mode=stationnement_mode,
                                        type_projet=type_projet, scene_preparee=essai)
                cand.programme_avant_parking = avant
                candidats.append(cand)
                if paquet is not None and not any(c.resultat == ctrl_mod.ECHOUE for c in paquet[2]):
                    paquet[0].conv_etude = cv
                    cand.programme_apres_controles = sum(min(n,paquet[1].par_type.get(t,0)) for t,n in programme.items())
                    nouveaux.append((_clef(objectif, paquet[-1], paquet[1], niv, forme, 1.), paquet, forme, niv, 1.))
            # Conserver même une recherche sans rectangle admissible.
            sc.terrain_etude.essais_ailes = sum(c.forme == forme for c in candidats)
    return nouveaux, candidats


def _conventions_desserte(conv, regles, programme, stationnement_mode):
    desserte = getattr(regles, "desserte", None) or {}
    largeur = desserte.get("largeur_min_m")
    if stationnement_mode != "aerien" or not largeur or not programme:
        return conv
    if sum(programme.values()) < int(desserte.get("seuil_logements") or 0):
        return conv
    return replace(conv, passage_desserte_m=largeur,
                   acces_largeur_m=max(conv.acces_largeur_m, largeur),
                   allee_largeur_m=max(conv.allee_largeur_m, largeur))


def etudier_complet(session=None, *, idus: Optional[list[str]] = None, zone: Optional[str] = None,
                    objectif: str = "equilibre", conv: Optional[Conventions] = None,
                    avec_pente: bool = True, programme: Optional[dict[str, int]] = None,
                    repartition: Optional[list[str]] = None, max_scenarios: int = 3,
                    stationnement_ratio: Optional[float] = None, stationnement_mode: str = "aerien",
                    niveaux_sous_sol: int = 1, type_projet: Optional[str] = None, maximum=None, cotes=None):
    """ETUDE-V6 (Lot B) — UN SEUL passage de recherche, deux vues :
    `scenarios` = sémantique historique (Pareto des candidats couvrant la demande ; [] si la demande
    ne tient pas), et `variantes` = les 3 rôles du mandat (best-effort si dépassement). Renvoie
    (scenarios, variantes, depassement, message, terrain, regles, conv).

    ETUDE-V6 (Lot C) — `stationnement_ratio` (ex. 0,5) remplace le barème servi par un plafond par
    logement, pour chiffrer la capacité SOUS un régime réduit (plafond national L151-35, à confirmer)."""
    idus = idus or IDUS_ETANG_SALE
    conv = conv or charger_conventions()
    terrain, regles, _zone = _charger(session, idus, zone, conv, avec_pente)
    if type_projet == "foyers":
        from .ppr_bleu import cle
        if not regles.stationnement or not regles.stationnement.has_destination("senior"):
            raise ValueError("Barème de stationnement des foyers non établi dans cette zone.")
        if any(cle(z["attrs"]) in {("97411", "2012-10-17", k) for k in ("B2", "RB2")}
               and z["geom"].area > 0 for z in terrain.ppr_zones):
            raise ValueError("PPR § 8.1 p. 53-54 · établissement sensible interdit en B2. Implantation hors de cette zone à établir.")
    conv = _conventions_desserte(conv, regles, programme, stationnement_mode)
    # DOCS-COHERENCE-1 (F6, décision Vic) — plafond national du Code de l'urbanisme appliqué quand il
    # est PLUS restrictif que le PLU (« le PLU ne s'applique que s'il est plus favorable »). L151-35 :
    # logements aidés / résidences universitaires / RPA → au plus 1 place/logement, 0,5 si < 500 m d'un
    # transport collectif bien desservi. L151-36 : autres logements < 500 m → au plus 1. On remplace
    # alors le barème servi par ce plafond, et la citation dit la règle RETENUE (loi, article).
    _art151, _cite151 = "L151-35 (plafond national)", None
    from dataclasses import replace
    from .regles import BaremeStationnement, DESTINATION_PAR_PROJET
    # ETUDE-STATIONNEMENT-FIX-2 (LOT 2) — le plafond national (L151-35/36) est un PLAFOND : il ne peut que
    # faire BAISSER l'exigence locale, jamais la relever, et il s'applique MÊME quand le PLU sert une ligne
    # dédiée (contrairement à FIX-1 qui le court-circuitait sur ligne dédiée). On l'ATTACHE donc au barème
    # typé comme une borne (`plafond_national`), et `exiger` retient le min. Il ne REMPLACE le barème que
    # (a) sur demande explicite de l'UI (`stationnement_ratio` passé) ou (b) quand il n'y a PAS de barème
    # local validé — pour pouvoir chiffrer une capacité sous régime réduit.
    _plaf = None
    _art151, _cite151 = "L151-35 (plafond national)", None
    if stationnement_ratio is None and type_projet:
        _r151 = _plafond_l151(session, idus, type_projet, regles.stationnement)
        if _r151 is not None:
            _ratio, _art151, _cite151, _cond151 = _r151
            # ETUDE-STATIONNEMENT-FIX-4 (LOT 2) — on n'attache le plafond comme BORNE que s'il est APPLIQUÉ
            # d'office (`_ratio` non None : univ/âgées 0,5, ou base aidée 1). Le plafond CONDITIONNEL à la
            # desserte (social 0,5, collectif 1) n'est PAS imposé ; il reste affiché « possible si desserte
            # établie » par `_stationnement_regimes`. L'exigence locale est donc gardée par défaut.
            if _ratio is not None:
                _plaf = {"ratio": _ratio, "article": _art151, "citation": _cite151}
    if stationnement_ratio is not None:
        # régime réduit choisi dans l'UI : on remplace le barème par le plafond par logement.
        regles = replace(regles, stationnement=BaremeStationnement(
            validee=True, mode="par_logement", base=None, arrondi="superieur",
            flat_places=stationnement_ratio, lignes=(), article=_art151,
            page_pdf=None, citation=_cite151 or f"plafond {stationnement_ratio:g} place / logement sous condition d'éligibilité"))
    elif _plaf is not None and regles.stationnement.validee:
        # barème local validé : on l'ATTACHE comme borne (ne relève jamais, s'applique à la ligne dédiée).
        # ETUDE-REPRISE-5 — par la fonction unique partagée avec la jauge.
        regles = attacher_plafond_national(session, idus, type_projet, regles)
    # ETUDE-STATIONNEMENT-FIX-3 (LOT 3) — barème local ABSENT : le plafond national NE DEVIENT JAMAIS un
    # minimum « validé ». C'est un MAXIMUM : sans minimum local, le stationnement reste « non vérifié » et le
    # plafond n'est affiché que comme borne « à confirmer » (par `_stationnement_regimes.plafond_national`).
    # (Avant, on fabriquait un barème validee=True au ratio du plafond → le plafond servait de minimum, faux.)
    # ETUDE-REPRISE-1 — jamais de capacité sans règle validée : hauteur ou recul non validés → refus motivé.
    _manque = regles_manquantes_pour_chiffrer(regles)
    if _manque:
        raise EtudeHorsPerimetre(
            "regles_non_validees",
            f"Capacité non chiffrée : vérification manquante pour la zone {regles.zone} ({', '.join(_manque)}) "
            f"(règlement non encore lu article par article). LABUSE ne dessine pas de programme sans ces règles.",
            zone_dominante=regles.zone, terrain=terrain)
    zi = terrain.zone_implantation
    if zi is None or zi.is_empty or terrain.aire_zone_m2 < 60:
        return ([], [], None,
                _message_impossible(terrain, regles, [], conv, stationnement_mode),
                terrain, regles, conv, None)
    individuel = type_projet == "maisons"
    conjointe = getattr(cotes, "recherche_conjointe", False)
    if conjointe:
        from .socle import chercher as chercher_socle
        from .relief_terrain import charger_projet as lire_relief
        cotes.fond = lire_relief(session, terrain)
        candidats = []
        faisables = []
        if cotes.fond is not None:
            args = (terrain, regles, conv, repartition, maximum, type_projet or "collectif", objectif, cotes)
            if stationnement_mode == "rdc":
                faisables = chercher_socle(*args)
            else:
                from .corps import chercher as chercher_corps
                faisables = chercher_corps(*args, stationnement_mode, niveaux_sous_sol)
    elif individuel:
        from .maisons import rechercher
        from .relief_terrain import charger_projet as lire_relief
        cotes.fond = lire_relief(session, terrain)
        faisables, candidats = rechercher(terrain, regles, conv, objectif, cotes.fond)
    else:
        faisables, candidats = _rechercher_avec_repli(terrain, regles, conv, objectif, repartition=repartition,
                                                      stationnement_mode=stationnement_mode,
                                                      niveaux_sous_sol=niveaux_sous_sol,
                                                      type_projet=(type_projet or "collectif"), maximum=maximum)
    # ETUDE-REPRISE-1 (étape 2) — IMPLANTATION EN LIMITE SÉPARATIVE quand l'article (cité, conditions
    # modélisées) l'autorise : la même recherche est rejouée sur chaque variante de limites mitoyennes, et les
    # candidats faisables sont réunis (le meilleur l'emporte selon l'objectif, comme d'habitude).
    from dataclasses import replace as _rp
    limites_a_rejouer = []
    for _var in (() if individuel or conjointe else variantes_mitoyennes(terrain, getattr(regles, "implantation_limite", None))):
        _tv = _rp(terrain, mitoyennes=_var)
        _tv.__dict__.pop("_zones_hauteur", None)
        _f2, _c2 = _rechercher_avec_repli(_tv, regles, conv, objectif, repartition=repartition,
                                          stationnement_mode=stationnement_mode, niveaux_sous_sol=niveaux_sous_sol,
                                          type_projet=(type_projet or "collectif"), maximum=maximum)
        # Une enveloppe en limite peut loger la demande mais pas toutes les
        # places d'un étage complet. La rejouer avec les quantités exactes.
        if programme and any(c.logements >= sum(programme.values()) for c in _c2):
            limites_a_rejouer.append(_tv)
        faisables = faisables + _f2
        candidats = candidats + _c2
    if not conjointe and maximum and type_projet == "collectif":
        from .urbain import chercher
        faisables.extend(chercher(terrain, regles, conv, repartition, maximum, stationnement_mode,
                                  niveaux_sous_sol, objectif))
    faisables.sort(key=lambda it: it[0], reverse=True)
    if not faisables:
        return ([], [], None,
                _message_impossible(terrain, regles, candidats, conv, stationnement_mode),
                terrain, regles, conv, None)

    if programme and not maximum:
        ajouts, essais = _optimiser_collectif(faisables, programme, conv, objectif, regles,
                                              stationnement_mode=stationnement_mode,
                                              niveaux_sous_sol=niveaux_sous_sol,
                                              type_projet=type_projet or "collectif", repartition=repartition)
        faisables.extend(ajouts)
        candidats.extend(essais)
        faisables.sort(key=lambda it: it[0], reverse=True)
    if getattr(conv, "commande", None):
        faisables = [item for item in faisables if conv.commande.conforme(item[1][1], item[1][0], conv)]
        if not faisables:
            return ([], [], None, "Aucun plan conforme à la commande.", terrain, regles, conv, None)
    if maximum and cotes is not None:
        from .capacite_terrain import choisir
        from .relief_terrain import charger_projet as lire_relief
        if not individuel and not conjointe:
            cotes.fond = lire_relief(session, terrain)
        adaptes, cotes.comparaison = choisir(faisables, cotes, regles, conv)
        bilan = cotes.comparaison
        if (not conjointe and not individuel and cotes.fond is not None and not maximum.fixes and not conv.rdc_activite
                and bilan["examines"] and (not bilan["initial"] or any(b["denivele_m"] >= b["limite_m"] for b in bilan["initial"])
                or bilan["capacite_terrain"] != bilan["maximum_reglementaire"]
                or any(not h["conforme"] for b in bilan["initial"] for h in b["a_plat"]))):
            from .capacite_terrain import composer
            etages = composer(faisables, cotes, regles, conv, objectif, repartition, stationnement_mode,
                              niveaux_sous_sol, type_projet or "collectif")
            if etages:
                adaptes, cotes.comparaison = choisir(faisables + etages, cotes, regles, conv)
            from collections import Counter
            cotes.comparaison["essais_replats"] = dict(Counter(it[1][0].implantation_pente for it in etages))
        if type_projet == "collectif_villas":
            from .maisons import completer_collectif
            mixtes = completer_collectif(adaptes, regles, conv, objectif, repartition,
                                          stationnement_mode, niveaux_sous_sol, cotes)
            if not mixtes:
                return ([], [], None, "Aucun plan combinant collectif et villas avec stationnement n’a été trouvé.",
                        terrain, regles, conv, None)
            faisables = mixtes
            adaptes, cotes.comparaison = choisir(mixtes, cotes, regles, conv)
        from .combles import applicable, explorer
        if not conjointe and adaptes and applicable(regles) and not individuel and not maximum.fixes and not conv.rdc_activite:
            toits = explorer(adaptes, regles, conv, objectif, repartition, stationnement_mode,
                             niveaux_sous_sol, type_projet or "collectif", cotes)
            if toits:
                avant_toits = cotes.comparaison
                essais = avant_toits.get("essais_replats")
                adaptes, cotes.comparaison = choisir(adaptes + toits, cotes, regles, conv)
                if avant_toits["maximum_reglementaire"] > cotes.comparaison["maximum_reglementaire"]:
                    for cle in ("maximum_reglementaire","initial"):
                        cotes.comparaison[cle] = avant_toits[cle]
                if essais:
                    cotes.comparaison["essais_replats"] = essais
        # Sans solution, conserver le dessin de référence hors prix, jamais
        # convertir l’absence de preuve en capacité nulle.
        faisables = adaptes or [_best_faisable(faisables)]
    if maximum:
        best = _best_faisable(faisables)
        faisables = [best, *(it for it in faisables if it is not best)]
    message, depassement = None, None
    couvrants = faisables
    if programme:
        couvrants = [it for it in faisables if _contient(it[1][1], programme)]
    if programme and not couvrants:
        # ETUDE-REPRISE-1 — la saisie ne dit jamais « ne tient pas » pour un programme qu'une implantation
        # AJUSTÉE à la demande exacte peut tenir (moins de modules → moins de places → plan faisable). 2ᵉ
        # recherche avec la demande en quantités imposées ; on ne la lance que si la 1ʳᵉ n'a rien couvert.
        from .programme_maximum import ProgrammeMaximum
        _exact = ProgrammeMaximum(fixes={t: n for t, n in programme.items() if n > 0}, parts={})
        faisables2, candidats2 = _rechercher_avec_repli(
            terrain, regles, conv, objectif, repartition=repartition, stationnement_mode=stationnement_mode,
            niveaux_sous_sol=niveaux_sous_sol, type_projet=(type_projet or "collectif"), maximum=_exact)
        for limite in limites_a_rejouer:
            if any(_contient(it[1][1], programme) for it in faisables2):
                break
            autres, essais = _rechercher_avec_repli(
                limite, regles, conv, objectif, repartition=repartition, stationnement_mode=stationnement_mode,
                niveaux_sous_sol=niveaux_sous_sol, type_projet=(type_projet or "collectif"), maximum=_exact)
            faisables2.extend(autres)
            candidats2.extend(essais)
        couvrants2 = [it for it in faisables2 if _contient(it[1][1], programme)]
        if couvrants2:
            couvrants = couvrants2
            faisables = faisables + faisables2
            candidats = candidats + candidats2

    if programme and not couvrants:
        message = _message_ne_tient_pas(faisables, programme, regles, conv)
        depassement = _depassement(faisables, programme)
        scenarios = []                       # vue historique : la demande ne tient pas
        base_var = faisables                 # variantes : best-effort
    else:
        scenarios = [_paquet_en_scenario(terrain, conv, regles, objectif, candidats, it)
                     for it in _pareto(couvrants)[:max_scenarios]]
        base_var = couvrants

    variantes = [(role,
                  _paquet_en_scenario(terrain, conv, regles, objectif, candidats, it) if it is not None else None,
                  reason)
                 for role, it, reason in _roles(base_var, programme)]
    # ETUDE-V6-2 (Lot 2/3) — CAPACITÉ MAXIMALE = le candidat FAISABLE au plus grand nombre de logements
    # de CETTE recherche (même répartition que la demande, donc ≥ toute variante dessinée, et stable :
    # deux demandes de même répartition → même maximum). Aucune 2ᵉ recherche → budget tenu, < 20 s.
    scn_max = _paquet_en_scenario(terrain, conv, regles, objectif, candidats, _best_faisable(faisables))
    return scenarios, variantes, depassement, message, terrain, regles, conv, scn_max


def limite_capacite(scenario, regles) -> Optional[str]:
    """IMPLANTATION-4 (recette Vic) — EN UNE LIGNE, ce qui PLAFONNE la capacité du scénario retenu
    (pourquoi pas plus de logements / pas plus haut). Lu dans la trace des candidats :

    - indiquer si les essais plus hauts n’ajoutent aucun logement ;
    - sinon, le motif dominant des candidats plus hauts INFAISABLES (stationnement / largeur de zone /
      distance entre bâtiments / hauteur) ;
    - en préfixe, le prospect quand la hauteur relative n'est pas chiffrée (hauteur bornée par prudence).
    """
    from collections import Counter

    cand = getattr(scenario, "candidats", None) or []
    niv0, logts0 = scenario.niveaux, scenario.capacite.logements
    best: dict[int, int] = {}
    for c in cand:
        if c.faisable:
            best[c.niveaux] = max(best.get(c.niveaux, 0), c.logements)
    plus_haut = [best[n] for n in best if n > niv0]
    monte = any(v > logts0 for v in plus_haut)

    # ETUDE-PRO-1 (essai 11) — dire le BON stationnement : en sous-sol, ce n'est pas « aérien » (T05 :
    # 27 places en sous-sol étaient annoncées « stationnement aérien »).
    _ss = getattr(getattr(scenario, "scene", None), "sous_sol", None) or {}
    _np = _ss.get("places") if isinstance(_ss, dict) else None
    _stat = (f"le stationnement (sous-sol de {_np} places)" if _np else "le stationnement aérien")
    raisons: list[str] = []
    if getattr(regles, "hauteur_non_chiffrable", False):
        raisons.append("le prospect (hauteur relative non chiffrée) borne la hauteur par prudence")
    if plus_haut and not monte:
        raisons.append("les implantations plus hautes testées ne dessinent pas davantage de logements")
    else:
        sup = [c for c in cand if c.niveaux > niv0 and not c.faisable and c.motif]
        motifs = Counter(mo.strip() for c in sup for mo in c.motif.split(";") if mo.strip())
        if motifs:
            top = motifs.most_common(1)[0][0].lower()
            if "stationnement" in top:
                raisons.append(_stat)
            elif "module" in top or "largeur" in top or "zone" in top or " l " in f" {top} ":
                raisons.append("la largeur de la zone d'implantation après reculs")
            elif "distance" in top:
                raisons.append("la distance entre bâtiments")
            elif "hauteur" in top:
                raisons.append("la hauteur réglementaire")
    return " ; ".join(raisons) or None


def message_aucune_implantation(scenario) -> str:
    """ETUDE-AUDIT-FIX-1 (relecture) — message honnête quand aucune implantation CRÉDIBLE n'a été trouvée
    (le meilleur candidat « faisable » est dégénéré : ≤ 1 logement, une barre réduite à un module). Plutôt
    que de se replier sur « 1 logement R+0 », on chiffre les candidats EXAMINÉS et on nomme la contrainte
    qui en écarte le PLUS souvent, lue dans la trace (chaque candidat écarté compte une fois par famille)."""
    from collections import Counter
    cand = (getattr(scenario, "candidats", None) or []) if scenario is not None else []
    n = len(cand)
    familles: Counter = Counter()
    for c in cand:
        if getattr(c, "faisable", False) or not getattr(c, "motif", ""):
            continue
        vues: set = set()
        for mo in c.motif.split(";"):
            mo = mo.strip().lower()
            if not mo:
                continue
            if ("allée" in mo or "allee" in mo or "dégagement" in mo or "degagement" in mo
                    or "module" in mo or "largeur" in mo or "⊆ assiette" in mo or "places/" in mo):
                vues.add("largeur insuffisante pour le bâtiment et l'allée de 5 m")
            elif "chevauchement" in mo:
                vues.add("espacement insuffisant entre les bâtiments")
            elif "hauteur" in mo:
                vues.add("hauteur réglementaire insuffisante pour un étage")
            elif "stationnement" in mo:
                vues.add("stationnement aérien impossible sur cette assiette")
            elif "distance" in mo:
                vues.add("distance réglementaire entre constructions")
        for f in vues:
            familles[f] += 1
    base = "Aucune implantation trouvée avec ces hypothèses"
    if n and familles:
        return (f"{base} — {n} candidats examinés ; "
                f"contrainte la plus fréquente : {familles.most_common(1)[0][0]}.")
    if n:
        return f"{base} — {n} candidats examinés."
    return f"{base}."


# ------------------------------------------------------------------ ETUDE-V6-2 (Lot 2)
def _best_faisable(faisables):
    """Le candidat FAISABLE maximal (plus de logements, puis moins de bâtiments, moins de niveaux).
    `faisables` = sortie de `_rechercher`. None si vide."""
    if not faisables:
        return None
    return max(faisables, key=lambda it: (it[1][1].logements, -_n_batiments(it[1][0]), -it[3]))


def facteurs_limitants(terrain, regles, conv, scenario_max, *, stationnement_mode="aerien") -> list[dict]:
    """ETUDE-V6-2 (Lot 2) — ce qui PLAFONNE la capacité, CLASSÉ par impact (logements perdus). Chaque
    impact est PROUVÉ par un contrefactuel ou chiffré depuis la trace ; un facteur sans impact mesuré
    n'est jamais présenté comme limitant. En particulier, on n'affirme « le stationnement limite » (ou
    « ne limite pas ») qu'après avoir rejoué SANS stationnement imposé et comparé le maximum de logements."""
    if scenario_max is None:
        return []
    logts0 = scenario_max.capacite.logements
    niv0 = scenario_max.niveaux
    cand = scenario_max.candidats or []
    facteurs: list[dict] = []
    sous_sol = stationnement_mode == "sous_sol"

    # (1) STATIONNEMENT — contrefactuel « sans places » LU DANS LA MÊME recherche (pas de 2ᵉ passage,
    # pour tenir le budget même sur une assiette lourde) : le maximum de logements si l'on IGNORE le
    # contrôle de stationnement (en sous-sol, l'emprise enterrée). Si c'est > au maximum réel, il plafonne.
    logts_sans = max((c.logements for c in cand if c.faisable_sans_stationnement), default=logts0)
    delta_stat = max(0, logts_sans - logts0)
    cap = scenario_max.capacite
    stat_m2 = (cap.emprise_sous_sol_m2 if sous_sol else cap.surface_stationnement_m2) or 0.0
    contenance = terrain.contenance_totale_m2 or 0.0
    label = "stationnement en sous-sol" if sous_sol else "stationnement aérien"
    occupe = ("emprise enterrée" if sous_sol else "occupés")
    facteurs.append({
        "facteur": label,
        "impact_logements": delta_stat,
        "limitant": delta_stat > 0,
        "preuve": "contrefactuel sans stationnement imposé",
        "mesure": (f"{stat_m2:.0f} m² {occupe} sur {contenance:.0f} m² d'assiette"
                   if stat_m2 else "aucune place dessinée"),
        "detail": (f"sur les implantations examinées, sans stationnement imposé : {logts_sans} logements "
                   f"(vs {logts0} avec) → +{delta_stat} logement(s)" if delta_stat
                   else f"sur les implantations examinées, retirer les places donne {logts_sans} logements, "
                        f"contre {logts0} avec stationnement"),
    })

    # Le rejet d'une forme au titre du prospect ne prouve pas que le niveau
    # suivant dépasse le plafond de hauteur absolue.
    r = regles.hauteur_plafond
    if niv0 > 0 and r.validee and r.valeur is not None:
        hauteur, base_hauteur, _ = ctrl_mod.hauteur_projet_m(conv, regles, niv0 + 1)
        if hauteur > r.valeur + 1e-9:
            facteurs.append({
                "facteur": "hauteur réglementaire",
                "impact_logements": 0,
                "limitant": True,
                "preuve": "hauteur du niveau suivant comparée au plafond",
                "mesure": f"R+{niv0} : {hauteur:g} m à la référence {base_hauteur}, plafond {r.valeur:g} m",
                "detail": "Le niveau suivant dépasse le plafond avec les hauteurs de projet retenues. "
                          "Le nombre de logements correspondant est inconnu.",
            })

    # (3) AUTRES CONTRAINTES — motifs récurrents des candidats écartés (largeur de zone, distance), SANS
    # chiffre d'impact (on ne l'invente pas) : signalées pour transparence, classées après les facteurs mesurés.
    from collections import Counter
    autres: Counter = Counter()
    for c in cand:
        if c.faisable or not c.motif:
            continue
        for mo in c.motif.split(";"):
            mo = mo.strip().lower()
            if "hauteur" in mo or "stationnement" in mo:
                continue  # (1) et (2) déjà traités
            if "largeur" in mo or "zone" in mo or "module" in mo:
                autres["largeur de la zone d'implantation après reculs"] += 1
            elif "distance" in mo:
                autres["distance entre bâtiments"] += 1
    for nom, n in autres.most_common():
        facteurs.append({"facteur": nom, "impact_logements": 0, "limitant": False,
                         "preuve": "motif récurrent des candidats écartés",
                         "mesure": f"{n} candidats écartés", "detail": "impact en logements non chiffré"})

    facteurs.sort(key=lambda f: (f["impact_logements"], f["limitant"]), reverse=True)
    return facteurs


def _domine(a: tuple, b: tuple) -> bool:
    """a domine b : a ≥ b sur (logements, SHAB) ET ≤ sur (nb de bâtiments), avec AU MOINS une inégalité
    stricte. Métrique = (logements, shab_m2, n_batiments)."""
    return (a[0] >= b[0] and a[1] >= b[1] and a[2] <= b[2]
            and (a[0] > b[0] or a[1] > b[1] or a[2] < b[2]))


def _pareto(faisables: list) -> list:
    """Garde les candidats non dominés. Métriques identiques (logements, SHAB arrondi, nb bâtiments) →
    on garde le PREMIER, càd le plus simple à objectif égal (ordre d'entrée = ordre de l'objectif).
    Un scénario strictement inférieur sur les trois (ou ≤ partout et < quelque part) disparaît ; un
    seul survivant = un seul scénario affiché."""
    def metrique(it) -> tuple:
        cap, scene = it[1][1], it[1][0]
        return (cap.logements, cap.shab_estimee_m2, _n_batiments(scene))

    pts = [(metrique(it), it) for it in faisables]
    survivants, vus = [], set()
    for i, (m, it) in enumerate(pts):
        if any(_domine(mo, m) for j, (mo, _) in enumerate(pts) if j != i):
            continue                                   # dominé par un autre → écarté
        cle = (m[0], round(m[1], 1), m[2])
        if cle in vus:
            continue                                   # métriques identiques → on garde le 1er
        vus.add(cle)
        survivants.append(it)
    return survivants


def _tenus(cap: cap_mod.Capacite, programme: dict[str, int]) -> int:
    """Logements de la demande que le candidat tient : somme, par type demandé, de min(demandé, dessiné)."""
    return sum(min(n, cap.par_type.get(t, 0)) for t, n in programme.items() if n > 0)


def _contient(cap: cap_mod.Capacite, programme: dict[str, int]) -> bool:
    """Le candidat contient la demande si, pour chaque type demandé, il dessine ≥ le nombre voulu."""
    return all(cap.par_type.get(t, 0) >= n for t, n in programme.items() if n > 0)


def _message_impossible(terrain, regles, candidats, conv=None, stationnement_mode="aerien") -> str:
    # FIX-NU3-2 (G-006) — le message d'échec nomme le stationnement RÉELLEMENT choisi (le figé
    # « aérien » apparaissait même quand l'utilisateur avait pris le sous-sol).
    _statio = "en sous-sol" if stationnement_mode == "sous_sol" else "aérien"
    r = regles.hauteur_plafond
    # RECETTE-4 — on ne stoppe plus l'étude pour « aucune voie classée » : terrain.charger promeut une
    # arête en accès hypothétique (voie_hypothese). Ce message ne vaut que si AUCUNE arête n'existe du tout.
    if not terrain.voie_edges:
        return ("simulation impossible : aucune arête d'assiette exploitable — un accès véhicule ne peut "
                "être tracé.")
    if terrain.aire_zone_m2 < 60:
        return (f"simulation impossible : la zone d'implantation après reculs ne fait que "
                f"{terrain.aire_zone_m2:.0f} m² — trop étroite pour une barre de logements.")
    # FAISA-REGLES-1 (D-005) — on essaie AUSSI R+0 : « impossible pour cause de hauteur » ne vaut plus que
    # si le plafond n'autorise même PAS un rez-de-chaussée (hauteur d'un niveau unique, toiture comptée si la
    # règle se mesure au faîtage). Une zone plafonnée < 6 m qui autorise un rez n'est plus « Impossible ».
    if r.validee and r.valeur is not None and conv is not None:
        h_rdc, base, _e = ctrl_mod.hauteur_projet_m(conv, regles, 1)
        if r.valeur + 1e-9 < h_rdc:
            return (f"simulation impossible : la hauteur réglementaire ({ctrl_mod._fr(r.valeur)} m {base}) "
                    f"n'autorise même pas un rez-de-chaussée ({ctrl_mod._fr(h_rdc)} m).")
    # DOCS-1 (décision Vic) — JAMAIS « zone trop étroite » sur une parcelle qui ne l'est PAS. Le critère
    # n'est PAS la taille mais le fait que la recherche a été bornée par le TEMPS (`grille_budget_atteint`) :
    # on n'a alors PAS épuisé la grille, donc on ne SAIT pas que c'est géométriquement impossible. Même après
    # le 2ᵉ passage faisable-probable, si rien n'est trouvé, on le dit honnêtement — c'est une limite de
    # calcul, pas une impossibilité. Si le budget n'a PAS été atteint (grille épuisée), le message générique
    # « zone trop étroite / reculs / stationnement » est, lui, HONNÊTE.
    if getattr(terrain, "grille_budget_atteint", False):
        return ("recherche non aboutie — aucune implantation réglementaire n'a été trouvée parmi les essais "
                "prévus sur cette assiette ; une étude d'architecte est recommandée.")
    return ("simulation impossible : aucune implantation ne passe tous les contrôles durs sur cette "
            f"assiette (zone trop étroite, reculs, ou stationnement {_statio} impossible).")


def _message_ne_tient_pas(faisables, programme, regles, conv) -> str:
    """Comparer la demande au meilleur décompte observé par type dans les essais."""
    max_par_type: dict[str, int] = {}
    for it in faisables:
        cap = it[1][1]
        for t, n in cap.par_type.items():
            max_par_type[t] = max(max_par_type.get(t, 0), n)
    manquants = [f"{t} : {programme[t]} demandés, {max_par_type.get(t, 0)} au mieux dessinés"
                 for t in programme if programme[t] > max_par_type.get(t, 0)]
    if not manquants:
        # ETUDE-REPRISE-1 — chaque type tient SÉPARÉMENT, mais aucune implantation ne les réunit : on le dit
        # (plus de « ne tient pas : . »), avec le meilleur total dessiné.
        dem = sum(n for n in programme.values() if n > 0)
        meilleur = max((it[1][1].logements for it in faisables), default=0)
        manquants = [f"{dem} logements demandés ; chaque type tient séparément mais aucune implantation ne les "
                     f"réunit tous (au mieux {meilleur} logements sur un même plan)"]
    return "ne tient pas : " + " ; ".join(manquants) + "."
