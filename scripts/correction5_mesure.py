#!/usr/bin/env python3
"""CORRECTION-5 LOT 2 — mesure AVANT / APRÈS (lecture seule de `labuse`, aucun courrier envoyé).

  --cache   : comptes sur le cache ACTUEL (SQL) : SIREN propriétaires radiés / siège fermé, parcelles,
              lignes Successions marquées, blocs à tête radiée.
  --courrier N --sortie f.json : `resoudre_destinataire` sur N parcelles PM (graine « correction-5 ») avec le
              code importé (PYTHONPATH = code d'avant ou code corrigé) → classes ; `--comparer a b`.
  --simule N : cache SIMULÉ rafraîchi : N SIREN propriétaires (graine) relus à l'API Recherche
              d'entreprises (≤ 7 req/s, client générique), SANS écrire ; changements d'état, extrapolés.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
import time
from collections import Counter
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

URL = "postgresql+psycopg://openclaw@localhost:5432/labuse"
SORTIE = Path("docs/audit-2026-11/correction-5")


def ro():
    sys.path.insert(0, str(Path(__file__).parent))
    from api_lecture_seule import _DDL_IDEMPOTENTE
    from sqlalchemy import event
    eng = create_engine(URL, poolclass=NullPool,
                        connect_args={"options": "-c default_transaction_read_only=on -c statement_timeout=0"})

    @event.listens_for(eng, "before_cursor_execute", retval=True)
    def _n(conn, cursor, statement, parameters, context, executemany):  # noqa: ARG001
        if _DDL_IDEMPOTENTE.match(statement or ""):
            return "SELECT 1", ({} if isinstance(parameters, dict) else ())
        return statement, parameters
    return Session(eng)


_PROPRIOS = """SELECT DISTINCT siren FROM parcelle_personne_morale WHERE siren ~ '^[0-9]{9}$'"""


def m_cache(db) -> dict:
    r = db.execute(text(f"""
        WITH s AS ({_PROPRIOS}),
        e AS (SELECT DISTINCT ON (o.siren) o.siren, o.payload FROM owner_enrichment o JOIN s USING (siren)
              ORDER BY o.siren, o.fetched_at DESC)
        SELECT (SELECT count(*) FROM s) proprietaires, count(*) enrichis,
               count(*) FILTER (WHERE payload->>'etat_administratif'='C') radies,
               count(*) FILTER (WHERE payload->'siege'->>'etat_administratif'='F') siege_ferme,
               count(*) FILTER (WHERE payload->'siege'->>'etat_administratif'='F'
                                 AND payload->>'etat_administratif'='A') siege_ferme_actives
        FROM e""")).mappings().one()
    parc = db.execute(text("""
        WITH e AS (SELECT DISTINCT ON (siren) siren, payload FROM owner_enrichment ORDER BY siren, fetched_at DESC)
        SELECT count(DISTINCT p.idu) FROM parcelle_personne_morale p JOIN e USING (siren)
        WHERE e.payload->>'etat_administratif'='C' OR e.payload->'siege'->>'etat_administratif'='F'""")).scalar()
    from labuse.api import modules
    s = modules._calcul_successions(db, None, None, 1, 0)
    sr = modules._calcul_successions(db, None, None, 10000, 0, radiees=True)
    sir_rad = {i.get("proprio", {}).get("siren") for i in sr["items"]} - {None}
    blocs = db.execute(text("""
        WITH e AS (SELECT DISTINCT ON (siren) siren, payload FROM owner_enrichment ORDER BY siren, fetched_at DESC)
        SELECT count(*) FROM parcel_blocs b JOIN e USING (siren) WHERE e.payload->>'etat_administratif'='C'""")).scalar()
    sans_enrich = db.execute(text(f"""SELECT count(*) FROM ({_PROPRIOS}) s
        WHERE NOT EXISTS (SELECT 1 FROM owner_enrichment o WHERE o.siren = s.siren)""")).scalar()
    return {**dict(r), "parcelles_societe_radiee_ou_siege_ferme": parc, "proprietaires_sans_enrichissement": sans_enrich,
            "successions_lignes": s["total"], "successions_lignes_radiees": s["n_societes_radiees"],
            "successions_siren_radies": len(sir_rad), "blocs_tete_radiee": blocs}


def m_courrier(db, n: int) -> dict:
    from labuse.courrier_adressage import resoudre_destinataire
    pool = [r[0] for r in db.execute(text(
        "SELECT DISTINCT idu FROM parcelle_personne_morale WHERE siren ~ '^[0-9]{9}$' ORDER BY 1"))]
    random.seed("correction-5")
    ech = ["97410000AI0652", "97411000ES0132", "97416000CD0062"] + random.sample(pool, n)
    out = {}
    for idu in ech:
        try:
            r = resoudre_destinataire(db, idu)
            out[idu] = {"bloque": r.get("bloque"), "code": r.get("code"), "type": r.get("type"),
                        "motif": r.get("motif"), "adresse": r.get("adresse_envoi")}
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            out[idu] = {"erreur": type(exc).__name__}
    return out


def m_simule(db, n: int) -> dict:
    from labuse.connectors.recherche_entreprises import RechercheEntreprisesConnector
    from labuse.societe_etat import etat_depuis_payload, etat_societe_batch
    sirens = [r[0] for r in db.execute(text(_PROPRIOS + " ORDER BY 1"))]
    random.seed("correction-5")
    ech = sorted(set(random.sample(sirens, n)) | {"398216812", "229740014", "339793523"})
    cache = etat_societe_batch(db, ech)
    conn = RechercheEntreprisesConnector()
    ch, frais, err = Counter(), {}, 0
    for s in ech:
        t0 = time.time()
        try:
            rec = conn.fetch_by_siren(s)
        except Exception:  # noqa: BLE001
            err += 1
            continue
        e = etat_depuis_payload(rec) if rec else None
        frais[s] = e
        avant = (cache[s]["etat"], cache[s]["siege_ferme"])
        apres = (e["etat"], e["siege_ferme"]) if e else ("introuvable", False)
        if avant != apres:
            ch[f"{avant} → {apres}"] += 1
        time.sleep(max(0.0, 1 / 7 - (time.time() - t0)))
    total = len(sirens)
    return {"echantillon": len(ech), "erreurs": err, "changements": dict(ch),
            "taux_changement": round(sum(ch.values()) / max(1, len(ech) - err), 4),
            "extrapolation_sur_proprietaires": round(sum(ch.values()) / max(1, len(ech) - err) * total),
            "proprietaires": total,
            "temoins": {s: frais.get(s) for s in ("398216812", "229740014", "339793523")}}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", action="store_true")
    ap.add_argument("--courrier", type=int)
    ap.add_argument("--simule", type=int)
    ap.add_argument("--comparer", nargs=2)
    ap.add_argument("--sortie")
    a = ap.parse_args()
    SORTIE.mkdir(parents=True, exist_ok=True)
    if a.comparer:
        A, B = (json.loads(Path(x).read_text()) for x in a.comparer)
        tr = Counter(f"{A[k].get('code') or ('adressé' if not A[k].get('bloque') else '?')} → "
                     f"{B[k].get('code') or ('adressé' if not B[k].get('bloque') else '?')}" for k in A if A[k] != B.get(k))
        r = {"parcelles": len(A), "changent": sum(tr.values()), "transitions": dict(tr)}
    else:
        with ro() as db:
            q0 = list(db.execute(text("SELECT count(*), sum(hashtext(row(parcelle_id,p_raw,percentile,rang,tier)::text)::bigint) "
                                      "FROM parcel_p_score_v2 WHERE run_id='q_v20'")).one())
            r = m_cache(db) if a.cache else (m_courrier(db, a.courrier) if a.courrier else m_simule(db, a.simule))
            r = {"q_v20": [str(x) for x in q0], **r} if isinstance(r, dict) else r
    txt = json.dumps(r, ensure_ascii=False, indent=1, default=str)
    if a.sortie:
        Path(a.sortie).write_text(txt, encoding="utf-8")
    print(txt[:3000])
    return 0


if __name__ == "__main__":
    sys.exit(main())
