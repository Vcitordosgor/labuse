"""Rejeu et gel prospectif des maisons. Commande hors ligne applicative, base en lecture seule."""
import argparse
import csv
import hashlib
import json
import math
import zlib
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

import numpy as np
import psycopg
from psycopg.rows import dict_row
from threadpoolctl import threadpool_limits

from labuse.pige.modele_maison import apprendre, donnees

GEL = date(2026, 12, 12)
FIN = date(2027, 12, 12)
DEBUT_TEST = date(2026, 1, 1)
FIN_TEST = date(2026, 6, 30)
MODES = ("declaree", "historique")

# Filtrer les dates après le regroupement garantit que tout le périmètre de l'acte est pris en compte.
SQL = """
WITH actes AS (
  SELECT id_mutation AS mid, min(id_parcelle) AS idu, min(date_mutation) AS jour,
    max(valeur_fonciere) AS reel, count(DISTINCT id_parcelle) AS parcelles,
    count(*) FILTER (WHERE type_local IN ('Maison','Appartement')) AS logements,
    count(*) FILTER (WHERE type_local NOT IN ('Maison','Appartement','Dépendance')) AS autres,
    max(surface_reelle_bati) FILTER (WHERE type_local='Maison') AS surface
  FROM dvf_mutations_parcelle GROUP BY id_mutation
  HAVING bool_or(type_local='Maison') AND bool_and(nature_mutation IN ('Vente','Vente terrain à bâtir'))
)
SELECT * FROM actes WHERE jour BETWEEN %s AND %s ORDER BY jour, mid
"""


def actes(debut, fin):
    with psycopg.connect(dbname="labuse", row_factory=dict_row,
                         options="-c default_transaction_read_only=on -c statement_timeout=30000") as db:
        return db.execute(SQL, (debut, fin)).fetchall()


def simple(r):
    return r["idu"] and r["parcelles"] == r["logements"] == 1 and not r["autres"] and (r["reel"] or 0) > 0


def pli(idu):
    return zlib.crc32(idu.encode("ascii")) % 4


def charger_archive(fichier):
    historique = defaultdict(list)
    with fichier.open(newline="") as flux:
        for r in csv.DictReader(flux):
            jour = date.fromisoformat(r["date_transaction"])
            if jour > date(2024, 6, 30):
                raise ValueError("Cette édition dépasse la date de clôture de l'archive")
            surface, prix = float(r["surface_habitable"] or 0), float(r["prix"] or 0)
            valide = (r["type_batiment"] == "Maison" and r["vefa"] == "False"
                      and r["surface_locaux_industriels"] == "{}" and surface >= 20
                      and 1000 <= prix / surface <= 12000)
            historique[r["idu"]].append((jour, surface, prix, valide))
    return {k: sorted(v) for k, v in historique.items()}


def precedent(historique, idu, jour):
    ventes = historique.get(idu, ())
    if not ventes:
        return None
    d, surface, prix, valide = ventes[-1]
    if (not valide or not d < jour or (d.year + 5, d.month, d.day) <= (jour.year, jour.month, jour.day)
            or (len(ventes) > 1 and ventes[-2][0] == d)):
        return None
    return d, surface, prix


def matrice(data, lignes):
    ids, dates, surfaces = zip(*lignes)
    x = data["features"][[data["index"][idu] for idu in ids]].copy()
    x[:, 2] = np.log(surfaces)
    x[:, 4] = [d.year + (d - date(d.year, 1, 1)).days / 365.25 for d in dates]
    x[:, 11] = np.divide(surfaces, x[:, 9], out=np.full(len(x), np.nan), where=x[:, 9] > 0)
    return x


