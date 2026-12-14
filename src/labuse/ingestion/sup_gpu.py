"""LOT 4 (data-gap) — Servitudes d'Utilité Publique (assiettes GPU, API Carto IGN).

Source : API Carto GPU (https://apicarto.ign.fr/api/gpu), endpoints `assiette-sup-s`
(surfaciques), `assiette-sup-l` (linéaires), `assiette-sup-p` (ponctuelles) — VÉRIFIÉ live
10/07/2026 sur le 974 (Le Port : pm1/pm2/ac2/ac3/el10). Requête par BBOX de commune
(GeoJSON `geom`), une commune = une unité committée, purge kind='sup' par commune avant
réinsertion (idempotent, même pattern que Géorisques).

Stockage : spatial_layers kind='sup', subtype = code SUP GPU (`suptype` : i4, t5, ac1, pm1…),
attrs = {idass, nomass, typeass, partition, nomsuplitt, urlreg, geo ('s'|'l'|'p')}.

⚠ ANTI-DOUBLE-COMPTE (scoring, couche cascade `sup`) : les catégories DÉJÀ scorées ailleurs
sont neutralisées (INFO ×0) — pm* (PPR → couche `risques`), ac1/ac2 (monuments/sites → `abf`),
el10 (parc national → `parc_national`). Le malus ne porte que sur les catégories NOUVELLES :
aéronautiques t4/t5/t7, lignes électriques i4, canalisations i1/i3, autres → faible.

⚠ Plafond API Carto = 1000 features/réponse : compté et LOGGÉ si atteint (bbox de commune —
jamais observé au 974, données SUP éparses ; consigné par honnêteté).
"""
from __future__ import annotations

import json

import httpx
from sqlalchemy import text
from sqlalchemy.orm import Session

from .. import constants
from ..config import get_settings
from .layers_ingest import _insert_layer

BASE = "https://apicarto.ign.fr/api/gpu"
SOURCE_NAME = "SUP — assiettes GPU (API Carto)"
ENDPOINTS = {"s": "assiette-sup-s", "l": "assiette-sup-l", "p": "assiette-sup-p"}
CAP_API = 1000

# ── SOURCES-1 lot 1 — inventaire catégoriel des documents SUP publiés pour le 974 ──
# L'API du service de téléchargement du GPU (le même service que le flux Atom
# `atom/download-feed`, non filtrable par territoire — décision : on interroge son API JSON)
# rend les documents SUP du département : catégorie, gestionnaire, millésime AAAAMMJJ, statut.
# Vérifié live 06/09/2026 : 9 catégories EN VIGUEUR (AC1, AC2, AC4, PM1, PM2, PM3, PT1, PT2,
# T5), dont 3 RESTREINTES au téléchargement (T5, PT1, PT2 — HTTP 403 volontaire du
# gestionnaire). Les autres catégories du standard (AS1 captages, A4/A5, EL3/EL7, I3, T1, T7,
# AC3) ne sont PAS publiées pour le 974 — listées « non publiées », surveillées par la sonde.
URL_INVENTAIRE_974 = ("https://www.geoportail-urbanisme.gouv.fr/api/document"
                      "?documentType%5B%5D=SUP&grid=974")
#: catégories suivies par le mandat SOURCES-1 (inventaire catégorie par catégorie)
CATEGORIES_SUIVIES = ("AC1", "AC2", "AC3", "AC4", "AS1", "A4", "A5", "EL3", "EL7",
                      "I3", "I4", "PM1", "PM2", "PM3", "PT1", "PT2", "T1", "T5", "T7")


def inventaire_974(client: httpx.Client | None = None) -> dict:
    """Inventaire RÉEL des documents SUP 974 (sonde catégorielle). Rend, par catégorie
    suivie : {"etat": "publiee"|"non_publiee", "millesime": AAAAMMJJ|None,
    "gestionnaires": [idGest…]}. Appelle vraiment l'API — lève en cas d'échec réseau
    (l'appelant note « injoignable », jamais un inventaire deviné)."""
    own = client is None
    c = client or httpx.Client(timeout=max(get_settings().http_timeout_s, 60.0),
                               headers={"User-Agent": constants.USER_AGENT},
                               follow_redirects=True)
    try:
        r = c.get(URL_INVENTAIRE_974)
        r.raise_for_status()
        docs = r.json()
    finally:
        if own:
            c.close()
    publiees: dict[str, dict] = {}
    for d in docs if isinstance(docs, list) else []:
        if d.get("effectiveStatus") != "EN_VIGUEUR" or d.get("status") != "document.production":
            continue
        cat = ((d.get("supCategory") or {}).get("name") or "").upper()
        if not cat:
            continue
        nom = d.get("originalName") or ""
        millesime = nom[-8:] if nom[-8:].isdigit() else None
        gest = (d.get("name") or "").split("_")[0]
        e = publiees.setdefault(cat, {"millesime": None, "gestionnaires": []})
        if gest and gest not in e["gestionnaires"]:
            e["gestionnaires"].append(gest)
        if millesime and (e["millesime"] is None or millesime > e["millesime"]):
            e["millesime"] = millesime
    out: dict[str, dict] = {}
    for cat in sorted(set(CATEGORIES_SUIVIES) | set(publiees)):
        if cat in publiees:
            out[cat] = {"etat": "publiee", **publiees[cat]}
        else:
            out[cat] = {"etat": "non_publiee", "millesime": None, "gestionnaires": []}
    return out


