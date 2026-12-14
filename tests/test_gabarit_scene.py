"""GABARIT-3D-1 (pilote, étape 1 ter) — tests SCÈNE, MAILLAGE, PLANCHES, bloc PDF (révision Astra).

PUR (sans PostgreSQL) : maillage triangulé (maille non plane ≠ bilinéaire ; plan → pente constante),
lacune propagée, modèle bâti (hauteur null si non attribuée), planches (cadre tenu, aucun plafond,
une cote par point, thèmes). Un test `local` : lecture pixel-native (A1), invariant chiffres, état séparé,
déterminisme, parcelle multi-morceaux.
"""
from __future__ import annotations

import math
import os
import re

import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin

from labuse.gabarit import scene as SC
from labuse.gabarit.terrain_mesh import TerrainMesh
from labuse.gabarit.coupe_svg import coupe_svg, plan_cle_svg, _runs
from labuse.gabarit._geom import soustraire_intervalles
from labuse.exports.blocs import gabarit as BL


def _plan_mesh(n=60, gx=0.12, gy=-0.05, z0=100.0, hole=None):
    x0, y0 = 1000.0, 2000.0
    tr = from_origin(x0, y0 + n, 1.0, 1.0)
    jj, ii = np.meshgrid(np.arange(n), np.arange(n), indexing="ij")
    cx, cy = rasterio.transform.xy(tr, jj.ravel().tolist(), ii.ravel().tolist())
    cx = np.array(cx).reshape(n, n); cy = np.array(cy).reshape(n, n)
    z = (z0 + gx * (cx - x0) + gy * (cy - y0)).astype("float64")
    if hole:
        z[:, hole[0]:hole[1]] = np.nan
    return TerrainMesh(z, x0, y0 + n, 1.0), (x0, y0, n, gx, gy)


# ── A2 : maillage triangulé (maille non plane ≠ bilinéaire ; plan → pente constante) ───────────────

def test_maille_non_plane_suit_la_triangulation():
    # maille 0,0,0,4 : triangulé = 2 (face), bilinéaire = 1
    m = TerrainMesh(np.array([[0.0, 0.0], [0.0, 4.0]]), ox=0.0, oy=2.0, pas=1.0)
    assert abs(m.altitude(1.0, 1.0) - 2.0) < 1e-9        # pas 1.0 (bilinéaire)


def test_coupe_oblique_pente_constante():
    m, (x0, y0, n, gx, gy) = _plan_mesh()
    ux, uy = math.cos(math.radians(37)), math.sin(math.radians(37))
    zs = [m.altitude(x0 + 10.3 + ux * d, y0 + 8.7 + uy * d) for d in range(30)]
    pentes = [(zs[i + 1] - zs[i]) * 100 for i in range(len(zs) - 1)]
    assert max(pentes) - min(pentes) < 1e-6              # un plan reste un plan
    assert abs(sum(pentes) / len(pentes) - (gx * ux + gy * uy) * 100) < 1e-6


