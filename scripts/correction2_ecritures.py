#!/usr/bin/env python3
"""CORRECTION-2 LOT 3 — les ÉCRITURES, lot par lot : sauvegarde datée, empreinte avant/après,
application par le code corrigé, retour arrière. PROUVÉ sur la base d'essai `labuse_scanfix` (schéma
isolé `c2`, `search_path=c2,public`) ; sur `labuse` RIEN n'est joué sans autorisation écrite
(`~/Desktop/audit-outils/A-AUTORISER.md`).

  # préparer l'essai (copie des tables touchées dans labuse_scanfix.c2, lecture seule de labuse)
  PYTHONPATH=src python scripts/correction2_ecritures.py preparer-essai
  # jouer un lot sur l'essai, puis son retour arrière, empreintes comparées
  PYTHONPATH=src python scripts/correction2_ecritures.py essai --lot sru
  # sur labuse (APRÈS AUTORISATION SEULEMENT) :
  PYTHONPATH=src python scripts/correction2_ecritures.py appliquer --lot sru --db <URL labuse> --autorise
  PYTHONPATH=src python scripts/correction2_ecritures.py retour --lot sru --db <URL labuse> --bak <suffixe>
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

LABUSE = "postgresql+psycopg://openclaw@localhost:5432/labuse"
ESSAI = "postgresql+psycopg://openclaw@localhost:5432/labuse_scanfix"
SCHEMA_ESSAI = "c2"
F = {"sru": "/tmp/correction2/sru/sru2026.csv", "enaf": "/tmp/correction2/enaf/conso-com.csv",
     "dvf": "/tmp/correction2/dvf/full-2026-s1.csv.gz", "rp": "/tmp/correction2/rp"}

#: tables ÉCRITES par chaque lot (sauvegardées, empreintées, restaurées par le retour arrière)
TABLES = {
    "bati": ["parcel_bati_emprise", "parcel_bati_emprise_meta"],
    "sru": ["commune_contexte_sru"],
    "enaf": ["commune_conso_enaf"],
    "rp": ["iris_rp"],
    "dvf": ["dvf_mutations_parcelle", "dvf_mutation_detail", "fraicheur_etat", "data_sources"],
}
#: tables copiées dans l'essai (écrites + lues par le chargement)
COPIES = sorted({t for v in TABLES.values() for t in v} | {"communes_referentiel", "sitadel_permits"})


def moteur(url: str, essai: bool):
    opts = f"-c search_path={SCHEMA_ESSAI},public" if essai else ""
    return create_engine(url, poolclass=NullPool, connect_args={"options": opts} if opts else {})


def empreinte(db, table: str) -> tuple:
    return tuple(db.execute(text(
        f"SELECT count(*), coalesce(sum(hashtext(t.*::text)::bigint), 0) FROM {table} t")).one())


def sauvegarder(db, table: str, suffixe: str) -> str:
    bak = f"{table}_bak_correction2__{suffixe}"[:63]
    db.execute(text(f"CREATE TABLE {bak} AS TABLE {table}"))
    return bak


#: tables RÉFÉRENCÉES par des clés étrangères dans `labuse` (data_sources : 8 tables) : jamais de
#: TRUNCATE (refusé, et CASCADE serait destructeur) — restauration ligne à ligne par UPDATE depuis la
#: sauvegarde, sur les seules colonnes que les lots écrivent.
_RESTAURE_PAR_UPDATE = {"data_sources": ("id", ["source_millesime", "source_horizon_at", "source_cadence",
                                                "prochain_millesime_at", "last_sync_at", "updated_at"])}


def retour_arriere(db, table: str, bak: str) -> None:
    if table in _RESTAURE_PAR_UPDATE:
        cle, cols = _RESTAURE_PAR_UPDATE[table]
        db.execute(text(f"UPDATE {table} t SET " + ", ".join(f"{c} = b.{c}" for c in cols)
                        + f" FROM {bak} b WHERE b.{cle} = t.{cle}"))
        return
    db.execute(text(f"TRUNCATE {table}"))
    db.execute(text(f"INSERT INTO {table} SELECT * FROM {bak}"))


def appliquer(db, lot: str, log=print) -> dict:
    """Le chargement LUI-MÊME (code corrigé, fichiers officiels téléchargés). La transaction est celle
    de l'appelant : une exception annule tout."""
    if lot == "sru":
        sys.path.insert(0, "scripts")
        import ingest_sru
        lignes = ingest_sru.lire_sru(Path(F["sru"]).read_bytes().decode("windows-1252"), "2026")
        db.execute(text("DELETE FROM commune_contexte_sru"))
        for l in lignes:
            db.execute(text(
                "INSERT INTO commune_contexte_sru (insee, commune, millesime, taux_lls, objectif_pct, "
                "statut, prelevement_eur, detail, source_nom, source_url) VALUES (:insee,:commune,"
                ":millesime,:taux_lls,:objectif_pct,:statut,:prelevement_eur,CAST(:detail AS jsonb),"
                ":source_nom,:source_url)"), {**l, "detail": json.dumps(l["detail"])})
        return {"lignes": len(lignes)}
    if lot == "enaf":
        from labuse.ingestion import conso_enaf
        return {"lignes": conso_enaf.charger(db, conso_enaf.lire_conso(
            Path(F["enaf"]).read_text(encoding="utf-8")), commit=False)}
    if lot == "rp":
        from labuse.ingestion import iris_rp, iris_rp_2023
        loc = Path(F["rp"])
        iris_rp_2023.telecharger = lambda c, l, p, m: iris_rp_2023.lire_fichiers(
            loc / "LOGEMENT.parquet", loc / "POPULATION.parquet", m)
        # schéma : colonnes RP 2023 ajoutées (même liste que `iris_rp.ensure_tables`) — le retour
        # arrière complet les retire (`colonnes_ajoutees` dans le compte rendu)
        avant = {c for (c,) in db.execute(text(
            "SELECT column_name FROM information_schema.columns WHERE table_name='iris_rp' "
            "AND table_schema = current_schema()"))}
        for col in iris_rp_2023.NOUVELLES_COLONNES:
            db.execute(text(f"ALTER TABLE iris_rp ADD COLUMN IF NOT EXISTS {col} double precision"))
        r = iris_rp.ingest_iris_rp(db, log=log)
        r["colonnes_ajoutees"] = [c for c in iris_rp_2023.NOUVELLES_COLONNES if c not in avant]
        return r
    if lot == "bati":
        from labuse.faisabilite import viabilisation_build as vb
        db.execute(text(vb._BATI_CREATE))
        db.execute(text("TRUNCATE parcel_bati_emprise"))   # reconstruction COMPLÈTE (plus de restes)
        db.execute(text(vb._BATI_FILL))
        db.execute(text(vb._BATI_META_DDL))
        db.execute(text(
            "INSERT INTO parcel_bati_emprise_meta (id, built_at, source_count, source_max_created) "
            "SELECT 1, now(), count(*), max(created_at) FROM spatial_layers WHERE kind='batiment' "
            "ON CONFLICT (id) DO UPDATE SET built_at=EXCLUDED.built_at, "
            "source_count=EXCLUDED.source_count, source_max_created=EXCLUDED.source_max_created"))
        return {"parcelles": db.execute(text("SELECT count(*) FROM parcel_bati_emprise")).scalar()}
    if lot == "dvf":
        sys.path.insert(0, "scripts")
        from correction2_mesure import _http_get_local
        from labuse.ingestion import fraicheur
        return fraicheur.forcer_periode_dvf(db, "full-2026-s1", commit=False, log_fn=log,
                                            http_get=_http_get_local)
    raise ValueError(lot)


