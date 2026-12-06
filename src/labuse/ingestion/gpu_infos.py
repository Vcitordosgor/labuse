"""SOURCES-1 lot 1 — DPU et PEB depuis les « informations » du GPU (API Carto `info-surf`).

Deux sources du mandat SOURCES-1, un seul canal amont (vérifié live 06/09/2026) :

· **DPU** (`dpu_perimetres`) — typeinf CNIG « 04 » = « Droit de préemption urbain » (+ variante
  renforcée, portée par le LIBELLE). Publié dans les annexes du PLU de CHAQUE commune (partition
  DU_<insee>) : on filtre par partition pour attribuer le périmètre à SA commune — une commune
  sans typeinf 04 n'a PAS publié son DPU au GPU (état « non publié », listé au rapport
  d'ingestion, jamais un zéro). Stockage : spatial_layers kind='dpu', subtype='dpu'|'dpu_renforce'.
  ⚠ SOURCES-2 lot 1 — le rapport producteurs proposait d'ajouter « TYPEINF=03 (anciens
  dépôts) » : VÉRIFIÉ CONTRAIRE chez le producteur le 13/09/2026 — l'unique typeinf 03 du 974
  (L'Étang-Salé, DU_97404) est libellé « Espace Naturel Sensible » = zone de préemption ENS du
  DÉPARTEMENT, pas un DPU communal. L'ingérer en kind='dpu' ferait mentir la cascade ; écarté,
  arbitrage au rapport SOURCES-2.

· **PEB** (`peb_dgac`) — typeinf CNIG « 27 » = « Plan d'exposition au bruit ». Zones A/B/C/D dans
  `txt`. Le PEB de Roland-Garros est republié par les annexes des PLU des communes concernées ;
  celui de Pierrefonds est ABSENT du GPU au 06/09/2026 (vérifié : 0 typeinf 27 sur la bbox de
  Saint-Pierre) — couverture partielle DITE. Les zones couvrent plusieurs communes → couche
  d'ÎLE (commune = NULL), dédoublonnée par (idurba, zone, empreinte géométrie).
  Stockage : spatial_layers kind='peb', subtype='a'|'b'|'c'|'d' (zone), attrs.zone en clair.

Requête par bbox de commune (même canal que sup_gpu.py), purge par kind avant réinsertion
(idempotent). Plafond API Carto 1000 features/réponse : compté et loggé si atteint.
"""
from __future__ import annotations

import hashlib
import json

import httpx
from sqlalchemy import text
from sqlalchemy.orm import Session

from .. import constants
from ..config import get_settings
from .layers_ingest import _insert_layer
from .run_all import REUNION_COMMUNES

BASE = "https://apicarto.ign.fr/api/gpu"
SOURCE_DPU = "GPU — droit de préemption urbain (info-surf)"
SOURCE_PEB = "PEB — plans d'exposition au bruit (DGAC via annexes GPU)"
#: SOURCES-FIX-4 (F-02) — ZAD et préemption ENS : même canal info-surf, ligne catalogue propre.
SOURCE_ZAD_ENS = "GPU — ZAD et préemption ENS (info-surf)"
TYPEINF_DPU = "04"
TYPEINF_PEB = "27"
#: COUVERTURE-24 lot 3 — informations CNIG reçues par le MÊME appel info-surf et jusqu'ici JETÉES :
#: 03 « zone de préemption dans un espace naturel et sensible » (Département) → kind `ens_preemption` ;
#: 05 « zone d'aménagement différé » (ZAD, R151-52 7°) → kind `zad`. Gardées par partition de commune
#: comme le DPU, jamais interprétées en DPU.
TYPEINF_ENS = "03"
#: COUVERTURE-24 lot 3 — les périmètres DPU établis D'APRÈS UNE DÉLIBÉRATION (zones du PLU, texte cité ;
#: attrs.origine = 'deliberation') ne viennent pas du GPU : ce chargeur ne les purge jamais.
_PAS_DELIBERATION = "COALESCE(attrs->>'origine', '') <> 'deliberation'"
TYPEINF_ZAD = "05"
CAP_API = 1000

_NOM_PAR_INSEE = dict(REUNION_COMMUNES)


