"""Contrôle prospectif conditionnel à la surface, y compris les premières ventes connues.

geler DOSSIER --archive EXTRAIT_2024 ; noter DOSSIER --archive EXTRAIT_2024.
Le dossier contient le manifeste et les résultats du banc de calibration. Le prix signé
ne circule que dans la notation finale. L'opération de gel crée un fichier exclusif.
"""
import argparse
import hashlib
import json
import platform
from datetime import date
from pathlib import Path

import numpy as np
import sklearn
from threadpoolctl import threadpool_limits

import calibration_maisons as banc
from labuse.pige import modele_maison


def empreintes(archive, dossier):
    return {
        "archive": banc.empreinte(archive),
        "attributs": banc.donnees()["empreinte"],
        "moteur": banc.empreinte(Path(modele_maison.__file__)),
        "banc": banc.empreinte(Path(banc.__file__)),
        "controle": banc.empreinte(Path(__file__)),
        "calibration": banc.empreinte(dossier / "resultats.json"),
        "python": platform.python_version(), "numpy": np.__version__, "sklearn": sklearn.__version__,
    }


def calculer(descriptions, hist, data, calibration):
    """Entrées = identifiant de l'observation, parcelle et surface. Toutes les valeurs sont au jour du gel."""
    sujets = []
    for mid, idu, surface in descriptions:
        if idu in data["index"] and surface is not None and surface >= 20:
            sujets.append(dict(mid=mid, idu=idu, surface=surface, jour=banc.GEL,
                               mode="declaree", antecedent=banc.precedent(hist, idu, banc.GEL)))
    with threadpool_limits(limits=1):
        estimations = banc.estimer(data, hist, sujets)
    banc.bandes(estimations, calibration)
    return {r["mid"]: {k: r[k] for k in ("idu", "surface", "ancre", "reference", "candidat",
                                           "bas50", "haut50", "bas75", "haut75")} for r in estimations}


def controle(commande, dossier, archive):
    identite = empreintes(archive, dossier)
    manifeste = json.loads((dossier / "manifeste.json").read_text())
    for cle, source in [("archive", "archive_sha256"), ("attributs", "attributs_sha256"), ("banc", "script_sha256")]:
        if identite[cle] != manifeste[source]:
            raise ValueError(f"Source différente du premier gel · {cle}")
    fichier = dossier / "gel-a-surface-fournie.json"
    if commande == "noter":
        gel = json.loads(fichier.read_text())
        if gel["versions"] != identite:
            raise ValueError("Le calcul ou les données diffèrent du gel à surface fournie")
    data = banc.donnees()
    hist = banc.charger_archive(archive)
    cal = json.loads((dossier / "resultats.json").read_text())["calibration"]
    # Témoins distribués dans les quatre plis, y compris au-delà des maisons ayant un antécédent.
    # Leur prix n'entre jamais dans la décision de retenir ou rejeter une future vente.
    temoins = [(f"temoin-{i}", str(idu), float((50, 80, 110, 150)[i % 4]))
               for i, idu in enumerate(data["parcelles"][::4093])]
    obs = calculer(temoins, hist, data, cal)
    signature = hashlib.sha256(json.dumps(obs, sort_keys=True).encode()).hexdigest()
    if commande == "geler":
        with fichier.open("x") as flux:
            json.dump(dict(au=str(banc.GEL), debut=manifeste["debut_inclus"], fin=manifeste["fin_incluse"],
                           versions=identite, n_temoins=len(obs), temoins_sha256=signature), flux, indent=2)
        return {"temoins": len(obs), "calcul_fige_le": str(banc.GEL)}
    if gel["temoins_sha256"] != signature:
        raise ValueError("Les prix témoins diffèrent du gel")

    ventes = banc.actes(date.fromisoformat(gel["debut"]), date.fromisoformat(gel["fin"]))
    simples = [v for v in ventes if banc.simple(v)]
    prix = calculer([(v["mid"], v["idu"], v["surface"]) for v in simples], hist, data, cal)
    notes = [dict(prix[v["mid"]], reel=float(v["reel"])) for v in simples if v["mid"] in prix]
    return {"signatures_disponibles": len(ventes), "actes_simples": len(simples),
            "couverture_tous_actes_pct": round(100 * len(notes) / len(ventes), 2) if ventes else None,
            "surface": "Surface réelle bâtie de l'acte, utilisée comme approximation d'une surface fournie",
            "ensemble": banc.bilan(notes), "sans_ancre": banc.bilan([r for r in notes if not r["ancre"]]),
            "avec_ancre": banc.bilan([r for r in notes if r["ancre"]])}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("commande", choices=("geler", "noter"))
    parser.add_argument("dossier", type=Path)
    parser.add_argument("--archive", required=True, type=Path)
    args = parser.parse_args()
    print(json.dumps(controle(args.commande, args.dossier, args.archive), indent=2, ensure_ascii=False))
