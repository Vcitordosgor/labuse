import gzip,json
from pathlib import Path
from sqlalchemy import text
from labuse.db import session_factory
from labuse.renouvellement import build
out=Path('artifacts/bp0978-actualisation-20261205')
with session_factory()() as db:
    rows=[dict(r) for r in db.execute(text('SELECT * FROM parcel_renouvellement ORDER BY idu')).mappings()]
    with gzip.open(out/'renouvellement-avant.json.gz','wt') as f:json.dump(rows,f,default=str)
    result=build(db,commit=False,log=print)
    row=dict(db.execute(text("SELECT * FROM parcel_renouvellement WHERE idu='97415000BP0978'")).mappings().one())
    assert row['sdp_residuelle_m2']==row['sdp_nette_m2']==1151,row
    db.execute(text("INSERT INTO mvt_meta (key,value,updated_at) VALUES ('renouvellement_residuel_seq','18',now()) ON CONFLICT(key) DO UPDATE SET value=excluded.value,updated_at=excluded.updated_at"))
    db.commit()
    (out/'renouvellement-publication.json').write_text(json.dumps({'build':result,'bp0978':row,'archive_lignes':len(rows)},default=str,ensure_ascii=False,indent=2))
    print(row,flush=True)
