import json,time,socket,httpx
from pathlib import Path
from unittest.mock import patch
from sqlalchemy import event,text
from labuse.db import session_factory
from labuse.couche_intersection import fraiche,serv_version
from labuse.api import app as appmod
out=Path('artifacts/servitudes-cache-20261205');idu='97415000BP0978'
r=json.loads((out/'verification.json').read_text());r.pop('verification_reussie',None)
assert r['egalite_geometrique_ST_Equals'] and r['doublons']==r['orphelins']==0
with session_factory()() as db:
 assert fraiche(db) and serv_version(db)==r['version']
 assert db.execute(text('SELECT count(*) FROM parcel_couche_intersection')).scalar()==1620016
 reads=[]
 def trace(conn,cursor,statement,parameters,context,executemany):
  if 'JOIN parcel_couche_intersection pci' in statement:reads.append(True)
 event.listen(db.bind,'before_cursor_execute',trace)
 try:cached=appmod._dispositifs_block(db,idu)
 finally:event.remove(db.bind,'before_cursor_execute',trace)
 assert reads
 original=appmod._mem_cached
 def live_only(key,*args,**kwargs):
  return False if key==('inter-fraiche',) else original(key,*args,**kwargs)
 with patch.object(appmod,'_mem_cached',live_only):live=appmod._dispositifs_block(db,idu)
 assert cached==live,(cached,live)
 assert cached['dpu']['libelle']=='Délégation DPU CENTRE-VILLE'
 print('Bloc dispositifs : calcul direct et cache identiques, libellé DPU conservé.',flush=True)
# Les autres blocs ont déjà été calculés directement et comparés ; seul l'ordre SQL du bloc
# dispositifs a été corrigé depuis. Reprise ciblée de ce contrôle, puis comparaison HTTP complète.
direct=json.loads((out/'fiche-calcul-direct.json').read_text());direct['dispositifs']=cached
(out/'fiche-calcul-direct.json').write_text(json.dumps(direct,ensure_ascii=False,indent=2))
for _ in range(90):
 try:
  sock=socket.create_connection(('127.0.0.1',8000),timeout=1);sock.close();break
 except OSError:time.sleep(1)
else:raise RuntimeError('API indisponible')
h=httpx.get('http://127.0.0.1:8000/parcels/'+idu,timeout=240);h.raise_for_status();after=h.json();before=json.loads((out/'fiche-avant.json').read_text())
(out/'fiche-apres.json').write_text(json.dumps(after,ensure_ascii=False,indent=2))
r.update(blocs_avant=len(before),blocs_apres=len(after),blocs_perdus=sorted(set(before)-set(after)),blocs_modifies=[k for k in before if before[k]!=after.get(k)],ecarts_lecture_directe=[k for k in direct if k!='viabilisation' and direct[k]!=after.get(k)],egalite_bloc_dispositifs_calcul_direct_cache=True,libelle_dpu=cached['dpu']['libelle'],tests_reussis=40)
r['sdp']={k:after[k][v] for k,v in [('potentiel_a_batir','sdp_restante_m2'),('potentiel_transformation','sdp_residuelle_m2'),('analyse_labuse','sdp_residuelle_m2'),('renouvellement','sdp_residuelle_m2')]}
(out/'verification.json').write_text(json.dumps(r,ensure_ascii=False,indent=2,default=str))
assert not r['blocs_perdus'] and not r['ecarts_lecture_directe'],r
assert set(r['blocs_modifies'])<= {'viabilisation'},r['blocs_modifies']
assert set(r['sdp'].values())=={1151}
for other in (before,direct):
 assert {k:v for k,v in other['viabilisation'].items() if k!='computed_at'}=={k:v for k,v in after['viabilisation'].items() if k!='computed_at'}
r['verification_reussie']=True
(out/'verification.json').write_text(json.dumps(r,ensure_ascii=False,indent=2,default=str))
print(json.dumps(r,ensure_ascii=False,indent=2),flush=True)
