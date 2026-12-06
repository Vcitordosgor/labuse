"""SOURCES-FIX-4 lot A — rattachement communal par la GÉOMÉTRIE et refus des doublons stricts.

Constat SOURCES-AUDIT-4 : les ingestions par rectangle (bbox) de commune insèrent l'objet voisin sous
la commune demandée, puis la commune voisine l'insère à nouveau sous son nom. Résultat : 275 020
bâtiments en double en local (318 278 en prod) et la colonne `commune` fausse sur 30 % des lignes.

Correction posée UNE fois, au niveau de la base, pour tous les écrivains de `spatial_layers`
(une vingtaine de modules, SQL brut ou helper `_insert_layer`) :

  * `labuse_commune_geo(geom_2975)` : la commune qui porte la plus grande part de l'objet (surface
    d'un polygone, longueur d'une ligne, point contenu ; hors terre : commune la plus proche), sur le
    référentiel `communes_rattachement` (contours geo.api.gouv.fr `communes_contours`, découpés pour
    l'index ; repli `mvt_communes` si les contours officiels ne sont pas chargés) — même règle que
    `voirie_communes.ContoursCommunaux.commune`, en SQL ;
  * trigger `trg_layers_rattachement` (BEFORE INSERT OR UPDATE OF geom, commune) : une ligne qui porte
    une commune reçoit la commune de sa géométrie (une ligne île entière, commune NULL, reste NULL) ;
    à l'INSERT, une ligne strictement identique à une ligne existante (kind, sous-type, nom, attributs,
    géométrie binaire) n'est PAS insérée. Le rectangle ne sert plus qu'à télécharger.

`ensure_rattachement_commune` est idempotent et ne prend AUCUN verrou quand tout est déjà posé (même
discipline que `models.ensure_geom_2975` : pas de DDL sur `spatial_layers` au boot nominal).
"""
from __future__ import annotations

import gzip
import json
import logging
import os
from pathlib import Path

from sqlalchemy import text

log = logging.getLogger(__name__)

REFERENTIEL = "communes_rattachement"
VERSION = "sources-fix-4.5"   # change ⇒ la fonction et le trigger sont reposés

#: v4.5 (décision Vic PAUSE-2, 06/12/2026, même règle que §3.3 pour BAN/DVF) : couches dont la commune est
#: un attribut du PRODUCTEUR — document d'urbanisme ou servitude de CETTE commune (partition DU_974xx,
#: liste GPU de la commune), ou code INSEE officiel Géorisques. Elle fait foi : jamais recalculée ;
#: la commune de la géométrie est portée à côté, dans `commune_geometrie`.
KINDS_COMMUNE_PRODUCTEUR: tuple[str, ...] = (
    "plu_gpu_zone", "plu_gpu_prescription", "dpu", "sup", "ppr", "ppr_etat", "zad", "ens_preemption",
    "safer_preemption", "zonage_assainissement", "peb", "scot",
    "cavite", "mvt", "sol_pollue", "icpe", "georisque_alea",
)
_KINDS_SQL = "ARRAY[" + ",".join(f"'{k}'" for k in KINDS_COMMUNE_PRODUCTEUR) + "]::text[]"
#: Contours officiels geo.api.gouv.fr (24 communes), embarqués : la prod n'a pas `communes_contours`
#: (vérifié le 06/12/2026) et `ensure_schema` ne doit dépendre d'aucun appel réseau au démarrage.
CONTOURS_FICHIER = Path(__file__).with_name("donnees") / "communes_contours_974.geojson.gz"
CODES_974 = {f"974{i:02}" for i in range(1, 25)}

FONCTION_COMMUNE = f"""
CREATE OR REPLACE FUNCTION labuse_commune_geo(obj geometry) RETURNS text
LANGUAGE plpgsql STABLE PARALLEL SAFE AS $$
DECLARE noms text[];
BEGIN
  IF obj IS NULL THEN RETURN NULL; END IF;
  SELECT array_agg(DISTINCT c.nom) INTO noms
  FROM {REFERENTIEL} c WHERE c.g && obj AND ST_Intersects(c.g, obj);
  IF noms IS NULL THEN          -- hors terre (large, ravine en mer…) : la commune la plus proche
    RETURN (SELECT c.nom FROM {REFERENTIEL} c ORDER BY c.g <-> obj, c.nom LIMIT 1);
  ELSIF cardinality(noms) = 1 THEN
    RETURN noms[1];             -- cas courant : l'objet ne touche qu'une commune
  END IF;
  RETURN (                      -- à cheval : la plus grande part (surface, longueur, sinon 1)
    SELECT c.nom FROM {REFERENTIEL} c
    WHERE c.nom = ANY(noms) AND c.g && obj AND ST_Intersects(c.g, obj)
    GROUP BY c.nom
    ORDER BY sum(CASE ST_Dimension(obj)
                   WHEN 2 THEN ST_Area(ST_Intersection(c.g, obj))
                   WHEN 1 THEN ST_Length(ST_Intersection(c.g, obj))
                   ELSE 1 END) DESC, c.nom
    LIMIT 1);
END $$;
COMMENT ON FUNCTION labuse_commune_geo(geometry) IS '{VERSION}';
"""

