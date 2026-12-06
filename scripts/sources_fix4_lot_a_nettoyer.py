"""SOURCES-FIX-4 lot A — nettoyage UNIQUE de `spatial_layers` (base du Mac ; la nuit).

Pour chaque kind du lot A :
  1. sauvegarde des lignes touchées dans `spatial_layers_bak_sourcesfix4__<horodatage>`
     (lignes supprimées entières + ancienne commune des lignes recalculées) ;
  2. suppression des doublons stricts (kind, géométrie binaire, sous-type, nom, attributs) en gardant
     la ligne référencée par `parcel_couche_intersection` / `rnb_rattachement_bdtopo`, sinon le plus
     petit id ;
  3. colonne `commune` recalculée par `labuse_commune_geo` (plus grande part de la géométrie) pour les
     lignes qui portent une commune.

`--compter` : n'écrit rien, donne les volumes. Le trigger `trg_layers_rattachement` doit être posé
(ensure_rattachement_commune) : c'est lui qui empêche les ingestions suivantes de recréer le défaut.
Retour arrière : `--restaurer <table_bak>` réinsère les lignes supprimées et remet les communes.
"""
from __future__ import annotations

import argparse
import sys
import time
from datetime import datetime

from sqlalchemy import text

from labuse.db import make_engine
from labuse.ingestion.rattachement_commune import KINDS_COMMUNE_PRODUCTEUR, ensure_rattachement_commune

KINDS = [
    "batiment", "voirie", "water", "ravine", "cimetiere", "construction_lineaire",
    "construction_surfacique", "zone_activite", "bassin_versant", "plu_gpu_zone",
    "plu_gpu_prescription", "pente", "foret_publique", "potentiel_foncier", "sar", "safer", "amenite",
    "osm_faux_positif", "amenite_bpe", "ocs_ge", "ens", "trait_de_cote", "sol_pollue", "cavite", "icpe",
    "mvt", "qpv", "tva_primo", "sup", "dpu", "zone_humide", "endiguement",
]

CLE = ("md5(ST_AsBinary(s.geom)::text || '|' || coalesce(s.subtype,'') || '|' || coalesce(s.name,'') "
       "|| '|' || coalesce(s.attrs::text,''))")


def compter(c, kind):
    return c.execute(text(f"""
        SELECT count(*) - count(DISTINCT {CLE}) AS doublons,
               count(*) FILTER (WHERE s.commune IS NOT NULL
                                AND s.commune IS DISTINCT FROM labuse_commune_geo(s.geom_2975)) AS commune
        FROM spatial_layers s WHERE s.kind = :k"""), {"k": kind}).mappings().one()


def references(c):
    """Lignes de spatial_layers référencées ailleurs (à garder en priorité). `parcel_couche_intersection`
    n'a pas d'index sur layer_id : on matérialise l'ensemble une fois par transaction."""
    c.execute(text("""CREATE TEMP TABLE IF NOT EXISTS _ref ON COMMIT DROP AS
        SELECT DISTINCT layer_id::int AS id FROM parcel_couche_intersection
        UNION SELECT layer_id::int FROM rnb_rattachement_bdtopo"""))
    c.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS _ref_id ON _ref (id)"))


