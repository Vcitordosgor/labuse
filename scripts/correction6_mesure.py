#!/usr/bin/env python3
"""CORRECTION-6 — mesure (lecture seule) des sous-lots traités : 6.B (fenêtre 12 mois, 24 communes),
6.C (communes exemptées SRU sorties du composite), 6.G (parcelles qui gagnent une contrainte 37
« programme imposé »), garde-fou q_v20. Sortie : docs/audit-2026-11/correction-6/mesure.json"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

URL = "postgresql+psycopg://openclaw@localhost:5432/labuse"


def main() -> int:
    eng = create_engine(URL, connect_args={"options": "-c default_transaction_read_only=on -c statement_timeout=0"})
    with Session(eng) as db:
        q = lambda: [str(x) for x in db.execute(text(  # noqa: E731
            "SELECT count(*), sum(hashtext(row(parcelle_id,p_raw,percentile,rang,tier)::text)::bigint) "
            "FROM parcel_p_score_v2 WHERE run_id='q_v20'")).one()]
        q0 = q()
        b1 = {r[0]: {"avant_outil": r[1], "apres": r[2]} for r in db.execute(text(
            "WITH m AS (SELECT max(date) mx FROM sitadel_permits) SELECT commune, "
            "count(*) FILTER (WHERE date >= (SELECT mx FROM m) - interval '12 months'), "
            "count(*) FILTER (WHERE date > (SELECT mx FROM m) - interval '12 months') "
            "FROM sitadel_permits WHERE commune IS NOT NULL GROUP BY 1 ORDER BY 1"))}
        c1 = [dict(r) for r in db.execute(text(
            "SELECT insee, commune, round(greatest(objectif_pct - taux_lls, 0), 1) AS deficit_avant "
            "FROM commune_contexte_sru WHERE statut = 'exemptee' ORDER BY insee")).mappings()]
        g2 = db.execute(text(
            "SELECT count(DISTINCT p.idu) FROM spatial_layers sl JOIN parcels p "
            "ON ST_Intersects(sl.geom_2975, p.geom_2975) WHERE sl.kind='plu_gpu_prescription' "
            "AND sl.subtype='37' AND coalesce(sl.attrs->>'libelle', sl.name) ~* 'logements?' "
            "AND coalesce(sl.attrs->>'libelle', sl.name) ~ '[0-9]+ *%'")).scalar()
        out = {"q_v20_avant": q0, "q_v20_apres": q(),
               "B1_communes_qui_changent": {k: v for k, v in b1.items() if v["avant_outil"] != v["apres"]},
               "B1_communes": len(b1), "C1_exemptees_sorties_du_composite": c1,
               "G2_parcelles_gagnant_contrainte_37_programme": g2}
    Path("docs/audit-2026-11/correction-6").mkdir(parents=True, exist_ok=True)
    Path("docs/audit-2026-11/correction-6/mesure.json").write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str))
    print(json.dumps({k: (v if k != "B1_communes_qui_changent" else len(v)) for k, v in out.items()}, ensure_ascii=False, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
