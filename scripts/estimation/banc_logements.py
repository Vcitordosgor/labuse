"""Audit rétrospectif Réunion, surface confirmée. Exécuter avec le venv du dépôt et PYTHONPATH=src.
Base locale via libpq (PGDATABASE=labuse par défaut). Écrit uniquement un JSON sur stdout.
"""

import argparse
import json
import os
from collections import Counter, defaultdict
from datetime import date
from importlib.resources import files
from statistics import median

import numpy as np
import psycopg
import shapely
from psycopg.rows import dict_row

from labuse.pige import estimer3 as moteur

# Une parcelle, une seule ligne résidentielle et aucun local commercial : règle conservatrice
# pour la cible et pour l'essai de nettoyage. Une dépendance peut accompagner le logement.
SQL = """
WITH actes AS (
  SELECT id_mutation, count(distinct id_parcelle) AS parcelles,
         count(*) FILTER (WHERE type_local IN ('Maison','Appartement')) AS logements,
         count(*) FILTER (WHERE type_local IS NOT NULL AND type_local NOT IN ('Maison','Appartement','Dépendance')) AS locaux
  FROM dvf_mutations_parcelle GROUP BY 1
)
SELECT DISTINCT ON (dm.id_mutation, dm.id_parcelle)
  dm.id_mutation mid, dm.id_parcelle idu, dm.type_local, dm.code_commune insee,
  dm.surface_reelle_bati surface_m2, dm.surface_terrain terrain_m2, dm.date_mutation d,
  dm.valeur_fonciere prix, dd.nombre_pieces pieces, p.surface_m2 terrain_cadastre,
  ST_AsBinary(p.geom_2975) geom, (a.logements=1 AND a.locaux=0) simple
FROM dvf_mutations_parcelle dm JOIN actes a USING(id_mutation)
JOIN parcels p ON p.idu=dm.id_parcelle
LEFT JOIN dvf_mutation_detail dd ON dd.id_mutation=dm.id_mutation AND dd.id_parcelle=dm.id_parcelle
WHERE a.parcelles=1 AND dm.type_local IN ('Maison','Appartement') AND p.geom_2975 IS NOT NULL
AND dm.nature_mutation IN ('Vente', 'Vente terrain à bâtir') AND dm.surface_reelle_bati>=20
AND dm.valeur_fonciere>0 AND dm.date_mutation < DATE '2026-07-01'
AND (dm.date_mutation >= DATE '2026-01-01' OR dm.valeur_fonciere/dm.surface_reelle_bati BETWEEN 1000 AND 12000)
ORDER BY dm.id_mutation, dm.id_parcelle, dd.nombre_pieces DESC NULLS LAST, dm.id
"""
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument(
    "--tester-maisons",
    action="store_true",
    help="Compare un modèle géographique au moteur servi, sur les mêmes maisons à surface connue.",
)
args = parser.parse_args()
cutoff = date(2026, 1, 1)
with psycopg.connect(
    dbname=os.environ.get("PGDATABASE", "labuse"), row_factory=dict_row, options="-c default_transaction_read_only=on"
) as db:
    rows = db.execute(SQL).fetchall()


calibration = {
    (r["type_bien"], r["insee"], r["niveau"]): r
    for r in json.loads(files("labuse.pige").joinpath("calibration_2025.json").read_text())
}
history = defaultdict(list)
subjects = []
for r in rows:
    r.update(
        geom=shapely.from_wkb(bytes(r["geom"])),
        annee=r["d"].year,
        ydec=moteur._annee_dec(r["d"]),
        prix_m2_f=r["prix"] / r["surface_m2"],
    )
    if r["d"] < cutoff and r["simple"]:
        history[r["insee"], r["type_local"]].append(r)
    elif r["d"] >= cutoff and r["simple"]:
        subjects.append(r)

