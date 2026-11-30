#!/usr/bin/env python3
"""CORRECTION-2 LOT 2 — mesure AVANT / APRÈS, SANS ÉCRIRE dans la base servie `labuse`.

AVANT  = la base telle quelle, connexion `default_transaction_read_only=on`.
APRÈS  = la MÊME base vue à travers une « session ombre » : des TABLES TEMPORAIRES DE SESSION
         (`pg_temp`, cherché en premier par PostgreSQL) masquent les tables qu'un chargement
         réécrirait, et sont remplies par LE CODE CORRIGÉ et les FICHIERS OFFICIELS téléchargés
         (dossier hors dépôt `/tmp/correction2/`). Une fois l'ombre remplie, la session passe en
         `default_transaction_read_only=on` : plus rien ne peut être écrit, ni ombre ni base.
         Les fonctions APPELÉES sont celles des écrans (modules.permis, estimer3.rapport3,
         moteurs._barometre_data, rarete.compute_rarete, zone.age_structure_zone, compute_bilan_servi) :
         l'APRÈS est ce que le client recevra une fois le lot autorisé et joué.

Lots d'ombre : bati (parcel_bati_emprise, règle union), dvf (2026-S1 par parcelle via
`fraicheur.forcer_periode_dvf`), sru (fichier DHUP 2026), enaf (Cerema 2011-2025), rp (RP 2023 IRIS).

Usage :
  PYTHONPATH=src python scripts/correction2_mesure.py --tout          # toutes les mesures
  PYTHONPATH=src python scripts/correction2_mesure.py --bilans        # garde-fou bilans (long)
Sorties : docs/audit-2026-11/correction-2/*.json + RESUME.md
"""
from __future__ import annotations

import argparse
import json
import random
import sys
import time
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

URL = "postgresql+psycopg://openclaw@localhost:5432/labuse"
SORTIE = Path("docs/audit-2026-11/correction-2")
F_SRU = "/tmp/correction2/sru/sru2026.csv"
F_ENAF = "/tmp/correction2/enaf/conso-com.csv"
F_DVF = "/tmp/correction2/dvf/full-2026-s1.csv.gz"
TEMOINS_BILAN = ["97413000DE2314", "97414000HE0354", "97416000ER0425"]
LOTS = ("bati", "dvf", "sru", "enaf", "rp")


def ro_engine():
    return create_engine(URL, poolclass=NullPool,
                         connect_args={"options": "-c default_transaction_read_only=on"})


def q_v20(db) -> tuple:
    return tuple(db.execute(text(
        "SELECT count(*), sum(hashtext(row(parcelle_id,p_raw,percentile,rang,tier)::text)::bigint) "
        "FROM parcel_p_score_v2 WHERE run_id='q_v20'")).one())


def _http_get_local(url: str) -> bytes:
    from labuse.ingestion import dvf_etalab
    if url.endswith("full-2026-s1.csv.gz"):
        return Path(F_DVF).read_bytes()
    return dvf_etalab._http_get(url)


def _copie_temp(db, table: str, *, defaults: bool = True) -> None:
    """pg_temp.<table> = copie de public.<table> (même nom → masque la table servie)."""
    inc = "INCLUDING DEFAULTS INCLUDING INDEXES" if defaults else "INCLUDING INDEXES"
    db.execute(text(f"CREATE TEMP TABLE {table} (LIKE public.{table} {inc})"))
    db.execute(text(f"INSERT INTO pg_temp.{table} SELECT * FROM public.{table}"))


