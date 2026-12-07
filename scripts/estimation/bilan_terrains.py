"""Comparer sur les mêmes actes les sorties JSON de banc_terrains.py, par année."""

import argparse
import json
from collections import defaultdict
from pathlib import Path

import numpy as np


def stats(lignes, nom):
    prix = np.array([r["reel"] for r in lignes])
    ecarts = np.array([r[nom] for r in lignes]) - prix
    pct = 100 * ecarts / prix
    return {
        "n": len(lignes),
        "erreur_mediane_pct": round(float(np.median(abs(pct))), 2),
        "erreur_mediane_eur": round(float(np.median(abs(ecarts))), 2),
        "biais_median_pct": round(float(np.median(pct)), 2),
        "a_20_pct": int(np.sum(np.abs(ecarts) <= prix * 0.2)),
        "q90_erreur_pct": round(float(np.percentile(abs(pct), 90)), 2),
    }


def intervalle_par_commune(paires):
    # Tirer les communes avec remise pour garder ensemble leurs transactions.
    groupes = defaultdict(list)
    for r in paires:
        groupes[r["idu"][:5]].append([100 * abs(r[m] - r["reel"]) / r["reel"] for m in ("secteur", "miroir")])
    valeurs = [np.array(x) for x in groupes.values()]
    rng = np.random.default_rng(974)
    differences = []
    for tirage in rng.integers(len(valeurs), size=(5000, len(valeurs))):
        e = np.median(np.concatenate([valeurs[i] for i in tirage]), axis=0)
        differences.append(e[0] - e[1])
    return {
        "communes": len(valeurs),
        "gain_points_intervalle_95": np.percentile(differences, [2.5, 97.5]).round(2).tolist(),
    }


def rapport(bancs):
    rows = [r for f in bancs for r in f["predictions"]]
    if len({r["mid"] for r in rows}) != len(rows):
        raise ValueError("Plusieurs périodes contiennent le même acte")
    paires = [r for r in rows if r["miroir"] is not None and r["secteur"] is not None]
    variantes = list(bancs[0]["support_commun"])
    commun = [r for r in rows if all(r[n] is not None for n in variantes)]
    couverture = {n: sum(r[n] is not None for r in rows) for n in variantes}
    return {
        "cibles": sum(b["cibles"] for b in bancs),
        "sans_parcelle_archivee": sum(b["parcelles_cibles_absentes"] for b in bancs),
        "couverture": couverture,
        "memes_ventes": {n: stats(paires, n) for n in ("secteur", "miroir", "moyenne_deux", "miroir_dispersion")},
        "incertitude": intervalle_par_commune(paires),
        "tous_criteres_memes_ventes": {n: stats(commun, n) for n in variantes},
        "periodes": {b["debut"]: b["paires_reference_miroir"] for b in bancs},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bancs", type=Path, nargs="+")
    args = parser.parse_args()
    groupes = defaultdict(list)
    for path in sorted(args.bancs):
        banc = json.loads(path.read_text())
        groupes[banc["debut"][:4]].append(banc)
    print(json.dumps({an: rapport(bancs) for an, bancs in groupes.items()}, indent=2))
