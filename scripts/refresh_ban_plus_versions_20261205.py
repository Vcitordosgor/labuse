import json,gzip,concurrent.futures,math,httpx,time
from pathlib import Path
from sqlalchemy import text
from labuse.db import session_factory
from labuse.ingestion import ban_plus as b
OUT=Path('artifacts/audit-versions-fiche-20261205');pages=OUT/'ban-plus-pages';pages.mkdir(exist_ok=True)
base={'SERVICE':'WFS','VERSION':'2.0.0','REQUEST':'GetFeature','TYPENAMES':b.TYPENAME,'COUNT':b.PAGE,'OUTPUTFORMAT':'application/json','BBOX':b.BBOX_974,'SORTBY':'id_adr,id_bat'}
r={'source':'BAN PLUS','perimetre':'La Réunion'}
def fetch(start):
 if (pages/f'{start}.json.gz').exists():return start
 for attempt in range(3):
  try:
   h=httpx.get(b.WFS,params={**base,'STARTINDEX':start},timeout=120);h.raise_for_status();d=h.json()
   assert int(d['numberMatched'])==total
   assert len(d['features'])==min(b.PAGE,total-start)
   with gzip.open(pages/f'{start}.json.gz','wt') as f:json.dump(d,f)
   return start
  except Exception:
   if attempt==2:raise
   time.sleep(2)
try:
 h=httpx.get(b.WFS,params={**base,'COUNT':1},timeout=90);h.raise_for_status();total=int(h.json()['numberMatched']);r['nombre_amont']=total
 with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
  for n,_ in enumerate(pool.map(fetch,range(0,total,b.PAGE)),1):
   if n%10==0:print('Pages vérifiées',n,'/',math.ceil(total/b.PAGE),flush=True)
 seen=set()
 for start in range(0,total,b.PAGE):
  with gzip.open(pages/f'{start}.json.gz','rt') as f:d=json.load(f)
  for v in d['features']:
   key=v['id'];assert key not in seen;seen.add(key)
 assert len(seen)==total
 class CachedClient:
  def get(self,url,params):
   start=params['STARTINDEX']
   if start>=total:d={'features':[]}
   else:
    with gzip.open(pages/f'{start}.json.gz','rt') as f:d=json.load(f)
   return httpx.Response(200,json=d,request=httpx.Request('GET',url))
 with session_factory()() as db:
  db.execute(text("SET LOCAL statement_timeout='600s'"));r['avant']=db.execute(text('SELECT count(*) FROM ban_plus_liens')).scalar()
  r['resultat']=b.ingest_ban_plus(db,client=CachedClient(),log=lambda *_:None)
  r['apres']=db.execute(text('SELECT count(*) FROM ban_plus_liens')).scalar();assert r['apres']==total
  db.execute(text("UPDATE data_sources SET source_millesime='BAN PLUS — édition non datée du service IGN',last_sync_at=now(),updated_at=now() WHERE name=:n"),{'n':b.SOURCE_BAN_PLUS});db.commit();r['statut']='actualisé'
except Exception as e:r['statut']='échec — version précédente conservée';r['erreur']=str(e)[:1500]
(OUT/'ban-plus-relance.json').write_text(json.dumps(r,ensure_ascii=False,indent=2));print(r,flush=True)
