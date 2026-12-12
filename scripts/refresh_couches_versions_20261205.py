"""Comparaison au service courant et remplacement protégé des couches de Saint-Paul."""
import json,gzip,hashlib
from pathlib import Path
from datetime import datetime,timezone
from sqlalchemy import text
from labuse.db import session_factory
from labuse.ingestion import layers_ingest as layers
from labuse.ingestion.run_all import _commune_bbox
from labuse.connectors.wfs import WfsConnector
OUT=Path('artifacts/audit-versions-fiche-20261205');report=[]
def save(): (OUT/'imports-couches.json').write_text(json.dumps(report,ensure_ascii=False,indent=2,default=str))
class CompleteWfs(WfsConnector):
 def fetch_layer(self,*args,**kw):
  fc=super().fetch_layer(*args,**kw)
  if kw.get('sort_by') or kw.get('start_index'): return fc
  matched=fc.get('numberMatched',len(fc.get('features',[])))
  if str(matched).isdigit() and int(matched)>len(fc.get('features',[])):
   features=list(fc['features']);seen={f.get('id') for f in features}
   while len(features)<int(matched):
    nxt=super().fetch_layer(*args,**{**kw,'start_index':len(features)})
    more=nxt.get('features',[])
    if not more or any(f.get('id') in seen for f in more):raise RuntimeError('Pagination WFS incomplète ou dupliquée')
    seen.update(f.get('id') for f in more);features.extend(more)
   if len(features)!=int(matched):raise RuntimeError('Compte WFS incohérent')
   fc['features']=features
  return fc
layers.WfsConnector=CompleteWfs
jobs=[('foret_publique',layers.ingest_foret_publique),('ocs_ge',layers.ingest_ocsge),('safer',layers.ingest_rpg_agricole),('ens',layers.ingest_espaces_proteges),('water',lambda s,b,c,r,ids:layers.ingest_bdtopo(s,b,c,r,ids,'water','BDTOPO_V3:surface_hydrographique')),('voirie',lambda s,b,c,r,ids:layers.ingest_bdtopo(s,b,c,r,ids,'voirie','BDTOPO_V3:troncon_de_route')),('batiment',layers.ingest_batiments)]
with session_factory()() as db: bbox=_commune_bbox(db,'Saint-Paul')
for kind,fn in jobs:
 row={'couche':kind,'perimetre':'Saint-Paul','debut':datetime.now(timezone.utc).isoformat()};report.append(row);save();print('DÉBUT',kind,flush=True)
 with session_factory()() as db:
  try:
   db.execute(text("SET LOCAL statement_timeout='240s'"));db.execute(text("SET LOCAL lock_timeout='10s'"))
   sids=layers._source_ids(db)
   where="kind=:k AND commune='Saint-Paul'" + (" AND data_source_id=:sid" if kind=='ens' else '')
   params={'k':kind,'sid':sids.get('INPN / patrinat — espaces protégés')}
   def snapshot():return [dict(r) for r in db.execute(text('SELECT subtype,name,attrs,data_source_id,ST_AsEWKB(geom)::text geom_wkb FROM spatial_layers WHERE '+where),params).mappings()]
   before=snapshot();row['avant']=len(before)
   with gzip.open(OUT/(kind+'-avant.json.gz'),'wt') as out:json.dump(before,out,ensure_ascii=False)
   db.execute(text('DELETE FROM spatial_layers WHERE '+where),params)
   row['resultat']=fn(db,bbox,'Saint-Paul',None,sids)
   after=snapshot();row['apres']=len(after)
   if before and len(after)<len(before)*.8:raise RuntimeError('Baisse de volume supérieure à 20 % : version précédente conservée')
   canon=lambda rows:sorted(json.dumps(r,sort_keys=True,ensure_ascii=False) for r in rows)
   row['contenu_modifie']=canon(before)!=canon(after)
   if row['contenu_modifie']:
    db.commit();row['statut']='actualisé'
   else: db.rollback();row['statut']='identique au service courant'
   # Date de lecture distincte d'une date d'édition non fournie par le WFS.
   sid=next((x['data_source_id'] for x in after if x['data_source_id']),None)
   if sid and kind!='batiment' and kind not in ('water','voirie'):
    db.execute(text('UPDATE data_sources SET last_sync_at=now(),updated_at=now() WHERE id=:i'),{'i':sid});db.commit()
  except Exception as exc:
   db.rollback();row['statut']='non remplacé — ancien contenu conservé';row['erreur']=str(exc)[:700]
 row['fin']=datetime.now(timezone.utc).isoformat();save();print('FIN',kind,row['statut'],row.get('avant'),row.get('apres'),row.get('erreur',''),flush=True)