def _bbox_geom(session: Session, commune: str) -> dict | None:
    # COUVERTURE-24 lot 3 — l'emprise vient d'abord du CONTOUR communal (mvt_communes) : l'emprise des
    # parcelles chargées est partielle sur une base réduite (et n'est pas la commune). Repli : parcelles.
    row = None
    if session.execute(text("SELECT to_regclass('mvt_communes') IS NOT NULL")).scalar():
        row = session.execute(text(
            "SELECT ST_XMin(e), ST_YMin(e), ST_XMax(e), ST_YMax(e) FROM (SELECT ST_Extent("
            "ST_Transform(geom_3857, 4326)) AS e FROM mvt_communes WHERE commune = :c) x"), {"c": commune}).first()
    if not row or row[0] is None:
        row = session.execute(text(
            "SELECT ST_XMin(e), ST_YMin(e), ST_XMax(e), ST_YMax(e) FROM "
            "(SELECT ST_Extent(geom) AS e FROM parcels WHERE commune = :c) x"), {"c": commune}).first()
    if not row or row[0] is None:
        return None
    x1, y1, x2, y2 = row
    return {"type": "Polygon",
            "coordinates": [[[x1, y1], [x2, y1], [x2, y2], [x1, y2], [x1, y1]]]}


def _peb_zone(txt: str | None, libelle: str | None) -> str | None:
    """Zone PEB depuis `txt` (« A »…« D » observés). Jamais devinée : None si illisible."""
    z = (txt or "").strip().upper()
    return z.lower() if z in {"A", "B", "C", "D"} else None


