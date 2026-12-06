import os, json, logging
logging.disable(logging.WARNING)
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
eng = create_engine(os.environ["LABUSE_DATABASE_URL"], connect_args={"options": "-c default_transaction_read_only=on -c statement_timeout=60000"})
from labuse.api.app import _reglement_plu_block
from labuse.gabarit.builder import build_gabarit_input
with Session(eng) as db:
    for idu, c in (("97410000BW0967", "Saint-Benoît"), ("97417000BE0017", "Saint-Philippe")):
        b = _reglement_plu_block(db, idu, c)
        z = b["zones"][0]
        print(idu, "zones:", [(x.get("zone"), x.get("part"), x.get("idurba")) for x in b["zones"]], "calibree", z.get("calibree"), "| note:", (z.get("note") or "")[:120])
        print("  hauteur:", [v for v in z.get("regles_valeurs") or [] if "auteur" in json.dumps(v, ensure_ascii=False)][:1])
        print("  famille", b.get("zone_famille"), "constructible_neuf", b.get("constructible_neuf"), "depublie", b.get("depublie"))
    g = build_gabarit_input(db, "97410000BW0967")
    print("gabarit SB maxHeight:", g.input.maxHeight, "| rules:", [ (r.id, r.integrationStatus, (r.detail or "")[:80]) for r in g.input.applicableRules if "aut" in (r.label or "")][:2])
    db.rollback()
