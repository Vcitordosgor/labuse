"""SOURCES-FIX-4 lot C (défaut 2, fiche 28) — trait de côte : indicateur 2018 → INEC le plus récent
(GéoLittoral/Cerema, profils P0), sur la base du MAC. Même code que la prod (layers_ingest.
ingest_trait_de_cote), archive téléchargée UNE fois. Une seule transaction : sauvegarde de la couche,
remplacement commune par commune, millésime ; la garde de couverture reste ACTIVE (une commune qui
perdrait toute couverture fait échouer et annule tout). --essai : même chose, annulé à la fin."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys

from sqlalchemy import text
from sqlalchemy.orm import Session

ETIQUETTE = "INEC {annee} · archive Réunion GéoLittoral · P0 1950–2020"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--essai", action="store_true")
    ap.add_argument("--sortie", required=True)
    a = ap.parse_args()
    from labuse.db import make_engine
    from labuse.ingestion import archives_littoral, layers_ingest
    eng = make_engine()
    if "localhost" not in str(eng.url):
        sys.exit("refusé : base non locale")
    with layers_ingest._client() as client:
        profils = list(archives_littoral.profils_inec(client))
    annee = profils[0][0]["src"].split("INEC ")[1].split(",")[0]
    # ingest_trait_de_cote importe profils_inec à l'appel : une seule lecture de l'archive pour 19 communes
    archives_littoral.profils_inec = lambda _client: iter(profils)
    rapport = {"annee": annee, "profils_archive": len(profils), "communes": {}}
    with Session(eng) as s:
        s.execute(text("SET LOCAL statement_timeout = '600s'"))
        s.execute(text("SET LOCAL lock_timeout = '30s'"))
        avant = dict(s.execute(text("SELECT commune, count(*) FROM spatial_layers WHERE kind='trait_de_cote' "
                                    "GROUP BY 1")).all())
        rapport["avant"] = {"total": sum(avant.values()), "par_commune": avant}
        if not a.essai:
            bak = "spatial_layers_bak_sourcesfix4_inec__" + dt.datetime.now().strftime("%Y%m%d_%H%M%S")
            s.execute(text(f"CREATE TABLE {bak} AS SELECT * FROM spatial_layers WHERE kind='trait_de_cote'"))
            rapport["sauvegarde"] = bak
        sids = layers_ingest._source_ids(s)
        communes = sorted(avant)
        for c in communes:
            rapport["communes"][c] = layers_ingest.ingest_trait_de_cote(s, c, None, sids)
        # restes de l'indicateur 2018 (rattachés par la géométrie à une commune non bouclée) : aucun attendu
        restes = s.execute(text("SELECT count(*) FROM spatial_layers WHERE kind='trait_de_cote' "
                                "AND coalesce(attrs->>'src','') NOT LIKE 'GéoLittoral/Cerema — INEC%'")).scalar()
        rapport["restes_2018"] = restes
        apres = dict(s.execute(text("SELECT commune, count(*) FROM spatial_layers WHERE kind='trait_de_cote' "
                                    "GROUP BY 1")).all())
        rapport["apres"] = {"total": sum(apres.values()), "par_commune": apres,
                            "sous_types": dict(s.execute(text(
                                "SELECT subtype, count(*) FROM spatial_layers WHERE kind='trait_de_cote' "
                                "GROUP BY 1")).all())}
        s.execute(text("UPDATE data_sources SET source_millesime = :m, last_sync_at = now() WHERE name = :n"),
                  {"m": ETIQUETTE.format(annee=annee)[:64], "n": layers_ingest.KIND_SOURCE["trait_de_cote"]})
        # verdict de la garde de couverture, calculé AVANT la fin de transaction (l'essai l'annule :
        # sans ceci la garde, qui ne joue qu'au COMMIT, n'est jamais exercée par --essai)
        from labuse import couverture
        conn = s.connection()
        cur = conn.connection.dbapi_connection.cursor()
        rapport["garde_pertes"] = {
            f"{k}/{st}" if st else k: sorted(av - couverture._communes_kind_raw(cur, k, st))
            for (k, st), av in conn.info.get("couverture_avant", {}).items()
            if av - couverture._communes_kind_raw(cur, k, st)}
        cur.close()
        print("garde :", rapport["garde_pertes"] or "aucune perte")
        if a.essai:
            s.rollback()
        else:
            s.commit()
    json.dump(rapport, open(a.sortie, "w"), ensure_ascii=False, indent=1, default=str)
    print(f"{'essai annulé' if a.essai else 'APPLIQUÉ'} · INEC {annee} · archive {len(profils)} profils · "
          f"avant {rapport['avant']['total']} → après {rapport['apres']['total']} · restes 2018 {restes}")


if __name__ == "__main__":
    main()
