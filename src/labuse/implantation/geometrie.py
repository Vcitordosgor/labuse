"""Géométrie de l'implantation (EPSG:2975).

Tout est construit dans un REPÈRE LOCAL aligné sur le grand axe de l'assiette (rotation de son
rectangle orienté minimal), puis reprojeté en coordonnées monde 2975. Objets dessinés :
bâtiments (emprise + niveaux), modules de logement, noyaux, coursives, places, allées, accès,
espaces libres. Tous les comptes sont TIRÉS de ces objets (jamais l'inverse).

Déterministe : aucune aléa, parcours de grille ordonné, départage stable.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Optional

import numpy as np
from shapely import box, covers, linestrings, minimum_rotated_rectangle
from shapely import clip_by_rect as _decouper_rect
from shapely import prepare as _preparer
from shapely.affinity import rotate, translate
from shapely.geometry import LineString, MultiPolygon, Point, Polygon
from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union

from .conventions import Conventions


# ---------------------------------------------------------------- objet dessiné
@dataclass
class Objet:
    kind: str                      # batiment_emprise|module|noyau|coursive|place|allee|acces|espace_libre
    geom_local: Polygon
    niveau: Optional[int] = None
    type_logement: Optional[str] = None
    ref: Optional[str] = None
    geom_world: Optional[Polygon] = None
    # ETUDE-REPRISE-3 (étape 7) — logement / circulation situés dans les COMBLES (au-dessus de l'égout) : ils
    # ne comptent pas comme un niveau droit (hauteur à l'égout inchangée).
    comble: bool = False


# ---------------------------------------------------------------- repère local
@dataclass
class Frame:
    """Transforme monde(2975) <-> local (grand axe de l'assiette sur +x, origine en bas-gauche)."""
    ox: float
    oy: float
    angle_deg: float               # angle du grand axe dans le repère monde

    @classmethod
    def depuis(cls, assiette: Polygon) -> "Frame":
        mrr = minimum_rotated_rectangle(assiette)
        # Une assiette dégénérée (sliver, quasi-linéaire) peut rendre un MRR non polygonal ou à
        # moins de 4 arêtes : on retombe sur un repère non tourné plutôt que de lever.
        if not isinstance(mrr, Polygon) or mrr.is_empty:
            return cls(ox=0.0, oy=0.0, angle_deg=0.0)
        xs, ys = mrr.exterior.coords.xy
        # arête la plus longue = grand axe
        best = (0.0, 0, 0.0)
        for i in range(len(xs) - 1):
            dx, dy = xs[i + 1] - xs[i], ys[i + 1] - ys[i]
            L = math.hypot(dx, dy)
            if L > best[0]:
                best = (L, i, math.degrees(math.atan2(dy, dx)))
        _, i, ang = best
        return cls(ox=xs[i], oy=ys[i], angle_deg=ang)

    def to_local(self, geom: BaseGeometry) -> BaseGeometry:
        g = translate(geom, xoff=-self.ox, yoff=-self.oy)
        return rotate(g, -self.angle_deg, origin=(0, 0), use_radians=False)

    def to_world(self, geom: BaseGeometry) -> BaseGeometry:
        return _monde(self.ox, self.oy, self.angle_deg, geom)


def rect(x0: float, y0: float, x1: float, y1: float) -> Polygon:
    return Polygon([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])


def _valide(geom: BaseGeometry) -> BaseGeometry:
    """Rend une géométrie valide (les différences/intersections peuvent produire des auto-contacts)."""
    if geom is None or geom.is_empty or geom.is_valid:
        return geom
    return geom.buffer(0)


@lru_cache(maxsize=4096)
def _monde(ox, oy, angle_deg, geom):
    """Les étages superposés et les variantes partagent souvent la même géométrie locale."""
    g = rotate(geom, angle_deg, origin=(0, 0), use_radians=False)
    return translate(g, xoff=ox, yoff=oy)


def _plus_grand(geom: BaseGeometry) -> Polygon:
    geom = _valide(geom)
    if isinstance(geom, MultiPolygon):
        return max(geom.geoms, key=lambda g: g.area)
    return geom


# ---------------------------------------------------------------- scène
@dataclass
class Scene:
    frame: Frame
    assiette_local: Polygon
    zone_local: Polygon
    voie_bas: bool                 # True si la voie est côté y faible (sinon y fort)
    voie_local: list[LineString]
    objets: list[Objet] = field(default_factory=list)
    stationnement_note: Optional[dict] = None   # {allee_unique, cotes, deux_cotes, raison}
    ppr_rouge_local: Optional[BaseGeometry] = None   # PPR interdiction (local), interdite au stationnement
    sous_sol: Optional[dict] = None   # ETUDE-V6-2 (Lot 3) — parking enterré : {places, emprise_m2, rampe_m2}
    acces_ppr_rouge_m2: float = 0.0   # FIX-6 — aire de VOIE D'ACCÈS traversant la PPR rouge (bâti/places hors
    #                                   zone ; l'accès peut y passer selon le règlement PPR → contrôle « à confirmer »)
    # ETUDE-REPRISE-3 (étape 7) — relief du terrain sous le bâti (m, LiDAR), lu pour le parking semi-enterré.
    relief_sous_bati_m: float = 0.0
    plateformes: dict = field(default_factory=dict)  # cotes de projet par corps, si le MNT est complet
    # ETUDE-REPRISE-1 (étape 2) — variante EN LIMITE : côté (bas/haut) contre lequel la barre est plaquée (la
    # limite mitoyenne), au lieu du côté opposé à la voie ; la coursive passe alors du côté opposé à la limite.
    # None = comportement d'origine (plaquée à l'opposé de la voie). N'affecte pas la rampe (toujours côté voie).
    plaquer_bas_force: Optional[bool] = None
    # ETUDE-REPRISE-2 (étape 4) — AUTRES morceaux constructibles (local), hors `zone_local` (le plus grand).
    morceaux_local: list = field(default_factory=list)
    parking_rdc: bool = False
    places_sous_immeuble: int = 0
    # Le diagnostic du bâti seul utilise dataclasses.replace. Le retrait du
    # parking ne doit ni effacer les toitures mesurées, ni changer leur règle.
    combles_mesures: bool = False
    montees_combles: dict[str, float] = field(default_factory=dict)

    def obstacles_sol(self):
        if self.parking_rdc:
            return [o for o in self.objets if o.niveau == 0 and o.kind in
                    ("noyau", "coursive", "module", "rdc_activite", "mur_limite")]
        return self.of("batiment_emprise")

    def ajouter(self, o: Objet) -> None:
        self.objets.append(o)

    def of(self, kind: str) -> list[Objet]:
        return [o for o in self.objets if o.kind == kind]

    def finaliser_monde(self) -> None:
        # La rotation affine monde↔local peut, en flottant, rendre AUTO-SÉCANTE une géométrie valide
        # (typiquement les espaces libres / l'accès issus de différences). On revalide le monde pour
        # que la géométrie SERVIE (GeoJSON) soit toujours valide — mesures et comptes restent pris
        # sur le local, inchangé.
        for o in self.objets:
            o.geom_world = _valide(self.frame.to_world(o.geom_local))


def scene_depuis(terrain, frame: Frame) -> Scene:
    assiette_l = _plus_grand(frame.to_local(terrain.assiette))
    zone_l = _plus_grand(frame.to_local(terrain.zone_implantation))
    voie_l = [frame.to_local(g) for g in terrain.voie_edges]
    ay0, ay1 = assiette_l.bounds[1], assiette_l.bounds[3]
    if voie_l:
        ymid = sum(g.centroid.y for g in voie_l) / len(voie_l)
        voie_bas = ymid < (ay0 + ay1) / 2
    else:
        voie_bas = True
    # Le masque historique du PPR bloque aussi places, accès et rampes sur EBC et réserves.
    exclusions = [g for g in (getattr(terrain, "ppr_rouge", None),
                              getattr(terrain, "prescriptions_geom", None))
                  if g is not None and not g.is_empty and g.area > 0]
    rouge_l = frame.to_local(unary_union(exclusions)) if exclusions else None
    morceaux_l = [_plus_grand(frame.to_local(g)) for g in (getattr(terrain, "zone_morceaux", ()) or ())
                  if g is not None and not g.is_empty]
    exclusions_ss = [z["interdit_ss"] for z in getattr(terrain, "ppr_zones", ())
                     if "interdit_ss" in z and not z["interdit_ss"].is_empty]
    scene = Scene(frame=frame, assiette_local=assiette_l, zone_local=zone_l,
                 voie_bas=voie_bas, voie_local=voie_l, ppr_rouge_local=rouge_l, morceaux_local=morceaux_l)
    if exclusions_ss:
        scene.interdit_ss = frame.to_local(unary_union(exclusions_ss))
    return scene


# ---------------------------------------------------------------- bâtiment : barre
@lru_cache(maxsize=8192)
def _intervalles(zone, y0, y1, x0, pas, n):
    """Tronçons contigus couverts sur une ligne de la grille, indépendants du programme."""
    xs = x0 + np.arange(n + 1) * pas
    segments = np.empty((n + 1, 2, 2))
    segments[:, :, 0] = xs[:, None]
    segments[:, :, 1] = (y0, y1)
    _preparer(zone)
    dedans = covers(zone, linestrings(segments))
    bornes = np.flatnonzero(np.diff(dedans, prepend=False, append=False))
    return tuple((int(i), int(j)-1) for i,j in zip(bornes[::2],bornes[1::2]))


def _bande_x(zone: Polygon, y0: float, y1: float, x0: float, x1: float,
             pas: float = 0.25, min_len: float = 8.0) -> Optional[tuple[float, float]]:
    """Plus long intervalle couvert sur la grille demandée. Départage par la gauche."""
    if x1 - x0 < min_len:
        return None
    n = int((x1-x0)/pas)
    # Les fractions d'emprise partagent la même origine. Une extension bornée
    # de la grille permet de réutiliser les coupes, même lorsque x1 change.
    entier = int((zone.bounds[2]-x0)/pas)
    taille = entier if n <= entier <= 4*n else n
    meilleur = None
    for debut, fin in _intervalles(zone,y0,y1,x0,pas,taille):
        if debut > n:
            break
        fin = min(fin,n)
        if (fin-debut)*pas >= min_len and (meilleur is None or fin-debut > meilleur[1]-meilleur[0]):
            meilleur = (debut,fin)
    return (x0 + meilleur[0]*pas, x0 + meilleur[1]*pas) if meilleur is not None else None


# Le nombre d'étages et le programme ne changent pas la bande géométrique.
@lru_cache(maxsize=256)
def _meilleure_bande(zone: Polygon, y_lo: float, y_haut: float, D: float, x0: float, x1: float,
                     plaquer_bas: bool, coller: bool = False, largeur_min: float = 8.0) -> Optional[tuple[float, float, float, float]]:
    """Fait glisser une bande de profondeur D entre y_lo et y_haut et garde la position donnant la
    plus longue emprise. `plaquer_bas` privilégie, à longueur égale, la bande la plus proche de y_lo.
    ETUDE-REPRISE-1 (étape 2) — `coller` : la bande est COLLÉE au bord choisi (implantation en limite), seule
    position essayée. Renvoie (x_a, x_b, yb0, yb1) ou None."""
    marge = max(0.0, (y_haut - y_lo) - D)
    offsets = [round(k * 0.25, 2) for k in range(int(marge / 0.25) + 1)]
    if coller:
        offsets = [0.05] if plaquer_bas else [round(max(0.0, marge - 0.05), 3)]   # 5 cm : bord inclus
    best = None
    for off in offsets:
        yb0 = y_lo + off
        yb1 = yb0 + D
        if yb1 > y_haut + 1e-9:
            break
        res = _bande_x(zone, yb0, yb1, x0, x1, pas=.10 if largeur_min < 8 else .25, min_len=largeur_min)
        if res is None:
            continue
        longueur = res[1] - res[0]
        prio = (longueur, -off if plaquer_bas else off)
        if best is None or prio > best[0]:
            best = (prio, (res[0], res[1], yb0, yb1))
    return best[1] if best else None


def _entrelacer_counts(counts: dict[str, int]) -> list[str]:
    """Séquence entrelacée (proportionnelle) de `counts` : à chaque pas, le type le plus en retard sur sa
    part cible (plus grand reste). Déterministe. Miroir de service._entrelacer (ici pour éviter un import
    circulaire geometrie↔service)."""
    total = sum(counts.values())
    if total <= 0:
        return []
    placed = {t: 0 for t in counts}
    seq: list[str] = []
    for k in range(total):
        best = max(counts, key=lambda t: (counts[t] * (k + 1) - placed[t] * total, counts[t], t))
        seq.append(best)
        placed[best] += 1
    return seq


def _repartir_prorata(proportions: dict[str, int], total: int) -> dict[str, int]:
    """Répartit `total` modules entre les types AU PRORATA de `proportions` (plus forts restes), chaque type
    demandé gardant au moins 1 tant que le total le permet — jamais un type effacé au profit d'un autre."""
    base = sum(proportions.values()) or 1
    brut = {t: proportions[t] * total / base for t in proportions}
    alloc = {t: int(brut[t]) for t in proportions}
    # garantir ≥ 1 par type demandé tant qu'il reste de la place (pas de type supprimé par l'arrondi bas)
    for t in proportions:
        if alloc[t] == 0 and sum(alloc.values()) < total:
            alloc[t] = 1
    # Une typologie déjà portée à un logement a consommé son reste.
    # Attribuer chaque place suivante au déficit encore réel.
    for _ in range(total - sum(alloc.values())):
        t = max(proportions, key=lambda t: (brut[t] - alloc[t], proportions[t], t))
        alloc[t] += 1
    return alloc


def _tile_seq(conv: Conventions, x0: float, x1: float, seq: list[str], *, cycle: bool
              ) -> tuple[list[tuple[float, float, str]], list[tuple[float, float]]]:
    """Garnit [x0,x1] en suivant `seq` (+ noyaux). `cycle`=True répète la séquence pour REMPLIR la bande
    (mesure de capacité) ; `cycle`=False la suit une seule fois (répartition exacte). Renvoie (modules, noyaux)."""
    nw = conv.largeur_noyau_m()
    kmax = conv.max_logements_par_noyau
    lmax = conv.longueur_max_coursive_par_noyau_m
    cur = x0
    modules: list[tuple[float, float, str]] = []
    noyaux: list[tuple[float, float]] = []
    depuis, coursive_depuis, i = 0, 0.0, 0

    def pose_noyau() -> bool:
        nonlocal cur, depuis, coursive_depuis
        if cur + nw > x1 + 1e-9:
            return False
        noyaux.append((cur, cur + nw))
        cur += nw
        depuis, coursive_depuis = 0, 0.0
        return True

    if not seq or not pose_noyau():
        return [], []
    while cycle or i < len(seq):
        t = seq[i % len(seq)]
        w = conv.largeur_module(t)
        if depuis >= kmax or coursive_depuis + w > lmax + 1e-9:
            if not pose_noyau():
                break
        if cur + w > x1 + 1e-9:
            # ETUDE-PRO-1 (essai 2) — FIN DE BANDE : en mesure de capacité (`cycle`), le type suivant de la séquence
            # ne tient plus, mais un type plus étroit DU MÊME PROGRAMME peut encore tenir dans le reliquat (jusqu'à
            # une largeur de module perdue au bout de chaque barre et de chaque aile). On essaie les types de la
            # séquence du plus étroit au plus large, sans dépasser les bornes du noyau.
            if not cycle:
                break
            repli = None
            for t2 in sorted(set(seq), key=conv.largeur_module):
                w2 = conv.largeur_module(t2)
                if cur + w2 <= x1 + 1e-9 and depuis < kmax and coursive_depuis + w2 <= lmax + 1e-9:
                    repli = (t2, w2)
                    break
            if repli is None:
                break
            t, w = repli
            modules.append((cur, cur + w, t))
            cur += w
            depuis += 1
            coursive_depuis += w
            break
        modules.append((cur, cur + w, t))
        cur += w
        depuis += 1
        coursive_depuis += w
        i += 1
    if noyaux and modules and noyaux[-1][0] >= max(m[1] for m in modules):
        noyaux.pop()
    return modules, noyaux


def _tiler_modules(conv: Conventions, x0: float, x1: float, repartition: list[str]
                   ) -> tuple[list[tuple[float, float, str]], Optional[tuple[float, float]]]:
    """Garnit [x0,x1] en respectant la TYPOLOGIE de `repartition`, AU PRORATA (ETUDE-V6-7 item 1). Deux
    passes : (1) on CYCLE la séquence entrelacée pour MESURER combien de modules tiennent (capacité N de la
    bande) ; (2) on réalloue N au prorata des proportions demandées (chaque type présent) et on pave cette
    répartition exacte — ainsi une troncature ne met jamais des T1 à la place des T4. Déterministe."""
    from collections import Counter
    if not repartition:
        return [], []
    mods1, noy1 = _tile_seq(conv, x0, x1, repartition, cycle=True)    # passe 1 : capacité de la bande
    n = len(mods1)
    if n == 0:
        return [], []
    alloc = _repartir_prorata(dict(Counter(repartition)), n)       # passe 2 : prorata sur la capacité
    mods2, noy2 = _tile_seq(conv, x0, x1, _entrelacer_counts(alloc), cycle=False)
    # ETUDE-PRO-1 (essai 2) — le prorata exact peut ne plus tenir quand la passe 1 a fini la bande avec un type
    # plus étroit : on garde alors la passe 1 (même programme, même nombre de modules mesuré), AVEC ses noyaux.
    if len(mods2) < n:
        return mods1, noy1
    return mods2, noy2


def alignement_brise(a, b):
    """Deux limites jointives, avec une variation de profondeur inférieure au mètre."""
    from shapely.ops import linemerge
    if not a.touches(b):
        return None
    ligne = linemerge([a, b])
    if ligne.geom_type != "LineString":
        return None
    debut, fin = ligne.coords[0], ligne.coords[-1]
    axe = LineString([debut, fin])
    if axe.length < 1 or axe.hausdorff_distance(ligne) > .95:
        return None
    return ligne


def adapter_plateaux(scene, ligne):
    """Prolonger chaque travée jusqu’à la limite réelle sur tous les étages."""
    from shapely.ops import substring
    bord = scene.frame.to_local(ligne)
    if bord.bounds[3] - bord.bounds[1] > .96:
        return
    for obj in scene.of("batiment_emprise"):
        bati = obj.geom_local
        x0, y0, x1, y1 = bati.bounds
        y = y0 if scene.plaquer_bas_force else y1
        if x0 < bord.bounds[0] or x1 > bord.bounds[2] or max(abs(y-p[1]) for p in bord.coords) > 1.:
            continue
        def position(x):
            coupe = bord.intersection(LineString([(x, y-1), (x, y+1)]))
            return bord.project(coupe) if coupe.geom_type == "Point" and not coupe.is_empty else None
        a, b = position(x0), position(x1)
        if a is None or b is None:
            continue
        trait = substring(bord, a, b)
        mur = Polygon([(x0, y), *trait.coords, (x1, y)])
        if not mur.is_valid or mur.area < 1e-8 or mur.difference(scene.zone_local).area > 1e-8:
            continue
        union = bati.union(mur)
        if isinstance(union, Polygon) and union.is_valid and bati.intersection(mur).area < 1e-8:
            extensions = []
            for o in scene.objets:
                if o.ref != obj.ref or o.kind not in ("module", "noyau"):
                    continue
                gauche, bas, droite, haut = o.geom_local.bounds
                if min(abs(y-bas), abs(y-haut)) > 1e-7:
                    continue
                morceau = mur.intersection(box(gauche, y-1, droite, y+1))
                forme = o.geom_local.union(morceau)
                if forme.geom_type != "Polygon" or not forme.is_valid:
                    return
                extensions.append((o, forme))
            if not extensions:
                continue
            for niveau in {o.niveau for o, _ in extensions}:
                couverture = unary_union([g for o, g in extensions if o.niveau == niveau])
                if mur.difference(couverture).area > 1e-7:
                    return
            for o, forme in extensions:
                o.geom_local = forme
            obj.geom_local = union


def ajuster_facades(scene, terrain):
    """Prolonger un mur extérieur entier jusqu'au bord choisi, avant de placer le parking.

    La fenêtre de recherche de 25 cm borne l'ajustement de l'enveloppe.
    Aucun ajout de module ni de surface intérieure. La nouvelle emprise
    compte dans le CES et consomme de la pleine terre.
    """
    if getattr(scene, "alignement_brise", None) is not None:
        adapter_plateaux(scene, scene.alignement_brise)
        return
    for index in getattr(terrain, "mitoyennes", ()) or ():
        bord = scene.frame.to_local(terrain.autres_edges[index])
        for obj in scene.of("batiment_emprise"):
            bati = obj.geom_local
            if bati.distance(bord) > 0.25:
                continue
            sommets = list(bati.exterior.coords)
            for a, b in zip(sommets, sommets[1:]):
                if math.dist(a, b) < 1:
                    continue
                pa, pb = Point(a), Point(b)
                if max(pa.distance(bord), pb.distance(bord)) > 0.25:
                    continue
                qa = bord.interpolate(bord.project(pa))
                qb = bord.interpolate(bord.project(pb))
                if qa.distance(qb) < 1:
                    continue
                mur = Polygon([a, b, qb.coords[0], qa.coords[0]])
                if not mur.is_valid or mur.area < 1e-8:
                    continue
                if mur.difference(scene.zone_local).area > 1e-8:
                    continue
                enveloppe = bati.union(mur)
                if isinstance(enveloppe, Polygon) and enveloppe.is_valid:
                    ajout = mur.difference(bati)
                    if isinstance(ajout, Polygon) and not ajout.is_empty:
                        scene.ajouter(Objet("mur_limite", ajout, niveau=0, ref=obj.ref))
                        obj.geom_local = enveloppe
                        break


def poser_barre(scene: Scene, conv: Conventions, *, x_start: float, x_end: float,
                repartition: list[str], niveaux: int, ref: str = "B",
                intervalle_y: Optional[tuple[float, float]] = None) -> int:
    """Pose une barre (emprise + modules/noyau/coursive sur `niveaux`) dans la zone, le long de
    l'axe x, plaquée sur la grande limite OPPOSÉE à la voie. Renvoie modules/niveau posés (0 si échec)."""
    zx0, zy0, zx1, zy1 = scene.zone_local.bounds
    if intervalle_y is not None:
        zy0, zy1 = max(zy0, intervalle_y[0]), min(zy1, intervalle_y[1])
        if zy1 - zy0 < conv.profondeur_m:
            return 0
    D = conv.profondeur_m
    # barre plaquée sur la grande limite OPPOSÉE à la voie ; coursive côté voie
    plaquer_bas = not scene.voie_bas       # voie en haut -> barre en bas (plaquer_bas=True)
    if scene.plaquer_bas_force is not None:
        plaquer_bas = scene.plaquer_bas_force
    if getattr(scene, "alignement_brise", None) is not None:
        xmin, ymin, xmax, ymax = scene.frame.to_local(scene.alignement_brise).bounds
        if ymax-ymin > .96:
            return 0
        if plaquer_bas:
            zy0 = ymax - .02
        else:
            zy1 = ymin + .02
        x_start, x_end = max(x_start, xmin), min(x_end, xmax)
    bande = _meilleure_bande(scene.zone_local, zy0, zy1, D, max(x_start, zx0), min(x_end, zx1),
                             plaquer_bas=plaquer_bas, coller=scene.plaquer_bas_force is not None)
    if bande is None and repartition and getattr(scene, "chercher_etroit", False):
        # La grille usuelle de 8 m élimine certains plateaux à un logement.
        minimum = conv.largeur_noyau_m() + min(conv.largeur_module(t) for t in repartition)
        if minimum < 8.:
            bande = _meilleure_bande(scene.zone_local, zy0, zy1, D, max(x_start, zx0), min(x_end, zx1),
                                     plaquer_bas=plaquer_bas, coller=scene.plaquer_bas_force is not None,
                                     largeur_min=minimum)
    if bande is None:
        return 0
    x0, x1, yb0, yb1 = bande
    coursive_bas = scene.voie_bas if scene.plaquer_bas_force is None else (not plaquer_bas)
    if coursive_bas:                       # voie côté y faible -> coursive en bas de la barre
        y_coursive = (yb0, yb0 + conv.largeur_coursive_m)
        y_band = (yb0 + conv.largeur_coursive_m, yb1)
    else:                                  # voie côté y fort -> coursive en haut de la barre
        y_coursive = (yb1 - conv.largeur_coursive_m, yb1)
        y_band = (yb0, yb1 - conv.largeur_coursive_m)
    modules, noyaux = _tiler_modules(conv, x0, x1, repartition)
    if not modules:
        return 0
    used_x1 = max([m[1] for m in modules] + [n[1] for n in noyaux])
    # emprise (plan) = barre réellement occupée
    scene.ajouter(Objet("batiment_emprise", rect(x0, yb0, used_x1, yb1), ref=ref))
    for n in range(niveaux):
        scene.ajouter(Objet("coursive", rect(x0, y_coursive[0], used_x1, y_coursive[1]),
                            niveau=n, ref=ref))
        for (nxa, nxb) in noyaux:
            scene.ajouter(Objet("noyau", rect(nxa, y_band[0], nxb, y_band[1]), niveau=n, ref=ref))
        for (xa, xb, t) in modules:
            scene.ajouter(Objet("module", rect(xa, y_band[0], xb, y_band[1]),
                                niveau=n, type_logement=t, ref=ref))
    return len(modules)


def poser_aile(scene: Scene, conv: Conventions, *, rect_xy: tuple, axe: str, coursive_min: bool,
               repartition: list[str], niveaux: int, ref: str, ancre_fin: bool = False,
               remplir: bool = False) -> int:
    """ETUDE-REPRISE-2 (étape 4) — pose une AILE de bâtiment (même composition qu'une barre : modules
    traversants, noyaux, coursive) dans le rectangle local `rect_xy` = (x0, y0, x1, y1), supposé dans la zone.
    `axe` = « x » (modules le long de x, profondeur en y) ou « y » ; `coursive_min` : coursive côté y0 (axe x)
    ou x0 (axe y) ; `ancre_fin` : le pavage part de la FIN de l'axe (aile accrochée à un bâtiment situé de ce
    côté). Renvoie le nombre de modules par niveau (0 si rien ne tient)."""
    x0, y0, x1, y1 = rect_xy
    a0, a1, d0, d1 = (x0, x1, y0, y1) if axe == "x" else (y0, y1, x0, x1)
    if d1 - d0 < conv.profondeur_m - 1e-6 or a1 - a0 < 1.0:
        return 0
    d1 = d0 + conv.profondeur_m if coursive_min else d1
    d0 = d1 - conv.profondeur_m
    modules, noyaux = _tiler_modules(conv, 0.0, a1 - a0, repartition)
    if not modules:
        return 0
    used = max([m[1] for m in modules] + [n[1] for n in noyaux])
    # ETUDE-REPRISE-3 (étape 5) — `remplir` : l'aile occupe toute la longueur (d'une limite à l'autre) ; le
    # reliquat du pavage est de la CIRCULATION (palier, local), jamais du logement.
    reliquat = (used, a1 - a0) if (remplir and (a1 - a0) - used > 0.05) else None
    if reliquat:
        used = a1 - a0

    def _a(u: float) -> float:
        return (a1 - u) if ancre_fin else (a0 + u)

    def _seg(u: float, v: float) -> tuple[float, float]:
        p, q = _a(u), _a(v)
        return (min(p, q), max(p, q))

    def R(seg: tuple, dd: tuple) -> Polygon:
        return rect(seg[0], dd[0], seg[1], dd[1]) if axe == "x" else rect(dd[0], seg[0], dd[1], seg[1])

    c = conv.largeur_coursive_m
    cour, band = ((d0, d0 + c), (d0 + c, d1)) if coursive_min else ((d1 - c, d1), (d0, d1 - c))
    tout = _seg(0.0, used)
    scene.ajouter(Objet("batiment_emprise", R(tout, (d0, d1)), ref=ref))
    for n in range(niveaux):
        scene.ajouter(Objet("coursive", R(tout, cour), niveau=n, ref=ref))
        for (na, nb) in noyaux + ([reliquat] if reliquat else []):
            scene.ajouter(Objet("noyau", R(_seg(na, nb), band), niveau=n, ref=ref))
        for (xa, xb, t) in modules:
            scene.ajouter(Objet("module", R(_seg(xa, xb), band), niveau=n, type_logement=t, ref=ref))
    return len(modules)


def poser_combles(scene: Scene, conv: Conventions, *, niveau: int, ratio: float) -> int:
    """ETUDE-REPRISE-3 (étape 7) — combles HABITABLES : pour chaque bâtiment, k = ⌊n × ratio⌋ logements au niveau
    des combles (n = logements d'un niveau courant, ratio = part de la profondeur où la hauteur sous toiture
    atteint 1,80 m). Chaque logement de combles garde la surface d'un module (même typologie) : la surface des
    combles occupée reste ≤ la bande habitable. Les noyaux montent aux combles. Renvoie le nombre ajouté."""
    total = 0
    refs: dict = {}
    for o in scene.of("module"):
        if o.niveau == 0 and not o.comble:
            refs.setdefault(o.ref, []).append(o)
    for ref, mods in refs.items():
        k = int(len(mods) * ratio + 1e-9)
        if k < 1:
            continue
        mods.sort(key=lambda o: (o.geom_local.bounds[0], o.geom_local.bounds[1]))
        for o in mods[:k]:
            scene.ajouter(Objet("module", o.geom_local, niveau=niveau, type_logement=o.type_logement, ref=ref,
                                comble=True))
        for nz in [o for o in scene.of("noyau") if o.niveau == 0 and o.ref == ref and not o.comble]:
            scene.ajouter(Objet("noyau", nz.geom_local, niveau=niveau, ref=ref, comble=True))
        total += k
    return total


def reserver_rdc(scene: Scene, conv: Conventions) -> float:
    """ETUDE-REPRISE-4 (étape 10) — commerce ou local commun en REZ-DE-CHAUSSÉE, sur choix du client
    (`conv.rdc_activite` = {usage, surface_m2}) : les modules du rez-de-chaussée du bâtiment le plus long sont
    convertis, depuis une extrémité, jusqu'à couvrir la surface demandée. Ces logements disparaissent (ils ne sont
    pas déplacés ailleurs). Renvoie la surface réservée (0 si rien n'est demandé)."""
    req = getattr(conv, "rdc_activite", None)
    if not req:
        return 0.0
    besoin = float(req.get("surface_m2") or 0.0)
    rdc: dict = {}
    for o in scene.of("module"):
        if o.niveau == 0 and not o.comble:
            rdc.setdefault(o.ref, []).append(o)
    if besoin <= 0 or not rdc:
        return 0.0
    ref, mods = max(rdc.items(), key=lambda kv: (len(kv[1]), str(kv[0])))
    mods.sort(key=lambda o: (o.geom_local.bounds[0], o.geom_local.bounds[1]))
    fait = 0.0
    for o in mods:
        if fait >= besoin - 1e-6:
            break
        scene.objets.remove(o)
        scene.ajouter(Objet("rdc_activite", o.geom_local, niveau=0, ref=ref))
        fait += o.geom_local.area
    return round(fait, 1)


def etendue_libre(zone: BaseGeometry, x0: float, x1: float, y_depart: float, sens: int,
                  pas: float = 0.25, max_len: float = 200.0) -> float:
    """ETUDE-REPRISE-2 (étape 4) — plus grande longueur L telle que le rectangle [x0, x1] × [y_depart,
    y_depart + sens·L] soit dans la zone (balayage de segments horizontaux, pas de 0,25 m)."""
    n = int(max_len / pas)
    ys = y_depart + sens * np.arange(1, n + 1) * pas
    segments = np.empty((n, 2, 2))
    segments[:, 0, 0], segments[:, 1, 0] = x0, x1
    segments[:, :, 1] = ys[:, None]
    _preparer(zone)   # ETUDE-REPRISE-4 (temps) — prédicats préparés : même réponse
    dedans = covers(zone, linestrings(segments))
    k = 0
    while k < n and dedans[k]:
        k += 1
    return k * pas


def poser_dans_morceau(scene: Scene, conv: Conventions, morceau: Polygon, *, repartition: list[str],
                       niveaux: int, ref: str) -> int:
    """ETUDE-REPRISE-2 (étape 4) — une barre dans un AUTRE morceau constructible, dans le sens (x ou y) qui
    donne la plus longue barre. Renvoie les modules par niveau posés (0 si rien ne tient)."""
    from shapely.affinity import rotate as _rot
    D = conv.profondeur_m
    meilleur = None
    for axe in ("x", "y"):
        poly = morceau if axe == "x" else _rot(morceau, -90, origin=(0, 0))
        bx0, by0, bx1, by1 = poly.bounds
        b = _meilleure_bande(poly, by0, by1, D, bx0, bx1, plaquer_bas=True)
        if b is None:
            continue
        xa, xb, yb0, yb1 = b
        r = (xa, yb0, xb, yb1) if axe == "x" else (-yb1, xa, -yb0, xb)   # rotation inverse (+90°)
        if meilleur is None or (xb - xa) > meilleur[0]:
            meilleur = (xb - xa, axe, r)
    if meilleur is None:
        return 0
    _, axe, r = meilleur
    return poser_aile(scene, conv, rect_xy=r, axe=axe, coursive_min=True, repartition=repartition,
                      niveaux=niveaux, ref=ref)


# ---------------------------------------------------------------- stationnement aérien
_MAX_BANDES_PARKING = 8   # garde-fou : au plus 8 bandes d'allée (une grande assiette en porte quelques-unes)
_OUVERTURE_BANDE_M = 1.2  # ouverture de la bande d'allée : retire les étranglements plus fins que ~2,4 m
                          # (bâti en travers d'une assiette étroite) ; un amincissement plus large reste et
                          # c'est le dégagement DUR qui tranche (on n'escamote pas un vrai défaut de largeur).


@lru_cache(maxsize=128)
def _retrait_places(segments):
    return unary_union([g.buffer(4., cap_style=2) for g in segments])


def marge_rue(scene):
    """Saint-Denis, XVII p. 20. Aucune réduction pour impossibilité présumée."""
    if getattr(getattr(scene, "terrain_etude", None), "insee", None) == "97411" and scene.voie_local:
        return _retrait_places(tuple(scene.voie_local))
    return None


@lru_cache(maxsize=64)
def _bandes_stationnement(free, bounds, pl, pw, aw, marge_rue=None):
    """Bandes classées par nombre de places, avant vérification de leur raccordement."""
    ax0, ay0, ax1, ay1 = bounds
    # Les abscisses restent sur la grille de la parcelle pour toutes les allées.
    colonnes = np.arange(int((ax1 - ax0 + 1e-9) / pw)) * pw + ax0

    bandes = []
    places_libres = free.difference(marge_rue) if marge_rue is not None else free
    _preparer(places_libres)
    _preparer(free)   # ETUDE-REPRISE-4 (temps) — `covers(free, …)` en prédicat préparé : même réponse
    yc = ay0 + aw / 2.0
    while yc + aw / 2.0 <= ay1 + 1e-9:
        # ETUDE-REPRISE-4 (temps) — découpe RECTANGULAIRE de GEOS (même géométrie, bien plus rapide qu'une
        # intersection générale) ; l'ouverture qui suit nettoie la bande comme avant.
        allee_g = _decouper_rect(free, ax0, yc - aw / 2.0, ax1, yc + aw / 2.0)
        allee_g = _plus_grand(allee_g) if not allee_g.is_empty else allee_g
        yc += 0.5
        if allee_g.is_empty or not isinstance(allee_g, Polygon):
            continue
        # NE GARDER QUE LA PORTION RÉELLEMENT LARGE : là où le bâti étrangle la bande (assiette étroite,
        # bâti en travers), une OUVERTURE (érosion/dilatation de presque la demi-largeur d'allée) retire les
        # tronçons trop minces → la bande se pose où elle est PLEINE (ex. au-delà du bâti), pas en travers de
        # lui avec une allée de 1 m que le dégagement dur rejetterait ensuite. Clé du pavage multi-bandes.
        ouvert = allee_g.buffer(-_OUVERTURE_BANDE_M).buffer(_OUVERTURE_BANDE_M)
        allee_g = _plus_grand(ouvert.intersection(allee_g)) if not ouvert.is_empty else allee_g
        if allee_g.is_empty or not isinstance(allee_g, Polygon):
            continue
        mnx, mny, mxx, mxy = allee_g.bounds
        if (mxx - mnx) < 2 * pw or (mxy - mny) < aw - 0.05:
            continue
        cyc = (mny + mxy) / 2.0
        cands = []
        # Tester la façade sur l'allée une seule fois pour les deux rangées.
        _preparer(allee_g)
        front = box(colonnes + 1e-9, cyc - aw/2 + 1e-9, colonnes + pw - 1e-9, cyc + aw/2 - 1e-9)
        desservies = colonnes[covers(allee_g, front)]
        if len(desservies) == 0:
            continue
        for yr0, yr1, side in [(cyc-aw/2-pl, cyc-aw/2, "bas"), (cyc+aw/2, cyc+aw/2+pl, "haut")]:
            dedans = covers(places_libres, box(desservies+1e-9, yr0+1e-9, desservies+pw-1e-9, yr1-1e-9))
            cands.extend((x, yr0, side) for x in desservies[dedans])
        if not cands:
            continue
        key = (len(cands), -cyc)
        bandes.append((key, allee_g, cands))
    return sorted(bandes, key=lambda bande: bande[0], reverse=True)


def _poser_une_bande(scene: Scene, conv: Conventions, free: BaseGeometry, bati: Optional[BaseGeometry],
                     reseau: Optional[BaseGeometry], cible: int, bounds, ordonnee=None):
    """Pose UNE bande d'allée (places des deux côtés si la largeur le permet) dans l'espace `free`, reliée
    par un accès à `reseau` (voie ∪ allées déjà posées). Renvoie (nb, allée, accès, places, cotes) ou None."""
    ax0, ay0, ax1, ay1 = bounds
    pl, pw, aw = conv.place_longueur_m, conv.place_largeur_m, conv.allee_largeur_m

    occupe = [o.geom_local for o in scene.objets if o.kind in ("place", "allee", "acces")]
    bandes = _bandes_stationnement(free, bounds, pl, pw, aw, marge_rue(scene))
    if getattr(scene, "parking_rdc", False) and getattr(scene, "plateau_urbain", False):
        occupe.extend(o.geom_local for o in scene.of("rampe"))
        projection = unary_union([o.geom_local for o in scene.of("batiment_emprise")])
        def couverte(c):
            x, y, _ = c
            return projection.covers(box(x, y, x + pw, y + pl))
        bandes = [(cle, g, sorted(positions, key=couverte, reverse=True))
                  for cle, g, positions in bandes]
        bandes.sort(key=lambda b: sum(map(couverte, b[2][:cible])), reverse=True)
    if ordonnee is not None:
        bandes = sorted(bandes, key=lambda b: abs(b[1].centroid.y - ordonnee))
    compact = getattr(scene, "parking_compact", False)
    meilleur = None
    rang = None
    for i, (_, allee_g, cands) in enumerate(bandes):
        if compact and i >= 8 and meilleur:
            break
        essais = [cands]
        if compact and len(cands) > cible:
            # Deux rangées face à face partagent la même longueur d’allée.
            colonnes = sorted(cands, key=lambda c: c[0])
            essais.extend((colonnes, colonnes[::-1]))
        for ordre in essais:
            raccord = _raccorder_bande(scene, conv, bati, reseau, cible, allee_g, ordre, ay0, ay1)
            if raccord is None:
                continue
            n, allee, acces, _, _ = raccord
            if any(acces.intersection(obj).area >= 1e-6 for obj in occupe):
                continue
            if getattr(scene, "plateau_urbain", False) and scene.parking_rdc and not scene.of("place"):
                from .controles import _pincement_allee, _DEGAGEMENT_SEUIL_M2
                if _pincement_allee([allee], raccord[3], aw, [acces], voie=reseau,
                                    assiette=scene.assiette_local) >= _DEGAGEMENT_SEUIL_M2:
                    continue
            if not compact:
                return raccord
            score = (n, -allee.area - acces.area)
            if rang is None or score > rang:
                rang, meilleur = score, raccord
    return meilleur


def _raccorder_bande(scene, conv, bati, reseau, cible, allee_g, cands, ay0, ay1):
    # Les candidats arrivent rangée basse puis haute, par abscisse croissante.
    pw, pl = conv.place_largeur_m, conv.place_longueur_m

    passage = conv.passage_desserte_m
    if passage:
        # Au nez de la place, vérifier que le gabarit roulant entre dans l’allée.
        # Le contrôle final mesure ensuite tout le chemin jusqu’à la rue.
        rayon = passage / 2
        cands = [(x, y, side) for x, y, side in cands if allee_g.covers(
            Point(x + pw / 2, y + pl + rayon if side == "bas" else y - rayon).buffer(max(0, rayon - 0.045)))]
        if not cands:
            return None

    def _trim_allee(candidats, acces=None):
        xmin = min(x for x,_,_ in candidats)
        xmax = max(x for x,_,_ in candidats) + pw
        if passage:
            # L’allée se prolonge au-delà de la dernière place, dans le libre réel.
            marge = max(0, (passage - pw) / 2) + 0.06
            xmin -= marge
            xmax += marge
        if acces is not None:
            from shapely.ops import nearest_points
            ap, _ = nearest_points(allee_g, acces)
            xmin, xmax = min(xmin, ap.x), max(xmax, ap.x)
        t = allee_g.intersection(rect(xmin, ay0 - 1, xmax, ay1 + 1))
        return _plus_grand(t) if not t.is_empty else t

    allee0 = _trim_allee(cands[:cible])
    if allee0.is_empty or not isinstance(allee0, Polygon):
        return None
    acces0 = _acces_corridor(scene, conv, allee0, bati, cibles=reseau)
    if acces0 is None:
        return None
    retenues = []
    for x,y,side in cands:
        place = rect(x, y, x+pw, y+pl)
        if place.intersection(acces0).area <= 1e-6:
            retenues.append((place,side))
            if len(retenues) == cible:
                break
    if not retenues:
        return None
    xy = [(p.bounds[0], p.bounds[1], side) for p,side in retenues]
    allee_final = _trim_allee(xy, acces0)
    if allee_final.is_empty or not isinstance(allee_final, Polygon):
        return None
    acces_g = _acces_corridor(scene, conv, allee_final, bati, cibles=reseau)
    if acces_g is None:
        return None
    acces_g = _plus_grand(acces_g.difference(allee_final))
    if (acces_g.is_empty or not isinstance(acces_g, Polygon) or acces_g.area < 0.5
            or acces_g.distance(allee_final) > 1e-6):
        return None
    retenues = [pc for pc in retenues if pc[0].intersection(acces_g).area <= 1e-6]
    if not retenues:
        return None
    places = [p for p, _ in retenues]
    cotes = {side for _, side in retenues}
    return len(retenues), allee_final, acces_g, places, cotes


def poser_stationnement(scene: Scene, conv: Conventions, *, cible: int, premiere_bande_y=None) -> int:
    """PLUSIEURS bandes d'allée (une grande assiette en porte plusieurs) : chaque bande est desservie par
    un accès relié à la VOIE ou au réseau de parking déjà posé, et chaque place touche son allée (aire ∩ =
    0). On pose la meilleure bande, on la retire du libre, on l'ajoute au réseau atteignable, et on
    recommence jusqu'à `cible` ou plus de place. Le dégagement d'allée reste vérifié EN DUR en aval : ce
    pavage multi-bandes lui donne de vraies allées (plus d'écroulement 27→2 sur une grande assiette).
    Renvoie le nb de places dessinées (≤ cible)."""
    if cible <= 0:
        return 0
    # Le programme et les étages n'agissent ici que par la cible. Rejouer le même
    # pavage dans un même repère si l'assiette, la voie, les exclusions, les objets
    # déjà posés et toutes les dimensions sont rigoureusement identiques.
    cache = scene.frame.__dict__.setdefault("_pavages_sol", {})
    obstacles = tuple((o.kind, o.geom_local) for o in scene.obstacles_sol())
    obstacles += tuple((o.kind, o.geom_local) for o in scene.objets
                       if o.kind in {"rampe", "place", "allee", "acces"})
    cle = (scene.assiette_local, tuple(scene.voie_local), scene.ppr_rouge_local, obstacles, marge_rue(scene),
           conv.place_largeur_m, conv.place_longueur_m, conv.allee_largeur_m,
           conv.acces_largeur_m, conv.passage_desserte_m, cible, premiere_bande_y,
           getattr(scene, "parking_compact", False),
           tuple(o.geom_local for o in scene.of("batiment_emprise"))
           if getattr(scene, "parking_rdc", False) and getattr(scene, "plateau_urbain", False) else ())
    if cle in cache:
        total, dessin, note = cache[cle]
        scene.objets.extend(Objet(kind,g) for kind,g in dessin)
        if note is not None:
            scene.stationnement_note = {**note, "cotes": list(note["cotes"])}
        return total
    if len(cache)>=128:
        cache.clear()
    debut = len(scene.objets)
    batis = [o.geom_local for o in scene.obstacles_sol()]
    bati = unary_union(batis) if batis else None
    free = scene.assiette_local.difference(bati) if bati is not None else scene.assiette_local
    # ETUDE-PRO-1 (essai 5) — complément aérien d'un sous-sol : jamais sur la rampe dessinée
    _rampes = [o.geom_local for o in scene.of("rampe")]
    if _rampes:
        free = free.difference(unary_union(_rampes).buffer(0.05))
    # aucune allée ni place en PPR rouge (interdiction) : hypothèse prudente
    if scene.ppr_rouge_local is not None and not scene.ppr_rouge_local.is_empty:
        free = free.difference(scene.ppr_rouge_local)
    free = _valide(free)
    bounds = scene.assiette_local.bounds
    # réseau de circulation atteignable : la voie, puis chaque allée/accès posé.
    reseau = unary_union(scene.voie_local) if scene.voie_local else None
    total, n_bandes = 0, 0
    cotes_all: set = set()
    while total < cible and n_bandes < _MAX_BANDES_PARKING:
        res = _poser_une_bande(scene, conv, free, bati, reseau, cible - total, bounds,
                               ordonnee=premiere_bande_y if n_bandes == 0 else None)
        if res is None:
            break
        nb, allee_final, acces_g, places, cotes = res
        scene.ajouter(Objet("allee", allee_final))
        scene.ajouter(Objet("acces", acces_g))
        for p in places:
            scene.ajouter(Objet("place", p))
        total += nb
        n_bandes += 1
        cotes_all |= cotes
        # la bande (allée + accès + places) sort du libre ; allée + accès entrent dans le réseau.
        occupe = unary_union([allee_final, acces_g] + places)
        free = _valide(free.difference(occupe.buffer(0.05)))
        voie_allee = unary_union([allee_final, acces_g])
        reseau = voie_allee if reseau is None else unary_union([reseau, voie_allee])
        if free.is_empty:
            break
    if total == 0:
        cache[cle] = (0, (), None)
        return 0
    deux = len(cotes_all) == 2
    scene.stationnement_note = {
        "allee_unique": n_bandes <= 1, "bandes": n_bandes, "cotes": sorted(cotes_all), "deux_cotes": deux,
        "raison": (f"{n_bandes} bandes d'allée desservant les places (grande assiette)" if n_bandes > 1 else
                   ("places des deux côtés de l'allée unique" if deux else
                    "places d'un seul côté : la largeur libre perpendiculaire à l'allée n'autorise pas "
                    "une seconde rangée (il faut allée 5 m + 2 × 5 m de places = 15 m)")),
    }
    dessin = tuple((o.kind,o.geom_local) for o in scene.objets[debut:])
    cache[cle] = (total,dessin,{**scene.stationnement_note, "cotes": tuple(scene.stationnement_note["cotes"])})
    return total


def _acces_corridor(scene: Scene, conv: Conventions, allee_g: Polygon,
                    bati: Optional[BaseGeometry], cibles: Optional[BaseGeometry] = None) -> Optional[Polygon]:
    """Corridor (acces_largeur) reliant l'allée à sa cible de circulation — la limite voie par défaut, OU
    `cibles` (ex. voie ∪ allées déjà posées) pour qu'une 2ᵉ bande se raccorde au réseau existant. None si
    rien ne les relie."""
    from shapely.ops import nearest_points
    voie = cibles if (cibles is not None and not cibles.is_empty) else (
        unary_union(scene.voie_local) if scene.voie_local else None)
    if voie is None or voie.is_empty:
        return None
    vp, ap = nearest_points(voie, allee_g)
    seg = LineString([vp, ap])
    # ETUDE-STATIONNEMENT-FIX-5 (point 1) — l'accès doit RECOUPER l'allée (et la voie) sur une LARGEUR
    # ROULANTE, pas la toucher en un coin. On PROLONGE le point d'accostage DANS l'allée (d'`acces_largeur`) :
    # le corridor franchit alors la limite de l'allée sur toute sa largeur → jonction allée–accès large, pas
    # ponctuelle (cause des faux « 9/10/6 places » reliées par un seul point).
    if seg.length < 0.1:
        corridor = vp.buffer(conv.acces_largeur_m / 2.0, cap_style=3)
    else:
        dx, dy = (ap.x - vp.x) / seg.length, (ap.y - vp.y) / seg.length
        ap2 = (ap.x + dx * conv.acces_largeur_m, ap.y + dy * conv.acces_largeur_m)
        corridor = LineString([vp, ap2]).buffer(conv.acces_largeur_m / 2.0, cap_style=2)
    corridor = scene.assiette_local.intersection(corridor)
    # l'accès TOUCHE l'allée (sur une arête désormais) mais ne la recouvre pas, évite le bâti et la PPR rouge
    corridor = corridor.difference(allee_g)
    if bati is not None and not corridor.is_empty:
        corridor = corridor.difference(bati)
    if scene.ppr_rouge_local is not None and not corridor.is_empty:
        corridor = corridor.difference(scene.ppr_rouge_local)
    corridor = _plus_grand(corridor) if not corridor.is_empty else corridor
    if (corridor.is_empty or not isinstance(corridor, Polygon) or corridor.area < 0.5
            or corridor.distance(voie) > 0.6 or corridor.distance(allee_g) > 1e-6):
        return None
    return corridor


_PASSAGE_MIN_M = 2.4     # largeur roulante minimale d'un raccord accès–voie (cf. controles._PASSAGE_MIN_M)
_RACCORD_MARGE_M = 0.6   # marge INTERNE du couloir d'accès (= borne de `_acces_corridor`) : l'accès accoste la
                         # voie à ≤ 0,6 m. Ce dernier demi-mètre est comblé pour que le dessin touche la voie ;
                         # un accès arrêté PLUS LOIN est un vrai vide → non prolongé → refusé par le contrôle.


def _contact_voie_m(g: BaseGeometry, voie_l: BaseGeometry) -> float:
    """Longueur continue du contact de l’accès avec le bord de voie."""
    c = voie_l.intersection(g.buffer(1e-8))  # bruit numérique au contact du contour
    segs = ([c] if c.geom_type == "LineString"
            else [s for s in getattr(c, "geoms", []) if s.geom_type == "LineString"])
    return max((s.length for s in segs), default=0.0)


def raccorder_acces_voie(scene: Scene, conv: Conventions) -> None:
    """ETUDE-STATIONNEMENT-FIX-6 (point 1) — APRÈS le pavage, AVANT le contrôle : élargit la BOUCHE DE VOIE de
    chaque accès pour que le PLAN DESSINÉ touche RÉELLEMENT la voie sur ≥ passage (le contrôle reste STRICT,
    aucune bande de tolérance). Ne touche NI à la recherche NI à l'ordre des candidats : seule la GÉOMÉTRIE DE
    LA JONCTION change.

    L'accès posé par `_acces_corridor` accoste la voie en DIAGONALE (nearest_points) : sur une assiette où la
    voie est oblique / sur plusieurs bandes (L'Étang-Salé), il n'y touche qu'en un COIN (contact ponctuel), même
    quand l'extension FIX-5 a élargi l'autre jonction (allée–accès). On greffe donc, SEULEMENT si le contact
    actuel < passage ET si l'accès est à ≤ `_RACCORD_MARGE_M` de la voie, une FENÊTRE PRISE SUR LA VOIE (de la
    largeur de l'accès), extrudée PERPENDICULAIREMENT vers l'intérieur jusqu'à rejoindre l'accès → contact plein,
    quelle que soit l'orientation. Le comblement reste dans l'assiette et ne chevauche ni bâti, ni places, ni
    allées, ni autres accès (sinon le contrôle « aucun chevauchement » invaliderait le plan) ; s'il est coupé
    avant d'atteindre un contact ≥ passage, l'accès reste inchangé → refusé par le contrôle strict."""
    from shapely.ops import nearest_points, substring
    from shapely.geometry import Point
    voie = unary_union(scene.voie_local) if scene.voie_local else None
    if voie is None or voie.is_empty:
        return
    voie_l = voie if voie.geom_type in ("LineString", "MultiLineString") else voie.boundary
    if voie_l.geom_type != "LineString":   # on raccorde segment par segment (substring exige une LineString)
        voie_l = max(list(voie_l.geoms), key=lambda s: s.length)
    occupants = unary_union([o.geom_local for o in scene.objets
                             if o.kind in ("batiment_emprise", "place", "allee", "noyau", "module")
                             and o.geom_local is not None and not o.geom_local.is_empty]
                            or [Polygon()])
    w = conv.acces_largeur_m
    # La fenêtre de recherche dépasse la rue, jamais la surface du plan.
    _BITE = 0.04
    cen = scene.assiette_local.representative_point()
    for obj in scene.of("acces"):
        g = obj.geom_local
        if not isinstance(g, Polygon) or g.is_empty:
            continue
        gap = g.distance(voie_l)
        if gap > _RACCORD_MARGE_M:
            continue                                   # s'arrête trop loin (vrai vide) → laissé tel quel, refusé
        if _contact_voie_m(g, voie_l) >= _PASSAGE_MIN_M:
            continue                                   # recouvre déjà la voie ≥ 2,40 m (témoins) → rien à faire
        vp, _ap = nearest_points(voie_l, g)
        d0 = voie_l.project(Point(vp.x, vp.y))
        autres = unary_union([occupants] + [a.geom_local for a in scene.of("acces")
                                            if a is not obj and a.geom_local is not None])
        ppr = scene.ppr_rouge_local
        a_ppr = ppr is not None and not getattr(ppr, "is_empty", True)

        def _bouche(d_lo):
            """Bouche d'accès prise sur une FENÊTRE DE VOIE [d_lo, d_lo+w] : son côté voie SUIT la limite (même
            tracé), MORD l'emprise de la voie de `_BITE` et s'enfonce dans l'assiette de `gap+w` jusqu'à l'accès.
            Son intersection avec la voie vaut donc toute la largeur de la fenêtre."""
            d_lo = max(0.0, min(max(0.0, voie_l.length - w), d_lo))
            vseg = substring(voie_l, d_lo, d_lo + w)
            if vseg.geom_type != "LineString" or vseg.length < w - 0.05:
                return None
            co = list(vseg.coords)
            pa, pb = co[0], co[-1]
            tx, ty = pb[0] - pa[0], pb[1] - pa[1]
            tl = (tx * tx + ty * ty) ** 0.5
            if tl <= 1e-9:
                return None
            nx, ny = -ty / tl, tx / tl                 # normale, orientée vers l'intérieur de l'assiette
            if nx * (cen.x - pa[0]) + ny * (cen.y - pa[1]) < 0:
                nx, ny = -nx, -ny
            prof = gap + w
            outer = [(x - nx * _BITE, y - ny * _BITE) for x, y in co]            # mord l'emprise de la voie
            inner = [(x + nx * prof, y + ny * prof) for x, y in reversed(co)]    # s'enfonce vers l'accès
            m = Polygon(outer + inner)
            return m if (m.is_valid and m.area > 0.5) else None

        # fenêtres candidates : la plus proche de l'accès D'ABORD, puis en balayant la voie de part et d'autre
        # (portée latérale ~2·largeur), pour trouver, si besoin, un raccord sur une AUTRE portion de voie.
        pas = max(0.5, w / 4.0)
        offs = sorted({round(k * pas, 2) for k in range(-int(2 * w / pas), int(2 * w / pas) + 1)}, key=abs)
        bouches = [b for b in (_bouche(d0 - w / 2.0 + off) for off in offs) if b is not None]

        def _essayer(bouche):
            # Une intersection tangente peut aussi contenir des lignes isolées.
            c = bouche.intersection(scene.assiette_local).buffer(0)
            if not c.is_empty and not autres.is_empty:
                c = c.difference(autres)               # jamais sur bâti, places, allées, autre accès
            if a_ppr and not c.is_empty:
                c = c.difference(ppr)                  # route l'accès HORS de la zone rouge
            if c.is_empty or not c.intersects(g):      # doit rester RACCORDÉ à l'accès (une seule pièce)
                return None
            ng = _plus_grand(unary_union([g, c]).buffer(0))
            if (isinstance(ng, Polygon) and not ng.is_empty
                    and _contact_voie_m(ng, voie_l) >= _PASSAGE_MIN_M):
                return ng
            return None

        # Raccord : une portion de voie recouverte ≥ 2,40 m HORS zone rouge (bâti et places
        # toujours hors zone). On essaie d'abord la fenêtre la plus proche, puis les autres portions de voie.
        retenu = next((r for b in bouches for r in [_essayer(b)] if r is not None), None)
        if retenu is not None:
            obj.geom_local = retenu
            continue
        # Pas de deuxième passage à travers un EBC, une réserve ou le rouge.
        # Sans raccord, le contrôle d'accès conserve l'échec.


# ---------------------------------------------------------------- stationnement en SOUS-SOL (Lot 3)
def poser_sous_sol(scene: Scene, conv: Conventions, *, cible: int, niveaux: int = 1, decaler: bool = True) -> int:
    """ETUDE-V6-2 (Lot 3) / V6-5 — parking ENTERRÉ sur un nombre de niveaux CHOISI (`niveaux` ∈ {1, 2}).
    Chaque niveau tient `per_niveau` places RÉELLES sur son emprise (packées sur la géométrie) ; la capacité
    du sous-sol est donc BORNÉE à `niveaux × per_niveau` — jamais on ne suppose un 2ᵉ niveau non choisi. On
    pose une rampe d'accès au sol, puis on DESSINE le niveau −1 (et −2 si choisi et nécessaire). Le sol reste
    libre pour le bâti et la pleine terre. Renvoie le nombre de places RÉELLEMENT logées (≤ cible)."""
    niveaux = max(1, int(niveaux or 1))
    if cible <= 0:
        scene.sous_sol = {"places": 0, "emprise_m2": 0.0, "rampe_m2": 0.0,
                          "m2_par_place": conv.m2_par_place_sous_sol,
                          "niveaux_sous_sol": niveaux, "places_par_niveau": 0}
        return 0
    # rampe au sol RÉALISTE — profondeur du sous-sol / pente max = longueur ; × largeur = surface.
    w = conv.rampe_largeur_m
    # ETUDE-REPRISE-3 (étape 7) — SEMI-ENTERRÉ : sur un terrain en pente, le niveau de parking est accessible
    # depuis l'AVAL ; la rampe ne descend que de (hauteur du niveau − relief sous le bâtiment), et disparaît
    # (accès de plain-pied) si le relief l'égale. La façade aval (relief + niveaux) est contrôlée à part.
    _relief = float(getattr(scene, "relief_sous_bati_m", 0.0) or 0.0)
    _prof = max(0.0, conv.hauteur_sous_sol_m - _relief)
    longueur = _prof / (conv.rampe_pente_max_pct / 100.0)
    rampe_m2 = round(w * longueur, 1)
    batis = [o.geom_local for o in scene.of("batiment_emprise")]
    bati = unary_union(batis) if batis else None
    free = scene.assiette_local.difference(bati) if bati is not None else scene.assiette_local
    if scene.ppr_rouge_local is not None and not scene.ppr_rouge_local.is_empty:
        free = free.difference(scene.ppr_rouge_local)
    if getattr(scene, "interdit_ss", None) is not None:
        free = free.difference(scene.interdit_ss)
    free = _valide(free)
    ax0, ay0, ax1, ay1 = scene.assiette_local.bounds
    y0, y1 = (ay0, ay0 + longueur) if scene.voie_bas else (ay1 - longueur, ay1)
    xc = (ax0 + ax1) / 2.0
    rampe = free.intersection(rect(xc - w / 2.0, y0, xc + w / 2.0, y1))
    rampe = _plus_grand(rampe) if not rampe.is_empty else rampe
    if isinstance(rampe, Polygon) and rampe.area > 1.0:
        scene.ajouter(Objet("rampe", rampe, niveau=-1))

    # ETUDE-V6-5 — empreinte du sous-sol (il PEUT passer sous le bâti ; on exclut le PPR rouge). Capacité
    # d'UN niveau = places packées sur cette empreinte. La capacité totale est bornée à niveaux × per_niveau.
    footprint = _footprint_sous_sol(scene)
    fronts = getattr(scene, "degage_les_places", False)
    per_niveau = _capacite_niveau(footprint, conv, decaler, fronts=fronts)
    total_cap = niveaux * per_niveau
    places = min(cible, total_cap)                       # jamais plus que ce que les niveaux CHOISIS tiennent
    # répartition fill-first : niveau −1 rempli d'abord, le reste au −2 (seulement si 2 niveaux choisis).
    n1 = min(places, per_niveau)
    n2 = max(0, places - n1) if niveaux >= 2 else 0
    e1 = _dessiner_niveau(scene, footprint, conv, n_cible=n1, niveau=-1, decaler=decaler)
    e2 = _dessiner_niveau(scene, footprint, conv, n_cible=n2, niveau=-2, decaler=decaler) if n2 > 0 else 0.0
    # Le pavage à la cible peut différer du maximum. Seuls les rectangles présents comptent.
    n1 = sum(o.niveau == -1 for o in scene.of("place_ss"))
    n2 = sum(o.niveau == -2 for o in scene.of("place_ss"))
    places = n1 + n2
    # L’emprise horizontale et le cumul des surfaces de parking sont distincts.
    emprise = round(unary_union([o.geom_local for o in scene.of("sous_sol_emprise")]).area, 1)
    scene.sous_sol = {"places": places, "emprise_m2": emprise, "rampe_m2": rampe_m2,
                      "m2_par_place": conv.m2_par_place_sous_sol,
                      "rampe_profondeur_m": round(_prof, 2), "relief_aval_m": round(_relief, 1), "rampe_pente_pct": conv.rampe_pente_max_pct,
                      "rampe_longueur_m": round(longueur, 1), "rampe_largeur_m": w,
                      # niveaux CHOISI (jamais dérivé), capacité d'un niveau, répartition dessinée.
                      "niveaux_sous_sol": niveaux, "places_par_niveau": per_niveau,
                      "places_niveau_moins1": n1, "places_niveau_moins2": n2,
                      "emprise_dessinee_m2": emprise, "surface_cumulee_m2": round(e1 + e2, 1)}
    return places


def _footprint_sous_sol(scene: Scene) -> Polygon:
    """ETUDE-V6-8 (item 4) — empreinte où le sous-sol peut s'étendre : la ZONE d'implantation (reculs déduits,
    donc HORS marge plantée, qui est dans les reculs), moins le PPR rouge. Le sous-sol PEUT ainsi DÉBORDER du
    bâtiment (la zone est plus grande que l'emprise bâtie), sans empiéter sur la marge plantée. La pleine terre
    ≥ 30 % reste garantie par le contrôle « Perméabilité » (qui rend infaisable tout sous-sol qui la mange).
    Déterministe."""
    zone = scene.zone_local
    if getattr(scene, "interdit_ss", None) is not None:
        zone = _valide(zone.difference(scene.interdit_ss))
    interdit = (scene.ppr_rouge_local if (scene.ppr_rouge_local is not None
                                          and not scene.ppr_rouge_local.is_empty) else None)
    return _valide(zone.difference(interdit)) if interdit is not None else zone


def _pack_dir(footprint: Polygon, conv: Conventions, n_cible: int, decaler: bool = True, *, fronts=False):
    """ETUDE-PRO-1 (essai 6) — meilleur pavage parmi quelques DÉCALAGES de la grille (en profondeur et le long des
    rangées) : la grille partait toujours du coin de la boîte englobante (T05 : 30 places où l'architecte en
    dessine 32 sous la même barre). Chaque place reste un rectangle réel contenu dans l'empreinte."""
    pw, pl, aw = conv.place_largeur_m, conv.place_longueur_m, conv.allee_largeur_m
    bande = 2 * pl + aw
    best = None
    for dy in ((0.0, bande / 4, bande / 2, 3 * bande / 4) if decaler else (0.0,)):
        for dx in ((0.0, pw / 2) if decaler else (0.0,)):
            r = _pack_dir_grille(footprint, conv, n_cible, dx, dy, rangee_simple=decaler, fronts=fronts)
            if best is None or len(r[0]) > len(best[0]):
                best = r
            if len(best[0]) >= n_cible:
                return best
    return best


def _pack_dir_grille(footprint: Polygon, conv: Conventions, n_cible: int, dx: float = 0.0, dy: float = 0.0,
                     rangee_simple: bool = True, *, fronts=False):
    """Pave UN niveau de parking dans UNE orientation : bandes « deux rangées + allée centrale » empilées
    en profondeur (selon y), places des deux côtés, toutes CLIPPÉES à l'empreinte. Déterministe."""
    pw, pl, aw = conv.place_largeur_m, conv.place_longueur_m, conv.allee_largeur_m
    bande = 2 * pl + aw
    fx0, fy0, fx1, fy1 = footprint.bounds
    fx0, fy0 = fx0 + dx, fy0 + dy
    places: list = []
    allees: list = []

    from shapely.prepared import prep as _prep
    _fp = _prep(footprint)      # ETUDE-PRO-1 (essai 13) — même test, géométrie préparée (rapide)

    def dans(p: Polygon) -> bool:
        return _fp.covers(p.buffer(-1e-9))

    b = 0
    while len(places) < n_cible:
        base = fy0 + b * bande
        if base + (pl + aw if rangee_simple else bande) > fy1 + 1e-9:
            break
        # dernière bande : si la profondeur ne porte qu'une rangée + l'allée, la rangée basse seule est essayée
        yc = base + pl + aw / 2.0
        allee = _plus_grand(_valide(footprint.intersection(rect(fx0, yc - aw / 2.0, fx1, yc + aw / 2.0))))
        # Une case entière peut donner sur une encoche. La recherche conjointe
        # continue la file après les cases sans dégagement sur toute leur largeur.
        if fronts and allee.geom_type == "GeometryCollection":
            allee = _plus_grand(allee.buffer(0))
        front = _prep(allee.buffer(1e-7)) if fronts else None
        pose_ici = False
        for (yr0, yr1) in [(base, base + pl), (base + pl + aw, base + 2 * pl + aw)]:
            x = fx0
            while x + pw <= fx1 + 1e-9 and len(places) < n_cible:
                p = rect(x, yr0, x + pw, yr1)
                x += pw
                if dans(p):
                    if front is not None and not front.covers(rect(x-pw, base+pl, x, base+pl+aw)):
                        continue
                    places.append(p)
                    pose_ici = True
        if pose_ici and isinstance(allee, Polygon) and allee.area > 1.0:
            allees.append(allee)
        b += 1
    return places, allees


_PACK_CACHE: dict = {}


def _pack_niveau(footprint: Polygon, conv: Conventions, n_cible: int, decaler: bool = True, *, fronts=False):
    """ETUDE-PRO-1 (essai 13) — mémoïsé : la même empreinte était pavée à l'identique pour compter puis pour
    dessiner, et pour chaque version du plan (avec/sans complément, avec/sans décalage). Pavage déterministe :
    le résultat mis en cache est exactement celui qui serait recalculé."""
    cle = (footprint.wkb, int(n_cible), bool(decaler), conv.place_largeur_m, conv.place_longueur_m,
           conv.allee_largeur_m, fronts)
    r = _PACK_CACHE.get(cle)
    if r is None:
        if len(_PACK_CACHE) > 2000:
            _PACK_CACHE.clear()
        r = _pack_niveau_calc(footprint, conv, n_cible, decaler, fronts=fronts)
        _PACK_CACHE[cle] = r
    return list(r[0]), list(r[1])


def _pack_niveau_calc(footprint: Polygon, conv: Conventions, n_cible: int, decaler: bool = True, *, fronts=False):
    """Pave UN niveau de parking en gardant la MEILLEURE des DEUX orientations de bandes (ETUDE-V6-8 item 4 :
    le sous-sol DÉBORDE du bâtiment et occupe au mieux l'empreinte autorisée — bandes alignées sur le grand
    côté quand c'est plus efficace). Déterministe. Renvoie (places, allees) jusqu'à `n_cible` places."""
    if footprint.is_empty or footprint.area <= 1e-8:
        return [], []
    a = _pack_dir(footprint, conv, n_cible, decaler, fronts=fronts)
    # orientation à 90° : on tourne l'empreinte, on pave, puis on ramène places/allées dans le repère réel.
    cx, cy = footprint.centroid.x, footprint.centroid.y
    fr = rotate(footprint, 90, origin=(cx, cy))
    pr, ar = _pack_dir(fr, conv, n_cible, decaler, fronts=fronts)
    b = ([rotate(p, -90, origin=(cx, cy)) for p in pr],
         [rotate(al, -90, origin=(cx, cy)) for al in ar])
    return b if len(b[0]) > len(a[0]) else a


def _capacite_niveau(footprint: Polygon, conv: Conventions, decaler: bool = True, *, fronts=False) -> int:
    """Nombre MAX de places qu'un niveau de sous-sol tient sur l'empreinte (packing géométrique réel)."""
    places, _ = _pack_niveau(footprint, conv, 10_000, decaler, fronts=fronts)
    return len(places)


def _dessiner_niveau(scene: Scene, footprint: Polygon, conv: Conventions, *, n_cible: int, niveau: int,
                     decaler: bool = True) -> float:
    """Dessine UN niveau (contour d'emprise, allées, places numérotées) tagué `niveau` (−1 / −2). Renvoie
    l'aire de l'emprise dessinée (m²). Les places/allées/emprise portent des kinds dédiés pour la couche."""
    if n_cible <= 0:
        return 0.0
    places, allees = _pack_niveau(footprint, conv, n_cible, decaler,
                                 fronts=getattr(scene, "degage_les_places", False))
    if not places:
        return 0.0
    emprise = _valide(unary_union(places + allees))
    contour = _plus_grand(_valide(footprint.intersection(emprise.envelope)))
    if isinstance(contour, Polygon) and contour.area > 1.0:
        scene.ajouter(Objet("sous_sol_emprise", contour, niveau=niveau))
    for a in allees:
        if isinstance(a, Polygon) and a.area > 1.0:
            scene.ajouter(Objet("allee_ss", a, niveau=niveau))
    for i, p in enumerate(places):
        scene.ajouter(Objet("place_ss", p, niveau=niveau, ref=str(i + 1)))
    return round(contour.area, 1) if isinstance(contour, Polygon) else 0.0


# ---------------------------------------------------------------- espaces libres
def poser_espaces_libres(scene: Scene) -> None:
    """Espaces libres = assiette − (bâti ∪ places ∪ allées ∪ accès ∪ rampe). Mesuré, jamais annoncé."""
    occupe = [o.geom_local for o in scene.objets
              if o.kind in ("batiment_emprise", "place", "allee", "acces", "rampe")]
    if scene.parking_rdc:
        occupes = [o.geom_local for o in scene.obstacles_sol()]
        occupes += [o.geom_local for o in scene.objets if o.kind in ("place", "allee", "acces")]
        couvert = unary_union([o.geom_local for o in scene.of("batiment_emprise")])
        vide = couvert.difference(unary_union(occupes))
        for g in getattr(vide, "geoms", [vide]):
            if isinstance(g, Polygon) and g.area > 1e-6:
                scene.ajouter(Objet("sol_couvert", g, niveau=0))
    if not occupe:
        libres = scene.assiette_local
    else:
        libres = _valide(scene.assiette_local.difference(unary_union(occupe)))
    if libres.is_empty:
        return
    geoms = libres.geoms if isinstance(libres, MultiPolygon) else [libres]
    for g in geoms:
        if isinstance(g, Polygon) and g.area > 0.5:
            scene.ajouter(Objet("espace_libre", g))
