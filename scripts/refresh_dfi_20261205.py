"""Import DFI Réunion, sauvegarde intégrale et contrôle avant validation."""
import gzip,json,httpx
from pathlib import Path
from datetime import datetime,timezone
from sqlalchemy import text
from labuse.db import session_factory
from labuse.ingestion.dfi import ingest_dfi,SOURCE_NAME
OUT=Path('artifacts/dfi-import-20261205');OUT.mkdir(parents=True,exist_ok=True)
url='https://www.data.gouv.fr/api/1/datasets/agregation-des-fichiers-de-documents-de-filiation-informatises-dfi-des-parcelles/'
r=httpx.get(url,timeout=45);r.raise_for_status();metadata=r.json();(OUT/'catalogue.json').write_text(json.dumps(metadata,ensure_ascii=False,indent=2))
resource=next(r for r in metadata['resources'] if r.get('format')=='parquet')
report={'source':resource,'import_started':datetime.now(timezone.utc).isoformat()}
with session_factory()() as db:
 db.execute(text("SET LOCAL statement_timeout='240s'"))
 before=[dict(r) for r in db.execute(text('SELECT * FROM dfi_filiation')).mappings()]
 with gzip.open(OUT/'dfi-avant.json.gz','wt') as f:json.dump(before,f,ensure_ascii=False,default=str)
 print('Sauvegarde',len(before),'liens',flush=True)
 db.execute(text('CREATE TEMP TABLE dfi_avant AS SELECT * FROM dfi_filiation'))
 report['resultat']=ingest_dfi(db,url=resource['url'])
 cols='insee,identifiant_dfi,nature,date_validation,idu_mere,idu_fille'
 missing=[dict(r) for r in db.execute(text(f'SELECT {cols} FROM dfi_avant EXCEPT SELECT {cols} FROM dfi_filiation')).mappings()]
 (OUT/'anciens-liens-non-repris.json').write_text(json.dumps(missing,ensure_ascii=False,indent=2,default=str))
 report['anciens_liens_non_repris']=len(missing)
 # Toute ancienne version est sauvegardée ; ne pas mêler au référentiel courant
 # des événements retirés ou corrigés par le producteur.
 assert db.execute(text("SELECT count(*) FROM dfi_filiation WHERE idu_mere='97415000BP0235' AND idu_fille IN ('97415000BP0978','97415000BP0979','97415000BP0980') AND date_validation='2026-02-16'")).scalar()==3
 report['avant']=len(before)
 db.execute(text("UPDATE data_sources SET source_millesime=:m,source_horizon_at=:d,last_sync_at=now(),updated_at=now(),documentation_url=:u WHERE name=:n"),{'m':'Situation octobre 2026 — publication du 09/11/2026','d':resource['last_modified'],'u':url.replace('/api/1',''),'n':SOURCE_NAME})
 db.commit()
report['import_finished']=datetime.now(timezone.utc).isoformat();(OUT/'verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2,default=str));print(report,flush=True)
