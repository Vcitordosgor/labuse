"""Rejeu des terrains à bâtir de La Réunion avec références et cadastre archivés."""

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
from relief_archive import ReliefArchive
from shapely.geometry import shape
from shapely.ops import transform

from labuse.marche_service import _TERR_MIN_N, _TERR_RAYONS
from labuse.pige.miroir import PRIX_TERRAIN, debut_fenetre, prix_terrain

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("archives", type=Path)
periodes = {
    # Date de début au plus tôt le lendemain de la publication des entrées.
    "2021": ("2021-01-24", "2021-12-31", range(2016, 2021)),
    "janvier-fevrier": ("2026-01-21", "2026-02-28", range(2020, 2025)),
    "janvier": ("2026-03-01", "2026-05-18", range(2020, 2025)),
    "mai": ("2026-05-19", "2026-06-30", range(2021, 2026)),
}
parser.add_argument("--publication", choices=periodes, default="mai")
parser.add_argument("--actes-cibles", type=Path, help="Fichier géo-DVF départemental des prix à masquer")
parser.add_argument("--cadastre", type=Path, help="Fichier départemental ou dossier de fichiers communaux")
parser.add_argument("--relief", type=Path, help="Dossier contenant les deux tuiles HGT réunionnaises")
parser.add_argument("--lieux-dits", type=Path, help="Fichier ou dossier de lieux-dits du même millésime cadastral")
args = parser.parse_args()
premiere, derniere, annees = periodes[args.publication]
archive = args.archives
relief = ReliefArchive(args.relief) if args.relief else None


def actes(fichiers):
    groupes = defaultdict(list)
    for chemin in fichiers:
        with gzip.open(chemin, "rt") as f:
            for r in csv.DictReader(f):
                if r["code_departement"] == "974":
                    groupes[r["id_mutation"]].append(r)
    return groupes


groupes = actes([archive / f"{annee}.csv.gz" for annee in annees])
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

if args.actes_cibles:
    cibles = []
    for mid, lignes in actes([args.actes_cibles]).items():
        r = lignes[0]
        if not premiere <= r["date_mutation"] <= derniere:
            continue
        if len({v["id_parcelle"] for v in lignes}) != 1 or any(
            v["type_local"]
            or float(v["surface_reelle_bati"] or 0) > 0
            or v["nature_mutation"] not in ("Vente", "Vente terrain à bâtir")
            for v in lignes
        ):
            continue
        if not (
            all(v["nature_mutation"] == "Vente terrain à bâtir" for v in lignes)
            or all(v["code_nature_culture"] == "AB" for v in lignes)
        ):
            continue
        prix = max(float(v["valeur_fonciere"] or 0) for v in lignes)
        if prix > 0:
            cibles.append((r["id_parcelle"], mid, date.fromisoformat(r["date_mutation"]), prix))
else:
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
chemin = args.cadastre or archive / "cadastre.json.gz"
fichiers = sorted(chemin.glob("cadastre-*.json.gz")) if chemin.is_dir() else [chemin]
if not fichiers:
    raise ValueError(f"Cadastre introuvable dans {chemin}")
# La même clé de score catégorielle à huit points est utilisée ici pour le lieu-dit cadastral.
# En cas de chevauchement de noms distincts, le lieu reste inconnu.
index_lieux = None
noms_lieux = []
if args.lieux_dits:
    sources = sorted(args.lieux_dits.glob("*.json.gz")) if args.lieux_dits.is_dir() else [args.lieux_dits]
    geoms = []
    for source in sources:
        with gzip.open(source, "rt") as fichier:
            for lieu in json.load(fichier)["features"]:
                prop = lieu["properties"]
                if prop.get("nom"):
                    geoms.append(shape(lieu["geometry"]))
                    noms_lieux.append((prop["commune"], prop["nom"].strip().upper()))
    if not geoms:
        raise ValueError("Archive vide de lieux-dits")
    index_lieux = shapely.STRtree(geoms)
profils = {}
for fichier in fichiers:
    with gzip.open(fichier, "rt") as f:
        for line in f:
            if not line.startswith('{"type":"Feature",'):
                continue
            r, _ = json.JSONDecoder().raw_decode(line)
            if r["id"] not in voulus:
                continue
            lonlat = shape(r["geometry"])
            geom = transform(projection, lonlat)
            cadastre[r["id"]] = (geom, r["properties"].get("contenance"))
            if relief:
                profils[r["id"]] = relief.profil(lonlat.representative_point())
                profils[r["id"]]["largeur"] = 2 * shapely.maximum_inscribed_circle(geom, tolerance=0.25).length
            if index_lieux is not None:
                intersections = index_lieux.query(lonlat.representative_point(), predicate="intersects")
                noms = {noms_lieux[i] for i in intersections if noms_lieux[i][0] == r["id"][:5]}
                profils.setdefault(r["id"], {})["quartier"] = next(iter(noms))[1] if len(noms) == 1 else None
par_commune = defaultdict(list)
for v in historique:
    disponibles = [cadastre[i][0] for i in v["ids"] if i in cadastre]
    if not disponibles:
        continue
    g = shapely.union_all(disponibles)
    profil = profils.get(next(iter(v["ids"])), {}) if v["usage"] else {}
    par_commune[v["zone_commune"]].append(dict(v, geom=g, forme=4 * math.pi * g.area / g.length**2, **profil))
