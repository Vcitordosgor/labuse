import os, sys, json, logging, dataclasses
logging.disable(logging.WARNING)
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
eng = create_engine(os.environ["LABUSE_DATABASE_URL"], connect_args={"options": "-c default_transaction_read_only=on -c statement_timeout=60000"})
from labuse.faisabilite.db import parcel_faisabilite
for idu in sys.argv[1:]:
    with Session(eng) as db:
        pid = db.execute(text("select id from parcels where idu=:i"), {"i": idu}).scalar()
        r = parcel_faisabilite(db, pid)
        if not r: print(idu, None); continue
        ctx, f = r
        d = dataclasses.asdict(f) if dataclasses.is_dataclass(f) else vars(f)
        keep = {k: v for k, v in d.items() if any(s in k.lower() for s in ("haut", "zone", "sdp", "logement", "niveau", "estim", "calib", "statut", "source"))}
        print(idu, json.dumps({k: (v if not isinstance(v, (dict, list)) else str(v)[:100]) for k, v in keep.items()}, ensure_ascii=False, default=str)[:1500])
        print("  constructibilite:", db.execute(text("select row_to_json(c)::text from parcel_constructibilite c where parcel_id=:p"), {"p": pid}).scalar() or "—")
        db.rollback()