def ingest_gpu_infos(session: Session, run_id: int | None = None,
                     source_id_dpu: int | None = None, source_id_peb: int | None = None,
                     log=print, client: httpx.Client | None = None,
                     only_insee: str | None = None) -> dict:
    """Ingère DPU (par commune, filtré partition) et PEB (île, dédoublonné) via info-surf.

    Rend {"dpu": n, "peb": n, "dpu_non_publie": [noms], "peb_zones": {...},
    "peb_illisibles": n}. Purge kinds 'dpu' et 'peb' avant (idempotent).

    PLU-VEILLE-FIX-1 — `only_insee` cible UNE commune (geste unique PLU) : on ne purge QUE son DPU
    (le PEB est une emprise aéroport île-entière, laissé intact) et on ne traite QUE son info-surf."""
    communes_cibles = ([(insee, nom) for insee, nom in REUNION_COMMUNES if insee == only_insee]
                       if only_insee else list(REUNION_COMMUNES))
    if only_insee:
        nom_cible = communes_cibles[0][1] if communes_cibles else None
        session.execute(text("DELETE FROM spatial_layers WHERE kind IN ('dpu', 'zad', 'ens_preemption') "
                             "AND commune = :c AND " + _PAS_DELIBERATION), {"c": nom_cible})
    else:
        # COUVERTURE-24 lot 3 — on ne purge QUE le PEB venu du GPU : celui de Pierrefonds (FMEP) a son
        # propre chargeur (ingest_peb_pierrefonds) — l'effacer ici faisait perdre Saint-Pierre.
        session.execute(text("DELETE FROM spatial_layers WHERE kind IN ('dpu', 'zad', 'ens_preemption') AND "
                             + _PAS_DELIBERATION))
        session.execute(text("DELETE FROM spatial_layers WHERE kind = 'peb' "
                             "AND COALESCE(attrs->>'aerodrome', '') <> 'FMEP'"))
    n_dpu = 0
    dpu_communes: set[str] = set()
    peb_vus: set[str] = set()
    peb_zones: dict[str, int] = {}
    n_peb = 0
    peb_illisibles = 0
    infos_autres: dict[str, int] = {}
    typeinf_vus: dict[str, int] = {}
    own = client is None
    source_id_zad_ens = session.execute(text("SELECT id FROM data_sources WHERE name = :n"),
                                        {"n": SOURCE_ZAD_ENS}).scalar() or source_id_dpu
    c = client or httpx.Client(timeout=max(get_settings().http_timeout_s, 90.0),
                               headers={"User-Agent": constants.USER_AGENT},
                               follow_redirects=True)
    try:
        for insee, nom in communes_cibles:
            geom = _bbox_geom(session, nom)
            if geom is None:
                continue
            r = c.get(f"{BASE}/info-surf", params={"geom": json.dumps(geom)})
            if r.status_code >= 500:
                log(f"  ⚠ {nom} info-surf : HTTP {r.status_code}, sauté")
                continue
            r.raise_for_status()
            feats = r.json().get("features") or []
            if len(feats) >= CAP_API:
                log(f"  ⚠ {nom} info-surf : {len(feats)} features = plafond API — possible troncature")
            for f in feats:
                p = f.get("properties") or {}
                g = f.get("geometry")
                if not g:
                    continue
                ti = (p.get("typeinf") or "").strip()
                lib = (p.get("libelle") or "").strip()
                typeinf_vus[ti] = typeinf_vus.get(ti, 0) + 1
                if ti == TYPEINF_DPU:
                    # attribution stricte par partition : le DPU d'une commune vient de SON PLU
                    if (p.get("partition") or "") != f"DU_{insee}":
                        continue
                    sub = "dpu_renforce" if "renforc" in lib.lower() else "dpu"
                    _insert_layer(session, "dpu", sub, lib or "Droit de préemption urbain",
                                  g, source_id_dpu, nom, run_id,
                                  attrs={"libelle": lib, "txt": p.get("txt"),
                                         "idurba": p.get("idurba"),
                                         "partition": p.get("partition"),
                                         "typeinf": ti})
                    n_dpu += 1
                    dpu_communes.add(nom)
                elif ti in (TYPEINF_ENS, TYPEINF_ZAD):
                    if (p.get("partition") or "") != f"DU_{insee}":
                        continue
                    kind_i = "ens_preemption" if ti == TYPEINF_ENS else "zad"
                    _insert_layer(session, kind_i, kind_i,
                                  lib or ("Zone de préemption ENS" if ti == TYPEINF_ENS
                                          else "Zone d'aménagement différé"),
                                  g, source_id_zad_ens, nom, run_id,
                                  attrs={"libelle": lib, "txt": p.get("txt"), "idurba": p.get("idurba"),
                                         "partition": p.get("partition"), "typeinf": ti,
                                         "datvalid": p.get("datvalid"), "urlfic": p.get("urlfic"),
                                         "nomfic": p.get("nomfic")})
                    infos_autres[kind_i] = infos_autres.get(kind_i, 0) + 1
                elif ti == TYPEINF_PEB:
                    if only_insee:
                        # COUVERTURE-24 lot 3 — passage d'UNE commune : le PEB (emprise île) n'a pas été
                        # purgé, on ne le réinsère donc pas (cause du doublon Roland-Garros du 11/11/2026).
                        continue
                    zone = _peb_zone(p.get("txt"), lib)
                    if zone is None:
                        peb_illisibles += 1
                        log(f"  ⚠ PEB sans zone lisible (txt={p.get('txt')!r}) — écarté, jamais deviné")
                        continue
                    # dédoublonnage île (les bboxes voisines revoient les mêmes zones)
                    empreinte = hashlib.md5(
                        (str(p.get("idurba")) + "|" + zone + "|"
                         + json.dumps(g, sort_keys=True)).encode(), usedforsecurity=False).hexdigest()
                    if empreinte in peb_vus:
                        continue
                    peb_vus.add(empreinte)
                    _insert_layer(session, "peb", zone, lib or "Plan d'exposition au bruit",
                                  g, source_id_peb, None, run_id,
                                  attrs={"libelle": lib, "zone": zone.upper(),
                                         "idurba": p.get("idurba"),
                                         "partition": p.get("partition"),
                                         "typeinf": ti})
                    n_peb += 1
                    peb_zones[zone.upper()] = peb_zones.get(zone.upper(), 0) + 1
    finally:
        if own:
            c.close()
    # SOURCES-FIX-4 (G5) : la ligne propre ZAD/ENS (F-02) est datée à chaque passage info-surf
    session.execute(text("UPDATE data_sources SET last_sync_at = now() WHERE name = :n"), {"n": SOURCE_ZAD_ENS})
    session.flush()
    non_publie = sorted(set(_NOM_PAR_INSEE.values()) - dpu_communes)
    return {"dpu": n_dpu, "peb": n_peb, "dpu_communes": sorted(dpu_communes),
            "dpu_non_publie": non_publie, "peb_zones": peb_zones,
            "peb_illisibles": peb_illisibles, "zad_ens": infos_autres, "typeinf_vus": typeinf_vus}


# ───────────── SOURCES-2 lot 2 — PEB de Pierrefonds (DGAC/STAC, Géoplateforme) ─────────────

_WMSV = "https://data.geopf.fr/wms-v/ows"
#: fenêtre de rendu autour de Pierrefonds (FMEP) et axe de piste échantillonné : le WMS-v
#: `dgac_peb_plan_wmsv` (GeoServer) rend par GetFeatureInfo la GÉOMÉTRIE COMPLÈTE et les
#: attributs STAC de chaque zone sous le pixel — service OGC officiel, aucun scraping.
_FMEP_BBOX = (-21.40, 55.35, -21.24, 55.55)   # (lat_min, lon_min, lat_max, lon_max)
_FMEP_AXE = ((55.400, -21.300), (55.445, -21.337))   # axe NW→SE de la piste (lon, lat)
_FMEP_W, _FMEP_H = 600, 480


