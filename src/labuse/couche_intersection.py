"""VITESSE-FIX-1 lot B — matérialisation des intersections parcelle × couche.

L'audit VITESSE-AUDIT-1 (VIT-001/VIT-004) a montré que `ST_Area(ST_Intersection(parcelle, couche))`
calculé AU VOL coûte ~8,4 s sur la fiche (servitudes dpu/peb/sup/prescription) et ~4,8 s sur le
Gabarit (zone `plu_gpu_zone`). La géométrie d'intersection est ici précalculée UNE fois par
`build-mvt` et rangée dans `parcel_couche_intersection` ; les lecteurs (fiche, Gabarit) la lisent.

RÈGLE « RÉSULTAT IDENTIQUE ». Pour les collections de servitudes, leur union topologique est
préparée une fois (GEOS la refaisait à chaque intersection). Aucun découpage ni simplification :
l’emprise géométrique est identique (ST_Equals), même si la structure de collection varie ; les lecteurs de servitudes
ne lisent que la surface. Les zones PLU gardent les arguments et l’ordre historiques.
On range la géométrie issue de `ST_Intersection` (collection préparée pour les servitudes)
(stockage PostGIS double précision = sans perte), PAS une version simplifiée : aucun `ST_MakeValid`
ajouté, aucun changement de SRID, aucune tolérance. Les lecteurs réappliquent EXACTEMENT les mêmes
expressions aval (`ST_Area`, `ST_CollectionExtract`, `ST_Transform`, `ST_AsGeoJSON`, `ST_AsText`) sur
la géométrie rangée → sortie identique au calcul au vol.

FRAÎCHEUR. La table porte la version des sources dont elle dépend (couches SUP/servitudes/zone +
cadastre). `fraiche()` compare la version rangée à la version courante ; en cas de désalignement le
lecteur REPASSE au calcul au vol (jamais de surface périmée). Reconstruite par `build-mvt`
(orchestration unique `rebuild_mvt_servies`, comme `parcel_zone_plu`).
"""
from __future__ import annotations

from collections.abc import Callable

from sqlalchemy import text
from sqlalchemy.orm import Session

TABLE = "parcel_couche_intersection"
_STAGING = TABLE + "_build"
_META = TABLE + "_meta"

# Deux populations INDÉPENDANTES, à fraîcheur séparée :
#  - SERVITUDES (fiche) : dpu/peb/sup + prescription 01/05. Peu de parcelles concernées → build léger.
#    Construites TOUJOURS.
#  - ZONE PLU (Gabarit) : plu_gpu_zone. Toutes les parcelles la coupent + zones commune-larges →
#    build TRÈS lourd. Construite UNIQUEMENT sur demande explicite (`with_zone=True`). Par défaut le
#    Gabarit reste au calcul au vol.
_FILTER_SERV = ("(sl.kind IN ('dpu','peb','sup') "
                "OR (sl.kind = 'plu_gpu_prescription' AND sl.subtype IN ('01','05')))")
_FILTER_ZONE = "sl.kind = 'plu_gpu_zone'"
_KINDS_SERV = ("dpu", "peb", "sup", "plu_gpu_prescription")
_KEY_SERV = "serv_version"
_KEY_ZONE = "zone_version"


def _fingerprint(db: Session, kinds: tuple[str, ...]) -> str:
    """Empreinte des sources d'une population : couches (max created_at + compte) + cadastre (compte +
    max id). Change à toute nouvelle version de ces couches OU du cadastre → force le recalcul au vol."""
    row = db.execute(text(
        """
        SELECT
          (SELECT coalesce(to_char(max(created_at), 'YYYYMMDDHH24MISSMS'), '0') || ':' || count(*)
             FROM spatial_layers WHERE kind = ANY(:kinds)) AS couches,
          (SELECT count(*) || ':' || coalesce(max(id), 0) FROM parcels) AS cadastre
        """
    ), {"kinds": list(kinds)}).mappings().first()
    return f"c={row['couches']}|p={row['cadastre']}"


def serv_version(db: Session) -> str:
    """Version des sources de la population SERVITUDES (fiche)."""
    return _fingerprint(db, _KINDS_SERV)


