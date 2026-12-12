"""Version complète du résiduel, avec recalcul limité à BP0978 et conservation du run précédent."""
import json,time,shutil,httpx
from pathlib import Path
from sqlalchemy import text
from labuse.db import session_factory
from labuse.faisabilite.residuel import compute_residuel,compute_residuel_batch
from labuse.faisabilite.residuel_runs import served_run_seq,create_run
from labuse import manifeste
OUT=Path('artifacts/bp0978-actualisation-20261205');OUT.mkdir(exist_ok=True)
IDU='97415000BP0978';r={'idu':IDU};start=time.monotonic()
h=httpx.get('http://127.0.0.1:8000/parcels/'+IDU,timeout=240);h.raise_for_status();(OUT/'fiche-avant.json').write_text(json.dumps(h.json(),ensure_ascii=False,indent=2))
if manifeste.chemin().exists():shutil.copy2(manifeste.chemin(),OUT/'manifeste-avant.json')
with session_factory()() as db:
 db.execute(text("SET LOCAL statement_timeout='240s'"))
 old=served_run_seq(db);r['run_precedent']=old
 pid=db.execute(text('SELECT id FROM parcels WHERE idu=:i'),{'i':IDU}).scalar_one()
 before=dict(db.execute(text('SELECT * FROM parcel_residuel WHERE parcel_id=:p'),{'p':pid}).mappings().one());r['avant']=before
 current=compute_residuel(db,pid);r['recalcul']=current
 assert current.get('disponible') and current['sdp_residuelle_m2']==1151,current
 new=create_run(db,'BP0978 — actualisation ciblée du 05/12/2026',note=f'Copie intégrale du run {old}. Seule BP0978 est recalculée avec les sources courantes ; autres lignes et dates conservées. Autorisation utilisateur de publication.');r['run_candidat']=new
 cols=[x[0] for x in db.execute(text("SELECT column_name FROM information_schema.columns WHERE table_schema=current_schema() AND table_name='parcel_residuel_runs' AND column_name<>'run_seq' ORDER BY ordinal_position"))]
 sqlcols=','.join('"'+c+'"' for c in cols)
 r['lignes_recopiees']=db.execute(text(f'INSERT INTO parcel_residuel_runs (run_seq,{sqlcols}) SELECT :new,{sqlcols} FROM parcel_residuel_runs WHERE run_seq=:old'),{'new':new,'old':old}).rowcount
 r['calcul_batch']=compute_residuel_batch(db,[pid],new)
 assert r['calcul_batch']['calcules']==1 and r['calcul_batch']['erreurs']==0
 after=dict(db.execute(text('SELECT * FROM parcel_residuel_runs WHERE run_seq=:n AND parcel_id=:p'),{'n':new,'p':pid}).mappings().one());r['apres']=after
 assert after['sdp_residuelle_m2']==1151
 diff=db.execute(text(f'''SELECT count(*) FROM ((SELECT {sqlcols} FROM parcel_residuel_runs WHERE run_seq=:old AND parcel_id<>:p EXCEPT SELECT {sqlcols} FROM parcel_residuel_runs WHERE run_seq=:new AND parcel_id<>:p) UNION ALL (SELECT {sqlcols} FROM parcel_residuel_runs WHERE run_seq=:new AND parcel_id<>:p EXCEPT SELECT {sqlcols} FROM parcel_residuel_runs WHERE run_seq=:old AND parcel_id<>:p)) d'''),{'new':new,'old':old,'p':pid}).scalar()
 assert diff==0;r['ecarts_autres_parcelles']=diff
 assert served_run_seq(db)==old
 db.execute(text('UPDATE residuel_runs SET computed_at_min=(SELECT min(computed_at) FROM parcel_residuel_runs WHERE run_seq=:n),computed_at_max=(SELECT max(computed_at) FROM parcel_residuel_runs WHERE run_seq=:n),duree_s=:d WHERE run_seq=:n'),{'n':new,'d':int(time.monotonic()-start)})
 db.commit()
(OUT/'candidat.json').write_text(json.dumps(r,ensure_ascii=False,indent=2,default=str));print('Candidat prêt',new,'ancien',old,'copie',r['lignes_recopiees'],'écarts autres parcelles',diff,flush=True)