def nettoyer(c, kind, bak):
    references(c)
    # photographie AVANT toute modification : base de la preuve de couverture
    c.execute(text("""CREATE TEMP TABLE _avant ON COMMIT DROP AS
        SELECT id, subtype, commune, geom FROM spatial_layers WHERE kind = :k AND commune IS NOT NULL"""),
              {"k": kind})
    avant = _couverture(c, "_avant")
    c.execute(text(f"""
        CREATE TEMP TABLE _dup ON COMMIT DROP AS
        SELECT id FROM (
          SELECT s.id, row_number() OVER (
                   PARTITION BY {CLE}
                   ORDER BY (r.id IS NOT NULL) DESC, s.id) AS rang
          FROM spatial_layers s LEFT JOIN _ref r ON r.id = s.id WHERE s.kind = :k) x
        WHERE rang > 1"""), {"k": kind})
    c.execute(text(f"""INSERT INTO {bak} (action, id, kind, commune_avant, ligne)
        SELECT 'supprimee', s.id, s.kind, s.commune, to_jsonb(s) - 'geom_2975' - 'geom_simple' - 'geom_ile'
        FROM spatial_layers s JOIN _dup d USING (id)"""))
    # forme « WHERE id IN » : la garde de couverture rejoue la clause WHERE pour photographier la couche
    n_dup = c.execute(text("DELETE FROM spatial_layers WHERE id IN (SELECT id FROM _dup)")).rowcount
    c.execute(text("""
        CREATE TEMP TABLE _com ON COMMIT DROP AS
        SELECT s.id, s.commune AS avant, labuse_commune_geo(s.geom_2975) AS apres
        FROM spatial_layers s WHERE s.kind = :k AND s.commune IS NOT NULL"""), {"k": kind})
    c.execute(text("DELETE FROM _com WHERE apres IS NULL OR apres = avant"))
    if kind in KINDS_COMMUNE_PRODUCTEUR:   # v4.5 : la commune du producteur fait foi, jamais recalculée
        c.execute(text("DELETE FROM _com"))
    c.execute(text(f"""INSERT INTO {bak} (action, id, kind, commune_avant)
        SELECT 'commune', id, :k, avant FROM _com"""), {"k": kind})
    n_com = c.execute(text(
        "UPDATE spatial_layers s SET commune = x.apres FROM _com x WHERE s.id = x.id")).rowcount
    c.execute(text("""CREATE TEMP TABLE _apres ON COMMIT DROP AS
        SELECT subtype, commune FROM spatial_layers WHERE kind = :k AND commune IS NOT NULL"""), {"k": kind})
    apres = _couverture(c, "_apres")
    vraies = []
    for st, communes in avant.items():
        for com in sorted(communes - apres.get(st, set())):
            # go Vic 06/12 : perte acceptée ssi AUCUN objet qui portait cette commune n'a de géométrie
            # (intérieur, pas un contact de limite) dans cette commune.
            n = c.execute(text("""SELECT count(*) FROM _avant a JOIN communes_contours cc ON cc.nom = a.commune
                WHERE a.subtype IS NOT DISTINCT FROM :st AND a.commune = :c
                  AND ST_Intersects(cc.geom, a.geom) AND NOT ST_Touches(cc.geom, a.geom)"""),
                {"st": st, "c": com}).scalar()
            etiq = c.execute(text("""SELECT count(*) FROM _avant WHERE subtype IS NOT DISTINCT FROM :st
                AND commune = :c"""), {"st": st, "c": com}).scalar()
            PREUVES.append({"kind": kind, "subtype": st, "commune_perdue": com, "objets_etiquetes": etiq,
                            "objets_avec_geometrie_dans_la_commune": n})
            if n and kind in ETIQUETTE_AUTORISEE:
                # go Vic PAUSE-2 : copies d'une même géométrie par commune. Acceptée ssi la géométrie
                # couvre TOUJOURS la commune après dédoublonnage (seule l'étiquette se perd).
                reste = c.execute(text("""SELECT count(*) FROM spatial_layers s JOIN communes_contours cc
                    ON cc.nom = :c WHERE s.kind = :k AND s.subtype IS NOT DISTINCT FROM :st
                    AND ST_Intersects(cc.geom, s.geom) AND NOT ST_Touches(cc.geom, s.geom)"""),
                    {"c": com, "k": kind, "st": st}).scalar()
                PREUVES[-1]["objets_couvrant_encore_la_commune"] = reste
                if reste:
                    continue
            if n:
                vraies.append(f"{kind}/{st} perd {com} ({n}/{etiq} objet(s) y ont une partie)")
    if vraies:
        raise VraiePerte(" ; ".join(vraies))
    if any(p["kind"] == kind for p in PREUVES) and kind not in BAISSE_AUTORISEE | ETIQUETTE_AUTORISEE:
        # pertes toutes fausses, mais le go de Vic (06/12) ne couvre que water et zone_activite :
        # kind annulé, preuve gardée, go à demander.
        raise PerteAProuver(f"{kind} : pertes de commune toutes fausses (preuve), hors go — annulé")
    # toutes les pertes sont prouvées fausses : la garde (qui ne sait pas faire cette preuve) est levée
    # pour CETTE transaction seulement.
    c.info["couverture_baisse_autorisee"] = True
    return n_dup, n_com


PREUVES: list[dict] = []


class VraiePerte(Exception):
    pass