def _psql(db: str, sql: str) -> str:
    return subprocess.run(["psql", "-X", "-q", "-v", "ON_ERROR_STOP=1", "-d", db, "-Atc", sql],
                          check=True, capture_output=True, text=True).stdout


def preparer_essai(log=print) -> None:
    """Copie, dans labuse_scanfix.c2, les tables que les lots écrivent ou lisent. labuse n'est QUE lu
    (pg_dump / COPY TO). Pour le bâti : sous-ensemble EXACT de ce que lit `_BATI_FILL` (parcelles des
    permis PC + bâtiments qui les touchent)."""
    _psql("labuse_scanfix", f"DROP SCHEMA IF EXISTS {SCHEMA_ESSAI} CASCADE; CREATE SCHEMA {SCHEMA_ESSAI}")
    for t in COPIES:
        dump = subprocess.run(["pg_dump", "-d", "labuse", "--no-owner", "--no-privileges", "-t",
                               f"public.{t}"], check=True, capture_output=True, text=True).stdout
        sql = []
        for ligne in dump.splitlines():
            if "set_config('search_path'" in ligne or ligne.startswith(("CREATE TRIGGER", "ALTER TABLE ONLY")
                                                                        ) and "FOREIGN KEY" in ligne:
                continue
            for u in COPIES:
                ligne = ligne.replace(f"public.{u}", f"{SCHEMA_ESSAI}.{u}")
            sql.append(ligne)
        txt = "\n".join(sql)
        # contraintes FK (sur 2 lignes dans pg_dump) : retirées, l'essai ne les rejoue pas
        import re
        txt = re.sub(r"ALTER TABLE ONLY [^\n]+\n\s+ADD CONSTRAINT [^\n]+FOREIGN KEY[^\n]+;", "", txt)
        txt = re.sub(r"CREATE TRIGGER[^;]+;", "", txt)
        subprocess.run(["psql", "-X", "-q", "-v", "ON_ERROR_STOP=1", "-d", "labuse_scanfix"],
                       input=f"SET search_path={SCHEMA_ESSAI},public;\n" + txt, check=True,
                       capture_output=True, text=True)
        log(f"  copie {t} → labuse_scanfix.{SCHEMA_ESSAI}")
    # sous-ensemble bâti : parcelles PC et bâtiments qui les intersectent
    _psql("labuse_scanfix", f"CREATE TABLE {SCHEMA_ESSAI}.parcels (id integer, idu varchar(14), "
                            f"geom_2975 geometry); CREATE TABLE {SCHEMA_ESSAI}.spatial_layers "
                            f"(id integer, kind varchar(64), created_at timestamptz, geom_2975 geometry)")
    q_par = ("SELECT p.id, p.idu, p.geom_2975 FROM parcels p WHERE p.idu IN (SELECT DISTINCT c.idu "
             "FROM sitadel_permits s, jsonb_array_elements_text(s.idu_codes) c(idu) WHERE s.type='PC')")
    q_bat = ("SELECT DISTINCT b.id, b.kind, b.created_at, b.geom_2975 FROM (" + q_par + ") p "
             "JOIN spatial_layers b ON b.kind='batiment' AND ST_Intersects(p.geom_2975, b.geom_2975)")
    for table, q in (("parcels", q_par), ("spatial_layers", q_bat)):
        cmd = (f"PGOPTIONS='-c default_transaction_read_only=on' psql -X -d labuse -c \"\\copy ({q}) TO STDOUT\" "
               f"| psql -X -q -d labuse_scanfix -c \"\\copy {SCHEMA_ESSAI}.{table} FROM STDIN\"")
        subprocess.run(cmd, shell=True, check=True)
        log(f"  copie sous-ensemble {table} → labuse_scanfix.{SCHEMA_ESSAI}")
    # parcelles des ventes 2026-S1 (lues par `dvf_periode.actualiser` pour les détails)
    import csv, gzip, io
    with gzip.open(F["dvf"], "rt", encoding="utf-8", errors="replace") as fh:
        idus = sorted({r["id_parcelle"] for r in csv.DictReader(fh)
                       if r.get("code_departement") == "974" and r.get("id_parcelle")})
    liste = "{" + ",".join(idus) + "}"
    q_dvf = (f"SELECT id, idu, geom_2975 FROM parcels WHERE idu = ANY('{liste}'::text[]) "
             f"AND idu NOT IN (SELECT DISTINCT c.idu FROM sitadel_permits s, "
             f"jsonb_array_elements_text(s.idu_codes) c(idu) WHERE s.type='PC')")
    Path("/tmp/correction2/q_dvf.sql").write_text(f"\\copy ({q_dvf}) TO STDOUT\n")
    subprocess.run("PGOPTIONS='-c default_transaction_read_only=on' psql -X -d labuse -f /tmp/correction2/q_dvf.sql "
                   f"| psql -X -q -d labuse_scanfix -c \"\\copy {SCHEMA_ESSAI}.parcels FROM STDIN\"",
                   shell=True, check=True)
    log(f"  copie parcelles des ventes 2026-S1 ({len(idus)} idu) → labuse_scanfix.{SCHEMA_ESSAI}")
    _psql("labuse_scanfix", f"CREATE INDEX ON {SCHEMA_ESSAI}.parcels(idu); "
                            f"CREATE INDEX ON {SCHEMA_ESSAI}.spatial_layers USING gist(geom_2975); "
                            f"ANALYZE {SCHEMA_ESSAI}.parcels; ANALYZE {SCHEMA_ESSAI}.spatial_layers")