@contextmanager
def ombre(lots=LOTS, log=print):
    """Session sur `labuse` dont les tables touchées par les lots sont MASQUÉES par des tables
    temporaires remplies par le code corrigé. Aucune table de `labuse` n'est écrite."""
    eng = create_engine(URL, poolclass=NullPool)
    # UNE connexion pour toute l'ombre : les tables temporaires vivent avec elle (une Session sur
    # l'engine la rendrait au pool à chaque commit → tables temporaires perdues).
    with eng.connect() as conn, Session(bind=conn) as db:
        db.execute(text("SET statement_timeout = 0"))
        t = time.time()
        if "bati" in lots:
            from labuse.faisabilite import viabilisation_build as vb
            db.execute(text("CREATE TEMP TABLE parcel_bati_emprise "
                            "(LIKE public.parcel_bati_emprise INCLUDING ALL)"))
            db.execute(text(vb._BATI_FILL))       # même requête que le chargement (règle union)
            log(f"  ombre bati : {time.time() - t:.0f} s")
        if "dvf" in lots:
            from labuse.ingestion import fraicheur
            # id de dvf_mutations_parcelle : séquence TEMPORAIRE (la séquence servie n'avance pas)
            _copie_temp(db, "dvf_mutations_parcelle", defaults=False)
            mx = db.execute(text("SELECT coalesce(max(id),0)+1 FROM pg_temp.dvf_mutations_parcelle")).scalar()
            db.execute(text(f"CREATE TEMP SEQUENCE c2_dvf_seq START {int(mx)}"))
            db.execute(text("ALTER TABLE pg_temp.dvf_mutations_parcelle "
                            "ALTER COLUMN id SET DEFAULT nextval('pg_temp.c2_dvf_seq')"))
            _copie_temp(db, "dvf_mutation_detail")
            _copie_temp(db, "fraicheur_etat")
            _copie_temp(db, "data_sources", defaults=False)
            r = fraicheur.forcer_periode_dvf(db, "full-2026-s1", commit=False, log_fn=log,
                                             http_get=_http_get_local)
            log(f"  ombre dvf : {r} ({time.time() - t:.0f} s)")
        if "sru" in lots:
            sys.path.insert(0, "scripts")
            import ingest_sru
            lignes = ingest_sru.lire_sru(Path(F_SRU).read_bytes().decode("windows-1252"), "2026")
            db.execute(text("CREATE TEMP TABLE commune_contexte_sru "
                            "(LIKE public.commune_contexte_sru INCLUDING ALL)"))
            for l in lignes:
                db.execute(text(
                    "INSERT INTO pg_temp.commune_contexte_sru (insee, commune, millesime, taux_lls, "
                    "objectif_pct, statut, prelevement_eur, detail, source_nom, source_url) VALUES "
                    "(:insee,:commune,:millesime,:taux_lls,:objectif_pct,:statut,:prelevement_eur,"
                    "CAST(:detail AS jsonb),:source_nom,:source_url)"),
                    {**l, "detail": json.dumps(l["detail"])})
        if "enaf" in lots:
            from labuse.ingestion import conso_enaf
            _copie_temp(db, "commune_conso_enaf")
            conso_enaf.charger(db, conso_enaf.lire_conso(Path(F_ENAF).read_text(encoding="utf-8")),
                               commit=False)
        if "rp" in lots:
            from labuse.ingestion import iris_rp, iris_rp_2023
            # fichiers INSEE RP 2023 déjà téléchargés (le téléchargement Melodi est bridé) : même
            # lecteur `lire_fichiers` que le chargement, seule la source des octets change.
            loc = Path("/tmp/correction2/rp")
            if (loc / "LOGEMENT.parquet").exists():
                iris_rp_2023.telecharger = lambda c, l, p, m: iris_rp_2023.lire_fichiers(
                    loc / "LOGEMENT.parquet", loc / "POPULATION.parquet", m)
            _copie_temp(db, "iris_rp")
            for col in iris_rp_2023.NOUVELLES_COLONNES:   # colonnes RP 2023 (iris_rp.ensure_tables)
                db.execute(text(f"ALTER TABLE pg_temp.iris_rp ADD COLUMN IF NOT EXISTS {col} double precision"))
            r = iris_rp.ingest_iris_rp(db, log=log)
            log(f"  ombre rp : {r} ({time.time() - t:.0f} s)")
        db.commit()
        db.execute(text("SET SESSION default_transaction_read_only = on"))
        db.commit()
        assert db.execute(text("SELECT count(*) FROM pg_tables WHERE schemaname LIKE 'pg_temp%'")).scalar() >= 1
        yield db