class PerteAProuver(Exception):
    pass


#: go Vic du 06/12 : perte de couverture acceptée, si prouvée fausse objet par objet, pour ces kinds seulement
BAISSE_AUTORISEE = {"water", "zone_activite",
                    # go Vic PAUSE-2 (06/12) : pertes toutes prouvées fausses
                    "amenite", "osm_faux_positif", "qpv", "tva_primo", "endiguement"}
#: go Vic PAUSE-2 : couches physiques copiées par commune, perte d'étiquette seule (géométrie prouvée intacte)
ETIQUETTE_AUTORISEE = {"trait_de_cote", "ens", "foret_publique"}


def _couverture(c, table):
    out: dict = {}
    for st, com in c.execute(text(f"SELECT DISTINCT subtype, commune FROM {table}")):
        out.setdefault(st, set()).add(com)
    return out


def restaurer(c, bak):
    # trigger coupé : sinon il refuserait de réinsérer les doublons et recalculerait les communes
    c.execute(text("ALTER TABLE spatial_layers DISABLE TRIGGER trg_layers_rattachement"))
    c.execute(text(f"""
        INSERT INTO spatial_layers (id, kind, subtype, name, geom, attrs, data_source_id, commune,
                                    ingestion_run_id, created_at)
        SELECT (ligne->>'id')::int, ligne->>'kind', ligne->>'subtype', ligne->>'name',
               ST_SetSRID(ST_GeomFromGeoJSON(ligne->>'geom'), 4326), ligne->'attrs',
               (ligne->>'data_source_id')::int, ligne->>'commune', (ligne->>'ingestion_run_id')::int,
               (ligne->>'created_at')::timestamptz
        FROM {bak} WHERE action = 'supprimee'"""))
    c.execute(text(f"""UPDATE spatial_layers s SET commune = b.commune_avant
        FROM {bak} b WHERE b.action = 'commune' AND s.id = b.id"""))
    c.execute(text("ALTER TABLE spatial_layers ENABLE TRIGGER trg_layers_rattachement"))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--compter", action="store_true")
    ap.add_argument("--kind", action="append")
    ap.add_argument("--restaurer")
    a = ap.parse_args()
    eng = make_engine()
    ensure_rattachement_commune(eng)
    if a.restaurer:
        with eng.begin() as c:
            restaurer(c, a.restaurer)
        print("restauré depuis", a.restaurer)
        return 0
    kinds = a.kind or KINDS
    if a.compter:
        with eng.connect() as c:
            c.execute(text("SET statement_timeout = '1800s'"))
            for k in kinds:
                print(k, dict(compter(c, k)), flush=True)
        return 0
    bak = f"spatial_layers_bak_sourcesfix4__{datetime.now():%Y%m%d_%H%M%S}"
    with eng.begin() as c:
        c.execute(text(f"""CREATE TABLE {bak} (action text NOT NULL, id integer NOT NULL, kind text,
                           commune_avant text, ligne jsonb, le timestamptz DEFAULT now())"""))
    print("sauvegarde :", bak)
    echecs = []
    for k in kinds:
        t = time.time()
        try:
            with eng.begin() as c:   # une transaction par kind : un échec n'emporte que ce kind
                c.execute(text("SET LOCAL statement_timeout = '3600s'"))
                n_dup, n_com = nettoyer(c, k, bak)
            print(f"{k}: {n_dup} doublon(s) supprimé(s), {n_com} commune(s) corrigée(s) "
                  f"({time.time() - t:.0f} s)", flush=True)
        except Exception as exc:  # noqa: BLE001 — kind annulé, ancien contenu gardé, on continue
            echecs.append(k)
            print(f"{k}: ANNULÉ — {type(exc).__name__}: {str(exc)[:600]}", flush=True)
        eng.dispose()   # la garde lève dans « commit » : ne jamais réutiliser la connexion
    import json
    from pathlib import Path
    Path("docs/audit-2026-12/SOURCES-FIX-4/lot-a-nuit/nettoyage-preuves-couverture.json").write_text(
        json.dumps({"sauvegarde": bak, "pertes_examinees": PREUVES, "kinds_annules": echecs},
                   ensure_ascii=False, indent=1))
    return 1 if echecs else 0


if __name__ == "__main__":
    sys.exit(main())
