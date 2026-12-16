"""DONNEES-1216 (3) — aménagements cyclables (Geovelo, data.gouv.fr) → spatial_layers kind='piste_cyclable'.

Jeu : « Aménagements cyclables Île de la Réunion » — https://www.data.gouv.fr/datasets/amenagements-cyclables-ile-de-la-reunion
Éditeur : Geovelo, d'après OpenStreetMap, au schéma national des aménagements cyclables (BNAC).
Licence : ODbL — attribution « © les contributeurs OpenStreetMap, Geovelo (ODbL) ». Fichier Parquet
mensuel (la ressource la plus récente est prise). Lecture via duckdb (déjà dépendance du projet).

GARDE-FOU 974 : un tronçon n'entre que si (1) son code commune (droite ou gauche) est l'un des 24
INSEE 974xx ET (2) sa géométrie tombe dans l'emprise de l'île (garde_974). Rejets comptés et rendus.
Idempotent : DELETE kind='piste_cyclable' puis réinsertion.
"""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

import httpx
from shapely import wkb
from sqlalchemy import text

from .garde_974 import REUNION_LAT_MAX, REUNION_LAT_MIN, REUNION_LON_MAX, REUNION_LON_MIN
from .run_all import REUNION_COMMUNES

DATASET_API = "https://www.data.gouv.fr/api/1/datasets/amenagements-cyclables-ile-de-la-reunion/"
SOURCE_NOM = "Aménagements cyclables Île de la Réunion (Geovelo / OSM)"
KIND = "piste_cyclable"
LICENCE = "ODbL — © les contributeurs OpenStreetMap, Geovelo"

INSEE_NOM = {code: nom for code, nom in REUNION_COMMUNES}

# libellé lisible du type d'aménagement (valeurs du schéma national BNAC)
LIBELLES = {
    "PISTE CYCLABLE": "Piste cyclable",
    "BANDE CYCLABLE": "Bande cyclable",
    "VOIE VERTE": "Voie verte",
    "DOUBLE SENS CYCLABLE PISTE": "Double sens cyclable (piste)",
    "DOUBLE SENS CYCLABLE BANDE": "Double sens cyclable (bande)",
    "DOUBLE SENS CYCLABLE NON MATERIALISE": "Double sens cyclable",
    "VELO RUE": "Vélorue",
    "COULOIR BUS+VELO": "Couloir bus + vélo",
    "RAMPE": "Rampe",
    "GOULOTTE": "Goulotte",
    "AMENAGEMENT MIXTE PIETON VELO HORS VOIE VERTE": "Aménagement mixte piéton-vélo",
    "CHAUSSEE A VOIE CENTRALE BANALISEE": "Chaussée à voie centrale banalisée",
    "ACCOTEMENT REVETU HORS CVCB": "Accotement revêtu",
    "AUTRE": "Autre aménagement",
}


def type_amenagement(ame_d: str | None, ame_g: str | None) -> str | None:
    """Type retenu pour le tronçon : celui du côté droit, sinon du côté gauche ; « AUCUN » ignoré."""
    for v in (ame_d, ame_g):
        v = (v or "").strip().upper()
        if v and v != "AUCUN":
            return v
    return None


def dans_emprise(geom) -> bool:
    minx, miny, maxx, maxy = geom.bounds
    return (REUNION_LON_MIN <= minx and maxx <= REUNION_LON_MAX
            and REUNION_LAT_MIN <= miny and maxy <= REUNION_LAT_MAX)


def ressource_recente(client: httpx.Client) -> tuple[str, str]:
    d = client.get(DATASET_API).raise_for_status().json()
    rs = [r for r in d.get("resources") or [] if (r.get("format") or "").lower() == "parquet"]
    if not rs:
        raise RuntimeError("aucune ressource Parquet dans le jeu Geovelo")
    r = max(rs, key=lambda r: r.get("last_modified") or r.get("created_at") or "")
    return r["url"], r["title"]


def _source_id(session) -> int | None:
    return session.execute(text("SELECT id FROM data_sources WHERE name = :n"), {"n": SOURCE_NOM}).scalar()


def ingerer(session, fichier: str | None = None, log=print) -> dict:
    import duckdb

    titre = Path(fichier).name if fichier else None
    with tempfile.TemporaryDirectory() as tmp:
        if fichier is None:
            with httpx.Client(timeout=120, follow_redirects=True) as c:
                url, titre = ressource_recente(c)
                fichier = str(Path(tmp) / "geovelo.parquet")
                Path(fichier).write_bytes(c.get(url).raise_for_status().content)
            log(f"  pistes cyclables : {titre} téléchargé")
        con = duckdb.connect()
        rows = con.execute(
            "SELECT id_local, id_osm, code_com_d, code_com_g, ame_d, ame_g, regime_d, sens_d, "
            "statut_d, revet_d, local_d, CAST(date_maj AS VARCHAR), source, geometry "
            "FROM read_parquet(?)", [fichier]).fetchall()
    sid = _source_id(session)
    session.execute(text("DELETE FROM spatial_layers WHERE kind = :k"), {"k": KIND})
    st = {"lus": len(rows), "inseres": 0, "rejet_commune": 0, "rejet_emprise": 0, "sans_amenagement": 0,
          "fichier": titre}
    for (id_local, id_osm, com_d, com_g, ame_d, ame_g, regime, sens, statut, revet, local_d, date_maj,
         source, g) in rows:
        com = next((c for c in (com_d, com_g) if c in INSEE_NOM), None)
        if com is None:
            st["rejet_commune"] += 1
            continue
        geom = wkb.loads(bytes(g))
        if geom.is_empty or not dans_emprise(geom):
            st["rejet_emprise"] += 1
            continue
        typ = type_amenagement(ame_d, ame_g)
        if typ is None:
            st["sans_amenagement"] += 1
            continue
        # subtype = libellé LISIBLE (légende et popup sans clé brute du schéma BNAC) ; code BNAC gardé.
        attrs = {"type": LIBELLES.get(typ, typ.capitalize()), "code_bnac": typ, "regime": regime, "sens": sens,
                 "statut": statut, "revetement": revet, "position": local_d, "id_osm": id_osm,
                 "maj": (date_maj or "")[:10] or None, "licence": LICENCE,
                 "source": f"Geovelo d'après OpenStreetMap — {titre}"}
        session.execute(text("""
            INSERT INTO spatial_layers (kind, subtype, name, geom, attrs, data_source_id, commune)
            VALUES (:k, :s, :n, ST_Force2D(ST_MakeValid(ST_SetSRID(ST_GeomFromGeoJSON(:g), 4326))),
                    CAST(:a AS jsonb), :sid, :c)"""),
            {"k": KIND, "s": attrs["type"], "n": attrs["type"], "g": json.dumps(geom.__geo_interface__),
             "a": json.dumps({k: v for k, v in attrs.items() if v is not None}), "sid": sid,
             "c": INSEE_NOM[com]})
        st["inseres"] += 1
    # géométrie projetée (colonne maintenue par trigger sur les autres kinds ? on la pose explicitement)
    session.execute(text("""
        UPDATE spatial_layers SET geom_2975 = ST_Transform(geom, 2975)
        WHERE kind = :k AND geom_2975 IS NULL"""), {"k": KIND})
    if sid:
        session.execute(text("""
            UPDATE data_sources SET last_sync_at = now(), source_millesime = :m WHERE id = :i"""),
            {"m": f"Geovelo/OSM — {titre}", "i": sid})
    return st