# ─────────────────────────── mesures ───────────────────────────
def m_bati(db) -> dict:
    from labuse.api import modules
    out = {"permis_etats_ile": modules.permis(count_only=True, etats=True, db=db, commune=None,
                                              months=24, nature=None, limit=300, offset=0, geo="tous")["etats"],
           "permis_etats_la_plaine": modules.permis(count_only=True, etats=True, db=db,
                                                    commune="La Plaine-des-Palmistes", months=24,
                                                    nature=None, limit=300, offset=0, geo="tous")["etats"]}
    out["temoins"] = {k: v for k, v in db.execute(text(
        "SELECT idu, round(bati_m2::numeric,1) FROM parcel_bati_emprise WHERE idu = ANY(:i)"),
        {"i": ["97401000AL0157", "97414000EO0638", "97401000AD0827", "97406000AV0879"]}).all()}
    out["n"] = db.execute(text("SELECT count(*) FROM parcel_bati_emprise")).scalar()
    out["baisse_vs_servie"] = db.execute(text(
        "SELECT count(*) FROM parcel_bati_emprise o JOIN public.parcel_bati_emprise p USING (idu) "
        "WHERE o.bati_m2 < p.bati_m2 - 0.01")).scalar()
    out["passe_sous_seuil"] = db.execute(text(
        "SELECT count(*) FROM parcel_bati_emprise o JOIN public.parcel_bati_emprise p USING (idu) "
        "WHERE o.bati_m2 < 10 AND p.bati_m2 >= 10")).scalar()
    return out


def _echantillon_dvf(db, n=200) -> list[str]:
    pool = [r[0] for r in db.execute(text(
        "SELECT DISTINCT id_parcelle FROM public.dvf_mutations_parcelle "
        "WHERE date_mutation >= '2024-01-01' AND type_local IN ('Maison','Appartement') "
        "ORDER BY 1"))]
    random.seed("correction-2")
    return ["97414000HE0354"] + random.sample(pool, n)


def m_dvf(db, idus) -> dict:
    from labuse.api import moteurs
    from labuse.api.app import parcel_fiche
    from labuse.api.modules import _fraicheur_couche
    from labuse.pige import estimer3
    est = {}
    for idu in idus:
        try:
            fiche = parcel_fiche(idu, db=db)
            r = estimer3.rapport3(db, idu, fiche)
            e = r.get("estimation") or {}
            est[idu] = {k: e.get(k) for k in ("prix", "prix_bas", "prix_haut", "eur_m2", "comparables_desc",
                                               "n_comparables") if k in e} or {"brut": str(e)[:300]}
            est[idu]["derniere_vente"] = str((r.get("derniere_vente") or {}).get("date"))
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            est[idu] = {"erreur": f"{type(exc).__name__}: {str(exc)[:200]}"}
    baro = {}
    insees = [None] + [r[0] for r in db.execute(text("SELECT insee FROM commune_conso_enaf ORDER BY 1"))]
    for i in insees:
        d = moteurs._barometre_data(db, i)
        baro[i or "ile"] = {"terrain": d.get("terrain_trimestres"), "neuf": d.get("neuf_reference")}
    return {"estimer": est, "barometre": baro,
            "fraicheur_dvf": _fraicheur_couche(db, "DVF / valeurs foncières"),
            "n_2026": db.execute(text(
                "SELECT count(DISTINCT id_mutation) FROM dvf_mutations_parcelle "
                "WHERE date_mutation >= '2026-01-01'")).scalar()}


def m_sru(db) -> dict:
    return {r["insee"]: {"taux": float(r["taux_lls"]) if r["taux_lls"] is not None else None,
                         "cible": float(r["objectif_pct"]) if r["objectif_pct"] is not None else None,
                         "deficit": (round(float(r["objectif_pct"]) - float(r["taux_lls"]), 1)
                                     if r["objectif_pct"] is not None and r["taux_lls"] is not None
                                     and r["taux_lls"] < r["objectif_pct"] else 0.0),
                         "statut": r["statut"]}
            for r in db.execute(text("SELECT * FROM commune_contexte_sru ORDER BY insee")).mappings()}


def m_enaf(db) -> dict:
    from labuse.api import rarete
    conso = {r[0]: round(r[1] / 1e4, 1) for r in db.execute(text(
        "SELECT insee, conso_2021_2024_m2 FROM commune_conso_enaf"))}
    zan = {r["insee"]: {k: r.get(k) for k in ("statut", "horizon_epuisement_ans", "reste_zan_ha",
                                              "pct_budget_consomme")} for r in rarete.compute_rarete(db)}
    return {"conso_2021_2024_ha": conso, "zan": zan}