scores = defaultdict(list)
variantes = {
    "usage_distance": {"distance"},
    "usage_distance_date": {"distance", "date"},
    "usage_distance_surface": {"distance", "surface"},
    "miroir": PRIX_TERRAIN,
    "miroir_forme": PRIX_TERRAIN | {"forme"},
}
if relief:
    variantes["usage_surface_date"] = {"surface", "date"}
    for critere in ("altitude", "pente", "versant", "largeur"):
        variantes["miroir_" + critere] = PRIX_TERRAIN | {critere}
    variantes["miroir_relief"] = PRIX_TERRAIN | {"altitude", "pente", "versant"}

if index_lieux is not None:
    variantes["miroir_lieu_dit"] = PRIX_TERRAIN | {"quartier"}

for idu, mid, jour, prix in sorted(cibles):
    if idu not in cadastre:
        continue
    geom, surf = cadastre[idu]
    if not surf or surf <= 0:
        continue
    sujet = dict(surface=surf, forme=4 * math.pi * geom.area / geom.length**2, **profils.get(idu, {}))
    commune = [v for v in par_commune[idu[:5]] if idu not in v["ids"] and v["jour"] < jour]
    distances = shapely.distance(geom, [v["geom"] for v in commune])
    pool = [dict(v, distance=float(d)) for v, d in zip(commune, distances)]
    if not pool:
        continue
    secteur = pool
    for rayon in _TERR_RAYONS:
        local = [v for v in pool if round(v["distance"]) <= rayon]
        if len(local) >= _TERR_MIN_N:
            secteur = local
            break
    estimations = {"secteur": round(statistics.median(v["prix"] / v["surface"] for v in secteur))}
    # Même garde hors gamme que le total terrain de la version de référence.
    ref_surfs = [v["surface"] for v in secteur]
    if len(secteur) < 3 or surf > round(np.percentile(ref_surfs, 90) if len(ref_surfs) >= 10 else max(ref_surfs)):
        estimations["secteur"] = None
    monos = [v for v in pool if len(v["ids"]) == 1 and v["distance"] <= 3000 and v["jour"] >= debut_fenetre(jour)]
    candidats = [v for v in monos if v["usage"]]
    for nom, criteres in variantes.items():
        med, refs = prix_terrain(sujet, candidats, jour, criteres)
        if refs and not min(v["surface"] for v in refs) <= surf <= max(v["surface"] for v in refs):
            med = None
        if relief and nom == "miroir":
            if med is not None:
                unites = [v["prix"] / v["surface"] for v in refs]
                quartiles = statistics.quantiles(unites, n=4, method="inclusive")
                dispersion = (quartiles[2] - quartiles[0]) / med
            else:
                dispersion = None
            # Repli exploratoire fixé avant son calcul, seuil non optimisé sur les cibles.
            estimations["miroir_dispersion"] = (
                med if dispersion is not None and dispersion <= 0.5 else estimations["secteur"]
            )
        estimations[nom] = med
    if relief:
        # Isoler le filtre d'usage, à ancienneté, rayon, score et nombre de références identiques.
        med, refs = prix_terrain(sujet, monos, jour)
        encadre = refs and min(v["surface"] for v in refs) <= surf <= max(v["surface"] for v in refs)
        estimations["miroir_sans_usage"] = med if encadre else None
        # Sensibilité exploratoire aux écarts extrêmes entre méthodes, sans ajuster de coefficient.
        valeurs = [estimations[nom] for nom in ("secteur", "miroir") if estimations[nom] is not None]
        estimations["moyenne_deux"] = statistics.mean(valeurs) if valeurs else None
        # Variante fixée avant le rejeu. Au moins trois ventes proches à surface comparable.
        proches = [v for v in candidats if v["distance"] <= 350 and 0.8 <= v["surface"] / surf <= 1.25]
        med, refs = prix_terrain(sujet, proches, jour)
        cible_encadree = bool(refs) and min(v["surface"] for v in refs) <= surf <= max(v["surface"] for v in refs)
        estimations["miroir_voisinage"] = med if med is not None and cible_encadree else estimations["miroir"]
    scores["par_vente"].append(
        {k: None if m is None else round(surf * m / 1000) * 1000 for k, m in estimations.items()}
        | dict(idu=idu, mid=mid, jour=jour.isoformat(), reel=prix, lieu_dit=sujet.get("quartier"))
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
noms = ["secteur", *variantes] + (
    ["miroir_voisinage", "miroir_sans_usage", "moyenne_deux", "miroir_dispersion"] if relief else []
)
communes = [r for r in rows if all(r[n] is not None for n in noms)]
paires = [r for r in rows if r["secteur"] is not None and r["miroir"] is not None]
print(
    json.dumps(
        {
            "debut": premiere,
            "fin": derniere,
            "cibles": len(cibles),
            "parcelles_cibles_absentes": sum(idu not in cadastre for idu, *_ in cibles),
            "avec_cadastre_et_historique": len(rows),
            "predictions": rows,
            "disponibles": {n: bilan(rows, n) for n in noms},
            "support_commun": {n: bilan(communes, n) for n in noms},
            "paires_reference_miroir": {n: bilan(paires, n) for n in ("secteur", "miroir")},
        },
        indent=2,
    )
)
