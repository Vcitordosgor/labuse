#!/usr/bin/env python3
"""COUVERTURE-24 — Saint-Philippe : quels bilans et verdicts de constructibilité changeraient si l'on écrivait
les ravines (« Ecoulement naturel ») et les 4 zones du PPR DEAL ? AUCUNE écriture dans `labuse`.

Méthode (même principe que l'« ombre » de CORRECTION-2) : une session dont `spatial_layers` est MASQUÉE par une
VUE TEMPORAIRE (pg_temp, propre à la session, disparaît à la déconnexion) = la table servie, moins les lignes
ravine/ppr de Saint-Philippe, plus les 644 lignes nouvelles (export binaire de la preuve scanfix). La table
temporaire est créée SANS valeurs par défaut (aucun appel de séquence de labuse) ; la session passe ensuite
en lecture seule (toute écriture accidentelle dans une table de labuse échouerait).

    PYTHONPATH=src python scripts/couverture24_mesure_sph.py --lignes <sph_nouvelles_lignes.bin> --sortie <json>
"""
from __future__ import annotations

import argparse
import json
import random
import sys
import time

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

URL = "postgresql+psycopg://openclaw@localhost:5432/labuse"
COLS = "kind,subtype,name,geom,attrs,data_source_id,commune,geom_2975"


def _ro_session() -> Session:
    e = create_engine(URL, poolclass=NullPool, connect_args={"options": "-c default_transaction_read_only=on"})
    return Session(e)


def _ombre_session(fichier: str) -> Session:
    e = create_engine(URL, poolclass=NullPool, pool_pre_ping=False)
    conn = e.connect()                             # UNE connexion pour toute l'ombre (objets pg_temp)
    raw = conn.connection.driver_connection        # psycopg
    with raw.cursor() as cur:
        cur.execute("CREATE TEMP TABLE sph_new (LIKE public.spatial_layers)")      # sans DEFAULTS
        cur.execute("SELECT attname FROM pg_attribute WHERE attrelid = 'pg_temp.sph_new'::regclass "
                    "AND attnotnull AND attnum > 0 AND NOT attisdropped")
        for (col,) in cur.fetchall():                                              # table TEMPORAIRE seulement
            cur.execute(f'ALTER TABLE pg_temp.sph_new ALTER COLUMN "{col}" DROP NOT NULL')
        with open(fichier, "rb") as fh, cur.copy(f"COPY sph_new ({COLS}) FROM STDIN WITH (FORMAT binary)") as cp:
            while chunk := fh.read(1 << 20):
                cp.write(chunk)
        cur.execute("UPDATE sph_new SET id = -t.n FROM (SELECT ctid c, row_number() OVER () n FROM sph_new) t "
                    "WHERE sph_new.ctid = t.c")
        cur.execute("CREATE INDEX ON sph_new USING gist (geom_2975)")
        cur.execute("ANALYZE sph_new")
        cur.execute("CREATE TEMP VIEW spatial_layers AS "
                    "SELECT * FROM public.spatial_layers WHERE NOT (commune = 'Saint-Philippe' "
                    "AND kind IN ('ravine', 'ppr')) UNION ALL SELECT * FROM pg_temp.sph_new")
        cur.execute("SET default_transaction_read_only = on")      # toute transaction suivante : lecture seule
    conn.commit()
    s = Session(bind=conn)
    n = s.execute(text("SELECT count(*) FROM spatial_layers WHERE commune = 'Saint-Philippe' "
                       "AND kind IN ('ravine', 'ppr')")).scalar()
    print(f"ombre prête : {n} lignes ravine/ppr de Saint-Philippe vues par la session", flush=True)
    return s


def _jsonable(o):
    return json.loads(json.dumps(o, default=lambda x: getattr(x, "__dict__", str(x))))


def _concernees(s: Session) -> list[tuple[int, str]]:
    """Parcelles de Saint-Philippe touchées par une géométrie qui CHANGE (ancienne ou nouvelle), ravines
    prises à 60 m (rayon de garde des calculs de proximité)."""
    return [tuple(r) for r in s.execute(text("""
        WITH g AS (
          SELECT geom_2975 g, kind FROM public.spatial_layers WHERE commune = 'Saint-Philippe' AND kind IN ('ravine','ppr')
          UNION ALL SELECT geom_2975, kind FROM pg_temp.sph_new)
        SELECT DISTINCT p.id, p.idu FROM parcels p JOIN g ON
          CASE WHEN g.kind = 'ravine' THEN ST_DWithin(p.geom_2975, g.g, 60) ELSE ST_Intersects(p.geom_2975, g.g) END
        WHERE p.commune = 'Saint-Philippe' AND p.cadastre_disparue_le IS NULL ORDER BY p.idu""")).all()]


