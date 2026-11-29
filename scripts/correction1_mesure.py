#!/usr/bin/env python
"""CORRECTION-1 — LOT 3 : mesure AVANT / APRÈS, en LECTURE SEULE STRICTE.

La base `labuse` n'est JAMAIS écrite : connexion `default_transaction_read_only=on` (toute écriture,
même une table temporaire, lèverait une erreur). L'état APRÈS est SIMULÉ en mémoire à partir des
fichiers DGFiP officiels « parcelles des personnes morales » 2025 et 2026, lus par la fonction PURE
`pm_droits.parse_droits` (la même que le chargement), et de la règle UNIQUE du propriétaire servi
(`pm_droits.FAMILLE_PROPRIETE`, principal = propriétaire d'abord).

Usage (depuis la racine du worktree, PYTHONPATH=src) :
    python scripts/correction1_mesure.py --mesure [--csv-2025 F] [--csv-2026 F]
        → docs/audit-2026-11/correction-1/*.csv + RESUME.md (+ garde-fou q_v20)
    python scripts/correction1_mesure.py --bilans SORTIE.json
        → bilans servis (compute_bilan_servi) des témoins + 200 parcelles U/AU (graine "correction-1")
    python scripts/correction1_mesure.py --comparer-bilans A.json B.json
        → ARRÊT (code 3) si un seul chiffre diffère
Sans --csv-*, les fichiers sont téléchargés par les fonctions officielles (cache /tmp).
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

URL = "postgresql+psycopg://openclaw@localhost:5432/labuse"
SORTIE = Path("docs/audit-2026-11/correction-1")
TEMOINS = ["97415000HM0085", "97411000BX0085", "97411000CH0073", "97412000BK0403", "97410000BD0026",
           "97419000AH0185", "97422000BV1174", "97415000AZ0083", "97416000IB0065", "97406000AE0045",
           "97411000DP0355", "97411000DP0361", "97411000BH0104", "97411000BL0193"]
Q_V20_REF = (433229, -444371845711)   # relevé du 29/11/2026


def moteur(url: str):
    return create_engine(url, connect_args={"options": "-c default_transaction_read_only=on"})


def empreinte_q_v20(db) -> tuple[int, int]:
    n, h = db.execute(text(
        "SELECT count(*), coalesce(sum(hashtext(row(parcelle_id,p_raw,percentile,rang,tier)::text)::bigint),0) "
        "FROM parcel_p_score_v2 WHERE run_id = 'q_v20'")).one()
    return int(n), int(h)


# ─────────────────────────── état APRÈS (simulé) ───────────────────────────
def proprietaire(lst: list[dict] | None):
    from labuse.ingestion.pm_droits import FAMILLE_PROPRIETE
    if not lst:
        return None
    return next((t for t in lst if t["droit_code"] in FAMILLE_PROPRIETE), None)


def charger_csv(args):
    from labuse.ingestion import pm_droits, pm_millesimes
    c25 = args.csv_2025 or pm_millesimes.fetch_974_csv(2025)
    c26 = args.csv_2026 or pm_droits.fetch_974_csv()
    return pm_droits.parse_droits(c25), pm_droits.parse_droits(c26)


def ecrire_csv(nom: str, entetes: list[str], lignes: list[list]) -> None:
    with (SORTIE / nom).open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(entetes)
        w.writerows(lignes)


# ─────────────────────────── blocs simulés ───────────────────────────
def blocs_apres(db, proprio_par_idu: dict[str, dict]) -> dict[str, dict]:
    """Blocs (≥ 2 parcelles contiguës à 0,5 m, même SIREN PROPRIÉTAIRE) — même règle que
    `blocs.compute_blocs`, sans table temporaire (lecture seule) : adjacence par l'index GIST."""
    from labuse.assemblage import ADJ_BUFFER_M
    from labuse.proprietaire_type import public_ou_parapublic
    idus = [i for i, t in proprio_par_idu.items() if t.get("siren")]
    sirens = [proprio_par_idu[i]["siren"] for i in idus]
    present = {r[0] for r in db.execute(text("SELECT idu FROM parcels WHERE idu = ANY(:i)"), {"i": idus})}
    # SPATIAL D'ABORD (index GIST, LATERAL par parcelle), par paquets : une jointure « même SIREN »
    # en premier fait exploser les paires des gros propriétaires (État, SIDR…) et remplit le disque
    # de fichiers temporaires (constaté le 29/11/2026). Le filtre « même SIREN » se fait ici, en mémoire.
    siren_de = dict(zip(idus, sirens))
    aretes = []
    for i in range(0, len(idus), 5000):
        lot = idus[i:i + 5000]
        for a, b in db.execute(text(
                """SELECT pa.idu, nb.idu FROM parcels pa
                   CROSS JOIN LATERAL (
                     SELECT pb.idu FROM parcels pb
                     WHERE pb.geom_2975 && ST_Expand(pa.geom_2975, :buf)
                       AND pb.idu > pa.idu AND ST_DWithin(pa.geom_2975, pb.geom_2975, :buf)) nb
                   WHERE pa.idu = ANY(:lot)"""), {"lot": lot, "buf": ADJ_BUFFER_M}).all():
            if b in siren_de and siren_de[b] == siren_de[a]:
                aretes.append((a, b))
    parent = {i: i for i in idus if i in present}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for a, b in aretes:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb
    comps: dict[str, list[str]] = defaultdict(list)
    for i in parent:
        comps[find(i)].append(i)
    out = {}
    for membres in comps.values():
        if len(membres) < 2:
            continue
        t = proprio_par_idu[membres[0]]
        cle = f"{t['siren']}:{min(membres)}"
        out[cle] = {"siren": t["siren"], "denomination": t["denomination"], "membres": set(membres),
                    "is_public": public_ou_parapublic(t.get("groupe"), t.get("forme"), t.get("denomination"))}
    return out