FONCTION_TRIGGER = f"""
CREATE OR REPLACE FUNCTION labuse_layers_rattacher() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  -- Neutralisé UNIQUEMENT par le réglage de session `labuse.rattachement = off`, que seule la suite de
  -- tests pose (tests/conftest.py, PGOPTIONS) : ses lignes fictives (« TESTVILLE », doublons voulus) ne
  -- sont pas des ingestions. Aucun écrivain applicatif ne pose ce réglage.
  IF current_setting('labuse.rattachement', true) = 'off' THEN
    RETURN NEW;
  END IF;
  -- jamais bloquant : sans référentiel (base neuve, chargement raté), la commune de l'écrivain est gardée
  IF NEW.geom IS NOT NULL AND to_regclass('{REFERENTIEL}') IS NOT NULL THEN
    IF NEW.kind = ANY({_KINDS_SQL}) THEN
      -- commune du producteur : elle fait foi ; l'écart de la géométrie va à côté
      NEW.commune_geometrie := labuse_commune_geo(coalesce(NEW.geom_2975, ST_Transform(NEW.geom, 2975)));
    ELSIF NEW.commune IS NOT NULL THEN
      NEW.commune := coalesce(labuse_commune_geo(coalesce(NEW.geom_2975, ST_Transform(NEW.geom, 2975))),
                              NEW.commune);
    END IF;
  END IF;
  IF TG_OP = 'INSERT' AND EXISTS (
       SELECT 1 FROM spatial_layers s
       WHERE s.kind = NEW.kind AND s.geom && NEW.geom
         AND ST_AsBinary(s.geom) = ST_AsBinary(NEW.geom)
         AND s.subtype IS NOT DISTINCT FROM NEW.subtype
         AND s.name IS NOT DISTINCT FROM NEW.name
         AND coalesce(s.attrs, '{{}}'::jsonb) = coalesce(NEW.attrs, '{{}}'::jsonb)) THEN
    RETURN NULL;   -- doublon strict : déjà présent (souvent inséré par la commune voisine)
  END IF;
  RETURN NEW;
END $$;
COMMENT ON FUNCTION labuse_layers_rattacher() IS '{VERSION}';
"""

# Ordre alphabétique des triggers BEFORE : trg_layers_geom_2975 (g) passe avant trg_layers_rattachement (r)
# → NEW.geom_2975 est déjà calculée quand le rattachement s'exécute.
TRIGGER = """
DROP TRIGGER IF EXISTS trg_layers_rattachement ON spatial_layers;
CREATE TRIGGER trg_layers_rattachement BEFORE INSERT OR UPDATE OF geom, commune ON spatial_layers
FOR EACH ROW EXECUTE FUNCTION labuse_layers_rattacher();
"""


def charger_contours(db) -> int:
    """Crée `communes_contours` (même DDL et même verrou que scripts/charger_communes_contours.py de
    fix/voirie-169) et la remplit depuis le fichier embarqué si elle est VIDE. Une table partielle n'est
    jamais complétée en silence : elle est laissée telle quelle (le référentiel prend alors le repli)."""
    db.execute(text("SELECT pg_advisory_xact_lock(hashtext('labuse.communes_contours'))"))
    db.execute(text("""
        CREATE TABLE IF NOT EXISTS communes_contours (
            code text PRIMARY KEY, nom text NOT NULL,
            geom geometry(MultiPolygon, 4326) NOT NULL CHECK (ST_IsValid(geom) AND NOT ST_IsEmpty(geom)),
            charge_le timestamptz NOT NULL DEFAULT now())"""))
    if db.execute(text("SELECT count(*) FROM communes_contours")).scalar():
        return 0
    with gzip.open(CONTOURS_FICHIER, "rt") as f:
        fc = json.load(f)
    feats = fc["features"]
    if {x["properties"]["code"] for x in feats} != CODES_974:
        raise RuntimeError("fichier de contours embarqué incomplet")
    db.execute(text("""INSERT INTO communes_contours (code, nom, geom, charge_le)
        VALUES (:code, :nom, ST_Multi(ST_SetSRID(ST_GeomFromGeoJSON(:g), 4326)), CAST(:le AS timestamptz))"""),
               [{"code": x["properties"]["code"], "nom": x["properties"]["nom"],
                 "g": json.dumps(x["geometry"]), "le": fc["charge_le"]} for x in feats])
    return len(feats)


