"""SOURCES-FIX-4 §3.3 — pose `commune_geometrie` (colonne + trigger) sur les 5 tables de points et remplit
les lignes existantes. Base du Mac. Journal : docs/audit-2026-12/SOURCES-FIX-4/lot-a-nuit/commune_geometrie.json"""
import json
import time

from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from labuse.db import make_engine
from labuse.ingestion import commune_geometrie as cg

eng = make_engine()
pose = cg.ensure_commune_geometrie(eng)
print("posé sur :", pose, flush=True)
with eng.connect() as c:
    e = cg.etat(c)
if not all(v["colonne"] and v["trigger"] for v in e.values()):
    raise SystemExit(f"colonne non posée : {e}")
s = sessionmaker(bind=eng)()
s.execute(text("SET statement_timeout='600s'"))
res = {}
for t in cg.TABLES:
    t0 = time.time()
    n = cg.remplir(s, t)
    s.execute(text("SET statement_timeout='600s'"))
    res[t] = {"remplies": n, **cg.ecarts(s, t), "duree_s": round(time.time() - t0)}
    print(t, res[t], flush=True)
open("docs/audit-2026-12/SOURCES-FIX-4/lot-a-nuit/commune_geometrie.json", "w").write(json.dumps(res, ensure_ascii=False, indent=1))
