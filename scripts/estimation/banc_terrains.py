"""Rejeu hors temps, La Réunion, juin 2026. Archives requises et commande dans le rapport."""

import argparse
import csv
import gzip
import json
import math
import statistics
from collections import defaultdict
from datetime import date
from pathlib import Path

import numpy as np
import psycopg
import shapely
from pyproj import Transformer
from shapely.geometry import shape
from shapely.ops import transform

from labuse.pige.miroir import PRIX_TERRAIN, debut_fenetre, prix_terrain

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("archives", type=Path)
parser.add_argument("--publication", choices=("mai", "janvier"), default="mai")
args = parser.parse_args()
premiere, derniere = ("2026-03-01", "2026-05-18") if args.publication == "janvier" else ("2026-05-19", "2026-06-30")
archive = args.archives
groupes = defaultdict(list)
for annee in range(2020, 2025) if args.publication == "janvier" else range(2021, 2026):
    with gzip.open(archive / f"{annee}.csv.gz", "rt") as f:
        for r in csv.DictReader(f):
            groupes[r["id_mutation"]].append(r)
historique = []
for mid, lignes in groupes.items():
    if any(
        r["type_local"]
        or r["nature_mutation"] not in ("Vente", "Vente terrain à bâtir")
        or float(r["surface_reelle_bati"] or 0) > 0
        for r in lignes
    ):
        continue
    ids = {r["id_parcelle"] for r in lignes}
    communes = {r["code_commune"] for r in lignes}
    if len(communes) != 1:
        continue
    surface = sum(
        s for _, _, s in {(r["id_parcelle"], r["nature_culture"], float(r["surface_terrain"] or 0)) for r in lignes}
    )
    prix = max(float(r["valeur_fonciere"] or 0) for r in lignes)
    if not surface or not 50 <= prix / surface <= 20000:
        continue
    usage = all(r["nature_mutation"] == "Vente terrain à bâtir" for r in lignes) or all(
        r["code_nature_culture"] == "AB" for r in lignes
    )
    historique.append(
        dict(
            mid=mid,
            ids=ids,
            zone_commune=next(iter(communes)),
            surface=surface,
            prix=prix,
            jour=date.fromisoformat(lignes[0]["date_mutation"]),
            usage=usage and len(ids) == 1,
        )
    )

with psycopg.connect("dbname=labuse", options="-c default_transaction_read_only=on") as db:
    # Le prix signé est gardé à part jusqu'au calcul des erreurs. Le type demandé est terrain à bâtir.
    cibles = db.execute(
        """SELECT min(id_parcelle),id_mutation,min(date_mutation),max(valeur_fonciere)
      FROM dvf_mutations_parcelle WHERE date_mutation BETWEEN %s AND %s
      GROUP BY id_mutation HAVING count(distinct id_parcelle)=1 AND count(type_local)=0
      AND max(coalesce(surface_reelle_bati,0))=0 AND max(valeur_fonciere)>0
      AND bool_and(nature_mutation IN ('Vente','Vente terrain à bâtir'))
      AND (bool_and(nature_mutation='Vente terrain à bâtir') OR
           bool_and(coalesce(nature_culture,'') IN ('terrains à bâtir','terrains a bâtir'))) ORDER BY 1,2""",
        (premiere, derniere),
    ).fetchall()

voulus = {i for r in historique for i in r["ids"]} | {r[0] for r in cibles}
cadastre = {}
projection = Transformer.from_crs(4326, 2975, always_xy=True).transform
with gzip.open(archive / "cadastre.json.gz", "rt") as f:
    for line in f:
        if not line.startswith('{"type":"Feature",'):
            continue
        r, _ = json.JSONDecoder().raw_decode(line)
        if r["id"] not in voulus:
            continue
        geom = transform(projection, shape(r["geometry"]))
        cadastre[r["id"]] = (geom, r["properties"].get("contenance"))
par_commune = defaultdict(list)
for v in historique:
    if not all(i in cadastre for i in v["ids"]):
        continue
    g = shapely.union_all([cadastre[i][0] for i in v["ids"]])
    par_commune[v["zone_commune"]].append(dict(v, geom=g, forme=4 * math.pi * g.area / g.length**2))
scores = defaultdict(list)
variantes = {
    "usage_distance": {"distance"},
    "usage_distance_date": {"distance", "date"},
    "usage_distance_surface": {"distance", "surface"},
    "miroir": PRIX_TERRAIN,
    "miroir_forme": PRIX_TERRAIN | {"forme"},
}
for idu, mid, jour, prix in cibles:
    if idu not in cadastre:
        continue
    geom, surf = cadastre[idu]
    if not surf or surf <= 0:
        continue
    sujet = dict(surface=surf, forme=4 * math.pi * geom.area / geom.length**2)
    pool = [dict(v, distance=geom.distance(v["geom"])) for v in par_commune[idu[:5]] if idu not in v["ids"]]
    if not pool:
        continue
    secteur = pool
    for rayon in (500, 1000, 1500):
        local = [v for v in pool if round(v["distance"]) <= rayon]
        if len(local) >= 8:
            secteur = local
            break
    estimations = {"secteur": round(statistics.median(v["prix"] / v["surface"] for v in secteur))}
    # Même garde hors gamme que le total terrain de la version de référence.
    ref_surfs = [v["surface"] for v in secteur]
    if surf > (np.percentile(ref_surfs, 90) if len(ref_surfs) >= 10 else max(ref_surfs)):
        estimations["secteur"] = None
    candidats = [v for v in pool if v["usage"] and v["distance"] <= 3000 and v["jour"] >= debut_fenetre(jour)]
    for nom, criteres in variantes.items():
        med, refs = prix_terrain(sujet, candidats, jour, criteres)
        if refs and not min(v["surface"] for v in refs) <= surf <= max(v["surface"] for v in refs):
            med = None
        estimations[nom] = med
    scores["par_vente"].append(
        {k: None if m is None else round(surf * m / 1000) * 1000 for k, m in estimations.items()}
        | dict(idu=idu, mid=mid, reel=prix)
    )


def bilan(rows, nom):
    actifs = [r for r in rows if r[nom] is not None]
    if not actifs:
        return {"n": 0}
    err = np.array([r[nom] / r["reel"] - 1 for r in actifs])
    return {
        "n": len(err),
        "mediane_pct": round(float(np.median(abs(err)) * 100), 1),
        "biais_pct": round(float(np.median(err) * 100), 1),
        "dans_20_pct": round(float(np.mean(abs(err) <= 0.2) * 100), 1),
    }


rows = scores["par_vente"]
noms = ["secteur", *variantes]
communes = [r for r in rows if all(r[n] is not None for n in noms)]
paires = [r for r in rows if r["secteur"] is not None and r["miroir"] is not None]
print(
    json.dumps(
        {
            "debut": premiere,
            "fin": derniere,
            "cibles": len(cibles),
            "avec_cadastre_et_historique": len(rows),
            "predictions": rows,
            "disponibles": {n: bilan(rows, n) for n in noms},
            "support_commun": {n: bilan(communes, n) for n in noms},
            "paires_reference_miroir": {n: bilan(paires, n) for n in ("secteur", "miroir")},
        },
        indent=2,
    )
)
