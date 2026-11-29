#!/usr/bin/env python
"""CORRECTION-1 — réarchivage des millésimes PM 2019-2024 par la règle « propriétaire d'abord ».

Pourquoi : après la bascule, l'archive 2025 (et le servi 2026) suivent la règle « propriétaire d'abord »,
alors que les archives 2019-2024 avaient été construites avec l'ancienne règle « 1re ligne du fichier ».
Conséquences : un gérant ou un emphytéote reste « propriétaire » dans la frise historique (ex. HM0085 :
SELARL FRANKLIN BACH 2019-2024), et des transitions 2024 → 2025 apparaissent sans cession.

Ce que fait --go (UNE transaction, après une sauvegarde datée committée) :
  1. ajoute `droit_code`, `droit_label` à `pm_proprietaires_millesimes` (colonnes additives) ;
  2. pour chaque millésime demandé (défaut 2019-2024) : supprime le millésime et le réinsère depuis le
     fichier DGFiP officiel, titulaire PRINCIPAL par la règle unique (`pm_droits.principaux_depuis_csv`),
     AVEC son droit ;
  3. renseigne le droit du millésime 2025 déjà archivé (depuis `parcelle_pm_droit` 2025, ordre 1).
Rien d'autre n'est écrit (ni `parcelle_personne_morale`, ni le scoring, ni `data_sources`).

Sûretés (comme bascule_2026_labuse.py) : `--db` obligatoire ; `--confirme base@system_identifier:port` ;
sauvegarde `_rearchivage_bak__<AAAAMMJJ_HHMMSS>` (copie intégrale) AVANT toute écriture ; `--rollback`
restaure à l'identique (colonnes ajoutées retirées) ; empreinte (lignes + Σ hashtext) avant / après.

Usage :
  P=~/Desktop/labuse/.venv/bin/python; S=scripts/correction1_rearchivage.py; U=postgresql+psycopg://…/base
  $P $S --db "$U" --mesure [--annees 2019-2024] [--csv ANNEE=chemin …]     (lecture seule)
  $P $S --db "$U" --empreinte | --lister-sauvegardes                          (lecture seule)
  $P $S --db "$U" --go --confirme base@<sysid>:<port> [--annees 2019-2024] [--csv ANNEE=chemin …]
  $P $S --db "$U" --rollback --sauvegarde <nom> --confirme base@<sysid>:<port>
  $P $S --db "$U" --purge-sauvegarde <nom> --confirme base@<sysid>:<port>
Sans --csv, les fichiers sont pris dans le cache /tmp/dgfip_pm_millesimes (PM_<annee>_974.csv) ; --go
télécharge un fichier absent (fonction officielle pm_millesimes.fetch_974_csv) — --mesure, jamais.
"""
from __future__ import annotations

import argparse
import datetime as dt
import sys
from collections import Counter
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

TABLE = "pm_proprietaires_millesimes"
BAK = "_rearchivage_bak__"
CACHE = Path("/tmp/dgfip_pm_millesimes")


def _identite(db) -> str:
    base, sysid, port = db.execute(text(
        "SELECT current_database(), (SELECT system_identifier FROM pg_control_system()), "
        "COALESCE(inet_server_port()::text, 'local')")).first()
    return f"{base}@{sysid}:{port}".lower()


def _empreinte(db, t: str = TABLE) -> tuple[int, int]:
    n, h = db.execute(text(
        f'SELECT count(*), COALESCE(sum(hashtext(t.*::text)::bigint), 0) FROM "{t}" t')).one()
    return int(n), int(h)


def _par_millesime(db) -> dict[int, int]:
    return {int(m): int(n) for m, n in db.execute(text(
        f"SELECT millesime, count(*) FROM {TABLE} GROUP BY 1 ORDER BY 1")).all()}


