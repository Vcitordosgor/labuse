import json,httpx
from email.utils import parsedate_to_datetime
from pathlib import Path
from sqlalchemy import text
from labuse.db import session_factory
from labuse.ingestion import ban_adresses as ban
OUT=Path('artifacts/audit-versions-fiche-20261205');r={'source':'BAN','perimetre':'La Réunion','sauvegarde':'adresses-avant.jsonl.gz'}
try:
 h=httpx.head(ban.BAN_URL,timeout=45,follow_redirects=True);h.raise_for_status();r['fichier']={'url':str(h.url),'last_modified':h.headers.get('last-modified'),'etag':h.headers.get('etag')}
 with session_factory()() as db:
  db.execute(text("SET LOCAL statement_timeout='1200s'"))
  r['avant']={t:db.execute(text(f'SELECT count(*) FROM {t}')).scalar() for t in ['adresses','adresse_parcelles','parcel_adresse']}
  r['resultat']=ban.ingest_ban(db,OUT/'ban/adresses-974.csv')
  r['apres']={t:db.execute(text(f'SELECT count(*) FROM {t}')).scalar() for t in ['adresses','adresse_parcelles','parcel_adresse']}
  # Last-Modified date le fichier diffusé, pas la saisie de chaque adresse.
  d=parsedate_to_datetime(h.headers['last-modified']).date() if h.headers.get('last-modified') else None
  mill='Export BAN du '+d.strftime('%d/%m/%Y') if d else 'Base évolutive — édition non datée'
  db.execute(text("UPDATE data_sources SET source_millesime=:m,last_sync_at=now(),updated_at=now() WHERE name='Base Adresse Nationale'"),{'m':mill});db.commit()
  r['statut']='actualisé'
except Exception as e:r['statut']='échec — version précédente conservée';r['erreur']=str(e)[:2000]
(OUT/'ban-relance.json').write_text(json.dumps(r,ensure_ascii=False,indent=2,default=str));print(r,flush=True)
