"""Contexte d'évaluation : accès PostGIS partagé par les couches.

Centralise les requêtes spatiales (intersection en 2975, voisinage par rayon)
pour qu'aucune couche ne réécrive de SQL — et que la discipline CRS reste tenue.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from .. import config


@dataclass
class ParcelRef:
    id: int
    idu: str
    commune: str | None = None
    surface_m2: float | None = None


@dataclass
class Intersection:
    subtype: str | None
    name: str | None
    coverage: float            # part (0..1) de la parcelle couverte, calculée en 2975
    attrs: dict[str, Any]
    source_name: str | None
    id: int | None = None      # spatial_layers.id — pour source_table/source_id (cliquable)


class EvalContext:
    def __init__(self, session: Session, rules: dict | None = None):
        self.session = session
        self.rules = rules or config.cascade_rules()
        self._source_ids: dict[str, int | None] = {}
        self._kind_present: dict[str, bool] = {}
        self._kind_present_commune: dict[tuple[str, str], bool] = {}   # M70 déc. 2 (présence par commune)
        # Caches batch (remplis par prime()) : évitent une requête par parcelle×couche.
        self._primed_ids: set[int] = set()
        self._inter: dict[tuple[int, str], list[Intersection]] = {}
        self._centroid: dict[tuple[int, str], bool] = {}
        self._near: dict[tuple[int, str], float] = {}   # min distance (m, 2975) à un kind linéaire
        self._dvf: dict[int, dict[int, dict]] = {}
        self._sitadel: dict[int, dict] = {}
        self._ff: dict[int, dict] = {}
        self._fbz: dict[int, tuple[int, int, int]] = {}
        # Signaux du garde-fou faux positifs (surface/pente/OSM/bâti/accès), calculés en batch
        # par le pipeline (compute_declass_signals) et injectés AVANT la cascade. La couche `bati`
        # (étage 0) lit ici son signal bâti — la couche kind='batiment' étant exclue du prime().
        self.declass_signals: dict[int, dict] = {}
        # Étage 1 (dry-run) : plus proche POI d'un kind (dist, id, name, attrs) sous un cap, et
        # distances d'aménités pré-calculées (parcel_amenites).
        self._nearest: dict[tuple[int, str], dict] = {}
        self._amenites: dict[int, dict] = {}
        # Étage 2 (dry-run) : signaux d'accessibilité par parcelle (vues INPI/BODACC).
        self._bodacc: dict[int, dict] = {}
        self._bodacc_sondage: dict[int, dict] = {}   # M70 déc. 3 (journal bodacc_sondages par parcelle)
        self._propension: dict[int, dict] = {}
        self._sub_present: bool | None = None   # cache subdivisé présent ? (mémoïsé, cf. union_coverage)

    # ───────────────────────── batch (commune entière) ─────────────────────────

    def _layer_params(self, name: str) -> dict:
        for lc in self.rules.get("layers", []):
            if lc.get("name") == name:
                return lc.get("params", {}) or {}
        return {}

    def prime(self, parcel_ids: list[int]) -> None:
        """Précalcule EN BATCH les requêtes spatiales pour tout l'ensemble de parcelles
        (une requête par famille au lieu d'une par parcelle×couche) — brief §4 : la
        cascade tourne en batch sur toute la commune. Les getters lisent ensuite le cache."""
        ids = list(parcel_ids)
        if not ids:
            return
        self._primed_ids = set(ids)

        # kind='batiment' (>10k polygones BD TOPO par commune) est EXCLU : aucune couche
        # cascade ne le lit — il alimente le DÉCLASSEMENT (compute_declass_signals) et la
        # fiche « Occupation », qui font leurs propres requêtes ciblées. Le garder ici
        # multiplierait le coût d'intersection sans changer aucun verdict.
        # CACHE PRÉ-SUBDIVISÉ (optionnel) : `spatial_layers_sub` (mêmes pièces ≤256 sommets,
        # construit UNE fois par `ensure_spatial_layers_sub`) évite de RE-subdiviser les mêmes
        # couches PPR/aléa à chaque lot (ST_Subdivide = 95 % du coût de prime, ×64 mesuré) et
        # indexe l'intersection (GiST sur les pièces). Coverage STRICTEMENT identique (Σ pièces
        # = géométrie entière ; écart 0,0 mesuré). Absent → repli sur le découpage à la volée
        # (comportement historique inchangé). La table est un cache dérivé de la géométrie STATIQUE
        # de spatial_layers ; la reconstruire si les couches changent (drop → ensure).
        # RESTRICTION AUX KINDS LUS PAR LA CASCADE (fix/saint-leu-1) : `_inter` n'est consulté que
        # par `intersections(pid, kind)`, et SEULS les kinds de `cascade_intersection_kinds` y sont
        # demandés. Un kind présent en base mais jamais lu (batiment_cosia ~37 k pièces/Saint-Leu,
        # piscine_cosia, construction_*, transport_*…) faisait pourtant une intersection par pièce ×
        # parcelle — le COÛT DOMINANT en tissu dense (Saint-Leu ~1,3 parc/s, worker bloqué). On le
        # coupe à la source (filtre kind dans le JOIN, AVANT ST_Intersection). Verdicts STRICTEMENT
        # identiques (ces kinds n'étaient lus par aucune couche). `batiment` reste exclu de fait
        # (absent du set). (Autres communes : même set, surcoût nul — elles n'ont pas ces kinds denses.)
        from .cablage import cascade_intersection_kinds
        kinds = sorted(cascade_intersection_kinds(self.rules))
        _has_sub = self.session.execute(
            text("SELECT to_regclass('spatial_layers_sub') IS NOT NULL")).scalar()
        if _has_sub:
            inter_sql = """
                SELECT b.id AS pid, s.lid AS lid, s.kind, s.subtype, s.name, s.attrs,
                       SUM(ST_Area(ST_Intersection(b.geom_2975, s.g)))
                         / NULLIF(MAX(ST_Area(b.geom_2975)), 0) AS coverage,
                       ds.name AS source_name
                FROM parcels b
                JOIN spatial_layers_sub s ON s.kind = ANY(:kinds)
                                         AND b.geom_2975 && s.g AND ST_Intersects(b.geom_2975, s.g)
                LEFT JOIN data_sources ds ON ds.id = s.data_source_id
                WHERE b.id = ANY(:ids)
                GROUP BY b.id, s.lid, s.kind, s.subtype, s.name, s.attrs, ds.name
                """
        else:
            inter_sql = """
                -- ST_Subdivide(256) : certains polygones PPR/aléa DEAL atteignent ~221 906 sommets ;
                -- ST_Intersection (overlay GEOS) sur ces géométries bloque des lots entiers. On
                -- découpe chaque couche en pièces ≤256 sommets — Σ pièces = géométrie d'origine —
                -- puis on RE-SOMME l'aire par zone logique. Coverage EXACTE (identique au full à
                -- 5×10⁻¹³). `parts` restreint au bbox du lot (`&&`, GiST). batiment exclu.
                WITH batch AS (SELECT id, geom_2975 FROM parcels WHERE id = ANY(:ids)),
                bbox AS (SELECT ST_SetSRID(ST_Extent(geom_2975)::geometry, 2975) AS g FROM batch),
                parts AS (
                    SELECT sl.id AS lid, sl.kind, sl.subtype, sl.name, sl.attrs,
                           sl.data_source_id, ST_Subdivide(sl.geom_2975, 256) AS g
                    FROM spatial_layers sl, bbox
                    WHERE sl.kind = ANY(:kinds) AND sl.geom_2975 && bbox.g AND ST_Dimension(sl.geom_2975) = 2
                    UNION ALL
                    SELECT sl.id AS lid, sl.kind, sl.subtype, sl.name, sl.attrs,
                           sl.data_source_id, sl.geom_2975 AS g
                    FROM spatial_layers sl, bbox
                    WHERE sl.kind = ANY(:kinds) AND sl.geom_2975 && bbox.g AND ST_Dimension(sl.geom_2975) < 2
                )
                SELECT b.id AS pid, parts.lid AS lid, parts.kind, parts.subtype, parts.name, parts.attrs,
                       SUM(ST_Area(ST_Intersection(b.geom_2975, parts.g)))
                         / NULLIF(MAX(ST_Area(b.geom_2975)), 0) AS coverage,
                       ds.name AS source_name
                FROM batch b
                JOIN parts ON ST_Intersects(b.geom_2975, parts.g)
                LEFT JOIN data_sources ds ON ds.id = parts.data_source_id
                GROUP BY b.id, parts.lid, parts.kind, parts.subtype, parts.name, parts.attrs, ds.name
                """
        for r in self.session.execute(text(inter_sql), {"ids": ids, "kinds": kinds}).mappings().all():
            self._inter.setdefault((r["pid"], r["kind"]), []).append(
                Intersection(r["subtype"], r["name"], float(r["coverage"] or 0.0), r["attrs"] or {},
                             r["source_name"], id=r["lid"]))

        # Centroïde ∈ entité : SEULE la couche « eau » consomme centroid_in (cf. EauLayer).
        # On restreint donc la précomputation au `kind` concerné, sinon on testait
        # ST_Contains sur les 244k entités de TOUS les kinds — requête DOMINANTE du batch
        # (ex. ~7 min pour un lot de 2000 parcelles). Résultat STRICTEMENT IDENTIQUE :
        # centroid_in n'est jamais lu pour les autres kinds (un seul appelant, vérifié).
        centroid_kinds = {k for k in (self._layer_params("eau").get("spatial_kind"),) if k}
        if centroid_kinds:
            for pid, kind in self.session.execute(
                text(
                    """SELECT p.id, sl.kind FROM parcels p
                       JOIN spatial_layers sl ON sl.kind = ANY(:kinds)
                         AND ST_Contains(sl.geom, p.centroid)
                       WHERE p.id = ANY(:ids)"""
                ), {"ids": ids, "kinds": list(centroid_kinds)}
            ).all():
                self._centroid[(pid, kind)] = True

        # Distance min (m, 2975) à des kinds où la PROXIMITÉ compte (ST_Intersects ne la capte
        # pas) : ravine (axe linéaire) + water (surface → BORD/berge, 2.C). Batché sous un rayon
        # de garde, comme centroid_in. Consommé par la couche `ravine`.
        rp = self._layer_params("ravine")
        if rp.get("enabled", True) is not False and rp.get("spatial_kind"):
            near_cap = float(rp.get("search_cap_m", 60))
            near_kinds = [rp["spatial_kind"]] + list(rp.get("berge_kinds", []))
            # SOURCES-1 lot 2 — la couche `dpf` (marchepied 3,25 m, DEAL Carmen) consomme la
            # même mécanique de distance : son kind rejoint le batch (cap partagé ≥ ses seuils).
            dpf = self._layer_params("dpf")
            if dpf.get("spatial_kind"):
                near_kinds.append(dpf["spatial_kind"])
                near_cap = max(near_cap, float(dpf.get("search_cap_m", 60)))
            for k in near_kinds:
                for pid, dist in self.session.execute(
                    text(
                        """SELECT p.id, MIN(ST_Distance(p.geom_2975, sl.geom_2975)) AS d
                           FROM parcels p JOIN spatial_layers sl ON sl.kind = :k
                             AND ST_DWithin(p.geom_2975, sl.geom_2975, :cap)
                           WHERE p.id = ANY(:ids) GROUP BY p.id"""
                    ), {"ids": ids, "k": k, "cap": near_cap}
                ).all():
                    self._near[(pid, k)] = float(dist)

        dp = self._layer_params("dvf")
        years = dp.get("lookback_years", 5)
        for radius in dp.get("radii_m", [250, 500, 1000]):
            self._dvf[radius] = {}
            for r in self.session.execute(
                text(
                    """SELECT p.id AS pid, count(*) AS n,
                              percentile_cont(0.5) WITHIN GROUP (ORDER BY d.valeur_fonciere) AS med,
                              percentile_cont(0.5) WITHIN GROUP (
                                ORDER BY d.valeur_fonciere / NULLIF(d.surface_terrain, 0))
                                FILTER (WHERE d.surface_terrain > 0 AND d.valeur_fonciere > 0) AS med_em2
                       FROM parcels p JOIN dvf_mutations d
                         ON ST_DWithin(ST_Transform(p.centroid, 2975), ST_Transform(d.geom, 2975), :r)
                       WHERE p.id = ANY(:ids)
                         AND (d.date_mutation IS NULL OR d.date_mutation >= now() - (:yrs || ' years')::interval)
                       GROUP BY p.id"""
                ), {"ids": ids, "r": radius, "yrs": years}
            ).mappings().all():
                self._dvf[radius][r["pid"]] = {"count": int(r["n"] or 0),
                                               "median_value": float(r["med"]) if r["med"] else None,
                                               "median_eur_m2": float(r["med_em2"]) if r["med_em2"] else None}

        sp = self._layer_params("sitadel")
        for r in self.session.execute(
            text(
                """WITH pp AS (SELECT id, idu, centroid FROM parcels WHERE id = ANY(:ids))
                   SELECT pp.id AS pid,
                     count(*) FILTER (WHERE jsonb_exists(s.idu_codes, pp.idu)) AS matched,
                     count(*) FILTER (WHERE s.geom IS NOT NULL AND
                        ST_DWithin(ST_Transform(pp.centroid, 2975), ST_Transform(s.geom, 2975), :r)) AS nearby
                   FROM pp LEFT JOIN sitadel_permits s
                     ON (s.date IS NULL OR s.date >= now() - (:mo || ' months')::interval)
                        AND s.type = ANY(:types)
                   GROUP BY pp.id"""
            ), {"ids": ids, "r": sp.get("radius_m", 200), "mo": sp.get("lookback_months", 36),
                "types": sp.get("types", ["PC", "PA", "PD", "DP"])}
        ).mappings().all():
            self._sitadel[r["pid"]] = {"matched_idu": int(r["matched"] or 0), "nearby": int(r["nearby"] or 0)}

        for r in self.session.execute(
            text(
                """SELECT DISTINCT ON (psr.parcel_id) psr.parcel_id AS pid, psr.status, psr.raw_payload, psr.summary
                   FROM parcel_source_results psr JOIN data_sources ds ON ds.id = psr.data_source_id
                   WHERE ds.name = :ff AND psr.parcel_id = ANY(:ids)
                   ORDER BY psr.parcel_id, psr.fetched_at DESC"""
            ), {"ids": ids, "ff": "Fichiers fonciers (Cerema)"}
        ).mappings().all():
            self._ff[r["pid"]] = {"status": r["status"], "raw_payload": r["raw_payload"], "summary": r["summary"]}

        radius = config.opportunity_weights().get("feedback", {}).get("zone_radius_m", 300)
        for pid, fp, gl, ni in self.session.execute(
            text(
                """WITH fb AS (SELECT pc.centroid, pf.verdict
                              FROM parcel_feedback pf JOIN parcels pc ON pc.id = pf.parcel_id)
                   SELECT p.id,
                     count(*) FILTER (WHERE fb.verdict = 'false_positive') AS fp,
                     count(*) FILTER (WHERE fb.verdict = 'good_lead') AS gl,
                     count(*) FILTER (WHERE fb.verdict = 'not_interested') AS ni
                   FROM parcels p
                   JOIN fb ON ST_DWithin(ST_Transform(p.centroid,2975), ST_Transform(fb.centroid,2975), :r)
                   WHERE p.id = ANY(:ids) GROUP BY p.id"""
            ), {"ids": ids, "r": radius}
        ).all():
            self._fbz[pid] = (int(fp), int(gl), int(ni))

        # ── Étage 1 (dry-run) : proximité aux POI ponctuels (Géorisques) + aménités ──
        # Plus proche objet de chaque kind sous un cap (DISTINCT ON = le plus proche par parcelle),
        # avec son id (cliquable). Cap = param `proximite_m` ou le plus grand seuil `bandes_m`.
        for name in ("sol_pollue", "cavite", "icpe", "mvt"):
            p = self._layer_params(name)
            kind = p.get("spatial_kind")
            if not kind:
                continue
            cap = float(p.get("proximite_m") or max((p.get("bandes_m") or {"x": 50}).values()))
            for r in self.session.execute(
                text(
                    """SELECT DISTINCT ON (pa.id) pa.id AS pid, sl.id AS lid, sl.name, sl.subtype,
                              sl.attrs, ST_Distance(pa.geom_2975, sl.geom_2975) AS dist
                       FROM parcels pa JOIN spatial_layers sl ON sl.kind = :k
                         AND ST_DWithin(pa.geom_2975, sl.geom_2975, :cap)
                       WHERE pa.id = ANY(:ids)
                       ORDER BY pa.id, ST_Distance(pa.geom_2975, sl.geom_2975)"""
                ), {"ids": ids, "k": kind, "cap": cap}
            ).mappings().all():
                self._nearest[(r["pid"], kind)] = {
                    "dist": float(r["dist"]), "id": r["lid"], "name": r["name"],
                    "subtype": r["subtype"], "attrs": r["attrs"] or {}}

        # Aménités : distances déjà calculées (parcel_amenites) — lues en un coup.
        for r in self.session.execute(
            text("SELECT parcel_id, dist_ecole_m, dist_sante_m, dist_commerce_m, dist_tcsp_m "
                 "FROM parcel_amenites WHERE parcel_id = ANY(:ids)"), {"ids": ids}
        ).mappings().all():
            self._amenites[r["parcel_id"]] = dict(r)

        # ── Étage 2 (dry-run) : vues d'accessibilité, jointes par idu ──
        for r in self.session.execute(
            text("SELECT p.id AS pid, v.siren, v.type_procedure, v.date_annonce, v.url_source "
                 "FROM parcels p JOIN v_foncier_sous_pression v ON v.idu = p.idu WHERE p.id = ANY(:ids)"),
            {"ids": ids}).mappings().all():
            self._bodacc[r["pid"]] = dict(r)
        for r in self.session.execute(
            text("SELECT p.id AS pid, v.siren, v.age_max_dirigeant, v.propension_band, v.age_source "
                 "FROM parcels p JOIN v_foncier_propension_vendre v ON v.idu = p.idu WHERE p.id = ANY(:ids)"),
            {"ids": ids}).mappings().all():
            self._propension[r["pid"]] = dict(r)
        # M70 décision 3 — journal de sondage BODACC par PROPRIÉTAIRE (M71-D) : dit si le siren du
        # propriétaire a été sondé et le résultat, pour ne plus affirmer « aucune procédure » à nu.
        # Table optionnelle (créée par ingest_bodacc) → garde to_regclass.
        if self.session.execute(text("SELECT to_regclass('bodacc_sondages')")).scalar() is not None:
            for r in self.session.execute(
                text("SELECT p.id AS pid, pm.siren, bs.sonde_le, bs.resultat "
                     "FROM parcels p JOIN parcelle_personne_morale pm ON pm.idu = p.idu "
                     "LEFT JOIN bodacc_sondages bs ON bs.siren = pm.siren WHERE p.id = ANY(:ids)"),
                {"ids": ids}).mappings().all():
                self._bodacc_sondage[r["pid"]] = dict(r)

    def bodacc(self, parcel_id: int) -> dict | None:
        """Procédure collective la plus récente sur la parcelle (v_foncier_sous_pression). None sinon."""
        return self._bodacc.get(parcel_id)

    def bodacc_sondage(self, parcel_id: int) -> dict | None:
        """M70 déc. 3 — {siren, sonde_le, resultat} du propriétaire PM (journal bodacc_sondages).
        None si la parcelle n'a pas de propriétaire personne morale (rien à sonder)."""
        return self._bodacc_sondage.get(parcel_id)

    def propension(self, parcel_id: int) -> dict | None:
        """Signal âge dirigeant (v_foncier_propension_vendre). None si pas de PM/âge connu."""
        return self._propension.get(parcel_id)

    def nearest_point(self, parcel_id: int, kind: str) -> dict | None:
        """Plus proche objet ponctuel d'un kind sous le cap (dist, id, name, subtype, attrs). None sinon."""
        return self._nearest.get((parcel_id, kind))

    def amenites(self, parcel_id: int) -> dict | None:
        """Distances d'aménités pré-calculées (parcel_amenites) pour la parcelle."""
        return self._amenites.get(parcel_id)

    def feedback_counts(self, parcel_id: int) -> tuple[int, int, int]:
        """Agrégat du retour terrain dans la zone : (faux_positif, bon_lead, pas_intéressé) (§10)."""
        if parcel_id in self._primed_ids:
            return self._fbz.get(parcel_id, (0, 0, 0))
        radius = config.opportunity_weights().get("feedback", {}).get("zone_radius_m", 300)
        r = self.session.execute(
            text(
                """WITH fb AS (SELECT pc.centroid, pf.verdict
                              FROM parcel_feedback pf JOIN parcels pc ON pc.id = pf.parcel_id)
                   SELECT count(*) FILTER (WHERE fb.verdict = 'false_positive'),
                          count(*) FILTER (WHERE fb.verdict = 'good_lead'),
                          count(*) FILTER (WHERE fb.verdict = 'not_interested')
                   FROM parcels p
                   JOIN fb ON ST_DWithin(ST_Transform(p.centroid,2975), ST_Transform(fb.centroid,2975), :r)
                   WHERE p.id = :pid"""
            ), {"pid": parcel_id, "r": radius}
        ).first()
        return (int(r[0]), int(r[1]), int(r[2])) if r else (0, 0, 0)

    # ───────────────────────── requêtes spatiales ─────────────────────────

    def friches_parcelle(self, parcel_id: int) -> list[Intersection]:
        """Filiation confirmée distincte d'une emprise de friche confirmée."""
        from ..cartofriches_parcelle import sites_pour_parcelle
        idu = self.session.execute(text("SELECT idu FROM parcels WHERE id=:pid"),
                                   {"pid": parcel_id}).scalar()
        rows = sites_pour_parcelle(self.session, idu) if idu else []
        return [Intersection(r["subtype"], r["name"], float(r["coverage"]),
                             {**(r["attrs"] or {}),
                              "rattachement_indicatif": r["rattachement"] == "point_indicatif",
                              "filiation_confirmee": r["rattachement"] == "filiation_confirmee"},
                             r["source_name"], id=r["id"]) for r in rows]

    def intersections(self, parcel_id: int, kind: str) -> list[Intersection]:
        """Entités `spatial_layers` de ce `kind` qui intersectent la parcelle.

        ST_Intersects (test topologique, CRS-agnostique) pour le filtre ;
        couverture mesurée en 2975 (jamais en degrés).
        """
        if parcel_id in self._primed_ids:
            return self._inter.get((parcel_id, kind), [])
        sql = text(
            """
            SELECT sl.subtype, sl.name, sl.attrs,
                   ST_Area(ST_Intersection(p.geom_2975, sl.geom_2975))
                     / NULLIF(ST_Area(p.geom_2975), 0) AS coverage,
                   ds.name AS source_name
            FROM parcels p
            JOIN spatial_layers sl
              ON sl.kind = :kind AND ST_Intersects(p.geom_2975, sl.geom_2975)
            LEFT JOIN data_sources ds ON ds.id = sl.data_source_id
            WHERE p.id = :pid
            """
        )
        rows = self.session.execute(sql, {"kind": kind, "pid": parcel_id}).mappings().all()
        return [
            Intersection(r["subtype"], r["name"], float(r["coverage"] or 0.0), r["attrs"] or {}, r["source_name"])
            for r in rows
        ]

    def _spatial_sub_present(self) -> bool:
        """Le cache pré-subdivisé `spatial_layers_sub` (pièces ≤256 sommets + GiST sur `g`) est-il en
        base ? Mémoïsé une fois par contexte (un seul `to_regclass`)."""
        if self._sub_present is None:
            self._sub_present = bool(self.session.execute(
                text("SELECT to_regclass('spatial_layers_sub') IS NOT NULL")).scalar())
        return self._sub_present

    def _union_coverage(self, parcel_id: int, kind: str, filtre_sql: str, params: dict) -> tuple[float, float]:
        """Couverture UNIONNÉE (fraction, m² 2975) de la parcelle par les entités `kind` filtrées par
        `filtre_sql` (prédicat sur l'alias `z`). ST_Union AVANT le ratio (polygones superposés comptés
        une seule fois). (0,0) si rien n'intersecte.

        fix/saint-leu-1 — lit le CACHE SUBDIVISÉ `spatial_layers_sub` (pièces ≤256 sommets + GiST)
        quand il existe : c'est la MÊME aire que la géométrie entière (la subdivision partitionne, Σ
        pièces = polygone d'origine ; écart mesuré ~10⁻¹¹ relatif), mais ST_Intersection est ~180×
        moins cher sur les polygones PPR/aléa massifs (jusqu'à ~221 906 sommets). Ce `ST_Union(
        ST_Intersection(...))` PAR PARCELLE sur la géométrie BRUTE était le coût DOMINANT de la
        cascade en tissu dense (Saint-Leu : ~87 % des parcelles multi-rouges × ~1,1 s/appel → worker
        bloqué ~1,3 parc/s). Repli sur `spatial_layers` si le cache est absent (résultat identique)."""
        if self._spatial_sub_present():
            table, geom, bbox = "spatial_layers_sub z", "z.g", "p.geom_2975 && z.g AND "
        else:
            table, geom, bbox = "spatial_layers z", "z.geom_2975", ""
        row = self.session.execute(
            text(
                f"""
                SELECT ST_Area(ST_Union(ST_Intersection({geom}, p.geom_2975))),
                       ST_Area(p.geom_2975)
                FROM parcels p
                JOIN {table} ON z.kind = :kind AND {filtre_sql}
                  AND {bbox}ST_Intersects(p.geom_2975, {geom})
                WHERE p.id = :pid
                GROUP BY p.geom_2975
                """
            ),
            {"kind": kind, "pid": parcel_id, **params},
        ).first()
        if not row or not row[1]:
            return (0.0, 0.0)
        area = float(row[0] or 0.0)
        return (area / float(row[1]), area)

    def union_coverage(self, parcel_id: int, kind: str, subtypes) -> tuple[float, float]:
        """CHASSE-INVARIANTS-FIX-1 Lot 2 (E-03/E-11) — couverture UNIONNÉE (fraction, m² 2975) de la
        parcelle par les entités `kind` dont le subtype ∈ `subtypes` : ST_Union AVANT le ratio, donc
        des polygones de même nature qui se chevauchent/jointoient comptent une SEULE fois. MÊME
        formule que la fiche (api/servitudes.py `ST_Area(ST_Union(ST_Intersection(...)))`) — fiche et
        cascade s'accordent enfin sur le PPR rouge. (0,0) si rien n'intersecte."""
        return self._union_coverage(parcel_id, kind, "upper(z.subtype) = ANY(:subtypes)",
                                    {"subtypes": [str(s).upper() for s in subtypes]})

    def union_coverage_interdit(self, parcel_id: int, kind: str) -> tuple[float, float]:
        """SCORING-COPRO-1 (PPR-UNIQUE-1) — couverture UNIONNÉE (fraction, m² 2975) de la parcelle
        par les zones PPR de couleur INTERDITE (rouge réglementaire ∪ code non classé), via le
        prédicat UNIQUE `labuse_ppr_couleur(subtype, attrs) <> 'bleu'` — la MÊME lecture que la fiche,
        l'Étude et le Gabarit (module `labuse.ppr`). Remplace le filtre par liste de subtypes
        (`ppr_red_subtypes`), qui ne reconnaissait pas le code hérité `i` de Saint-Philippe
        (NU-D-001). ST_Union AVANT le ratio (polygones superposés comptés une fois). (0,0) si rien."""
        from ..ppr import interdit_sql
        return self._union_coverage(parcel_id, kind, interdit_sql('z'), {})

    def min_distance_m(self, parcel_id: int, kind: str) -> float | None:
        """Distance min (m, 2975) de la parcelle à une entité de ce `kind`, ou None si au-delà
        du rayon de garde (cf. prime). Pour les couches linéaires (ravine) où la PROXIMITÉ
        compte, pas l'intersection."""
        if parcel_id in self._primed_ids:
            return self._near.get((parcel_id, kind))
        row = self.session.execute(
            text(
                """SELECT MIN(ST_Distance(p.geom_2975, sl.geom_2975))
                   FROM parcels p JOIN spatial_layers sl ON sl.kind = :k
                     AND ST_DWithin(p.geom_2975, sl.geom_2975, :cap)
                   WHERE p.id = :pid"""
            ), {"pid": parcel_id, "k": kind, "cap": 200.0}
        ).scalar()
        return float(row) if row is not None else None

    def kind_present(self, kind: str) -> bool:
        """Une couche `spatial_layers` de ce `kind` est-elle ingérée ? (→ UNKNOWN sinon).

        Distingue « donnée absente » (UNKNOWN, impacte la complétude) de « donnée
        présente mais parcelle non contrainte » (PASS). Mis en cache par kind.
        """
        if kind not in self._kind_present:
            self._kind_present[kind] = bool(
                self.session.execute(
                    text("SELECT EXISTS(SELECT 1 FROM spatial_layers WHERE kind = :k)"), {"k": kind}
                ).scalar()
            )
        return self._kind_present[kind]

    def kind_present_commune(self, kind: str, commune: str | None) -> bool:
        """M70 décision 2 — une couche `spatial_layers` de ce `kind` est-elle ingérée POUR CETTE
        COMMUNE ? Une couche à couverture partielle (ENS : 21/24 communes) ne doit jamais produire
        un « hors périmètre » (faux négatif) là où la commune n'a AUCUNE donnée → UNKNOWN. Cache par
        (kind, commune). `spatial_layers.commune` = nom de commune (idem ParcelRef.commune)."""
        if commune is None:
            return self.kind_present(kind)
        key = (kind, commune)
        if key not in self._kind_present_commune:
            self._kind_present_commune[key] = bool(self.session.execute(
                text("SELECT EXISTS(SELECT 1 FROM spatial_layers WHERE kind = :k AND commune = :c)"),
                {"k": kind, "c": commune}).scalar())
        return self._kind_present_commune[key]

    def table_has_commune(self, table: str, commune: str | None) -> bool:
        """Y a-t-il des lignes ingérées pour la commune dans dvf_mutations/sitadel_permits."""
        if table not in {"dvf_mutations", "sitadel_permits"}:
            raise ValueError(table)
        sql = text(f"SELECT EXISTS(SELECT 1 FROM {table} WHERE CAST(:c AS text) IS NULL OR commune = :c)")
        return bool(self.session.execute(sql, {"c": commune}).scalar())

    def centroid_in(self, parcel_id: int, kind: str) -> bool:
        """Le centroïde de la parcelle tombe-t-il dans une entité de ce `kind` ?"""
        if parcel_id in self._primed_ids:
            return self._centroid.get((parcel_id, kind), False)
        sql = text(
            """
            SELECT EXISTS(
              SELECT 1 FROM parcels p
              JOIN spatial_layers sl ON sl.kind = :kind AND ST_Contains(sl.geom, p.centroid)
              WHERE p.id = :pid
            )
            """
        )
        return bool(self.session.execute(sql, {"kind": kind, "pid": parcel_id}).scalar())

    def dvf_stats(self, parcel_id: int, radius_m: float, years: int) -> dict[str, Any]:
        """Stats DVF agrégées dans un rayon (m) autour du centroïde, sur N années.

        Médiane robuste ; jamais de mutation nominative exposée (R112 A-3 LPF).
        """
        if parcel_id in self._primed_ids and radius_m in self._dvf:
            return self._dvf[radius_m].get(parcel_id, {"count": 0, "median_value": None, "median_eur_m2": None})
        sql = text(
            """
            SELECT count(*) AS n,
                   percentile_cont(0.5) WITHIN GROUP (ORDER BY d.valeur_fonciere) AS median_value,
                   percentile_cont(0.5) WITHIN GROUP (
                     ORDER BY d.valeur_fonciere / NULLIF(d.surface_terrain, 0))
                     FILTER (WHERE d.surface_terrain > 0 AND d.valeur_fonciere > 0) AS median_eur_m2
            FROM parcels p
            JOIN dvf_mutations d
              ON ST_DWithin(ST_Transform(p.centroid, 2975), ST_Transform(d.geom, 2975), :r)
            WHERE p.id = :pid
              AND (d.date_mutation IS NULL OR d.date_mutation >= now() - (:yrs || ' years')::interval)
            """
        )
        r = self.session.execute(sql, {"pid": parcel_id, "r": radius_m, "yrs": years}).mappings().one()
        return {"count": int(r["n"] or 0),
                "median_value": float(r["median_value"]) if r["median_value"] else None,
                "median_eur_m2": float(r["median_eur_m2"]) if r["median_eur_m2"] else None}

    def dvf_sector_terrain(self, idu: str) -> dict[str, Any] | None:
        """M79 — prix médian de TERRAIN NU du SECTEUR cadastral (insee+000+section), depuis
        `dvf_secteur_medianes` (type_bien='terrain'). C'est le POINT DE CALCUL UNIQUE du €/m²
        marché : jamais un ratio bâti/foncier, jamais un rayon. None si le secteur n'a aucune
        vente de terrain. Le seuil de fiabilité (n≥3 plancher, n≥5 fiable) est décidé par la couche.
        """
        if not hasattr(self, "_dvf_sector"):
            self._dvf_sector: dict[str, Any] = {}
        secteur = idu[:10]
        if secteur in self._dvf_sector:
            return self._dvf_sector[secteur]
        # FIX-7 LOT 1 — lecture via la fonction UNIQUE `prix_section` (plus de SELECT direct). `seuil=0` :
        # la cascade reçoit la médiane BRUTE + l'effectif ; son propre plancher (phase2 : n<3 → échantillon
        # insuffisant, [3;5[ → fragile) décide de la diffusion. Le seuil de diffusion grand public (8) ne
        # s'applique PAS au scoring interne.
        from ..dvf_secteur import prix_section
        p = prix_section(self.session, secteur, "terrain", seuil=0)
        out = ({"median_eur_m2": float(p["prix_m2"]) if p["prix_m2"] is not None else None,
                "n_ventes": p["n"], "fenetre": p["fenetre"]}
               if p["n"] or p["prix_m2"] is not None else None)
        self._dvf_sector[secteur] = out
        return out

    def sitadel_near(self, parcel_id: int, radius_m: float, months: int,
                     types: list[str] | None = None) -> dict[str, Any]:
        """Permis SITADEL rattachés (IDU) ou à proximité (rayon = signal de zone, §7bis).
        `types` (LOT 8 data-gap) : restreindre aux types de DAU (ex. ['PC'] pour la densité)."""
        if parcel_id in self._primed_ids:
            return self._sitadel.get(parcel_id, {"matched_idu": 0, "nearby": 0})
        sql = text(
            """
            WITH p AS (SELECT id, idu, centroid FROM parcels WHERE id = :pid)
            SELECT
              count(*) FILTER (WHERE jsonb_exists(s.idu_codes, p.idu)) AS matched_idu,
              count(*) FILTER (
                WHERE s.geom IS NOT NULL
                  AND ST_DWithin(ST_Transform(p.centroid, 2975), ST_Transform(s.geom, 2975), :r)
              ) AS nearby
            FROM p
            LEFT JOIN sitadel_permits s
              ON (s.date IS NULL OR s.date >= now() - (:mo || ' months')::interval)
                 AND s.type = ANY(:types)
            GROUP BY p.id
            """
        )
        r = self.session.execute(sql, {"pid": parcel_id, "r": radius_m, "mo": months,
                                       "types": types or ["PC", "PA", "PD", "DP"]}).mappings().first()
        if not r:
            return {"matched_idu": 0, "nearby": 0}
        return {"matched_idu": int(r["matched_idu"] or 0), "nearby": int(r["nearby"] or 0)}

    def latest_source_result(self, parcel_id: int, source_name: str) -> dict[str, Any] | None:
        """Dernier résultat d'une source pour la parcelle (ex. propriétaire manuel/mock)."""
        if parcel_id in self._primed_ids and source_name == "Fichiers fonciers (Cerema)":
            return self._ff.get(parcel_id)
        sql = text(
            """
            SELECT psr.status, psr.raw_payload, psr.summary
            FROM parcel_source_results psr
            JOIN data_sources ds ON ds.id = psr.data_source_id
            WHERE psr.parcel_id = :pid AND ds.name = :sname
            ORDER BY psr.fetched_at DESC
            LIMIT 1
            """
        )
        r = self.session.execute(sql, {"pid": parcel_id, "sname": source_name}).mappings().first()
        return dict(r) if r else None

    # ───────────────────────── sources ─────────────────────────

    def source_id(self, name: str | None) -> int | None:
        if not name:
            return None
        if name not in self._source_ids:
            sid = self.session.execute(
                text("SELECT id FROM data_sources WHERE name = :n"), {"n": name}
            ).scalar()
            self._source_ids[name] = sid
        return self._source_ids[name]

    # ── helpers ÉTAGE 0 étendu (mandat cascade île, 08/07/2026) ──
    def owner_pm(self, parcel_id: int) -> dict | None:
        """Personne morale propriétaire (DGFiP) — None si personne physique / inconnue."""
        r = self.session.execute(text(
            """SELECT pm.groupe, pm.groupe_label, pm.denomination
               FROM parcelle_personne_morale pm JOIN parcels p ON p.idu = pm.idu
               WHERE p.id = :pid LIMIT 1"""), {"pid": parcel_id}).mappings().first()
        return dict(r) if r else None

    def oriented_envelope_dims(self, parcel_id: int) -> dict | None:
        """Largeur (petit côté) et allongement (grand/petit) de l'enveloppe ORIENTÉE (2975)."""
        r = self.session.execute(text(
            """WITH e AS (SELECT ST_OrientedEnvelope(geom_2975) AS g FROM parcels WHERE id = :pid)
               SELECT ST_Distance(ST_PointN(ST_ExteriorRing(g),1), ST_PointN(ST_ExteriorRing(g),2)) AS c1,
                      ST_Distance(ST_PointN(ST_ExteriorRing(g),2), ST_PointN(ST_ExteriorRing(g),3)) AS c2
               FROM e WHERE GeometryType(g) = 'POLYGON'"""), {"pid": parcel_id}).first()
        if not r or not r[0] or not r[1] or min(r[0], r[1]) <= 0:
            return None
        w = min(r[0], r[1])
        return {"largeur_m": float(w), "allongement": float(max(r[0], r[1]) / w)}

    def emprise_routiere_signals(self, parcel_id: int) -> dict | None:
        """Signaux « emprise routière » (M6 Phase 2a, A-01) : longueur des axes routiers
        BD TOPO carrossables DÉDOUBLONNÉS (md5 — les tronçons sont ingérés une fois par
        commune, cf. M6-01) clippée à la parcelle, emprise bâtie dédoublonnée, et signaux
        privés (PM privée propriétaire, mutation DVF connue).

        Court-circuit perf : ~77 % des parcelles ne touchent aucun axe carrossable —
        une sonde EXISTS légère évite la requête complète (md5/intersections) qui
        coûtait ~50 ms de planning+exécution par parcelle sur le run île."""
        probe = self.session.execute(text(
            """SELECT EXISTS(
                 SELECT 1 FROM spatial_layers sl
                 WHERE sl.kind = 'voirie'
                   AND sl.subtype IN ('Route à 1 chaussée','Route à 2 chaussées',
                                      'Type autoroutier','Rond-point','Bretelle',
                                      'Route empierrée')
                   AND sl.geom_2975 && (SELECT geom_2975 FROM parcels WHERE id = :pid))"""),
            {"pid": parcel_id}).scalar()
        if not probe:
            return {"surf": None, "road_len": 0.0, "bati_m2": 0.0,
                    "pm_privee": False, "mutation_dvf": False, "no_road": True}
        r = self.session.execute(text(
            """WITH p AS (SELECT idu, geom_2975 AS g,
                                 coalesce(surface_m2, ST_Area(geom_2975)) AS surf
                          FROM parcels WHERE id = :pid),
               v AS (SELECT DISTINCT ON (md5(ST_AsBinary(sl.geom))) sl.geom_2975
                     FROM spatial_layers sl, p
                     WHERE sl.kind = 'voirie'
                       AND sl.subtype IN ('Route à 1 chaussée','Route à 2 chaussées',
                                          'Type autoroutier','Rond-point','Bretelle',
                                          'Route empierrée')
                       AND sl.geom_2975 && p.g AND ST_Intersects(sl.geom_2975, p.g)
                     ORDER BY md5(ST_AsBinary(sl.geom))),
               b AS (SELECT DISTINCT ON (md5(ST_AsBinary(sl.geom))) sl.geom_2975
                     FROM spatial_layers sl, p
                     WHERE sl.kind = 'batiment'
                       AND sl.geom_2975 && p.g AND ST_Intersects(sl.geom_2975, p.g)
                     ORDER BY md5(ST_AsBinary(sl.geom)))
               SELECT (SELECT surf FROM p) AS surf,
                      coalesce((SELECT sum(ST_Length(ST_Intersection(v.geom_2975, p.g)))
                                FROM v, p), 0) AS road_len,
                      coalesce((SELECT sum(ST_Area(ST_Intersection(b.geom_2975, p.g)))
                                FROM b, p), 0) AS bati_m2,
                      EXISTS(SELECT 1 FROM parcelle_personne_morale pm, p
                             WHERE pm.idu = p.idu AND pm.groupe NOT IN (1,2,3,4,9)) AS pm_privee,
                      EXISTS(SELECT 1 FROM dvf_mutations_parcelle d, p
                             WHERE d.id_parcelle = p.idu) AS mutation_dvf"""),
            {"pid": parcel_id}).mappings().first()
        return dict(r) if r else None

    def residuel_sdp(self, parcel_id: int) -> float | None:
        v = self.session.execute(text(
            "SELECT sdp_residuelle_m2 FROM parcel_residuel WHERE parcel_id = :pid"),
            {"pid": parcel_id}).scalar()
        return float(v) if v is not None else None
