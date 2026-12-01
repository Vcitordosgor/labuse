#!/usr/bin/env python3
"""Écritures AUTORISÉES le 30/11/2026 (CORRECTION-5 et 6) dans labuse : sauvegarde datée
`<table>_bak_correction2__<suffixe>`, empreintes avant/après, retour arrière.

  PYTHONPATH=src python scripts/ecritures_c5_c6.py appliquer --lot owner_enrichment --autorise
  PYTHONPATH=src python scripts/ecritures_c5_c6.py appliquer --lot comparateur --autorise
  PYTHONPATH=src python scripts/ecritures_c5_c6.py appliquer --lot couverture --autorise
  PYTHONPATH=src python scripts/ecritures_c5_c6.py appliquer --lot caches --autorise
  PYTHONPATH=src python scripts/ecritures_c5_c6.py retour --lot <lot> --bak <suffixe> --autorise

Lots :
  · owner_enrichment : `rafraichir_owner_enrichment` (Recherche d'entreprises, ≈ 10 000 SIREN, upsert par
    SIREN) ; retour = TRUNCATE + INSERT depuis la sauvegarde (jamais DELETE … WHERE fetched_at, cf. A-AUTORISER).
  · comparateur : purge `comparateur_raw_cache` (le déficit SRU des communes exemptées n'y est plus compté).
  · couverture : recalcul `plu_couverture` (scripts/mesure_couverture_plu_outil_plu_fix_1.py, upsert).
  · caches : purge `fiche_cache`, `commune_contexte_cache` (sinon l'ancien texte reste servi).
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

sys.path.insert(0, "scripts")
from correction2_ecritures import empreinte, retour_arriere, sauvegarder  # noqa: E402

LABUSE = "postgresql+psycopg://openclaw@localhost:5432/labuse"
REPRISE_DEPUIS: str | None = None
THROTTLE = 0.3
TABLES = {"owner_enrichment": ["owner_enrichment"], "comparateur": ["comparateur_raw_cache"],
          "couverture": ["plu_couverture"], "caches": ["fiche_cache", "commune_contexte_cache"]}


def _appliquer(db, lot: str) -> dict:
    if lot == "owner_enrichment":
        from labuse.connectors.recherche_entreprises import RechercheEntreprisesConnector
        from labuse.ingestion.score_v_fetch import rafraichir_owner_enrichment, sirens_proprietaires
        sirens = sirens_proprietaires(db)
        if REPRISE_DEPUIS:   # reprise : saute les SIREN déjà rafraîchis depuis le début du lot
            faits = {r[0] for r in db.execute(text(
                "SELECT siren FROM owner_enrichment WHERE fetched_at >= CAST(:d AS timestamptz)"),
                {"d": REPRISE_DEPUIS})}
            sirens = [x for x in sirens if x not in faits]
            print(f"reprise depuis {REPRISE_DEPUIS} : {len(faits)} déjà rafraîchis, {len(sirens)} restants",
                  flush=True)
        conn = RechercheEntreprisesConnector(throttle_s=THROTTLE)
        tot = {"requetes": 0, "trouves": 0, "introuvables": 0, "pauses_429": 0}
        for k in range(0, len(sirens), 200):
            part = sirens[k:k + 200]
            for essai in range(6):
                try:
                    r = rafraichir_owner_enrichment(db, part, connector=conn, log=lambda *_: None)
                    break
                except RuntimeError as exc:          # 429 persistant : pause longue, puis même tranche
                    db.rollback()
                    tot["pauses_429"] += 1
                    print(f"  pause 120 s ({exc})", flush=True)
                    time.sleep(120)
            else:
                raise RuntimeError(f"API refusée 6 fois de suite à la tranche {k}")
            for c in ("requetes", "trouves", "introuvables"):
                tot[c] += r[c]
            print(f"  … {min(k + 200, len(sirens))}/{len(sirens)} {tot}", flush=True)
        return {"sirens": len(sirens), **tot}
    if lot in ("comparateur", "caches"):
        out = {}
        for t in TABLES[lot]:
            out[t] = db.execute(text(f"DELETE FROM {t}")).rowcount
        db.commit()
        return {"lignes_purgees": out}
    if lot == "couverture":
        r = subprocess.run([sys.executable, "scripts/mesure_couverture_plu_outil_plu_fix_1.py"],
                           capture_output=True, text=True)
        print(r.stdout[-4000:], r.stderr[-2000:])
        if r.returncode:
            raise RuntimeError(f"recalcul plu_couverture en échec ({r.returncode})")
        return {"sortie": r.stdout.strip().splitlines()[-3:]}
    raise ValueError(lot)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["appliquer", "retour"])
    ap.add_argument("--lot", choices=sorted(TABLES), required=True)
    ap.add_argument("--autorise", action="store_true")
    ap.add_argument("--bak")
    ap.add_argument("--reprise-depuis", help="owner_enrichment : saute les SIREN rafraîchis depuis cette date")
    ap.add_argument("--sans-sauvegarde", action="store_true",
                    help="reprise d'un lot déjà sauvegardé (la sauvegarde d'origine reste celle du retour)")
    a = ap.parse_args()
    global REPRISE_DEPUIS
    REPRISE_DEPUIS = a.reprise_depuis
    if not a.autorise:
        print("✗ --autorise exigé")
        return 2
    eng = create_engine(LABUSE, poolclass=NullPool)
    with eng.connect() as conn, Session(bind=conn) as db:
        db.execute(text("SET statement_timeout = 0"))
        if a.action == "retour":
            for t in TABLES[a.lot]:
                bak = f"{t}_bak_correction2__{a.bak}"[:63]
                retour_arriere(db, t, bak)
                print(t, "restaurée depuis", bak, empreinte(db, t))
            db.commit()
            return 0
        suffixe = time.strftime("%Y%m%d_%H%M%S")
        avant = {t: empreinte(db, t) for t in TABLES[a.lot]}
        baks = ({} if a.sans_sauvegarde else {t: sauvegarder(db, t, suffixe) for t in TABLES[a.lot]})
        db.commit()
        r = _appliquer(db, a.lot)
        db.commit()
        apres = {t: empreinte(db, t) for t in TABLES[a.lot]}
    print(json.dumps({"bak_suffixe": suffixe, "baks": baks, "avant": avant, "apres": apres, "resultat": r},
                     default=str, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