def _bbox_geom(session: Session, commune: str) -> dict | None:
    row = session.execute(text(
        "SELECT ST_XMin(e), ST_YMin(e), ST_XMax(e), ST_YMax(e) FROM "
        "(SELECT ST_Extent(geom) AS e FROM parcels WHERE commune = :c) x"), {"c": commune}).first()
    if not row or row[0] is None:
        return None
    x1, y1, x2, y2 = row
    return {"type": "Polygon",
            "coordinates": [[[x1, y1], [x2, y1], [x2, y2], [x1, y2], [x1, y1]]]}


#: SOURCES-2 lot 4 — les générateurs de SUP (mêmes 3 géométries que les assiettes).
GENERATEUR_ENDPOINTS = {"surf": "generateur-sup-s", "lin": "generateur-sup-l",
                        "pct": "generateur-sup-p"}


def _generateurs_par_idgen(client: httpx.Client, geom: dict, commune: str, log) -> dict[str, dict]:
    """SOURCES-2 lot 4 — index idgen → {nom, type, nomsuplitt} des générateurs de SUP de la
    commune (API Carto `generateur-sup-*`). Le générateur dit CE QUI crée la servitude
    (monument, ravine classée, canalisation…) — l'assiette ne dit que l'emprise."""
    idx: dict[str, dict] = {}
    for ep in GENERATEUR_ENDPOINTS.values():
        try:
            r = client.get(f"{BASE}/{ep}", params={"geom": json.dumps(geom)})
            if r.status_code >= 500:
                log(f"  ⚠ {commune} {ep} : HTTP {r.status_code}, générateurs sautés")
                continue
            r.raise_for_status()
            feats = r.json().get("features") or []
        except Exception as exc:  # COCORICO-3 reprise — le générateur est ENRICHISSEMENT (nom/type),
            log(f"  ⚠ {commune} {ep} : {str(exc)[:50]} — générateurs sautés")   # jamais un bloqueur.
            continue
        for f in feats:
            p = f.get("properties") or {}
            if p.get("idgen"):
                idx[p["idgen"]] = {"nomgen": p.get("nomgen"), "typegen": p.get("typegen"),
                                   "nomsuplitt": p.get("nomsuplitt"), "idsup": p.get("idsup")}
    return idx


def _assiettes_union(client: httpx.Client, ep: str, geom: dict, commune: str, log,
                     attempts: int = 6, stable: int = 3) -> list[dict]:
    """COCORICO-3 reprise — l'apicarto GPU 974 renvoie parfois une réponse 200 TRONQUÉE (un
    SOUS-ENSEMBLE variable des assiettes, sans erreur). Une ingestion simple perd alors des
    assiettes EN SILENCE (constat : des sites classés AC2 — La Rivière des Roches, Le Voile de la
    Mariée… — disparaissaient d'une ingestion à l'autre). On interroge plusieurs fois et on UNIONNE
    par `idass` : aucune assiette présente dans une réponse quelconque n'est perdue. Arrêt anticipé
    après `stable` réponses OK consécutives sans NOUVELLE assiette. Lève si AUCUNE réponse OK."""
    seen: dict[str, dict] = {}
    got_ok = 0
    sans_neuf = 0
    last_err: str | None = None
    for _ in range(attempts):
        try:
            r = client.get(f"{BASE}/{ep}", params={"geom": json.dumps(geom)})
            if r.status_code >= 500:
                last_err = f"HTTP {r.status_code}"
                continue
            r.raise_for_status()
            feats = r.json().get("features") or []
        except Exception as exc:  # réseau / coupure apicarto → on retente
            last_err = str(exc)[:60]
            continue
        got_ok += 1
        if len(feats) >= CAP_API:
            log(f"  ⚠ {commune} {ep} : {len(feats)} features = plafond API — possible troncature")
        neuf = 0
        for f in feats:
            p = f.get("properties") or {}
            if not f.get("geometry"):
                continue
            key = p.get("idass") or ("geo:" + json.dumps(f.get("geometry"), sort_keys=True))
            if key not in seen:
                seen[key] = f
                neuf += 1
        sans_neuf = sans_neuf + 1 if neuf == 0 else 0
        if sans_neuf >= stable:        # l'ensemble s'est stabilisé → inutile de réinterroger
            break
    if got_ok == 0:
        raise RuntimeError(f"{commune} {ep} : aucune réponse exploitable de l'apicarto ({last_err})")
    return list(seen.values())


