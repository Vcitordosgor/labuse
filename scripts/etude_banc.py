"""ETUDE-REPRISE — BANC de l'Étude de faisabilité contre des études d'architectes.

Rejoue, EN LECTURE SEULE, chaque terrain d'un fichier banc (JSON, HORS DÉPÔT : il porte les chiffres des
architectes et les requêtes) par le MÊME chemin que l'écran (`etudier_payload` + enrichissements de
`_worker_etude`, sans l'enregistrement de révision), et sort un tableau architecte / LABUSE / écart.

    PYTHONPATH=src python scripts/etude_banc.py [~/Desktop/etude-reprise/banc.json] \
        [--sortie FICHIER.md] [--public FICHIER.md] [--json FICHIER.json]

* `--sortie`  : tableau COMPLET (architecte + LABUSE + écart) — à garder hors dépôt.
* `--public`  : tableau SANS les chiffres des architectes (clé de terrain + résultats LABUSE) — versionnable.
* `--json`    : résultats LABUSE bruts par terrain/étude (comparaison avant/après).

Lecture seule garantie : toute connexion SQLAlchemy du processus pose `default_transaction_read_only = on`
(une écriture lèverait une erreur). Aucun cas particulier : le banc ne fait que rejouer des requêtes.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time


def _lecture_seule() -> None:
    from sqlalchemy import event
    from sqlalchemy.engine import Engine

    @event.listens_for(Engine, "connect")
    def _ro(dbapi_conn, _rec):  # noqa: ANN001
        cur = dbapi_conn.cursor()
        cur.execute("SET default_transaction_read_only = on")
        cur.close()
        dbapi_conn.commit()


def etudier(data: dict) -> dict:
    """Même calcul que `api.modules._worker_etude`, SANS `revisions.enregistrer` (lecture seule)."""
    from labuse.api.modules import (_attach_au_ouverture, _attach_contraintes_signalees,
                                    _attach_garde_fiche, _attach_zone_gabarit)
    from labuse.db import session_scope
    from labuse.implantation.service import etudier_payload
    idus = [str(i).strip() for i in (data.get("idus") or []) if str(i).strip()]
    with session_scope() as s:
        out = etudier_payload(s, data)
        _attach_au_ouverture(s, out, idus)
        _attach_contraintes_signalees(s, out, idus)
        _attach_zone_gabarit(s, out, idus)
        if not out.get("lotissement") and not out.get("hors_perimetre"):
            _attach_garde_fiche(s, out, idus)
        s.rollback()
    return out


def resumer(p: dict, mode: str) -> dict:
    """Chiffres comparables d'un payload : logements (ou lots) retenus, statut, niveaux, places, motif."""
    if p.get("hors_perimetre"):
        return {"logements": None, "statut": "refus", "motif": p.get("message") or p.get("verdict")}
    lot = p.get("lotissement")
    if lot:
        n = ((lot.get("tableau_lots") or {}).get("nombre"))
        return {"logements": n, "plan_initial": n, "statut": p.get("statut_global") or p.get("verdict"),
                "motif": lot.get("raison"), "unite": "lots"}
    if p.get("aucune_implantation"):
        return {"logements": 0, "plan_initial": 0, "statut": p.get("statut_global"), "motif": p.get("message")}
    vp = next((v for v in p.get("variantes") or [] if v.get("role") == "votre_programme" and not v.get("absente")), None)
    cap = (p.get("capacite_maximale") or {}).get("logements")
    dep = p.get("depassement") or {}
    if mode == "maximum":
        n = cap if cap is not None else ((vp or {}).get("resume") or {}).get("logements")
    else:
        n = dep.get("total_tiennent") if dep else ((vp or {}).get("resume") or {}).get("logements")
    st = (vp or {}).get("stationnement") or {}
    return {"logements": n, "plan_initial": ((vp or {}).get("resume") or {}).get("logements"), "capacite": cap, "statut": p.get("statut_global"),
            "niveaux": (vp or {}).get("niveaux_label"), "forme": (vp or {}).get("forme"),
            "places": st.get("places"), "places_imposees": st.get("places_imposees"),
            "motif": p.get("message") or None}


def _fmt(x) -> str:
    return "—" if x is None else str(x)


