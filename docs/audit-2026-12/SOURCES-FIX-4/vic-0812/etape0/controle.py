import json, sys
from sqlalchemy import text
from sqlalchemy.orm import Session
from labuse.db import make_engine
from labuse.faisabilite.db import parcel_faisabilite
IDUS = ["97413000CD0373","97415000HK0110","97411000DP0423","97415000HK0152","97415000EZ0274",
        "97408000BM0061","97408000BL0045","97415000DI0852","97415000DI0308","97411000AY0464","97408000AP0762"]
eng = make_engine()
out = {}
for idu in IDUS:
    s = Session(eng)
    try:
        s.execute(text("SET TRANSACTION READ ONLY")); s.execute(text("SET LOCAL statement_timeout='120s'"))
        pid = s.execute(text("SELECT id FROM parcels WHERE idu=:i"), {"i": idu}).scalar()
        r = parcel_faisabilite(s, pid); f = r[1] if r else None
        out[idu] = None if f is None else {"sdp": (f.fourchette or {}).get("surface_plancher_m2"), "verdict": (f.verdict or "")[:90]}
    except Exception as e:
        out[idu] = {"erreur": f"{type(e).__name__}: {e}"[:200]}
    finally:
        try: s.rollback()
        except Exception: pass
        s.close()
print(json.dumps(out, ensure_ascii=False))