def zone_version(db: Session) -> str:
    """Version des sources de la population ZONE PLU (Gabarit)."""
    return _fingerprint(db, ("plu_gpu_zone",))


def _meta_get(db: Session, key: str) -> str | None:
    if not db.execute(text("SELECT to_regclass(:t)"), {"t": TABLE}).scalar():
        return None
    if not db.execute(text("SELECT to_regclass(:t)"), {"t": _META}).scalar():
        return None
    return db.execute(text(f"SELECT value FROM {_META} WHERE key = :k"), {"k": key}).scalar()


def fraiche(db: Session) -> bool:
    """SERVITUDES (fiche) : table présente ET version servitudes alignée. Sinon → calcul au vol."""
    stored = _meta_get(db, _KEY_SERV)
    return bool(stored) and stored == serv_version(db)


def fraiche_zone(db: Session) -> bool:
    """ZONE PLU (Gabarit) : table présente ET population zone CONSTRUITE (version zone posée) ET alignée.
    Par défaut (build servitudes seulement) → False → le Gabarit reste au calcul au vol."""
    stored = _meta_get(db, _KEY_ZONE)
    return bool(stored) and stored == zone_version(db)



def filtre_kinds(with_zone: bool = False) -> str:
    """Prédicat SQL (alias `sl`) des couches matérialisées : servitudes (+ zone PLU si demandé)."""
    return f"({_FILTER_SERV} OR {_FILTER_ZONE})" if with_zone else _FILTER_SERV


def groupes_geometrie(db: Session, kind_filter: str) -> tuple[list[int], list[int]]:
    """COUVERTURE-24 — couches à GÉOMÉTRIE IDENTIQUE (octet pour octet, EWKB) regroupées : 417 SUP pour
    123 géométries (un même périmètre PPR porté par plusieurs servitudes). L'intersection est calculée
    UNE fois par représentant (plus petit id) puis recopiée à chaque couche du groupe : même fonction,
    mêmes octets en entrée → mêmes octets en sortie. La zone PLU (ordre d'arguments inverse, cf.
    `tranche_sql`) n'est jamais regroupée avec une servitude. Renvoie (layer_ids, rep_ids) alignés."""
    rows = db.execute(text(f"""
        SELECT array_agg(sl.id ORDER BY sl.id) AS ids
        FROM spatial_layers sl
        WHERE {kind_filter}
        GROUP BY (sl.kind = 'plu_gpu_zone'), ST_AsEWKB(sl.geom_2975)
    """)).all()
    lids: list[int] = []
    reps: list[int] = []
    for (ids,) in rows:
        lids.extend(ids)
        reps.extend([ids[0]] * len(ids))
    return lids, reps