def m_rp(db) -> dict:
    from labuse import zone
    from labuse.ingestion.iris_rp import millesime_iris_rp
    cols = ["log", "rp", "logvac", "pop", "maison", "appart"]
    iris = {r[0]: list(r[1:]) for r in db.execute(text(
        f"SELECT iris, {', '.join(cols)} FROM iris_rp ORDER BY 1"))}
    # zone 1 km autour de 97411000BH0104 (même géométrie que l'Étude de zone : cercle de 1 km)
    g = db.execute(text(
        "SELECT ST_AsGeoJSON(ST_Transform(ST_Buffer(ST_Centroid(geom_2975), 1000), 4326)) "
        "FROM parcels WHERE idu='97411000BH0104'")).scalar()
    age = zone.age_structure_zone(db, json.loads(g)) if g else None
    return {"millesime": millesime_iris_rp(db), "n_iris": len(iris), "iris": iris,
            "zone_BH0104_millesime": (age or {}).get("millesime")}


def m_bilans(db, n=200) -> dict:
    from labuse.faisabilite.bilan import compute_bilan_servi
    pool = [r[0] for r in db.execute(text(
        "SELECT p.idu FROM parcels p JOIN parcel_zone_plu z ON z.idu = p.idu "
        "WHERE z.zone_fam IN ('U','AU') AND p.surface_m2 BETWEEN 300 AND 5000 ORDER BY p.idu"))]
    random.seed("correction-2")
    idus = TEMOINS_BILAN + random.sample(pool, n)
    ids = dict(db.execute(text("SELECT idu, id FROM parcels WHERE idu = ANY(:i)"), {"i": idus}).all())
    out = {}
    for idu in idus:
        try:
            b, info = compute_bilan_servi(db, ids[idu])
            out[idu] = json.loads(json.dumps({"bilan": b, "info": info},
                                             default=lambda o: getattr(o, "__dict__", str(o))))
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            out[idu] = f"erreur: {type(exc).__name__}: {exc}"
    return out


def _ecarts_bilan(a: dict, b: dict, chemin="") -> list[tuple]:
    out = []
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b)):
            out += _ecarts_bilan(a.get(k), b.get(k), f"{chemin}.{k}")
    elif isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        for i, (x, y) in enumerate(zip(a, b)):
            out += _ecarts_bilan(x, y, f"{chemin}[{i}]")
    elif a != b:
        out.append((chemin, a, b))
    return out


def ecrire(nom: str, obj) -> None:
    SORTIE.mkdir(parents=True, exist_ok=True)
    (SORTIE / nom).write_text(json.dumps(obj, ensure_ascii=False, indent=1, sort_keys=True, default=str),
                              encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tout", action="store_true", help="bati, dvf, sru, enaf, rp (sans bilans)")
    ap.add_argument("--lot", action="append", choices=LOTS)
    ap.add_argument("--bilans", action="store_true")
    ap.add_argument("--n", type=int, default=200)
    a = ap.parse_args()
    lots = list(LOTS) if a.tout else (a.lot or [])
    with Session(ro_engine()) as db:
        q0 = q_v20(db)
    print("q_v20 au départ :", q0)
    fn = {"bati": m_bati, "sru": m_sru, "enaf": m_enaf, "rp": m_rp}
    for lot in lots:
        with Session(ro_engine()) as db:
            db.execute(text("SET statement_timeout = 0"))
            idus = _echantillon_dvf(db, a.n) if lot == "dvf" else None
            avant = m_dvf(db, idus) if lot == "dvf" else fn[lot](db)
        with ombre((lot,)) as db:
            apres = m_dvf(db, idus) if lot == "dvf" else fn[lot](db)
        ecrire(f"{lot}.json", {"avant": avant, "apres": apres})
        print(f"✓ {lot} mesuré → {SORTIE}/{lot}.json")
    if a.bilans:
        with Session(ro_engine()) as db:
            db.execute(text("SET statement_timeout = 0"))
            avant = m_bilans(db, a.n)
        with ombre(LOTS) as db:
            apres = m_bilans(db, a.n)
        ecarts = {k: _ecarts_bilan(avant[k], apres.get(k)) for k in avant}
        ecarts = {k: v for k, v in ecarts.items() if v}
        ecrire("bilans.json", {"avant": avant, "apres": apres, "ecarts": ecarts})
        print(f"✓ bilans : {len(avant)} parcelles, {len(ecarts)} bilan(s) qui bougent")
    with Session(ro_engine()) as db:
        q1 = q_v20(db)
    print("q_v20 à la fin :", q1, "INCHANGÉ" if q1 == q0 else "⚠ A BOUGÉ")
    return 0 if q1 == q0 else 3


if __name__ == "__main__":
    sys.exit(main())
