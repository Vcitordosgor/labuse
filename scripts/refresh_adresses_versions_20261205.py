"""Actualisation protégée des référentiels d'adresses ; archives intégrales avant remplacement."""
import json,gzip,httpx
from pathlib import Path
from datetime import datetime,timezone
from sqlalchemy import text
from labuse.db import session_factory
from labuse.ingestion import ban_adresses as ban,ban_plus
OUT=Path('artifacts/audit-versions-fiche-20261205');OUT.mkdir(parents=True,exist_ok=True)
report=[]
def save(): (OUT/'imports-adresses.json').write_text(json.dumps(report,ensure_ascii=False,indent=2,default=str))
def backup(db,table):
 with gzip.open(OUT/(table+'-avant.jsonl.gz'),'wb') as out:
  with db.connection().connection.driver_connection.cursor() as cur:
   with cur.copy(f'COPY (SELECT row_to_json(t) FROM {table} t) TO STDOUT') as cp:
    for block in cp: out.write(bytes(block))
 print('Sauvegardé',table,flush=True)
for name,tables in [('BAN',['adresses','adresse_parcelles','parcel_adresse']),('BAN PLUS',['ban_plus_liens'])]:
 row={'source':name,'debut':datetime.now(timezone.utc).isoformat(),'perimetre':'La Réunion'};report.append(row);save()
 try:
  with session_factory()() as db:
   db.execute(text("SET LOCAL statement_timeout='600s'"));db.execute(text("SET LOCAL lock_timeout='10s'"))
   row['avant']={t:db.execute(text(f'SELECT count(*) FROM {t}')).scalar() for t in tables}
   for table in tables: backup(db,table)
   if name=='BAN':
    resp=httpx.head(ban.BAN_URL,timeout=45,follow_redirects=True);resp.raise_for_status();row['fichier']={'url':str(resp.url),'last_modified':resp.headers.get('last-modified'),'etag':resp.headers.get('etag')}
    csv=ban.download_ban_csv(OUT/'ban',timeout_s=90,essais=2)
    row['resultat']=ban.ingest_ban(db,csv)
    source='Base Adresse Nationale'
   else:
    row['resultat']=ban_plus.ingest_ban_plus(db)
    source=ban_plus.SOURCE_BAN_PLUS
   row['apres']={t:db.execute(text(f'SELECT count(*) FROM {t}')).scalar() for t in tables}
   db.execute(text("UPDATE data_sources SET last_sync_at=now(),updated_at=now(),source_millesime=:m WHERE name=:n"),{'n':source,'m':'Export BAN du 04/12/2026' if name=='BAN' else 'Service IGN relu le 05/12/2026 ; édition non datée'})
   db.commit();row['statut']='actualisé'
 except Exception as exc:
  row['statut']='échec — anciennes données conservées';row['erreur']=str(exc)[:800]
 row['fin']=datetime.now(timezone.utc).isoformat();save();print(name,row['statut'],row.get('resultat') or row.get('erreur'),flush=True)
