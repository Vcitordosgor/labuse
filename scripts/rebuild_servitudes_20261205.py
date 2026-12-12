import json,time,httpx
from concurrent.futures import ThreadPoolExecutor,as_completed
import labuse.couche_intersection as ci
from pathlib import Path
from sqlalchemy import text
from labuse.db import session_factory
from labuse.couche_intersection import build,fraiche,serv_version
out=Path('artifacts/servitudes-cache-20261205')
if not (out/'fiche-avant.json').exists():
 h=httpx.get('http://127.0.0.1:8000/parcels/97415000BP0978',timeout=240);h.raise_for_status()
 (out/'fiche-avant.json').write_text(json.dumps(h.json(),ensure_ascii=False,indent=2))

def parallel_exact(db,a,b,kind_filter,groupes,cible=ci._STAGING):
 # Partition disjointe des identifiants : mêmes fonctions, géométries et arguments.
 sql=ci.tranche_sql(kind_filter,cible).replace('WHERE p.id >= :a AND p.id < :b','WHERE p.id >= :a AND p.id < :b AND mod(p.id, 6) = :shard')
 def worker(shard):
  with session_factory()() as worker_db:
   worker_db.execute(text("SET max_parallel_workers_per_gather=0"))
   n=worker_db.execute(text(sql),{'a':a,'b':b,'lids':groupes[0],'reps':groupes[1],'shard':shard}).rowcount or 0
   worker_db.commit()
   print(f'Partition {shard+1}/6 terminée : {n} intersections',flush=True)
   return n
 with ThreadPoolExecutor(max_workers=6) as pool:
  return sum(f.result() for f in as_completed([pool.submit(worker,k) for k in range(6)]))
ci.inserer_tranche=parallel_exact
with session_factory()() as db:
 before=serv_version(db)
 oldmeta=[dict(r) for r in db.execute(text('SELECT * FROM parcel_couche_intersection_meta')).mappings()]
 oldcount=db.execute(text('SELECT count(*) FROM parcel_couche_intersection')).scalar()
 (out/'etat-avant.json').write_text(json.dumps({'version_sources':before,'meta':oldmeta,'lignes':oldcount},default=str,indent=2))
 start=time.monotonic()
 n=build(db,chunk=500000,log=lambda s:print(s,flush=True))
 assert fraiche(db) and serv_version(db)==before
 result={'lignes':n,'version':before,'cache_frais':True,'secondes':round(time.monotonic()-start,2)}
 (out/'reconstruction.json').write_text(json.dumps(result,indent=2));print(result,flush=True)
