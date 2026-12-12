import json,httpx
from pathlib import Path
from sqlalchemy import text
from labuse.db import session_factory
from labuse.api.fiche_blocs3 import cartofriches
OUT=Path('artifacts/dfi-import-20261205');checks=[]
children=['97415000BP0978','97415000BP0979','97415000BP0980']
for idu in children+['97415000BW2027']:
 print('HTTP',idu,flush=True)
 r=httpx.get('http://127.0.0.1:8000/parcels/'+idu,timeout=240);r.raise_for_status();f=r.json()
 source=next(x for x in f['data_sources'] if x['nom'].startswith('DFI —'))
 assert 'octobre 2026' in source['millesime'] and source['date_import'].startswith('2026-12-05')
 (OUT/(idu+'.json')).write_text(json.dumps(f,ensure_ascii=False,indent=2))
 with session_factory()() as db:
  assert f['cartofriches']==cartofriches(db,idu)
  if idu in children:
   site=next(x for x in f['cartofriches']['friches'] if x['site_id']=='97415_42876')
   assert site['rattachement']=='filiation_confirmee'
   assert site['references_cadastrales']==['97415000BP0235']
   assert [x['idu'] for x in site['filiation']]==children
   assert site['point_sur_parcelles']==['97415000BP0979']
   assert f['filiation']['meres'][0]['idu']=='97415000BP0235'
  else:
   before=json.loads(Path('artifacts/cartofriches-correction-20261205/97415000BW2027.json').read_text())
   assert set(before)<=set(f)
   assert len(f['data_sources'])>=len(before['data_sources'])
  checks.append({'idu':idu,'blocs':len(f),'sources':len(f['data_sources']),'bloc_http_identique_lecture_directe':True,'filiation':f['filiation']})
 print('Vérifié',idu,flush=True)
with session_factory()() as db:
 before=json.loads(Path('artifacts/cartofriches-correction-20261205/apres.json').read_text())
 now={r['attrs']['site_id']:dict(r) for r in db.execute(text("SELECT attrs,ST_AsGeoJSON(geom)::json geometry FROM spatial_layers WHERE commune='Saint-Paul' AND kind='friche'")).mappings()}
 assert len(now)==10
 assert all(now[r['attrs']['site_id']]==r for r in before)
report={'fiches':checks,'cartofriches_10_enregistrements_et_geometries_strictement_inchanges':True}
(OUT/'verification-fiches.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
print('Conservation des 10 sites intégrale',flush=True)