def _q_v20(db):
    return tuple(db.execute(text(
        "SELECT count(*), COALESCE(sum(hashtext(row(parcelle_id,p_raw,percentile,rang,tier)::text)::bigint),0) "
        "FROM parcel_p_score_v2 WHERE run_id = 'q_v20'")).one()) if db.execute(text(
        "SELECT to_regclass('parcel_p_score_v2') IS NOT NULL")).scalar() else None


def _annees(spec: str) -> list[int]:
    if "-" in spec:
        a, b = spec.split("-")
        return list(range(int(a), int(b) + 1))
    return [int(x) for x in spec.split(",")]


def _csv(annee: int, args, telecharger: bool) -> Path | None:
    for c in args.csv or []:
        y, chemin = c.split("=", 1)
        if int(y) == annee:
            return Path(chemin)
    p = CACHE / f"PM_{annee}_974.csv"
    if p.exists() and p.stat().st_size > 0:
        return p
    if telecharger:
        from labuse.ingestion.pm_millesimes import fetch_974_csv
        return fetch_974_csv(annee)
    return None


def _exige_confirme(db, confirme):
    if not confirme or confirme.strip().lower() != _identite(db):
        print("✗ REFUSÉ — --confirme absent ou ≠ identité du serveur (voir --empreinte). Rien écrit.")
        sys.exit(2)


def _colonnes_droit(db) -> bool:
    return bool(db.execute(text(
        "SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema = 'public' "
        f"AND table_name = '{TABLE}' AND column_name = 'droit_code')")).scalar())


# ───────────────────────── mesure (lecture seule) ─────────────────────────
def mesure(db, args) -> list[str]:
    from labuse.ingestion.pm_droits import FAMILLE_PROPRIETE as F, parse_droits
    annees = _annees(args.annees)
    arch = {}
    for m, idu, s in db.execute(text(f"SELECT millesime, idu, siren FROM {TABLE}")).all():
        arch.setdefault(int(m), {})[idu] = s
    nouveau = {m: dict(v) for m, v in arch.items()}
    lignes = ["| Millésime | Fichier | Parcelles | Inchangé | Gérant / autre titulaire remplacé par le propriétaire "
              "| Copropriétaire réordonné | Principal sans propriétaire PM |", "|---|---|---|---|---|---|---|"]
    manquants = []
    for y in annees:
        f = _csv(y, args, telecharger=False)
        if f is None:
            manquants.append(y)
            lignes.append(f"| {y} | **absent du cache** | — | — | — | — | — |")
            continue
        d = parse_droits(f)
        k = Counter()
        for idu, lst in d.items():
            p, a = lst[0], arch.get(y, {}).get(idu)
            codes = {t["siren"]: t["droit_code"] for t in lst}
            if not any(t["droit_code"] in F for t in lst):
                k["sans_proprio"] += 1
            if a == p["siren"]:
                k["inchange"] += 1
            elif a is not None:
                k["remplace" if codes.get(a) not in F else "copro"] += 1
        nouveau[y] = {idu: lst[0]["siren"] for idu, lst in d.items()}
        lignes.append(f"| {y} | `{f.name}` | {len(d)} | {k['inchange']} | {k['remplace']} | {k['copro']} | "
                      f"{k['sans_proprio']} |")
    # Transitions classées par la RÈGLE de l'application (proprietaire_historique) : vrai changement (deux
    # SIREN réels différents) / non identifiable / même entité (U… → SIREN, ignorée à la lecture).
    from labuse.proprietaire_historique import meme_entite, siren_reel
    denoms = {}
    for m, idu, d_ in db.execute(text(f"SELECT millesime, idu, denomination FROM {TABLE}")).all():
        denoms.setdefault(int(m), {})[idu] = d_
    nd = {y: {i: l[0]["denomination"] for i, l in parse_droits(_csv(y, args, False)).items()}
          for y in annees if _csv(y, args, False)}

    def classe(src, dn, a, b):
        k = Counter()
        for i in set(src.get(a, {})) & set(src.get(b, {})):
            sa, sb = src[a][i], src[b][i]
            if sa == sb:
                continue
            if meme_entite(sa, dn.get(a, {}).get(i), sb, dn.get(b, {}).get(i)):
                k["meme"] += 1
            elif siren_reel(sa) and siren_reel(sb):
                k["vrai"] += 1
            else:
                k["nonid"] += 1
        return k
    tr = ["", "| Transition | Vrais changements aujourd'hui → après | Non identifiables aujourd'hui → après "
              "| Même entité (U… → SIREN, ignorée à l'écran) aujourd'hui → après |", "|---|---|---|---|"]
    ms = sorted(set(arch) | set(nouveau))
    dn_ap = {m: {**denoms.get(m, {}), **nd.get(m, {})} for m in ms}
    for a, b in zip(ms, ms[1:]):
        av, ap = classe(arch, denoms, a, b), classe(nouveau, dn_ap, a, b)
        tr.append(f"| {a} → {b} | {av['vrai']} → **{ap['vrai']}** | {av['nonid']} → **{ap['nonid']}** "
                  f"| {av['meme']} → {ap['meme']} |")
    out = lignes + tr
    if manquants:
        out += ["", f"Fichiers absents du cache (non mesurés) : {manquants}."]
    return out


