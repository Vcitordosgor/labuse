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
from labuse.ingestion.rattachement_commune import ensure_rattachement_commune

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
    n_dup = c.execute(text("DELETE FROM spatial_layers s USING _dup d WHERE s.id = d.id")).rowcount
    c.execute(text(f"""
        CREATE TEMP TABLE _com ON COMMIT DROP AS
        SELECT s.id, s.commune AS avant, labuse_commune_geo(s.geom_2975) AS apres
        FROM spatial_layers s WHERE s.kind = :k AND s.commune IS NOT NULL"""), {"k": kind})
    c.execute(text("DELETE FROM _com WHERE apres IS NULL OR apres = avant"))
    c.execute(text(f"""INSERT INTO {bak} (action, id, kind, commune_avant)
        SELECT 'commune', id, :k, avant FROM _com"""), {"k": kind})
    n_com = c.execute(text(
        "UPDATE spatial_layers s SET commune = x.apres FROM _com x WHERE s.id = x.id")).rowcount
    return n_dup, n_com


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
    for k in kinds:
        t = time.time()
        with eng.begin() as c:   # une transaction par kind : un échec n'emporte que ce kind
            c.execute(text("SET LOCAL statement_timeout = '3600s'"))
            n_dup, n_com = nettoyer(c, k, bak)
        print(f"{k}: {n_dup} doublon(s) supprimé(s), {n_com} commune(s) corrigée(s) "
              f"({time.time() - t:.0f} s)", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