def blocs_avant(db) -> dict[str, dict]:
    tete = {r["id"]: dict(r) for r in db.execute(text(
        "SELECT id, bloc_key, siren, denomination, is_public FROM parcel_blocs")).mappings()}
    membres: dict[int, set] = defaultdict(set)
    for bid, idu in db.execute(text("SELECT bloc_id, idu FROM parcel_bloc_membres")).all():
        membres[bid].add(idu)
    return {t["bloc_key"]: {**t, "membres": membres[i]} for i, t in tete.items()}


# ─────────────────────────── mesure ───────────────────────────
def mesure(args) -> int:
    SORTIE.mkdir(parents=True, exist_ok=True)
    d25, d26 = charger_csv(args)
    eng = moteur(args.db)
    with Session(eng) as db:
        assert db.execute(text("SHOW default_transaction_read_only")).scalar() == "on"
        q_av = empreinte_q_v20(db)
        servi = {r["idu"]: dict(r) for r in db.execute(text(
            "SELECT idu, siren, denomination, groupe, forme_juridique AS forme FROM parcelle_personne_morale"
        )).mappings()}
        bati = {r[0] for r in db.execute(text("SELECT idu FROM parcel_filtre_bati"))}
        cadastre = {r[0] for r in db.execute(text("SELECT idu FROM parcels"))}

        # 1 — nom affiché « propriétaire » par parcelle
        causes = Counter()
        lignes_par = []
        regle_2025 = Counter()
        for idu in sorted(set(servi) | set(d26)):
            av = servi.get(idu)
            p26 = proprietaire(d26.get(idu))
            p25 = proprietaire(d25.get(idu))
            tit26 = {t["siren"]: t["droit_code"] for t in d26.get(idu, [])}
            tit25 = {t["siren"]: t["droit_code"] for t in d25.get(idu, [])}
            from labuse.ingestion.pm_droits import FAMILLE_PROPRIETE as _FAM
            if av and p25 is not None and av["siren"] != p25["siren"]:
                regle_2025["gerant_ou_autre_remplace_par_proprietaire" if tit25.get(av["siren"]) not in _FAM
                           else "coproprietaire_reordonne"] += 1
            elif av and p25 is None and idu in d25:
                regle_2025["titulaire_non_proprietaire_2025"] += 1
            if av and p26 and av["siren"] == p26["siren"]:
                cause = "inchange"
            elif av and p26 and av["siren"] in tit26 and tit26[av["siren"]] in _FAM:
                cause = "coproprietaire_reordonne"             # deux propriétaires PM : l'autre est servi
            elif av and p26 and av["siren"] in tit26:
                cause = "proprietaire_corrige_regle"          # le titulaire servi est un gérant/emphytéote…
            elif av and p26:
                cause = "cession_2026"                         # le titulaire servi a disparu du fichier
            elif av and idu in d26:
                cause = "devient_titulaire_non_proprietaire"   # plus aucun propriétaire PM au fichier
            elif av:
                cause = "sort_du_fichier_2026"
            elif p26:
                cause = "nouvelle_pm_2026"
            else:
                cause = "nouveau_titulaire_non_proprietaire"
            causes[cause] += 1
            if cause != "inchange":
                tnp = (d26.get(idu) or [{}])[0] if p26 is None and idu in d26 else {}
                lignes_par.append([idu, (av or {}).get("siren"), (av or {}).get("denomination"),
                                   (p26 or {}).get("siren"), (p26 or {}).get("denomination"),
                                   (p26 or {}).get("droit_code"), tnp.get("denomination"),
                                   tnp.get("droit_label"), cause, idu in cadastre])
        ecrire_csv("parcelles_proprietaire_avant_apres.csv",
                   ["idu", "avant_siren", "avant_nom", "apres_siren", "apres_nom", "apres_droit",
                    "titulaire_non_proprietaire", "droit_titulaire", "cause", "au_cadastre"], lignes_par)

        # 2 — Blocs
        proprio26 = {i: {**p, "forme": p["forme"]} for i, lst in d26.items() if (p := proprietaire(lst))}
        b_av = blocs_avant(db)
        b_ap = blocs_apres(db, proprio26)
        par_membres_av = {frozenset(b["membres"]): k for k, b in b_av.items()}
        par_membres_ap = {frozenset(b["membres"]): k for k, b in b_ap.items()}
        bl = Counter()
        lignes_bl = []
        for k, b in b_av.items():
            m = frozenset(b["membres"])
            if m in par_membres_ap:
                k2 = par_membres_ap[m]
                if b_ap[k2]["siren"] != b["siren"]:
                    bl["tete_changee"] += 1
                    lignes_bl.append([k, b["denomination"], len(m), "tete_changee", b_ap[k2]["denomination"]])
                else:
                    bl["inchange"] += 1
                if bool(b["is_public"]) != bool(b_ap[k2]["is_public"]):
                    bl["bascule_public_parapublic"] += 1
            else:
                bl["disparu_ou_recompose"] += 1
                lignes_bl.append([k, b["denomination"], len(m), "disparu_ou_recompose", ""])
        for k, b in b_ap.items():
            if frozenset(b["membres"]) not in par_membres_av:
                bl["nouveau"] += 1
                lignes_bl.append([k, b["denomination"], len(b["membres"]), "nouveau", ""])
        prives_av = sum(1 for b in b_av.values() if not b["is_public"])
        prives_ap = sum(1 for b in b_ap.values() if not b["is_public"])
        ecrire_csv("blocs_avant_apres.csv", ["bloc_key_avant_ou_apres", "denomination", "n_parcelles",
                                             "effet", "nouvelle_tete"], lignes_bl)

        # 3 — Successions (liste servie aujourd'hui → lignes retirées après)
        from labuse.api.modules import _calcul_successions
        items, off = [], 0
        while True:
            out = _calcul_successions(db, None, 0, 500, off)
            items += out["items"]
            off += 500
            if off >= out["total"]:
                break
        retirees = []
        for it in items:
            s = (it.get("proprio") or {}).get("siren")
            p = proprio26.get(it["idu"])
            if not p or p["siren"] != s:
                tit = {t["siren"]: t["droit_label"] for t in d26.get(it["idu"], [])}
                retirees.append([it["idu"], s, (it.get("proprio") or {}).get("denomination"),
                                 tit.get(s, "absent du fichier 2026")])
        ecrire_csv("successions_retirees.csv", ["idu", "siren", "societe", "droit_2026"], retirees)

        # 4 — Courrier (parcelles personnes morales) : destinataire nominatif avant / après
        co = Counter()
        lignes_co = []
        for idu in sorted(set(servi) | set(d26)):
            if idu not in cadastre:
                continue
            av = servi.get(idu)
            p = proprio26.get(idu)
            avant = f"PM:{av['siren']}" if av else ("occupant" if idu in bati else "bloque")
            apres = f"PM:{p['siren']}" if p else ("occupant" if idu in bati else "bloque")
            if avant == apres:
                co["inchange"] += 1
                continue
            effet = ("destinataire_change" if avant.startswith("PM") and apres.startswith("PM")
                     else f"{avant.split(':')[0]}->{apres.split(':')[0]}")
            co[effet] += 1
            lignes_co.append([idu, (av or {}).get("denomination"), (p or {}).get("denomination"), effet])
        ecrire_csv("courrier_avant_apres.csv", ["idu", "destinataire_avant", "destinataire_apres", "effet"],
                   lignes_co)

        q_ap = empreinte_q_v20(db)

    # 5 — résumé
    arret = q_av != q_ap
    r = [f"# CORRECTION-1 — mesure AVANT / APRÈS (lecture seule) — {dt.datetime.now():%d/%m/%Y %H:%M}", "",
         "Base `labuse` lue en `default_transaction_read_only=on` ; état APRÈS simulé à partir des fichiers "
         "DGFiP officiels 2025 et 2026 (`pm_droits.parse_droits`) et de la règle unique du propriétaire servi.", "",
         "## Garde-fou classement servi q_v20", "",
         f"- avant : {q_av[0]} lignes, somme {q_av[1]} ; après : {q_ap[0]} lignes, somme {q_ap[1]}",
         f"- référence du 29/11/2026 : {Q_V20_REF[0]} / {Q_V20_REF[1]} → "
         + ("**identique**" if q_av == Q_V20_REF else "**différente de la référence** (à expliquer)"),
         f"- {'**ARRÊT : q_v20 a bougé pendant la mesure**' if arret else 'inchangé pendant la mesure'}", "",
         "## 1. Nom affiché comme propriétaire (fiche, Courrier, Copilote…)", "",
         "| Cause | Parcelles |", "|---|---|"]
    r += [f"| {k} | {v} |" for k, v in causes.most_common()]
    r += ["", "Effet de la **seule règle** (fichier 2025, sans changement de millésime) :", ""]
    r += [f"- {k} : {v}" for k, v in regle_2025.most_common()]
    r += ["", "## 2. Blocs fonciers", "", "| Effet | Blocs |", "|---|---|"]
    r += [f"| {k} | {v} |" for k, v in bl.most_common()]
    r += ["", f"- blocs avant : {len(b_av)} (dont {prives_av} servis par défaut, non publics) ; "
          f"après : {len(b_ap)} (dont {prives_ap} servis par défaut — SEM et bailleurs sociaux masqués)"]
    r += ["", "## 3. Successions à venir", "",
          f"- lignes servies aujourd'hui : {len(items)} ; retirées après bascule : **{len(retirees)}** "
          "(société non propriétaire en 2026, ou parcelle cédée)"]
    r += ["", "## 4. Courrier (parcelles avec personne morale)", "", "| Effet | Parcelles |", "|---|---|"]
    r += [f"| {k} | {v} |" for k, v in co.most_common()]
    r += ["", "Détail : `parcelles_proprietaire_avant_apres.csv`, `blocs_avant_apres.csv`, "
          "`successions_retirees.csv`, `courrier_avant_apres.csv`."]
    (SORTIE / "RESUME.md").write_text("\n".join(r) + "\n", encoding="utf-8")
    print("\n".join(r))
    return 3 if arret else 0


