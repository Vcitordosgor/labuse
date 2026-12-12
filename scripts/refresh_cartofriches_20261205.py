"""Import réel de l'export courant et contrôle de conservation, avant commit."""
import json
from pathlib import Path
from datetime import datetime, timezone
from sqlalchemy import text
from labuse.db import session_factory, engine
from labuse.ingestion.cartofriches import ingest_commune
from labuse.connectors.cartofriches import CartofrichesConnector
from labuse.models import ensure_spatial_layers_sub
from labuse.api.couches_tuyau import build_tuyau_subdivise
OUT=Path('artifacts/cartofriches-correction-20261205');OUT.mkdir(parents=True,exist_ok=True)
def snapshot(db):
 return [dict(r) for r in db.execute(text("SELECT attrs,ST_AsGeoJSON(geom)::json geometry FROM spatial_layers WHERE commune='Saint-Paul' AND kind='friche' ORDER BY attrs->>'site_id'")).mappings()]
report={'started_at':datetime.now(timezone.utc).isoformat()}
with session_factory()() as db:
 db.execute(text("SET LOCAL statement_timeout='240s'"))
 before=snapshot(db);(OUT/'avant.json').write_text(json.dumps(before,ensure_ascii=False,indent=2))
 connector=CartofrichesConnector(timeout=30)
 report['count']=ingest_commune(db,'97415','Saint-Paul',connector=connector)
 after=snapshot(db)
 ids={r['attrs']['site_id']:r for r in after}
 assert len(ids)==len(after)==10
 checks=[]
 for old in before:
  new=ids[old['attrs']['site_id']]
  retained={'attrs':{k:v for k,v in old['attrs'].items() if k!='previous_imports'},'geometry':old['geometry']} in new['attrs']['previous_imports']
  assert retained
  assert old['geometry']==new['geometry'], old['attrs']['site_id']
  checks.append({'site_id':old['attrs']['site_id'],'original_conserve':retained,'geometrie_inchangee':True})
 assert ids['97415_42876']['attrs']['refcad']==['97415000BP0235']
 report.update(export=connector.export_metadata,conservation=checks,added=sorted(set(ids)-{r['attrs']['site_id'] for r in before}))
 (OUT/'apres.json').write_text(json.dumps(after,ensure_ascii=False,indent=2))
 db.commit()
print('Import validé :',report['count'],'sites ; originaux et géométries conservés',flush=True)
(OUT/'import.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
print('Actualisation du cache spatial cascade',flush=True)
report['spatial_layers_sub']=ensure_spatial_layers_sub(engine())
print('Actualisation du cache carte',flush=True)
with session_factory()() as db:
 db.execute(text("SET statement_timeout='600s'"))
 report['tuyau_subdivise']=build_tuyau_subdivise(db)
report['finished_at']=datetime.now(timezone.utc).isoformat()
(OUT/'import.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
print('Caches reconstruits',flush=True)