def estimer(data, historique, sujets):
    """Les sujets ne portent aucun prix cible. Une parcelle est entièrement hors de son modèle."""
    sorties = []
    for fold in range(4):
        groupe = [s for s in sujets if pli(s["idu"]) == fold]
        if not groupe:
            continue
        train = [(idu, d, s, p) for idu, ventes in historique.items()
                 if idu in data["index"] and pli(idu) != fold for d, s, p, valide in ventes if valide]
        x = matrice(data, [(idu, d, s) for idu, d, s, _ in train])
        modele = apprendre(x, np.log([r[3] for r in train]))
        def calculer(lignes):
            return modele.predict(matrice(data, lignes))
        base = calculer([(s["idu"], s["jour"], s["surface"]) for s in groupe])
        indices = [i for i, s in enumerate(groupe) if s["antecedent"]
                   and abs(s["surface"] / s["antecedent"][1] - 1) <= .1 + 1e-12]
        candidat = base.copy()
        if indices:
            attendus = calculer([(groupe[i]["idu"], *groupe[i]["antecedent"][:2]) for i in indices])
            signes = [groupe[i]["antecedent"][2] for i in indices]
            candidat[indices] += .5 * (np.log(signes) - attendus)
        ancres = set(indices)
        for i, s in enumerate(groupe):
            sorties.append(dict(mid=s["mid"], idu=s["idu"], mode=s["mode"], jour=s["jour"].isoformat(),
                                surface=s["surface"], ancre=i in ancres,
                                source_surface=(s["antecedent"][0].isoformat() if s["mode"] == "historique" else "acte cible"),
                                reference=round(math.exp(base[i]) / 1000) * 1000,
                                candidat=round(math.exp(candidat[i]) / 1000) * 1000))
    return sorties


def seuils(lignes):
    erreurs = sorted(abs(math.log(r["reel"] / r["candidat"])) for r in lignes)
    if not erreurs:
        raise ValueError("Calibration vide")
    return [erreurs[min(len(erreurs), math.ceil((len(erreurs) + 1) * p)) - 1] for p in (.5, .75)]


def bandes(lignes, calibration):
    for r in lignes:
        par_mode = calibration[r["mode"]]
        for niveau, rayon in zip((50, 75), par_mode.get(str(r["ancre"]), par_mode["ensemble"])):
            r[f"bas{niveau}"] = math.floor(r["candidat"] * math.exp(-rayon))
            r[f"haut{niveau}"] = math.ceil(r["candidat"] * math.exp(rayon))


def bilan(lignes):
    if not lignes:
        return {"n": 0}
    reel = np.array([r["reel"] for r in lignes])
    resultat = {"n": len(lignes)}
    for cle in ("reference", "candidat"):
        ecarts = np.array([r[cle] for r in lignes]) / reel - 1
        resultat[cle] = {"erreur_mediane_pct": round(100 * np.median(abs(ecarts)), 2),
                         "biais_pct": round(100 * np.median(ecarts), 2),
                         "dans_20_pct": round(100 * np.mean(abs(ecarts) <= .2), 2)}
    for n in (50, 75):
        bas, haut = np.array([[r[f"bas{n}"], r[f"haut{n}"]] for r in lignes]).T
        resultat[f"bande{n}"] = {"couverture_pct": round(100 * np.mean((bas <= reel) & (reel <= haut)), 2),
                                "largeur_mediane_eur": float(np.median(haut - bas))}
    return resultat


def csv_ecrire(path, lignes):
    with path.open("x", newline="") as flux:
        writer = csv.DictWriter(flux, fieldnames=lignes[0])
        writer.writeheader()
        writer.writerows(lignes)