# ─────────────────────────── effet du SEUL millésime 2026 (règle nouvelle des deux côtés) ───────────────────────────
def _effet_millesime(url: str, d25: dict, d26: dict) -> dict:
    """Compare la règle CORRECTION-1 appliquée au fichier 2025 et au fichier 2026. La base `url` (lecture
    seule) ne sert qu'à la géométrie (blocs), au bâti (Courrier) et à la liste Successions servie."""
    p25 = {i: p for i, l in d25.items() if (p := proprietaire(l))}
    p26 = {i: p for i, l in d26.items() if (p := proprietaire(l))}
    eng = moteur(url)
    with Session(eng) as db:
        assert db.execute(text("SHOW default_transaction_read_only")).scalar() == "on"
        q_av = empreinte_q_v20(db) if db.execute(text(
            "SELECT to_regclass('parcel_p_score_v2') IS NOT NULL")).scalar() else None
        n_parcels = db.execute(text("SELECT count(*) FROM parcels")).scalar()
        cadastre = {r[0] for r in db.execute(text("SELECT idu FROM parcels"))}
        bati = ({r[0] for r in db.execute(text("SELECT idu FROM parcel_filtre_bati"))}
                if db.execute(text("SELECT to_regclass('parcel_filtre_bati') IS NOT NULL")).scalar() else None)
        # 1 — propriétaire affiché (île entière : ne dépend que des fichiers)
        pr = Counter()
        for idu in set(d25) | set(d26):
            a, b = p25.get(idu), p26.get(idu)
            if a and b:
                pr["meme_proprietaire" if a["siren"] == b["siren"] else "proprietaire_change"] += 1
            elif a and not b:
                pr["perd_son_proprietaire_PM (cédée à un particulier ou titulaire seul)"] += 1
            elif b and not a:
                pr["gagne_un_proprietaire_PM"] += 1
            else:
                pr["sans_proprietaire_PM_les_deux_annees"] += 1
        # 2 — blocs (même règle, même géométrie)
        b25, b26 = blocs_apres(db, p25), blocs_apres(db, p26)
        m25 = {frozenset(b["membres"]): b for b in b25.values()}
        m26 = {frozenset(b["membres"]): b for b in b26.values()}
        bl = Counter()
        for m, b in m25.items():
            if m in m26:
                bl["inchange" if m26[m]["siren"] == b["siren"] else "tete_changee"] += 1
            else:
                bl["disparu_ou_recompose"] += 1
        bl["nouveau"] = sum(1 for m in m26 if m not in m25)
        # 3 — Successions servies : lignes gardées avec la règle 2025 puis 2026
        from labuse.api.modules import _calcul_successions
        items, off = [], 0
        try:
            while True:
                out = _calcul_successions(db, None, 0, 500, off)
                items += out["items"]
                off += 500
                if off >= out["total"]:
                    break
        except Exception:  # noqa: BLE001 — base d'essai incomplète
            db.rollback()
        def garde(p, it):
            q = p.get(it["idu"])
            return bool(q) and q["siren"] == (it.get("proprio") or {}).get("siren")
        k25 = {it["idu"] for it in items if garde(p25, it)}
        k26 = {it["idu"] for it in items if garde(p26, it)}
        # 4 — Courrier : destinataire (PM nominatif / occupant / bloqué)
        co = Counter()
        for idu in (set(d25) | set(d26)) & cadastre:
            def dest(p):
                if p.get(idu):
                    return "PM:" + p[idu]["siren"]
                if bati is None:
                    return "non_nominatif"
                return "occupant" if idu in bati else "bloque"
            a, b = dest(p25), dest(p26)
            if a == b:
                co["inchange"] += 1
            elif a.startswith("PM") and b.startswith("PM"):
                co["destinataire_change"] += 1
            else:
                co[f"{a.split(':')[0]}->{b.split(':')[0]}"] += 1
        q_ap = empreinte_q_v20(db) if q_av else None
    return {"n_parcels": n_parcels, "bati": bati is not None, "pr": pr, "bl": bl, "n_b25": len(b25),
            "n_b26": len(b26), "succ": (len(items), len(k25), len(k26), len(k25 - k26)), "co": co,
            "q": (q_av, q_ap)}


