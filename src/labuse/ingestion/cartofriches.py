"""Ingestion Cartofriches (Vague C1) → spatial_layers kind='friche'  [data pure].

Friches (terrains à reconvertir) de l'inventaire national Cerema, rattachées aux parcelles de
façon EXACTE via `unite_fonciere_refcad` (liste d'IDU), fallback polygone `ST_Intersects`.
Stockage : spatial_layers (géométrie /geofriches + attrs jsonb résumé & détail curé) — validé Vic.

La donnée d'abord, le scoring ensuite : signal promoteur (mutabilité) branché PLUS TARD
(# TODO étage 1/2). Ce module N'ALIMENTE PAS le score.
"""
from __future__ import annotations

import json
import csv
from datetime import datetime

from sqlalchemy import text
from sqlalchemy.orm import Session

from ..connectors.cartofriches import DETAIL_FIELDS, CartofrichesConnector
from .layers_ingest import _insert_layer

SOURCE_NAME = "Cartofriches (Cerema)"

# Champs de résumé (properties /geofriches) conservés tels quels dans attrs.
SUMMARY_FIELDS = (
    "site_nom", "site_type", "site_adresse", "site_statut", "comm_insee",
    "proprio_personne", "unite_fonciere_surface", "source_nom", "nature", "urba_zone_type",
)


def _refcad(props: dict) -> list[str]:
    """`unite_fonciere_refcad` normalisé en liste d'IDU (l'API le sert en liste ; parfois chaîne)."""
    v = props.get("unite_fonciere_refcad")
    if isinstance(v, list):
        return [str(x) for x in v if x]
    if isinstance(v, str) and v:
        try:
            decoded = json.loads(v.replace("'", '"'))
            if isinstance(decoded, list):
                return [str(x) for x in decoded if x]
            return [str(decoded)] if decoded else []
        except (ValueError, TypeError):
            if v in ("NA", "NULL"):
                return []
            return [x.strip().strip('"') for x in next(csv.reader([v.strip("{}")] )) if x.strip()]
    return []


def parse_friche(feature: dict, detail: dict | None = None) -> dict | None:
    """Feature GeoJSON /geofriches (+ détail optionnel) → dict couche. None si pas de géométrie."""
    geom = feature.get("geometry")
    if not isinstance(geom, dict) or not geom.get("coordinates"):
        return None
    props = feature.get("properties") or {}
    refcad = _refcad(props)
    attrs = {k: props.get(k) for k in SUMMARY_FIELDS}
    attrs["site_id"] = feature.get("id")
    attrs["refcad"] = refcad
    if detail:
        attrs["detail"] = {k: detail.get(k) for k in DETAIL_FIELDS}
    if feature.get("export_record") is not None:
        attrs["detail"] = {**attrs.get("detail", {}), **feature.get("export_detail", {})}
        attrs["export_record"] = feature["export_record"]
        attrs["api_feature"] = feature.get("api_feature")
        attrs["provenance"] = feature["provenance"]
    return {
        "kind": "friche",
        "subtype": props.get("site_statut"),        # « friche avec projet » / « sans projet »
        "name": props.get("site_nom"),
        "geometry": geom,
        "attrs": attrs,
    }


def _source_id(session: Session) -> int | None:
    return session.execute(
        text("SELECT id FROM data_sources WHERE name = :n"), {"n": SOURCE_NAME}).scalar()


