import json,re,httpx
from pathlib import Path
from sqlalchemy import text
from labuse.db import session_factory
from labuse.faisabilite.residuel import compute_residuel
from labuse.faisabilite.residuel_runs import served_run_seq
from labuse.api.served_cascade import served_cascade_lines
from labuse.api.app import _q_v2_fiche,_fiche_cache_json
from labuse import manifeste
from labuse.api.tiles import tuiles_etat
OUT=Path('artifacts/bp0978-actualisation-20261205');IDU='97415000BP0978'
old=json.loads((OUT/'fiche-avant.json').read_text());h=httpx.get('http://127.0.0.1:8000/parcels/'+IDU,timeout=240);h.raise_for_status();f=h.json();(OUT/'fiche-apres.json').write_text(json.dumps(f,ensure_ascii=False,indent=2))
r={'idu':IDU,'blocs_avant':len(old),'blocs_apres':len(f),'blocs_perdus':sorted(set(old)-set(f)),'blocs_modifies':[k for k in f if f[k]!=old.get(k)]}
r['valeurs_sdp']={'potentiel':f['potentiel_a_batir']['sdp_restante_m2'],'transformation':f['potentiel_transformation']['sdp_residuelle_m2'],'chaine_calcul':f['potentiel_transformation']['calcul']['sdp_residuelle_m2'],'analyse_labuse':f['analyse_labuse']['sdp_residuelle_m2'],'renouvellement':f['renouvellement']['sdp_residuelle_m2']}
r['note_ancien_recalcul']=f['potentiel_transformation']['surface_calcul_note']
def old_values(x,p=''):
 out=[]
 if isinstance(x,dict):
  for k,v in x.items():out+=old_values(v,p+'.'+k)
 elif isinstance(x,list):
  for i,v in enumerate(x):out+=old_values(v,p+f'[{i}]')
 elif (isinstance(x,(int,float)) and x==1143) or (isinstance(x,str) and re.search(r'(?<!\d)1\s?143(?!\d)',x)):out.append(p)
 return out
r['anciennes_valeurs_1143']=old_values(f)
r['blocs_informations_preserves']={k:f[k]==old[k] for k in ['filiation','cartofriches','le_bien','reglement_plu','data_sources']}
with session_factory()() as db:
 row=db.execute(text('SELECT p.id,r.* FROM parcels p JOIN parcel_residuel r ON r.parcel_id=p.id WHERE p.idu=:i'),{'i':IDU}).mappings().one()
 r['run_servi']=served_run_seq(db);r['manifeste_residuel']=manifeste.lire()['residuel_run_seq'];r['recalcul']=compute_residuel(db,row['id'])
 r['cascade_document']=[x for x in served_cascade_lines(db,IDU) if x['layer_name']=='residuel_socle']
 r['tuiles']=tuiles_etat(db)
 r['archive_ancienne_valeur']=db.execute(text('SELECT sdp_residuelle_m2 FROM parcel_residuel_runs WHERE run_seq=17 AND parcel_id=:p'),{'p':row['id']}).scalar()
 direct=json.loads(_fiche_cache_json(_q_v2_fiche(db,IDU)))
 r['ecarts_calcul_direct']=[k for k in direct if k!='viabilisation' and direct[k]!=f.get(k)]
 r['carte']=dict(db.execute(text('SELECT sdp_residuelle_m2 FROM mvt_parcels WHERE idu=:i'),{'i':IDU}).mappings().one())
(OUT/'verification.json').write_text(json.dumps(r,ensure_ascii=False,indent=2,default=str))
assert set(r['valeurs_sdp'].values())=={1151},r['valeurs_sdp']
assert not r['blocs_perdus'] and not r['anciennes_valeurs_1143'] and not r['note_ancien_recalcul']
assert all(r['blocs_informations_preserves'].values())
assert r['run_servi']==r['manifeste_residuel']==18 and r['archive_ancienne_valeur']==1143
assert not r['ecarts_calcul_direct'],r['ecarts_calcul_direct']
assert not r['tuiles']['perime']
assert r['carte']['sdp_residuelle_m2']==1151
print(json.dumps({k:v for k,v in r.items() if k not in ['recalcul','tuiles']},ensure_ascii=False,indent=2,default=str),flush=True)