def test_maillage_lacune_propagee():
    m, (x0, y0, n, *_1) = _plan_mesh(hole=(20, 25))
    yr = y0 + n - (n // 2 + 0.5)
    assert m.altitude(x0 + 22.5, yr) is None
    assert m.altitude(x0 + 5.5, yr) is not None


def test_coupe_par_franchissement_retrouve_crete():
    # A2/A1 : une crête de 40,00 m (sommet) ressort EXACTEMENT à 40,00 m (sans arrondi intermédiaire)
    arr = np.zeros((10, 10)); arr[5, 5] = 40.0
    m = TerrainMesh(arr, ox=0.0, oy=10.0, pas=1.0)
    prof = m.profil(5.5, 10.0, 0.0, -1.0, 9.0)            # ligne passant par le sommet (5,5)
    assert max(p["z"] for p in prof if p["z"] is not None) == 40.0
    # une crête entre deux échantillons au mètre est retrouvée ; l'échantillon la manque
    arr2 = np.zeros((12, 12)); arr2[5, :] = 4.0
    m2 = TerrainMesh(arr2, 0.0, 12.0, 1.0)
    ux, uy = math.sin(math.radians(20)), -math.cos(math.radians(20))
    p2 = m2.profil(2.3, 12.0, ux, uy, 9.0)
    assert max(p["z"] for p in p2 if p["z"] is not None) >= 3.95
    ech = [m2.altitude(2.3 + ux * d, 12.0 + uy * d) for d in range(10)]
    assert max(z for z in ech if z is not None) < 3.95


def test_altitude_bord_lacune_face_valide():
    # A1 : au bord d'une lacune, un point sur la diagonale d'une face VALIDE garde son altitude
    arr = np.array([[0., 0., 0.], [0., 0., np.nan], [0., 0., 0.]])
    m = TerrainMesh(arr, 0.0, 3.0, 1.0)
    assert m.altitude(1.5, 1.5) is not None               # face valide → altitude conservée


def test_faces_bornees_et_valides():
    m, (x0, y0, n, *_1) = _plan_mesh(hole=(20, 25))
    f = m.faces(x0, y0 + n, bounds=(x0 + 5, y0 + n - 15, x0 + 15, y0 + n - 5))
    assert f["triangles"] and len(f["vertices"]) < n * n   # borné, pas toute la fenêtre
    assert all(len(t) == 3 for t in f["triangles"])


# ── trous + bâti (modèle revu) ─────────────────────────────────────────────────────────────────────

def test_polys_local_conserve_trous():
    from shapely.geometry import Polygon
    p = Polygon([(0, 0), (10, 0), (10, 10), (0, 10)], holes=[[(3, 3), (7, 3), (7, 7), (3, 7)]])
    polys = SC._polys_local(p, 0, 0)
    assert len(polys) == 1 and len(polys[0]["trous"]) == 1


def _gr_batis(sources):
    import types

    def poly(ox, hb):
        return {"type": "Feature", "properties": {"hauteur_bdtopo_m": hb},
                "geometry": {"type": "Polygon", "coordinates": [[[55.45 + ox, -20.88], [55.45 + ox + 1e-4, -20.88],
                             [55.45 + ox + 1e-4, -20.8799], [55.45 + ox, -20.8799], [55.45 + ox, -20.88]]]}}
    fc = {"type": "FeatureCollection", "features": [poly(i * 2e-4, h) for i, h in enumerate(sources)]}
    return types.SimpleNamespace(batiExistantGeoJSON=fc)


class _SamplerNul:
    def altitude(self, x, y):
        return 10.0


def test_bati_hauteur_bdtopo_ou_contour_seul():
    # hauteur PROPRE au bâtiment (BD TOPO) → volume ; pas de hauteur → contour seul (null, pas de défaut)
    b = SC._batiments(_gr_batis([6.0, None]), _SamplerNul(), 0, 0)
    assert b[0]["attribution"] == "bdtopo" and b[0]["hauteur_m"] == 6.0 and b[0]["volume"] is True
    assert b[1]["hauteur_m"] is None and b[1]["volume"] is False      # contour seul
    assert all(x["pied_m"] == 10.0 for x in b)                         # pied conventionnel
    # sans sampler (pied inconnu) → pas de volume même avec hauteur
    nopied = SC._batiments(_gr_batis([6.0]), None, 0, 0)
    assert nopied[0]["volume"] is False


def test_scene_id_sur_scene_serialisee():
    # A2/A3 : l'identifiant = hachage de la scène sérialisée ; sommet, exclusion ET adresse comptent
    def mk(**kw):
        base = dict(idu="X", scene_id="", adresse="1 Rue A", exclusions=[],
                    terrain={"faces_parcelle": {"vertices": [[0, 0, 1.0]], "triangles": [], "pas_m": 1}})
        base.update(kw); return SC.Scene(**base)
    s0 = mk()
    assert s0.scene_id == "" and SC._hash_scene(s0)                    # id = hash de la sérialisation
    s_v = mk(terrain={"faces_parcelle": {"vertices": [[0, 0, 2.0]], "triangles": [], "pas_m": 1}})
    s_e = mk(exclusions=[{"ext": [[1, 1]], "trous": []}])
    s_a = mk(adresse="2 Rue B")
    ids = {SC._hash_scene(x) for x in (s0, s_v, s_e, s_a)}
    assert len(ids) == 4                                               # sommet/exclusion/adresse → id distinct


# ── indicateurs : pente max 5 m à deux bornes, hors bâti ±1 m ─────────────────────────────────────

def test_pente_max_5m_deux_bornes_hors_bati():
    profil = [{"d": float(i), "z": round(100 + 0.1 * i, 3)} for i in range(21)]
    ind = SC._indicateurs(profil, parcelle_spans=[[0.0, 20.0]], bati_spans=[[8.0, 12.0]], voie=None)
    pm = ind["pente_max_5m"]
    assert pm["disponible"] and "d0" in pm and "d1" in pm
    assert not (7.0 <= pm["d0"] <= 13.0 and 7.0 <= pm["d1"] <= 13.0)   # fenêtre hors bâti ±1 m


def test_pente_max_atteinte_entre_les_sommets_ou_a_la_limite():
    profil = [{"d": d, "z": z} for d, z in [(0, 0), (4, 0), (8, 8), (10, 7), (12, 0)]]
    # Le sommet à 8 m est la fin de la fenêtre. Son départ à 3 m est entre deux sommets.
    assert SC._pente_max(profil, [(1, 11)], []) == {
        "disponible": True, "d0": 3.0, "d1": 8.0, "pente_pct": 160.0}
    assert not SC._pente_max(profil, [(0, 4), (7, 10)], [])["disponible"]
    assert not SC._pente_max(profil, [(1, 9)], [(4.5, 4.6)])["disponible"]


def test_pente_acces_seulement_si_continu():
    profil = [{"d": float(i), "z": (None if i == 5 else 1.0 * i)} for i in range(15)]
    voie = {"etablie": True, "intersection_d": 2.0}
    ind = SC._indicateurs(profil, [[8.0, 14.0]], [], voie)
    assert ind["pente_acces_pct"] is None                # lacune à 5 → pas de pente d'accès


def test_soustraire_emprise():
    assert soustraire_intervalles((0, 10), [(3, 5)]) == [(0, 3), (5, 10)]


# ── planches : cadre tenu, aucun plafond, une cote par point, thèmes ──────────────────────────────

def _coupe_demo(attribution="bdtopo", plat=False, zone=True):
    profil = [{"d": float(i), "z": (100.0 if plat else round(100 + 0.2 * i, 2))} for i in range(40)]
    b = {"d0": 10.0, "d1": 18.0, "facade_amont_m": profil[10]["z"], "facade_aval_m": profil[18]["z"],
         "pied_m": profil[14]["z"], "hauteur_m": (7.0 if attribution else None), "attribution": attribution}
    return {"label": "A", "titre": "Coupe A-A′ — pente dominante", "voie": None, "longueur_m": 39.0,
            "profil": profil, "limites_parcelle_d": [[2.0, 37.0]],
            "zone_implantation_d": [[8.0, 22.0]] if zone else [], "zone_presente": zone,
            "batiments": [b],
            "indicateurs": SC._indicateurs(profil, [[2.0, 37.0]], [[10.0, 18.0]], None),
            "cotes": SC._stats_coupe(profil),
            "cotes_points": {"points": [{"d": 2.0, "z": profil[2]["z"], "role": "limite"},
                                        {"d": 37.0, "z": profil[37]["z"], "role": "limite"},
                                        {"d": 10.0, "z": profil[10]["z"], "role": "facade"}]}}


def _coupe_pente(slope):
    """Coupe : bâti en [10,18], terrain de pente `slope` → écart sur le segment [10, 21] = slope × 11."""
    profil = [{"d": float(i), "z": round(100 + slope * i, 3)} for i in range(40)]
    b = {"d0": 10.0, "d1": 18.0, "facade_amont_m": profil[10]["z"], "facade_aval_m": profil[18]["z"],
         "pied_m": profil[14]["z"], "hauteur_m": 7.0, "attribution": "bdtopo"}
    return {"label": "A", "titre": "Coupe A", "voie": None, "longueur_m": 39.0,
            "profil": profil, "limites_parcelle_d": [[2.0, 37.0]],
            "zone_implantation_d": [[8.0, 22.0]], "zone_presente": True, "batiments": [b],
            "indicateurs": SC._indicateurs(profil, [[2.0, 37.0]], [[10.0, 18.0]], None),
            "cotes": SC._stats_coupe(profil), "cotes_points": {"points": []}}


def test_rupture_losange_seuil_1m5():
    """LOT 1 — le losange « rupture à vérifier » n'apparaît QUE si le terrain varie ≥ 1,5 m sur le segment
    du bâti ; sinon ni losange, ni libellé, ni ligne de légende."""
    au_dessus = coupe_svg(_coupe_pente(0.3))     # écart 3,3 m ≥ 1,5
    assert "Rupture du terrain à vérifier" in au_dessus            # losange + libellé
    assert "rupture du terrain à vérifier" in au_dessus            # ligne de légende (minuscule)
    en_dessous = coupe_svg(_coupe_pente(0.05))   # écart 0,55 m < 1,5
    assert "Rupture du terrain à vérifier" not in en_dessous       # pas de losange/libellé
    assert "rupture du terrain à vérifier" not in en_dessous       # pas de ligne de légende


def test_anti_escalier_detecte_les_paliers():
    """Correction LOT 2 — une coupe ne doit pas être faite de paliers plats + marches (donnée grossière
    rééchantillonnée). `palier_max_m` ≥ 2 m = escalier : le contrôle « < 2 m » ÉCHOUE sur un escalier
    (type RGE ALTI 5 m servi en 0,5 m) et PASSE sur un relief naturel fin (LiDAR HD 0,5 m)."""
    from labuse.gabarit.coupe_svg import palier_max_m
    SEUIL = 2.0
    escalier = [{"d": i * 0.5, "z": 100.0 + int((i * 0.5) // 5)} for i in range(60)]   # paliers de 5 m
    naturel = [{"d": i * 0.5, "z": round(100.0 + 0.005 * i, 3)} for i in range(60)]      # pente douce ~1 %
    assert palier_max_m(escalier) >= SEUIL, "l'escalier DOIT être détecté (le contrôle < 2 m échouerait)"
    assert palier_max_m(naturel) < SEUIL, "un relief naturel fin ne doit pas être vu comme un escalier"


def _boites_libelles(svg):
    """Boîtes (x0,x1,y0,y1) des libellés à fond opaque (couples <rect .../><text>…</text> de `_label_box`)."""
    out = []
    for m in re.finditer(r'<rect x="([\-\d.]+)" y="([\-\d.]+)" width="([\d.]+)" height="([\d.]+)"[^>]*/>'
                         r'<text[^>]*>([^<]*)</text>', svg):
        x, y, w, h = (float(m.group(i)) for i in range(1, 5))
        out.append((m.group(5), x, x + w, y, y + h))
    return out


def _chevauchent(a, b):
    return not (a[2] < b[1] or a[1] > b[2] or a[4] < b[3] or a[3] > b[4])


def test_sol_non_mesure_sous_element_couvert():
    """Finition — sous l'emprise bâtie, une BOSSE locale (varangue) qui dépasse les deux sols voisins de
    ≥ 1,5 m : la bosse N'EST PLUS TRACÉE (trou dans le relevé principal), un trait DROIT pointillé relie les
    deux sols voisins, UN SEUL libellé « sol non mesuré sous un élément couvert », PAS de losange de rupture,
    et AUCUNE cote sur la bosse. Une vraie pente ne déclenche rien (pas de faux positif)."""
    c = _coupe_pente(0.0)                                  # terrain plat à 100 m
    for p in c["profil"]:
        if 11.0 <= p["d"] <= 17.0:
            p["z"] = 102.0                                  # bosse de 2 m sous le bâti [10,18]
    c["cotes_points"] = {"points": [{"d": 14.0, "z": 102.0, "role": "haut"},   # « haut » tombe SUR la bosse
                                    {"d": 2.0, "z": 100.0, "role": "limite"}]}
    svg = coupe_svg(c, detail=True)
    assert svg.count("sol non mesuré sous un élément couvert") == 2   # 1 libellé + 1 ligne de légende (pas 2 libellés)
    assert "Rupture du terrain à vérifier" not in svg                # losange supprimé (rupture = l'élément couvert)
    assert svg.count("102,0 m") == 0                                 # aucune cote sur la bosse (102 m écartée)
    # un trait DROIT pointillé « 1 3 » (couvert) remplace la bosse dans le relevé principal
    assert 'stroke-dasharray="1 3"' in svg
    naturel = coupe_svg(_coupe_pente(0.3))                 # pente franche : un côté haut relève le voisin
    assert "sol non mesuré sous un élément couvert" not in naturel  # pas de faux positif


def test_dedup_cotes_quasi_identiques():
    """Finition — deux cotes à < 3 m sur l'axe ET < 0,2 m d'altitude font double emploi : on garde LA LIMITE."""
    from labuse.gabarit.coupe_svg import _dedup_cotes
    pts = [{"d": 60.0, "z": 401.8, "role": "bas"}, {"d": 61.5, "z": 401.8, "role": "limite"},
           {"d": 30.0, "z": 406.3, "role": "limite"}, {"d": 31.0, "z": 406.4, "role": "haut"},
           {"d": 10.0, "z": 410.0, "role": "voie"}]
    out = _dedup_cotes(pts)
    assert len(out) == 3                                           # (401,8)×2→1, (406,3/406,4)×2→1, voie
    bas = [p for p in out if abs(p["z"] - 401.8) < 0.05][0]
    assert bas["role"] == "limite"                                # on garde la limite, pas le « bas »
    assert any(p["role"] == "limite" and abs(p["z"] - 406.3) < 0.05 for p in out)   # garde 406,3 (limite)
    loin = [{"d": 10.0, "z": 400.0, "role": "limite"}, {"d": 20.0, "z": 400.0, "role": "limite"}]
    assert len(_dedup_cotes(loin)) == 2                           # > 3 m → les deux gardées


def test_cote_evite_la_pente_max_5m():
    """Finition 4a — « pente max N % sur 5 m » et les cotes d'altitude ne se chevauchent JAMAIS (boîtes 2D),
    même quand une cote tombe sous le libellé de pente (cas CT0442)."""
    c = _coupe_pente(0.25)                                 # pente forte → pente max 5 m disponible
    c["cotes_points"] = {"points": [{"d": float(d), "z": round(100 + 0.25 * d, 1), "role": "haut"}
                                    for d in range(4, 36, 3)]}      # cotes denses tout le long
    svg = coupe_svg(c, detail=True)
    boites = _boites_libelles(svg)
    pentes = [b for b in boites if b[0].startswith("pente max")]
    cotes = [b for b in boites if b[0].endswith(" m") and not b[0].startswith("pente")]
    assert pentes and cotes
    for p in pentes:
        assert not any(_chevauchent(p, k) for k in cotes), "une cote chevauche « pente max … »"


def test_coupe_affiche_la_meme_pente_au_dixieme_dans_les_deux_formats():
    coupe = _coupe_pente(0.685)
    for detail in (False, True):
        assert "pente max 68,5 % sur 5 m" in coupe_svg(coupe, detail=detail)


def test_plan_cle_lettres_axe_sans_chevauchement():
    """Finition 4b — deux extrémités d'axes proches d'un même coin (cas DX0049) : les lettres A/A′/B/B′ (et
    « voie ») sont décalées → aucune ne se superpose."""
    scene = {"contour_cadastral": [{"ext": [[0, 0], [20, 0], [20, 20], [0, 20], [0, 0]], "trous": []}],
             "zone_implantation": [], "batiments": [],
             "axes_plan": {"A": {"label": "A", "p0": [1, 1], "p1": [19, 12]},
                           "B": {"label": "B", "p0": [19, 14], "p1": [2, 2]}},   # B′ tombe près de A
             "coupes": [{"voie": {"etablie": True, "point_local": [18, 13]}}]}
    svg = plan_cle_svg(scene, theme="sombre", width=210, height=108)
    lettres = [b for b in _boites_libelles_simple(svg) if b[0] in ("A", "A′", "B", "B′", "voie")]
    for i in range(len(lettres)):
        for j in range(i + 1, len(lettres)):
            assert not _chevauchent(lettres[i], lettres[j]), f"{lettres[i][0]} chevauche {lettres[j][0]}"


def test_step_faces_allege_selon_taille():
    """LOT 5 — le maillage 3D s'allège selon la TAILLE du cadre : 0,5 m (petit) → 1 m → 2 m (plafond)."""
    from labuse.gabarit.scene import _step_faces
    assert _step_faces(40, 40, 0.5) == 1          # petit → 0,5 m
    assert _step_faces(70, 70, 0.5) == 2          # moyen → 1 m
    assert _step_faces(150, 150, 0.5) == 4         # grand → 2 m
    assert _step_faces(2000, 2000, 0.5) == 4       # énorme → plafonné à 2 m (temps rapporté)


def test_faces_allegees_moins_de_sommets_coupe_inchangee():
    """LOT 5 — un maillage à 1 m a ~4× moins de sommets qu'à 0,5 m (ouverture bornée) ; la COUPE
    (profil par franchissement des faces) suit le pas du maillage, mais l'échantillonneur de coupe reste
    en 0,5 m dans la scène (step 1) — ici on vérifie seulement l'allègement des faces + le pas annoncé."""
    a = np.fromfunction(lambda i, j: 100 + 0.01 * i + 0.02 * j, (80, 80), dtype="float64")
    f1 = TerrainMesh(a, 1000.0, 2080.0, 0.5, step=1).faces(1000.0, 2080.0)
    f2 = TerrainMesh(a, 1000.0, 2080.0, 0.5, step=2).faces(1000.0, 2080.0)
    assert len(f2["vertices"]) < len(f1["vertices"]) / 3
    assert f1["pas_m"] == 0.5 and f2["pas_m"] == 1.0


def _boites_libelles_simple(svg):
    """Boîtes des <text> du plan-clé (sans fond) : largeur estimée au glyphe (fs×0,56)."""
    out = []
    for m in re.finditer(r'<text x="([\-\d.]+)" y="([\-\d.]+)"[^>]*font-size="(\d+)"[^>]*>([^<]*)</text>', svg):
        x, y, fs, t = float(m.group(1)), float(m.group(2)), int(m.group(3)), m.group(4)
        w = max(len(t) * fs * 0.56, 4.0)
        out.append((t, x - 2, x + w, y - fs, y + 3))
    return out


def _hors_cadre(svg, w, h, tol=1.0):
    faute = []
    for attr, lim in (("x", w), ("cx", w), ("x1", w), ("x2", w), ("y", h), ("cy", h), ("y1", h), ("y2", h)):
        for m in re.finditer(rf'\b{attr}="(-?\d+\.?\d*)"', svg):
            if not (-tol <= float(m.group(1)) <= lim + tol):
                faute.append((attr, float(m.group(1))))
    for m in re.finditer(r'points="([^"]+)"', svg):
        for pair in m.group(1).split():
            xx, yy = pair.split(",")
            if not (-tol <= float(xx) <= w + tol and -tol <= float(yy) <= h + tol):
                faute.append(("pt", pair))
    return faute


def test_coupe_svg_cadre_sans_plafond_faitage():
    svg = coupe_svg(_coupe_demo(), theme="clair", width=960, detail=True, adresse="12 Rue X", idu="97411000BZ1065")
    assert svg and svg.startswith("<svg")
    h = int(re.search(r'height="(\d+)"', svg).group(1))
    assert _hors_cadre(svg, 960, h) == []                # rien ne déborde (B6/B9)
    assert "H = V" in svg and svg.count("IGN 1989") == 1   # datum une fois (barre)
    assert "plafond" not in svg.lower()
    assert "emprise bâtie" in svg                         # emprise au sol (B5)
    assert "bâti 7,0 m" in svg                            # hauteur BD TOPO (détail)
    assert "scène " not in svg                            # plus d'identifiant de scène dans la coupe
    assert svg.count("Altitudes en m") == 1               # en-tête UNE ligne (datum une fois)
    # 3 bis — APERÇU : les DEUX bandes (parcelle, zone) + la légende présentes, MÊMES bornes que le détail ;
    # la ligne d'indicateurs (« traversée … ») reste réservée au détail.
    apercu = coupe_svg(_coupe_demo(), theme="clair", detail=False)
    bornes = lambda s: sorted(re.findall(r'data-band="([^"]+)" data-d0="([\d.]+)" data-d1="([\d.]+)"', s))
    assert "parcelle" in apercu and "zone d'implantation" in apercu   # bandes dans l'aperçu
    assert bornes(apercu) and bornes(apercu) == bornes(svg)           # mêmes bornes aperçu ↔ détail
    assert "traversée" not in apercu                                  # indicateurs = détail seulement
    assert "Rupture du terrain à vérifier" in apercu                 # rupture expliquée à côté du losange
    assert "profil sous le bâti" in apercu                           # légende : profil sous bâti distingué


def test_bati_sans_hauteur_sans_mention():
    svg = coupe_svg(_coupe_demo(attribution=None), theme="sombre")
    assert "emprise bâtie" in svg
    assert "Hauteur du bâtiment" not in svg               # hauteur null → contour/emprise seul


def test_implantation_band_etats():
    assert "non traversée" not in coupe_svg(_coupe_demo(zone=True), theme="clair", detail=True)  # zone traversée
    svg = coupe_svg(_coupe_demo(zone=False), theme="clair", detail=True)
    assert "indisponible" in svg                         # pas de zone → indisponible (bande détail)
    vide = {**_coupe_demo(zone=False), "surface_disponible_m2": 0}
    hors_axe = {**_coupe_demo(zone=True), "zone_implantation_d": [], "surface_disponible_m2": 35}
    for detail in (False, True):
        assert "0 m² disponible" in coupe_svg(vide, detail=detail)
        assert "non traversée" in coupe_svg(hors_axe, detail=detail)


def test_themes_clair_sombre_fond():
    assert 'background:#0f1115' in coupe_svg(_coupe_demo(), theme="sombre")
    assert 'background:#ffffff' in coupe_svg(_coupe_demo(), theme="clair")


def test_bati_plat_toit_cadre():
    svg = coupe_svg(_coupe_demo(plat=True), theme="clair")
    h = int(re.search(r'height="(\d+)"', svg).group(1))
    assert _hors_cadre(svg, 960, h) == []


def test_coupe_svg_none_si_vide():
    assert coupe_svg({"label": "A", "titre": "x", "longueur_m": 5.0,
                      "profil": [{"d": 0.0, "z": None}, {"d": 1.0, "z": None}],
                      "limites_parcelle_d": [], "zone_implantation_d": [], "batiments": [],
                      "indicateurs": {}, "cotes": {"disponible": False}, "cotes_points": {"points": []}}) is None


def test_plan_cle_nord_axes_voie():
    scene = {"contour_cadastral": [{"ext": [[0, 0], [20, 0], [20, 20], [0, 20], [0, 0]], "trous": []}],
             "zone_implantation": [], "batiments": [],
             "axes_plan": {"A": {"label": "A", "p0": [0, 10], "p1": [20, 10]}},
             "coupes": [{"voie": {"etablie": True, "point_local": [10, 10]}}]}
    svg = plan_cle_svg(scene, theme="clair")
    assert svg and ">N<" in svg and ">A<" in svg and "A′" in svg and ">voie<" in svg


# ── bloc PDF gated ────────────────────────────────────────────────────────────────────────────────

def test_bloc_pdf_gated():
    scene = {"disponible": True, "scene_id": "x", "adresse": "y",
             "contour_cadastral": [{"ext": [[0, 0], [10, 0], [10, 10], [0, 10], [0, 0]], "trous": []}],
             "zone_implantation": [], "batiments": [], "axes_plan": {"A": {"label": "A", "p0": [0, 5], "p1": [10, 5]}},
             "coupes": [_coupe_demo()]}
    assert "coupes3d" not in BL.rendu({}, {"gabarit": None})
    html = BL.rendu({}, {"gabarit": None, "scene3d": scene})
    assert "coupes3d" in html and "Coupe A" in html


def test_pdf_pilote_detail_et_parite():
    """A4 — le PDF pilote régénère les coupes en DÉTAIL (detail=True) depuis la scène courante : même
    identifiant de scène + MÊMES cotes que l'écran, pour les DEUX coupes."""
    cA = _coupe_demo(); cB = dict(_coupe_demo()); cB["label"] = "B"; cB["titre"] = "Coupe B-B′ — orientée par la voie"
    scene = {"disponible": True, "scene_id": "sid-abc123", "adresse": "12 Rue X", "idu": "97411000BZ1065",
             "contour_cadastral": [{"ext": [[0, 0], [10, 0], [10, 10], [0, 10], [0, 0]], "trous": []}],
             "zone_implantation": [], "batiments": [],
             "axes_plan": {"A": {"label": "A", "p0": [0, 5], "p1": [10, 5]}, "B": {"label": "B", "p0": [5, 0], "p1": [5, 10]}},
             "coupes": [cA, cB]}
    bloc = BL._bloc_coupes_pilote(scene)
    # EXPORTS-FIX-4 (§4, e23ea26db ; compte rendu Gabarit 3D C10) — plus d'identifiant de scène imprimé ;
    # la référence de la parcelle, elle, l'est toujours.
    assert "sid-abc123" not in bloc
    assert "97411000BZ1065" in bloc
    cotes = lambda s: sorted(re.findall(r">([\d]+,[\d]+ m)<", s))
    for c in (cA, cB):
        ecran = coupe_svg(c, theme="clair", adresse="12 Rue X", idu="97411000BZ1065", detail=True)
        apercu = coupe_svg(c, theme="clair", adresse="12 Rue X", idu="97411000BZ1065", detail=False)
        assert cotes(ecran) and cotes(ecran) != cotes(apercu)    # le détail porte plus de cotes que l'aperçu
        for cote in cotes(ecran):                                # chaque cote du détail écran est dans le PDF
            assert cote in bloc
    assert "ortho" not in bloc.lower()                           # la photo n'entre PAS dans le PDF (étape 3)


def test_ortho_bbox_absolue():
    """B — la photo est tirée pour le CADRE de la scène : bbox absolue = cadre local + origine (EPSG:2975)."""
    from labuse.gabarit import ortho

    class _S:
        scene_id = "sid"
        terrain = {"cadre": [1.0, 2.0, 11.0, 22.0], "origin_2975": [336000.0, 7689000.0]}
    bb = ortho._bbox_absolue(_S())
    assert bb == (336001.0, 7689002.0, 336011.0, 7689022.0)
    assert ortho._bbox_absolue(type("X", (), {"scene_id": "s", "terrain": {}})()) is None


# ── locks sur base réelle ─────────────────────────────────────────────────────────────────────────

@pytest.mark.local
def test_locks_scene_base_reelle():
    url = os.environ.get("LABUSE_REEL_DATABASE_URL") or os.environ.get("LABUSE_DATABASE_URL")
    if not url or "labuse_test" in url:
        pytest.skip("base réelle requise")
    from labuse.config import get_settings
    if not get_settings().mnt1m_cog_file.exists():
        pytest.skip("fond 1 m absent")
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from labuse.api.gabarit import gabarit_detail
    from labuse.gabarit.terrain_mesh import TerrainMesh as TM
    eng = create_engine(url)
    # A1 — lecture pixel-native : même cote entre deux cadrages
    s1 = SC.charger_surface(336600, 7689700, 336680, 7689800, marge=40)
    s2 = SC.charger_surface(336600, 7689700, 336680, 7689800, marge=180)
    z1 = TM(s1.a, s1.ox, s1.oy, s1.pas).altitude(336637, 7689754)
    z2 = TM(s2.a, s2.ox, s2.oy, s2.pas).altitude(336637, 7689754)
    assert z1 is not None and z1 == z2
    idu = "97411000BZ1065"
    SC._MEMO.clear()
    with Session(eng) as db:
        gr = gabarit_detail(idu, db=db)
        s = SC.build_scene(db, idu)
    assert s.regles["zoneImplantationM2"] == gr.zoneImplantationM2         # chiffres identiques
    assert s.regles["hauteurReglementaireM"] == gr.hauteurReglementaireM
    assert "faces_parcelle" in s.terrain and "faces_voisinage" not in s.terrain   # A1 : un seul maillage
    assert set(s.etat) >= {"gabarit", "terrain_couverture", "coupes"}       # état séparé
    if s.disponible:
        assert s.etat["terrain_couverture"] > 0.5                           # parcelle couverte
    # déterminisme : rebuild après purge → même identifiant
    SC._MEMO.clear(); SC._open_cog.cache_clear()
    with Session(eng) as db:
        s2b = SC.build_scene(db, idu)
    assert s2b.scene_id == s.scene_id
    # parité (2 quater) : une demande de coupe avec un identifiant PÉRIMÉ est refusée (409)
    from fastapi import HTTPException
    from labuse.api.gabarit import gabarit_coupe_svg

    class _Req:
        cookies = {}
    SC._MEMO.clear()
    with Session(eng) as db:
        gabarit_coupe_svg(idu, "A", _Req(), sid=s.scene_id, db=db)          # bon id → OK
        with pytest.raises(HTTPException) as e:
            gabarit_coupe_svg(idu, "A", _Req(), sid="perime000000", db=db)   # id périmé → 409
        assert e.value.status_code == 409