def ingest_commune(session: Session, insee: str, commune: str, run_id: int | None = None,
                   connector: CartofrichesConnector | None = None, with_detail: bool = True) -> int:
    """Ingère les friches d'une commune dans spatial_layers (kind='friche'). Retourne le compte.

    Idempotent : purge les friches de la commune AVANT réinsertion (rejouable sans doublon).
    ⚠ ÉCRIT + APPELS RÉSEAU. `with_detail` : enrichit chaque friche des 78 champs (1 appel/friche).
    """
    connector = connector or CartofrichesConnector()
    sid = _source_id(session)
    previous = {r["attrs"]["site_id"]: dict(r) for r in session.execute(text(
        "SELECT attrs, ST_AsGeoJSON(geom)::json AS geometry FROM spatial_layers "
        "WHERE commune=:c AND kind='friche'"), {"c": commune}).mappings()}
    pending = []
    for feat in connector.geofriches(insee):
        detail = connector.detail(feat.get("id")) if with_detail else None
        p = parse_friche(feat, detail)
        if not p:
            raise RuntimeError(f"Friche sans géométrie : {feat.get('id')}")
        old = previous.get(p["attrs"]["site_id"])
        if old:
            # Conserver les compléments absents du nouvel export et l'original brut.
            old_attrs = dict(old["attrs"])
            history = list(old_attrs.pop("previous_imports", []))
            snapshot = {"attrs": old_attrs, "geometry": old["geometry"]}
            if snapshot not in history:
                history.append(snapshot)
            attrs = {**old_attrs, **{k: v for k, v in p["attrs"].items() if v is not None}}
            attrs["detail"] = {**old_attrs.get("detail", {}),
                               **{k: v for k, v in p["attrs"].get("detail", {}).items() if v is not None}}
            attrs["previous_imports"] = history
            p["attrs"] = attrs
            if (p["geometry"]["type"] == "Point"
                    and old["geometry"]["type"] in ("Polygon", "MultiPolygon")):
                p["geometry"] = old["geometry"]
                attrs.setdefault("provenance", {})["geometry_source"] = "Surface conservée de l'import précédent"
        pending.append(p)
    # Refuser une disparition silencieuse : une suppression officielle doit être examinée.
    missing = set(previous) - {p["attrs"]["site_id"] for p in pending}
    if missing:
        raise RuntimeError(f"Sites absents du nouvel inventaire, import suspendu : {sorted(missing)}")
    session.execute(text("DELETE FROM spatial_layers WHERE commune = :c AND kind = 'friche'"),
                    {"c": commune})
    for p in pending:
        _insert_layer(session, "friche", p["subtype"], p["name"], p["geometry"],
                      sid, commune, run_id, p["attrs"])
    metadata = getattr(connector, "export_metadata", None)
    if metadata:
        edition = datetime.fromisoformat(metadata["published_at"])
        session.execute(text("UPDATE data_sources SET source_millesime=:m, "
                             "source_horizon_at=:d, documentation_url=:u WHERE name=:n"),
                        {"m": f"Export du {edition:%d/%m/%Y} ; compléments API non datés",
                         "d": edition, "u": "https://www.data.gouv.fr/datasets/sites-references-dans-cartofriches",
                         "n": SOURCE_NAME})
    _touch_source(session)
    session.flush()
    return len(pending)


def parcelles_croisees(session: Session, commune: str) -> dict:
    """Parcelles rattachées aux friches d'une commune : EXACT (idu ∈ refcad) + fallback polygone."""
    exact = session.execute(text(
        "SELECT count(DISTINCT p.id) FROM parcels p "
        "WHERE p.commune = :c AND EXISTS ("
        "  SELECT 1 FROM spatial_layers l, jsonb_array_elements_text(l.attrs->'refcad') AS ref(idu) "
        "  WHERE l.kind='friche' AND l.commune = :c AND ref.idu = p.idu)"),
        {"c": commune}).scalar()
    poly = session.execute(text(
        "SELECT count(DISTINCT p.id) FROM parcels p "
        "WHERE p.commune = :c AND EXISTS ("
        "  SELECT 1 FROM spatial_layers l WHERE l.kind='friche' AND l.commune = :c "
        "  AND ST_Intersects(p.geom_2975, l.geom_2975))"),
        {"c": commune}).scalar()
    return {"exact_refcad": int(exact or 0), "polygone": int(poly or 0)}


def sample_report(session: Session, commune: str, n_examples: int = 5) -> dict:
    n_friches = int(session.execute(text(
        "SELECT count(*) FROM spatial_layers WHERE kind='friche' AND commune=:c"),
        {"c": commune}).scalar() or 0)
    ex = [dict(r) for r in session.execute(text(
        "SELECT name, subtype, attrs->>'site_id' AS site_id, "
        "       attrs->>'unite_fonciere_surface' AS surface, "
        "       jsonb_array_length(COALESCE(attrs->'refcad','[]'::jsonb)) AS n_parcelles "
        "FROM spatial_layers WHERE kind='friche' AND commune=:c AND name IS NOT NULL "
        "ORDER BY (attrs->>'unite_fonciere_surface')::float DESC NULLS LAST LIMIT :n"),
        {"c": commune, "n": n_examples}).mappings().all()]
    return {"commune": commune, "friches": n_friches,
            "parcelles_croisees": parcelles_croisees(session, commune), "exemples": ex}


def _touch_source(session: Session) -> None:
    session.execute(
        text("UPDATE data_sources SET last_sync_at = now() WHERE name = :n"), {"n": SOURCE_NAME})