def ingest_peb_pierrefonds(session: Session, run_id: int | None = None,
                           source_id_peb: int | None = None, log=print,
                           client: httpx.Client | None = None) -> dict:
    """SOURCES-2 lot 2 — le PEB de l'aérodrome de Saint-Pierre Pierrefonds (FMEP), ABSENT du
    GPU (0 typeinf 27, re-vérifié 13/09/2026) et absent du WFS Géoplateforme (la couche
    `dgac_peb_arrete_wfs` n'a que le POINT aérodrome + le lien de l'arrêté).

    Le VECTEUR existe pourtant chez le producteur : la couche `dgac_peb_plan_wmsv`
    (Géoplateforme WMS-v, données STAC/DGAC) rend les zones A/B/C/D — GetFeatureInfo en
    JSON renvoie géométrie complète + attributs (zone, Lden int/ext, date_arret 2017-03-29,
    date_maj STAC, ref_doc = l'arrêté PDF officiel). On échantillonne l'axe de piste,
    dédoublonne par id de feature, et on exige les 4 zones — sinon échec franc.
    Le géoréférencement du plan PDF (repli du mandat) est INUTILE. Précision : coordonnées
    servies à 4 décimales (~11 m), dans la tolérance du plan officiel au 1/25 000.

    Purge les seules entités kind='peb' attrs.aerodrome='FMEP' (Roland-Garros intact)."""
    own = client is None
    c = client or httpx.Client(timeout=max(get_settings().http_timeout_s, 60.0),
                               headers={"User-Agent": constants.USER_AGENT},
                               follow_redirects=True)
    lat1, lon1, lat2, lon2 = _FMEP_BBOX
    (ax1, ay1), (ax2, ay2) = _FMEP_AXE
    vues: dict[str, dict] = {}
    try:
        for t in range(21):
            lon = ax1 + (ax2 - ax1) * t / 20
            lat = ay1 + (ay2 - ay1) * t / 20
            i = int((lon - lon1) / (lon2 - lon1) * _FMEP_W)
            j = int((lat2 - lat) / (lat2 - lat1) * _FMEP_H)
            r = c.get(_WMSV, params={
                "SERVICE": "WMS", "VERSION": "1.3.0", "REQUEST": "GetFeatureInfo",
                "LAYERS": "dgac_peb_plan_wmsv", "QUERY_LAYERS": "dgac_peb_plan_wmsv",
                "STYLES": "", "CRS": "EPSG:4326",
                "BBOX": f"{lat1},{lon1},{lat2},{lon2}",
                "WIDTH": _FMEP_W, "HEIGHT": _FMEP_H, "I": i, "J": j,
                "INFO_FORMAT": "application/json", "FEATURE_COUNT": 20})
            r.raise_for_status()
            for f in r.json().get("features") or []:
                if (f.get("properties") or {}).get("code_oaci") == "FMEP" and f.get("id"):
                    vues[f["id"]] = f
    finally:
        if own:
            c.close()
    zones = sorted((f["properties"]["zone"] or "").upper() for f in vues.values())
    if zones != ["A", "B", "C", "D"]:
        raise RuntimeError(
            f"PEB Pierrefonds : zones {zones} au lieu de A/B/C/D — le producteur a changé, "
            "on n'écrit RIEN (échec franc, jamais un zonage partiel silencieux)")
    session.execute(text(
        "DELETE FROM spatial_layers WHERE kind = 'peb' AND attrs->>'aerodrome' = 'FMEP'"))
    for f in vues.values():
        p = f["properties"]
        z = p["zone"].upper()
        _insert_layer(
            session, "peb", z.lower(),
            f"PEB Pierrefonds — zone {z}", f["geometry"], source_id_peb,
            "Saint-Pierre", run_id,
            attrs={"zone": z, "aerodrome": "FMEP",
                   "nom_aerodrome": p.get("nom"),
                   "lden_exterieur": p.get("indldenext"), "lden_interieur": p.get("indldenint"),
                   "date_arrete": (p.get("date_arret") or "").rstrip("Z"),
                   "date_maj_stac": (p.get("date_maj") or "").rstrip("Z"),
                   "arrete_pdf": p.get("ref_doc"), "producteur": p.get("producteur"),
                   "source": "DGAC/STAC — Géoplateforme dgac_peb_plan_wmsv (GetFeatureInfo)"})
    session.flush()
    return {"zones": zones, "arrete": "2017-03-29"}