if args.tester_maisons:
    from sklearn.ensemble import HistGradientBoostingRegressor

    def caracteristiques(vente):
        centre = vente["geom"].centroid
        terrain = vente["terrain_cadastre"] or np.nan
        return [centre.x, centre.y, np.log(vente["surface_m2"]), np.log(terrain), vente["ydec"]]

    subjects = [r for r in subjects if r["type_local"] == "Maison"]
    parcelles_test = {r["idu"] for r in subjects}
    history = {
        key: [r for r in groupe if r["idu"] not in parcelles_test]
        for key, groupe in history.items()
        if key[1] == "Maison"
    }
    train = [r for groupe in history.values() for r in groupe]
    modele = HistGradientBoostingRegressor(
        loss="absolute_error",
        max_iter=160,
        max_leaf_nodes=15,
        min_samples_leaf=25,
        learning_rate=0.07,
        random_state=974,
    )
    modele.fit([caracteristiques(r) for r in train], np.log([r["prix"] for r in train]))
    predictions = dict(
        zip([r["mid"] for r in subjects], np.exp(modele.predict([caracteristiques(r) for r in subjects])))
    )
geoms = {k: np.array([r["geom"] for r in g]) for k, g in history.items()}
results = defaultdict(list)
counts = Counter()
for s in subjects:
    kind = s["type_local"]
    t = kind.lower()
    counts[kind + "_eligibles"] += 1
    key = s["insee"], kind
    if key not in history:
        continue
    pool = [
        dict(r, distance_m=round(dist))
        for r, dist in zip(history[key], shapely.distance(geoms[key], s["geom"]))
        if r["idu"] != s["idu"]
    ]
    level = "surface_pieces" if t == "appartement" and s["pieces"] else "surface"
    cal = calibration.get((t, s["insee"], level), calibration[t, "*", level])
    subj = dict(surf_poids=s["surface_m2"], terrain=s["terrain_cadastre"], pieces=s["pieces"])
    sel, _, _ = moteur._selection_rayon(pool, t)
    if len(sel) < moteur.SEUIL:
        continue
    _, estimate, _ = moteur.eur_m2_semblable(sel, subj, t, use_pieces=(level == "surface_pieces"))
    if cal["methode"] == "secteur":
        estimate = median(r["prix_m2_f"] for r in sel)
    raw = estimate * s["surface_m2"]
    pred = moteur._arrondi_mille(raw)
    covers = []
    for field in ("ecart_median", "ecart_q3"):
        half = round(float(cal[field])) / 100
        upper = moteur._arrondi_mille(raw / (1 - half)) if half < 1 else float("inf")
        covers.append(moteur._arrondi_mille(raw / (1 + half)) <= s["prix"] <= upper)
    results[kind].append((pred / s["prix"] - 1, abs(pred - s["prix"]), *covers))
    if args.tester_maisons:
        prix_modele = moteur._arrondi_mille(predictions[s["mid"]])
        results["Modele"].append((prix_modele / s["prix"] - 1, abs(prix_modele - s["prix"])))


def metrics(rr):
    e = np.array([r[0] for r in rr])
    statistiques = {
        "n": len(e),
        "erreur_mediane_pct": round(float(np.median(abs(e)) * 100), 1),
        "erreur_mediane_eur": round(float(np.median([r[1] for r in rr]))),
        "biais_median_pct": round(float(np.median(e) * 100), 1),
        "dans_10_pct": round(float(np.mean(abs(e) <= 0.10) * 100), 1),
        "dans_20_pct": round(float(np.mean(abs(e) <= 0.20) * 100), 1),
    }
    if len(rr[0]) > 2:
        for colonne, niveau in ((2, 50), (3, 75)):
            statistiques[f"couverture_{niveau}"] = round(float(np.mean([r[colonne] for r in rr]) * 100), 1)
    return statistiques


print(json.dumps({"eligibles": counts, "resultats": {k: metrics(v) for k, v in results.items()}}, indent=2))
