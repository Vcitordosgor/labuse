"""Vérification réelle HTTP/cache et calcul direct après correction Cartofriches."""
import json
from pathlib import Path
from datetime import datetime, timezone
import httpx
from sqlalchemy import text
from labuse.db import session_factory
from labuse.api.app import _q_v2_fiche, _fiche_cache_json
from labuse.api.fiche_blocs3 import cartofriches
from labuse.cascade.context import EvalContext, ParcelRef
from labuse.cascade.layers.etage1 import FricheLayer
from labuse.fraicheur_caches import _etat_tuyau_subdivise
OUT=Path('artifacts/cartofriches-correction-20261205')
report={'checked_at':datetime.now(timezone.utc).isoformat(),'parcelles':[]}
def normalized(value):
 d=json.loads(json.dumps(value));d.pop('analyse_labuse',None)
 if isinstance(d.get('viabilisation'),dict):d['viabilisation'].pop('computed_at',None)
 return d
for idu in ['97415000BW2027','97415000BP0979']:
 print('Lecture HTTP',idu,flush=True)
 r=httpx.get('http://127.0.0.1:8000/parcels/'+idu,timeout=240);r.raise_for_status();served=r.json()
 (OUT/(idu+'.json')).write_text(json.dumps(served,ensure_ascii=False,indent=2))
 with session_factory()() as db:
  db.execute(text("SET LOCAL statement_timeout='240s'"))
  fresh=json.loads(_fiche_cache_json(_q_v2_fiche(db,idu)))
  a,b=normalized(served),normalized(fresh)
  differences=[k for k in set(a)|set(b) if a.get(k)!=b.get(k)]
  row={'idu':idu,'ecarts_http_calcul_direct':differences,'cartofriches':served.get('cartofriches'),'nombre_blocs':len(served),'nombre_sources':len(served.get('data_sources',[]))}
  print('Comparaison',idu,differences,flush=True)
  assert not differences,differences
  if idu.endswith('BP0979'):
   assert any(f['site_id']=='97415_42876' and f['rattachement']=='point_indicatif' for f in served['cartofriches']['friches'])
  else:
   previous=json.loads(Path('artifacts/verification-sources-20261205/fiche-apres.json').read_text())
   row['blocs_absents_depuis_avant']=sorted(set(previous)-set(served));assert not row['blocs_absents_depuis_avant']
   row['blocs_modifies_depuis_avant']=[k for k in a if a[k]!=normalized(previous).get(k)]
   old=previous.get('data_sources',[]);new=served.get('data_sources',[])
   row['sources_avant']=len(old);assert len(new)>=len(old)
  parcel=db.execute(text('SELECT id,idu,commune FROM parcels WHERE idu=:i'),{'i':idu}).mappings().one()
  verdict=FricheLayer().evaluate(ParcelRef(**parcel),EvalContext(db),{'spatial_kind':'friche','bonus_key':'friche','magnitude_avec_projet':1,'magnitude_sans_projet':.6})
  row['controle_courant']={'resultat':verdict.result.value,'detail':verdict.detail}
  cache=db.execute(text('SELECT computed_at,cle_fraicheur FROM fiche_cache WHERE idu=:i'),{'i':idu}).mappings().first()
  row['cache']=dict(cache) if cache else None
  report['parcelles'].append(row)
 with session_factory()() as db:
  report['etat_cache_carte']=_etat_tuyau_subdivise(db)
 (OUT/'verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2,default=str))
print('Vérification terminée',flush=True)