def mesure(s: Session, idus_commune: list[str], concernees: list[tuple[int, str]], garde: list[str], log) -> dict:
    from labuse.faisabilite.bilan import compute_bilan_servi
    from labuse.faisabilite.db import parcel_faisabilite
    from labuse.faisabilite.potentiel_batir import potentiel_batir_batch
    out: dict = {"potentiel": {}, "faisabilite": {}, "bilan": {}, "garde": {}}
    t = time.time()
    for i in range(0, len(idus_commune), 500):
        out["potentiel"].update(_jsonable(potentiel_batir_batch(s, idus_commune[i:i + 500])))
    log(f"  potentiel_batir : {len(out['potentiel'])} parcelles en {time.time() - t:.0f} s")
    t = time.time()
    for pid, idu in concernees:
        for cle, fn in (("faisabilite", lambda: parcel_faisabilite(s, pid)),
                        ("bilan", lambda: compute_bilan_servi(s, pid))):
            try:
                with s.begin_nested():
                    r = fn()
                out[cle][idu] = _jsonable(r[1] if (cle == "faisabilite" and r) else r)
            except Exception as exc:  # noqa: BLE001
                out[cle][idu] = f"erreur: {type(exc).__name__}: {str(exc)[:160]}"
    log(f"  faisabilité + bilan : {len(concernees)} parcelles en {time.time() - t:.0f} s")
    t = time.time()
    ids = dict(s.execute(text("SELECT idu, id FROM parcels WHERE idu = ANY(:i)"), {"i": garde}).all())
    for idu in garde:
        try:
            with s.begin_nested():
                b, info = compute_bilan_servi(s, ids[idu])
            out["garde"][idu] = _jsonable({"bilan": b, "info": info})
        except Exception as exc:  # noqa: BLE001
            out["garde"][idu] = f"erreur: {type(exc).__name__}: {str(exc)[:160]}"
    log(f"  bilans de garde : {len(garde)} en {time.time() - t:.0f} s")
    return out


def _diff(a, b) -> bool:
    return json.dumps(a, sort_keys=True, default=str) != json.dumps(b, sort_keys=True, default=str)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--lignes", required=True)
    ap.add_argument("--sortie", required=True)
    a = ap.parse_args()
    sys.path.insert(0, "scripts")
    from correction2_mesure import TEMOINS_BILAN
    ro = _ro_session()
    pool = [r[0] for r in ro.execute(text(
        "SELECT p.idu FROM parcels p JOIN parcel_zone_plu z ON z.idu = p.idu "
        "WHERE z.zone_fam IN ('U','AU') AND p.surface_m2 BETWEEN 300 AND 5000 ORDER BY p.idu"))]
    random.seed("correction-2")
    garde = TEMOINS_BILAN + random.sample(pool, 200)
    idus_commune = [r[0] for r in ro.execute(text(
        "SELECT idu FROM parcels WHERE commune = 'Saint-Philippe' AND cadastre_disparue_le IS NULL ORDER BY idu"))]
    ombre = _ombre_session(a.lignes)
    concernees = _concernees(ombre)
    print(f"{len(idus_commune)} parcelles à Saint-Philippe ; {len(concernees)} touchées par une géométrie qui change ; "
          f"{len(garde)} bilans de garde", flush=True)
    print("AVANT (labuse tel quel, lecture seule)", flush=True)
    avant = mesure(ro, idus_commune, concernees, garde, print)
    print("APRÈS (ombre : ravines + PPR de Saint-Philippe remplacés)", flush=True)
    apres = mesure(ombre, idus_commune, concernees, garde, print)
    res = {"n_parcelles_commune": len(idus_commune), "n_concernees": len(concernees), "n_garde": len(garde)}
    for cle in ("potentiel", "faisabilite", "bilan", "garde"):
        ch = sorted(k for k in set(avant[cle]) | set(apres[cle]) if _diff(avant[cle].get(k), apres[cle].get(k)))
        res[cle] = {"mesures": len(avant[cle]), "changent": len(ch),
                    "detail": {k: {"avant": avant[cle].get(k), "apres": apres[cle].get(k)} for k in ch}}
        res[cle]["avec_valeur_avant"] = sum(1 for v in avant[cle].values() if v not in (None, {}) and not
                                            (isinstance(v, dict) and v.get("disponible") is False))
    json.dump(res, open(a.sortie, "w"), ensure_ascii=False, indent=1, default=str)
    print(json.dumps({k: (v if not isinstance(v, dict) else {x: y for x, y in v.items() if x != "detail"})
                      for k, v in res.items()}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