def empreinte(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def geler(archive, sortie):
    data = donnees()
    hist = charger_archive(archive)
    ventes = actes(date(2025, 1, 1), FIN_TEST)
    temoins = {r["idu"] for r in ventes if r["jour"] >= DEBUT_TEST and simple(r)}
    sujets = []
    for r in ventes:
        idu, jour = r["idu"], r["jour"]
        if not simple(r) or idu not in data["index"] or (jour < DEBUT_TEST and idu in temoins):
            continue
        ant = precedent(hist, idu, jour)
        for mode, surface in (("declaree", r["surface"]), ("historique", ant[1] if ant else None)):
            if surface and surface >= 20:
                sujets.append(dict(mid=r["mid"], idu=idu, jour=jour, antecedent=ant, mode=mode, surface=surface))
    for idu in sorted(hist):
        ant = precedent(hist, idu, GEL)
        if ant and idu in data["index"]:
            sujets.append(dict(mid="", idu=idu, jour=GEL, antecedent=ant, mode="historique", surface=ant[1]))
    with threadpool_limits(limits=1):
        estimations = estimer(data, hist, sujets)
    verite = {r["mid"]: float(r["reel"] or 0) for r in ventes}
    publiees = [dict(r, reel=verite[r["mid"]]) for r in estimations if r["mid"]]
    cal = [r for r in publiees if r["jour"] < DEBUT_TEST.isoformat()]
    essai = [r for r in publiees if r["jour"] >= DEBUT_TEST.isoformat()]
    futur = [r for r in estimations if not r["mid"]]
    calibration = {}
    for mode in MODES:
        obs = [r for r in cal if r["mode"] == mode]
        seg = {"ensemble": seuils(obs)}
        for ancre in (True, False):
            sous = [r for r in obs if r["ancre"] == ancre]
            if len(sous) >= 80:
                seg[str(ancre)] = seuils(sous)
        calibration[mode] = seg
    bandes(essai, calibration)
    bandes(futur, calibration)
    csv_ecrire(sortie / "gel.csv", sorted(futur, key=lambda r: r["idu"]))
    csv_ecrire(sortie / "rejeu.csv", sorted(essai, key=lambda r: (r["mid"], r["mode"])))
    test = [r for r in ventes if r["jour"] >= DEBUT_TEST]
    metriques = {"actes_maison": len(test), "actes_simples": sum(bool(simple(r)) for r in test),
                 "calibration_effectifs": dict(Counter(r["mode"] for r in cal)), "calibration": calibration}
    for mode in MODES:
        obs = [r for r in essai if r["mode"] == mode]
        metriques[mode] = {"ensemble": bilan(obs), "avec_ancre": bilan([r for r in obs if r["ancre"]]),
                           "sans_ancre": bilan([r for r in obs if not r["ancre"]]),
                           "communes": {c: bilan([r for r in obs if r["idu"][:5] == c])
                                        for c in sorted({r["idu"][:5] for r in obs})}}
    (sortie / "resultats.json").write_text(json.dumps(metriques, indent=2))
    manifeste = {"gele_le": str(GEL), "debut_inclus": "2026-12-13", "fin_incluse": str(FIN),
                 "effectif": len(futur), "gel_sha256": empreinte(sortie / "gel.csv"),
                 "archive_sha256": empreinte(archive), "attributs_sha256": data["empreinte"],
                 "script_sha256": empreinte(Path(__file__))}
    (sortie / "manifeste.json").write_text(json.dumps(manifeste, indent=2))


def noter(sortie):
    ledger = sortie / "gel.csv"
    manifeste = json.loads((sortie / "manifeste.json").read_text())
    if empreinte(ledger) != manifeste["gel_sha256"]:
        raise ValueError("L'empreinte du registre a changé")
    with ledger.open(newline="") as flux:
        par_idu = {r["idu"]: r for r in csv.DictReader(flux)}
    ventes = actes(date.fromisoformat(manifeste["debut_inclus"]), date.fromisoformat(manifeste["fin_incluse"]))
    with psycopg.connect(dbname="labuse", options="-c default_transaction_read_only=on -c statement_timeout=30000") as db:
        derniere = db.execute("SELECT max(date_mutation) FROM dvf_mutations_parcelle").fetchone()[0]
    obs = []
    for v in ventes:
        if simple(v) and v["idu"] in par_idu:
            source = par_idu[v["idu"]]
            r = {cle: int(source[cle]) for cle in ("reference", "candidat", "bas50", "haut50", "bas75", "haut75")}
            obs.append(dict(r, reel=float(v["reel"])))
    return {"derniere_signature_en_base": derniere.isoformat() if derniere else None,
            "signatures_disponibles": len(ventes), "signatures_simples": sum(bool(simple(v)) for v in ventes),
            "couverture_tous_actes_pct": round(100 * len(obs) / len(ventes), 2) if ventes else None,
            "resultats_sur_actes_apparies": bilan(obs)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("commande", choices=("geler", "noter"))
    parser.add_argument("sortie", type=Path)
    parser.add_argument("--archive", type=Path)
    args = parser.parse_args()
    if args.commande == "geler":
        if not args.archive:
            parser.error("--archive est obligatoire pour geler")
        args.sortie.mkdir(exist_ok=True, parents=True)
        geler(args.archive, args.sortie)
    else:
        print(json.dumps(noter(args.sortie), indent=2))