def tranche_sql(kind_filter: str, cible: str = _STAGING) -> str:
    """Requête d'UNE tranche de parcelles [:a, :b). Paramètres :a, :b, :lids, :reps (`groupes_geometrie`).

    ORDRE DES ARGUMENTS de ST_Intersection = celui du LECTEUR de chaque kind (les kinds sont disjoints
    entre lecteurs) : la fiche fait ST_Intersection(parcelle, couche) (ne lit que l'aire), le Gabarit
    fait ST_Intersection(zone, parcelle) (lit la GÉOMÉTRIE). L'ordre change l'ordre des sommets → la
    chaîne WKT/GeoJSON ET l'aire au 1e-13 près. On range donc chaque ligne dans l'ordre EXACT de son
    lecteur → sortie bit-à-bit identique pour les zones PLU. Les servitudes conservent leur
    surface et leur emprise exacte ; leur structure de collection peut varier.
    Les unions par dimension de GEOS sont préparées une fois. Les composantes linéaires et
    ponctuelles sont conservées ; seule leur partie déjà portée par une dimension supérieure
    est retranchée, comme dans StructuredCollection, sans modifier la partie surfacique.

    COUVERTURE-24 (vitesse, résultat identique) : (1) CTE MATERIALIZED → `ST_Intersection` évalué UNE
    fois par paire (l'ancien LATERAL était aplati : calcul doublé pour `ST_Area` et la géométrie) ;
    (2) union topologique des collections préparée une fois, sans simplification ;
    (3) seuls les REPRÉSENTANTS de géométrie sont intersectés, puis recopiés à chaque couche du groupe."""
    return f"""
        WITH grp AS (
            SELECT g.layer_id, g.rep_id
            FROM unnest(CAST(:lids AS integer[]), CAST(:reps AS integer[])) AS g(layer_id, rep_id)
        ), prepared AS MATERIALIZED (
            SELECT sl.id, sl.kind, sl.geom_2975,
                   sl.kind <> 'plu_gpu_zone' AND ST_GeometryType(sl.geom_2975) = 'ST_GeometryCollection' AS mixed,
                   CASE WHEN sl.kind <> 'plu_gpu_zone' AND ST_GeometryType(sl.geom_2975) = 'ST_GeometryCollection'
                        THEN ST_UnaryUnion(ST_CollectionExtract(sl.geom_2975, 3)) END AS polygons,
                   CASE WHEN sl.kind <> 'plu_gpu_zone' AND ST_GeometryType(sl.geom_2975) = 'ST_GeometryCollection'
                        THEN ST_UnaryUnion(ST_CollectionExtract(sl.geom_2975, 2)) END AS lines,
                   CASE WHEN sl.kind <> 'plu_gpu_zone' AND ST_GeometryType(sl.geom_2975) = 'ST_GeometryCollection'
                        THEN ST_UnaryUnion(ST_CollectionExtract(sl.geom_2975, 1)) END AS points
            FROM spatial_layers sl
            WHERE {kind_filter}
              AND sl.id IN (SELECT rep_id FROM grp WHERE layer_id = rep_id)
        ), inter AS MATERIALIZED (
            SELECT p.id AS parcel_id, sl.id AS rep_id,
                   CASE WHEN sl.kind = 'plu_gpu_zone'
                          THEN ST_Intersection(sl.geom_2975, p.geom_2975)
                        WHEN sl.mixed THEN ST_Intersection(p.geom_2975, sl.polygons)
                        ELSE ST_Intersection(p.geom_2975, sl.geom_2975) END AS g,
                   CASE WHEN sl.mixed THEN ST_Intersection(p.geom_2975, sl.lines) END AS l,
                   CASE WHEN sl.mixed THEN ST_Intersection(p.geom_2975, sl.points) END AS pt
            FROM parcels p
            JOIN prepared sl ON ST_Intersects(p.geom_2975, sl.geom_2975)
            WHERE p.id >= :a AND p.id < :b
        ), lower_dimensions AS MATERIALIZED (
            SELECT parcel_id, rep_id, g,
                   CASE WHEN l IS NOT NULL THEN ST_Difference(l, g) END AS l,
                   CASE WHEN pt IS NOT NULL THEN ST_Difference(pt, g) END AS pt
            FROM inter
        ), shapes AS (
            SELECT parcel_id, rep_id,
                   CASE WHEN l IS NULL THEN g
                        ELSE ST_Collect(ARRAY[g, l, ST_Difference(pt, l)]) END AS g
            FROM lower_dimensions
        )
        INSERT INTO {cible} (parcel_id, layer_id, kind, subtype, area_m2, geom_2975)
        SELECT inter.parcel_id, sl.id, sl.kind, sl.subtype, ST_Area(inter.g) AS area_m2, inter.g AS geom_2975
        FROM shapes inter
        JOIN grp ON grp.rep_id = inter.rep_id
        JOIN spatial_layers sl ON sl.id = grp.layer_id
    """


def inserer_tranche(db: Session, a: int, b: int, kind_filter: str,
                    groupes: tuple[list[int], list[int]], cible: str = _STAGING) -> int:
    """Insère les intersections des parcelles d'id [a, b) dans `cible`. Renvoie le nombre de lignes."""
    return db.execute(text(tranche_sql(kind_filter, cible)),
                      {"a": a, "b": b, "lids": groupes[0], "reps": groupes[1]}).rowcount or 0


