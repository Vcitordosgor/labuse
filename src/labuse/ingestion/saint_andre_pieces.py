"""Pièces graphiques du PLU de Saint-André numérisées par LABUSE → `spatial_layers` (SOURCES-FIX-4 F-06,
décision Vic 07/12/2026 : a + b + c).

Deux kinds, écrits en prod le 26/11/2026 par un script resté hors dépôt (aucun écrivain, non reproductible,
provenance GPU fausse) :
  - `plu_lineaire_commercial` (15 LINESTRING) — « Règlement graphique du centre-ville, annexe 6 » ;
  - `plu_repere_er` (88 POINT, sous-types indicatif_2019 / indicatif_2023) — position du numéro imprimé
    sur les planches 4a–4d (la délimitation figure sur le plan communal).
La source est la COMMUNE (pièces publiées sur saint-andre.re), pas le Géoportail de l'urbanisme : les
lignes sont rattachées à la ligne catalogue `SOURCE_NAME`.

Le chargeur relit le fichier FIGÉ `donnees/saint_andre_pieces_plu.jsonl.gz` (export READ ONLY des 103
lignes prod du 07/12/2026, géométries 4326 à 1e-9°, `attrs` intégraux) : purge des deux kinds, insertion,
même résultat à chaque passage. Une nouvelle numérisation = un nouveau fichier figé commité."""
from __future__ import annotations

import gzip
import json
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.orm import Session

SOURCE_NAME = "Ville de Saint-André — pièces graphiques du PLU (numérisation LABUSE)"
KINDS = ("plu_lineaire_commercial", "plu_repere_er")
FICHIER = Path(__file__).parent / "donnees" / "saint_andre_pieces_plu.jsonl.gz"


def lignes() -> list[dict]:
    with gzip.open(FICHIER, "rt", encoding="utf-8") as f:
        out = [json.loads(l) for l in f if l.strip()]
    for d in out:
        if d["kind"] not in KINDS or d.get("commune") != "Saint-André":
            raise ValueError(f"ligne hors périmètre dans le fichier figé : {d['kind']} / {d.get('commune')}")
    return out


def ingest_saint_andre_pieces(session: Session, run_id: int | None = None, log=print) -> dict:
    sid = session.execute(text("SELECT id FROM data_sources WHERE name = :n"), {"n": SOURCE_NAME}).scalar()
    if sid is None:
        raise RuntimeError(f"ligne catalogue absente : « {SOURCE_NAME} » (lancer le seed d'abord)")
    data = lignes()
    session.execute(text("DELETE FROM spatial_layers WHERE kind = ANY(:k)"), {"k": list(KINDS)})
    out: dict[str, int] = {}
    for d in data:
        session.execute(text(
            """INSERT INTO spatial_layers (kind, subtype, name, commune, geom, attrs, data_source_id,
                                         ingestion_run_id)
               VALUES (:k, :st, :n, :c, ST_SetSRID(ST_GeomFromGeoJSON(:g), 4326), CAST(:a AS jsonb),
                       :sid, :run)"""),
            {"k": d["kind"], "st": d["subtype"], "n": d["name"], "c": d["commune"],
             "g": json.dumps(d["geom"]), "a": json.dumps(d["attrs"], ensure_ascii=False),
             "sid": sid, "run": run_id})
        out[d["kind"]] = out.get(d["kind"], 0) + 1
    session.execute(text("UPDATE data_sources SET last_sync_at = now() WHERE id = :i"), {"i": sid})
    session.flush()
    for k, n in out.items():
        log(f"  {k} : {n}")
    return out