# ───────────────────────── go / rollback ─────────────────────────
def go(db, args) -> None:
    from labuse.ingestion.pm_droits import principaux_depuis_csv
    from labuse.ingestion.pm_millesimes import url_millesime
    _exige_confirme(db, args.confirme)
    annees = _annees(args.annees)
    fichiers = {y: _csv(y, args, telecharger=True) for y in annees}   # téléchargés AVANT toute écriture
    q_av = _q_v20(db)
    av = _empreinte(db)
    print(f"AVANT : {TABLE} {av[0]} lignes, empreinte {av[1]} ; par millésime {_par_millesime(db)}")
    nom = f"{BAK}{dt.datetime.now():%Y%m%d_%H%M%S}"
    db.execute(text(f'CREATE TABLE "{nom}" AS TABLE {TABLE}'))
    db.commit()
    assert _empreinte(db, nom) == av, "sauvegarde non conforme"
    print(f"[0] sauvegarde {nom} : {av[0]} lignes, empreinte identique")
    try:
        db.execute(text(f"ALTER TABLE {TABLE} ADD COLUMN IF NOT EXISTS droit_code varchar(4)"))
        db.execute(text(f"ALTER TABLE {TABLE} ADD COLUMN IF NOT EXISTS droit_label varchar(80)"))
        for y in annees:
            princ = principaux_depuis_csv(fichiers[y])
            db.execute(text(f"DELETE FROM {TABLE} WHERE millesime = :m"), {"m": y})
            lot = [{"m": y, "idu": i, "g": t["groupe"], "gl": t["groupe_label"], "f": t["forme"],
                    "d": t["denomination"], "s": t["siren"], "url": url_millesime(y),
                    "dc": t["droit_code"], "dl": t["droit_label"]} for i, t in princ.items()]
            for k in range(0, len(lot), 5000):
                db.execute(text(
                    f"""INSERT INTO {TABLE} (millesime, idu, groupe, groupe_label, forme_juridique,
                          denomination, siren, url_source, droit_code, droit_label)
                        VALUES (:m,:idu,:g,:gl,:f,:d,:s,:url,:dc,:dl)"""), lot[k:k + 5000])
            print(f"[1] millésime {y} : {len(lot)} parcelles réarchivées (règle propriétaire d'abord, avec droit)")
        n25 = db.execute(text(
            f"""UPDATE {TABLE} a SET droit_code = d.droit_code, droit_label = d.droit_label
                FROM parcelle_pm_droit d
                WHERE a.millesime = 2025 AND d.millesime = '2025' AND d.ordre_titulaire = 1
                  AND d.idu = a.idu AND d.siren IS NOT DISTINCT FROM a.siren""")).rowcount
        print(f"[2] millésime 2025 : droit renseigné sur {n25} parcelles")
        db.commit()
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        print(f"✗ ÉCHEC ({type(exc).__name__}: {exc}) — transaction annulée, table intacte ; sauvegarde {nom} conservée.")
        sys.exit(1)
    ap = _empreinte(db)
    print(f"APRÈS : {TABLE} {ap[0]} lignes, empreinte {ap[1]} ; par millésime {_par_millesime(db)}")
    q_ap = _q_v20(db)
    print(f"q_v20 : avant {q_av} · après {q_ap} → {'identique' if q_av == q_ap else 'ARRÊT : différent'}")
    print(f"[OK] retour arrière : --rollback --sauvegarde {nom} --confirme <identité>")