def construire_referentiel(db) -> str:
    """(Re)construit `communes_rattachement` : contours officiels découpés (≤ 256 sommets) en 2975.
    Renvoie la source utilisée. 24 communes exigées."""
    officiels = bool(db.execute(text("SELECT to_regclass('communes_contours') IS NOT NULL")).scalar()) \
        and db.execute(text("SELECT count(DISTINCT nom) FROM communes_contours")).scalar() == 24
    source = ("SELECT nom, ST_Transform(geom, 2975) AS g FROM communes_contours" if officiels else
              "SELECT commune AS nom, ST_Transform(ST_BuildArea(geom_3857), 2975) AS g FROM mvt_communes")
    db.execute(text(f"DROP TABLE IF EXISTS {REFERENTIEL}_neuf"))
    db.execute(text(f"""CREATE TABLE {REFERENTIEL}_neuf AS
        SELECT nom, ST_Subdivide(ST_MakeValid(g), 256)::geometry(Polygon, 2975) AS g
        FROM ({source}) s"""))
    n = db.execute(text(f"SELECT count(DISTINCT nom) FROM {REFERENTIEL}_neuf")).scalar()
    if n != 24:
        raise RuntimeError(f"référentiel communal incomplet ({n}/24) — rattachement non posé")
    db.execute(text(f"CREATE INDEX ON {REFERENTIEL}_neuf USING gist (g)"))
    db.execute(text(f"DROP TABLE IF EXISTS {REFERENTIEL}"))
    db.execute(text(f"ALTER TABLE {REFERENTIEL}_neuf RENAME TO {REFERENTIEL}"))
    origine = "communes_contours" if officiels else "mvt_communes"
    db.execute(text(f"COMMENT ON TABLE {REFERENTIEL} IS '{origine}'"))
    return origine


def etat(db) -> dict:
    return {
        "referentiel": bool(db.execute(text(f"SELECT to_regclass('{REFERENTIEL}') IS NOT NULL")).scalar()),
        "origine_referentiel": db.execute(text(
            f"SELECT obj_description(to_regclass('{REFERENTIEL}'), 'pg_class')")).scalar(),
        "contours_officiels": bool(db.execute(text(
            "SELECT to_regclass('communes_contours') IS NOT NULL")).scalar()) and db.execute(text(
            "SELECT count(DISTINCT code) FROM communes_contours")).scalar() == 24,
        "version_fonction": db.execute(text(
            "SELECT obj_description(to_regprocedure('labuse_commune_geo(geometry)'), 'pg_proc')")).scalar(),
        "trigger": bool(db.execute(text(
            "SELECT count(*) FROM pg_trigger WHERE tgname = 'trg_layers_rattachement' "
            "AND NOT tgisinternal AND tgenabled <> 'D'")).scalar()),   # désactivé = absent
    }


def poser(db) -> str:
    """Dans la transaction de l'appelant : contours officiels, PUIS référentiel, PUIS fonctions et
    trigger (jamais le trigger sans référentiel). Renvoie l'origine du référentiel."""
    db.execute(text("SELECT pg_advisory_xact_lock(hashtext('labuse.rattachement_commune'))"))
    charger_contours(db)
    e = etat(db)
    origine = e["origine_referentiel"]
    if not e["referentiel"] or (e["contours_officiels"] and origine != "communes_contours"):
        origine = construire_referentiel(db)
    db.execute(text(FONCTION_COMMUNE))
    db.execute(text("ALTER TABLE spatial_layers ADD COLUMN IF NOT EXISTS commune_geometrie text"))
    db.execute(text(FONCTION_TRIGGER))
    db.execute(text(TRIGGER))
    return origine


#: Posé UNIQUEMENT par tests/conftest.py quand la suite tourne sur `labuse_test`, base partagée avec les
#: hooks des autres branches (qui n'ont pas le réglage de session `labuse.rattachement=off`) : le trigger
#: n'y est jamais laissé posé. Aucun écrivain applicatif ne le pose (verrou).
SANS_POSE_ENV = "LABUSE_RATTACHEMENT_SANS_POSE"


def ensure_rattachement_commune(engine) -> bool:
    """Pose contours + référentiel + fonctions + trigger s'ils manquent ou ont changé de VERSION.
    Chemin nominal (tout posé, même version, référentiel officiel) : une lecture, aucun DDL.
    Ne lève JAMAIS : un échec est journalisé et `ensure_schema` continue (les écritures ne sont pas
    bloquées : sans trigger, elles passent comme avant). Renvoie True si posé ici."""
    if os.environ.get(SANS_POSE_ENV) == "1":   # suite de tests sur la base PARTAGÉE labuse_test (conftest)
        return False
    try:
        with engine.connect() as c:
            if not c.execute(text("SELECT to_regclass('spatial_layers') IS NOT NULL")).scalar():
                return False
            e = etat(c)
        if (e["referentiel"] and e["version_fonction"] == VERSION and e["trigger"]
                and e["origine_referentiel"] == "communes_contours"):
            return False
        with engine.begin() as db:
            db.execute(text("SET LOCAL statement_timeout = '300s'"))
            db.execute(text("SET LOCAL lock_timeout = '30s'"))
            origine = poser(db)
        log.info("rattachement communal posé (référentiel : %s)", origine)
        return True
    except Exception:  # noqa: BLE001 — jamais bloquant au démarrage
        log.exception("rattachement communal NON posé — les écritures continuent sans lui")
        return False