def ingest_commune(session: Session, commune: str, run_id: int | None = None,
                   source_id: int | None = None, log=print) -> dict:
    """Ingère les assiettes SUP (3 géométries) d'une commune, enrichies SOURCES-2 lot 4 de
    l'ACTE (champ `fichier` du GPU — l'arrêté/décret PDF) et du GÉNÉRATEUR (joint par idgen).
    Purge avant (idempotent). COCORICO-3 reprise : fetch des assiettes par UNION multi-essais
    (`_assiettes_union`) — l'apicarto 974 tronque parfois ses réponses, aucune perte silencieuse."""
    geom = _bbox_geom(session, commune)
    if geom is None:
        return {"sup": 0}
    n = n_gen = 0
    with httpx.Client(timeout=max(get_settings().http_timeout_s, 90.0),
                      headers={"User-Agent": constants.USER_AGENT}, follow_redirects=True) as c:
        generateurs = _generateurs_par_idgen(c, geom, commune, log)
        # Collecte COMPLÈTE d'abord (union multi-essais par géométrie) ; purge+insert APRÈS, pour ne
        # jamais laisser la commune vidée si un endpoint reste injoignable (atomicité du contenu).
        par_geo: dict[str, list[dict]] = {}
        for geo_kind, ep in ENDPOINTS.items():
            try:
                par_geo[geo_kind] = _assiettes_union(c, ep, geom, commune, log)
            except Exception as exc:   # une géométrie injoignable n'arrête pas la commune
                log(f"  ⚠ {commune} {ep} : {exc}")
                par_geo[geo_kind] = []
        # COCORICO-3 reprise — GARDE ANTI-PERTE SILENCIEUSE : l'apicarto 974 renvoie parfois une
        # réponse 200 STABLEMENT tronquée (même sous-ensemble à plusieurs essais) que l'union ne répare
        # pas. On REFUSE alors de remplacer un contenu plus complet par un plus pauvre : si le fetch
        # rapporte MOINS d'assiettes que ce qui est déjà stocké, on garde l'existant et on le DIT fort
        # (à rejouer quand l'apicarto est stable). Jamais une commune vidée/réduite en silence.
        nouveau = sum(len(v) for v in par_geo.values())
        existant = int(session.execute(text(
            "SELECT count(*) FROM spatial_layers WHERE kind = 'sup' AND commune = :c"),
            {"c": commune}).scalar() or 0)
        if existant and nouveau < existant:
            log(f"  ⚠ {commune} : apicarto a rendu {nouveau} assiettes < {existant} déjà stockées "
                f"— réponse PARTIELLE probable, commune NON mise à jour (anti-perte silencieuse). "
                f"Rejouer quand l'apicarto est stable.")
            return {"sup": existant, "partiel_ignore": nouveau, "conserve": True}
        session.execute(text(
            "DELETE FROM spatial_layers WHERE kind = 'sup' AND commune = :c"), {"c": commune})
        for geo_kind, feats in par_geo.items():
            for f in feats:
                p = f.get("properties") or {}
                if not f.get("geometry"):
                    continue
                gen = generateurs.get(p.get("idgen") or "")
                if gen:
                    n_gen += 1
                _insert_layer(session, "sup", (p.get("suptype") or "").lower() or None,
                              p.get("nomsuplitt") or p.get("nomass"),
                              f["geometry"], source_id, commune, run_id,
                              attrs={"idass": p.get("idass"), "nomass": p.get("nomass"),
                                     "typeass": p.get("typeass"), "partition": p.get("partition"),
                                     "nomsuplitt": p.get("nomsuplitt"), "urlreg": p.get("urlreg"),
                                     "geo": geo_kind,
                                     # SOURCES-2 lot 4 — l'acte et le générateur de la servitude
                                     "acte_fichier": p.get("fichier"),
                                     "idgen": p.get("idgen"),
                                     "generateur_nom": (gen or {}).get("nomgen"),
                                     "generateur_type": (gen or {}).get("typegen")})
                n += 1
    session.flush()
    return {"sup": n, "avec_generateur": n_gen}
