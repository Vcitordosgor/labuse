"""Acquisitions de Communes (n_total depuis 2022) par commune : archive actuelle vs sauvegarde. Lecture seule."""
import sys, json
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
from labuse.proprietaire_historique import SQL_MEME_ENTITE, sql_encore_titulaire, _millesime_servi, acquisitions_recentes
BAK = sys.argv[1]
eng = create_engine("postgresql+psycopg://openclaw@localhost:5432/labuse",
                    connect_args={"options": "-c default_transaction_read_only=on"})
def q(db, table):
    return text(f"""
    WITH unifie AS (
        SELECT millesime, idu, siren, denomination FROM {table} WHERE left(idu, 5) = :insee
        UNION ALL
        SELECT :servi, idu, siren, denomination FROM parcelle_personne_morale
        WHERE left(idu, 5) = :insee
          AND NOT EXISTS (SELECT 1 FROM {table} WHERE millesime = :servi)
    )
    SELECT b.millesime, count(*) FROM unifie a JOIN unifie b
      ON b.idu = a.idu AND b.millesime = a.millesime + 1
    WHERE a.siren IS DISTINCT FROM b.siren AND NOT """ + SQL_MEME_ENTITE + """
      AND NOT """ + sql_encore_titulaire(db) + """ AND b.millesime >= :depuis GROUP BY 1 ORDER BY 1""")
out = {}
with Session(eng) as db:
    servi = _millesime_servi(db)
    noms = dict(db.execute(text("SELECT DISTINCT left(idu,5), left(idu,5) FROM parcelle_personne_morale")).all())
    for insee in sorted(noms):
        p = {"insee": insee, "servi": servi, "depuis": 2022}
        av = dict(db.execute(q(db, BAK), p).all()); ap = dict(db.execute(q(db, "pm_proprietaires_millesimes"), p).all())
        route = acquisitions_recentes(db, insee, depuis_millesime=2022, limit=1)["n_total"]
        assert route == sum(ap.values()), (insee, route, ap)
        out[insee] = {"avant": av, "apres": ap}
json.dump(out, sys.stdout, default=str)
