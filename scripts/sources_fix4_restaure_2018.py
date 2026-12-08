"""SOURCES-FIX-4 — décision Vic 08/12/2026 (option 1) : sur le MAC, l'indicateur d'érosion 2018 revient
depuis la sauvegarde prise avant le chargement INEC 2026 (07/12 22:08). Les petits profils INEC (~700 m²)
avaient vidé la bande littorale lue par la fiche (3 témoins de cohérence rouges). Une transaction :
sauvegarde de l'état INEC, remplacement, millésime remis ; gardes de couverture ET de bande actives.
--essai : même chose, annulé à la fin. Base locale uniquement."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys

from sqlalchemy import text
from sqlalchemy.orm import Session

SAUVEGARDE_2018 = "spatial_layers_bak_sourcesfix4_inec__20261207_220858"
COMMUNES_SANS_BANDE_2018 = {"Les Avirons", "Petite-Île"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--essai", action="store_true")
    ap.add_argument("--sortie", required=True)
    a = ap.parse_args()
    from labuse import couverture
    from labuse.db import make_engine
    from labuse.ingestion import layers_ingest
    eng = make_engine()
    if "localhost" not in str(eng.url):
        sys.exit("refusé : base non locale")
    r = {}
    with Session(eng) as s:
        s.execute(text("SET LOCAL statement_timeout = '600s'"))
        s.execute(text("SET LOCAL lock_timeout = '30s'"))
        cur = s.connection().connection.dbapi_connection.cursor()
        r["bande_avant"] = couverture.surfaces_bande_par_commune(cur)
        r["avant"] = dict(s.execute(text("SELECT subtype, count(*) FROM spatial_layers "
                                         "WHERE kind='trait_de_cote' GROUP BY 1")).all())
        r["millesime_avant"] = s.execute(text("SELECT source_millesime FROM data_sources WHERE name=:n"),
                                         {"n": layers_ingest.KIND_SOURCE["trait_de_cote"]}).scalar()
        if not a.essai:
            bak = "spatial_layers_bak_sourcesfix4_inec2026__" + dt.datetime.now().strftime("%Y%m%d_%H%M%S")
            s.execute(text(f"CREATE TABLE {bak} AS SELECT * FROM spatial_layers WHERE kind='trait_de_cote'"))
            r["sauvegarde_inec"] = bak
        s.execute(text("DELETE FROM spatial_layers WHERE kind='trait_de_cote'"))
        s.execute(text(f"INSERT INTO spatial_layers SELECT * FROM {SAUVEGARDE_2018}"))
        s.execute(text("UPDATE data_sources SET source_millesime = :m, last_sync_at = (SELECT b.last_sync_at FROM data_sources_bak_sourcesfix4_lotb__20261207_004405 b WHERE b.id = data_sources.id) WHERE name = :n"),
                  {"m": "millésime 2018",
                   "n": layers_ingest.KIND_SOURCE["trait_de_cote"]})
        r["apres"] = dict(s.execute(text("SELECT subtype, count(*) FROM spatial_layers "
                                         "WHERE kind='trait_de_cote' GROUP BY 1")).all())
        r["bande_apres"] = couverture.surfaces_bande_par_commune(cur)
        r["chutes_bande"] = couverture.chutes_bande(r["bande_avant"], r["bande_apres"])
        cur.close()
        # Seule baisse admise : les 2 communes où l'INEC a posé une bande que 2018 n'avait pas (Les Avirons
        # 519 m², Petite-Île 194 m² à l'essai du 08/12). Toute autre chute → rien n'est publié.
        inattendues = {c: v for c, v in r["chutes_bande"].items()
                       if c not in COMMUNES_SANS_BANDE_2018 or v[0] > 1000}
        if inattendues:
            s.rollback()
            sys.exit(f"refusé : chute de bande inattendue {inattendues}")
        if a.essai:
            s.rollback()
        else:
            info = s.connection().info      # info du pool : survit à la fermeture de la connexion au commit
            info["bande_baisse_autorisee"] = bool(r["chutes_bande"])
            try:
                s.commit()
            finally:
                info.pop("bande_baisse_autorisee", None)
    json.dump(r, open(a.sortie, "w"), ensure_ascii=False, indent=1, default=str)
    tot = lambda d: round(sum(d.values()))
    print(f"{'essai annulé' if a.essai else 'APPLIQUÉ'} · trait_de_cote {sum(r['avant'].values())} → "
          f"{sum(r['apres'].values())} · bande {tot(r['bande_avant'])} → {tot(r['bande_apres'])} m² · "
          f"chutes {r['chutes_bande'] or 'aucune'}")


if __name__ == "__main__":
    main()
