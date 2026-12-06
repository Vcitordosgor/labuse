"""SOURCES-FIX-4 lot A — nuit du Mac : BD TOPO 15/09/2026 réingérée île entière, puis nettoyage.

Go de Vic le 06/12/2026 (« Go lot A + BD TOPO »). Base du Mac UNIQUEMENT (jamais la prod).

Ordre :
  0. trigger `trg_layers_rattachement` posé (commune = géométrie, doublon strict refusé) ;
  1. sauvegarde des 13 kinds BD TOPO dans `spatial_layers_bak_sourcesfix4_bdtopo__<horodatage>` ;
  2. par kind, UNE transaction : DELETE du kind entier (source BD TOPO), réingestion des 24 rectangles
     communaux (le trigger écarte les objets déjà chargés par le rectangle voisin), garde de volume
     (après ≥ 80 % des objets DISTINCTS d'avant, sinon ROLLBACK : l'ancien contenu reste) ;
     kinds île entière (ligne_ht, axe_structurant, pylone, poste_transformation) par leur ingestion ;
  3. nettoyage des autres kinds (`sources_fix4_lot_a_nettoyer.py`, lancé à part) ;
  4. dérivés : rattachement RNB (les id bâtiment changent), emprises bâties précalculées, cache de tuiles ;
  5. millésime de la source 17 : édition réelle (plus « Saint-Paul »).

`--essai --commune X --kind K` : même chemin sur un seul rectangle, transaction ANNULÉE à la fin.
Journal : docs/audit-2026-12/SOURCES-FIX-4/lot-a-nuit/journal.json (réécrit à chaque étape).
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from sqlalchemy import text

from labuse.connectors import wfs as wfs_mod
from sqlalchemy.orm import Session

from labuse.db import make_engine, session_factory
from labuse.ingestion import layers_ingest as layers
from labuse.ingestion.rattachement_commune import ensure_rattachement_commune, etat
from labuse.ingestion.run_all import _commune_bbox

sys.path.insert(0, str(Path(__file__).resolve().parent))
from refresh_couches_versions_20261205 import CompleteWfs  # noqa: E402 — pagination WFS vérifiée

OUT = Path("docs/audit-2026-12/SOURCES-FIX-4/lot-a-nuit")
SID_BDTOPO = 17
EDITION = "BD TOPO 3.5 — édition du 15/09/2026 (IGN)"   # source_millesime : varchar(64)

PAR_COMMUNE = {
    "water": lambda *a: layers.ingest_bdtopo(*a, "water", "BDTOPO_V3:surface_hydrographique"),
    "ravine": layers.ingest_ravines,
    "voirie": lambda *a: layers.ingest_bdtopo(*a, "voirie", "BDTOPO_V3:troncon_de_route"),
    "cimetiere": lambda *a: layers.ingest_bdtopo(*a, "cimetiere", "BDTOPO_V3:cimetiere"),
    "construction_lineaire": lambda *a: layers.ingest_bdtopo(
        *a, "construction_lineaire", "BDTOPO_V3:construction_lineaire"),
    "construction_surfacique": lambda *a: layers.ingest_bdtopo(
        *a, "construction_surfacique", "BDTOPO_V3:construction_surfacique"),
    "zone_activite": lambda *a: layers.ingest_bdtopo(
        *a, "zone_activite", "BDTOPO_V3:zone_d_activite_ou_d_interet"),
    "bassin_versant": lambda *a: layers.ingest_bdtopo(
        *a, "bassin_versant", "BDTOPO_V3:bassin_versant_topographique"),
    "batiment": layers.ingest_batiments,
}


def _ile(kind):
    from labuse.ingestion import postes_transformation, pylones
    from labuse.ingestion import transport_reseaux as tr
    return {
        "ligne_ht": lambda s, sids: tr.ingest_lignes_ht(s, None, sids),
        "axe_structurant": lambda s, sids: tr.ingest_axes(s, None, sids),
        "pylone": lambda s, sids: pylones.build_pylones(s),
        "poste_transformation": lambda s, sids: postes_transformation.build_postes_transformation(s),
    }[kind]


ILE = ["ligne_ht", "axe_structurant", "pylone", "poste_transformation"]
CLE = ("md5(ST_AsBinary(geom)::text || '|' || coalesce(subtype,'') || '|' || coalesce(name,'') "
       "|| '|' || coalesce(attrs::text,''))")

journal: dict = {"debut": datetime.now().isoformat(), "etapes": []}


def noter(**kw):
    kw["le"] = datetime.now().isoformat()
    journal["etapes"].append(kw)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "journal.json").write_text(json.dumps(journal, ensure_ascii=False, indent=1, default=str))
    print(json.dumps(kw, ensure_ascii=False, default=str), flush=True)


def compte(db, kind, commune=None):
    w, p = "kind=:k AND data_source_id=:sid", {"k": kind, "sid": SID_BDTOPO}
    if commune:
        w += " AND commune=:c"
        p["c"] = commune
    r = db.execute(text(f"SELECT count(*) n, count(DISTINCT {CLE}) d FROM spatial_layers WHERE {w}"),
                   p).mappings().one()
    return int(r["n"]), int(r["d"])


def communes(db):
    return [c for (c,) in db.execute(text("SELECT nom FROM communes_contours ORDER BY nom"))]


def remplacer(kind, seulement=None, essai=False):
    try:
        return _remplacer(kind, seulement, essai)
    except Exception as exc:  # noqa: BLE001 — coupure WFS : la transaction est annulée, ancien contenu gardé
        noter(kind=kind, statut="ÉCHEC — ancien contenu conservé", erreur=f"{type(exc).__name__}: {exc}"[:800])
        return False


#: kinds autorisés à « perdre » une commune à la garde de couverture, APRÈS preuve objet par objet que
#: chaque perte est une fausse attribution (go Vic du 06/12 : `preuve_baisse`, écrite dans DEFAUTS.csv).
BAISSE_AUTORISEE: set[str] = set()


def preuve_baisse(db, kind):
    """Pour chaque (sous-type, commune) de la SAUVEGARDE : objets étiquetés de cette commune dont la
    géométrie a une partie (intérieur, pas un simple contact de limite) DANS cette commune. Une perte
    signalée par la garde est fausse ssi ce nombre est 0. Lecture seule."""
    bak = db.execute(text("SELECT max(tablename) FROM pg_tables WHERE tablename LIKE "
                          "'spatial_layers_bak_sourcesfix4_bdtopo__%'")).scalar()
    return [dict(r) for r in db.execute(text(f"""
        SELECT b.subtype, b.commune, count(*) AS objets_etiquetes,
               count(*) FILTER (WHERE EXISTS (SELECT 1 FROM communes_contours c WHERE c.nom = b.commune
                   AND ST_Intersects(c.geom, b.geom) AND NOT ST_Touches(c.geom, b.geom))) AS geometrie_dans_la_commune,
               (SELECT count(*) FROM spatial_layers s WHERE s.kind = b.kind
                  AND s.subtype IS NOT DISTINCT FROM b.subtype AND s.commune = b.commune) AS apres_dans_la_commune
        FROM {bak} b WHERE b.kind = :k AND b.data_source_id = :sid
        GROUP BY b.kind, b.subtype, b.commune"""), {"k": kind, "sid": SID_BDTOPO}).mappings()]


def _remplacer(kind, seulement, essai):
    t0 = time.time()
    # Moteur NEUF par kind : la garde de couverture lève dans l'événement « commit », la connexion reste
    # « en transaction » ; réutilisée par le kind suivant, elle le faisait échouer (ravine, bassin_versant).
    eng = make_engine()
    try:
        return _remplacer_sur(eng, kind, seulement, essai, t0)
    finally:
        eng.dispose()


def _remplacer_sur(eng, kind, seulement, essai, t0):
    with Session(eng) as db, patch.object(layers, "WfsConnector", CompleteWfs), \
            patch.object(wfs_mod, "WfsConnector", CompleteWfs):
        if kind in BAISSE_AUTORISEE:
            db.connection().info["couverture_baisse_autorisee"] = True
        db.execute(text("SET LOCAL statement_timeout='3600s'"))
        db.execute(text("SET LOCAL lock_timeout='60s'"))
        sids = layers._source_ids(db)
        n0, d0 = compte(db, kind, seulement)
        if kind in ILE:
            db.execute(text("DELETE FROM spatial_layers WHERE kind=:k"), {"k": kind})
            res = _ile(kind)(db, sids)
            par = None
        else:
            w = "kind=:k AND data_source_id=:sid" + (" AND commune=:c" if seulement else "")
            db.execute(text(f"DELETE FROM spatial_layers WHERE {w}"),
                       {"k": kind, "sid": SID_BDTOPO, "c": seulement})
            par, res = {}, 0
            for c in ([seulement] if seulement else communes(db)):
                bbox = _commune_bbox(db, c)
                if not bbox:
                    raise RuntimeError(f"emprise de {c} indisponible")
                par[c] = PAR_COMMUNE[kind](db, bbox, c, None, sids)
                res += par[c]
        n1, d1 = compte(db, kind, seulement)
        if d0 and n1 < 0.8 * d0:
            db.rollback()
            noter(kind=kind, statut="REFUSÉ — baisse de volume > 20 %, ancien contenu conservé",
                  avant=n0, avant_distincts=d0, apres=n1, lus_service=res)
            return False
        if essai:
            db.rollback()
        else:
            db.commit()
    noter(kind=kind, statut="essai annulé" if essai else "remplacé", commune=seulement,
          avant=n0, avant_distincts=d0, apres=n1, apres_distincts=d1, doublons_apres=n1 - d1,
          lus_service=res, par_commune=par, duree_s=round(time.time() - t0))
    return True


def sauvegarder(eng, kinds):
    bak = f"spatial_layers_bak_sourcesfix4_bdtopo__{datetime.now():%Y%m%d_%H%M%S}"
    with eng.begin() as c:
        c.execute(text("SET LOCAL statement_timeout='3600s'"))
        c.execute(text(f"CREATE TABLE {bak} AS SELECT * FROM spatial_layers WHERE kind = ANY(:k)"),
                  {"k": kinds})
        n = c.execute(text(f"SELECT count(*) FROM {bak}")).scalar()
    noter(etape="sauvegarde", table=bak, lignes=n)
    return bak


def derives(eng):
    from labuse.bati import ensure_parcel_emprise_bdtopo
    from labuse.faisabilite.viabilisation_build import ensure_parcel_bati_emprise
    from labuse.ingestion import rnb
    with session_factory()() as db:
        db.execute(text("SET statement_timeout='7200s'"))
        r = rnb.rattacher(db, log_fn=lambda *a: None)
        db.commit()
        noter(etape="rnb_rattachement_bdtopo", resultat=r)
        noter(etape="parcel_bati_emprise", resultat=ensure_parcel_bati_emprise(db))
        db.execute(text("SET statement_timeout='7200s'"))
        n = ensure_parcel_emprise_bdtopo(db)
        db.commit()
        noter(etape="parcel_emprise_bdtopo", lignes=n)
        n = db.execute(text("DELETE FROM mvt_tile_cache WHERE layer <> 'parcels'")).rowcount
        db.commit()
        noter(etape="mvt_tile_cache", tuiles_purgees=n)


def millesime(eng):
    with eng.begin() as c:
        avant = c.execute(text("SELECT source_millesime FROM data_sources WHERE id=:i"),
                          {"i": SID_BDTOPO}).scalar()
        c.execute(text("""UPDATE data_sources SET source_millesime=:m, source_horizon_at=DATE '2026-09-15',
                          last_sync_at=now(), updated_at=now() WHERE id=:i"""),
                  {"m": EDITION, "i": SID_BDTOPO})
    noter(etape="millesime_source_17", avant=avant, apres=EDITION)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--essai", action="store_true", help="transaction annulée (île entière, ou --commune)")
    ap.add_argument("--commune")
    ap.add_argument("--kind", action="append")
    ap.add_argument("--sans-derives", action="store_true")
    ap.add_argument("--sans-sauvegarde", action="store_true",
                    help="reprise : la sauvegarde du premier passage (avant tout remplacement) fait foi")
    ap.add_argument("--baisse-autorisee", action="append", default=[],
                    help="kind dont chaque perte de commune est PROUVÉE fausse (preuve_baisse)")
    ap.add_argument("--millesime", action="store_true",
                    help="pose l'édition sur la source 17 (les 13 kinds remplacés, passages cumulés)")
    a = ap.parse_args()
    BAISSE_AUTORISEE.update(a.baisse_autorisee)
    if a.essai and not a.kind:
        ap.error("--essai exige --kind (et --commune pour un seul rectangle)")
    ancien = OUT / "journal.json"          # reprise : le journal du passage précédent est gardé
    if ancien.exists():
        d = json.loads(ancien.read_text()).get("debut", "inconnu")[:19].replace(":", "")
        ancien.rename(OUT / f"journal-{d}.json")
    eng = make_engine()
    ensure_rattachement_commune(eng)
    with eng.connect() as c:
        e = etat(c)
    noter(etape="trigger", etat=e)
    if not e.get("trigger"):
        noter(etape="ARRÊT", raison="trigger de rattachement absent : la réingestion recréerait les doublons")
        return 2
    kinds = a.kind or (list(PAR_COMMUNE) + ILE)
    if a.essai:
        for k in kinds:
            remplacer(k, a.commune, essai=True)
        return 0
    if not a.sans_sauvegarde:
        sauvegarder(eng, kinds)
    ok = [k for k in kinds if remplacer(k)]
    with eng.connect() as c:   # statistiques du planificateur à jour après ~1,3 M lignes remplacées
        c.execute(text("SET statement_timeout='1800s'"))
        c.execute(text("ANALYZE spatial_layers"))
        c.commit()
    if not a.sans_derives and "batiment" in ok:
        derives(eng)
    if set(ok) == set(PAR_COMMUNE) | set(ILE) or (a.millesime and set(ok) == set(kinds)):
        millesime(eng)
    noter(etape="fin", remplaces=ok, refuses=sorted(set(kinds) - set(ok)))
    return 0 if set(ok) == set(kinds) else 1


if __name__ == "__main__":
    sys.exit(main())
