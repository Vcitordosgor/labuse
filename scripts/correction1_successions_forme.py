"""CORRECTION-1 — mesure Successions : forme générique « STE » 2026 → dernière forme précise archivée.

LECTURE SEULE (`default_transaction_read_only`). Compare le total servi par `/successions` (même
fonction `_calcul_successions`) SANS la règle (forme servie brute) et AVEC, puis liste les lignes qui
changent par société, et suit les lignes passées à une forme précise hors filtre (ex. « SAS »).

    PYTHONPATH=src python scripts/correction1_successions_forme.py --db postgresql+psycopg://…/labuse
"""
from __future__ import annotations

import argparse
import json
from unittest import mock

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from labuse import proprietaire_servi
from labuse.api import modules


def _total(db: Session) -> int:
    return modules._calcul_successions(db, None, 0, 1, 0)["total"]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True)
    a = ap.parse_args()
    eng = create_engine(a.db, connect_args={"options": "-c default_transaction_read_only=on"})
    with Session(eng) as db:
        apres = _total(db)
        with mock.patch.object(proprietaire_servi, "sql_join_forme_precise", lambda *_a, **_k: ""), \
             mock.patch.object(proprietaire_servi, "sql_forme_precise",
                               lambda _db, alias="pm", fp="fp": f"{alias}.forme_juridique"):
            avant = _total(db)
        par_societe = [dict(r) for r in db.execute(text(f"""
            SELECT pm.siren, pm.denomination, pm.forme_juridique AS forme_servie,
                   {proprietaire_servi.sql_forme_precise(db)} AS forme_retenue, count(*) AS lignes
              FROM parcel_veille_succession v
              JOIN parcelle_personne_morale pm ON pm.idu = v.parcelle_id AND pm.siren = v.siren
              {proprietaire_servi.sql_join_forme_precise(db)}
             WHERE upper(trim(pm.forme_juridique)) IN ('STE')
             GROUP BY 1, 2, 3, 4 ORDER BY 5 DESC""")).mappings()]
        toutes_ste = [dict(r) for r in db.execute(text(f"""
            SELECT pm.siren, pm.denomination, {proprietaire_servi.sql_forme_precise(db)} AS forme_retenue,
                   count(*) AS parcelles
              FROM parcelle_personne_morale pm {proprietaire_servi.sql_join_forme_precise(db)}
             WHERE upper(trim(pm.forme_juridique)) IN ('STE') GROUP BY 1, 2, 3 ORDER BY 4 DESC""")).mappings()]
        sas = [dict(r) for r in db.execute(text("""
            SELECT pm.idu, pm.denomination, a.forme_juridique AS forme_2025, pm.forme_juridique AS forme_2026
              FROM parcel_veille_succession v
              JOIN parcelle_personne_morale pm ON pm.idu = v.parcelle_id AND pm.siren = v.siren
              LEFT JOIN pm_proprietaires_millesimes a ON a.idu = pm.idu AND a.millesime = 2025
             WHERE upper(trim(pm.forme_juridique)) = 'SAS'
               AND upper(coalesce(a.forme_juridique, '')) <> 'SAS'
             ORDER BY pm.denomination, pm.idu""")).mappings()]
    print(json.dumps({"successions_total_avant": avant, "successions_total_apres": apres,
                      "ecart": apres - avant, "successions_ste_par_societe": par_societe,
                      "toutes_societes_ste_2026": toutes_ste, "passees_en_sas": sas},
                     ensure_ascii=False, indent=1, default=str))


if __name__ == "__main__":
    main()