def tableau(resultats: list[dict], public: bool) -> str:
    if public:
        lignes = ["| Clé | Étude | Programme tenu ou capacité | Total au plan initial | Statut | Niveaux du plan | Places du plan |",
                  "|---|---|---|---|---|---|---|"]
    else:
        lignes = ["| Clé | Terrain | Étude | Architecte | Programme tenu ou capacité | Écart | Total au plan initial | Statut | Niveaux du plan | Places du plan | Motif |",
                  "|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in resultats:
        l_ = r["labuse"]
        motif = (l_.get("motif") or "").replace("|", "/")[:140]
        places = (f"{_fmt(l_.get('places'))}/{_fmt(l_.get('places_imposees'))}"
                  if l_.get("places") is not None else "—")
        if public:
            # pas de motif : il recopie le programme demandé (chiffres des architectes, hors dépôt).
            lignes.append(f"| {r['cle']} | {r['etude']} | {_fmt(l_.get('logements'))} | {_fmt(l_.get('plan_initial'))} | {_fmt(l_.get('statut'))} | "
                          f"{_fmt(l_.get('niveaux'))} | {places} |")
        else:
            a = r["architecte"].get("logements")
            n = l_.get("logements")
            ecart = (f"{n - a:+d}" if isinstance(a, int) and isinstance(n, int) else "—")
            lignes.append(f"| {r['cle']} | {r['nom']} | {r['etude']} | {_fmt(a)} | {_fmt(n)} | {ecart} | {_fmt(l_.get('plan_initial'))} | "
                          f"{_fmt(l_.get('statut'))} | {_fmt(l_.get('niveaux'))} | {places} | {motif} |")
    return "\n".join(lignes) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("banc", nargs="?", default=os.path.expanduser("~/Desktop/etude-reprise/banc.json"))
    ap.add_argument("--sortie")
    ap.add_argument("--public")
    ap.add_argument("--json")
    ap.add_argument("--seul", action="append", help="ne rejouer que ces clés (répétable)")
    ap.add_argument("--depuis", help="ne rien recalculer : relire les résultats LABUSE d'un --json antérieur")
    a = ap.parse_args(argv)
    banc = json.load(open(a.banc))
    resultats = []
    deja = {(r["cle"], r["etude"]): r["labuse"] for r in json.load(open(a.depuis))} if a.depuis else None
    if deja is None:
        _lecture_seule()
    for t in banc["terrains"]:
        if a.seul and t["cle"] not in a.seul:
            continue
        for etude, req in t["etudes"].items():
            t0 = time.time()
            if deja is not None:
                if (t["cle"], etude) not in deja:
                    continue
                archi = {**(t.get("architecte") or {}), **((t.get("architecte_par_etude") or {}).get(etude) or {})}
                resultats.append({"cle": t["cle"], "nom": t["nom"], "groupe": t.get("groupe"), "etude": etude,
                                  "architecte": archi, "labuse": deja[(t["cle"], etude)]})
                continue
            try:
                p = etudier(req)
                res = resumer(p, "maximum" if etude == "maximum" else "programme")
            except ValueError as exc:
                res = {"logements": None, "statut": "refus (400)", "motif": str(exc)}
            res["duree_s"] = round(time.time() - t0, 1)
            archi = {**(t.get("architecte") or {}), **((t.get("architecte_par_etude") or {}).get(etude) or {})}
            resultats.append({"cle": t["cle"], "nom": t["nom"], "groupe": t.get("groupe"), "etude": etude,
                              "architecte": archi, "labuse": res})
            print(f"{t['cle']:5} {etude:15} → {_fmt(res.get('logements')):>4}  {res.get('statut')}  "
                  f"({res['duree_s']} s)", file=sys.stderr, flush=True)
    if a.sortie:
        with open(a.sortie, "w") as f:
            f.write(tableau(resultats, public=False))
    if a.public:
        with open(a.public, "w") as f:
            f.write(tableau(resultats, public=True))
    if a.json:
        with open(a.json, "w") as f:
            json.dump([{k: v for k, v in r.items() if k != "architecte"} for r in resultats], f,
                      ensure_ascii=False, indent=1)
    if not (a.sortie or a.public):
        sys.stdout.write(tableau(resultats, public=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
