"""Relance ciblée Saint-Paul, transactions indépendantes, conservation sur échec."""
import json, time, os, gzip
from pathlib import Path
from datetime import datetime, timezone
from sqlalchemy import text
from labuse.db import session_factory
from labuse.ingestion import georisques_layers as geo, cartofriches, abf_merimee, sup_gpu, layers_ingest as layers, amenites, catnat
from labuse.connectors.georisques import GeorisquesConnector
from labuse.connectors.cartofriches import CartofrichesConnector
from labuse.connectors.merimee import MerimeeConnector
from labuse.ingestion.run_all import _commune_bbox

OUT=Path('artifacts/imports-fiche-20261205');OUT.mkdir(parents=True,exist_ok=True)
COMMUNE='Saint-Paul';INSEE='97415'
report=[]
def save(): (OUT/'imports.json').write_text(json.dumps(report,ensure_ascii=False,indent=2,default=str))
def stats(db,kinds,global_=False):
 return [dict(r) for r in db.execute(text("SELECT kind,count(*) n, md5(string_agg(md5(coalesce(attrs::text,'') || coalesce(ST_AsEWKB(geom)::text,'')),'' ORDER BY coalesce(attrs::text,''),ST_AsEWKB(geom)::text)) signature FROM spatial_layers WHERE kind=ANY(:k) AND (:g OR commune=:c) GROUP BY kind ORDER BY kind"),{'k':kinds,'g':global_,'c':COMMUNE}).mappings()]
def job(label,kinds,names,fn,global_=False):
 row={'source':label,'perimetre':'La Réunion' if global_ else COMMUNE,'debut':datetime.now(timezone.utc).isoformat()};report.append(row);save();print('DÉBUT',label,flush=True)
 with session_factory()() as db:
  try:
   db.execute(text("SET LOCAL statement_timeout='240s'"));db.execute(text("SET LOCAL lock_timeout='10s'"))
   row['avant']=stats(db,kinds,global_)
   dates=[dict(r) for r in db.execute(text('SELECT name,last_sync_at,updated_at FROM data_sources')).mappings()]
   if kinds:
    backup=db.execute(text("SELECT id,kind,subtype,name,attrs,data_source_id,commune,ST_AsEWKB(geom)::text geom_wkb FROM spatial_layers WHERE kind=ANY(:k) AND (:g OR commune=:c)"),{'k':kinds,'g':global_,'c':COMMUNE}).mappings().all()
    with gzip.open('/tmp/fiche-import-backup-'+str(len(report))+'.json.gz','wt') as out:json.dump([dict(r) for r in backup],out,default=str)
   row['resultat']=fn(db)
   row['apres']=stats(db,kinds,global_)
   old=sum(r['n'] for r in row['avant']);new=sum(r['n'] for r in row['apres'])
   if old and not new:raise RuntimeError('Réponse vide : anciennes données conservées, import non validé')
   # Certains anciens chargeurs touchent toutes les sources Géorisques. Ne dater
   # comme relues que celles effectivement traitées par cette transaction.
   for d in dates:
    if d['name'] in set(geo.KIND_SOURCE.values()) and d['name'] not in names:
     db.execute(text('UPDATE data_sources SET last_sync_at=:s,updated_at=:u WHERE name=:n AND last_sync_at IS DISTINCT FROM :s'),{'s':d['last_sync_at'],'u':d['updated_at'],'n':d['name']})
   db.execute(text('UPDATE data_sources SET last_sync_at=now(),updated_at=now() WHERE name=ANY(:names)'),{'names':names})
   db.commit();row['statut']='réussi';row['contenu_modifie']=row['avant']!=row['apres']
  except Exception as e:
   db.rollback();row['statut']='échec — anciennes données conservées';row['erreur']=f'{type(e).__name__}: {e}'[:600]
 row['fin']=datetime.now(timezone.utc).isoformat();save();print('FIN',label,row['statut'],json.dumps(row.get('resultat') or row.get('erreur'),ensure_ascii=False,default=str),flush=True)

conn=GeorisquesConnector(timeout=25)
job('Géorisques — ICPE',['icpe'],[geo.KIND_SOURCE['icpe']],lambda s:geo.ingest_icpe_commune(s,INSEE,COMMUNE,connector=conn))
job('Géorisques — cavités',['cavite'],[geo.KIND_SOURCE['cavite']],lambda s:geo.ingest_cavites_commune(s,INSEE,COMMUNE,connector=conn))
job('Géorisques — mouvements de terrain',['mvt'],[geo.KIND_SOURCE['mvt']],lambda s:geo.ingest_mvt_commune(s,INSEE,COMMUNE,connector=conn))
job('Géorisques — sols pollués',['sol_pollue'],[geo.KIND_SOURCE['sol_pollue']],lambda s:geo.ingest_sols_pollues_commune(s,INSEE,COMMUNE,connector=conn))
def cat(s):
 r=catnat.ingest_catnat(s,connector=conn,insee_list=[INSEE])
 if r['erreurs'] or not r['communes_ok']:raise RuntimeError(str(r['erreurs']))
 return r
job('Géorisques — CatNat',[],['Géorisques','CatNat (arrêtés GASPAR / Géorisques)'],cat)
job('Cartofriches',['friche'],[cartofriches.SOURCE_NAME],lambda s:cartofriches.ingest_commune(s,INSEE,COMMUNE,connector=CartofrichesConnector(timeout=25)))
job('Monuments historiques',['abf'],[abf_merimee.SOURCE_NAME],lambda s:abf_merimee.ingest(s,connector=MerimeeConnector(timeout=30)),True)
def sup(s):
 sid=s.execute(text('SELECT id FROM data_sources WHERE name=:n'),{'n':sup_gpu.SOURCE_NAME}).scalar()
 def strict_log(msg):
  print(msg,flush=True)
  if '⚠' in msg:raise RuntimeError('Import SUP incomplet : '+msg)
 return sup_gpu.ingest_commune(s,COMMUNE,source_id=sid,log=strict_log)
job('Servitudes GPU',['sup'],[sup_gpu.SOURCE_NAME],sup)
def potentiel(s):
 s.execute(text("DELETE FROM spatial_layers WHERE kind='potentiel_foncier' AND commune=:c"),{'c':COMMUNE})
 return layers.ingest_potentiel_foncier(s,INSEE,COMMUNE,None,layers._source_ids(s))
job('Potentiel foncier Région',['potentiel_foncier'],[layers.KIND_SOURCE['potentiel_foncier']],potentiel)
def osm(s):
 bbox=_commune_bbox(s,COMMUNE)
 if not bbox:raise RuntimeError('Emprise communale absente')
 r=amenites.ingest_poi_commune(s,COMMUNE,bbox)
 # Le calcul des distances est nécessaire pour les consommateurs de parcel_amenites.
 r['parcelles_recalculees']=amenites.compute_amenites_commune(s,COMMUNE)
 return r
job('OpenStreetMap — équipements',['amenite'],['OpenStreetMap / Overpass'],osm)
# RNE nécessite un compte valide ; aucun secret n'est affiché ni enregistré.
from labuse.connectors.inpi_rne import InpiRneConnector
try:
 inpi=InpiRneConnector()
 configured=bool(inpi._user and inpi._pwd)
except Exception:configured=False
report.append({'source':'INPI RNE','statut':'prêt pour relance' if configured else 'bloqué — identifiants INPI absents','perimetre':COMMUNE});save()
print('INPI_IDENTIFIANTS_PRESENTS',configured,flush=True)