def millesime_seul(args) -> int:
    d25, d26 = charger_csv(args)
    r = ["", "## 6. Effet du SEUL millésime 2026 (règle CORRECTION-1 des deux côtés)", "",
         f"Mesure du {dt.datetime.now():%d/%m/%Y %H:%M}. Règle nouvelle appliquée au fichier DGFiP 2025 ET au "
         "fichier 2026 : seules les différences dues au millésime restent. Aucune écriture (lecture seule)."]
    arret = False
    for titre, url in (("labuse_scanfix (base d'essai)", args.db_essai), ("île entière (labuse, lecture seule)", args.db)):
        m = _effet_millesime(url, d25, d26)
        if m["q"][0] and m["q"][0] != m["q"][1]:
            arret = True
        r += ["", f"### {titre} — {m['n_parcels']} parcelles au cadastre de la base", ""]
        r += ["**Propriétaire affiché** (ne dépend que des fichiers DGFiP, donc identique sur les deux bases) :", "",
              "| Effet 2025 → 2026 | Parcelles |", "|---|---|"]
        r += [f"| {k} | {v} |" for k, v in m["pr"].most_common()]
        r += ["", f"**Blocs** (géométrie de la base) : {m['n_b25']} blocs avec 2025 → {m['n_b26']} avec 2026", "",
              "| Effet | Blocs |", "|---|---|"]
        r += [f"| {k} | {v} |" for k, v in m["bl"].most_common()]
        n, k25, k26, retire = m["succ"]
        r += ["", f"**Successions** (liste servie de la base : {n} lignes) : gardées {k25} avec 2025, {k26} avec 2026 "
              f"→ **{retire} lignes retirées par le seul millésime**" + (" (liste vide sur cette base)" if n == 0 else "")]
        r += ["", "**Courrier** (destinataire par parcelle au cadastre de la base"
              + ("" if m["bati"] else " ; table du bâti absente : « non_nominatif » = occupant ou bloqué") + ") :", "",
              "| Effet | Parcelles |", "|---|---|"]
        r += [f"| {k} | {v} |" for k, v in m["co"].most_common()]
        if m["q"][0]:
            r += ["", f"q_v20 : {m['q'][0]} avant, {m['q'][1]} après la mesure"]
    with (SORTIE / "RESUME.md").open("a", encoding="utf-8") as f:
        f.write("\n".join(r) + "\n")
    print("\n".join(r))
    return 3 if arret else 0


