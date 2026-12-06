"""PLU-CONTROLE-1 C.2 — zone + hauteur servies par fiche / Gabarit / Dossier PDF, connexion LECTURE SEULE."""
import os, sys, json, logging
logging.disable(logging.WARNING)
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
url = os.environ["LABUSE_DATABASE_URL"]
eng = create_engine(url, connect_args={"options": "-c default_transaction_read_only=on -c statement_timeout=60000 -c timezone=Indian/Reunion"})
from labuse.api.app import _reglement_plu_block
from labuse.gabarit.builder import build_gabarit_input
from labuse.gabarit.engine import compute_gabarit
from labuse.exports import robinet_fiche as rf
from labuse.faisabilite.zone_servie import zone_dominante
def haut(ref):
    for v in (ref or {}).get("regles_valeurs") or []:
        s = json.dumps(v, ensure_ascii=False)
        if "auteur" in s:
            return v.get("valeur") or v.get("texte") or s[:120]
    return None
out = []
for line in sys.stdin:
    idu, commune = line.strip().split("|")
    r = {"idu": idu, "commune": commune}
    with Session(eng) as db:
        try:
            r["carte_filtres_R1"] = db.execute(text("select zone_lib from parcel_zone_plu where idu=:i"), {"i": idu}).scalar()
            pid = db.execute(text("select id from parcels where idu=:i"), {"i": idu}).scalar()
            zs = zone_dominante(db, pid)
            r["zone_servie_R2"] = zs.zone if zs else None
            r["a_cheval"] = getattr(zs, "a_cheval", None)
            blk = _reglement_plu_block(db, idu, commune) or {}
            z0 = (blk.get("zones") or [{}])[0]
            r["fiche_zone"] = z0.get("zone"); r["fiche_hauteur"] = haut(z0); r["fiche_idurba"] = z0.get("idurba")
            d = rf.collecte(db, idu, ["zone_plu_famille", "reglement_plu_bloc"], fiche={"reglement_plu": blk})
            rb = d.get("reglement_plu_bloc"); rb = getattr(rb, "valeur", rb)
            r["dossier_zone"] = (rb or {}).get("zone") if isinstance(rb, dict) else None
            r["dossier_hauteur"] = haut(rb) if isinstance(rb, dict) else None
            b = build_gabarit_input(db, idu)
            if b is None:
                r["gabarit"] = "None"
            else:
                r["gabarit_zone"] = b.raccordement.get("zone")
                r["gabarit_blocage"] = b.blocking[:2]
                mh = b.input.maxHeight
                r["gabarit_hauteur"] = (getattr(mh, "meters", None), getattr(mh, "egoutMeters", None), getattr(mh, "status", None)) if mh else None
                if not b.blocking:
                    g = compute_gabarit(b.input)
                    r["gabarit_hauteur_calc"] = getattr(g, "hauteurReglementaireM", None)
            g2 = rf._gabarit(db, idu)
            r["dossier_s10_served"] = g2.get("served"); r["dossier_s10_motif"] = g2.get("motif")
            r["dossier_s10"] = {k: (v if not isinstance(v, (dict, list)) else str(v)[:80]) for k, v in g2.items() if "haut" in k.lower() or "zone" in k.lower()}
        except Exception as e:
            r["erreur"] = f"{type(e).__name__}: {str(e)[:200]}"
        db.rollback()
    out.append(r)
    print(json.dumps(r, ensure_ascii=False, default=str), flush=True)