def essai(lot: str, log=print) -> dict:
    """Sur labuse_scanfix.c2 : empreinte → sauvegarde → application → empreinte → retour arrière →
    empreinte (doit ÉGALER celle d'avant). Rend le compte rendu chiffré."""
    suffixe = time.strftime("%Y%m%d_%H%M%S")
    out = {"lot": lot, "base": "labuse_scanfix", "schema": SCHEMA_ESSAI, "tables": {}}
    with moteur(ESSAI, True).connect() as conn, Session(bind=conn) as db:
        db.execute(text("SET statement_timeout = 0"))
        avant = {t: empreinte(db, t) for t in TABLES[lot] if _existe(db, t)}
        baks = {t: sauvegarder(db, t, suffixe) for t in avant}
        db.commit()
        out["resultat"] = appliquer(db, lot, log=log)
        db.commit()
        apres = {t: empreinte(db, t) for t in TABLES[lot]}
        for t, bak in baks.items():
            if lot == "rp":
                for col in out["resultat"].get("colonnes_ajoutees", []):
                    db.execute(text(f"ALTER TABLE {t} DROP COLUMN IF EXISTS {col}"))
            retour_arriere(db, t, bak)
        db.commit()
        retour = {t: empreinte(db, t) for t in baks}
        for t in TABLES[lot]:
            out["tables"][t] = {"avant": avant.get(t), "apres": apres.get(t), "apres_retour": retour.get(t),
                                "bak": baks.get(t), "retour_ok": retour.get(t) == avant.get(t)}
    return out


