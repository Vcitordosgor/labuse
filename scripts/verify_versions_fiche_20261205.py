import json,httpx
from pathlib import Path
from sqlalchemy import text
from labuse.db import session_factory
from labuse.api.app import _q_v2_fiche,_fiche_cache_json
from labuse.fraicheur_caches import _etat_tuyau_subdivise
from labuse.faisabilite.viabilisation_build import bati_emprise_fraicheur,viabilisation_fraicheur
OUT=Path('artifacts/audit-versions-fiche-20261205');r={'fiches':[]}
ids=['97415000BW2027','97415000BP0978','97415000BP0979','97415000BP0980']
def norm(v):
 d=json.loads(json.dumps(v));d.pop('analyse_labuse',None)
 if isinstance(d.get('viabilisation'),dict):d['viabilisation'].pop('computed_at',None)
 return d
for i in ids:
 h=httpx.get('http://127.0.0.1:8000/parcels/'+i,timeout=240);h.raise_for_status();f=h.json()
 (OUT/(i+'.json')).write_text(json.dumps(f,ensure_ascii=False,indent=2))
 old=json.loads((Path('artifacts/dfi-import-20261205')/(i+'.json')).read_text())
 with session_factory()() as db:
  direct=json.loads(_fiche_cache_json(_q_v2_fiche(db,i)))
 a,b=norm(f),norm(direct)
 row={'idu':i,'blocs':len(f),'sources':len(f['data_sources']),'blocs_perdus':sorted(set(old)-set(f)),'sources_perdues':sorted({x['nom'] for x in old['data_sources']}-{x['nom'] for x in f['data_sources']}),'ecarts_http_lecture_directe':[k for k in set(a)|set(b) if a.get(k)!=b.get(k)],'cartofriches_identique':f['cartofriches']==old['cartofriches'],'filiation_identique':f['filiation']==old['filiation'],'blocs_actualises':[k for k in f if norm(old).get(k)!=a.get(k)]}
 r['fiches'].append(row);print(row,flush=True)
with session_factory()() as db:
 r['cache_spatial']=_etat_tuyau_subdivise(db);r['cache_bati']=bati_emprise_fraicheur(db);r['cache_viabilisation']=viabilisation_fraicheur(db)
 before=json.loads(Path('artifacts/cartofriches-correction-20261205/apres.json').read_text())
 now={x['attrs']['site_id']:dict(x) for x in db.execute(text("SELECT attrs,ST_AsGeoJSON(geom)::json geometry FROM spatial_layers WHERE commune='Saint-Paul' AND kind='friche'")).mappings()}
 r['cartofriches_10_sites_preserves']=len(now)==10 and all(now[x['attrs']['site_id']]==x for x in before)
 r['dfi_total']=db.execute(text('SELECT count(*) FROM dfi_filiation')).scalar()
(OUT/'verification-finale.json').write_text(json.dumps(r,ensure_ascii=False,indent=2,default=str));print('Contrôles enregistrés',flush=True)
