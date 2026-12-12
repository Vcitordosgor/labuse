import json,gzip
from pathlib import Path
from sqlalchemy import text
from labuse.db import engine,session_factory
from labuse.models import ensure_spatial_layers_sub
from labuse.api.couches_tuyau import build_tuyau_subdivise
from labuse.faisabilite.viabilisation_build import build_viabilisation
OUT=Path('artifacts/audit-versions-fiche-20261205');r={}
def save(): (OUT/'derives.json').write_text(json.dumps(r,ensure_ascii=False,indent=2,default=str))
with session_factory()() as db:
 for table in ['parcel_bati_emprise','parcel_viabilisation']:
  with gzip.open(OUT/(table+'-avant.jsonl.gz'),'wb') as out:
   with db.connection().connection.driver_connection.cursor() as c:
    with c.copy(f'COPY (SELECT row_to_json(t) FROM {table} t) TO STDOUT') as cp:
     for block in cp:out.write(bytes(block))
print('Sauvegardes dérivés terminées',flush=True)
r['spatial_layers_sub']=ensure_spatial_layers_sub(engine());save();print('Subdivision terminée',flush=True)
with session_factory()() as db:
 db.execute(text("SET statement_timeout='900s'"));db.commit()
 r['tuyau_subdivise']=build_tuyau_subdivise(db);save();print('Cache spatial terminé',flush=True)
 r['viabilisation']=build_viabilisation(db,communes=['Saint-Paul']);save();print('Viabilisation terminée',flush=True)
