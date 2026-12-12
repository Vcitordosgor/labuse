import json,time,collections,httpx
from pathlib import Path
from sqlalchemy import text,event
from labuse.db import session_factory
from labuse.couche_intersection import fraiche,serv_version,filtre_kinds
from labuse.api.app import _DISPOSITIFS_SQL,_DISPOSITIFS_SQL_MAT,_dispositifs_block,_q_v2_fiche,_fiche_cache_json
out=Path('artifacts/servitudes-cache-20261205');idu='97415000BP0978'
def bag(rows):return collections.Counter(json.dumps(dict(r),sort_keys=True,default=str) for r in rows)
with session_factory()() as db:
 assert fraiche(db)
 preparation=db.execute(text("SELECT count(*),bool_and(ST_Equals(sl.geom_2975,ST_Collect(ARRAY[ST_UnaryUnion(ST_CollectionExtract(sl.geom_2975,3)),ST_UnaryUnion(ST_CollectionExtract(sl.geom_2975,2)),ST_UnaryUnion(ST_CollectionExtract(sl.geom_2975,1))]))) FROM spatial_layers sl WHERE "+filtre_kinds()+" AND ST_GeometryType(sl.geom_2975)='ST_GeometryCollection'")).one()
 assert preparation[1] is not False,'La préparation modifie un périmètre'
 ids={r[0] for r in db.execute(text('SELECT min(id) FROM parcels GROUP BY commune'))}
 ids.update(r[0] for r in db.execute(text("SELECT id FROM parcels WHERE idu IN ('97415000BP0978','97415000BP0979','97415000BP0980','97415000BW2027')")))
 ids.update(r[0] for r in db.execute(text('SELECT min(parcel_id) FROM parcel_couche_intersection GROUP BY kind,subtype')))
 pids=sorted(ids)
 db.execute(text('CREATE TEMP TABLE audit_serv_live ON COMMIT DROP AS WITH raw AS MATERIALIZED(SELECT p.id AS parcel_id,sl.id AS layer_id,sl.kind,sl.subtype,ST_Intersection(p.geom_2975,sl.geom_2975) AS g FROM parcels p JOIN spatial_layers sl ON ST_Intersects(p.geom_2975,sl.geom_2975) AND '+filtre_kinds()+' WHERE p.id=ANY(:ids)) SELECT *,ST_Area(g) AS area_m2 FROM raw'),{'ids':pids})
 comparison=db.execute(text('WITH cached AS(SELECT * FROM parcel_couche_intersection WHERE parcel_id=ANY(:ids)) SELECT count(*) AS total,count(*) FILTER(WHERE e.parcel_id IS NULL OR c.parcel_id IS NULL) AS missing,count(*) FILTER(WHERE NOT ST_Equals(e.g,c.geom_2975)) AS geometry_differences,coalesce(max(abs(e.area_m2-c.area_m2)),0) AS max_area_delta,count(*) FILTER(WHERE e.kind IS DISTINCT FROM c.kind OR e.subtype IS DISTINCT FROM c.subtype) AS metadata_differences FROM audit_serv_live e FULL JOIN cached c USING(parcel_id,layer_id)'),{'ids':pids}).mappings().one()
 assert comparison['missing']==comparison['geometry_differences']==comparison['metadata_differences']==0,dict(comparison)
 assert comparison['max_area_delta']<=1e-8,dict(comparison)
 t0=time.perf_counter();raw_live=db.execute(_DISPOSITIFS_SQL,{'idu':idu}).mappings().all();live_ms=round((time.perf_counter()-t0)*1000,2)
 t0=time.perf_counter();raw_cache=db.execute(_DISPOSITIFS_SQL_MAT,{'idu':idu}).mappings().all();cache_ms=round((time.perf_counter()-t0)*1000,2)
 assert bag([{**r,'part':round(float(r['part'] or 0)*100,1)} for r in raw_live])==bag([{**r,'part':round(float(r['part'] or 0)*100,1)} for r in raw_cache])
 duplicate=db.execute(text('SELECT count(*) FROM (SELECT parcel_id,layer_id FROM parcel_couche_intersection GROUP BY 1,2 HAVING count(*)>1) d')).scalar()
 orphan=db.execute(text('SELECT count(*) FROM parcel_couche_intersection i LEFT JOIN parcels p ON p.id=i.parcel_id LEFT JOIN spatial_layers sl ON sl.id=i.layer_id WHERE p.id IS NULL OR sl.id IS NULL')).scalar()
 counts=[dict(r) for r in db.execute(text('SELECT kind,count(*) AS intersections,count(DISTINCT parcel_id) AS parcelles FROM parcel_couche_intersection GROUP BY kind ORDER BY kind')).mappings()]
 assert duplicate==orphan==0
 # Lecture directe dans un nouveau processus : sélection effective du cache frais.
 reads=[]
 def trace_cache(conn,cursor,statement,parameters,context,executemany):
  if 'JOIN parcel_couche_intersection pci' in statement:reads.append(True)
 event.listen(db.bind,'before_cursor_execute',trace_cache)
 try:direct=json.loads(_fiche_cache_json(_q_v2_fiche(db,idu)))
 finally:event.remove(db.bind,'before_cursor_execute',trace_cache)
 assert reads,'La fiche ne lit pas le cache matérialisé'
 (out/'fiche-calcul-direct.json').write_text(json.dumps(direct,ensure_ascii=False,indent=2))
 result={'dispositifs_bp0978_ms':{'calcul_direct':live_ms,'cache':cache_ms},'collections_preparees_sans_changement_de_perimetre':preparation[0],'fiche_lit_cache_materialise':True,'cache_frais':True,'version':serv_version(db),'parcelles_temoin':len(pids),'intersections_temoin':comparison['total'],'ecart_surface_max_m2':comparison['max_area_delta'],'egalite_geometrique_ST_Equals':True,'egalite_dispositifs_bp0978':True,'doublons':duplicate,'orphelins':orphan,'comptages':counts}
 print('Cache et calcul direct identiques.',flush=True)
h=httpx.get('http://127.0.0.1:8000/parcels/'+idu,timeout=240);h.raise_for_status();after=h.json();before=json.loads((out/'fiche-avant.json').read_text())
(out/'fiche-apres.json').write_text(json.dumps(after,ensure_ascii=False,indent=2))
result.update(blocs_avant=len(before),blocs_apres=len(after),blocs_perdus=sorted(set(before)-set(after)),blocs_modifies=[k for k in before if before[k]!=after.get(k)],ecarts_lecture_directe=[k for k in direct if k!='viabilisation' and direct[k]!=after.get(k)])
result['sdp']={k:after[k][v] for k,v in [('potentiel_a_batir','sdp_restante_m2'),('potentiel_transformation','sdp_residuelle_m2'),('analyse_labuse','sdp_residuelle_m2'),('renouvellement','sdp_residuelle_m2')]}
(out/'verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2,default=str))
assert not result['blocs_perdus'] and not result['ecarts_lecture_directe'],result
assert set(result['blocs_modifies'])<= {'viabilisation'},result['blocs_modifies']
assert set(result['sdp'].values())=={1151}
for other in (before,direct):
 assert {k:v for k,v in other['viabilisation'].items() if k!='computed_at'}=={k:v for k,v in after['viabilisation'].items() if k!='computed_at'},'Contenu viabilisation modifié'
result['verification_reussie']=True
(out/'verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2,default=str))
print(json.dumps(result,ensure_ascii=False,indent=2),flush=True)
