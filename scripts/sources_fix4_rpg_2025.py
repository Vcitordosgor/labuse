"""SOURCES-FIX-4 (décision Vic 07/12/2026, point 7) — RPG campagne 2025 sur la base du MAC, avec contrôle de
couverture. Même chemin que `labuse refresh-rpg` (purge safer/rpg + recharge commune par commune, couche
épinglée `layers_ingest.RPG_TYPENAME`), dans UNE transaction :
  - sauvegarde `spatial_layers_bak_sourcesfix4_rpg__…` (sauf --essai) ;
  - comptes avant/après : total, par commune (étiquette), communes couvertes par la géométrie (garde) ;
  - la garde de couverture du moteur reste ACTIVE (une commune perdue annule tout au COMMIT) et le script
    refuse lui-même si une commune perd tout ; --essai annule à la fin.
Le total attendu est celui du WFS (22 893 au 974 le 07/12/2026)."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys

from sqlalchemy import text
from sqlalchemy.orm import Session


def etat(s):
    from labuse import couverture
    cur = s.connection().connection.dbapi_connection.cursor()
    try:
        geo = sorted(couverture._communes_kind_raw(cur, "safer", "rpg"))
    finally:
        cur.close()
    return {"total": s.execute(text("SELECT count(*) FROM spatial_layers WHERE kind='safer' AND subtype='rpg'")).scalar(),
            "par_commune": dict(s.execute(text("SELECT commune, count(*) FROM spatial_layers WHERE kind='safer' "
                                               "AND subtype='rpg' GROUP BY 1 ORDER BY 1")).all()),
            "communes_geometrie": geo}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--essai", action="store_true")
    ap.add_argument("--sortie", required=True)
    a = ap.parse_args()
    from labuse.db import make_engine
    from labuse.ingestion import run_all
    from labuse.ingestion.layers_ingest import RPG_CAMPAGNE, RPG_TYPENAME, _source_ids, ingest_rpg_agricole
    eng = make_engine()
    if "localhost" not in str(eng.url):
        sys.exit("refusé : base non locale")
    r = {"couche": RPG_TYPENAME}
    with Session(eng) as s:
        s.execute(text("SET LOCAL statement_timeout = '1800s'"))
        s.execute(text("SET LOCAL lock_timeout = '30s'"))
        r["avant"] = etat(s)
        if not a.essai:
            bak = "spatial_layers_bak_sourcesfix4_rpg__" + dt.datetime.now().strftime("%Y%m%d_%H%M%S")
            s.execute(text(f"CREATE TABLE {bak} AS SELECT * FROM spatial_layers WHERE kind='safer' AND subtype='rpg'"))
            r["sauvegarde"] = bak
        s.execute(text("DELETE FROM spatial_layers WHERE kind = 'safer' AND subtype = 'rpg'"))
        sids = _source_ids(s)
        r["recu_par_commune"] = {}
        for _insee, name in run_all.REUNION_COMMUNES:
            bbox = run_all._commune_bbox(s, name)
            if bbox:
                r["recu_par_commune"][name] = ingest_rpg_agricole(s, bbox, name, None, sids)
        s.flush()
        r["apres"] = etat(s)
        r["communes_perdues"] = sorted(set(r["avant"]["communes_geometrie"]) - set(r["apres"]["communes_geometrie"]))
        r["campagne_en_base"] = dict(s.execute(text(
            "SELECT coalesce(attrs->>'campagne','?'), count(*) FROM spatial_layers WHERE kind='safer' "
            "AND subtype='rpg' GROUP BY 1")).all())
        if a.essai or r["communes_perdues"]:
            s.rollback()
        else:
            s.execute(text("UPDATE data_sources SET source_millesime = :m, last_sync_at = now() "
                           "WHERE name = 'RPG — déclarations agricoles (IGN/ASP)'"),
                      {"m": f"RPG campagne {RPG_CAMPAGNE} — IGN {RPG_TYPENAME.split(':')[0]}"})
            s.commit()
    json.dump(r, open(a.sortie, "w"), ensure_ascii=False, indent=1, default=str)
    etat_final = "essai annulé" if a.essai else ("REFUSÉ" if r["communes_perdues"] else "APPLIQUÉ")
    print(f"{etat_final} · {RPG_TYPENAME} · total {r['avant']['total']} → {r['apres']['total']} · communes "
          f"(géométrie) {len(r['avant']['communes_geometrie'])} → {len(r['apres']['communes_geometrie'])} · "
          f"perdues {r['communes_perdues']}")


if __name__ == "__main__":
    main()
