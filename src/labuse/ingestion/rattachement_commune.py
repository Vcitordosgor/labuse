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

import logging

from sqlalchemy import text

log = logging.getLogger(__name__)

REFERENTIEL = "communes_rattachement"
VERSION = "sources-fix-4.1"   # change ⇒ la fonction et le trigger sont reposés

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
  IF NEW.commune IS NOT NULL AND NEW.geom IS NOT NULL THEN
    NEW.commune := coalesce(labuse_commune_geo(coalesce(NEW.geom_2975, ST_Transform(NEW.geom, 2975))),
                            NEW.commune);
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
    return "communes_contours" if officiels else "mvt_communes"


def etat(db) -> dict:
    return {
        "referentiel": bool(db.execute(text(f"SELECT to_regclass('{REFERENTIEL}') IS NOT NULL")).scalar()),
        "version_fonction": db.execute(text(
            "SELECT obj_description(to_regprocedure('labuse_commune_geo(geometry)'), 'pg_proc')")).scalar(),
        "trigger": bool(db.execute(text(
            "SELECT count(*) FROM pg_trigger WHERE tgname = 'trg_layers_rattachement' "
            "AND NOT tgisinternal")).scalar()),
    }


def ensure_rattachement_commune(engine) -> bool:
    """Pose référentiel + fonctions + trigger s'ils manquent ou ont changé de VERSION.
    Chemin nominal (tout posé, même version) : une lecture, aucun DDL. Renvoie True si posé ici."""
    with engine.connect() as c:
        e = etat(c)
    if e["referentiel"] and e["version_fonction"] == VERSION and e["trigger"]:
        return False
    with engine.connect() as c:
        disponible = any(c.execute(text(f"SELECT to_regclass('{t}') IS NOT NULL")).scalar()
                         for t in ("communes_contours", "mvt_communes"))
    if not e["referentiel"] and not disponible:
        # base vide (tests, première installation) : rien à rattacher tant qu'aucun contour n'existe ;
        # `doctor`/le test de verrou signalent l'absence du trigger sur une base peuplée.
        log.warning("rattachement communal non posé : ni communes_contours ni mvt_communes")
        return False
    with engine.begin() as db:
        db.execute(text("SELECT pg_advisory_xact_lock(hashtext('labuse.rattachement_commune'))"))
        if not e["referentiel"]:
            construire_referentiel(db)
        db.execute(text(FONCTION_COMMUNE))
        db.execute(text(FONCTION_TRIGGER))
        db.execute(text(TRIGGER))
    return True