def build(db: Session, log: Callable[..., None] = lambda *_: None, chunk: int = 4000,
          with_zone: bool = False) -> int:
    """(Re)construit `parcel_couche_intersection` PAR TRANCHES de parcelles, dans une table de
    STAGING, puis bascule atomiquement (RENAME) — ne tient jamais un verrou long sur la table servie,
    ne bloque pas la base partagée. Idempotent. Renvoie le nombre de lignes.

    Par DÉFAUT : SERVITUDES seulement (fiche) — léger. `with_zone=True` ajoute la population ZONE PLU
    (Gabarit) — TRÈS lourde (zones commune-larges), à réserver à une fenêtre de maintenance.

    `lock_timeout` court : si le cadastre/les couches sont verrouillés par un autre run, la tranche
    échoue vite et le batch est relançable — plutôt que de faire la file d'attente."""
    _kind_filter = filtre_kinds(with_zone)
    v_serv = serv_version(db)
    v_zone = zone_version(db) if with_zone else None
    db.execute(text("SET lock_timeout = '5s'"))
    db.execute(text(f"DROP TABLE IF EXISTS {_STAGING}"))
    # Schéma figé (pas de CREATE AS, pour maîtriser types + colonne géométrie).
    db.execute(text(f"""
        CREATE TABLE {_STAGING} (
            parcel_id integer NOT NULL,
            layer_id  integer NOT NULL,
            kind      varchar NOT NULL,
            subtype   varchar,
            area_m2   double precision,
            geom_2975 geometry
        )
    """))
    db.commit()

    # bornes de tranches sur parcels.id
    lo, hi = db.execute(text("SELECT coalesce(min(id),0), coalesce(max(id),0) FROM parcels")).first()
    groupes = groupes_geometrie(db, _kind_filter)
    log(f"  {TABLE}: {len(groupes[0])} couches, {len(set(groupes[1]))} géométries distinctes")
    total = 0
    start = lo
    while start <= hi:
        end = start + chunk
        db.execute(text("SET lock_timeout = '5s'"))
        n = inserer_tranche(db, start, end, _kind_filter, groupes)
        db.commit()
        total += n or 0
        if start // chunk % 25 == 0:
            log(f"  {TABLE}: parcelles {start}..{end} (+{n}, cumul {total})")
        start = end

    # index avant bascule
    db.execute(text(f"CREATE INDEX ON {_STAGING} (parcel_id)"))
    db.execute(text(f"CREATE INDEX ON {_STAGING} (kind, subtype)"))
    db.execute(text(f"CREATE INDEX ON {_STAGING} USING gist (geom_2975)"))
    db.commit()

    # bascule atomique + meta version
    db.execute(text("SET lock_timeout = '5s'"))
    db.execute(text(f"DROP TABLE IF EXISTS {TABLE}"))
    db.execute(text(f"ALTER TABLE {_STAGING} RENAME TO {TABLE}"))
    db.execute(text(f"""
        CREATE TABLE IF NOT EXISTS {_META} (key varchar PRIMARY KEY, value varchar, updated_at timestamptz)
    """))
    # Version SERVITUDES toujours posée. Version ZONE posée si construite, SINON RETIRÉE (le Gabarit
    # doit rester au calcul au vol tant que la population zone n'est pas bâtie).
    db.execute(text(f"""
        INSERT INTO {_META} (key, value, updated_at) VALUES (:k, :v, now())
        ON CONFLICT (key) DO UPDATE SET value = excluded.value, updated_at = now()
    """), {"k": _KEY_SERV, "v": v_serv})
    if with_zone:
        db.execute(text(f"""
            INSERT INTO {_META} (key, value, updated_at) VALUES (:k, :v, now())
            ON CONFLICT (key) DO UPDATE SET value = excluded.value, updated_at = now()
        """), {"k": _KEY_ZONE, "v": v_zone})
    else:
        db.execute(text(f"DELETE FROM {_META} WHERE key = :k"), {"k": _KEY_ZONE})
    db.commit()
    log(f"{TABLE} : {total} intersections matérialisées "
        f"(servitudes{' + zone PLU' if with_zone else ' seulement'}, serv_version {v_serv}).")
    return total
