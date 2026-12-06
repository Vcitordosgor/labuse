"""SOURCES-FIX-4 lot A (décision Vic PAUSE-1 §3.3, 06/12/2026) — `commune_geometrie` à côté de la commune
OFFICIELLE du producteur.

BAN (`adresses`), SIRENE (`sirene_etablissements`), DVF (`dvf_mutations`), Sitadel (`sitadel_permits`) et
Arcep (`arcep_immeubles`) publient la commune de l'adresse, de la mutation, du permis : c'est elle qui fait
foi en droit, elle n'est PAS recalculée. Le point géocodé peut tomber de l'autre côté d'une limite : la
commune de sa géométrie est portée dans `commune_geometrie` (même règle `labuse_commune_geo` que
spatial_layers), et le verrou tests/verrous/test_sources_fix4_commune_geometrie.py compare les deux.

Un trigger par table remplit la colonne à chaque écriture (insert, ou géométrie modifiée). Jamais bloquant :
sans référentiel communal, la colonne reste NULL et l'écriture passe.
"""
from __future__ import annotations

import logging
import os

from sqlalchemy import text

from .rattachement_commune import REFERENTIEL, SANS_POSE_ENV

log = logging.getLogger(__name__)

#: table → colonne géométrique (4326) lue pour la commune de la géométrie.
TABLES: dict[str, str] = {
    "adresses": "geom", "sirene_etablissements": "geom", "dvf_mutations": "geom",
    "sitadel_permits": "geom", "arcep_immeubles": "geom",
}
TRIGGER_NOM = "trg_commune_geometrie"

FONCTION = f"""
CREATE OR REPLACE FUNCTION labuse_commune_geometrie() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  IF current_setting('labuse.rattachement', true) = 'off' THEN   -- suite de tests seulement
    RETURN NEW;
  END IF;
  IF NEW.geom IS NULL OR to_regclass('{REFERENTIEL}') IS NULL
     OR to_regprocedure('labuse_commune_geo(geometry)') IS NULL THEN
    NEW.commune_geometrie := NULL;
  ELSE
    NEW.commune_geometrie := labuse_commune_geo(ST_Transform(NEW.geom, 2975));
  END IF;
  RETURN NEW;
END $$;
"""


def _trigger(table: str) -> str:
    return (f"DROP TRIGGER IF EXISTS {TRIGGER_NOM} ON {table}; "
            f"CREATE TRIGGER {TRIGGER_NOM} BEFORE INSERT OR UPDATE OF geom ON {table} "
            f"FOR EACH ROW EXECUTE FUNCTION labuse_commune_geometrie();")


def etat(db) -> dict[str, dict]:
    out = {}
    for t in TABLES:
        if not db.execute(text("SELECT to_regclass(:t) IS NOT NULL"), {"t": t}).scalar():
            continue
        out[t] = {
            "colonne": bool(db.execute(text(
                "SELECT 1 FROM information_schema.columns WHERE table_schema='public' "
                "AND table_name=:t AND column_name='commune_geometrie'"), {"t": t}).scalar()),
            "trigger": bool(db.execute(text(
                "SELECT 1 FROM pg_trigger WHERE tgname=:n AND tgrelid=to_regclass(:t)"),
                {"n": TRIGGER_NOM, "t": t}).scalar()),
        }
    return out


def ensure_commune_geometrie(engine) -> list[str]:
    """Ajoute colonne + trigger là où ils manquent (aucun DDL au boot nominal). Ne lève jamais.
    Renvoie les tables touchées. Le remplissage des lignes existantes est fait par `remplir`."""
    touchees: list[str] = []
    if os.environ.get(SANS_POSE_ENV) == "1":   # base de test partagée : jamais posé (conftest)
        return []
    try:
        with engine.connect() as c:
            e = etat(c)
        a_faire = [t for t, v in e.items() if not (v["colonne"] and v["trigger"])]
        if not a_faire:
            return []
        with engine.begin() as db:
            db.execute(text("SET LOCAL lock_timeout = '30s'"))
            db.execute(text(FONCTION))
            for t in a_faire:
                db.execute(text(f"ALTER TABLE {t} ADD COLUMN IF NOT EXISTS commune_geometrie text"))
                db.execute(text(_trigger(t)))
                touchees.append(t)
    except Exception:  # noqa: BLE001 — jamais bloquant au démarrage
        log.exception("commune_geometrie NON posée — les écritures continuent sans elle")
        return []
    return touchees


def remplir(db, table: str, lot: int = 20000) -> int:
    """Remplit `commune_geometrie` des lignes existantes, par lots en ordre de clé (statement_timeout
    par lot). Parcours par clé croissante : un point hors de toute commune (NULL) n'est pas repris au
    lot suivant (sinon boucle sans fin dès qu'il y en a plus qu'un lot)."""
    geom = TABLES[table]
    pk = {"adresses": "id_ban", "sirene_etablissements": "siret", "arcep_immeubles": "imb_id"}.get(table, "id")
    typ = db.execute(text("SELECT format_type(a.atttypid, a.atttypmod) FROM pg_attribute a "
                          "WHERE a.attrelid = to_regclass(:t) AND a.attname = :c"), {"t": table, "c": pk}).scalar()
    apres = f"(CAST(:d AS text) IS NULL OR {{c}} > CAST(:d AS {typ}))"
    total, dernier = 0, None
    while True:
        borne = db.execute(text(f"""
            SELECT max({pk})::text FROM (SELECT {pk} FROM {table}
                WHERE commune_geometrie IS NULL AND {geom} IS NOT NULL AND {apres.format(c=pk)}
                ORDER BY {pk} LIMIT :n) x"""), {"n": lot, "d": dernier}).scalar()
        if borne is None:
            return total
        n = db.execute(text(f"""
            UPDATE {table} t SET commune_geometrie = labuse_commune_geo(ST_Transform(t.{geom}, 2975))
            WHERE t.commune_geometrie IS NULL AND t.{geom} IS NOT NULL AND {apres.format(c="t." + pk)}
              AND t.{pk} <= CAST(:b AS {typ})"""), {"d": dernier, "b": borne}).rowcount
        db.commit()
        total += n
        dernier = borne


def ecarts(db, table: str) -> dict:
    """Comparaison commune officielle / commune de la géométrie (ce que le verrou lit)."""
    return dict(db.execute(text(f"""
        SELECT count(*) FILTER (WHERE geom IS NOT NULL) AS geolocalisees,
               count(*) FILTER (WHERE geom IS NOT NULL AND commune_geometrie IS NULL) AS non_remplies,
               count(*) FILTER (WHERE commune IS NOT NULL AND commune_geometrie IS NOT NULL
                                AND commune <> commune_geometrie) AS ecarts
        FROM {table}""")).mappings().one())