def rollback(db, args) -> None:
    _exige_confirme(db, args.confirme)
    nom = args.sauvegarde
    if not nom or not nom.startswith(BAK) or not db.execute(text("SELECT to_regclass(:t) IS NOT NULL"),
                                                            {"t": nom}).scalar():
        print("✗ --rollback REFUSÉ — sauvegarde inconnue (--lister-sauvegardes)."); sys.exit(2)
    bak_cols = [r[0] for r in db.execute(text(
        "SELECT column_name FROM information_schema.columns WHERE table_schema='public' AND table_name=:t "
        "ORDER BY ordinal_position"), {"t": nom}).all()]
    print(f"AVANT rollback : {_empreinte(db)}")
    for c in ("droit_code", "droit_label"):
        if c not in bak_cols:
            db.execute(text(f"ALTER TABLE {TABLE} DROP COLUMN IF EXISTS {c}"))
    db.execute(text(f"DELETE FROM {TABLE}"))
    cc = ", ".join(f'"{c}"' for c in bak_cols)
    db.execute(text(f'INSERT INTO {TABLE} ({cc}) SELECT {cc} FROM "{nom}"'))
    db.commit()
    ap, ref = _empreinte(db), _empreinte(db, nom)
    print(f"APRÈS rollback : {ap} · sauvegarde {ref} → {'IDENTIQUE' if ap == ref else 'DIFFÉRENT'}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True)
    ap.add_argument("--annees", default="2019-2024")
    ap.add_argument("--csv", action="append")
    ap.add_argument("--confirme")
    ap.add_argument("--sauvegarde")
    for f in ("--mesure", "--empreinte", "--lister-sauvegardes", "--go", "--rollback"):
        ap.add_argument(f, action="store_true")
    ap.add_argument("--purge-sauvegarde")
    args = ap.parse_args()
    lecture = args.mesure or args.empreinte or args.lister_sauvegardes
    eng = create_engine(args.db, connect_args={"options": "-c default_transaction_read_only=on"} if lecture else {})
    with Session(eng) as db:
        if args.empreinte:
            print(f"{_identite(db)} · {TABLE} {_empreinte(db)} · par millésime {_par_millesime(db)} · "
                  f"colonnes droit : {_colonnes_droit(db)} · q_v20 {_q_v20(db)}")
            return 0
        if args.lister_sauvegardes:
            for (t,) in db.execute(text("SELECT tablename FROM pg_tables WHERE tablename LIKE :p ORDER BY 1"),
                                   {"p": BAK + "%"}).all():
                print(t, _empreinte(db, t))
            return 0
        if args.mesure:
            print("\n".join(mesure(db, args)))
            return 0
        if args.go:
            go(db, args)
            return 0
        if args.rollback:
            rollback(db, args)
            return 0
        if args.purge_sauvegarde:
            _exige_confirme(db, args.confirme)
            if not args.purge_sauvegarde.startswith(BAK):
                print("✗ nom de sauvegarde invalide"); return 2
            db.execute(text(f'DROP TABLE IF EXISTS "{args.purge_sauvegarde}"'))
            db.commit()
            print(f"✓ {args.purge_sauvegarde} supprimée")
            return 0
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