def _existe(db, t: str) -> bool:
    return db.execute(text("SELECT to_regclass(:t) IS NOT NULL"), {"t": t}).scalar()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["preparer-essai", "essai", "appliquer", "retour"])
    ap.add_argument("--lot", choices=sorted(TABLES))
    ap.add_argument("--db", default=None)
    ap.add_argument("--autorise", action="store_true", help="exigé pour écrire hors base d'essai")
    ap.add_argument("--bak", help="suffixe de sauvegarde à restaurer (action retour)")
    a = ap.parse_args()
    if a.action == "preparer-essai":
        preparer_essai()
        return 0
    if a.action == "essai":
        r = essai(a.lot)
        Path("docs/audit-2026-11/correction-2").mkdir(parents=True, exist_ok=True)
        Path(f"docs/audit-2026-11/correction-2/essai_{a.lot}.json").write_text(
            json.dumps(r, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        print(json.dumps(r, ensure_ascii=False, indent=1, default=str))
        return 0 if all(v["retour_ok"] for v in r["tables"].values() if v["bak"]) else 3
    db_url = a.db or LABUSE
    if "labuse_scanfix" not in db_url and not a.autorise:
        print("✗ écriture hors base d'essai : --autorise exigé (autorisation écrite du commanditaire)")
        return 2
    with create_engine(db_url, poolclass=NullPool).connect() as conn, Session(bind=conn) as db:
        db.execute(text("SET statement_timeout = 0"))
        if a.action == "appliquer":
            suffixe = time.strftime("%Y%m%d_%H%M%S")
            avant = {t: empreinte(db, t) for t in TABLES[a.lot] if _existe(db, t)}
            baks = {t: sauvegarder(db, t, suffixe) for t in avant}
            db.commit()
            r = appliquer(db, a.lot)
            db.commit()
            apres = {t: empreinte(db, t) for t in TABLES[a.lot]}
            print(json.dumps({"bak_suffixe": suffixe, "baks": baks, "avant": avant, "apres": apres,
                              "resultat": r}, default=str, indent=1))
        else:
            for t in TABLES[a.lot]:
                bak = f"{t}_bak_correction2__{a.bak}"[:63]
                if _existe(db, bak):
                    retour_arriere(db, t, bak)
                    print(t, "restaurée depuis", bak, empreinte(db, t))
            db.commit()
    return 0


if __name__ == "__main__":
    sys.exit(main())