# ─────────────────────────── bilans ───────────────────────────
def bilans(args) -> int:
    from labuse.faisabilite.bilan import compute_bilan_servi
    eng = moteur(args.db)
    with Session(eng) as db:
        pool = [r[0] for r in db.execute(text(
            "SELECT p.idu FROM parcels p JOIN parcel_zone_plu z ON z.idu = p.idu "
            "WHERE z.zone_fam IN ('U','AU') AND p.surface_m2 BETWEEN 300 AND 5000 ORDER BY p.idu"))]
        random.seed("correction-1")
        idus = TEMOINS + random.sample(pool, args.n_bilans)
        ids = dict(db.execute(text("SELECT idu, id FROM parcels WHERE idu = ANY(:i)"), {"i": idus}).all())
        out = {}
        for idu in idus:
            if idu not in ids:
                out[idu] = "absente"
                continue
            try:
                b, info = compute_bilan_servi(db, ids[idu])
                out[idu] = json.loads(json.dumps({"bilan": b, "info": info},
                                                 default=lambda o: getattr(o, "__dict__", str(o))))
            except Exception as exc:  # noqa: BLE001 — consigné, comparé tel quel
                db.rollback()
                out[idu] = f"erreur: {type(exc).__name__}: {exc}"
    Path(args.bilans).write_text(json.dumps(out, ensure_ascii=False, sort_keys=True, indent=1), encoding="utf-8")
    print(f"{len(out)} bilans → {args.bilans}")
    return 0


def comparer_bilans(a: str, b: str) -> int:
    A, B = json.loads(Path(a).read_text()), json.loads(Path(b).read_text())
    diff = [k for k in sorted(set(A) | set(B)) if A.get(k) != B.get(k)]
    print(f"{len(set(A) | set(B))} parcelles comparées ; {len(diff)} bilan(s) différent(s)")
    for k in diff[:20]:
        print("  ≠", k)
    return 3 if diff else 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=URL)
    ap.add_argument("--csv-2025")
    ap.add_argument("--csv-2026")
    ap.add_argument("--mesure", action="store_true")
    ap.add_argument("--bilans")
    ap.add_argument("--n-bilans", type=int, default=200)
    ap.add_argument("--comparer-bilans", nargs=2)
    ap.add_argument("--millesime-seul", action="store_true")
    ap.add_argument("--db-essai", default="postgresql+psycopg://openclaw@localhost:5432/labuse_scanfix")
    args = ap.parse_args()
    if args.millesime_seul:
        return millesime_seul(args)
    if args.comparer_bilans:
        return comparer_bilans(*args.comparer_bilans)
    if args.bilans:
        return bilans(args)
    if args.mesure:
        return mesure(args)
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
