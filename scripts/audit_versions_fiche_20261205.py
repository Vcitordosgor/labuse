"""Lecture des versions amont, sans notification ni modification des données."""
import json,concurrent.futures,dataclasses
from pathlib import Path
from datetime import datetime,timezone
from sqlalchemy import text
from labuse.db import session_factory
from labuse.sentinelle import sonder_ligne
OUT=Path('artifacts/audit-versions-fiche-20261205');OUT.mkdir(parents=True,exist_ok=True)
names=set()
for p in Path('artifacts/dfi-import-20261205').glob('974*.json'):
 names.update(x['nom'] for x in json.loads(p.read_text())['data_sources'])
with session_factory()() as db:
 rows=[dict(r) for r in db.execute(text('SELECT d.id,d.name,d.source_millesime,d.last_sync_at,d.documentation_url,v.methode,v.url_version,v.selecteur,v.dernier_entete,v.url_temoin_2 FROM data_sources d LEFT JOIN source_veille v ON v.source_id=d.id WHERE d.name=ANY(:n) ORDER BY d.name'),{'n':sorted(names)}).mappings()]
(OUT/'catalogue-avant.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2,default=str))
def check(r):
 s=sonder_ligne(r,r['source_millesime'])
 x={**r,'sonde':dataclasses.asdict(s),'verifie_le':datetime.now(timezone.utc).isoformat()}
 print(r['name'],s.statut,s.vu,s.message,flush=True)
 return x
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
 results=list(pool.map(check,rows))
(OUT/'sondes.json').write_text(json.dumps(results,ensure_ascii=False,indent=2,default=str))
