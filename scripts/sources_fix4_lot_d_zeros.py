"""SOURCES-FIX-4 lot D — communes à 0 : lecture seule. Pour chaque (kind, commune) signalé par l'audit,
compte les objets par ÉTIQUETTE (commune), par commune_geometrie, et par GÉOMÉTRIE (intersection avec le
contour officiel `communes_rattachement`). 0 partout = zéro de la donnée en base (à confronter au
producteur) ; >0 en géométrie = faux silence d'étiquette."""
from __future__ import annotations

import json
import sys

from sqlalchemy import text
from sqlalchemy.orm import Session

ZEROS = {
    "foret_publique": ["Le Port"],
    "abf": ["L'Étang-Salé", "La Plaine-des-Palmistes", "Les Trois-Bassins"],
    "ens": ["Le Port", "Sainte-Marie"],
    "sol_pollue": ["Entre-Deux"],
    "cavite": ["Bras-Panon", "Petite-Île", "Le Port", "La Possession", "Saint-André", "Saint-Louis",
               "Saint-Pierre", "Sainte-Marie", "Sainte-Suzanne", "Saint-Philippe"],
    "icpe": ["Entre-Deux"],
    "friche": ["Saint-Leu", "Sainte-Marie"],
    "bruit_route": ["Cilaos"],
    "zone_humide": ["Les Avirons"],
    "scot": ["Bras-Panon"],
}
TOUTES = ["qpv", "tva_primo", "zonage_assainissement", "dpu", "peb", "tri_zone", "bruit_carte",
          "endiguement", "mesures_compensatoires"]


def main(sortie):
    from labuse.db import make_engine
    out = []
    with Session(make_engine()) as s:
        s.execute(text("SET TRANSACTION READ ONLY"))
        s.execute(text("SET LOCAL statement_timeout = '300s'"))
        communes = [r[0] for r in s.execute(text("SELECT DISTINCT nom FROM communes_rattachement ORDER BY 1"))]
        cible = dict(ZEROS)
        for k in TOUTES:
            cible[k] = communes
        for kind, cs in cible.items():
            rows = s.execute(text("""
                WITH c AS (SELECT nom, ST_Union(g) g FROM communes_rattachement WHERE nom = ANY(:cs) GROUP BY nom)
                SELECT c.nom,
                  (SELECT count(*) FROM spatial_layers l WHERE l.kind = :k AND l.commune = c.nom) AS etiquette,
                  (SELECT count(*) FROM spatial_layers l WHERE l.kind = :k AND l.commune_geometrie = c.nom) AS cg,
                  (SELECT count(*) FROM spatial_layers l WHERE l.kind = :k AND l.geom_2975 && c.g
                      AND ST_Intersects(l.geom_2975, c.g)) AS geometrie,
                  (SELECT count(*) FROM spatial_layers l WHERE l.kind = :k) AS total_kind,
                  (SELECT count(*) FILTER (WHERE commune IS NULL) FROM spatial_layers l WHERE l.kind = :k) AS sans_commune
                FROM c ORDER BY 1"""), {"k": kind, "cs": cs}).mappings().all()
            for r in rows:
                out.append({"kind": kind, **dict(r)})
    json.dump(out, open(sortie, "w"), ensure_ascii=False, indent=1)
    for r in out:
        if r["etiquette"] == 0:
            print(f"{r['kind']:24} {r['nom']:26} étiquette 0 · cg {r['cg']} · géométrie {r['geometrie']}"
                  f" · kind {r['total_kind']} (sans commune {r['sans_commune']})")


if __name__ == "__main__":
    main(sys.argv[1])
