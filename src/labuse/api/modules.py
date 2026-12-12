"""MODULES OUTILS (Vague 1) — les « filtres savants ». Lecture q_v2 + tables de base.

Doctrine : un module = requête savante + surfaces existantes. Compteurs SQL-exacts,
bandeaux de limites honnêtes (« estimation », « à instruire »). Aucun score modifié.

SPEC M01 : la spec officielle est ABSENTE du repo (consigné) — critères C1-C5 définis ici :
  C1 surface 600–5 000 m² · C2 bâti 1–3 corps, emprise 5–40 % · C3 zone U dominante ·
  C4 lot libre : plus grand CERCLE inscrit (ST_MaximumInscribedCircle) dans la parcelle
     érodée du bâti (recul 3 m) → carré inscrit côté r√2 ; aire ≥ 200 m² et r ≥ 6 m
     (approximation CONSERVATRICE : sous-estime les lots allongés — documentée) ·
  C5 accès voirie ≤ 5 m.
Score division = 30·min(lot/500,1) + 25·(1−emprise) + 20·min(r/12,1) + 15·voirie + 10.
"""
from __future__ import annotations

import csv
import io
import logging
import json
import multiprocessing
from multiprocessing.connection import wait as attendre_processus
import re

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

# KELFONCIER-FIX-2 (Lot D) — l'état administratif d'un permis (autorisé / travaux commencés / achevés /
# annulé) est décodé par UNE seule fonction, celle de la fiche : ingestion/permits.py. L'outil Permis
# et le drawer s'y adossent (fin de la divergence avec le `_ETAT_LABELS` local, où 4 = « Chantier ouvert »).
from ..parcelle_existe import detail_inconnue as _detail_parcelle_inconnue  # CORRECTION-4
from ..ingestion.permits import est_annule, etat_libelle
from .. import permis_classe  # OUTIL-PERMIS-FIX-1 — LA définition unique de l'état d'un permis
from ..perf_cache import MemoLRU as _MemoLRU  # VITESSE-3 (NU-D-018) — mémo clé de fraîcheur

router = APIRouter(prefix="/modules", tags=["modules"])


def _check_idu(idu: str) -> str:
    """M-K (P2-31) : même garde de FORME d'IDU que le rail principal (alphanumérique ≤ 20,
    sinon 404 — jamais un 500 driver sur un octet nul). Le rail premium /modules ne l'avait
    pas. Délègue à app._check_idu (source unique, pas de copie qui diverge)."""
    from .app import _check_idu as _c
    return _c(idu)

from ..faisabilite.bilan import (  # défauts calculette dérivés de la source unique (mandat hypothèses bilan)
    CALCULETTE_COUT_DEFAUT_M2,
    CALCULETTE_MARGE_FRAIS_DEFAUT_PCT,
    CALCULETTE_VRD_DEFAUT_M2,
)
from .. import runs  # S3 : run servi relu à la requête (bascule à chaud)
from .. import surface as _surface  # CONTENANCE-1 (Lot B) — surface de terrain = contenance|dessin
from ..exports import miroir as _miroir  # F32 — note d'incohérence dépôt/autorisation (source unique)
from ..scoring import score_v_constants  # OUTILS-S2 Lot A : formes retenues du signal succession


def get_db():  # branché sur la session app au moment de l'inclusion (cf. app.py)
    from .app import get_db as _g
    yield from _g()


def _v2run(db: Session) -> str | None:
    """Run scoring v2 servi (M5.1 lot 3.1) — import différé (cycle app ↔ modules)."""
    from .app import _score_v2_run_id
    return _score_v2_run_id(db)


DDL = """
CREATE TABLE IF NOT EXISTS module_division (
  parcel_id integer PRIMARY KEY REFERENCES parcels(id) ON DELETE CASCADE,
  idu varchar(14) NOT NULL,
  surface_m2 double precision,
  bati_count integer,
  emprise_pct double precision,
  zone varchar(20),
  mic_radius_m double precision,
  lot_area_m2 double precision,
  lot_geom geometry(Polygon, 4326),
  acces_voirie boolean,
  score integer,
  computed_at timestamptz DEFAULT now()
);
"""


def ensure_tables(engine) -> None:
    with engine.begin() as c:
        from ..db import sql_statements  # FIX-GB-011 : plus de split(';') naif
        for stmt in sql_statements(DDL):
            if stmt.strip():
                c.execute(text(stmt))
    # FIX-C6 (GB-049) — `m10_permit_delais` était LUE par /modules/permis (LEFT JOIN) → créée vide au
    # boot pour qu'une base neuve ne renvoie pas 500. OUTIL-PERMIS-FIX-8 (LOT 3) : plus aucun calcul ni
    # écran ne la lit (axe délai retiré du classement, couche décommissionnée). On garde la seule
    # création idempotente (table dormante, cible du trigger résiduel) — aucune donnée, aucun lecteur.
    from ..ingestion.permit_delais_m10 import ensure_tables as _m10_ens
    _m10_ens(engine)


# ───────────────────────── M01 — DIVISION PARCELLAIRE ─────────────────────────

@router.post("/division/compute")
def division_compute(request: Request, commune: str = "Saint-Paul", db: Session = Depends(get_db)) -> dict:
    """Pré-calcule les candidats division (C1-C5) — idempotent PAR COMMUNE (extension île : les
    24 communes coexistent dans module_division, on ne repart propre que sur celle calculée).
    GATE ADMIN (M-K P2-43) : écrivain lourd (DELETE+INSERT PostGIS commune entière), aucun
    appelant front — c'est un recalcul d'ops, pas une action client."""
    from .auth import exiger_admin
    exiger_admin(request)
    db.execute(text("DELETE FROM module_division m USING parcels p"
                    " WHERE p.id = m.parcel_id AND p.commune = :c"), {"c": commune})
    db.execute(text("""
        INSERT INTO module_division (parcel_id, idu, surface_m2, bati_count, emprise_pct, zone,
                                     mic_radius_m, lot_area_m2, lot_geom, acces_voirie, score)
        SELECT * FROM (
          WITH cand AS (
            SELECT p.id, p.idu, p.surface_m2, p.geom_2975,
                   b.n AS bati_count, b.emprise, b.bati_geom,
                   z.zone
            FROM parcels p
            JOIN LATERAL (
              -- CHASSE-FIX-1 (C05) — DÉDUP géométrique (DISTINCT geom) : la même construction
              -- ingérée sous 2 communes voisines (bbox) comptait double (compte ET emprise) en
              -- bande frontalière — même garde que bati.stats_batch (ORACLE-FIX-1 D).
              SELECT count(*) AS n,
                     COALESCE(sum(ST_Area(ST_Intersection(g, p.geom_2975))), 0)
                       / NULLIF(ST_Area(p.geom_2975), 0) AS emprise,
                     ST_Union(g) AS bati_geom
              FROM (SELECT DISTINCT sl.geom_2975 AS g FROM spatial_layers sl
                    WHERE sl.kind = 'batiment' AND ST_Intersects(sl.geom_2975, p.geom_2975)) d
            ) b ON true
            JOIN LATERAL (
              SELECT sl.subtype AS zone FROM spatial_layers sl
              WHERE sl.kind = 'plu_gpu_zone' AND ST_Intersects(sl.geom_2975, p.geom_2975)
              ORDER BY ST_Area(ST_Intersection(sl.geom_2975, p.geom_2975)) DESC LIMIT 1
            ) z ON true
            WHERE p.commune = :c
              AND p.surface_m2 BETWEEN 600 AND 5000                       -- C1
              AND b.n BETWEEN 1 AND 3 AND b.emprise BETWEEN 0.05 AND 0.40 -- C2
              AND upper(z.zone) LIKE 'U%'                                 -- C3
          ),
          libre AS (
            SELECT c.*,
                   ST_Difference(c.geom_2975, ST_Buffer(c.bati_geom, 3)) AS free_geom
            FROM cand c
          ),
          mic AS (
            SELECT l.*, (ST_MaximumInscribedCircle(l.free_geom)).center AS ctr,
                        (ST_MaximumInscribedCircle(l.free_geom)).radius AS r
            FROM libre l WHERE NOT ST_IsEmpty(l.free_geom)
          )
          SELECT m.id, m.idu, m.surface_m2, m.bati_count,
                 round(m.emprise::numeric * 100, 1)::float,
                 m.zone,
                 round(m.r::numeric, 1)::float,
                 round((2 * m.r * m.r)::numeric)::float AS lot_area,
                 -- lot candidat : carré inscrit dans le cercle (côté r√2), en 4326
                 ST_Transform(ST_Envelope(ST_Buffer(m.ctr, m.r / sqrt(2))), 4326),
                 EXISTS (SELECT 1 FROM spatial_layers v WHERE v.kind = 'voirie'
                         AND ST_DWithin(m.geom_2975, v.geom_2975, 5)) AS voirie,
                 LEAST(100, round(
                   30 * LEAST((2 * m.r * m.r) / 500, 1)
                   + 25 * (1 - m.emprise)
                   + 20 * LEAST(m.r / 12, 1)
                   + 15 * (EXISTS (SELECT 1 FROM spatial_layers v WHERE v.kind = 'voirie'
                                   AND ST_DWithin(m.geom_2975, v.geom_2975, 5)))::int
                   + 10))::int
          FROM mic m
          WHERE m.r >= 6 AND 2 * m.r * m.r >= 200                          -- C4
            AND EXISTS (SELECT 1 FROM spatial_layers v WHERE v.kind = 'voirie'
                        AND ST_DWithin(m.geom_2975, v.geom_2975, 5))       -- C5
        ) q
        ON CONFLICT (parcel_id) DO NOTHING
    """), {"c": commune})
    n = db.execute(text("SELECT count(*) FROM module_division")).scalar()
    return {"ok": True, "candidats": int(n or 0)}


@router.get("/division")
def division_list(min_score: int = 0, limit: int = Query(300, ge=1, le=2000),   # FIX-C5
                  commune: str | None = None, db: Session = Depends(get_db)) -> dict:
    # M6 2a (ticket M6-INC-03) : l'étage 0 du run SERVI prime PARTOUT — une parcelle en
    # exclusion dure (PPR rouge, foncier public, zonage…) ne peut pas être servie comme
    # candidate à la division, quel que soit son score géométrique. Les exclues sont
    # retirées du gisement et comptées (`etage0_exclus`) pour la transparence.
    etage0 = ("EXISTS(SELECT 1 FROM dryrun_parcel_evaluations d WHERE d.parcel_id = m.parcel_id"
              " AND d.run_label = :run AND d.status IN ('exclue', 'faux_positif_probable'))")
    rows = db.execute(text(f"""
        SELECT m.idu, m.surface_m2, m.bati_count, m.emprise_pct, m.zone, m.mic_radius_m,
               m.lot_area_m2, m.acces_voirie, m.score, ST_AsGeoJSON(m.lot_geom) AS lot,
               ST_AsGeoJSON(ST_Transform(p.geom_2975, 4326)) AS g
        FROM module_division m JOIN parcels p ON p.id = m.parcel_id
        WHERE m.score >= :s AND (CAST(:c AS text) IS NULL OR p.commune = :c)
          AND NOT {etage0}
        ORDER BY m.score DESC LIMIT :lim"""),
        {"s": min_score, "lim": limit, "c": commune, "run": runs.cascade()}).mappings().all()
    counts = db.execute(text(
        f"SELECT count(*) FILTER (WHERE NOT {etage0}) AS total,"
        f"       count(*) FILTER (WHERE {etage0}) AS exclus"
        " FROM module_division m JOIN parcels p ON p.id = m.parcel_id"
        " WHERE m.score >= :s AND (CAST(:c AS text) IS NULL OR p.commune = :c)"),
        {"s": min_score, "c": commune, "run": runs.cascade()}).mappings().one()
    return {"total": int(counts["total"] or 0), "etage0_exclus": int(counts["exclus"] or 0),
            "items": [{
        "idu": r["idu"], "surface_m2": round(r["surface_m2"] or 0), "bati_count": r["bati_count"],
        "emprise_pct": r["emprise_pct"], "zone": r["zone"], "mic_radius_m": r["mic_radius_m"],
        "lot_area_m2": r["lot_area_m2"], "acces_voirie": r["acces_voirie"], "score": r["score"],
        "lot": json.loads(r["lot"]) if r["lot"] else None, "geom": json.loads(r["g"]),
    } for r in rows]}


# ───────────────────────── M02 — SCAN PATRIMOINE INVERSÉ ─────────────────────────

@router.get("/patrimoine/search")
def patrimoine_search(q: str, db: Session = Depends(get_db)) -> dict:
    # M103 P2 (défaut M100 n°3) : la colonne MAJIC est 100 % désaccentuée (82 701 lignes) et
    # ILIKE ne plie pas les accents — « Société » rendait 0 en silence. LE MÊME pliage
    # (constants.sql_plie) s'applique au paramètre ET à la colonne (motif NDé M99-B, déjà en
    # place à l'autocomplétion d'adresses).
    from ..constants import params_pliage, sql_plie
    from ..patrimoine_alias import expand_sigle
    if len(q.strip()) < 2:
        return {"resultats": [], "total": 0, "affiches": 0, "masques": 0, "plafond": 12}
    # GB-006 : si la saisie EST un sigle foncier connu (« SHLMR »…), on cherche AUSSI son expansion en
    # raison sociale (les fichiers fonciers ne stockent que le nom légal complet). Table extensible.
    alias = expand_sigle(q)
    params = {"q": q, "qs": f"{q}%", **params_pliage()}
    alias_clause = ""
    if alias:
        params["a"] = alias
        alias_clause = " OR " + sql_plie("pm.denomination") + " LIKE " + sql_plie("'%' || :a || '%'")
    # SCAN-FIX-1 (pt 8) — le compteur `n` annoncé par la recherche = le MÊME que le scan : désormais
    # les parcelles RECENSÉES (toutes les parcelles du SIREN aux fichiers DGFiP, via `parcelle_pm_droit`
    # si présent), plus les seules RATTACHÉES. Avant, la recherche comptait les rattachées (1 833) alors
    # que le scan affiche les recensées (1 946) → deux chiffres pour la même société. REPLI : table de principal.
    PLAFOND = 12
    use_droit = bool(db.execute(
        text("SELECT to_regclass('parcelle_pm_droit') IS NOT NULL")).scalar())
    if use_droit:
        src = ("(SELECT DISTINCT siren, idu, denomination FROM parcelle_pm_droit "
               "WHERE millesime = (SELECT max(millesime) FROM parcelle_pm_droit)) pm")
    else:
        src = "parcelle_personne_morale pm"
    base = f"""
        SELECT pm.siren, max(pm.denomination) AS nom, count(DISTINCT pm.idu) AS n
        FROM {src}
        WHERE pm.siren IS NOT NULL
          AND ({sql_plie('pm.denomination')} LIKE {sql_plie("'%' || :q || '%'")}
               OR pm.siren LIKE :qs{alias_clause})
        GROUP BY pm.siren"""
    # total RÉEL des sociétés qui correspondent (pour annoncer les résultats masqués au-delà du plafond)
    total = int(db.execute(text(f"SELECT count(*) FROM ({base}) t"), params).scalar() or 0)
    rows = db.execute(text(base + f" ORDER BY n DESC, pm.siren LIMIT {PLAFOND}"), params).mappings().all()
    resultats = [dict(r) for r in rows]
    # SCAN-FIX-1 (pt 8) — un identifiant « U… » est un IDENTIFIANT FISCAL (MAJIC), PAS un SIREN : on le
    # qualifie à plat pour que le front ne mette ni lien pappers ni traitement « entreprise ».
    for r in resultats:
        r["siren_reel"] = bool(re.fullmatch(r"\d{9}", str(r.get("siren") or "")))
    return {"resultats": resultats, "total": total, "affiches": len(resultats),
            "masques": max(0, total - len(resultats)), "plafond": PLAFOND}


_TIERS_ACTIONNABLES = ("brulante", "chaude", "reserve_fonciere", "a_creuser",
                       "priorite", "a_suivre", "sans_signal")  # PALIERS-1 : deux vocabulaires


# FRONT-CHIFFRES-2 (F27) — silence de dépôt de comptes BODACC AU-DELÀ de ce seuil (ans) = signal
# « société en sommeil probable ». Le seuil vivait au front (Successions `depuis_ans >= 3`) ; ici, le
# back sert le flag `muet` à plat pour que le front ne décide plus.
SEUIL_DEPOT_MUET_ANS = 3


def _depots_par_siren(db: Session, sirens: list[str]) -> dict[str, dict]:
    """DONNEES-1 lot 2.3 — dernier dépôt de comptes annuels (table `bodacc_depots`) pour une liste de
    SIREN, en UNE requête. Pour chaque siren : `annee` = exercice le plus récent (max date_cloture
    plausible, ≤ aujourd'hui, garde-fou contre les dates aberrantes de la source), `depuis_ans` =
    années écoulées depuis la dernière PARUTION (le dépôt le plus récemment publié). FACTUEL, jamais
    un scoring. Siren absent du résultat = aucun dépôt de comptes publié."""
    sirens = [s for s in {s for s in sirens if s} ]
    if not sirens:
        return {}
    # La table peut manquer sur une base neuve / de test (ingestion non jouée) — jamais un 500.
    if not db.execute(text("SELECT to_regclass('bodacc_depots')")).scalar():
        return {}
    rows = db.execute(text(
        "SELECT siren, "
        "  max(date_cloture) FILTER (WHERE date_cloture <= now()::date) AS derniere_cloture, "
        "  max(date_parution) AS derniere_parution "
        "FROM bodacc_depots WHERE siren = ANY(:s) GROUP BY siren"),
        {"s": sirens}).mappings().all()
    out: dict[str, dict] = {}
    from datetime import date as _date
    today = db.execute(text("SELECT now()::date")).scalar()
    annee_courante = (today or _date(2026, 1, 1)).year
    for r in rows:
        cloture, parution = r["derniere_cloture"], r["derniere_parution"]
        annee = cloture.year if cloture else (parution.year if parution else None)
        depuis = (annee_courante - parution.year) if parution else None
        # SCAN-FIX-1 (bloquant 5) — on sert le FAIT DATÉ (dernier dépôt publié le…), plus l'interprétation
        # « sommeil probable » (qui reposait sur un silence = une absence relative dans la base locale).
        out[r["siren"]] = {"annee": annee, "depuis_ans": depuis,
                           "parution": parution.isoformat() if parution else None,
                           "annee_parution": parution.year if parution else None,
                           "muet": depuis is not None and depuis >= SEUIL_DEPOT_MUET_ANS}
    return out


def _dernier_depot_comptes(db: Session, siren: str) -> dict | None:
    """Le dépôt de comptes le plus récent d'UN siren (passe-plat de bodacc_depots). None si aucun."""
    return _depots_par_siren(db, [siren]).get(siren)


@router.get("/parcelle/{idu}/titulaires")
def parcelle_titulaires(idu: str, db: Session = Depends(get_db)) -> dict:
    """SCAN-FIX-1 (fiche parcelle, ÉCRAN SEULEMENT) — les AUTRES titulaires d'une parcelle (hors
    titulaire principal servi dans la fiche), avec leur droit DGFiP. Lu de la table complète
    `parcelle_pm_droit` (tous titulaires, tous droits). Sert une ligne discrète « + N autres
    titulaires » et son détail (bulle « i ») dans le tiroir Identité. N'alimente AUCUN export
    (PDF/Excel) : endpoint dédié à l'écran. Repli : table absente → vide (jamais un 500)."""
    if not db.execute(text("SELECT to_regclass('parcelle_pm_droit') IS NOT NULL")).scalar():
        return {"n_autres": 0, "titulaires": []}
    rows = db.execute(text(
        "SELECT siren, denomination, droit_code, droit_label FROM parcelle_pm_droit "
        "WHERE idu = :idu AND millesime = (SELECT max(millesime) FROM parcelle_pm_droit) "
        "AND ordre_titulaire > 1 ORDER BY ordre_titulaire"), {"idu": idu}).mappings().all()
    titulaires = [{"siren": r["siren"], "denomination": r["denomination"],
                   "droit_code": r["droit_code"], "droit_label": r["droit_label"],
                   "siren_reel": bool(re.fullmatch(r"\d{9}", str(r["siren"] or "")))} for r in rows]
    return {"n_autres": len(titulaires), "titulaires": titulaires}


def _note_millesimes_classement(db: Session) -> dict | None:
    from ..proprietaire_servi import note_millesimes_classement
    return note_millesimes_classement(db)


def _societe_resume(db: Session, siren: str | None) -> dict | None:
    from .. import societe_etat
    return societe_etat.resume(societe_etat.etat_societe(db, siren)) if siren else None


@router.get("/patrimoine")
def patrimoine(siren: str, fmt: str = "json",
               limit: int = Query(200, ge=1, le=2000), offset: int = Query(0, ge=0),
               blocs_limit: int = Query(12, ge=1, le=500),   # OUTILS-P1-1 LOT3 (pt 10) — « voir plus » des blocs
               request: Request = None, db: Session = Depends(get_db)):
    """Inventaire du foncier d'une PERSONNE MORALE (SIREN) : ses parcelles, le TIER v2 servi de
    chacune (étage 0 du run prime), le résiduel, les signaux d'approche (BODACC procédure + INPI
    dirigeants), la valorisation indicative du foncier nu, et — si des parcelles sont contiguës —
    l'assiette à étudier en assemblage. PM UNIQUEMENT (RGPD : jamais un particulier). Tri par rang P.
    M137 : plus de vestige de matrice (q_score/a_score/completeness_score MORTS retirés du fil).

    GB-018 — les agrégats couvrent TOUT le portefeuille ; la liste `items` est PAGINÉE (limit/offset,
    géométrie de la page seulement) et EXPORTABLE (`fmt=csv`, raison sociale entière, notice GB-016 si
    plafond). Un gros propriétaire (4000+ parcelles) ne fait plus 2,9 Mo/10 s d'un bloc. GB-017 :
    `fmt` est désormais un vrai paramètre (json|csv), plus un param fantôme ignoré."""
    from .app import _score_v2_run_id
    from ..assemblage import ADJ_BUFFER_M
    # ROBUSTESSE — cette fonction est aussi appelée EN DIRECT (copilote `parcelles_par_entreprise`,
    # tests) où les défauts `Query()` ne sont pas résolus : on retombe sur les valeurs par défaut.
    limit = limit if isinstance(limit, int) else 200
    offset = offset if isinstance(offset, int) else 0
    blocs_limit = blocs_limit if isinstance(blocs_limit, int) else 12   # OUTILS-P1-1 LOT3 (pt 10) — appel direct
    # OUTILS-P1-1 LOT3c (pt 1) — ÉTAT BÂTI lu comme la FICHE (BD TOPO/CoSIA) : `p_model_bati` ne stocke QUE
    # les parcelles bâties (emprise > 0) ; une parcelle ÉVALUÉE sans bâti n'a PAS de ligne → le « 0 »
    # n'existe jamais. On lève l'ambiguïté avec `p_model_frame` (l'ensemble évalué) : bâti = ligne
    # p_model_bati · NU = dans la frame SANS bâti · non renseigné = hors frame. La frame peut manquer sur
    # une base partielle (test) → `dans_frame` NULL, et l'absence de bâti retombe en « non renseigné ».
    has_frame = bool(db.execute(text("SELECT to_regclass('p_model_frame') IS NOT NULL")).scalar())
    frame_join = "LEFT JOIN p_model_frame pf ON pf.idu = p.idu" if has_frame else ""
    frame_expr = "(pf.idu IS NOT NULL)" if has_frame else "NULL::boolean"
    # SCAN-FIX-1 (bloquant 1, pt 7) — « qui possède » lit désormais la table COMPLÈTE des droits
    # `parcelle_pm_droit` (tous titulaires, tous droits DGFiP), et non plus le seul titulaire principal
    # servi dans `parcelle_personne_morale` (qui écrasait la distinction propriété/gestion/autres). Chaque
    # parcelle du SIREN est servie UNE fois avec SON droit de plus haut rang pour ce SIREN (DISTINCT ON
    # idu, ordre_titulaire) → la propriété (P/U/N), la gestion (G/Q/Z/S) et les autres droits (B/E/F…)
    # sont séparables dans les comptes ET la liste. REPLI (prod non migrée) : la table de principal.
    use_droit = bool(db.execute(
        text("SELECT to_regclass('parcelle_pm_droit') IS NOT NULL")).scalar())
    if use_droit:
        src_cte = """src AS (
            SELECT DISTINCT ON (idu) idu, droit_code, droit_label, groupe, denomination
            FROM parcelle_pm_droit
            WHERE siren = :s AND millesime = (SELECT max(millesime) FROM parcelle_pm_droit)
            ORDER BY idu, ordre_titulaire)"""
    else:
        src_cte = """src AS (
            SELECT idu, NULL::varchar AS droit_code, NULL::varchar AS droit_label,
                   groupe, denomination
            FROM parcelle_personne_morale WHERE siren = :s)"""
    rows = db.execute(text(f"""
        WITH {src_cte}
        SELECT p.id, p.idu, p.commune, p.surface_m2, p.contenance_m2, z.zone_fam,
               s2.tier AS tier_v2, s2.rang AS rang_v2,
               {frame_expr} AS dans_frame,
               src.droit_code, src.droit_label,
               (d.status IN ('exclue', 'faux_positif_probable')) AS etage0
        FROM src
        JOIN parcels p ON p.idu = src.idu
        LEFT JOIN dryrun_parcel_evaluations d ON d.parcel_id = p.id AND d.run_label = :run
        LEFT JOIN parcel_p_score_v2 s2 ON s2.parcelle_id = p.idu AND s2.run_id = :v2run
        LEFT JOIN parcel_zone_plu z ON z.idu = p.idu
        {frame_join}
        ORDER BY s2.rang ASC NULLS LAST"""),
        {"s": siren, "run": runs.cascade(), "v2run": _score_v2_run_id(db)}).mappings().all()
    # CORRECTION-3 LOT 1 — plancher et état bâti par les producteurs UNIQUES de la fiche :
    # `potentiel_batir_batch` (porte comprise) et `bati.stats_batch` + `bati.classify` (BD TOPO, union).
    # Avant : résiduel brut `parcel_residuel` et `p_model_bati` (emprise de SCORING max(BD TOPO, CoSIA),
    # « bâti » dès 0,1 m²) — 97416000HS0612 « Terrain bâti » quand la fiche dit « Aucun bâti significatif ».
    from .. import bati as _bati
    from ..blocs import sdp_servie
    from ..faisabilite.potentiel_batir import potentiel_batir_batch
    _pots = potentiel_batir_batch(db, [r["idu"] for r in rows]) if rows else {}
    _bati_ok = _bati.layer_available(db)
    _st = _bati.stats_batch(db, [r["id"] for r in rows]) if (rows and _bati_ok) else {}
    rows = [dict(r) for r in rows]
    for r in rows:
        r["sdp_residuelle_m2"] = sdp_servie(_pots.get(r["idu"]))
        if _bati_ok:
            st = _st.get(r["id"], {})
            cls = _bati.classify(st.get("bati_ratio", 0.0), st.get("bati_count", 0),
                                 st.get("bati_max_m2", 0.0), r["surface_m2"])
            r["etat_bati"] = {"code": cls["code"], "label": cls["label"]}
        else:
            r["etat_bati"] = None
    bodacc = db.execute(text(
        "SELECT type_procedure, date_annonce FROM v_foncier_sous_pression WHERE siren = :s LIMIT 1"),
        {"s": siren}).mappings().first()
    # DONNEES-1 lot 2.3 — SIGNAL « dépôts de comptes » (table bodacc_depots, 14 k, jusqu'ici
    # ingérée/surveillée mais montrée nulle part). Un dépôt récent = société vivante ; un silence
    # prolongé = société en sommeil (signal d'approche patrimoniale, comme inpi_sans_dirigeant).
    # FACTUEL, jamais un scoring : « dernier dépôt de comptes : AAAA » / « aucun depuis N ans ».
    depot = _dernier_depot_comptes(db, siren) if bool(rows) else None
    nom = db.execute(text(
        "SELECT max(denomination) FROM parcelle_personne_morale WHERE siren = :s"), {"s": siren}).scalar()
    # OUTILS-FIX-4 A1 — MILLÉSIME MAJIC servi (fichiers fonciers DGFiP) : lu EN BASE
    # (parcelle_personne_morale.millesime, situation servie ; uniforme '2025' sur toute la table). L'onglet
    # Possession ne disait jamais de quelle année datent les parcelles détenues — on le sert désormais, au
    # même vocabulaire de fraîcheur que le reste de l'app. On lit le millésime DU siren ; repli global si
    # (cas limite) ce siren n'en porte pas. Jamais inventé : None si la colonne est vide.
    millesime_majic = db.execute(text(
        "SELECT max(millesime) FROM parcelle_personne_morale WHERE siren = :s AND millesime IS NOT NULL"),
        {"s": siren}).scalar() or db.execute(text(
        "SELECT max(millesime) FROM parcelle_personne_morale WHERE millesime IS NOT NULL")).scalar()
    # #4 SIGNAL INPI (brique dormante de « Foncier fantôme ») : société ABSENTE du registre des
    # dirigeants = signal d'approche fort (succession / société en sommeil). Libellé FACTUEL.
    # OUTILS-FIX-3 B3 — l'interprétation (« succession / sommeil probable ») ne se tire QUE d'une
    # entreprise RÉSOLUE comme propriétaire réunionnais : ≥ 1 parcelle au fichier foncier ET raison
    # sociale connue. Sur une entreprise ABSENTE de parcelle_personne_morale (ex. le pétitionnaire d'un
    # permis qui ne détient rien à La Réunion — cas SIREN 392801130), l'absence de ligne pm_dirigeants
    # est un ANGLE MORT (INPI non résolu chez nous), pas une preuve d'absence de dirigeant : on ne
    # l'affiche donc pas. Sans cette garde, un simple « 0 parcelle » se doublait d'un encart d'approche
    # trompeur. (bool(siren) restait vrai même sur une entreprise inconnue → faux signal.)
    # CHIRURGICAL-FIX-1 (E106) — le signal « succession / sommeil » n'a de sens que pour une
    # ENTREPRISE (SIREN à 9 chiffres). Une ASL / un syndicat de copropriété porte un identifiant
    # non-entreprise (ex. « U23889204 », « W97400… ») : il n'a par nature AUCUN dirigeant INPI et
    # ne « tombe pas en sommeil ». Sans ce garde-fou, le scan d'une ASL affichait un faux signal.
    # SCAN-FIX-1 (bloquant 5) — le signal « aucun dirigeant au registre INPI → succession / sommeil »
    # est RETIRÉ : il reposait sur une ABSENCE dans la base locale (`pm_dirigeants` non peuplé pour ce
    # SIREN), pas sur un fait. Le contre-audit l'a mis en défaut (5/10 avaient un dirigeant public). On ne
    # sert plus d'interprétation ; les faits datés (dépôt de comptes, avis BODACC daté) les remplacent.
    inpi_sans_dirigeant = False
    # #2 l'agrégat dit l'ACTIONNABLE. « Écartées » de base = étage 0 cascade (exclues/faux positif).
    # CONNEXIONS-2 Lot 4 (KO-10) : si le COMPTE courant a explicitement ÉCARTÉ des parcelles dans un
    # de SES projets (projet_parcelles.statut='ecartee') ou archivé une piste (pipeline_entries), on
    # les retire AUSSI de l'actionnable — le libellé dit alors « hors écartées par vous ». Sans compte
    # ou sans décision, on ne retire rien et le libellé reste « N actionnables » (pas de faux ami).
    from .tenant import current_compte
    cid = current_compte(request) if request is not None else None
    ecartees_par_vous: set[str] = set()
    if cid is not None:
        idus_scan = [r["idu"] for r in rows]
        if idus_scan:
            ecartees_par_vous = {row[0] for row in db.execute(text(
                """SELECT DISTINCT par.idu
                   FROM projet_parcelles pp
                   JOIN parcels par ON par.id = pp.parcel_id
                   JOIN projets pj ON pj.id = pp.projet_id
                   WHERE pj.compte_id IS NOT DISTINCT FROM :cid
                     AND pp.statut = 'ecartee' AND par.idu = ANY(:idus)
                   UNION
                   SELECT DISTINCT par2.idu
                   FROM pipeline_entries pe
                   JOIN parcels par2 ON par2.id = pe.parcel_id
                   WHERE pe.compte_id IS NOT DISTINCT FROM :cid
                     AND pe.archived_at IS NOT NULL AND par2.idu = ANY(:idus)"""),
                {"cid": cid, "idus": idus_scan}).all()}
    n_actionnables = sum(1 for r in rows if r["tier_v2"] in _TIERS_ACTIONNABLES
                         and not r["etage0"] and r["idu"] not in ecartees_par_vous)
    sdp_residuelle = round(sum(r["sdp_residuelle_m2"] or 0 for r in rows))
    # RETOURS-15 B5 (P10) — chiffres FACTUELS de l'onglet Possession (clients notaires / agences /
    # apporteurs, pas promoteurs) : surface totale détenue, terrains nus vs bâtis (emprise bâtie DGFiP
    # p_model_bati), et parcelles en zone constructible U ou AU (zone_fam servi). Remplacent
    # « actionnables » et « valorisation » (langage promoteur) en TITRE — sans nouvelle donnée lourde.
    # OUT-SCAN-003 — « surface totale » = somme des CONTENANCES cadastrales (acte), pas des surfaces
    # de dessin géométrique : homogène avec la fiche / le prefill taxe / Comparer (CONTENANCE-1).
    surface_totale_m2 = round(sum((_surface.surface_terrain(r["surface_m2"], r["contenance_m2"]).valeur or 0)
                                  for r in rows))
    # OUTILS-P1-1 LOT3c (pt 1) — ÉTAT BÂTI lu comme la FICHE (`p_model_frame` = ensemble évalué,
    # `p_model_bati` = parcelles bâties, emprise > 0). Le « nu » est RÉEL : parcelle évaluée SANS bâti
    # cartographié (≈ 103 000 à l'échelle de l'île) — pas un « 0 » fabriqué. Les trois classes partitionnent
    # exactement len(rows) : bâti (ligne p_model_bati) · nu (dans la frame, sans bâti) · non renseigné (hors frame).
    # CORRECTION-3 — partition sur l'état de la FICHE : nu = « Aucun bâti significatif » (vacant),
    # bâti = tout autre état, non renseigné = couche bâtiments absente.
    n_terrains_batis = sum(1 for r in rows if r["etat_bati"] and r["etat_bati"]["code"] != "vacant")
    n_terrains_nus = sum(1 for r in rows if r["etat_bati"] and r["etat_bati"]["code"] == "vacant")
    n_bati_non_renseigne = sum(1 for r in rows if not r["etat_bati"])
    # OUTILS-P1-1 (pt 7) — TROIS comptes sur des ensembles DISTINCTS : RECENSÉES (toutes les parcelles du
    # SIREN aux fichiers fonciers DGFiP, y compris celles sans géométrie cadastrale), RATTACHÉES au cadastre
    # (jointes à `parcels` → une géométrie → `rows`). L'écart (ex. 1 871 vs 1 833) est ainsi ventilé, jamais
    # muet : des parcelles recensées peuvent manquer au cadastre ingéré (le JOIN les écartait en silence).
    if use_droit:
        n_recensees = int(db.execute(text(
            "SELECT count(DISTINCT idu) FROM parcelle_pm_droit WHERE siren = :s "
            "AND millesime = (SELECT max(millesime) FROM parcelle_pm_droit)"),
            {"s": siren}).scalar() or 0)
    else:
        n_recensees = int(db.execute(text(
            "SELECT count(*) FROM parcelle_personne_morale WHERE siren = :s"), {"s": siren}).scalar() or 0)
    n_rattachees = len(rows)
    # SCAN-FIX-1 (bloquant 1, pt 7) — VENTILATION PAR DROIT : propriété (P/U/N), gestion (G/Q/Z/S),
    # autres droits (bailleur à construction, emphytéote, foncier…). Comptes RECENSÉES (fichier DGFiP,
    # distinct idu par famille, y compris hors cadastre) ET RATTACHÉES au cadastre (lignes servies), avec
    # la surface réellement rattachée par famille. Un SIREN seulement gestionnaire n'est PLUS compté
    # « propriétaire » (contre-audit §1 : CBO gestionnaire/mandataire sur 14 parcelles).
    droits_familles = {"propriete": {"label": "Propriété"}, "gestion": {"label": "Gestion / mandat"},
                       "autres": {"label": "Autres droits"}}
    par_droit: dict | None = None
    if use_droit:
        from ..ingestion.pm_droits import famille_droit
        rec = {"propriete": 0, "gestion": 0, "autres": 0}
        for (dc,) in db.execute(text(
                "SELECT droit_code FROM (SELECT DISTINCT ON (idu) idu, ordre_titulaire, droit_code "
                "FROM parcelle_pm_droit WHERE siren = :s "
                "AND millesime = (SELECT max(millesime) FROM parcelle_pm_droit) "
                "ORDER BY idu, ordre_titulaire) t"), {"s": siren}).all():
            rec[famille_droit(dc)] += 1
        ratt = {"propriete": 0, "gestion": 0, "autres": 0}
        surf = {"propriete": 0.0, "gestion": 0.0, "autres": 0.0}
        for r in rows:
            fam = famille_droit(r["droit_code"])
            ratt[fam] += 1
            surf[fam] += (_surface.surface_terrain(r["surface_m2"], r["contenance_m2"]).valeur or 0)
        par_droit = {fam: {"label": droits_familles[fam]["label"], "recensees": rec[fam],
                           "rattachees": ratt[fam], "surface_rattachee_m2": round(surf[fam])}
                     for fam in ("propriete", "gestion", "autres")}
    n_constructible_u_au = sum(1 for r in rows if r["zone_fam"] in ("U", "AU"))
    # SCAN-FIX-1 (point 9) — la VALORISATION du foncier nu est RETIRÉE de la réponse servie (client ET
    # Copilote), pas corrigée : son assiette (bâties non filtrées) et son prix (médianes contaminées par
    # des actes mixtes) n'étaient pas sûrs, et le champ n'avait de toute façon aucun consommateur UI. On ne
    # calcule plus rien (ni `val_nu`, ni `ligne2_terrain_zone`) : surface de confusion/latence supprimée.
    # #5 ASSIETTE CONTIGUË : parcelles du portefeuille d'un seul tenant (contact cadastral ADJ_BUFFER_M)
    # → « Analyser en assiette ». Fréquent (79 % des portefeuilles multi-parcelles). Plus gros bloc ≥ 2.
    assiette_contigue: list[str] = []
    ids = [r["id"] for r in rows]
    if len(ids) >= 2:
        pairs = db.execute(text("""
            SELECT a.id AS a, b.id AS b FROM parcels a JOIN parcels b
              ON a.id < b.id AND ST_DWithin(a.geom_2975, b.geom_2975, :buf)
            WHERE a.id = ANY(:ids) AND b.id = ANY(:ids)"""), {"ids": ids, "buf": ADJ_BUFFER_M}).all()
        if pairs:
            adj: dict[int, set[int]] = {i: set() for i in ids}
            for a, b in pairs:
                adj[a].add(b)
                adj[b].add(a)
            vus: set[int] = set()
            best: list[int] = []
            for start in ids:
                if start in vus or not adj[start]:
                    continue
                comp, stack = {start}, [start]
                while stack:
                    for nb in adj[stack.pop()]:
                        if nb not in comp:
                            comp.add(nb)
                            stack.append(nb)
                vus |= comp
                if len(comp) > len(best):
                    best = list(comp)
            id2idu = {r["id"]: r["idu"] for r in rows}
            assiette_contigue = [id2idu[i] for i in best] if len(best) >= 2 else []
    # RETOURS-15 C9 (pont Blocs → Scan) — les BLOCS CONTIGUS du propriétaire, MÊME MOTEUR que l'outil
    # Blocs fonciers (table `parcel_blocs`, bâtie par `labuse blocs-build`). Un bloc = ≥ 2 parcelles
    # contiguës du même SIREN. On sert le compte + les groupes (repr, n, surface, communes, SDP).
    blocs_contigus: dict = {"n": 0, "items": []}
    if db.execute(text("SELECT to_regclass('parcel_blocs') IS NOT NULL")).scalar():
        brs = db.execute(text("""
            SELECT b.id AS bloc_id, b.n_parcelles, b.surface_totale_m2, b.communes, b.sdp_residuelle_m2,
                   (SELECT min(m.idu) FROM parcel_bloc_membres m WHERE m.bloc_id = b.id) AS idu_repr
            FROM parcel_blocs b WHERE b.siren = :s
            ORDER BY b.n_parcelles DESC, b.surface_totale_m2 DESC"""), {"s": siren}).mappings().all()
        # OUT-SCAN-006 — la liste est plafonnée (12 par défaut) mais `n` = total réel (460…) : on sert
        # `affiches` pour que l'écran dise « N affichés sur M ». OUTILS-P1-1 LOT3 (pt 10) — le plafond est
        # relevable (`blocs_limit`) pour le bouton « voir plus » sous la liste.
        _items = [
            {"bloc_id": r["bloc_id"], "n_parcelles": r["n_parcelles"], "surface_m2": r["surface_totale_m2"],
             "communes": r["communes"], "sdp_residuelle_m2": r["sdp_residuelle_m2"], "idu_repr": r["idu_repr"]}
            for r in brs[:blocs_limit]]
        blocs_contigus = {"n": len(brs), "affiches": len(_items), "items": _items}
    # EXPORTS-FIX-4 (Lot 6) — l'export CSV du portefeuille (`fmt=csv`) est RETIRÉ : aucun bouton client.
    if fmt == "csv":
        raise HTTPException(410, "Export CSV retiré : aucun bouton ne le propose dans LABUSE.")
    # JSON — liste PAGINÉE ; la géométrie n'est calculée QUE pour la page servie (pas les 4000+ lignes).
    page = rows[offset:offset + limit]
    geoms = {r[0]: r[1] for r in db.execute(text(
        "SELECT idu, ST_AsGeoJSON(ST_Transform(geom_2975, 4326)) FROM parcels WHERE idu = ANY(:i)"),
        {"i": [r["idu"] for r in page]}).all()} if page else {}
    # KELFONCIER-FIX-1 (Lot H) — « occupé par N établissements » : compte SIRENE rattaché par l'adresse
    # BAN (etablissement_parcelle), la MÊME source que la fiche §3 (jamais un second calcul). 0 si aucun.
    etab_count: dict[str, int] = {}
    if page and db.execute(text("SELECT to_regclass('etablissement_parcelle') IS NOT NULL")).scalar():
        etab_count = {r[0]: int(r[1]) for r in db.execute(text(
            "SELECT idu, count(*) FROM etablissement_parcelle WHERE idu = ANY(:i) GROUP BY idu"),
            {"i": [r["idu"] for r in page]}).all()}
    return {
        "siren": siren, "nom": nom, "n_parcelles": len(rows),
        "millesime_majic": millesime_majic,   # OUTILS-FIX-4 A1 — fraîcheur des fichiers fonciers servis
        # CORRECTION-1 — runbook : propriétaires du millésime servi, tier sur la photo précédente.
        "note_classement": _note_millesimes_classement(db),
        # RETOURS-15 B5 — chiffres factuels de l'onglet Possession (voir plus haut).
        "surface_totale_m2": surface_totale_m2,
        "n_terrains_nus": n_terrains_nus,
        "n_terrains_batis": n_terrains_batis,
        "n_bati_non_renseigne": n_bati_non_renseigne,   # OUTILS-P1-1 (pt 7) — distinct de « nu »
        "n_recensees": n_recensees,                     # OUTILS-P1-1 (pt 7) — fichiers fonciers DGFiP
        "n_rattachees": n_rattachees,                   # OUTILS-P1-1 (pt 7) — jointes au cadastre
        "surface_rattachee_m2": surface_totale_m2,      # SCAN-FIX-1 (pt 7) — surface RÉELLEMENT rattachée au cadastre
        "par_droit": par_droit,                         # SCAN-FIX-1 (bloquant 1) — propriété / gestion / autres droits
        # SCAN-FIX-1 (pt 7) — l'en-tête dit le PÉRIMÈTRE : ce SIREN SEUL, filiales NON comprises
        # (le patrimoine n'est pas consolidé — cf. frise Construction qui identifie les filiales).
        "perimetre": {"siren_seul": True, "filiales_incluses": False,
                      "libelle": "Ce SIREN seul — filiales non comprises"},
        "n_constructible_u_au": n_constructible_u_au,
        "n_actionnables": n_actionnables,
        # KO-10 — le libellé front dit « hors écartées par vous » SI ce compte a écarté des parcelles.
        "hors_ecartees_par_vous": bool(ecartees_par_vous),
        "n_ecartees_par_vous": len(ecartees_par_vous),
        "sdp_residuelle_m2": sdp_residuelle,
        "bodacc": dict(bodacc) if bodacc else None,
        "depot_comptes": depot,          # DONNEES-1 lot 2.3 — {annee, depuis_ans} ou None (aucun dépôt)
        "inpi_sans_dirigeant": inpi_sans_dirigeant,
        # CORRECTION-5 — état de la société (point unique `societe_etat`) en EN-TÊTE du Scan.
        "societe_etat": _societe_resume(db, siren),
        "assiette_contigue": assiette_contigue,
        "blocs_contigus": blocs_contigus,   # RETOURS-15 C9 — pont Blocs fonciers (compte + groupes)
        "total": len(rows), "affiches": len(page), "offset": offset, "limit": limit,
        "tronquee": offset + limit < len(rows),
        "items": [{"idu": r["idu"], "commune": r["commune"],
                   "tier_v2": r["tier_v2"], "rang_v2": r["rang_v2"], "etage0": bool(r["etage0"]),
                   "surface_m2": round(r["surface_m2"] or 0),  # DESSIN (compat)
                   **_surface.champs_terrain(r["surface_m2"], r["contenance_m2"]),  # CONTENANCE-1 (B)
                   "sdp": r["sdp_residuelle_m2"],
                   "etat_bati": r["etat_bati"],   # CORRECTION-3 — même état que la fiche (bati.classify)
                   # SCAN-FIX-1 (bloquant 1) — droit DGFiP de la parcelle pour ce SIREN (famille propriété/gestion/autres)
                   "droit_code": r["droit_code"], "droit_label": r["droit_label"],
                   "n_etablissements": etab_count.get(r["idu"], 0),   # KELFONCIER-FIX-1 (Lot H)
                   "geom": json.loads(geoms[r["idu"]]) if geoms.get(r["idu"]) else None} for r in page],
    }


# ───────────────────────── M03 — RADAR PERMIS ─────────────────────────

def _permis_etat_pred(etat: str | None, a: str, bati: bool = True) -> str:
    """OUTIL-PERMIS-FIX-1 (LOT 1) — fragment de FILTRE d'état, délégué à la définition UNIQUE
    (`permis_classe`). recent|dormant|acheve|autre dérivent TOUS du même CASE que le compteur →
    le filtre et le compteur portent sur les mêmes identifiants (avant : « autre » était soustrait
    au front et « dormant » vivait ailleurs avec une autre horloge). `a` = préfixe d'alias table.
    L'horloge unique est `:dmax` (fin du flux Sitadel) ; le dormant lit `parcel_bati_emprise`."""
    return permis_classe.etat_pred_sql(etat, a, ":dmax", bati)


def _filtre_position(geo: str, alias: str = "") -> str:
    if geo == "geo":
        return f" AND {alias}geom IS NOT NULL"
    if geo == "nongeo":
        return f" AND {alias}geom IS NULL"
    return ""


def _source_permis(src, courant, millesime=None):
    if courant == "true":
        return "Sitadel · publication SDES " + (millesime or "courante")
    if courant == "false":
        return "Sitadel · ancien import SDES, absent de la publication courante"
    if src and "Région" in src:
        return "Sitadel · fonds régional (ODS)"
    return src or "Sitadel · provenance non précisée"


@router.get("/permis-communes")
def permis_communes(db: Session = Depends(get_db)) -> list[str]:
    return list(db.execute(text("""
        SELECT DISTINCT commune FROM sitadel_permits
        WHERE commune IS NOT NULL AND commune <> '' ORDER BY commune
    """)).scalars())


@router.get("/permis")
def permis(commune: str | None = None, months: int = 24, nature: str | None = None,
           limit: int = Query(300, ge=1, le=2000), offset: int = Query(0, ge=0),  # GB-029 : ge=0 → 422, plus de 500
           count_only: bool = False,   # RETOURS-16 V4 — compteur seul (ni lignes ni carte)
           etat: str | None = None,    # OUTIL-PERMIS-FIX-1 — état de cycle : recent|dormant|acheve|autre
           etats: bool = False,        # OUTIL-PERMIS-FIX-1 (LOT 1) — partition COMPTÉE des 4 états en une passe
           db: Session = Depends(get_db), geo: str = "tous") -> dict:
    # fenêtre ancrée sur la FIN DES DONNÉES (le flux Sitadel s'arrête avant aujourd'hui) — honnêteté
    dmax = db.execute(text("SELECT max(date) FROM sitadel_permits")).scalar()
    # FIX-C6 (GB-049) — base NEUVE / sans permis : dmax NULL rendrait `date >= NULL - interval`
    # (operator does not exist: timestamp >= interval) = 500. On répond un état VIDE honnête.
    if dmax is None:
        if count_only:   # RETOURS-16 V4 — même forme compteur, base vide comprise
            return {"total": 0, "geocodes": 0, "donnees_jusqu_au": None, "coupure_recent": None}
        return {"commune": commune or "Toute l'île", "months": months, "nature": nature,
                "total": 0, "affiches": 0, "has_more": False, "donnees_jusqu_au": None,
                "coupure_recent": None,
                "geocodes": 0, "sans_localisation": 0, "pct_geocode": 0, "carte": [], "items": []}
    # FRONT-CHIFFRES-2 (F03) — coupure « récent » (dmax − 24 mois) calculée ICI, même ancre et même
    # fenêtre que le prédicat d'état servi, et servie à plat : le front ne reconstruit plus la fenêtre
    # de 24 mois (`minus24m`), il lit `coupure_recent` pour colorer récent vs reste en mode « Tous ».
    coupure_recent = db.execute(
        text("SELECT (:d - interval '24 months')::date::text"), {"d": dmax}).scalar()
    limit = max(1, min(limit, 2000))  # garde-fou payload ; « voir plus » pagine par offset
    # OUTIL-PERMIS-FIX-1 (LOT 1) — prédicat d'état de cycle (recent|dormant|acheve|autre), whitelist
    # fermée, dérivé de la définition UNIQUE `permis_classe`. `ep` sans alias (count + carte), `eps`
    # avec alias `s.` (liste). L'horloge unique est :dmax ; le dormant lit `parcel_bati_emprise`.
    if etat not in (None, *permis_classe.ETATS):
        etat = None
    # OUTIL-PERMIS-FIX-1 — garde : sans la couche d'emprise bâtie, le dormant est inactif (pas de 500).
    # RETOUCHES-1129 (C, n° 15) — « disponible » = couche présente ET non vide (vide = rien de prouvable).
    bati_ok = permis_classe.bati_mesure_disponible(db)
    ep, eps = _permis_etat_pred(etat, "", bati_ok), _permis_etat_pred(etat, "s.", bati_ok)
    # OUTIL-PERMIS-FIX-1 (LOT 5) — chaque permis porte SON état de cycle (liste + carte) : la couleur
    # d'un point est celle de SON état, identique quel que soit le filtre actif (avant, le front peignait
    # tout un segment d'une couleur, et « Tous » reclassait un achevé ancien en orange).
    ep += _filtre_position(geo)
    eps += _filtre_position(geo, "s.")
    etat_cycle_bare = permis_classe.etat_case_sql("", ":dmax", bati_ok)
    etat_cycle_s = permis_classe.etat_case_sql("s.", ":dmax", bati_ok)
    prun = runs.cascade()  # conservé pour les params liés des requêtes historiques (inoffensif)
    # RETOURS-16 V4 — chemin compteur : le chip « Tous » du segment doit dire le TOTAL EN BASE
    # (toute la profondeur), pas la somme de deux fenêtres. Un COUNT léger, jamais les 47k geoms.
    if count_only:
        # OUTIL-PERMIS-FIX-1 (LOT 1) — PARTITION : les quatre états COMPTÉS en une passe (GROUP BY du
        # MÊME CASE que le filtre), plus aucun état obtenu par soustraction. La somme = Tous = total
        # base (datés). On DIT aussi la ligne sans date (LOT 4). Sert les compteurs d'entrée de l'outil.
        if etats:
            rows = db.execute(text(
                f"""SELECT ({permis_classe.etat_case_sql('', ':dmax', bati_ok)}) AS e,
                          count(*) AS n, count(*) FILTER (WHERE geom IS NOT NULL) AS geo
                   FROM sitadel_permits
                   WHERE (CAST(:c AS text) IS NULL OR commune = :c)
                     AND (CAST(:nat AS text) IS NULL OR type = :nat)
                     AND date IS NOT NULL
                   GROUP BY 1"""),
                {"c": commune, "nat": nature, "dmax": dmax}).mappings().all()
            parts = {r["e"]: int(r["n"] or 0) for r in rows}
            sans_date = db.execute(text(
                "SELECT count(*) FROM sitadel_permits WHERE date IS NULL"
                " AND (CAST(:c AS text) IS NULL OR commune = :c)"
                " AND (CAST(:nat AS text) IS NULL OR type = :nat)"),
                {"c": commune, "nat": nature}).scalar()
            # OUTIL-PERMIS-FIX-2 (G2) — la fraîcheur de la couche de bâti (qui fonde « aucun bâtiment
            # détecté ») : date de mesure servie pour le « i » des dormants + signal si la BD TOPO a bougé.
            from ..faisabilite.viabilisation_build import bati_emprise_fraicheur
            etats_n: dict[str, int | None] = {k: parts.get(k, 0) for k in permis_classe.ETATS}
            # RETOUCHES-1129 (C, n° 15) — sans mesure du bâti, le dormant n'est PAS « 0 » : il est inconnu.
            if not bati_ok:
                etats_n["dormant"] = None
            return {"total": sum(parts.values()),
                    "geocodes": sum(int(r["geo"] or 0) for r in rows),
                    "donnees_jusqu_au": dmax.date().isoformat(), "coupure_recent": coupure_recent,
                    "etats": etats_n,
                    "dormant_indisponible": None if bati_ok else permis_classe.DORMANT_INDISPONIBLE,
                    "sans_date": int(sans_date or 0),
                    "bati_fraicheur": bati_emprise_fraicheur(db) if bati_ok else None}
        c = db.execute(text(
            f"""SELECT count(*) AS n, count(*) FILTER (WHERE geom IS NOT NULL) AS geo
               FROM sitadel_permits
               WHERE (CAST(:c AS text) IS NULL OR commune = :c)
                 AND (CAST(:nat AS text) IS NULL OR type = :nat)
                 AND {permis_classe.fenetre_permis_sql(':m', '', ':dmax')}{ep}"""),
            {"c": commune, "m": months, "nat": nature, "dmax": dmax, "run": prun}).mappings().first()
        return {"total": int(c["n"] or 0), "geocodes": int(c["geo"] or 0),
                "donnees_jusqu_au": dmax.date().isoformat(), "coupure_recent": coupure_recent}
    # OUTIL-PERMIS-FIX-6 (Point 1) — la LISTE ne sert PLUS le dépôt ni le délai : la couche m10 date le
    # dépôt au 1er janvier de l'année (AN_DEPOT), un dépôt FICTIF qui gonflait le délai (ex. « 13 m »,
    # « 8 m »). « On ne montre pas un délai faux » (Vic). Plus de jointure m10, plus de colonne depot/délai.
    # LISTE paginée (plafond levé côté client par « voir plus » — offset).
    rows = db.execute(text(f"""
        SELECT s.permit_id, s.type, s.date::date::text AS date, s.commune,
               s.raw->>'etat' AS etat, s.raw->>'daact' AS daact,
               s.raw->>'nb_lgt' AS nb_lgt, s.raw->>'surf_hab' AS surf_hab,
               s.raw->>'geoloc' AS geoloc,   -- RETOURS-14 S5.1 : la liste DIT la localisation approximative
               ({etat_cycle_s}) AS etat_cycle,   -- OUTIL-PERMIS-FIX-1 : état de cycle (couleur unique)
               CASE WHEN s.geom IS NOT NULL THEN ST_AsGeoJSON(s.geom) END AS g
        FROM sitadel_permits s
        WHERE (CAST(:c AS text) IS NULL OR s.commune = :c)
          AND (CAST(:nat AS text) IS NULL OR s.type = :nat)
          AND {permis_classe.fenetre_permis_sql(':m', 's.', ':dmax')}{eps}
        ORDER BY s.date DESC, s.permit_id ASC, s.type ASC LIMIT :lim OFFSET :off"""),
        {"c": commune, "m": months, "nat": nature, "dmax": dmax, "run": prun, "lim": limit, "off": offset}).mappings().all()
    # MERGE RETOURS×CIRCUIT-2 — les deux apports cohabitent :
    #  · CIRCUIT-2 lot 1.6 : le count « nu » (sans filtre d'état) passe par le moteur nommé
    #    `commune_compteurs` (id registre permis_12m_n) — source unique, ce robinet appelle, ne calcule plus ;
    #  · RETOURS-17 : quand un état de cycle est filtré (recent/acheve/autre), le compte doit respecter
    #    le prédicat `{ep}` que le moteur ne connaît pas → count inline (avec :run pour l'état « autre »).
    if etat or _filtre_position(geo):
        counts = db.execute(text(
            f"""SELECT count(*) AS n, count(*) FILTER (WHERE geom IS NOT NULL) AS geo
               FROM sitadel_permits
               WHERE (CAST(:c AS text) IS NULL OR commune = :c)
                 AND (CAST(:nat AS text) IS NULL OR type = :nat)
                 AND {permis_classe.fenetre_permis_sql(':m', '', ':dmax')}{ep}"""),
            {"c": commune, "m": months, "nat": nature, "dmax": dmax, "run": prun}).mappings().first()
    else:
        from ..registre.moteurs.commune import compte_permis_commune
        counts = compte_permis_commune(db, commune, months, nature, dmax)
    true_total = int(counts["n"] or 0)
    geocodes_total = int(counts["geo"] or 0)
    # CARTE = TOUS les géocodés (décision Vic), chargée une seule fois (page 0), payload léger (geom seul).
    # RETOURS-15 U2 — le plafond LIMIT 8000 (tri date DESC) SAUTE : en « Tous » (240 mois), il
    # réduisait les 47 071 géocodés aux 8 000 plus récents → un PC 2016 rattaché par la géométrie
    # (S5) n'apparaissait JAMAIS sur la carte île entière (« je ne les vois pas », Vic 05/09).
    # Mesuré : 41 ms d'exécution pour la fenêtre pleine ; garde large 60 000 = borne de payload,
    # pas un filtre (la fenêtre Sitadel entière tient dessous).
    carte = []
    if offset == 0:
        crows = db.execute(text(f"""
            SELECT permit_id, type, date::date::text AS date, ({etat_cycle_bare}) AS etat_cycle,
                   ST_AsGeoJSON(geom) AS g
            FROM sitadel_permits
            WHERE (CAST(:c AS text) IS NULL OR commune = :c)
              AND (CAST(:nat AS text) IS NULL OR type = :nat)
              AND {permis_classe.fenetre_permis_sql(':m', '', ':dmax')} AND geom IS NOT NULL{ep}
            ORDER BY date DESC, permit_id ASC, type ASC LIMIT 60000"""),
            {"c": commune, "m": months, "nat": nature, "dmax": dmax, "run": prun}).mappings().all()
        carte = [{"permit_id": r["permit_id"], "type": r["type"], "date": r["date"],
                  "etat_cycle": r["etat_cycle"], "geom": json.loads(r["g"])} for r in crows]
    return {
        "commune": commune or "Toute l'île", "months": months, "nature": nature,
        "total": true_total, "affiches": offset + len(rows), "has_more": offset + len(rows) < true_total,
        "donnees_jusqu_au": dmax.date().isoformat() if dmax else None,
        "coupure_recent": coupure_recent,
        "geocodes": geocodes_total, "sans_localisation": max(0, true_total - geocodes_total),
        "pct_geocode": round(100 * geocodes_total / true_total) if true_total else 0,
        "carte": carte,
        # KELFONCIER-FIX-2 (Lot D) — l'état administratif de chaque permis est servi par la MÊME
        # fonction que la fiche (`etat_libelle`/`est_annule`, ingestion/permits.py — source unique), pas
        # par le `_ETAT_LABELS` local qui DIVERGEAIT (il rendait l'état 4 « Chantier ouvert » alors que
        # 4 = ANNULÉ ; KELFONCIER-FIX-1 Lot C avait déjà corrigé la fiche). Le front en fait une pastille
        # 3 tons : autorisé / travaux commencés / achevés → vert, annulé → rouge. `etat` (code) reste servi.
        "items": [{**{k: r[k] for k in ("permit_id", "type", "date", "commune",
                                        "etat", "nb_lgt", "surf_hab", "geoloc", "etat_cycle")},
                   "etat_libelle": etat_libelle({"etat": r["etat"], "daact": r["daact"]}),
                   "annule": est_annule({"etat": r["etat"], "daact": r["daact"]}),
                   "geom": json.loads(r["g"]) if r["g"] else None} for r in rows],
    }


# Libellés lisibles (nature d'autorisation + état d'avancement, codes source non documentés)
# RETOURS-13 R30 — libellés OFFICIELS de DESTINATION_PRINCIPALE (dictionnaire Sitadel3, SDES —
# « dictionnaire_variables locaux_permis_construire.xls », vérifié le 05/09/2026) : la fiche
# permis dit désormais SA nature (un hôtel se lit « hôtels », plus un code muet).
_DESTINATION_LABELS = {"1": "habitation", "2": "hôtels", "3": "bureaux", "4": "commerce",
                       "6": "industrie", "7": "agriculture", "8": "entrepôt",
                       "9": "service public ou d'intérêt collectif"}
_NATURE_LABELS = {"PC": "Permis de construire", "DP": "Déclaration préalable",
                  "PA": "Permis d'aménager", "PD": "Permis de démolir"}
# KELFONCIER-FIX-2 (Lot D) — `_ETAT_LABELS` local RETIRÉ : il divergeait de la fiche (état 4 rendu
# « Chantier ouvert » au lieu d'ANNULÉ). L'état administratif passe par ingestion/permits.etat_libelle
# (source unique), servi par /permis et /permis/{id}.


@router.get("/permis/{permit_id}")
def permis_fiche(permit_id: str, db: Session = Depends(get_db), nature: str | None = None) -> dict:
    """Fiche permis cliquable (M10 lot 1.1) : référence, porteur (si PM), nature, lots,
    surfaces, dates clés (dépôt / autorisation / achèvement), statut.

    OUTIL-PERMIS-FIX-8 — LOT 1 : le dépôt n'est servi que s'il est AFFICHABLE, par LA fonction unique
    `permis_classe.depot_affichable_sql` (année de la date = AN_DEPOT), la MÊME que l'historique, la
    liste et le Dossier. LOT 2 : AUCUNE durée d'instruction (plus de calcul dépôt→autorisation, même
    ici) ; les deux dates restent servies quand elles sont valides, sans rien calculer entre elles."""
    actes = db.execute(text(f"""
        SELECT s.permit_id, s.type, s.commune, s.date::date::text AS date_autorisation,
               s.raw->>'etat' AS etat, s.raw->>'nb_lgt' AS nb_lgt, s.raw->>'surf_hab' AS surf_hab,
               s.raw->>'daact' AS daact, s.raw->>'destination' AS destination,
               s.raw->>'geoloc' AS geoloc,
               s.raw->>'petitioner_name' AS porteur, s.raw->>'petitioner_siren' AS porteur_siren,
               s.raw->>'src' AS src, s.raw->>'sdes_courant' AS courant,
               s.raw->>'sdes_millesime' AS millesime, s.raw->>'surf_loc' AS surf_loc,
               s.raw->'surfaces_destinations' AS surfaces_destinations,
               concat_ws(' ', s.raw->>'adr_num', s.raw->>'adr_voie', s.raw->>'adr_lieudit') AS adresse,
               s.idu_codes,
               ({permis_classe.depot_affichable_sql("s.")})::text AS date_depot,
               CASE WHEN s.geom IS NOT NULL THEN ST_AsGeoJSON(s.geom) END AS g
        FROM sitadel_permits s
        WHERE s.permit_id = :pid AND (CAST(:nature AS text) IS NULL OR s.type = :nature)
        ORDER BY s.type, s.id"""), {"pid": permit_id, "nature": nature}).mappings().all()
    if not actes:
        raise HTTPException(404, "Permis introuvable")
    if len(actes) > 1:
        return {"permit_id": permit_id, "choix": [
            {"nature": a["type"], "date": a["date_autorisation"], "parcelles": a["idu_codes"] or [],
             "geom": json.loads(a["g"]) if a["g"] else None} for a in actes
        ]}
    r = actes[0]
    destinations = {"AGR": "exploitation agricole et forestière", "COM": "commerce et activités de services",
                    "PUB": "équipements d’intérêt collectif et services publics",
                    "HEB": "hébergement hôtelier", "BUR": "bureaux", "IND": "industrie", "ENT": "entrepôt"}
    surfaces = []
    if r["surf_hab"] and float(r["surf_hab"]) > 0:
        surfaces.append({"destination": "habitation", "m2": float(r["surf_hab"])})
    if r["surf_loc"] and float(r["surf_loc"]) > 0:
        surfaces.append({"destination": "locaux non résidentiels", "m2": float(r["surf_loc"])})
    detail = {k: float(v) for k, v in (r["surfaces_destinations"] or {}).items() if float(v) > 0}
    for code, label in destinations.items():
        if code not in detail:
            continue
        # L'hôtellerie est incluse dans la destination commerce et services du SDES.
        if code == "COM" and detail.get("HEB") == detail["COM"]:
            continue
        if code == "HEB" and detail.get("COM", 0) > detail["HEB"]:
            label += " (inclus dans commerce et activités de services)"
        surfaces.append({"destination": "dont " + label, "m2": detail[code]})
    return {
        "permit_id": r["permit_id"], "commune": r["commune"],
        "nature": r["type"], "nature_libelle": _NATURE_LABELS.get(r["type"], r["type"]),
        "porteur": r["porteur"], "porteur_siren": r["porteur_siren"],
        "porteur_note": None if r["porteur"] else "Pétitionnaire personne physique (anonymisé à la source)",
        "nb_lots": int(r["nb_lgt"]) if (r["nb_lgt"] or "").isdigit() else None,
        "surface_hab_m2": float(r["surf_hab"]) if r["surf_hab"] else None,
        "surfaces_plancher_creees": surfaces, "adresse": r["adresse"],
        "date_depot": r["date_depot"], "date_autorisation": r["date_autorisation"],
        # FRONT-CHIFFRES-2 (F32) — la note d'incohérence dépôt/autorisation (seuil 1 mois) vient de la
        # fonction PARTAGÉE `miroir.permis_incoherence_note`, plus de la regex de seuil au front.
        "note_incoherence": _miroir.permis_incoherence_note(r["date_depot"], r["date_autorisation"]) or None,
        "date_achevement": r["daact"],
        # OUTIL-PERMIS-FIX-8 (LOT 2) — plus AUCUNE durée d'instruction (le délai n'a jamais été mesuré :
        # dépôt connu à l'année). Les deux dates ci-dessus suffisent ; rien n'est calculé entre elles.
        # KELFONCIER-FIX-2 (Lot D) — statut par la fonction PARTAGÉE de la fiche (ingestion/permits.py) :
        # l'annulé (état 4) est dit « annulé », plus « Chantier ouvert » (divergence de l'ancien _ETAT_LABELS).
        "statut": etat_libelle({"etat": r["etat"], "daact": r["daact"]}),
        "annule": est_annule({"etat": r["etat"], "daact": r["daact"]}), "etat_code": r["etat"],
        # R30 — la destination est SERVIE avec son libellé (hôtels, bureaux, commerce…) : le
        # filtre implicite « logements » n'existe plus, toutes les destinations sont dites.
        "destination": r["destination"],
        "destination_libelle": _DESTINATION_LABELS.get(r["destination"] or ""),
        "geoloc_note": r["geoloc"],
        "parcelles": list(r["idu_codes"]) if r["idu_codes"] else [],
        "geom": json.loads(r["g"]) if r["g"] else None,
        "source": _source_permis(r["src"], r["courant"], r["millesime"]),
    }


@router.get("/parcelle-permis")
def parcelle_permis(idu: str, db: Session = Depends(get_db), complet: bool = False) -> dict:
    """M10 lot 1.2/1.3 — permis SUR ou À PROXIMITÉ d'une parcelle, cliquables.

    Lit EXACTEMENT `via_permits_geo` (permis géolocalisés autorisés, EPSG 2975) — la même
    table que le score de viabilisation M-VIA — pour que les permis affichés soient LA PREUVE
    derrière les compteurs c100/c200 de la fiche (cohérence garantie, rayons 100/200 m). Chaque
    entrée porte son `permit_id` → fiche permis (/modules/permis/{id})."""
    dmax = db.execute(text("SELECT max(date) FROM sitadel_permits")).scalar()
    # OUTIL-PERMIS-FIX-1 (LOT 3) — chaque permis du voisinage reçoit SON état de cycle par la MÊME
    # fonction que l'île/la commune (`permis_classe`) : le mode parcelle affiche DÉSORMAIS les dormants
    # et peint chaque point de la même couleur qu'ailleurs. ST_Distance mesure depuis la GÉOMÉTRIE de la
    # parcelle (sa limite), pas son centre.
    etat_case = permis_classe.etat_case_sql("s.", ":dmax", permis_classe.bati_table_existe(db))
    # Une référence cadastrale identifie un acte même sans point dans le rayon.
    directs = db.execute(text(f"""
        SELECT s.permit_id, s.type AS nature, s.date::date::text AS date, s.commune,
               s.raw->>'etat' AS etat, s.raw->>'nb_lgt' AS nb_lgt,
               s.raw->>'petitioner_name' AS porteur, ({etat_case}) AS etat_cycle,
               ST_AsGeoJSON(ST_PointOnSurface(p.geom)) AS point_parcelle
        FROM sitadel_permits s LEFT JOIN parcels p ON p.idu = :idu
        WHERE s.idu_codes ? :idu
        ORDER BY s.date DESC NULLS LAST, s.permit_id, s.type
    """), {"idu": idu, "dmax": dmax}).mappings()
    rattaches = []
    for row in directs:
        item = dict(row)
        point = item.pop("point_parcelle")
        item["geom"] = json.loads(point) if point else None
        item["sur_parcelle"] = True
        rattaches.append(item)
    exists = db.execute(text("SELECT to_regclass('public.via_permits_geo') IS NOT NULL")).scalar()
    if not exists:
        return {"idu": idu, "indisponible": "Voisinage indisponible", "rattaches": rattaches,
                "c100": 0, "c200": 0, "items": []}
    rows = db.execute(text(f"""
        WITH p AS (SELECT geom_2975 AS g FROM parcels WHERE idu = :idu)
        SELECT w.permit_id, s.type, s.date::date::text AS date, s.commune,
               s.raw->>'etat' AS etat, s.raw->>'nb_lgt' AS nb_lgt,
               s.raw->>'petitioner_name' AS porteur,
               round(ST_Distance(p.g, w.g))::int AS dist_m,
               ({etat_case}) AS etat_cycle,
               -- PERMIS-CHECK-2 pt 1 — la GÉOM (4326, comme le radar) voyage : le front dessine ces
               -- permis EN POINTS CLIQUABLES (la phrase « X permis » = X points à l'écran, jamais un
               -- compte sans support visible). Même colonne `geom` que /permis (carte).
               CASE WHEN s.geom IS NOT NULL THEN ST_AsGeoJSON(s.geom) END AS g
        FROM p JOIN via_permits_geo w ON ST_DWithin(p.g, w.g, 200)
               JOIN sitadel_permits s ON s.id = w.acte_id
        ORDER BY dist_m ASC, w.permit_id ASC, s.type ASC LIMIT :limite"""),
        {"idu": idu, "dmax": dmax, "limite": None if complet else 500}).mappings().all()
    # OUT-PERMIS-009 — les COMPTES c100/c200 sont des COUNT EXACTS (jamais le len() d'une liste
    # plafonnée) : une parcelle dense à 185 permis réels doit compter 185, pas 100. La liste peut
    # rester bornée (payload) mais le compte servi à l'écran dit le vrai total (et `tronque` le signale).
    # OUTIL-PERMIS-FIX-1 (LOT 3) — `buffer_200m` = la BANDE réellement mesurée (200 m autour de la
    # LIMITE de la parcelle, en 4326) : le front la dessine à la place du cercle-centroïde (qui, pour une
    # grande parcelle, excluait visuellement des permis pourtant correctement comptés par ST_DWithin).
    cnt = db.execute(text("""
        WITH p AS (SELECT geom_2975 AS g FROM parcels WHERE idu = :idu)
        SELECT count(*) FILTER (WHERE ST_DWithin(p.g, w.g, 100)) AS c100, count(*) AS c200,
               (SELECT ST_AsGeoJSON(ST_Transform(ST_Buffer(g, 200), 4326)) FROM p) AS buf
        FROM p JOIN via_permits_geo w ON ST_DWithin(p.g, w.g, 200)"""),
        {"idu": idu}).mappings().first()
    c100 = int(cnt["c100"] or 0)
    c200 = int(cnt["c200"] or 0)
    items = [{"permit_id": r["permit_id"], "nature": r["type"],
              "nature_libelle": _NATURE_LABELS.get(r["type"], r["type"]),
              "date": r["date"], "etat": r["etat"], "etat_cycle": r["etat_cycle"],
              "nb_lgt": r["nb_lgt"],
              "porteur": r["porteur"], "distance_m": r["dist_m"],
              "rayon": "100m" if r["dist_m"] <= 100 else "200m",
              "geom": json.loads(r["g"]) if r["g"] else None} for r in rows]
    # OUTIL-PERMIS-FIX-1 (LOT 3) — partition par état DANS les 200 m (dormant compris), COMPTÉE sur les
    # permis dessinables (jamais soustraite), pour que le mode parcelle montre les mêmes états qu'ailleurs.
    partition = {k: sum(1 for i in items if i["geom"] and i["etat_cycle"] == k)
                 for k in permis_classe.ETATS}
    return {
        "idu": idu,
        "c100": c100,
        "c200": c200,
        "affiches": len(items),
        "tronque": c200 > len(items),
        "buffer_200m": json.loads(cnt["buf"]) if cnt and cnt["buf"] else None,
        "etats": partition,
        # PERMIS-CHECK-2 pt 1 — la source ne renvoie que des permis GÉOLOCALISÉS (via_permits_geo) :
        # `localises` = ceux avec une géom dessinable ; `non_localises` = le reste (rare, s.geom nul).
        "localises": sum(1 for i in items if i["geom"]),
        "non_localises": sum(1 for i in items if not i["geom"]),
        "note": "Permis autorisés géolocalisés < 200 m (source du signal viabilisation M-VIA).",
        "rattaches": rattaches, "items": items,
    }


# ───────────────────────── M04 — PROMESSES MORTES ─────────────────────────
# Reco (états réels en base, codes raw.etat NON documentés par la source — interprétation
# prudente affichée telle quelle) : 6 = achevé (100 % ont une daact) ; 2/4/5 = sans daact.
# « Promesse morte » = PC daté > N mois, SANS daact, ET parcelle toujours sans bâti significatif.

@router.get("/promesses")
def promesses(commune: str | None = None, months: int = 36,   # OUTIL-PERMIS-FIX-1 — défaut = 3 ans
              limit: int = 1000, offset: int = Query(0, ge=0), count_only: bool = False,  # GB-029
              db: Session = Depends(get_db), geo: str = "tous") -> dict:
    limit = max(1, min(limit, 2000))  # 1re page légère (défaut 1000), le reste en « voir plus »
    dmax = db.execute(text("SELECT max(date) FROM sitadel_permits")).scalar()
    # OUTIL-PERMIS-FIX-1 — sans la couche d'emprise bâtie, on ne mesure pas → aucun dormant (jamais un 500).
    if dmax is None or not permis_classe.bati_mesure_disponible(db):
        # RETOUCHES-1129 (C, n° 15) — mesure du bâti absente : total INCONNU (None) + motif, jamais « 0 ».
        motif = permis_classe.DORMANT_INDISPONIBLE if dmax is not None else "Aucun permis Sitadel en base."
        return {"total": None, "indisponible": motif} if count_only else {
            "commune": commune or "Toute l'île", "months": months, "total": None, "affiches": 0,
            "has_more": False, "items": [], "indisponible": motif}
    # OUTIL-PERMIS-FIX-1 (LOT 2) — le compteur dormant lit la MÊME définition mesurée que la liste
    # et la partition (`permis_point_mort`, réécrit) : plus de jointure au run, plus d'horloge `now()`.
    # OUTIL-PERMIS-FIX-3 (Point 2) — la liste lit la DÉFINITION UNIQUE (`permis_classe._dormant_sql`),
    # plus un prédicat recopié : même dormant que la partition, le filtre, le compteur et la fiche commune.
    # Et l'affinage ne peut QUE RESTREINDRE les 854 : on CLAMPE le seuil d'âge à ≥ 36 mois (DORMANT_MOIS)
    # — « Affiner → 24 m+ » ne doit jamais AJOUTER de dormants (constat RELECTURE-3 : 1 118 au lieu de 854).
    m_dormant = max(int(months), permis_classe.DORMANT_MOIS)
    dormant_pred = permis_classe._dormant_sql("s.", ":dmax").replace(
        f"interval '{permis_classe.DORMANT_MOIS} months'", "(:m || ' months')::interval")
    dormant_pred += _filtre_position(geo, "s.")
    if count_only:
        sources = db.execute(text(f"""
            SELECT s.raw->>'src', s.raw->>'sdes_courant', count(*)
            FROM sitadel_permits s WHERE (CAST(:c AS text) IS NULL OR s.commune = :c)
              AND {dormant_pred} GROUP BY 1, 2 ORDER BY 3 DESC
        """), {"c": commune, "m": m_dormant, "dmax": dmax}).all()
        return {"total": sum(n for _, _, n in sources),
                "sources": [{"libelle": _source_permis(src, courant), "nombre": n}
                            for src, courant, n in sources]}
    # CTE MATERIALIZED = parade au plan « fast-start » de LIMIT/OFFSET-0. La parcelle AFFICHÉE est la MOINS
    # bâtie du permis (celle qui porte l'opportunité). §3 : la géom du permis est rendue en POINTS CLIQUABLES.
    rows = db.execute(text(f"""
        WITH cand AS MATERIALIZED (
            SELECT s.permit_id, s.type, s.date, s.raw->>'etat' AS etat, s.raw->>'nb_lgt' AS nb_lgt,
                   p.idu, round(p.surface_m2) AS surface_m2,
                   CASE WHEN s.geom IS NOT NULL THEN ST_AsGeoJSON(s.geom) END AS g
            FROM sitadel_permits s
            JOIN LATERAL (
                -- parcelle MESURABLE la moins bâtie (preuve du « terrain nu » affichée)
                SELECT be.idu, pa.surface_m2
                FROM jsonb_array_elements_text(s.idu_codes) c(idu)
                JOIN parcel_bati_emprise be ON be.idu = c.idu
                JOIN parcels pa ON pa.idu = be.idu
                ORDER BY be.bati_m2 ASC, be.idu ASC LIMIT 1) p ON true
            WHERE (CAST(:c AS text) IS NULL OR s.commune = :c) AND {dormant_pred}
        )
        SELECT cand.permit_id, cand.type, cand.date::date::text AS date, cand.etat, cand.nb_lgt,
               cand.idu, cand.surface_m2, cand.g, s2.tier AS statut,
               s2.tier AS tier_v2, s2.rang AS rang_v2
        FROM cand LEFT JOIN parcel_p_score_v2 s2 ON s2.parcelle_id = cand.idu AND s2.run_id = :v2run
        ORDER BY cand.date ASC, cand.permit_id ASC LIMIT :lim OFFSET :off"""),
        {"c": commune, "m": m_dormant, "dmax": dmax,
         "v2run": _v2run(db), "lim": limit, "off": offset}).mappings().all()
    # tri anciens d'abord (= les plus « morts »). total via l'appel count_only parallèle ; ici on déduit
    # has_more du remplissage de la page (une page pleine ⇒ il reste potentiellement des lignes).
    return {"commune": commune or "Toute l'île", "months": months, "total": None,
            "affiches": offset + len(rows), "has_more": len(rows) == limit,
            "items": [{**{k: r[k] for k in ("permit_id", "type", "date", "etat", "nb_lgt", "idu",
                                            "surface_m2", "statut")},
                       "tier_v2": r["tier_v2"], "rang_v2": r["rang_v2"], "etage0": False,
                       "geom": json.loads(r["g"]) if r["g"] else None}
                      for r in rows]}


# ───────────────────────── PROSPECTION SOLAIRE (V1 restitution) ─────────────────────────
# Sert la donnée DÉJÀ en base, GELÉE au 11/07/2026 : parcel_solar (productible PVGIS/SARAH3 = Sourcé
# dérivé ; azimut du bâti = Estimé ; proba propriétaire-occupant = Estimé statistique ; flag ABF),
# parcel_terrain (pente = Sourcé RGE ALTI 5 m), p_model_bati (emprise bâtie = Estimé, proxy toiture),
# parcel_equipements (piscine = Estimé, ortho BD ORTHO 20 cm 2025, fiab. ~90,7 %).
# AUCUN recalcul, aucun appel externe, MASQUE SOLAIRE DU RELIEF NON CALCULÉ. RGPD : aucune donnée
# nominative — des parcelles et des caractéristiques, jamais des personnes (proba = probabilité).
def _prospection_solaire_cap() -> int:
    """Plafond de la liste EN CONFIG (config/prospection_solaire.yaml `liste_max`, défaut 500) —
    jamais un LIMIT muet ; l'écran DIT « les N premières sur M »."""
    try:
        from ..config import load_yaml_config
        return int(load_yaml_config("prospection_solaire").get("liste_max", 500))
    except Exception:  # noqa: BLE001
        return 500


def _classement_court(tier_v2: str | None, etage0: bool) -> str:
    """Le mot SERVI (M137, chip court) depuis le mapping canonique — même vocabulaire qu'à l'écran
    (verdictMeta). etage0 gagne (écartée) ; sinon le libellé court du tier ; sinon « — »."""
    if etage0:
        return "Écartée"
    from ..verdict_servi import TIER_LABELS
    return TIER_LABELS.get(tier_v2 or "", "—") if tier_v2 else "—"


def _pm_proprio(db: Session, alias: str = "pm") -> str:
    """CORRECTION-1 — fragment SQL « le titulaire `alias` est PROPRIÉTAIRE » (famille P/X/U/N/B/V),
    lu du point UNIQUE `proprietaire_servi`. Base non basculée : `TRUE` (comportement d'avant)."""
    from ..proprietaire_servi import sql_pm_proprietaire
    return sql_pm_proprietaire(db, alias)


def _solaire_proprio(r: dict) -> dict:
    """Type de propriétaire (A2) — MÊME règle privacy que l'Assemblage (api/moteurs.py) : personne
    morale = dénomination + SIREN (donnée publique DGFiP) ; particulier = JAMAIS nommé."""
    if r.get("denomination"):
        return {"type": "personne_morale", "denomination": r["denomination"], "siren": r.get("siren")}
    return {"type": "particulier"}   # aucune identité — non communiqué (RGPD)


def _proprio_csv(pr: dict) -> str:
    """Le propriétaire en UNE colonne CSV (A3) : PM nommée (+ SIREN) ou « particulier non nommé »."""
    if pr.get("type") == "personne_morale":
        return f"{pr['denomination']}" + (f" (SIREN {pr['siren']})" if pr.get("siren") else "")
    return "Particulier — non nommé"


#: CORRECTION-3 — libellé de la toiture servie (même source que la fiche).
TOIT_SOURCE = "Emprise bâtie au sol (BD TOPO) — Sourcé"


@router.get("/prospection-solaire")
def prospection_solaire(commune: str | None = None,
                        potentiel_min: int = 0, proba_occ_min: int = 0,
                        piscine: str = "tous",   # tous | oui | non
                        piscine_surf_min: int = 0,   # surface piscine ≥ (m²) — mode Piscines
                        inclure_incertaines: bool = False,   # RETOURS-11F3 avenant — aligne le LISTING sur le filtre confiance de l'agg
                        sort: str = "potentiel",  # potentiel | toiture | proba
                        fmt: str = "json",
                        db: Session = Depends(get_db)):
    """Outil « Prospection solaire » V1 — liste de parcelles triée par potentiel solaire, servie
    depuis les données gelées au 11/07/2026 (cf. en-tête). Sert le démarchage (export CSV)."""
    if not db.execute(text("SELECT to_regclass('parcel_solar') IS NOT NULL")).scalar():
        raise HTTPException(503, "données solaires indisponibles (table absente).")
    cap = _prospection_solaire_cap()
    # OUTILS-2 (O2-2) — « Top parcelles » : potentiel DESC PUIS toiture DESC. À la maille PVGIS (~400 m),
    # des parcelles voisines partagent le MÊME potentiel : trier là-dessus seul ne classe rien — c'est la
    # toiture (emprise bâtie, proxy) qui départage et qui intéresse l'installateur. `ps.idu` reste en
    # dernier pour un ordre STABLE.
    # Le potentiel est trié à la MAILLE AFFICHÉE (round kWh/kWc) : à pleine précision, deux parcelles
    # voisines de la même maille PVGIS diffèrent d'un millième et la toiture ne départagerait jamais.
    # En arrondissant comme l'écran, les « 51 lignes à 1 597 » forment un vrai palier que la toiture classe.
    # CORRECTION-3 LOT 1 — la TOITURE servie ET triée = emprise bâtie BD TOPO (union, `bati`), la MÊME
    # que la fiche (`le_bien.emprise_batie_m2`), plus l'emprise de SCORING `p_model_bati` (max BD TOPO,
    # CoSIA), que scoring/p_model/sql.py interdit de servir (97413000DI0361 : 243 m² servis, 59 à la fiche).
    # Le tri « toiture » sur 431 663 parcelles lit la table précalculée `parcel_emprise_bdtopo` (même règle) ;
    # tant qu'elle n'est pas construite, la toiture n'entre PAS dans le tri (jamais l'emprise de scoring)
    # et la page est mesurée à la volée.
    from .. import bati as _bati
    be_ok = _bati.emprise_table_disponible(db)
    toit_tri = "be.emprise_m2 DESC NULLS LAST, " if be_ok else ""
    orders = {"potentiel": f"round(ps.prod_spec_kwh_kwc) DESC NULLS LAST, {toit_tri}ps.idu",
              "toiture": f"{toit_tri}round(ps.prod_spec_kwh_kwc) DESC NULLS LAST, ps.idu",
              "proba": "ps.proba_proprio_occupant DESC NULLS LAST, ps.idu",
              # A2 (mode Piscines) — tri par commune puis potentiel (en-têtes cliquables au front).
              "commune": "p.commune, round(ps.prod_spec_kwh_kwc) DESC NULLS LAST, ps.idu"}
    order = orders.get(sort, orders["potentiel"])
    # piscine : « oui » = détectée ; « non » = non détectée (⚠ l'absence n'est pas VÉRIFIÉE hors des
    # zones scannées — dit au « i » ; pas un « zéro » affirmé).
    pisc_cond = " AND e.piscine IS TRUE" if piscine == "oui" \
        else " AND (e.piscine IS NOT TRUE)" if piscine == "non" else ""
    # surface piscine ≥ (mode Piscines) : implique une piscine détectée avec une surface mesurée.
    surf_cond = " AND e.piscine_surface_m2 >= :psmin" if piscine_surf_min else ""
    # RETOURS-11F3 avenant (note liée R11) — en mode PISCINES (piscine='oui'), le LISTING suit le MÊME
    # filtre que le compteur (agg) : confiance HAUTE par défaut (+ incertaines à la bascule) ET exclusion
    # des « pas une piscine ». Avant, la liste ignorait ces deux filtres → « 7 821 (agg) vs 8 299 (liste) »
    # sur le même écran. Point de calcul partagé `_piscine_conf_filtre`.
    conf_cond = corr_cond = ""
    if piscine == "oui":
        from ..ingestion.ortho_equipements import ensure_corrections
        ensure_corrections(db)   # idempotent — la table existe avant le NOT EXISTS
        conf_cond = _piscine_conf_filtre(inclure_incertaines)
        corr_cond = " AND NOT EXISTS (SELECT 1 FROM piscine_corrections pc WHERE pc.idu = e.idu)"
    where = ("WHERE ps.prod_spec_kwh_kwc IS NOT NULL AND ps.prod_spec_kwh_kwc >= :pmin"
             " AND ps.proba_proprio_occupant >= :prmin"
             + (" AND p.commune = :c" if commune else "") + pisc_cond + surf_cond + conf_cond + corr_cond)
    base = """
        FROM parcel_solar ps
        JOIN parcels p ON p.idu = ps.idu
        LEFT JOIN parcel_terrain t ON t.idu = ps.idu
        """ + ("LEFT JOIN parcel_emprise_bdtopo be ON be.idu = ps.idu" if be_ok else "") + """
        LEFT JOIN parcel_equipements e ON e.idu = ps.idu
        LEFT JOIN parcelle_personne_morale pm ON pm.idu = ps.idu AND """ + _pm_proprio(db) + """"""
    params = {"c": commune, "pmin": potentiel_min, "prmin": proba_occ_min, "psmin": piscine_surf_min,
              "cmin": SEUIL_PISCINE_HAUTE}
    total = int(db.execute(text(f"SELECT count(*) {base} {where}"), params).scalar() or 0)
    # RETOURS-11F3 avenant R11 — en mode PISCINES, la limite de 500 est LEVÉE : le listing sert TOUTES
    # les piscines du filtre actif (le front pagine par 200). Ailleurs, le cap habituel tient.
    lim = total if piscine == "oui" else cap
    rows = db.execute(text(f"""
        SELECT ps.idu, p.commune AS commune,
               round(ps.prod_spec_kwh_kwc)::int AS productible,
               round(ps.azimut_bati_deg)::int AS azimut, ps.azimut_confiance,
               round(t.pente_moy_deg::numeric, 1) AS pente,
               {"round(be.emprise_m2)::int" if be_ok else "NULL::int"} AS toit_m2,
               (e.piscine IS TRUE) AS piscine, round(e.piscine_surface_m2)::int AS piscine_m2,
               ps.flag_abf AS abf,
               ps.proba_proprio_occupant AS proba_occ,
               pm.denomination, pm.siren,
               s2.tier AS tier_v2,
               (d.status IN ('exclue', 'faux_positif_probable')) AS etage0
        {base}
        LEFT JOIN parcel_p_score_v2 s2 ON s2.parcelle_id = ps.idu AND s2.run_id = :v2run
        LEFT JOIN dryrun_parcel_evaluations d ON d.parcel_id = p.id AND d.run_label = :run
        {where}
        ORDER BY {order} LIMIT :lim"""),
        {**params, "v2run": _v2run(db), "run": runs.cascade(), "lim": lim}).mappings().all()
    items = []
    emp_page = {} if be_ok else _bati.emprise_bati_bdtopo_batch(db, [r["idu"] for r in rows])
    for r in rows:
        d = dict(r)
        if not be_ok:
            d["toit_m2"] = round(emp_page.get(r["idu"], 0.0))
        d["toit_source"] = TOIT_SOURCE
        d["etage0"] = bool(r["etage0"])
        d["classement"] = _classement_court(r["tier_v2"], d["etage0"])
        d["proprio"] = _solaire_proprio(r)   # A2 — type de propriétaire (PM nommée / particulier)
        d.pop("denomination", None); d.pop("siren", None)   # servis via `proprio`, pas en brut
        items.append(d)
    # SOLAIRE M1 — millésime LU en base (source_millesime, posé par le builder ingestion/solaire.py) :
    # le bandeau suit la donnée fraîche au lieu d'une date en dur. L'horizon topographique est intégré
    # par PVGIS (usehorizon=1) ; seul l'ombrage de PROXIMITÉ (bâti/arbres) reste non modélisé.
    meta = db.execute(text("SELECT max(source_millesime) AS mil, to_char(max(updated_at), 'YYYY-MM-DD') AS maj "
                           "FROM parcel_solar WHERE prod_spec_kwh_kwc IS NOT NULL")).mappings().first()
    maj = (meta and meta["maj"]) or "—"
    mil = (meta and meta["mil"]) or "PVGIS SARAH3"
    bandeau = (f"Données {mil} · horizon topographique intégré (PVGIS), ombrage de proximité "
               f"(bâti, arbres) non modélisé · potentiel théorique à confirmer sur site.")
    # EXPORTS-FIX-4 (Lot 6) — l'export CSV de démarchage (`fmt=csv`) est RETIRÉ : aucun bouton client.
    if fmt == "csv":
        raise HTTPException(410, "Export CSV retiré : aucun bouton ne le propose dans LABUSE.")
    return {"total": total, "n": len(items), "cap": cap, "tronquee": total > len(items),
            "items": items,
            "source": "PVGIS (Commission européenne) · RGE ALTI (IGN) · BD ORTHO 20 cm 2025 (IGN)",
            "maj": maj, "bandeau": bandeau}


@router.get("/prospection-solaire/parcelle/{idu}")
def prospection_solaire_parcelle(idu: str, db: Session = Depends(get_db)):
    """Mode Ensoleillement — FICHE SOLEIL d'UNE parcelle (barre unique adresse/IDU). MÊMES données
    gelées au 11/07/2026, + le PROFIL MENSUEL (prod_mensuel) et le mois optimal, que la liste ne sert
    pas. Aucun recalcul : lecture seule d'une ligne parcel_solar (mandat SOLAIRE, garde-fou V1 gelée)."""
    if not db.execute(text("SELECT to_regclass('parcel_solar') IS NOT NULL")).scalar():
        raise HTTPException(503, "données solaires indisponibles (table absente).")
    r = db.execute(text("""
        SELECT ps.idu, p.commune AS commune,
               ST_X(ST_Centroid(p.geom)) AS lon, ST_Y(ST_Centroid(p.geom)) AS lat,  -- RETOURS-12 O7 : photo ortho du toit
               round(ps.prod_spec_kwh_kwc)::int AS productible,
               ps.prod_mensuel, ps.mois_optimal, ps.source_millesime AS millesime,
               round(ps.azimut_bati_deg)::int AS azimut, ps.azimut_confiance,
               round(t.pente_moy_deg::numeric, 1) AS pente,
               p.id AS parcel_id,
               ps.flag_abf AS abf, ps.flag_topo_ombrage AS ombrage_topo,
               ps.flag_ombrage_vegetal AS ombrage_vegetal,
               ps.proba_proprio_occupant AS proba_occ,
               s2.tier AS tier_v2,
               (d.status IN ('exclue', 'faux_positif_probable')) AS etage0,
               -- GEOPF-3 — zone d'exclusion EnR AU SOL (loi APER) : projet au sol exclu, toiture OK.
               (SELECT sl.name FROM spatial_layers sl
                WHERE sl.kind = 'enr_exclue_hors_toiture' AND sl.geom_2975 IS NOT NULL
                  AND ST_Intersects(sl.geom_2975, p.geom_2975) LIMIT 1) AS enr_sol_exclu_zone
        FROM parcel_solar ps
        JOIN parcels p ON p.idu = ps.idu
        LEFT JOIN parcel_terrain t ON t.idu = ps.idu
        LEFT JOIN parcel_p_score_v2 s2 ON s2.parcelle_id = ps.idu AND s2.run_id = :v2run
        LEFT JOIN dryrun_parcel_evaluations d ON d.parcel_id = p.id AND d.run_label = :run
        WHERE ps.idu = :idu"""),
        {"idu": idu, "v2run": _v2run(db), "run": runs.cascade()}).mappings().first()
    if not r or r["productible"] is None:
        # CORRECTION-4 — parcelle RÉELLE sans calcul (la référence inconnue est refusée avant, 404) :
        # message sans jargon, daté ; on dit si la parcelle est entrée au cadastre APRÈS le calcul.
        calc = db.execute(text("SELECT max(updated_at)::date FROM parcel_solar")).scalar()
        cree = db.execute(text("SELECT created_at::date FROM parcels WHERE idu = :i"), {"i": idu}).scalar()
        jj = calc.strftime("%d/%m/%Y") if calc else None
        if calc and cree and cree > calc:
            msg = (f"Pas de calcul solaire pour cette parcelle : elle est entrée au cadastre le "
                   f"{cree.strftime('%d/%m/%Y')}, après le calcul du {jj}.")
        else:
            msg = ("Pas de calcul solaire pour cette parcelle" + (f" (calcul du {jj})" if jj else "") + ".")
        return {"ok": False, "idu": idu, "message": msg}
    d = dict(r)
    # CORRECTION-3 LOT 1 — toiture = emprise bâtie de la FICHE (BD TOPO, union), producteur unique.
    from .. import bati as _bati
    d["toit_m2"] = round(_bati.emprise_bati_bdtopo_m2(db, d.pop("parcel_id")))
    # CORRECTION-3 — piscine de la fiche soleil = point unique `piscines_servies` (même statut que la fiche)
    from .. import piscines_servies
    _pi = piscines_servies.piscines_parcelle(db, idu)
    d["piscine"] = _pi["confirmees"] > 0
    d["piscine_m2"] = _pi["surface_m2"] if _pi["confirmees"] else None
    d["piscine_a_confirmer"] = _pi["confirmees"] == 0 and _pi["a_confirmer"] > 0
    d["toit_source"] = TOIT_SOURCE
    d["ok"] = True
    d["etage0"] = bool(r["etage0"])
    d["classement"] = _classement_court(r["tier_v2"], d["etage0"])
    # prod_mensuel = JSONB (12 valeurs kWh/kWc/mois) → liste d'entiers arrondis pour l'affichage (12 barres).
    pm = r["prod_mensuel"]
    d["prod_mensuel"] = [round(float(x)) for x in pm] if isinstance(pm, (list, tuple)) else None
    d["ombrage"] = bool(r["ombrage_topo"]) or bool(r["ombrage_vegetal"])
    # GEOPF-3 — filtre d'exclusion EnR AU SOL (loi APER) : si la parcelle est dans une zone exclue
    # (Parc national, réserve naturelle), un projet solaire AU SOL y est exclu ; la TOITURE reste possible.
    d["enr_sol_exclu_zone"] = r["enr_sol_exclu_zone"]
    d["enr_au_sol_exclu"] = r["enr_sol_exclu_zone"] is not None
    d["millesime"] = r["millesime"] or "PVGIS SARAH3"
    # A6 — dimensionnement SERVI PAR LE BACK (plus de calcul au front) : puissance installable
    # = emprise toit × ratio kWc/m² (lu de la config, écrit à l'écran) ; production annuelle
    # = kWc × productible PVGIS. Absents → None (jamais un zéro fabriqué).
    from ..config import load_yaml_config
    d["kwc_par_m2"] = float(load_yaml_config("prospection_solaire").get("kwc_par_m2", 0.2))
    toit, prod = d.get("toit_m2"), d.get("productible")
    d["kwc"] = round(toit * d["kwc_par_m2"], 1) if toit is not None else None
    d["prod_annuel"] = round(d["kwc"] * prod) if (d["kwc"] is not None and prod is not None) else None
    # A1 — l'inclinaison affichée est le paramètre RÉEL du calcul PVGIS (config solaire.yaml), pas
    # un littéral recopié au front ; aspect 180° = plein nord (hémisphère sud).
    d["inclinaison_deg"] = int(load_yaml_config("solaire")["pvgis"]["angle_deg"])
    # CORRECTION-6.L (L3) — l'HYPOTHÈSE du potentiel est dite à côté du chiffre : PVGIS est calculé pour
    # un toit incliné à {angle}° orienté plein NORD (config/solaire.yaml) ; un pan sud produit moins.
    _asp = int(load_yaml_config("solaire")["pvgis"].get("aspect_deg", 180))
    _ori = "plein nord" if _asp == 180 else ("plein sud" if _asp == 0 else f"azimut PVGIS {_asp}°")
    d["hypothese"] = (f"Potentiel PVGIS calculé pour un toit incliné à {d['inclinaison_deg']}° orienté {_ori} ; "
                      "un pan orienté autrement produit moins (ex. sud ≈ −13 %).")
    # RETOURS-13 R31 / RETOURS-15 U5 — NATURE DE LA TOITURE (LiDAR HD IGN, calcul à la demande +
    # cache, seuil de confiance S11). TROIS états servis, jamais confondus : verdict (servi) ·
    # non_determine (pans non nets) · indisponible (échec TECHNIQUE — WMS muet, dépendance
    # absente… cause au journal). `null` = pas de bâtiment sur la parcelle (pas de toit), seul cas
    # où l'écran peut montrer « — ». Un échec ne se déguise JAMAIS en absence de donnée.
    try:
        from ..solaire_toiture import analyse_toiture
        d["toiture"] = analyse_toiture(db, idu)
        # CORRECTION-6.L (L2) — sous le seuil de confiance (« non déterminée »), la pente médiane du toit
        # n'est PAS un fait sourcé : servie « Estimé » avec la confiance, jamais « Sourcé ».
        _t = d["toiture"] if isinstance(d["toiture"], dict) else {}
        if _t.get("verdict") == "non_determine" and _t.get("pente_mediane_deg") is not None:
            _t["pente_etiquette"] = "Estimé"
            _t["pente_note"] = (f"pente estimée, confiance {_t.get('confiance')} sous le seuil {_t.get('seuil')}")
    except Exception as e:  # noqa: BLE001 — l'échec est DIT à l'écran, la cause au journal
        logging.getLogger("labuse").exception("solaire · toiture LiDAR indisponible (erreur technique)")
        from ..solaire_toiture import payload_indisponible
        d["toiture"] = payload_indisponible(f"{type(e).__name__}: {e}")
    return d


# ═══ OUTILS-MUSCLER-1 Lot A — outil « Successions » ═══
# Sert le tag radar patrimonial `parcel_veille_succession` (Score V v1.3) : PM à SIREN confirmé
# ∧ (dirigeant ≥ 70 ans OU SCI dormante ≥ 20 ans sans mise à jour RNE < 5 ans). Ce n'est PAS une
# succession ouverte (aucun acte, aucun décès constaté) — l'écran dit « succession probable
# (radar 3-7 ans) », jamais « en succession » (A0-successions-donnee.md). Par construction, tout
# propriétaire servi est une PM NOMMÉE (le critère exige le SIREN confirmé) ; le repli particulier
# de `_solaire_proprio` reste en ceinture. Aucun tier/score servi : l'analyse n'a pas été demandée.

# VITESSE-3 (NU-D-018) — Successions : 8,7 s à froid. Mesure EXPLAIN : le coût n'est PAS la
# sous-requête corrélée `dirigeant_nom` (32 ms, déjà indexée siren) mais la jointure île-entière
# `parcel_veille_succession → parcels` filtrée TARD par commune (6 256 sondes parcels à froid) + le
# seq-scan de `parcelle_personne_morale`. La table veille est un SNAPSHOT mono-run : la réponse ne
# bouge qu'au recalcul Score V / à la bascule. On MÉMOÏSE par clé de fraîcheur + paramètres.
_SUCCESSIONS_MEMO = _MemoLRU(maxsize=64)
# PDF-RETOUCHES-1 (n° 30, « Successions à venir ne charge pas ») — mesure du 07/12 sur la base locale :
# 45 s à froid pour la 1re page de l'île, dont 41 s dans `potentiel_batir_batch` sur les ~5 550 parcelles
# éligibles (requêtes géométriques PAR parcelle : AU fermée, portion U/AU, PPR partiel). Et chaque autre
# page / commune / filtre « résiduel minimum » / « radiées » refaisait TOUT ce calcul (la mémoire était
# indexée par page). Deux corrections, AUCUN résultat changé :
#   1. le CLASSEMENT (éligibles, plancher servi, état des sociétés) est mémorisé par fraîcheur + commune,
#      indépendamment de la page et des filtres appliqués ensuite → pages suivantes / filtres immédiats ;
#   2. `potentiel_batir_batch` est calculé EN PARALLÈLE par paquets, chacun dans SA session (même patron
#      que le comparatif VITESSE-3) : le potentiel d'une parcelle ne dépend que de sa propre ligne, donc
#      l'union des paquets est STRICTEMENT le résultat du calcul série (parité vérifiée sur 6 requêtes).
_SUCCESSIONS_CLASSEMENT_MEMO = _MemoLRU(maxsize=32)
_SUCCESSIONS_PAQUETS = 6          # sessions simultanées (pool : 5 + 10 de débordement par worker)
_SUCCESSIONS_SEUIL_PARALLELE = 400  # en dessous, calcul série dans la session de la requête


def _cle_successions(db: Session, commune, sdp_min, limit, offset) -> str:
    from ..fraicheur_caches import empreinte_attendue
    vs = db.execute(text(
        "SELECT coalesce(max(computed_at)::text, '∅') FROM parcel_veille_succession")).scalar()
    rne = db.execute(text("SELECT concat(current_date, '/', max(ingested_at)) FROM pm_dirigeants")).scalar()
    return (f"{empreinte_attendue(db)}|vs={vs}|rne={rne}"
            f"|c={commune}|sdp={sdp_min}|lim={limit}|off={offset}")


@router.get("/successions")
def successions_liste(commune: str | None = None,
                      sdp_min: int = Query(0, ge=0),
                      limit: int = Query(200, ge=1, le=500), offset: int = Query(0, ge=0),
                      radiees: bool = False,   # CORRECTION-5 — « sociétés radiées encore propriétaires »
                      db: Session = Depends(get_db)) -> dict:
    """Parcelles au tag veille_succession, triées par SDP résiduelle décroissante (Estimé — même
    grandeur que la fiche : plancher SERVI `potentiel_batir_batch` (CORRECTION-3), cf. fiche
    de règle regles/sdp_residuelle_m2.py). Surface/zonage Sourcés ; propriétaire = PM DGFiP (public).
    Le millésime du signal (date du calcul Score V) et la date amont RNE voyagent au bandeau."""
    try:
        with db.begin_nested():
            cle = _cle_successions(db, commune, sdp_min, limit, offset) + f"|rad={bool(radiees)}"
    except Exception:  # noqa: BLE001 — clé indisponible → calcul direct (jamais un cache menteur)
        return _calcul_successions(db, commune, sdp_min, limit, offset, radiees=radiees)
    try:
        with db.begin_nested():
            cle_cl = _cle_successions(db, commune, None, None, None)
    except Exception:  # noqa: BLE001 — clé indisponible → calcul direct (jamais un cache menteur)
        return _calcul_successions(db, commune, sdp_min, limit, offset, radiees=radiees)
    return _SUCCESSIONS_MEMO.get_or_compute(
        cle, lambda: _calcul_successions(
            db, commune, sdp_min, limit, offset, radiees=radiees,
            classement=_SUCCESSIONS_CLASSEMENT_MEMO.get_or_compute(
                cle_cl, lambda: _successions_classement_partage(db, commune, cle_cl))))


def _successions_classement_partage(db: Session, commune, cle_cl: str) -> dict:
    """PDF-RETOUCHES-1 (n° 30, suite prod) — le classement d'une clé n'est calculé que par UN worker de
    la machine ; les autres attendent et relisent son résultat (`cache_partage`, verrou `flock` libéré
    si le worker meurt). Avant : 5 workers × le même calcul au démarrage et vers 00:00 (109-112 s chacun,
    charge 17/6 cœurs). Le résultat relu est l'objet calculé à l'identique (pickle)."""
    import os as _os
    if _os.environ.get("PYTEST_CURRENT_TEST"):   # tests : données en transaction annulée, jamais de fichier
        return _successions_classement(db, commune)
    from ..cache_partage import calcul_partage
    return calcul_partage("successions", cle_cl, lambda: _successions_classement(db, commune))


def rechauffer_successions(db: Session) -> bool:
    """PDF-RETOUCHES-1 (n° 30, décision Vic : chauffe mémoire) — garde le classement de l'ÎLE et sa
    1re page (la requête par défaut de l'écran) au chaud. Ne calcule que si la clé de fraîcheur a changé
    (démarrage, changement de jour — la clé porte `current_date` —, nouveau calcul Score V, ingestion
    RNE). Même fonction que la route : résultat identique. Rend True si un calcul a eu lieu."""
    from ..perf_cache import manque
    with db.begin_nested():
        cle_cl = _cle_successions(db, None, None, None, None)
    if not manque(_SUCCESSIONS_CLASSEMENT_MEMO.peek(cle_cl)):
        return False
    # valeurs EXPLICITES (les défauts de la route sont des objets fastapi.Query hors FastAPI) ;
    # limit=200 = SUCCESSIONS_PAGE du front.
    successions_liste(commune=None, sdp_min=0, limit=200, offset=0, radiees=False, db=db)
    return True


def veille_successions(log, intervalle_s: float) -> None:
    """Boucle de fond (thread démon lancé par le réchauffage du worker) : toutes les `intervalle_s`
    secondes, recalcule le classement île SI sa clé a changé. Jamais bloquante, jamais fatale."""
    import time as _time
    from ..db import session_scope
    while True:
        _time.sleep(intervalle_s)
        try:
            from ..cache_partage import calculs_executes as _cx
            t0, n_avant = _time.monotonic(), _cx["n"]
            with session_scope() as s:
                if rechauffer_successions(s):
                    log.info("veille Successions : classement île rechargé en %.1fs (%s)", _time.monotonic() - t0,
                             "calculé par ce worker" if _cx["n"] > n_avant else "relu du calcul partagé")
        except Exception as e:  # noqa: BLE001 — une passe ratée est retentée à la suivante
            log.warning("veille Successions impossible : %s", e)


def _potentiel_par_paquets(db: Session, idus: list[str]) -> dict:
    """PDF-RETOUCHES-1 (n° 30) — `potentiel_batir_batch` en parallèle par paquets (une session chacun).
    Petit volume (tests, une commune) : série dans la session courante. Un paquet en échec est
    recalculé en série dans la session courante (jamais un trou, jamais une valeur différente)."""
    from ..faisabilite import potentiel_batir as _pb
    if len(idus) < _SUCCESSIONS_SEUIL_PARALLELE:
        return _pb.potentiel_batir_batch(db, idus)
    from concurrent.futures import ThreadPoolExecutor
    from ..db import session_scope
    n = _SUCCESSIONS_PAQUETS
    # paquets ENTRELACÉS (1 IDU sur n) : les parcelles coûteuses (PPR partiel, AU fermée) se suivent par
    # commune dans l'ordre des IDU ; des tranches contiguës laissaient un paquet porter tout le coût.
    paquets = [idus[k::n] for k in range(n) if idus[k::n]]

    def _un(paquet):
        with session_scope() as s2:
            return _pb.potentiel_batir_batch(s2, paquet)
    out: dict = {}
    with ThreadPoolExecutor(max_workers=len(paquets)) as ex:
        futs = [(paquet, ex.submit(_un, paquet)) for paquet in paquets]
        for paquet, f in futs:
            try:
                out.update(f.result())
            except Exception:  # noqa: BLE001 — repli série, même fonction, même résultat
                out.update(_pb.potentiel_batir_batch(db, paquet))
    return out


def _successions_zones_a_cheval(db: Session, idus: list[str]) -> dict[str, str]:
    """OUTILS-P1-1 LOT3b (pt 4) — pour des parcelles à zone dominante A/N, renvoie {idu: composition
    bizone « A 65 % · Ua 35 % »} UNIQUEMENT pour celles À CHEVAL (aucune zone n'atteint 90 % de la
    surface), AU FORMAT DE LA FICHE. Un seul passage géométrique (spatial_layers `plu_gpu_zone`, la MÊME
    source que `faisabilite.zone_servie`). Quand la dominante résume la parcelle (≥ 90 %), rien n'est
    servi (la ligne garde la zone dominante, comme la fiche). Table absente → {} (jamais un 500)."""
    if not idus or not db.execute(
            text("SELECT to_regclass('spatial_layers') IS NOT NULL")).scalar():
        return {}
    rows = db.execute(text("""
        WITH page AS (SELECT idu, geom_2975 AS g FROM parcels WHERE idu = ANY(:idus))
        SELECT page.idu AS idu,
               COALESCE(NULLIF(rtrim(split_part(btrim(z.attrs->>'libelle'), ' ', 1), ':'), ''), z.subtype) AS zone,
               round((100 * ST_Area(ST_Intersection(ST_MakeValid(z.geom_2975), page.g))
                      / NULLIF(ST_Area(page.g), 0))::numeric, 1) AS pct
          FROM page
          JOIN spatial_layers z ON z.kind = 'plu_gpu_zone' AND ST_Intersects(z.geom_2975, page.g)
         WHERE ST_Area(ST_Intersection(ST_MakeValid(z.geom_2975), page.g)) > 0
    """), {"idus": idus}).mappings().all()
    from collections import defaultdict
    parts: dict[str, list[tuple[str, float]]] = defaultdict(list)
    for r in rows:
        parts[r["idu"]].append((r["zone"], float(r["pct"] or 0)))
    out: dict[str, str] = {}
    for idu, ps in parts.items():
        ps.sort(key=lambda x: x[1], reverse=True)
        if not ps or ps[0][1] >= 90:   # la dominante résume la parcelle → PAS « à cheval » (seuil fiche)
            continue
        # Format fiche : « Zone N % » (% arrondi à l'entier), parts ≥ 1 % (on tait le bruit sub-1 %).
        out[idu] = " · ".join(f"{z} {round(pct)} %" for z, pct in ps if pct >= 1)
    return out


def _calcul_successions(db: Session, commune, sdp_min, limit, offset, *, radiees: bool = False,
                        classement: dict | None = None) -> dict:
    """Une page de la liste. `classement` (mémorisé par la route) = `_successions_classement` de la
    même commune ; absent → calculé ici (appel direct, tests)."""
    cl = classement if classement is not None else _successions_classement(db, commune)
    base, where, eligible, age_affiche, params = (cl["base"], cl["where"], cl["eligible"],
                                                  cl["age_affiche"], dict(cl["params"]))
    n_age_ecarte, _etats, _radiee, pots = cl["n_age_ecarte"], cl["etats"], cl["radiee"], cl["pots"]
    servi = cl["servi"]
    n_radiees = len(_radiee)
    eligibles = list(cl["eligibles"])
    if radiees:
        eligibles = [i for i in eligibles if i in _radiee]
    if sdp_min:
        # une capacité inconnue ne peut pas prouver le seuil → exclue (règle d'avant, valeur servie)
        eligibles = [i for i in eligibles if servi[i] is not None and servi[i] >= sdp_min]

    def _rang(i):
        v = servi[i]
        return (0, -v, i) if v else ((1, 0, i) if v is None else (2, 0, i))
    eligibles.sort(key=_rang)
    total = len(eligibles)
    page = eligibles[offset:offset + limit]
    params["page"] = page
    return _successions_page(db, base, where, eligible, age_affiche, params, page, pots, servi, _etats,
                             total=total, n_age_ecarte=n_age_ecarte, n_radiees=n_radiees, radiees=radiees)


def _successions_classement(db: Session, commune) -> dict:
    """Le classement d'une commune (ou de l'île) : tout ce qui ne dépend NI de la page NI des filtres
    « résiduel minimum » / « radiées » (appliqués ensuite, dans le même ordre qu'avant)."""
    if not db.execute(text("SELECT to_regclass('parcel_veille_succession') IS NOT NULL")).scalar():
        raise HTTPException(503, "signal succession non calculé (table absente).")
    if not db.execute(text("SELECT to_regclass('pm_dirigeants') IS NOT NULL")).scalar():
        raise HTTPException(503, "Registre des dirigeants indisponible.")
    join_ext, annee = "", None   # CORRECTION-3 — plus de lecture du brut p_model_ext_dataset
    # CORRECTION-3 LOT 1 — le plancher listé est celui de la FICHE (`potentiel_batir_batch`, porte de
    # constructibilité comprise), plus le brut `p_model_ext_dataset` : 97414000EN1148 affichait 21 660 m²
    # à côté d'une fiche « Rien à bâtir ». Tri et filtre `sdp_min` sur la valeur SERVIE (calculés en
    # Python sur toutes les lignes éligibles, puis paginés). DÉCISION écrite : une parcelle « rien à
    # bâtir » RESTE listée (le signal succession porte sur la société, pas sur la capacité), EN QUEUE,
    # avec 0 m² et la mention `potentiel_libelle` ; les capacités inconnues passent avant elle.
    # OUTILS-S2 Lot A — restreint le signal « dirigeant âgé » aux formes où l'âge d'une personne
    # physique porte le patrimoine (VEILLE_SUCCESSION_FORMES : civiles, familiales, agricoles). Une
    # SA/SAS/SEM/société d'HLM/SCA ne « succède » pas quand son président vieillit → écartée ici. La
    # SCI dormante reste toujours servie. Filtre au SERVICE : corrige le snapshot courant sans re-run
    # Score V ; une fois `veille_succession_eligible` rejouée, la table ne portera plus ces formes.
    # CORRECTION-1 — forme générique « STE » du fichier 2026 : la DERNIÈRE forme précise archivée de la
    # même société fait foi (GFA GRAND MOKA), sans élargir le filtre (`proprietaire_servi`).
    from ..proprietaire_servi import sql_forme_precise, sql_join_forme_precise
    filtre_forme = (" AND (v.sci_dormante OR upper(trim(" + sql_forme_precise(db, "pm", "fp")
                    + ")) = ANY(:formes))")
    # CORRECTION-1 — la société n'est listée que si elle est PROPRIÉTAIRE de la parcelle (famille
    # P/X/U/N/B/V, point unique `proprietaire_servi`) : un syndic, un gérant, un preneur ou un
    # emphytéote n'a pas de « succession » qui libère le terrain. Base non basculée : `TRUE`.
    from ..proprietaire_servi import sql_pm_proprietaire
    filtre_forme += " AND " + sql_pm_proprietaire(db, "pm")
    # Filtre « résiduel minimum » : sans seuil, les SDP inconnues (NULL — hors PLU) restent listées
    # (triées en queue) ; avec un seuil, une SDP inconnue ne peut pas le prouver → exclue.
    where = "WHERE 1=1" + filtre_forme + (" AND p.commune = :c" if commune else "")
    # OUTILS-P1-1 (pt 1) — NOM ET ÂGE du dirigeant pris dans la MÊME requête ET le MÊME millésime :
    # l'aîné des personnes physiques du RNE (`pm_dirigeants`, ingestion courante), avec son âge DÉRIVÉ
    # de sa date de naissance. Fini la divergence entre un nom lu « au présent » et un âge figé au
    # Score V : le couple nom/âge décrit la même personne, daté par la même ingestion (bandeau `rne`).
    join_dir = """
        LEFT JOIN LATERAL (
            SELECT candidat.*, true AS present
              FROM (
                SELECT CASE WHEN dd.diffusible IS TRUE THEN
                         NULLIF(trim(coalesce(dd.prenoms,'') || ' ' || coalesce(dd.nom,'')), '')
                       END AS dirigeant_nom,
                       CASE WHEN dd.actif IS NOT FALSE AND dd.diffusible IS TRUE
                              AND dd.date_naissance ~ '^[1-9][0-9]{3}-(0[1-9]|1[0-2])$'
                            THEN extract(year FROM age(current_date, to_date(dd.date_naissance, 'YYYY-MM')))::int
                       END AS age, dd.id
                  FROM pm_dirigeants dd
                 WHERE dd.siren = pm.siren AND dd.type_personne = 'INDIVIDU'
              ) candidat
             ORDER BY (age BETWEEN 18 AND 99) DESC NULLS LAST, age DESC NULLS LAST, id
             LIMIT 1
        ) dir ON true"""
    join_fp = sql_join_forme_precise(db, "pm", "fp")
    base = f"""
        FROM parcel_veille_succession v
        JOIN parcels p ON p.idu = v.parcelle_id
        {join_ext}
        LEFT JOIN parcel_zone_plu z ON z.idu = v.parcelle_id
        JOIN parcelle_personne_morale pm ON pm.idu = v.parcelle_id AND pm.siren = v.siren{join_fp}{join_dir}"""
    # Sans dirigeant direct dans le RNE, le calcul historique peut avoir utilisé
    # un gérant indirect ou Recherche d'entreprises. On date explicitement ce repli.
    # Une ligne directe inexploitable ne réactive pas un ancien âge.
    age_affiche = "(CASE WHEN dir.present THEN dir.age ELSE v.dirigeant_age END)"
    ecart_age = f"((NOT v.sci_dormante) AND {age_affiche} >= 100)"
    eligible = f"(v.sci_dormante OR {age_affiche} BETWEEN :age_min AND 99)"
    params = {"c": commune, "annee": annee,
              "formes": sorted(score_v_constants.VEILLE_SUCCESSION_FORMES),
              "age_min": score_v_constants.VEILLE_SUCCESSION_AGE_MIN}
    n_age_ecarte = db.execute(text(f"""
        SELECT count(*) FILTER (WHERE {ecart_age})
        {base} {where}"""), params).scalar()
    # CORRECTION-3 — toutes les parcelles éligibles, plancher SERVI, tri, filtre, PUIS pagination.
    from ..blocs import sdp_servie
    _el = db.execute(text(
        f"SELECT DISTINCT v.parcelle_id, pm.siren {base} {where} AND {eligible}"), params).all()
    eligibles = sorted({r[0] for r in _el})
    # CORRECTION-5 — état de la société propriétaire (point unique `societe_etat`) : une société
    # RADIÉE encore propriétaire est un signal DISTINCT (succession de la société, pas du dirigeant).
    from .. import societe_etat
    _sir = {}
    for idu_, siren_ in _el:
        _sir.setdefault(idu_, siren_)
    _etats = societe_etat.etat_societe_batch(db, set(_sir.values()))
    _radiee = {i for i, sr in _sir.items() if (_etats.get(sr) or {}).get("etat") == "cessee"}
    pots = _potentiel_par_paquets(db, eligibles)
    servi = {i: sdp_servie(pots.get(i)) for i in eligibles}
    return {"base": base, "where": where, "eligible": eligible, "age_affiche": age_affiche,
            "params": params, "n_age_ecarte": n_age_ecarte, "eligibles": tuple(eligibles),
            "etats": _etats, "radiee": frozenset(_radiee), "pots": pots, "servi": servi}


def _successions_page(db: Session, base, where, eligible, age_affiche, params, page, pots, servi, _etats,
                      *, total: int, n_age_ecarte, n_radiees: int, radiees: bool) -> dict:
    from .. import societe_etat
    rows = db.execute(text(f"""
        SELECT v.parcelle_id AS idu, p.commune AS commune,
               round(p.surface_m2)::int AS surface_m2,
               coalesce(z.zone_lib, z.zone_fam) AS zone, z.zone_fam AS zone_fam,
               CASE WHEN {age_affiche} BETWEEN 18 AND 99 THEN {age_affiche} END AS dirigeant_age, v.sci_dormante,
               CASE WHEN dir.age BETWEEN 18 AND 99 THEN dir.dirigeant_nom END AS dirigeant_nom,
               (dir.present IS NULL AND v.dirigeant_age BETWEEN 18 AND 99) IS TRUE AS age_au_calcul,
               pm.denomination, pm.siren
        {base} {where} AND {eligible} AND v.parcelle_id = ANY(:page)
        ORDER BY v.parcelle_id"""), params).mappings().all()
    _pos = {i: k for k, i in enumerate(page)}
    rows = sorted(rows, key=lambda r: _pos[r["idu"]])
    # DONNEES-1 lot 2.3 — dernier dépôt de comptes par SIREN de la page (batch, table bodacc_depots).
    depots = _depots_par_siren(db, [r["siren"] for r in rows if r["siren"]])
    # OUTILS-P1-1 LOT3b (pt 4) — parcelle À CHEVAL : zone DOMINANTE A/N mais une partie en zone
    # constructible (le résiduel vient de là). On sert alors la COMPOSITION bizone AU FORMAT DE LA FICHE
    # (« A 65 % · Ua 35 % »), calculée en UN SEUL passage géométrique sur les seules lignes A/N de la page
    # (spatial_layers plu_gpu_zone, MÊME source que la fiche `zone_dominante`). À cheval ssi aucune zone
    # n'atteint SEUIL_A_CHEVAL_PCT (90 %) de la surface — sinon la dominante résume la parcelle (fiche).
    parts_lib = _successions_zones_a_cheval(db, [r["idu"] for r in rows
                                                 if (r["zone_fam"] or "") in ("A", "N")])
    items = []
    for r in rows:
        d_ = dict(r)
        d_["sci_dormante"] = bool(r["sci_dormante"])
        _p = pots.get(r["idu"]) or {}
        d_["sdp_residuelle_m2"] = servi.get(r["idu"])          # CORRECTION-3 — valeur de la fiche
        d_["rien_a_batir"] = bool(_p.get("rien_a_batir"))
        d_["potentiel_libelle"] = _p.get("libelle")
        d_["societe_etat"] = societe_etat.resume(_etats.get(r["siren"])) if r["siren"] else None
        d_["zone_parts_libelle"] = parts_lib.get(r["idu"])   # bizone « A 65 % · Ua 35 % » ou None
        d_.pop("zone_fam", None)
        d_["proprio"] = _solaire_proprio(r)   # MÊME règle privacy que Solaire/Assemblage
        # Signal « dépôt de comptes » du propriétaire PM (public) : renforce le radar succession
        # (une SCI sans dépôt récent = en sommeil). None (pas de clé) = aucun dépôt publié.
        d_["depot_comptes"] = depots.get(r["siren"]) if r["siren"] else None
        # L'âge EXACT du dirigeant est servi (annule CORRECTIFS-1 C5 : plus de tranche).
        d_.pop("denomination", None); d_.pop("siren", None)
        items.append(d_)
    # Millésime du SIGNAL = date du calcul Score V (globale — la table est un snapshot mono-run) ;
    # il est servi même quand le filtre rend 0 ligne (l'état vide honnête le cite).
    maj = db.execute(text(
        "SELECT to_char(max(computed_at), 'DD/MM/YYYY') FROM parcel_veille_succession")).scalar()
    rne = db.execute(text(
        "SELECT to_char(max(ingested_at), 'DD/MM/YYYY') FROM pm_dirigeants")).scalar()
    return {"total": total, "n": len(items), "items": items,
            "n_age_ecarte": n_age_ecarte,   # OUTILS-P1-1 (pt 1) — parcelles sorties (âge ≥ 100 ans)
            "n_societes_radiees": n_radiees,   # CORRECTION-5 — lignes dont la société est radiée
            "filtre_radiees": bool(radiees),
            "maj": maj, "rne_sync": rne,
            "source": "RNE INPI (dirigeants) · Recherche d'entreprises (DINUM) · fichiers PM DGFiP",
            "avertissement": ("Ces indices sur la société propriétaire ne permettent de confirmer "
                              "ni une succession ni une échéance de transmission.")}


# ── OUTILS-MUSCLER-3 — outil « Blocs fonciers ». Sert la table `parcel_blocs` (bâtie par le batch
# `labuse blocs-build`) : les assiettes CONTIGUËS d'un même propriétaire personne morale (SIREN),
# sur toute l'île. Uniquement des PM (le propriétaire est NOMMÉ par construction) ; les particuliers
# sont hors périmètre (pas d'identité stable). Aucun calcul métier ici : le batch a tout produit.

@router.get("/blocs")
def blocs_liste(commune: str | None = None,
                siren: str | None = Query(None, description="Restreindre aux blocs d'UN propriétaire (SIREN)"),
                surface_min: int = Query(0, ge=0),
                sdp_min: int = Query(0, ge=0),
                n_min: int = Query(2, ge=2),
                inclure_publics: bool = Query(False),
                limit: int = Query(200, ge=1, le=500), offset: int = Query(0, ge=0),
                db: Session = Depends(get_db)) -> dict:
    """Blocs triés par SDP résiduelle agrégée décroissante (Estimé — somme des résiduels servis).
    Surface/zonage/communes Sourcés (cadastre, PLU). Filtres à paliers (surface totale, résiduel,
    nombre de parcelles). Les propriétaires de droit public (commune, État, collectivité, EPF/EP,
    SEM — classés par la catégorie juridique de la source, `classify_dgfip`, jamais une liste en dur)
    sont ÉCARTÉS par défaut ; `inclure_publics=true` les rétablit. Le bandeau dit combien sont écartés."""
    # ROBUSTESSE — appels EN DIRECT (tests) où le défaut `Query()` n'est pas résolu : on retombe sur None.
    siren = siren if isinstance(siren, str) else None
    if not db.execute(text("SELECT to_regclass('parcel_blocs') IS NOT NULL")).scalar():
        raise HTTPException(503, "blocs non calculés (table absente — lancer `labuse blocs-build`).")
    where = ("WHERE n_parcelles >= :nmin"
             + (" AND :c = ANY(communes)" if commune else "")
             # SCAN-FIX-2 (M4) — le paramètre `siren` était IGNORÉ (absent de la signature) : il filtre
             # désormais réellement les blocs du propriétaire (9 chiffres, même SIREN que Scan patrimoine).
             + (" AND siren = :siren" if siren else "")
             + (" AND surface_totale_m2 >= :surfmin" if surface_min else "")
             + (" AND sdp_residuelle_m2 >= :sdpmin" if sdp_min else ""))
    params = {"nmin": n_min, "c": commune, "siren": (siren or "").strip()[:9],
              "surfmin": surface_min, "sdpmin": sdp_min}
    where_f = where + ("" if inclure_publics else " AND is_public = false")
    total = int(db.execute(text(f"SELECT count(*) FROM parcel_blocs {where_f}"), params).scalar() or 0)
    # Combien de blocs publics correspondraient aux mêmes filtres (le bandeau dit combien sont écartés).
    n_publics = int(db.execute(text(
        f"SELECT count(*) FROM parcel_blocs {where} AND is_public = true"), params).scalar() or 0)
    rows = db.execute(text(f"""
        SELECT b.id AS bloc_id, b.siren, b.denomination, b.n_parcelles, b.surface_totale_m2,
               b.communes, CASE WHEN b.sdp_couverture > 0 THEN b.sdp_residuelle_m2 END AS sdp_residuelle_m2, b.sdp_couverture, b.zonages, b.is_public,
               (SELECT min(m.idu) FROM parcel_bloc_membres m WHERE m.bloc_id = b.id) AS idu_repr,
               -- RETOUCHES-1129 (D n° 68) — nombre de parcelles par zone (zone majoritaire de chacune, même
               -- lecture que `zonages` : recalcul des 11 181 blocs = 0 écart). Les puces le montrent.
               (SELECT json_object_agg(t.z, t.n) FROM (
                   SELECT coalesce(z.zone_lib, z.zone_fam)::text AS z, count(*) AS n
                   FROM parcel_bloc_membres m JOIN parcel_zone_plu z ON z.idu = m.idu
                   WHERE m.bloc_id = b.id AND coalesce(z.zone_lib, z.zone_fam) IS NOT NULL GROUP BY 1) t) AS zonages_n
        FROM parcel_blocs b {where_f}
        ORDER BY sdp_residuelle_m2 DESC NULLS LAST, b.id
        LIMIT :lim OFFSET :off"""),
        {**params, "lim": limit, "off": offset}).mappings().all()
    items = [dict(r) for r in rows]
    # CORRECTION-5 — état de la société TÊTE de bloc (point unique `societe_etat`) : badge « radiée le … ».
    from .. import societe_etat
    _et = societe_etat.etat_societe_batch(db, {it.get("siren") for it in items})
    for it in items:
        it["societe_etat"] = societe_etat.resume(_et.get(it.get("siren"))) if it.get("siren") else None
    # Bandeau : source + millésime des propriétaires PM (jamais en dur) + date du calcul du batch.
    millesime = db.execute(text(
        "SELECT max(millesime) FROM parcelle_personne_morale WHERE millesime IS NOT NULL")).scalar()
    maj = db.execute(text("SELECT to_char(max(built_at), 'DD/MM/YYYY') FROM parcel_blocs")).scalar()
    return {"total": total, "n": len(items), "items": items,
            "n_publics": n_publics, "inclure_publics": inclure_publics,
            "maj": maj, "millesime": millesime,
            "source": "Fichiers des personnes morales (DGFiP) · contiguïté cadastrale (PostGIS)",
            "avertissement": ("Parcelles reliées à 0,5 m ou moins et rattachées au même titulaire DGFiP, "
                              "y compris par un coin. Uniquement des personnes morales : les "
                              "particuliers n'ont pas d'identité stable d'une parcelle à l'autre. Les "
                              "propriétaires publics et parapublics (SEM, bailleurs sociaux) sont écartés par défaut. "
                              "Seuls les titulaires PROPRIÉTAIRES au fichier DGFiP forment un bloc (un gérant, un "
                              "syndic ou un emphytéote n'en forme pas). La SDP résiduelle "
                              "est Estimée (enveloppe de la fiche), sommée sur le bloc.")}


@router.get("/blocs/{bloc_id}")
def bloc_detail(bloc_id: int, db: Session = Depends(get_db)) -> dict:
    """Le détail d'un bloc : ses parcelles (IDU, surface, commune, zone, résiduel). Les IDU servent
    aussi à dessiner l'emprise du bloc sur la carte (mise en surbrillance, mécanisme moduleMap)."""
    if not db.execute(text("SELECT to_regclass('parcel_blocs') IS NOT NULL")).scalar():
        raise HTTPException(503, "blocs non calculés (table absente).")
    head = db.execute(text(
        "SELECT id AS bloc_id, siren, denomination, n_parcelles, surface_totale_m2, communes, "
        "CASE WHEN sdp_couverture > 0 THEN sdp_residuelle_m2 END AS sdp_residuelle_m2, "
        "sdp_couverture, zonages FROM parcel_blocs WHERE id = :id"),
        {"id": bloc_id}).mappings().first()
    if head is None:
        raise HTTPException(404, "bloc introuvable.")
    membres = db.execute(text(
        "SELECT idu, surface_m2, commune, zone, sdp_residuelle_m2 FROM parcel_bloc_membres "
        "WHERE bloc_id = :id ORDER BY sdp_residuelle_m2 DESC NULLS LAST, idu"),
        {"id": bloc_id}).mappings().all()
    return {**dict(head), "membres": [dict(m) for m in membres]}


# RETOURS-11F M12 — bande de CONFIANCE par piscine. La détection retient déjà juge FLAIR ≥ 0,30 ×
# probe ≥ 0,50, mais `piscine_confiance` va de 0,44 à 1,0 (mesuré). On sert « haute » (≥ 0,80,
# 7 821 piscines) par défaut ; la bascule « inclure les incertaines » ajoute la bande « moyenne »
# (0,50–0,80, 476) et le reliquat (< 0,50, 2). Sous 0,80, on ne compte pas d'office : Vic a vu ~1 faux
# sur 4, mieux vaut sous-lister que sur-affirmer.
SEUIL_PISCINE_HAUTE = 0.80


def _piscine_conf_filtre(inclure_incertaines: bool) -> str:
    return "" if inclure_incertaines else " AND coalesce(e.piscine_confiance, 0) >= :cmin"


@router.get("/prospection-piscines")
def prospection_piscines(commune: str | None = None,
                         bati: str = "tous",   # tous | oui | non
                         piscine_surf_min: int = 0,   # surface piscine ≥ (m²) — même filtre que la liste
                         inclure_incertaines: bool = False,   # M12 — bascule confiance
                         db: Session = Depends(get_db)):
    """Mode Piscines (pisciniste) — AGRÉGATS de la détection piscines gelée (parcel_equipements) :
    compteur île + par commune (décroissant). Aucun recalcul : une requête d'agrégat (mandat SOLAIRE,
    garde-fou « requêtes d'agrégats uniquement »). Le « bâti » = présence d'emprise bâtie (cf. compte_piscines).
    `piscine_surf_min` aligne le compteur sur le même filtre de surface que le listing.
    RETOURS-11F M12 : par défaut seule la CONFIANCE HAUTE (≥ 0,80) est comptée ; `inclure_incertaines`
    ajoute les bandes moyenne/basse. Les parcelles signalées « pas une piscine » sont TOUJOURS exclues."""
    if not db.execute(text("SELECT to_regclass('piscines') IS NOT NULL")).scalar():
        raise HTTPException(503, "source piscines indisponible (lancer `labuse piscines-build`).")
    from ..ingestion.ortho_equipements import ensure_corrections
    ensure_corrections(db)   # idempotent — la table existe avant le NOT EXISTS
    # PISCINES-2 — total + par-commune sur la source UNIQUE `piscines` (moteur nommé n_piscines).
    from ..registre.moteurs.commune import compte_piscines
    agregats = compte_piscines(db, commune, bati, piscine_surf_min, inclure_incertaines)
    total, communes = agregats["total"], agregats["communes"]
    maj = db.execute(text("SELECT to_char(max(built_at), 'YYYY-MM-DD') AS maj FROM piscines")).scalar()
    # PISCINES-2 — bandes par STATUT (informatif, corrections exclues) : combien de piscines `servie`
    # (défaut) et combien la bascule « à confirmer » ajouterait. La règle statut vient de la précision
    # mesurée par classe (cf. docs/audit-2026-09/piscines-2/).
    # CORRECTION-3 LOT 1 — les deux nombres viennent du POINT UNIQUE `piscines_servies` (île entière,
    # corrections exclues) et sont servis À PART, jamais fondus en un seul compteur.
    from .. import piscines_servies
    deux = piscines_servies.comptes(db, None)
    bandes = {"haute": deux["confirmees"], "incertaines": deux["a_confirmer"]}
    n_corrigees = int(db.execute(text("SELECT count(*) FROM piscine_corrections")).scalar() or 0)
    return {"total": total, "communes": [dict(c) for c in communes],
            "confirmees": deux["confirmees"], "a_confirmer": deux["a_confirmer"],
            "confiance": {"haute": int(bandes.get("haute") or 0),
                          "incertaines": int(bandes.get("incertaines") or 0),
                          "seuil_haute": SEUIL_PISCINE_HAUTE, "inclure_incertaines": inclure_incertaines},
            "corrigees": n_corrigees,   # « pas une piscine » signalées par un humain, exclues du service
            "source": "Source unique fusionnée FLAIR ∪ CoSIA (BD ORTHO / CoSIA 20 cm 2025, IGN), "
                      "dédoublonnée à 5 m ; statut `servie` (précision mesurée ≥ 85 %) par défaut, "
                      "« à confirmer » (précision mesurée 30–60 %) sur bascule ; à vérifier sur site",  # CHASSE-FIX-1 (C20)
            "maj": maj or "—"}


@router.get("/prospection-piscines/points")
def prospection_piscines_points(commune: str | None = None, bati: str = "tous",
                                piscine_surf_min: int = 0, inclure_incertaines: bool = False,
                                db: Session = Depends(get_db)):
    """LOT8b (OUTILS-FINALE) — TOUTES les piscines de l'île (ou de la commune) en marqueurs, pour
    « 💧 Voir sur la carte » : centroïdes des parcelles à piscine (kind='piscine'), servis en GeoJSON.
    Aucun plafond de listing (l'écran cap à 500, la carte doit TOUT montrer). Agrégat lecture seule.
    RETOURS-11F M12 : chaque point porte sa bande de confiance (haute/moyenne/basse) ; défaut = haute
    seule ; corrigées « pas une piscine » toujours exclues."""
    if not db.execute(text("SELECT to_regclass('piscines') IS NOT NULL")).scalar():
        raise HTTPException(503, "source piscines indisponible (lancer `labuse piscines-build`).")
    from ..ingestion.ortho_equipements import ensure_corrections
    ensure_corrections(db)
    # PISCINES-2 — la couche carte = la source unique, statut `servie` (défaut) ou +`a_confirmer`.
    statuts = "('servie','a_confirmer')" if inclure_incertaines else "('servie')"
    surf_cond = " AND pi.surface_m2 >= :psmin" if piscine_surf_min else ""
    corr_cond = " AND NOT EXISTS (SELECT 1 FROM piscine_corrections pc WHERE pc.idu = pi.idu)"
    # ORF-14 (FIX-ORFEVRE-1) — une détection HORS parcelle (idu NULL : voirie/limite, le rattachement
    # spatial a tranché) n'est pas servable : introuvable depuis une fiche. Exclue, comme /liste.
    where = (f"WHERE pi.statut IN {statuts} AND pi.idu IS NOT NULL" + surf_cond + corr_cond
             + (" AND pi.commune = :c" if commune else ""))
    rows = db.execute(text(
        f"""SELECT pi.idu, pi.commune, round(pi.surface_m2::numeric, 0) AS m2, pi.source, pi.statut,
                   ST_X(pi.geom) AS lon, ST_Y(pi.geom) AS lat
            FROM piscines pi {where} AND pi.geom IS NOT NULL"""),
        {"c": commune, "psmin": piscine_surf_min}).mappings().all()
    return {"type": "FeatureCollection", "features": [
        {"type": "Feature", "geometry": {"type": "Point", "coordinates": [float(r["lon"]), float(r["lat"])]},
         "properties": {"kind": "piscine", "idu": r["idu"], "commune": r["commune"],
                        "piscine_m2": float(r["m2"]) if r["m2"] is not None else None,
                        "source": r["source"],
                        "bande": "haute" if r["statut"] == "servie" else "moyenne"}}
        for r in rows]}


@router.get("/prospection-piscines/parcelles")
def prospection_piscines_parcelles(commune: str | None = None,
                                   statut: str = "servie",   # servie | a_confirmer | tous
                                   piscine_surf_min: int = 0,
                                   db: Session = Depends(get_db)):
    """RECETTE-1 H13.3 — la carte du pisciniste montre des PARCELLES COLORÉES (plus des points/centroïdes).
    Le POLYGONE de chaque parcelle à piscine du périmètre, en GeoJSON, porte son `statut` (servie /
    a_confirmer) pour que la carte distingue « confirmées » (menthe) de « à confirmer » (ambre).
    Géométrie simplifiée (~2 m) pour alléger le transfert ; lecture seule de la source gelée `piscines`
    jointe à `parcels` (aucun recalcul). Corrections « pas une piscine » exclues, comme /points et /liste.
    Le périmètre entier est servi (pas de plafond) — Saint-Paul ≈ 0,4 Mo, toute l'île ≈ 2,3 Mo."""
    if not db.execute(text("SELECT to_regclass('piscines') IS NOT NULL")).scalar():
        raise HTTPException(503, "source piscines indisponible (lancer `labuse piscines-build`).")
    from ..ingestion.ortho_equipements import ensure_corrections
    ensure_corrections(db)
    # Même sélection de statut que la liste : servie (défaut) · a_confirmer · tous (les deux, colorés).
    from .. import piscines_servies
    statuts = piscines_servies.sql_statuts(statut)   # CORRECTION-3 — point unique
    surf_cond = " AND pi.surface_m2 >= :psmin" if piscine_surf_min else ""
    corr_cond = " AND NOT EXISTS (SELECT 1 FROM piscine_corrections pc WHERE pc.idu = pi.idu)"
    # ORF-14 — hors parcelle (idu NULL) exclu du service, comme /points et /liste.
    where = (f"WHERE pi.statut IN {statuts} AND pi.idu IS NOT NULL" + surf_cond + corr_cond
             + (" AND pi.commune = :c" if commune else ""))
    # RECETTE-2 (D14d, Vic 05/10) — on ne PEINT PLUS la parcelle entière : une GOUTTE au centroïde de
    # CHAQUE piscine (kind='piscine' → symbole goutte de MapView). La couche fill/line (kind=
    # 'piscine-parcelle') ne matche alors plus rien, aucune parcelle teintée. Statut conservé pour la
    # bande (servie = haute / à confirmer = moyenne), lecture seule de `piscines` (aucun recalcul).
    rows = db.execute(text(
        f"""SELECT pi.idu, pi.commune, pi.source, pi.statut,
                   round(pi.surface_m2::numeric, 0) AS m2, ST_X(pi.geom) AS lon, ST_Y(pi.geom) AS lat
            FROM piscines pi {where} AND pi.geom IS NOT NULL"""),
        {"c": commune, "psmin": piscine_surf_min}).mappings().all()
    return {"type": "FeatureCollection", "features": [
        {"type": "Feature", "geometry": {"type": "Point", "coordinates": [float(r["lon"]), float(r["lat"])]},
         "properties": {"kind": "piscine", "idu": r["idu"], "commune": r["commune"],
                        "piscine_m2": float(r["m2"]) if r["m2"] is not None else None,
                        "source": r["source"], "statut": r["statut"],
                        "bande": "haute" if r["statut"] == "servie" else "moyenne"}}
        for r in rows]}


@router.get("/prospection-piscines/liste")
def prospection_piscines_liste(commune: str | None = None,
                               statut: str = "servie",   # servie | a_confirmer | tous (les deux)
                               surf_min: int = 0,
                               proprio: str = "tous",   # tous | pm | pp
                               limit: int = 50,   # RECETTE-1 H13.2 — pagination serveur par 50 (plus de cap 1000)
                               offset: int = 0,
                               db: Session = Depends(get_db)):
    """PISCINES-2 (A.3) — LISTE pisciniste : parcelle · commune · surface bassin · source · statut ·
    propriétaire (PM nommée + SIREN / particulier non nommé). Source unique `piscines`. Aucune colonne
    « potentiel solaire » (hors sujet). Corrections « pas une piscine » exclues.
    RECETTE-1 H13.2 — pagination SERVEUR par 50 (`limit`/`offset`) : le plafond unique de 1000 est levé ;
    la carte (/points) montre tout le périmètre, la liste défile page par page."""
    if not db.execute(text("SELECT to_regclass('piscines') IS NOT NULL")).scalar():
        raise HTTPException(503, "source piscines indisponible (lancer `labuse piscines-build`).")
    from ..ingestion.ortho_equipements import ensure_corrections
    ensure_corrections(db)
    from .. import piscines_servies
    statuts = piscines_servies.sql_statuts(statut)   # CORRECTION-3 — point unique
    surf_cond = " AND pi.surface_m2 >= :smin" if surf_min else ""
    prop_cond = " AND pm.idu IS NOT NULL" if proprio == "pm" \
        else " AND pm.idu IS NULL" if proprio == "pp" else ""
    where = (f"WHERE pi.statut IN {statuts} AND pi.idu IS NOT NULL" + surf_cond + prop_cond
             + " AND NOT EXISTS (SELECT 1 FROM piscine_corrections pc WHERE pc.idu = pi.idu)"
             + (" AND pi.commune = :c" if commune else ""))
    base = ("FROM piscines pi LEFT JOIN parcelle_personne_morale pm ON pm.idu = pi.idu AND "
            + _pm_proprio(db) + " " + where)   # CORRECTION-1 — propriétaire PM seulement
    total = int(db.execute(text(f"SELECT count(*) {base}"), {"c": commune, "smin": surf_min}).scalar() or 0)
    # RECETTE-1 H13.2 — pagination serveur par 50 (bornée [1,200] pour ne pas resservir 1000 d'un coup).
    # RECETTE-1 H13.3 — tri « commune puis SECTION » (idu[8:10]) puis surface.
    lim = max(1, min(int(limit), 200))
    off = max(0, int(offset))
    rows = db.execute(text(
        f"""SELECT pi.idu, pi.commune, round(pi.surface_m2)::int AS surface_m2, pi.source, pi.statut,
                   pm.denomination, pm.siren
            {base}
            ORDER BY pi.commune, substring(pi.idu, 9, 2), pi.surface_m2 DESC NULLS LAST, pi.idu
            LIMIT :lim OFFSET :off"""),
        {"c": commune, "smin": surf_min, "lim": lim, "off": off}).mappings().all()
    items = []
    for r in rows:
        d = dict(r)
        d["proprio"] = _solaire_proprio(r)   # PM nommée (dénomination + SIREN) / particulier non nommé
        d.pop("denomination", None); d.pop("siren", None)
        items.append(d)
    maj = db.execute(text("SELECT to_char(max(built_at), 'YYYY-MM-DD') FROM piscines")).scalar()
    return {"total": total, "n": len(items), "limit": lim, "offset": off,
            "a_suite": off + len(items) < total,   # reste-t-il une page ?
            "items": items, "maj": maj or "—",
            "source": "Source unique FLAIR ∪ CoSIA dédoublonnée (IGN 20 cm 2025) · propriétaire DGFiP"}


class PasUnePiscineIn(BaseModel):
    idu: str
    motif: str | None = None


@router.post("/prospection-piscines/pas-une-piscine")
def piscine_pas_une(body: PasUnePiscineIn, request: Request, db: Session = Depends(get_db)):
    """RETOURS-11F M12 — « pas une piscine » : un signal HUMAIN qui retire la parcelle du service
    (compteur, carte) DÈS maintenant et sera repris au prochain calcul de détection. Idempotent
    (ON CONFLICT). Trace le compte émetteur (audit) ; l'exclusion est GLOBALE (qualité de donnée)."""
    # NU4-FIX-1 (A/M3) — GATE ADMIN : l'exclusion est GLOBALE et cross-tenant (ON CONFLICT sur
    # `idu` SEUL, compte_id = simple trace). Un signal de qualité de donnée qui retire une parcelle
    # du service pour TOUS est une décision opérateur — pas un client non-admin avec un idu arbitraire.
    from .auth import exiger_admin
    exiger_admin(request)
    from ..ingestion.ortho_equipements import ensure_corrections
    ensure_corrections(db)
    compte_id = getattr(getattr(request, "state", None), "compte_id", None)
    db.execute(text(
        "INSERT INTO piscine_corrections (idu, motif, compte_id) VALUES (:i, :m, :c) "
        "ON CONFLICT (idu) DO UPDATE SET motif = EXCLUDED.motif, created_at = now()"),
        {"i": body.idu, "m": body.motif, "c": compte_id})
    db.commit()
    n = int(db.execute(text("SELECT count(*) FROM piscine_corrections")).scalar() or 0)
    return {"ok": True, "idu": body.idu, "corrigees_total": n}


# ───────────────────────── M05 — VÉLOCITÉ ADMIN (SUPPRIMÉ) ─────────────────────────
# OUTIL-PERMIS-FIX-6 (Point 2) — l'endpoint GET /modules/velocite est SUPPRIMÉ : le délai d'instruction
# par commune (médiane dépôt→autorisation) n'a jamais été mesuré (dépôt daté à l'ANNÉE, AN_DEPOT), et
# « on ne montre pas un délai faux » (Vic). Il n'avait plus AUCUN lecteur après OUTIL-PERMIS-FIX-5
# (composant front M05 + helper modVelocite supprimés, outil Copilote delais_instruction retiré) :
# ni écran, ni PDF, ni Copilote, ni robinet. Rien à rediriger. La table `m10_permit_delais` reste (elle
# alimente, EN INTERNE, l'axe du score composite des Communes — cf. commune.indicateurs_communes).


# ───────────────────────── M07 — FONCIER FANTÔME ─────────────────────────
# ⚠️ DORMANT (M137-N, 20/08/2026) — l'outil « Foncier fantôme » (front M07) est RETIRÉ du produit :
# nom non fidèle au contenu (74 % successions et structures collectives, pas des sociétés fantômes),
# levier « dirigeant inactif » à 0. Cet endpoint RESTE servi (aucun autre consommateur mesuré : ni
# partners, ni PDF, ni Copilote — le concept-route a été retiré) + testé. Signal succession → facette.
@router.get("/fantome")
def fantome(commune: str | None = None, limit: int = 300, offset: int = Query(0, ge=0),  # GB-029
            db: Session = Depends(get_db)) -> dict:
    limit = max(1, min(limit, 600))  # « voir plus » pagine par offset
    rows = db.execute(text("""
        SELECT p.idu, round(p.surface_m2) AS surface_m2, s2.tier AS statut,
               pm.siren, pm.denomination,
               s2.tier AS tier_v2, s2.rang AS rang_v2,
               (d.status IN ('exclue', 'faux_positif_probable')) AS etage0,
               NOT EXISTS (SELECT 1 FROM pm_dirigeants dg WHERE dg.siren = pm.siren) AS inpi_introuvable,
               EXISTS (SELECT 1 FROM pm_dirigeants dg WHERE dg.siren = pm.siren AND dg.actif = false) AS dirigeant_inactif
        -- carte pilotée par IDU (module-hl), pas par géométrie : ST_AsGeoJSON retiré (payload/latence)
        FROM parcels p
        JOIN dryrun_parcel_evaluations d ON d.parcel_id = p.id AND d.run_label = :run
        LEFT JOIN parcel_p_score_v2 s2 ON s2.parcelle_id = p.idu AND s2.run_id = :v2run
        JOIN parcelle_personne_morale pm ON pm.idu = p.idu AND """ + _pm_proprio(db) + """
        -- M137-L : « constructible » = la parcelle PASSE LA CASCADE (tier v2 hors étage 0), la
        -- définition qui fait foi depuis M129. Remplace le vestige matrice `d.q_score >= 50` (q_score
        -- NULL sur le run servi q_v10_m129 → l'outil renvoyait 0 — cf. PDF M136 / tuiles M137-D).
        WHERE (CAST(:c AS text) IS NULL OR p.commune = :c)
          AND s2.tier IS NOT NULL AND NOT (d.status IN ('exclue', 'faux_positif_probable'))
          AND pm.groupe NOT IN (1, 2, 3, 4, 9)
          AND pm.siren IS NOT NULL
          AND (NOT EXISTS (SELECT 1 FROM pm_dirigeants dg WHERE dg.siren = pm.siren)
               OR EXISTS (SELECT 1 FROM pm_dirigeants dg WHERE dg.siren = pm.siren AND dg.actif = false))
        ORDER BY s2.rang ASC NULLS LAST LIMIT :lim OFFSET :off"""),
        {"c": commune, "run": runs.cascade(), "v2run": _v2run(db), "lim": limit, "off": offset}).mappings().all()
    true_total = int(db.execute(text(
        """SELECT count(*) FROM parcels p
           JOIN dryrun_parcel_evaluations d ON d.parcel_id = p.id AND d.run_label = :run
           LEFT JOIN parcel_p_score_v2 s2 ON s2.parcelle_id = p.idu AND s2.run_id = :v2run
           JOIN parcelle_personne_morale pm ON pm.idu = p.idu AND """ + _pm_proprio(db) + """
           WHERE (CAST(:c AS text) IS NULL OR p.commune = :c)
             AND s2.tier IS NOT NULL AND NOT (d.status IN ('exclue', 'faux_positif_probable'))
             AND pm.groupe NOT IN (1, 2, 3, 4, 9) AND pm.siren IS NOT NULL
             AND (NOT EXISTS (SELECT 1 FROM pm_dirigeants dg WHERE dg.siren = pm.siren)
                  OR EXISTS (SELECT 1 FROM pm_dirigeants dg WHERE dg.siren = pm.siren AND dg.actif = false))"""),
        {"c": commune, "run": runs.cascade(), "v2run": _v2run(db)}).scalar() or 0)
    return {"total": true_total, "affiches": offset + len(rows),
            "has_more": offset + len(rows) < true_total, "items": [{
        **{k: r[k] for k in ("idu", "surface_m2", "statut", "siren", "denomination")},
        "tier_v2": r["tier_v2"], "rang_v2": r["rang_v2"], "etage0": bool(r["etage0"]),
        "verrou": "société introuvable au registre" if r["inpi_introuvable"] else "dirigeant inactif (registre des entreprises)",
        "levier": "notaire / recherche du représentant" if r["inpi_introuvable"] else "rachat de parts / contact liquidateur",
    } for r in rows]}


# ───────────────────────── M06 — MODE BAILLEUR ─────────────────────────
# ⚠️ DORMANT (M137-N, 20/08/2026) — l'outil « Mode bailleur » (front M06) est RETIRÉ du produit.
# L'endpoint /modules/bailleur RESTE servi (aucun autre consommateur mesuré : ni partners, ni PDF, ni
# Copilote — le concept-route a été retiré) + testé.
def _sru_bloc(db: Session, commune: str) -> dict | None:
    """Contexte SRU d'une commune (données réelles commune_contexte_sru) : statut + déficit LLS
    DÉRIVÉ des chiffres sourcés (nb_lls, taux, objectif) — jamais inventé. None si pas de donnée."""
    r = db.execute(text(
        "SELECT statut, taux_lls, objectif_pct, prelevement_eur, millesime, "
        "(detail->>'nb_lls')::float AS nb_lls FROM commune_contexte_sru WHERE commune = :c"),
        {"c": commune}).mappings().first()
    if not r:
        return None
    nb_lls, taux, obj = r["nb_lls"], (float(r["taux_lls"]) if r["taux_lls"] is not None else None), \
        (float(r["objectif_pct"]) if r["objectif_pct"] is not None else None)
    deficit = None
    if nb_lls and taux and obj and obj > taux:
        # unités LLS manquantes pour atteindre l'objectif : nb_lls × (objectif − taux) / taux
        deficit = round(float(nb_lls) * (obj - taux) / taux)
    return {"statut": r["statut"], "taux_lls": taux, "objectif_pct": obj,
            "deficit_logements": deficit,
            "prelevement_eur": float(r["prelevement_eur"]) if r["prelevement_eur"] is not None else None,
            "millesime": r["millesime"]}


@router.get("/bailleur")
def bailleur(commune: str = Query(..., min_length=1), db: Session = Depends(get_db)) -> dict:
    # GB-030 — l'endpoint (DORMANT) faisait un JOIN SPATIAL ÎLE-ENTIÈRE (`ST_Intersects` sur les 431k
    # parcelles × QPV) quand `commune` était absente → ~3 min de silence. `commune` devient OBLIGATOIRE
    # (422 si absente) : le scan est BORNÉ à une commune (1-8 s), plus jamais le balayage insulaire.
    rows = db.execute(text("""
        SELECT p.idu, p.commune, round(p.surface_m2) AS surface_m2, s2.tier AS statut,
               d.q_score, d.a_score, r.sdp_residuelle_m2,
               s2.tier AS tier_v2, s2.rang AS rang_v2,
               (d.status IN ('exclue', 'faux_positif_probable')) AS etage0, cs.statut AS sru_statut,
               ST_AsGeoJSON(ST_Transform(p.geom_2975, 4326)) AS g
        FROM parcels p
        JOIN dryrun_parcel_evaluations d ON d.parcel_id = p.id AND d.run_label = :run
        LEFT JOIN parcel_p_score_v2 s2 ON s2.parcelle_id = p.idu AND s2.run_id = :v2run
        JOIN spatial_layers q ON q.kind = 'qpv' AND ST_Intersects(p.geom_2975, q.geom_2975)
        LEFT JOIN parcel_residuel r ON r.parcel_id = p.id
        LEFT JOIN commune_contexte_sru cs ON cs.commune = p.commune
        WHERE (CAST(:c AS text) IS NULL OR p.commune = :c) AND s2.tier IN ('brulante', 'chaude', 'reserve_fonciere', 'a_creuser', 'priorite', 'a_suivre', 'sans_signal')
        ORDER BY (cs.statut = 'carencee') DESC NULLS LAST, COALESCE(r.sdp_residuelle_m2, 0) DESC LIMIT 500"""),
        {"c": commune, "run": runs.cascade(), "v2run": _v2run(db)}).mappings().all()
    true_total = len(rows) if len(rows) < 500 else int(db.execute(text(
        """SELECT count(*) FROM parcels p
           JOIN dryrun_parcel_evaluations d ON d.parcel_id = p.id AND d.run_label = :run
           LEFT JOIN parcel_p_score_v2 s2 ON s2.parcelle_id = p.idu AND s2.run_id = :v2run
           WHERE (CAST(:c AS text) IS NULL OR p.commune = :c)
             AND s2.tier IN ('brulante', 'chaude', 'reserve_fonciere', 'a_creuser', 'priorite', 'a_suivre', 'sans_signal')
             AND EXISTS (SELECT 1 FROM spatial_layers q WHERE q.kind = 'qpv'
                         AND ST_Intersects(p.geom_2975, q.geom_2975))"""),
        {"c": commune, "run": runs.cascade(), "v2run": _v2run(db)}).scalar() or 0)
    sru = _sru_bloc(db, commune) if commune else None
    n_carencees = len({r["commune"] for r in rows if r["sru_statut"] == "carencee"}) if not commune else None
    return {"total": true_total, "affiches": len(rows), "sru": sru, "n_communes_carencees": n_carencees,
            "lecture_lls": ("QPV : TVA 2,1 % (au lieu de 8,5 % DOM), abattement TFPB 30 %, "
                            "éligibilité LLS/LLTS renforcée — bilan bailleur à instruire au cas par cas."),
            "items": [{**{k: r[k] for k in ("idu", "commune", "surface_m2", "statut", "q_score", "a_score")},
                       "carencee": r["sru_statut"] == "carencee",
                       "tier_v2": r["tier_v2"], "rang_v2": r["rang_v2"], "etage0": bool(r["etage0"]),
                       "sdp": r["sdp_residuelle_m2"], "geom": json.loads(r["g"])} for r in rows]}


# ───────────────────────── M09 — COURRIER PROPRIÉTAIRE ─────────────────────────

class CourriersIn(BaseModel):
    idus: list[str]
    # COURRIER-2 Lot 3 — `contexte` LEGACY (standard/indivision/succession) : IGNORÉ. L'ouverture (A→E)
    # est désormais choisie sur les FAITS de la parcelle par le composeur unique (courrier_compose).
    contexte: str = "standard"


@router.post("/courriers")
def courriers(body: CourriersIn, request: Request, db: Session = Depends(get_db)) -> dict:
    """COURRIER-2 Lot 3 — plus de gabarit `.format()` : chaque courrier est COMPOSÉ par le composeur
    unique (recto A→E + verso), le même que le PDF et l'aperçu. Aucun placeholder {…}, aucune
    affirmation de potentiel/valeur, jamais un particulier nommé."""
    from .. import courrier_adressage as ca, courrier_compose as cc
    from .courrier import _marque_du_compte
    marque = _marque_du_compte(db, request)
    out = []
    for idu in body.idus[:100]:
        res = ca.resoudre_destinataire(db, idu)
        if res.get("motif") == ca.MOTIF_INCONNUE:
            out.append({"idu": idu, "erreur": "parcelle inconnue"})
            continue
        comp = cc.composer(db, idu, resolution=res, marque=marque)
        out.append({"idu": idu, "texte": comp["recto"], "verso": comp["verso"],
                    "ouverture": comp["ouverture"], "bloque": res["bloque"], "motif": res.get("motif")})
    return {"n": len(out), "courriers": out,
            "rappel_identite": ("Adressage résolu (à l'occupant / siège social) — aucune donnée nominative "
                                "de particulier ; PM = raison sociale (donnée publique).")}


# ───────────────────────── M10 — DUE DILIGENCE NOTAIRE ─────────────────────────

class DueDiligenceIn(BaseModel):
    refs: str   # texte libre : IDU complets ou « SECTION NUMERO » séparés par lignes/virgules


@router.post("/duediligence")
def duediligence(body: DueDiligenceIn, db: Session = Depends(get_db)) -> dict:
    """PIEGES-RISQUES-2 (Lot A) — « un lot » = l'UNION des contraintes des parcelles, lues par la MÊME
    fonction que « une parcelle » (`servitudes.contraintes_parcelle`, couches `spatial_layers` EN
    DIRECT). L'outil ne lit PLUS la cascade (`dryrun_cascade_results`) ni le scoring — il ne dépend
    plus de l'ancien run. Chaque contrainte porte le nombre de parcelles touchées (« … · 3 parcelles
    sur 4 ») ; les libellés, la source et le millésime sont ceux du mode « une parcelle », à l'identique."""
    import re
    from .servitudes import NON_COUVERT, contraintes_parcelle
    tokens = [t.strip().upper().replace(" ", "") for t in re.split(r"[\n,;]+", body.refs) if t.strip()]
    parcelles: list[dict] = []
    erreurs: list[str] = []
    union: dict[tuple, dict] = {}
    for t in tokens[:60]:
        row = db.execute(text(
            "SELECT idu, commune, round(surface_m2) AS surface_m2 FROM parcels "
            "WHERE idu = :t OR (section || numero) = :t OR (section || lpad(numero, 4, '0')) = :t LIMIT 1"),
            {"t": t}).mappings().first()
        if not row:
            erreurs.append(t)
            continue
        cs = contraintes_parcelle(db, row["idu"])   # MÊME fonction que /servitudes-invisibles
        parcelles.append({"idu": row["idu"], "commune": row["commune"],
                          "surface_m2": row["surface_m2"], "n_contraintes": len(cs)})
        for c in cs:
            # union PAR CONTRAINTE (catégorie + effet) — une contrainte est comptée UNE FOIS par parcelle
            # touchée (contraintes_parcelle a déjà dédupliqué au sein de la parcelle) ; jamais dupliquée
            # ni perdue entre parcelles.
            k = (c["categorie"], c["effet"])
            u = union.get(k)
            if u is None:
                u = union[k] = {**c, "n_parcelles": 0, "parcelles": []}
            u["n_parcelles"] += 1
            u["parcelles"].append(row["idu"])
    n = len(parcelles)
    # tri : les contraintes qui touchent le PLUS de parcelles d'abord, puis par catégorie/effet.
    contraintes = sorted(union.values(), key=lambda x: (-x["n_parcelles"], x["categorie"], x["effet"]))
    return {"n_demandes": len(tokens), "n_trouvees": n, "n_parcelles": n,
            "parcelles": parcelles, "contraintes": contraintes, "erreurs": erreurs,
            "non_couvert": NON_COUVERT}


# ───────────────── M22 + BILAN — ÉTUDE DE FAISABILITÉ BIDIRECTIONNELLE ─────────────────
# RÉUTILISE le moteur existant (faisabilite/engine + bilan) — rien de recalculé à la main.
# Ratios : étage 3 m, place 25 m² (config plu YAML) ; m²/logement = paramètre AFFICHÉ (défaut 60).

_DVF_COUVERTURE_CACHE: dict = {}


def _dvf_couverture(db: Session) -> dict:
    """Période RÉELLE des transactions DVF en base (min/max date_mutation). Mise en cache
    process (la donnée ne bouge qu'à une ré-ingestion). Format prêt à afficher."""
    if "v" not in _DVF_COUVERTURE_CACHE:
        r = db.execute(text("SELECT to_char(min(date_mutation),'YYYY') AS d0, "
                            "to_char(max(date_mutation),'YYYY-MM') AS d1, count(*) AS n "
                            "FROM dvf_mutations")).mappings().first()
        MOIS = {"01": "janv.", "02": "févr.", "03": "mars", "04": "avr.", "05": "mai", "06": "juin",
                "07": "juil.", "08": "août", "09": "sept.", "10": "oct.", "11": "nov.", "12": "déc."}
        d1 = r["d1"] or ""
        libelle = None
        if d1 and "-" in d1:
            an, mo = d1.split("-")
            libelle = f"ventes jusqu'à {MOIS.get(mo, mo)} {an}"
        _DVF_COUVERTURE_CACHE["v"] = {"depuis": r["d0"], "jusqu_au": d1, "n": r["n"], "libelle": libelle}
    return _DVF_COUVERTURE_CACHE["v"]


_MOIS_FR = {"01": "janv.", "02": "févr.", "03": "mars", "04": "avr.", "05": "mai", "06": "juin",
            "07": "juil.", "08": "août", "09": "sept.", "10": "oct.", "11": "nov.", "12": "déc."}


def _fraicheur_couche(db: Session, source_name: str) -> dict:
    """M32 Phase B §2 — objet `fraicheur` STRUCTURÉ d'une couche, lu depuis le POINT DE CALCUL
    UNIQUE `data_sources` (renseigné par l'ingester via persist_millesime). L'API ne fabrique PAS
    de phrase : elle sert {horizon, horizon_libelle court, millesime, cadence, prochain} et le front
    formate. `horizon` NULL → « horizon inconnu » (spec §6 : jamais inventé)."""
    r = db.execute(text(
        "SELECT source_millesime, source_horizon_at, source_cadence, prochain_millesime_at "
        "FROM data_sources WHERE name ILIKE :n ORDER BY id LIMIT 1"), {"n": source_name}).mappings().first()
    if not r:
        return {"horizon": None, "horizon_libelle": "horizon inconnu", "millesime": None,
                "cadence": None, "prochain": None}
    h = r["source_horizon_at"]
    millesime = r["source_millesime"]
    if source_name == "DVF / valeurs foncières":
        # CORRECTION-2 LOT 1 — horizon LU EN DIRECT sur les tables DVF réellement servies (la plus en
        # retard gagne), jamais le texte figé au dernier refresh (« 2026-S1 » alors que la table par
        # parcelle s'arrêtait au 31/12/2025).
        from ..ingestion import fraicheur as _fr
        h = _fr.dvf_horizon_servi(db)["horizon"]
        m = re.search(r"millésime (\d{4}(?:-S\d)?)", millesime or "") or re.search(
            r"(\d{4}(?:-S\d)?) incomplet", millesime or "")
        millesime = _fr.millesime_dvf_libelle(m.group(1) if m else None, h)
    lib = "horizon inconnu"
    if h is not None:
        lib = f"jusqu'à {_MOIS_FR.get(f'{h.month:02d}', str(h.month))} {h.year}"
    return {"horizon": h.isoformat() if h else None, "horizon_libelle": lib,
            "millesime": millesime, "cadence": r["source_cadence"],
            "prochain": r["prochain_millesime_at"].isoformat() if r["prochain_millesime_at"] else None}


def _faisa_step_prov(source: str, prov: str) -> str:
    """Provenance d'AFFICHAGE d'un step (transparence — n'altère AUCUN calcul). Si le moteur l'a
    posée (bilan), on la garde ; sinon (steps capacité, prov='') on la DÉRIVE du libellé de source :
    article PLU / géométrie réelle → « sourcee » ; hypothèse → « estimee » ; calcul dérivé → « derive »."""
    if prov:
        return prov
    s = (source or "").lower()
    # PLU-CALIBRAGE-2 : silence PROUVÉ du règlement — l'étape le dit, ce n'est pas une hypothèse.
    if "pas de règle dans le plu" in s:
        return "absent"
    if "hypoth" in s:
        return "estimee"
    if "dériv" in s or "deriv" in s:
        return "derive"
    if "art." in s or "zone" in s or "géomét" in s or "geomet" in s or "cadastr" in s or "règl" in s or "regl" in s:
        return "sourcee"
    return "estimee"   # défaut prudent : jamais présenter un chiffre non sourcé comme « sourcé »


def _hyp_modifiables(commune: str | None) -> list[dict]:
    """FAISABILITE-1 (lot D) — hypothèses éditables servies (valeurs de la commune, avant override)."""
    from ..faisabilite.engine import Hypotheses, hypotheses_modifiables
    return hypotheses_modifiables(Hypotheses.charger(commune))


@router.get("/faisabilite/{idu}")
def faisabilite_sens1(idu: str, db: Session = Depends(get_db)) -> dict:
    """SENS 1 (parcelle → programme) : « que peut accueillir ce terrain ? » + bilan économique."""
    idu = _check_idu(idu)   # M-K (P2-31)
    from ..faisabilite.au_ouverture import DELAISSE_MAX_M2
    from ..faisabilite.bilan import compute_bilan_servi
    from ..faisabilite.db import parcel_faisabilite
    from ..faisabilite.engine import Hypotheses

    row = db.execute(text("SELECT id, round(surface_m2) AS s FROM parcels WHERE idu = :i"), {"i": idu}).mappings().first()
    if not row:
        raise HTTPException(404, _detail_parcelle_inconnue())
    out: dict = {"idu": idu}
    # M30 item 5 (anomalie AI1886, 9 m² servie avec un bilan R+6) : sous DELAISSE_MAX_M2
    # (50 m² — seuil UNIQUE, celui des délaissés de voisinage d'au_ouverture), un bilan
    # promoteur est un chiffre qui ment → il n'est PAS servi. LECTURE seulement : le moteur
    # de faisabilité et le scoring ne bougent pas ; la capacité reste servie (steps tracés).
    delaisse = row["s"] is not None and float(row["s"]) < DELAISSE_MAX_M2
    out["delaisse"] = ({"surface_m2": int(row["s"]), "seuil_m2": int(DELAISSE_MAX_M2),
                        "libelle": f"délaissé ({int(row['s'])} m²) — bilan non servi "
                                   f"sous {int(DELAISSE_MAX_M2)} m²"}
                       if delaisse else None)
    fz = parcel_faisabilite(db, row["id"])
    if fz:
        _ctx, f = fz
        # CHASSE-DOCS-FIX-1 (E-09) — sur parcelle à cheval, `f.zone` est la zone CONSTRUCTIBLE (celle
        # où la capacité est calculée, ≠ dominante). On la nomme AVEC sa part (« Ud sur 46 % ») pour
        # ne pas prétendre que toute la parcelle est en Ud (le libellé disait « Ud » nu, la fiche « N »).
        # NU-3-J#1 — le drapeau `a_cheval` (dominante < 90 %) NE suffit pas : une parcelle à 93 % N / 7 %
        # Uf a une dominante à 93 % (donc `a_cheval=False`) alors que le verdict est bâti sur le sliver
        # de 7 % et titré « Uf » nu. Dès que la zone du VERDICT ne couvre pas toute la parcelle, on
        # affiche « {zone} sur {pct} % » ET on lève le drapeau à cheval si cette part est minoritaire —
        # indépendamment du seuil 90 % — pour ne jamais déclarer constructible un sliver sans le dire.
        from ..faisabilite.zone_servie import SEUIL_A_CHEVAL_PCT as _SEUIL_AC
        _zone_lbl = f.zone
        _pct = next((p.get("pct") for p in (_ctx.zone_parts or [])
                     if (p.get("zone") == f.zone and p.get("pct") is not None)), None)
        if _pct is not None and round(_pct) < 100:
            _zone_lbl = f"{f.zone} sur {round(_pct)} %"
        _a_cheval = bool(_ctx.a_cheval) or (_pct is not None and _pct < _SEUIL_AC)
        out["capacite"] = {"zone": _zone_lbl, "verdict": f.verdict, "calibree": f.calibree,
                           # ZONE-1 : zone = DOMINANTE PAR SURFACE (la même que l'écran) ;
                           # sur parcelle à cheval, drapeau + parts servis avec la capacité.
                           "a_cheval": _a_cheval, "zone_parts": _ctx.zone_parts,
                           "fourchette": f.fourchette, "hypotheses": f.hypotheses,
                           "bandeau": f.bandeau,
                           # M11 Surface C : les 11 étapes TRACÉES du moteur, exposées telles quelles
                           # (aucune reformulation). `prov` d'affichage dérivé du `source` quand le
                           # moteur ne le pose pas (les steps capacité ont prov='' ; le sens reste exact).
                           "steps": [{"label": s.label, "formule": s.formule, "valeur": s.valeur,
                                      "source": s.source, "prov": _faisa_step_prov(s.source, s.prov)}
                                     for s in f.steps],
                           # FAISABILITE-1 (lot D) — hypothèses ÉDITABLES (les seules lignes Estimé) :
                           # le front rend un champ par entrée ; recalcul via POST …/recalcul.
                           "hypotheses_modifiables": _hyp_modifiables(_ctx.commune),
                           "avertissements": f.avertissements, "modulation": f.modulation}
    else:
        out["capacite"] = None
    # EXPORTS-1 (1.1) : le marché passe par marche_service (point d'appel unique — hypothèses
    # résolues par charger() dans le profil), plus jamais sector_price en direct.
    from .. import marche_service
    prix = marche_service.marche_dvf(db, idu, profil=marche_service.DVF_BANQUIER_ADAPTATIF)
    # OUTIL-COMMUNES-FIX-12 LOT 1 (ASTRA-9 §1, Cilaos AC0139) — on TRANSMET le périmètre RÉELLEMENT
    # utilisé : `commune_fallback` dit que l'effectif/la médiane viennent de la COMMUNE entière (le
    # rayon adaptatif n'a pas réuni le seuil). Sans ce drapeau, l'en-tête (lib/marche.ts:25) retombait
    # sur `radius_m` et affichait « rayon 1 500 m » pour 82 ventes qui n'y sont pas. Avec, il affiche
    # « commune entière ». Même source que le bilan (sector_price) : aucun chiffre recalculé ici.
    out["marche"] = {k: prix.get(k) for k in ("type_prix", "median", "q1", "q3", "n", "fiabilite",
                                              "tendance", "volatilite", "radius_m", "commune_fallback") if k in prix}
    # P14 (dernière passe) : fraîcheur DVF — période RÉELLE couverte (SQL), pour que l'utilisateur
    # sache de QUAND datent les prix (« fiabilité fragile » reste, c'est le n de ventes).
    out["marche"]["dvf_couverture"] = _dvf_couverture(db)
    # M32 Phase B §2 : objet `fraicheur` STRUCTURÉ (horizon/millesime/cadence) lu du point de vérité
    # data_sources — vocabulaire unique de la spec millésime, généralisable aux autres modules.
    out["marche"]["fraicheur"] = _fraicheur_couche(db, "DVF / valeurs foncières")
    # MANDAT PRIX SORTIE CONSOMMATEURS (Vic 28/07/2026) — LE MÊME bilan que la fiche
    # (compute_bilan_servi : charge cohérente à l'euro, prix de sortie neuf, non calculable servi).
    # M30 item 5 : pas de bilan sur un délaissé (le libellé `delaisse` dit pourquoi)
    b, ps = compute_bilan_servi(db, row["id"], fz) if (fz and not delaisse) else (None, None)
    if b is None:
        out["bilan"] = None
    else:
        out["bilan"] = {k: v for k, v in b.__dict__.items() if not k.startswith("_")}
        out["bilan"]["non_calculable"] = bool(ps["non_calculable"])
        out["bilan"]["niveau_prix_neuf"] = None if ps["non_calculable"] else ps["niveau"]
        out["bilan"]["prix_neuf_label"] = ps["motif"] if ps["non_calculable"] else ps["label"]
        out["bilan"]["prix_neuf_repli_ile"] = ps["repli_ile"]
    # MANDAT PRIX-SORTIE-1 (Vic 05/10/2026) — LE prix de sortie servi, SOURCE UNIQUE
    # (resolve_prix_sortie_servi, prix NEUF). TOUTES les surfaces de la fiche le lisent ICI ;
    # plus aucune ne lit `marche.median` (ancien) ni `neuf_vefa_commune` sous l'étiquette « prix de
    # sortie ». Absent (parcelle non constructible / délaissée → bilan None) : null, la fiche n'affiche
    # alors aucun prix de sortie (plutôt qu'un prix de l'ancien qui n'est pas la base du bilan).
    out["prix_sortie"] = None if not ps else {
        "prix": ps["prix"], "niveau": None if ps["non_calculable"] else ps["niveau"],
        "n": ps.get("n"), "label": ps["motif"] if ps["non_calculable"] else ps["label"],
        "non_calculable": bool(ps["non_calculable"]), "repli_ile": ps["repli_ile"]}
    # fiscal / leviers (bilan promoteur — données en base + hypothèses ÉTIQUETÉES)
    qpv = bool(db.execute(text("""SELECT 1 FROM spatial_layers q JOIN parcels p ON p.idu = :i
        WHERE q.kind = 'qpv' AND ST_Intersects(p.geom_2975, q.geom_2975) LIMIT 1"""), {"i": idu}).scalar())
    out["fiscal"] = {
        "qpv": qpv,
        "tva": ("2,1 % (LLS en QPV — LODEOM) au lieu de 8,5 % DOM" if qpv
                else "8,5 % (taux DOM) — 2,1 % possible en LLS selon montage"),
        # OUTILS-FIX-5 L4 — `ta_note` « taux communal non ingéré — à confirmer en mairie » RETIRÉE :
        # fausse depuis TAXE-AMENAGEMENT-1 (taxe_amenagement_taux 24/24 communes). Le taux communal
        # PUBLIC daté est servi par le bloc `taxe_amenagement` de la fiche (§7, _taxe_amenagement_block)
        # et par l'outil Taxe — un seul point de vérité, plus de contradiction dans le même écran.
    }
    # RTAA DOM (mandat contexte-commune, 5bis) — rappel réglementaire de conception,
    # vérifié sur Légifrance (config/rtaa_dom.yaml), hors scoring
    from ..config import load_yaml_config
    rtaa = load_yaml_config("rtaa_dom")
    out["rtaa"] = {"meta": rtaa["meta"], "exigences": rtaa["exigences"]}
    return out


class RecalculIn(BaseModel):
    # FAISABILITE-1 (lot D) — surcharges d'hypothèses ESTIMÉES (« et si… »). Clés blanches SEULEMENT
    # (HYP_EDITABLES) ; toute autre est ignorée. JAMAIS persisté en base : le front les garde dans le
    # projet (doctrine 09/09), elles ne resservent pas sur une autre parcelle.
    overrides: dict[str, float] = Field(default_factory=dict)


@router.post("/faisabilite/{idu}/recalcul")
def faisabilite_recalcul(idu: str, body: RecalculIn, db: Session = Depends(get_db)) -> dict:
    """FAISABILITE-1 (lot D) — recalcule la capacité (11 étapes + fourchette) avec des hypothèses
    surchargées. UN SEUL moteur : `parcel_faisabilite(hyp_overrides=…)` (aucune reimplémentation),
    donc « recalcul immédiat de tout ce qui suit » sans divergence. Renvoie le même bloc `capacite`
    que sens1 + `overrides_retenus` (ce qui a été accepté, bornes appliquées)."""
    idu = _check_idu(idu)
    from ..faisabilite.db import parcel_faisabilite
    from ..faisabilite.engine import Hypotheses, appliquer_overrides_hypotheses, hypotheses_modifiables

    row = db.execute(text("SELECT id FROM parcels WHERE idu = :i"), {"i": idu}).mappings().first()
    if not row:
        raise HTTPException(404, _detail_parcelle_inconnue())
    fz = parcel_faisabilite(db, row["id"], hyp_overrides=body.overrides)
    if not fz:
        return {"idu": idu, "capacite": None}
    ctx, f = fz
    # les surcharges RETENUES (bornées) — pour que le front reflète les valeurs réellement appliquées.
    hyp_eff = Hypotheses.charger(ctx.commune)
    retenus = appliquer_overrides_hypotheses(hyp_eff, body.overrides)
    return {"idu": idu, "capacite": {
        "zone": f.zone, "verdict": f.verdict, "calibree": f.calibree,
        "a_cheval": ctx.a_cheval, "zone_parts": ctx.zone_parts,
        "fourchette": f.fourchette, "hypotheses": f.hypotheses, "bandeau": f.bandeau,
        "steps": [{"label": s.label, "formule": s.formule, "valeur": s.valeur,
                   "source": s.source, "prov": _faisa_step_prov(s.source, s.prov)} for s in f.steps],
        "hypotheses_modifiables": hypotheses_modifiables(hyp_eff),
        "avertissements": f.avertissements, "modulation": f.modulation,
    }, "overrides_retenus": retenus}


class ScenarioIn(BaseModel):
    # FAISABILITE-3 (Vic 27/09) — le panneau pilote TOUT par ce corps : scénario choisi, hypothèses
    # surchargées (« et si… », clés blanches HYP_EDITABLES seulement) et, optionnellement, le projet
    # à tester (nombre de logements + surface de plancher par logement). Aucun calcul dans le front :
    # verdict, « ce qui limite », 8 étapes, section PLU et résultat du test viennent tous du moteur.
    scenario: str = Field("terrain_libere", pattern="^(terrain_libere|bati_garde)$")
    overrides: dict[str, float] = Field(default_factory=dict)
    test: dict | None = None


@router.post("/faisabilite/{idu}/scenario")
def faisabilite_scenario_route(idu: str, body: ScenarioIn, db: Session = Depends(get_db)) -> dict:
    """FAISABILITE-3 — UN SEUL appel sert le panneau (maquette validée). UN SEUL moteur :
    `faisabilite_scenario` (parcel_faisabilite + compute_residuel, aucune reimplémentation). None
    si la parcelle est hors PLU → `{scenario: None}` (le front dit « capacité non calculable »)."""
    idu = _check_idu(idu)
    from ..faisabilite.scenarios import faisabilite_scenario

    row = db.execute(text("SELECT id FROM parcels WHERE idu = :i"), {"i": idu}).mappings().first()
    if not row:
        raise HTTPException(404, _detail_parcelle_inconnue())
    pan = faisabilite_scenario(db, row["id"], body.scenario, hyp_overrides=body.overrides,
                               test=body.test)
    return {"idu": idu, "scenario": pan}


class EtudeIn(BaseModel):
    # IMPLANTATION-2 — l'étude de faisabilité EN LIGNE : 1 à 8 parcelles contiguës (assiette fusionnée,
    # comme l'Assemblage), collectif seul actif, 4 objectifs, stationnement aérien seul, programme
    # proposé par LABUSE ou saisi, hypothèses (« Estimé ») modifiables. Aucun calcul dans le front.
    idus: list[str] = Field(default_factory=list)
    type_projet: str = Field("collectif")
    objectif: str = Field("equilibre")
    stationnement: str = Field("aerien")
    # ETUDE-V6-5 — nombre de niveaux de sous-sol (hypothèse explicite : 1 par défaut, 2 au choix).
    niveaux_sous_sol: int | None = None
    terrain: str = Field("libere")
    programme: dict | None = None
    hypotheses: dict | None = None


# CHASSE-DOCS-FIX-1 (E-04) — borne DURE sur le moteur d'implantation : au-delà, le client reçoit un
# message honnête (jamais un HTTP 000 / timeout silencieux).
# ETUDE-V6-2 (Lot 3) — borne portée de 30 à 60 s (le sous-sol + la capacité maximale peuvent demander
# davantage sur une assiette lourde). Tout ce qui attend DERRIÈRE est aligné sur ~90 s de marge :
# Caddy read_timeout (deploy/Caddyfile.prod), uvicorn --timeout-keep-alive (deploy/systemd/labuse.service)
# et le timeout du fetch front (frontend/src/lib/api.ts). Cf. docs/deploiement/etude-v6-2-timeouts.md.
#
# ETUDE-ASYNC-1 — le calcul tourne désormais dans un PROCESSUS SÉPARÉ (plus un thread in-process). Deux
# raisons, toutes deux dans le mandat :
#   1) Un thread Python n'est PAS tuable : l'ancien code ABANDONNAIT l'attente à la borne mais le thread
#      continuait en arrière-plan — il tenait le GIL pendant le calcul géométrique (shapely) et AFFAMAIT
#      la boucle de l'API, faisant tomber les autres requêtes (fiche/carte) en 504. Un processus, lui, se
#      TUE (SIGTERM → SIGKILL) : le calcul s'arrête VRAIMENT, le GIL de l'API reste libre, sa connexion
#      Postgres se referme (Postgres annule la requête en cours à la déconnexion du client).
#   2) L'endpoint de l'API est un `def` synchrone : FastAPI l'exécute dans son pool de threads. Pendant
#      qu'on ATTEND le processus enfant (`queue.get`, attente C → GIL relâché), la boucle et les autres
#      threads du pool servent normalement fiche/carte/annonce. Une étude, aussi lourde soit-elle, ne
#      bloque donc jamais les autres requêtes.
# Contexte « spawn » (jamais « fork ») : fork depuis un process multi-thread peut interbloquer (verrous
# tenus par d'autres threads) et hérite du pool SQLAlchemy du parent — dangereux. spawn repart d'un
# interpréteur neuf (engine recréé à la demande dans l'enfant). Surcoût mesuré ~1 s, négligeable devant
# un calcul de plusieurs dizaines de secondes.
_ETUDE_TROP_LOURDE = {
    "erreur": "etude_trop_lourde",
    "message": "L'étude n'a pas pu être calculée dans le temps imparti. Elle peut aboutir en relançant "
               "(les données sont parfois plus lentes à froid) ; sur une assiette très lourde, essayez "
               "moins de parcelles.",
}
# FIX-NU3-3 (K-CHG-03) — file des processus d'étude pleine (plafond atteint, aucune place libérée dans
# le délai) : 503 honnête plutôt que de laisser N processus saturer la RAM et écrouler fiche/carte.
_ETUDE_FILE_PLEINE = {
    "erreur": "etude_file_pleine",
    "message": "Beaucoup d'études tournent en ce moment. Patientez quelques secondes et relancez — "
               "la place se libère dès qu'une étude se termine.",
}


def _etude_timeout_s() -> float:
    from ..config import get_settings
    return float(get_settings().etude_timeout_s)


def _worker_etude(data: dict, idus: list[str]) -> dict:
    """PROCESSUS ENFANT (spawn) — calcul + enrichissements de l'écran Étude, avec une session DB FRAÎCHE
    (l'enfant repart d'un interpréteur neuf : aucun héritage du pool du parent). Retourne le MÊME payload
    qu'avant (mêmes chiffres) : seul le LIEU d'exécution change."""
    from ..db import session_scope
    from ..implantation import revisions as revisions_mod
    from ..implantation.service import etudier_payload
    with session_scope() as s:
        out = etudier_payload(s, data)
        _attach_au_ouverture(s, out, idus)            # vérif #2 — caveat AU, comme Comparer
        _attach_contraintes_signalees(s, out, idus)   # A5 — mêmes contraintes que le Dossier §5
        _attach_zone_gabarit(s, out, idus)            # A3 — zone d'implantation lue du Gabarit
        if not out.get("lotissement") and not out.get("hors_perimetre"):
            _attach_garde_fiche(s, out, idus)
            from ..exports.etude_faisabilite import surface_scenario
            variante = next((v for v in out.get("variantes", []) if not v.get("absente")), None)
            if variante:
                out["surface_retenue"] = surface_scenario(out, variante)["phrase"]
        revisions_mod.enregistrer(s, out)
    return out


def _worker_etude_pdf(data: dict, idus: list[str], scenario_ref: str | None, genere_le: str) -> dict:
    """PROCESSUS ENFANT (spawn) — l'export PDF de l'étude de bout en bout : calcul + enrichissements +
    rendu WeasyPrint (lui aussi gourmand en CPU et porteur du GIL). Tout est TUABLE à la borne, et le
    rendu lourd ne bloque donc jamais la boucle de l'API. Retourne les octets du PDF + le numéro/scénario
    retenu pour l'archivage (fait côté parent, instantané). `ValueError` (aucun scénario) remonte telle
    quelle → 400 ; toute autre erreur de rendu → 500 technique, comme avant."""
    from ..db import session_scope
    from ..implantation import revisions as revisions_mod
    from ..implantation.service import _study_id
    from ..exports import etude_faisabilite as ef
    from ..exports.rendu import render_pdf
    # ETUDE-FIABLE-1 (LOT B3) — le PDF est rendu DEPUIS LA RÉVISION AFFICHÉE, sans rappeler le moteur :
    # on relit le payload enregistré en fin d'analyse (clé = study_id de la configuration). Le verrou
    # numérique compare ensuite le PDF à CETTE révision. On ne recalcule QUE si aucune révision n'existe
    # (ex. PDF demandé sans analyse préalable) — chemin historique, best-effort.
    revision_id = data.get("revision_id")
    study_id = _study_id(data)
    with session_scope() as s:
        payload = revisions_mod.charger(s, revision_id or study_id)
    if revision_id:
        if not payload or payload.get("revision_id") != revision_id or payload.get("study_id") != study_id:
            raise ValueError("Révision indisponible pour ces paramètres. Rouvrez l’étude d’origine.")
        if scenario_ref and not any(v.get("ref") == scenario_ref and not v.get("absente")
                                    for v in payload.get("variantes") or []):
            raise ValueError("Cette variante ne figure pas dans la révision enregistrée.")
    annexe = data.get("annexe_economique")
    if annexe and (not revision_id or not scenario_ref or annexe["revision_id"] != revision_id
                   or annexe["scenario_ref"] != scenario_ref or (payload or {}).get("lotissement")):
        raise ValueError("Le bilan exige la révision et la variante du plan chiffré.")
    if payload is None:
        payload = _worker_etude(data, idus)
    # FIX-FINAL-1 (régression NU-E-055 / NU-D-001) — refus « hors périmètre » : document de refus honnête
    # (jamais un 500 technique ni un 400 muet), comme l'écran sert le verdict sans planter.
    if payload.get("hors_perimetre"):
        rendu = ef.rendu_hors_perimetre(payload, genere_le=genere_le)
    elif payload.get("lotissement"):
        rendu = ef.rendu_lotissement(payload, genere_le=genere_le)
    elif revision_id and scenario_ref:
        from ..exports.etude_decision import rendu_decision
        rendu = rendu_decision(payload, scenario_ref, genere_le, annexe=annexe) if annexe else rendu_decision(payload, scenario_ref, genere_le)
    else:
        rendu = ef.rendu_etude(payload, genere_le=genere_le, scenario_ref=scenario_ref)
    pdf = render_pdf(rendu["html"])
    return {"pdf": pdf, "numero": rendu["numero"], "retenu_ref": rendu["retenu_ref"],
            "payload": payload}   # payload complet → archivage identique côté parent


def _cible_processus(envoi, fn, args) -> None:
    """Transmet le résultat ou l'exception avant de fermer le canal."""
    try:
        envoi.send(("ok", fn(*args)))
    except BaseException as exc:
        try:
            envoi.send(("err", exc))
        except Exception:
            envoi.send(("err", RuntimeError(repr(exc))))
    finally:
        envoi.close()


def _tuer_processus(p: "multiprocessing.Process") -> None:
    """Arrête VRAIMENT l'enfant : SIGTERM, courte grâce, puis SIGKILL s'il s'accroche. Idempotent (no-op
    si déjà terminé). C'est le cœur du mandat : aucun calcul abandonné ne survit à la borne."""
    if p.is_alive():
        p.terminate()      # SIGTERM
        p.join(1.0)
    if p.is_alive():
        p.kill()           # SIGKILL
        p.join(1.0)


def _etude_async_timeout_s() -> float:
    """ETUDE-AUDIT-FIX-1 LOT 2 — borne de SÉCURITÉ du calcul EN TÂCHE DE FOND (anti-zombie), large : le
    moteur s'auto-borne déjà (150 candidats + budget de temps) et rend un résultat PARTIEL bien avant. Le
    client ne subit plus cette borne (il attend par polling, jamais de 503)."""
    import os
    return float(os.environ.get("LABUSE_ETUDE_ASYNC_TIMEOUT_S", "900"))


def _dans_processus(fn, args: tuple, timeout_s: float | None = None):
    """Exécute `fn(*args)` dans un processus séparé « spawn », borné à `timeout_s` (défaut `etude_timeout_s`).
    Rend le résultat, ou lève HTTPException(503) à la borne APRÈS avoir tué l'enfant, ou ré-élève
    l'exception de l'enfant."""
    # FIX-NU3-3 (K-CHG-03) — PLAFOND de processus d'étude simultanés : on prend une place dans la file
    # AVANT de spawner. File pleine (aucune place libérée dans le délai) → 503 honnête, sans spawner
    # (la RAM ne sature pas, fiche/carte restent réactives). La place est tenue pendant tout le calcul.
    from ..perf_limits import FileEtudePleine, etude_slot
    try:
        cm = etude_slot()
        cm.__enter__()
    except FileEtudePleine:
        raise HTTPException(503, detail=_ETUDE_FILE_PLEINE)
    ctx = multiprocessing.get_context("spawn")
    reception, envoi = ctx.Pipe(duplex=False)
    p = ctx.Process(target=_cible_processus, args=(envoi, fn, args), name="etude", daemon=True)
    try:
        p.start()
        envoi.close()
        delai = timeout_s if timeout_s is not None else _etude_timeout_s()
        if not attendre_processus([reception, p.sentinel], timeout=delai):
            raise HTTPException(503, detail=_ETUDE_TROP_LOURDE)
        try:
            statut, charge = reception.recv()
        except EOFError as exc:
            raise RuntimeError("Le processus de calcul s’est arrêté avant de rendre son résultat.") from exc
        if statut == "err":
            raise charge   # ValueError → 400 côté route ; autre → gérée par la route (PDF : 500 technique)
        return charge
    finally:
        _tuer_processus(p)
        reception.close()
        envoi.close()
        cm.__exit__(None, None, None)   # libère la place de la file pour l'étude suivante


def _etudier_borne(data: dict) -> dict:
    idus = [str(i).strip() for i in (data.get("idus") or []) if str(i).strip()]
    return _dans_processus(_worker_etude, (data, idus))


# ETUDE-AUDIT-FIX-1 LOT 2 (défaut 2) — CALCUL EN TÂCHE DE FOND. Le lancement rend la main TOUT DE SUITE :
# un thread détaché calcule l'étude dans un sous-processus tuable (GIL libre pour l'API) et ENREGISTRE la
# révision (clé = study_id). L'écran attend par POLLING (animation de l'app) ; le résultat reste
# récupérable même si le client quitte la page (il est en base, relu par study_id / config). Plus de 503.
# Registre en mémoire du worker : il ne porte QUE l'état transitoire (en cours / échec) ; la VÉRITÉ du
# résultat est la révision persistée (cross-worker). Un study_id disparaît du registre dès la révision écrite.
import threading as _threading  # noqa: E402

_ETUDE_JOBS: dict[str, dict] = {}
_ETUDE_JOBS_LOCK = _threading.Lock()


def _etude_job_echec_message(exc: BaseException) -> str:
    if isinstance(exc, HTTPException):
        det = exc.detail
        if isinstance(det, dict) and det.get("message"):
            return str(det["message"])
    return ("L'étude n'a pas pu être calculée. Relancez — sur une assiette très lourde, essayez moins "
            "de parcelles.")


def _lancer_etude_fond(data: dict, idus: list[str], study_id: str) -> None:
    """Thread détaché : calcule l'étude (sous-processus tuable) → la révision est écrite par `_worker_etude`.
    Succès → on retire le study_id du registre (le polling lira la révision). Échec → état « echec » consigné
    (le client le lira par polling, jamais un 503)."""
    try:
        _dans_processus(_worker_etude, (data, idus), timeout_s=_etude_async_timeout_s())
        with _ETUDE_JOBS_LOCK:
            _ETUDE_JOBS.pop(study_id, None)
    except BaseException as exc:  # noqa: BLE001 — tout échec du fond est consigné, jamais propagé en 503 client
        logging.getLogger("labuse").exception("étude de faisabilité : calcul de fond en échec")
        with _ETUDE_JOBS_LOCK:
            _ETUDE_JOBS[study_id] = {"etat": "echec", "message": _etude_job_echec_message(exc)}


def libelle_contrainte(categorie: str, effet: str) -> str:
    """ETUDE-REPRISE-1 (parcours 22) — un effet court qui ne nomme pas sa nature (« catégorie 3 ») est
    illisible seul : on le préfixe de sa catégorie (« Classement sonore des voies — catégorie 3 »)."""
    eff = (effet or "").strip()
    cat = (categorie or "").split(" (")[0].strip()
    if cat and len(eff) < 40 and cat.lower() not in eff.lower():
        return f"{cat} — {eff}"
    return eff


def _attach_au_ouverture(db: Session, payload: dict, idus) -> None:
    """CHASSE-DOCS-FIX-1 (vérif #2) — l'Étude de faisabilité porte, comme la fiche et Comparer, le caveat
    d'ouverture d'une zone AU (« ouverture sous conditions ») : jamais une capacité servie nue sur une AU
    conditionnée. Même source que la fiche §4 (`_au_ouverture_block` → table `parcel_au_statut`)."""
    if not isinstance(payload, dict):
        return
    from .app import _au_ouverture_block
    for idu in (idus or []):
        au = _au_ouverture_block(db, idu)
        if au:                       # première parcelle AU marquée de l'assiette
            payload["au_ouverture"] = au
            return


def _attach_contraintes_signalees(db: Session, payload: dict, idus) -> None:
    """DOCS-COHERENCE-1 (A5) — l'Étude §2 porte la MÊME liste de contraintes que le Dossier §5 (aléas
    via `servitudes.aleas_parcelle`, DPU par intersection), « signalée, non
    interprétée » quand le moteur d'implantation ne les modélise pas. Plus jamais « aucune contrainte »
    quand le Dossier en relève une. Agrégé sur toutes les parcelles de l'assiette (dédoublonné)."""
    if not isinstance(payload, dict):
        return
    from .app import _ALEA_NIVEAU_RANG
    from .servitudes import aleas_parcelle
    vus, items = set(), []

    def niveau_alea(alea):
        return None if (alea.get("nature") or "").startswith("PPR") else alea.get("niveau")

    def priorite_alea(alea):
        rang = _ALEA_NIVEAU_RANG.get((niveau_alea(alea) or "").lower(), 0)
        return not alea.get("redhibitoire"), -rang

    def _ajoute(libelle: str):
        cle = libelle.strip().lower()
        if cle and cle not in vus:
            vus.add(cle)
            items.append(libelle.strip())

    for idu in (idus or []):
        try:
            # Le dossier cite les intersections sur la parcelle. La couverture de
            # toute l’île et les statistiques de la fiche ne participent pas à cette liste.
            aleas = aleas_parcelle(db, idu)
            for a in sorted(aleas, key=priorite_alea):
                niv = niveau_alea(a)
                # libellé client (comme le Dossier §5) : « _ » techniques → espaces ; jamais le code brut.
                nat = (a.get("nature") or a.get("libelle") or "").replace("_", " ").replace(
                    "mouvement terrain", "mouvement de terrain")
                _ajoute(nat + (f" — niveau {niv}" if niv else ""))
        except Exception:  # noqa: BLE001 — une contrainte absente n'est jamais un 500
            _ajoute(f"Aléas naturels — vérification indisponible sur {idu}.")
        # EXPORTS-FIX-3 LOT 3 (#4) / CAPACITE-1 (D2) — DPU : MÊME source que la fiche/Dossier/Comparatif.
        # Commune SANS périmètre DPU ingéré (ex. Saint-Pierre) → « non vérifié » (jamais « signalé »).
        # Commune ingérée : la PRÉSENCE sur la parcelle est servie par `contraintes_parcelle` ci-dessous
        # (intersection géométrique, kind='dpu') — comme la fiche ; une parcelle HORS périmètre (AD0887)
        # n'affiche donc PLUS « DPU signalée » (le Dossier disait « hors périmètre publié »). On retire la
        # lecture `_dispositifs_block` (présence par COMMUNE, pas par parcelle) qui contredisait le Dossier.
        try:
            commune = db.execute(text("SELECT commune FROM parcels WHERE idu=:i"), {"i": idu}).scalar()
            dpu_ing = bool(commune and db.execute(text(
                "SELECT EXISTS(SELECT 1 FROM spatial_layers WHERE kind='dpu' AND commune=:c)"),
                {"c": commune}).scalar())
            if not dpu_ing:
                _ajoute("Droit de préemption urbain (DPU) — périmètre absent des données consultées (non vérifié)")
        except Exception:  # noqa: BLE001
            _ajoute(f"Droit de préemption urbain (DPU) — vérification indisponible sur {idu}.")
        # EXPORTS-FIX-3 LOT 3 (#5c, relecture) — un risque présent sur la FICHE figure dans l'Étude :
        # la zone inondable TRI (directive inondation) et le système d'endiguement passent par la cascade
        # (pas par aleas_parcelle) ; l'Étude les OMETTAIT (HT0538 : inondation extrême, endiguement).
        # Même logique que les couches (fiche_couches2) : intersection GÉOMÉTRIQUE (pas de jointure commune),
        # scénario TRI dans `subtype` (le plus probable = fréquent), endiguement = subtype 'zone_protegee'.
        try:
            rt = db.execute(text(
                "SELECT z.subtype AS subtype, round((100*ST_Area(ST_Intersection(ST_MakeValid(z.geom_2975),"
                " p.geom_2975))/NULLIF(ST_Area(p.geom_2975),0))::numeric) AS pct"
                " FROM parcels p JOIN spatial_layers z ON z.kind='tri_zone'"
                " AND ST_Intersects(z.geom_2975, p.geom_2975) WHERE p.idu=:i"),
                {"i": idu}).mappings().all()
            rt = [x for x in rt if (x["pct"] or 0) > 0]
            if rt:
                _ordre = {"frequent": 0, "moyen": 1, "extreme": 2}
                pire = min((str(x["subtype"] or "").lower() for x in rt), key=lambda s: _ordre.get(s, 9))
                _pct = max((x["pct"] for x in rt if str(x["subtype"] or "").lower() == pire), default=None)
                _ajoute("Zone inondable TRI — scénario " + (pire or "—")
                        + (f" ({int(_pct)} % de la parcelle)" if _pct else "")
                        + " : cartographie de la directive inondation (submersion modélisée), complète le PPR.")
            re_ = db.execute(text(
                "SELECT 1 FROM parcels p JOIN spatial_layers z ON z.kind='endiguement'"
                " AND z.subtype='zone_protegee' AND ST_Intersects(z.geom_2975, p.geom_2975)"
                " WHERE p.idu=:i LIMIT 1"), {"i": idu}).first()
            if re_:
                _ajoute("Parcelle protégée par un système d'endiguement — inondation RÉSIDUELLE en cas "
                        "de défaillance ou de dépassement du niveau de protection.")
        except Exception:  # noqa: BLE001
            _ajoute(f"Cartographies de l’inondation et de l’endiguement — vérification indisponible sur {idu}.")
        # CAPACITE-1 (D2) — MÊME liste d'alertes que la fiche : on ajoute les contraintes DORMANTES de
        # `contraintes_parcelle` (zone humide, bruit, SUP, foncier public…) que l'Étude omettait (elle ne
        # listait que les aléas + DPU/TRI/endiguement) — faute AD0887 : zone humide au Comparatif, absente
        # de l'Étude. Les aléas (catégorie « Risque naturel ») sont déjà ajoutés ci-dessus (dédup `_ajoute`).
        try:
            from .servitudes import contraintes_parcelle
            for c in contraintes_parcelle(db, idu):
                cat = str(c.get("categorie") or "")
                if cat.startswith("Risque naturel") or cat.startswith("PPR"):
                    continue
                if c.get("effet"):
                    # ETUDE-REPRISE-1 (parcours 22) — un effet court sans sa nature (« catégorie 3 ») est
                    # illisible : on le préfixe de sa catégorie (« Classement sonore des voies — catégorie 3 »).
                    _ajoute(libelle_contrainte(cat, str(c["effet"])))
        except Exception:  # noqa: BLE001 — une contrainte absente ne casse jamais l'Étude
            _ajoute(f"Servitudes et prescriptions — vérification indisponible sur {idu}.")
    if items:
        # FIX-FINAL-1 (régression NU-E-055 / NU-D-001) — `payload["terrain"]` peut être None sur un
        # refus hors périmètre ; `setdefault` renvoyait alors None et `None[...] = …` levait un
        # TypeError ressorti en 500. On get-or-crée un DICT sûr (défense en profondeur ; la source
        # service.py sert déjà un dict).
        t = payload.get("terrain")
        if not isinstance(t, dict):
            t = {}
            payload["terrain"] = t
        t["contraintes_signalees"] = items


def _attach_garde_fiche(db: Session, payload: dict, idus) -> None:
    """EXPORTS-FIX-3 LOT 3 (#5a, relecture) — attache la CAPACITÉ SERVIE par la fiche (SDP résiduelle,
    la MÊME que le Dossier/Comparatif/pré-dossier) pour le garde-fou d'honnêteté du rendu de l'Étude :
    si le plancher du scénario la dépasse largement, le document le dit en clair et ne conclut pas
    « exploitable » (« à vérifier »). Lecture seule, best-effort ; n'altère JAMAIS le moteur."""
    if not isinstance(payload, dict) or not idus:
        return
    from math import isfinite
    from ..faisabilite.potentiel_batir import potentiel_batir
    from ..faisabilite.surface_retenue import estimation_rapide_m2

    def surface_connue(valeur):
        return type(valeur) in (float, int) and isfinite(valeur) and valeur >= 0

    def total_complet(valeurs):
        return round(sum(valeurs), 1) if all(map(surface_connue, valeurs)) else None

    parcelles = list(dict.fromkeys(idus))
    garde = dict(sdp_fiche_m2=None, sdp_max_m2=None, motif_fiche=None,
                 occupation_supposee_pct=None, emprise_constructible_m2=None)
    payload["_garde_fiche"] = garde
    try:
        fiches = [potentiel_batir(db, idu) or {} for idu in parcelles]
        garde["sdp_fiche_m2"] = total_complet([fiche.get("sdp_restante_m2") for fiche in fiches])
        if len(fiches) == 1:
            garde["motif_fiche"] = fiches[0].get("motif")
    except Exception:  # noqa: BLE001 — une somme partielle ne décrit pas l’assiette
        pass
    try:
        garde["sdp_max_m2"] = total_complet([estimation_rapide_m2(db, idu) for idu in parcelles])
    except Exception:  # noqa: BLE001 — cette lecture est indépendante du résiduel
        pass
    # Le pourcentage de la fiche porte sur le gabarit d'une seule parcelle.
    # Les limites et les niveaux peuvent changer après réunion de plusieurs parcelles.
    if len(parcelles) != 1:
        return
    try:
        from .app import _potentiel_transformation_block
        calcul = (_potentiel_transformation_block(db, parcelles[0]) or {}).get("calcul") or {}
        emprise = calcul.get("emprise_constructible_m2")
        niveaux = calcul.get("niveaux_max")
        plancher = calcul.get("sdp_max_m2")
        if surface_connue(emprise):
            garde["emprise_constructible_m2"] = emprise
            if emprise > 0 and surface_connue(niveaux) and niveaux > 0 and surface_connue(plancher):
                garde["occupation_supposee_pct"] = round(100 * plancher / (emprise * niveaux))
    except Exception:  # noqa: BLE001 — un gabarit indisponible reste vide
        pass


def _attach_zone_gabarit(db: Session, payload: dict, idus) -> None:
    """DOCS-COHERENCE-1 (A3, arbitrage Vic) — UN SEUL calcul de la zone d'implantation : celui du
    Gabarit. L'Étude LIT sa valeur (« terrain libéré » X + « bâti existant déduit » Y) au lieu de la
    recalculer. Assiette MONO-parcelle seulement (le Gabarit est per-parcelle ; une assiette fusionnée
    multi-parcelles garde la zone du moteur d'implantation, faute de référence Gabarit unique)."""
    if not isinstance(payload, dict) or len(idus or []) != 1:
        return
    from ..exports.robinet_fiche import collecte
    try:
        v = collecte(db, idus[0], ["gabarit_zone_libere_m2", "gabarit_implantation_m2",
                                   "gabarit_emprise_plafond_m2"])
        x, y = v.get("gabarit_zone_libere_m2"), v.get("gabarit_implantation_m2")
        # FIX-FINAL-1 — même garde que _attach_contraintes_signalees : terrain peut être None (refus).
        t = payload.get("terrain")
        if not isinstance(t, dict):
            t = {}
            payload["terrain"] = t
        if x is not None and x.valeur is not None:
            t["zone_gabarit_libere_m2"] = float(x.valeur)
            if y is not None and y.valeur is not None:
                t["zone_gabarit_bati_deduit_m2"] = float(y.valeur)
        # DOCS-1 (décision Vic) — le PLAFOND D'EMPRISE est celui du Gabarit (valeur canonique de la
        # fiche/Dossier), lu ici pour que l'Étude imprime EXACTEMENT le même nombre (un fait, une valeur).
        _ep = v.get("gabarit_emprise_plafond_m2")
        if _ep is not None and _ep.valeur is not None:
            t["gabarit_emprise_plafond_m2"] = float(_ep.valeur)
        # DOCS-COHERENCE-1 (F1) — bâti EXISTANT (emprise BD TOPO clippée + nombre, MÊME producteur que
        # la fiche/Dossier §3, bati.emprise_bati_bdtopo_m2) pour écrire « supposé démoli » sur une
        # étude « terrain libéré ».
        # DOCS-1 (décision Vic) — emprise ET nombre de bâtiments = les MÊMES producteurs que la fiche/
        # Dossier §3 (`bati.emprise_bati_bdtopo_m2` + `bati.stats_batch`, qui DÉDOUBLONNENT les géométries
        # BD TOPO ré-ingérées, ORACLE-FIX-1). L'ancien `count(DISTINCT b.id)` comptait les doublons
        # d'ingestion (4 au lieu de 2) → « 4 bâtiments » dans l'Étude vs « 2 » au Dossier.
        from sqlalchemy import text as _text
        from .. import bati as _bati
        pid = db.execute(_text("SELECT id FROM parcels WHERE idu = :i"), {"i": idus[0]}).scalar()
        if pid:
            emp = _bati.emprise_bati_bdtopo_m2(db, pid)
            if emp and emp > 0:
                t["bati_existant_emprise_m2"] = round(float(emp), 1)
                t["bati_existant_nombre"] = _bati.stats_batch(db, [pid]).get(pid, {}).get("bati_count", 0)
    except Exception:  # noqa: BLE001 — le Gabarit indisponible n'est jamais un 500 ; l'Étude garde sa zone
        pass


class EtudeParcellesIn(BaseModel):
    # ETUDE-V6 (Lot A, étape 1) — valide l'assiette AVANT le moteur : faits par parcelle, union,
    # contiguïté (graphe, frontière partagée > tolérance), signaux et sources. Rapide, pas d'implantation.
    idus: list[str] = Field(default_factory=list)


@router.post("/etude/parcelles")
def etude_parcelles(body: EtudeParcellesIn, db: Session = Depends(get_db)) -> dict:
    """ETUDE-V6 (étape 1) — valide 1 à 8 parcelles pour l'Étude de faisabilité : commune, référence,
    contenance (surface de référence), surface réelle et écart, zone PLU, qualité géométrique ; union
    (surface réelle, périmètre, aire cadastrale, écart) ; CONTIGUÏTÉ par graphe d'adjacence (frontière
    partagée > 0,5 m — jamais un sommet, jamais les centroïdes ; réévaluée à chaque appel) ; signaux
    (communes/zones/ravine, propriétaires présumés) ; sources + millésimes. Ne conclut jamais sur la
    constructibilité. ValueError → 400 (référence introuvable / > 8), jamais un faux chiffre."""
    from ..implantation.assiette import valider_parcelles

    for idu in (body.idus or []):
        idu = _check_idu(idu)
    try:
        return valider_parcelles(db, body.idus)
    except ValueError as exc:
        raise HTTPException(400, str(exc))


class EtudeStationnementIn(BaseModel):
    programme: dict | None = None
    # ETUDE-V6 (Lot C, étape 2) — la règle de stationnement applicable à l'assiette et à la destination.
    idus: list[str] = Field(default_factory=list)
    type_projet: str = Field("collectif")
    # ETUDE-REPRISE-2 (étape 3) — hypothèses de hauteur (étage courant, toiture), lues par la jauge seule.
    hypotheses: dict | None = None


@router.post("/etude/stationnement")
def etude_stationnement(body: EtudeStationnementIn, db: Session = Depends(get_db)) -> dict:
    """ETUDE-V6 (étape 2) — règle de stationnement par (commune, zone, destination) : règle générale du
    PLU (unité, article, millésime, état) + plafond national L151-35 « sous condition d'éligibilité »
    pour les destinations L151-34. Sans moteur. ValueError → 400."""
    from ..implantation.service import stationnement_payload

    for idu in (body.idus or []):
        idu = _check_idu(idu)
    try:
        return stationnement_payload(db, body.idus, body.type_projet, body.programme)
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@router.post("/etude/jauge")
def etude_jauge(body: EtudeStationnementIn, db: Session = Depends(get_db)) -> dict:
    """ETUDE-V6-2 (Lot 4, étape 3) — enveloppe ESTIMÉE avant le calcul (zone d'implantation × niveaux ×
    coef plancher, moins le sol du stationnement). Rapide (pas de moteur). ValueError → 400."""
    from ..implantation.service import jauge_payload

    for idu in (body.idus or []):
        idu = _check_idu(idu)
    try:
        return jauge_payload(db, body.idus, body.type_projet, body.hypotheses)
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@router.post("/etude")
def etude_implantation(body: EtudeIn, db: Session = Depends(get_db)) -> dict:
    """IMPLANTATION-2 — UN SEUL appel sert l'écran « Étude de faisabilité ». UN SEUL moteur
    (`labuse.implantation`, déterministe, sans IA) : il dessine jusqu'à 3 scénarios distincts et en
    TIRE capacité, contrôles 4 états et statut ; le payload porte la géométrie en GeoJSON (WGS84)
    pour le plan masse de la carte, les hypothèses modifiables et les versions moteur + règles.
    ValueError → 400 (entrée invalide), jamais un faux chiffre. ETUDE-ASYNC-1 — le calcul tourne dans un
    processus séparé TUABLE : au-delà de la borne (LABUSE_ETUDE_TIMEOUT_S, 120 s) → 503 honnête « relancez »
    et le processus est tué (plus jamais de thread fantôme qui affame les autres requêtes)."""
    for idu in (body.idus or []):
        idu = _check_idu(idu)
    try:
        # ETUDE-ASYNC-1 — calcul ET enrichissements (_attach_*) dans le processus enfant tuable : la boucle
        # de l'API ne porte plus aucun travail lourd d'étude. Mêmes chiffres qu'avant (même code, même DB).
        out = _etudier_borne(body.model_dump())
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    return out


@router.post("/etude/async")
def etude_async(body: EtudeIn, db: Session = Depends(get_db)) -> dict:
    """ETUDE-AUDIT-FIX-1 LOT 2 (défaut 2) — LANCE l'étude et REND LA MAIN TOUT DE SUITE (jamais de 503). Si
    la révision existe déjà (même configuration), on la sert immédiatement (« pret » + payload). Sinon on
    démarre le calcul EN TÂCHE DE FOND (thread détaché → sous-processus tuable, révision enregistrée à la
    fin) et on renvoie « en_cours » + le study_id ; l'écran attend par /etude/job/{study_id}. ValueError
    (entrée invalide) → 400."""
    for idu in (body.idus or []):
        idu = _check_idu(idu)
    data = body.model_dump()
    idus = [str(i).strip() for i in (data.get("idus") or []) if str(i).strip()]
    from ..implantation import revisions as revisions_mod
    from ..implantation.service import _study_id, valider_entree_etude
    # ETUDE-AUDIT-FIX-1 LOT 2 — on VALIDE l'entrée AVANT de lancer (comme la route sync) : une entrée
    # refusée (>8 parcelles, type/objectif inconnu, aucune parcelle) rend un 400 IMMÉDIAT, jamais un job
    # de fond qui échouerait silencieusement.
    try:
        valider_entree_etude(data)
        study_id = _study_id(data)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    if revisions_mod.charger(db, study_id) is not None:
        return {"study_id": study_id, "etat": "pret"}
    with _ETUDE_JOBS_LOCK:
        deja = _ETUDE_JOBS.get(study_id)
        if not (deja and deja.get("etat") == "en_cours"):
            _ETUDE_JOBS[study_id] = {"etat": "en_cours"}
            _threading.Thread(target=_lancer_etude_fond, args=(data, idus, study_id),
                              name=f"etude-{study_id}", daemon=True).start()
    return {"study_id": study_id, "etat": "en_cours"}


@router.get("/etude/job/{study_id}")
def etude_job(study_id: str, db: Session = Depends(get_db)) -> dict:
    """ETUDE-AUDIT-FIX-1 LOT 2 (défaut 2) — ÉTAT d'un calcul lancé par /etude/async. « pret » + payload dès
    que la révision est écrite (récupérable même après avoir quitté la page) ; « en_cours » tant qu'il
    tourne ; « echec » + message si le calcul a échoué ; « inconnu » si ni révision ni job (→ relancer)."""
    from ..implantation import revisions as revisions_mod
    payload = revisions_mod.charger(db, study_id)
    if payload is not None:
        return {"etat": "pret", "payload": payload}
    with _ETUDE_JOBS_LOCK:
        job = _ETUDE_JOBS.get(study_id)
    if job and job.get("etat") == "echec":
        return {"etat": "echec", "message": job.get("message")}
    if job and job.get("etat") == "en_cours":
        return {"etat": "en_cours"}
    return {"etat": "inconnu"}


@router.get("/etude/revision/{study_id}")
def etude_revision(study_id: str, db: Session = Depends(get_db)) -> dict:
    """ETUDE-FIABLE-1 (LOT B2) — ROUVRIR une étude depuis la bibliothèque : on RELIT la révision
    enregistrée (study_id = EF-…), SANS recalcul (le moteur n'est pas appelé). « Relancer l'analyse »
    côté client repasse par POST /etude (nouvelle révision). 404 si aucune révision n'existe."""
    from ..implantation import revisions as revisions_mod
    payload = revisions_mod.charger(db, study_id)
    if payload is None:
        raise HTTPException(404, detail={"erreur": "revision_absente",
                                         "message": "Aucune étude enregistrée pour ce numéro — relancez l'analyse."})
    return payload


@router.get("/etude/revision/{revision_id}/plan/{ref}.dxf")
def etude_dxf(revision_id: str, ref: str, db: Session = Depends(get_db), gradins: bool = False) -> Response:
    """Le fond de travail est lié au dessin archivé, sans nouvel appel au moteur."""
    from ..exports.etude_dxf import dxf
    from ..implantation.revisions import charger
    if not revision_id.startswith("ER-") or ref not in {"votre_programme", "optimisation", "alternative"}:
        raise HTTPException(400, detail="Révision ou variante invalide.")
    payload = charger(db, revision_id)
    if not payload or payload.get("revision_id") != revision_id:
        raise HTTPException(404, detail="Version absente.")
    try:
        contenu = dxf(payload, ref, gradins=gradins)
    except ValueError as exc:
        raise HTTPException(409, detail=str(exc)) from exc
    esquisse = "-gradins" if gradins else ""
    return Response(contenu, media_type="application/dxf",
                    headers={"Content-Disposition": f'attachment; filename="{revision_id}-{ref}{esquisse}-2975.dxf"'})


@router.get("/etude/revision/{revision_id}/parking-gradins/{ref}.pdf")
def etude_coupes_parking(revision_id: str, ref: str, db: Session = Depends(get_db)) -> Response:
    """Comparer le parking de la révision aux planchers en gradins, place par place."""
    from ..exports.coupes_parking import coupes_par_place
    from ..implantation.revisions import charger

    if not revision_id.startswith("ER-") or ref not in {"votre_programme", "optimisation", "alternative"}:
        raise HTTPException(400, detail="Révision ou variante invalide.")
    payload = charger(db, revision_id)
    if not payload or payload.get("revision_id") != revision_id:
        raise HTTPException(404, detail="Version absente.")
    try:
        contenu = _dans_processus(coupes_par_place, (payload, ref))
    except ValueError as exc:
        raise HTTPException(409, detail=str(exc)) from exc
    return Response(contenu, media_type="application/pdf", headers={
        "Content-Disposition": f'inline; filename="{revision_id}-{ref}-parking-gradins.pdf"'
    })


class EtudeBasePrixIn(BaseModel):
    origine: str = Field(pattern=r"^ER-[a-f0-9]{32}$")
    demande: EtudeIn
    surface: str | None = Field(default=None, pattern=r"^ER-[a-f0-9]{32}$")


@router.post("/etude/base-prix-surface")
def etude_base_prix_surface(body: EtudeBasePrixIn, db: Session = Depends(get_db)) -> dict:
    from ..implantation.revisions import base_prix_surface
    from ..implantation.service import _study_id

    demande = body.demande.model_dump()
    # Certains plans de repli montrent un sous-sol alors que la saisie demandait
    # la surface. La révision seule identifie le plan réellement affiché.
    surface = {**demande, "stationnement": "aerien", "niveaux_sous_sol": None}
    try:
        base = base_prix_surface(db, body.origine, _study_id(demande), _study_id(surface), body.surface)
    except ValueError as exc:
        raise HTTPException(409, detail=str(exc)) from exc
    if base is None:
        raise HTTPException(404, detail="Aucun plan en surface archivé pour cette révision.")
    return base


@router.post("/etude/revision-par-config")
def etude_revision_par_config(body: EtudeIn, db: Session = Depends(get_db)) -> dict:
    """ETUDE-FIABLE-1 (LOT B2, câblage front) — ROUVRIR une étude depuis sa CONFIGURATION (la recette
    archivée avec le document), sans que le front n'ait à connaître le study_id : on calcule l'empreinte
    `study_id` de la config (même règle que l'analyse et le PDF — `_study_id`), puis on RELIT la révision
    enregistrée, SANS JAMAIS appeler le moteur. 404 si aucune révision (le front retombe sur « Relancer »)."""
    from ..implantation import revisions as revisions_mod
    from ..implantation.service import _study_id
    study_id = _study_id(body.model_dump())
    payload = revisions_mod.charger(db, study_id)
    if payload is None:
        raise HTTPException(404, detail={"erreur": "revision_absente", "study_id": study_id,
                                         "message": "Aucune étude enregistrée pour cette configuration — relancez l'analyse."})
    return payload


from ..implantation.economie_etude import HypothesesEconomiques


class EtudePdfIn(EtudeIn):
    annexe_economique: HypothesesEconomiques | None = None
    revision_id: str | None = Field(None, pattern=r"^ER-[a-f0-9]{32}$")
    # IMPLANTATION-3 — l'export FIGÉ de l'outil : mêmes entrées que l'écran (EtudeIn) + le scénario
    # AFFICHÉ (scenario_ref) que la tuile « Étude de faisabilité (PDF) » transmet. La 9e carte Docs
    # n'en envoie pas (configuration par défaut → scénario retenu = 1er exploitable).
    scenario_ref: str | None = None
    # CHASSE-DOCS-FIX-1 (Lot 5.1) — empreinte de la config, calculée par le front, STOCKÉE avec le
    # document (serveur) pour que « Sources modifiées depuis » marche d'un autre poste.
    empreinte: str | None = None


def _archiver_etude(db: Session, request: Request, body: dict, payload: dict,
                    numero: str, retenu_ref: str) -> None:
    """Archive la RECETTE du document dans `documents_generes` (jamais le PDF) : entrées, configuration,
    version du moteur et des règles, + instantané des millésimes — le PDF se rejoue à l'identique.
    Best-effort : une base nue (table absente) ne doit jamais faire échouer l'export (journalisé)."""
    import json

    from .documents_bibliotheque import millesimes_servis
    from .tenant import current_compte
    recette = {
        "config": {k: body.get(k) for k in ("idus", "type_projet", "objectif", "programme",
                                             "hypotheses", "stationnement", "niveaux_sous_sol", "terrain", "scenario_ref", "revision_id")},
        "scenario_retenu": retenu_ref,
        "numero": numero,
        "moteur": payload.get("moteur"),
        "regles": {"zone": payload.get("regles", {}).get("zone"),
                   "insee": payload.get("regles", {}).get("insee")},
        "_empreinte": body.get("empreinte"),   # Lot 5.1 — clé uniforme lue par la bibliothèque
    }
    if body.get("annexe_economique"):
        recette["config"]["annexe_economique"] = body["annexe_economique"]
    try:
        db.execute(text(
            "INSERT INTO documents_generes (compte_id, doc_type, cible_idus, hypotheses, millesimes)"
            " VALUES (:cid, 'etude-faisabilite', :idus, CAST(:hyp AS jsonb), CAST(:mil AS jsonb))"),
            {"cid": current_compte(request), "idus": payload["entrees"].get("idus") or [],
             "hyp": json.dumps(recette), "mil": json.dumps(millesimes_servis(db))})
        db.commit()
    except Exception:  # noqa: BLE001 — l'archivage ne bloque jamais la livraison du PDF
        db.rollback()
        logging.getLogger("labuse").exception("étude de faisabilité : archivage documents_generes impossible")


def _etude_refus_pdf(db: Session, idus: list, msg: str) -> Response:
    """DOCS-1 (décision Vic) — document de REFUS de l'Étude : le moteur d'implantation n'a trouvé aucun
    scénario. Rendu propre (même habillage que les documents servis), jamais une 400. Motif = la VRAIE
    raison (zone N, PPR rouge…) quand `potentiel_batir` la connaît, sinon « aucune implantation »."""
    from ..exports.rendu import Cartouche, esc, page_html, render_pdf
    idu = (idus[0] if idus else "") or ""
    raison = None
    try:
        from ..faisabilite.potentiel_batir import POTENTIEL_ABSENT, potentiel_batir
        pb = potentiel_batir(db, idu)
        if pb is not POTENTIEL_ABSENT and pb.get("constructible") is False and pb.get("motif"):
            raison = pb["motif"]                     # « Zone non constructible (N) », etc.
    except Exception:  # noqa: BLE001
        pass
    # À défaut d'une inconstructibilité de zone, la VRAIE raison du moteur (« zone trop étroite,
    # reculs… ») est portée par le message — jamais un « donnée manquante » générique.
    if not raison and msg and "aucun scénario" not in msg.lower():
        raison = msg.rstrip(". ")
    corps = (
        '<section><h2>Étude de faisabilité</h2>'
        "<div class=\"verdict\">Aucun scénario d'implantation n'a pu être établi sur cette parcelle"
        + (f" : {esc(raison)}" if raison else "") + ".</div>"
        "<p class=\"note\">L'Étude de faisabilité dessine un projet (plan masse, logements, "
        "stationnement) sur une parcelle constructible. Quand la parcelle est inconstructible (zone "
        "naturelle N, zone rouge d'un plan de prévention des risques…) ou que sa géométrie ne permet "
        "aucune implantation réglementaire, il n'y a pas de projet à dessiner : le document le dit. "
        "Les contraintes et le zonage détaillés figurent au Dossier de la parcelle.</p></section>")
    cart = Cartouche(doc_title=f"LABUSE — Étude de faisabilité · {idu}", doc_ref=idu,
                     doc_foot="Étude de faisabilité · pré-faisabilité, non contractuel.")
    pdf = render_pdf(page_html("Étude de faisabilité", cart, corps))
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": 'inline; filename="etude-faisabilite.pdf"',
                             "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
                             "Pragma": "no-cache"})


@router.post("/etude/pdf")
def etude_pdf(body: EtudePdfIn, request: Request, db: Session = Depends(get_db)) -> Response:
    """IMPLANTATION-3 — le document « Étude de faisabilité » (PDF 8 pages). UN SEUL calcul : on sert le
    MÊME payload que l'écran (`etudier_payload`) et on le REND (jamais un second calcul) ; chaque ligne
    du PDF est une ligne de l'outil (verrou `nombres_hors_payload`). Deux portes, un document : la tuile
    de l'outil passe `scenario_ref` (le scénario affiché) ; la carte Docs sert la config par défaut."""
    from urllib.parse import quote

    from ..tz import today_reunion   # FIX-ORFEVRE-1 pt 3 (D-13) — « généré le » au jour Réunion

    for idu in (body.idus or []):
        idu = _check_idu(idu)
    data = body.model_dump()
    scenario_ref = data.pop("scenario_ref", None)
    empreinte = data.pop("empreinte", None)   # Lot 5.1 — hors moteur, rangée dans la recette archivée
    genere_le = today_reunion().strftime("%d/%m/%Y")
    idus = [str(i).strip() for i in (data.get("idus") or []) if str(i).strip()]
    try:
        # ETUDE-ASYNC-1 — calcul + enrichissements + rendu WeasyPrint dans le MÊME processus enfant tuable
        # (le rendu PDF est aussi gourmand en CPU et porteur du GIL). Au-delà de la borne → 503 honnête
        # « relancez » (jamais un 504 ni un onglet figé), le processus est tué, rien ne reste en fond.
        res = _dans_processus(_worker_etude_pdf, (data, idus, scenario_ref, genere_le))
    except ValueError as exc:
        if body.revision_id or body.annexe_economique:
            raise HTTPException(409, detail=str(exc)) from exc
        # DOCS-1 (décision Vic) — aucun scénario d'implantation : l'Étude rend un DOCUMENT DE REFUS
        # propre (comme le Gabarit), avec la VRAIE raison quand elle est connue (zone N, PPR rouge…),
        # jamais une 400 qui laisse l'utilisateur devant une erreur.
        return _etude_refus_pdf(db, idus, str(exc))
    except HTTPException as exc:
        if not body.revision_id and exc.status_code == 503 and exc.detail == _ETUDE_TROP_LOURDE:
            raise HTTPException(503, detail={**_ETUDE_TROP_LOURDE,
                "message": "Le calcul et le rendu du dossier ont dépassé le délai. Lancez l’Étude depuis Docs, "
                           "puis exportez le PDF du plan affiché."}) from exc
        raise
    except Exception:  # noqa: BLE001 — échec de rendu WeasyPrint (remonté de l'enfant) : dit comme technique.
        logging.getLogger("labuse").exception("étude de faisabilité : échec du rendu PDF")
        raise HTTPException(500, detail={"erreur": "erreur_technique",
                            "message": "Le document n'a pas pu être rendu (erreur technique)."})
    pdf, payload = res["pdf"], res["payload"]
    _archiver_etude(db, request, {**data, "scenario_ref": scenario_ref, "empreinte": empreinte}, payload,
                    res["numero"], res["retenu_ref"])
    nom = f"Étude de faisabilité — {res['numero']}.pdf"
    dispo = f'inline; filename="{res["numero"]}.pdf"; filename*=UTF-8\'\'{quote(nom)}'
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": dispo,
                             "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
                             "Pragma": "no-cache"})


class ChargeIn(BaseModel):
    # hypothèses métier SAISIES (jamais estimées par LABUSE) — défauts « à ajuster »,
    # DÉRIVÉS de la source unique (mandat hypothèses bilan : plus de 2500 gravé ici).
    cout_construction_m2: float = Field(CALCULETTE_COUT_DEFAUT_M2, ge=500, le=8000)   # €/m² de plancher
    marge_frais_pct: float = Field(CALCULETTE_MARGE_FRAIS_DEFAUT_PCT, ge=0, le=60)    # marge + frais (% du CA)
    vrd_m2: float = Field(CALCULETTE_VRD_DEFAUT_M2, ge=0, le=2000)                    # VRD/aménagements €/m² terrain (défaut DIT)
    prix_demande_eur: float | None = Field(None, ge=0, le=500_000_000)
    # M22-A : "charge" (sens historique) | "achat_max" (lecture inverse — prix d'achat max
    # admissible : même équation, dérivation ligne à ligne + écart de négociation demandé − max)
    mode: str = Field("charge", pattern="^(charge|achat_max)$")


@router.post("/faisabilite/{idu}/charge")
def faisabilite_charge(idu: str, body: ChargeIn, db: Session = Depends(get_db)) -> dict:
    """CALCULETTE de charge foncière (déterministe, testable). RÉUTILISE le moteur : SDP vendable
    (capacité) + prix de sortie (DVF) sont SOURCÉS ; le coût de construction et la marge viennent
    du corps de requête (hypothèses du promoteur). Cas limites honnêtes : capacité non résolue ou
    prix DVF insuffisant → `calculable:false` + raison, jamais un faux chiffre."""
    idu = _check_idu(idu)   # M-K (P2-31)
    from ..faisabilite.bilan import (
        CALCULETTE_COUT_DEFAUT_M2,
        CALCULETTE_MARGE_FRAIS_DEFAUT_PCT,
        CALCULETTE_VRD_DEFAUT_M2,
        compute_calculette,
        resolve_prix_sortie_servi,
    )
    from ..faisabilite.db import parcel_faisabilite
    from ..faisabilite.engine import Hypotheses

    defaults = {"cout_construction_m2": CALCULETTE_COUT_DEFAUT_M2,
                "marge_frais_pct": CALCULETTE_MARGE_FRAIS_DEFAUT_PCT,
                "vrd_m2": CALCULETTE_VRD_DEFAUT_M2}
    row = db.execute(text("SELECT id, commune, round(surface_m2) AS s, contenance_m2 FROM parcels WHERE idu = :i"), {"i": idu}).mappings().first()
    if not row:
        raise HTTPException(404, _detail_parcelle_inconnue())
    fz = parcel_faisabilite(db, row["id"])
    shab = (fz[1].fourchette or {}).get("shab_vendable_m2") if fz else None
    if not shab:
        # capacité non résolue (zone PLU non calibrée / RNU) → on ne calcule pas de résultat creux
        return {"calculable": False, "raison": "capacite_non_resolue", "defaults": defaults,
                "message": "Capacité constructible non résolue pour cette parcelle (zone PLU "
                           "non résolue / non constructible) — charge foncière non calculable."}
    # OUT-COMPARER-009 (décision Vic) — méthode canonique = le BILAN CALIBRÉ de Comparer. On réutilise
    # EXACTEMENT le contexte de `compute_bilan_servi` (secteur, prix de sortie NEUF, hypothèses calibrées,
    # contexte éco mixité/pluvial/VRD) via `contexte_bilan_servi` (lecteur unique des champs logements) :
    # saisir les hypothèses de Comparer y redonne sa charge foncière. Les coût/marge/VRD SAISIS ne font
    # que surcharger ces hypothèses calibrées — l'écran les présente comme « hypothèses par défaut ».
    from ..faisabilite.bilan import compute_bilan_servi, contexte_bilan_servi
    _cx = contexte_bilan_servi(db, row["id"], fz=fz) or {}
    _hyp = _cx.get("hyp") or Hypotheses.charger(row["commune"])
    _eco = _cx.get("eco")
    _bp = _cx.get("base_params")
    # MANDAT PRIX SORTIE CONSOMMATEURS (Vic 28/07/2026) — prix de sortie NEUF (même point, même secteur
    # que le bilan servi). Non calculable (social-dominant) → réponse honnête, jamais un faux chiffre.
    ps = _cx.get("ps") or resolve_prix_sortie_servi(db, row["id"])
    if ps["non_calculable"]:
        return {"calculable": False, "raison": "prix_sortie_non_calculable", "defaults": defaults,
                "message": ps["motif"]}
    from .. import marche_service                                    # EXPORTS-1 (1.1) : point d'appel unique
    prix = marche_service.marche_dvf(db, idu, profil=marche_service.DVF_BANQUIER_ADAPTATIF)
    prix = {**prix, "q1": ps["prix"], "median": ps["prix"], "q3": ps["prix"],   # prix de sortie NEUF
            "niveau_prix_neuf": ps["niveau"], "prix_neuf_label": ps["label"]}
    # OUT-CALC-003 — la surface de TERRAIN de la calculette = CONTENANCE cadastrale (comme Comparer /
    # Estimer / Dossier), plus la surface de dessin : surface homogène inter-outils (CONTENANCE-1).
    _terrain_m2 = _surface.surface_terrain(row["s"], row["contenance_m2"]).valeur or float(row["s"] or 0)
    res = compute_calculette(float(shab), float(_terrain_m2), prix,
                             body.cout_construction_m2, body.marge_frais_pct, body.prix_demande_eur,
                             mode=body.mode, vrd_m2=body.vrd_m2,
                             base_params=_bp, contexte_eco=_eco, prix_neuf=ps, hyp=_hyp)
    # OUT-COMPARER-009 — la RÉFÉRENCE canonique (bilan calibré de Comparer, même parcelle) servie à côté
    # de la charge « selon vos hypothèses » : l'écran montre les deux et dit laquelle fait foi.
    try:
        _b_ref, _ = compute_bilan_servi(db, row["id"], fz=fz)
        if _b_ref and _b_ref.fiable and _b_ref.charge_fonciere:
            res["reference_comparer"] = {
                "par_m2_terrain": _b_ref.charge_fonciere.get("par_m2_terrain"),
                "central": _b_ref.charge_fonciere.get("central"),
                # les hypothèses CALIBRÉES à saisir pour retrouver ce chiffre (coût 0 = fourchette auditée).
                "hypotheses": {"marge_frais_pct": (_bp or {}).get("marge_cible_pct"),
                               "vrd_m2": (_bp or {}).get("cout_vrd_base")},
                "source": "bilan calibré de Comparer (méthode canonique)"}
    except Exception:  # noqa: BLE001 — la référence est un bonus, ne casse jamais la charge
        pass
    res["prix_neuf_label"] = ps["label"]
    res["prix_neuf_repli_ile"] = ps["repli_ile"]
    # MANDAT PRIX-SORTIE-1 — même objet source-unique que la fiche (resolve_prix_sortie_servi) :
    # la Calculette sert EXACTEMENT le prix de sortie de la fiche/du bilan (test de non-divergence).
    res["prix_sortie"] = {
        "prix": ps["prix"], "niveau": None if ps["non_calculable"] else ps["niveau"],
        "n": ps.get("n"), "label": ps["motif"] if ps["non_calculable"] else ps["label"],
        "non_calculable": bool(ps["non_calculable"]), "repli_ile": ps["repli_ile"]}
    res["defaults"] = defaults
    # LA CONFRONTATION (le geste du scoreur) : le prix TERRAIN NU observé de la ZONE, à côté de la
    # charge supportable. RÉFÉRENTIEL UNIQUE `prix_terrain_nu_zone` (M79) — le MÊME code que le constat
    # servi (Étudier un bien) et le comparateur. Absent (zone hors U/AU, ou pas de vente) → None.
    try:
        from ..faisabilite.marche_commune import prix_terrain_nu_zone
        tz = prix_terrain_nu_zone(db, row["commune"], (fz[0].zone if fz else None))
        if tz:
            res["terrain_zone_eur_m2"] = tz["eur_m2"]
            res["terrain_zone_fiabilite"] = tz["fiabilite"]
            res["terrain_zone_n"] = tz["n"]
            # FRONT-CHIFFRES-2 (F02) — le VERDICT « la charge couvre / est sous le prix du marché »
            # servi : le front ne compare plus les deux €/m² pour choisir la phrase.
            _cf = res.get("charge_fonciere") or {}
            if _cf.get("par_m2_terrain") is not None and tz.get("eur_m2") is not None:
                res["charge_couvre_marche"] = float(_cf["par_m2_terrain"]) >= float(tz["eur_m2"])
    except Exception:  # noqa: BLE001 — la confrontation est un bonus, ne casse jamais la charge
        pass
    if not res.get("calculable"):
        # prix de sortie insuffisant → au mieux, on rend le prix secteur (déjà dans `marche`)
        res["raison"] = res.get("raison") or "prix_insuffisant"
        res["message"] = ("Prix de sortie insuffisant (échantillon DVF) — charge foncière non "
                          "chiffrée ; le prix de sortie secteur reste indiqué au mieux.")
    return res


# ── M11 · SURFACE C — l'IA EXPLIQUE le chiffrage (à partir des STEPS tracés, jamais elle ne recalcule) ──
_PROV_SOCLE = {"sourcee": "SOURCE", "estimee": "ESTIME", "derive": "ESTIME",
               "absent": "SOURCE"}  # « pas de règle » = fait PROUVÉ du PLU (silence cité), pas une estimation

_EXPLAIN_FAISA_SYSTEM = (
    "Tu es l'assistant foncier de LA BUSE. On te donne les ÉTAPES DÉJÀ CALCULÉES d'un chiffrage de "
    "pré-faisabilité (capacité constructible + bilan promoteur) pour UNE parcelle. Explique en français "
    "clair et pédagogique COMMENT on arrive au résultat, en suivant le fil des étapes.\n"
    "RÈGLES ABSOLUES :\n"
    "- Tu n'inventes ni ne recalcules AUCUN chiffre. Chaque nombre que tu écris vient d'une étape du "
    "contexte et est suivi de sa source au format ⟨src:etape_N⟩ ou ⟨src:bilan_N⟩ (ex. « ~2 001 m² de "
    "surface de plancher ⟨src:etape_6⟩ »).\n"
    "- Distingue SOURCÉ (règle PLU, géométrie, prix de marché) et ESTIMÉ (hypothèses : coût de "
    "construction, marge, taux d'occupation, rendement) — dis explicitement quand un chiffre est une hypothèse.\n"
    "- HONNÊTETÉ SUR LE PRIX : si la fiabilité du prix DVF est « fragile », signale-le — la charge foncière "
    "est alors un ORDRE DE GRANDEUR à confirmer, jamais un chiffre certain. Ne survends jamais une estimation.\n"
    "- Ne conclus pas sur l'opportunité d'acheter (le promoteur décide).\n"
    "- FORME : phrases simples, un ou deux courts paragraphes. PAS de titres (##), PAS de séparateurs (---), "
    "PAS de listes. Gras (**…**) autorisé pour les chiffres clés uniquement. 4 à 8 phrases au total."
)


def _faisa_explain_facts(db: Session, row, core_mod) -> dict | None:
    """Construit le CONTEXTE AUTORISÉ (les steps étiquetés) pour l'explication IA. None si pas de capacité.

    Le bilan est calculé avec les MÊMES hypothèses PAR DÉFAUT que la calculette (coût/marge affichés
    au client) → l'explication porte sur les chiffres RÉELLEMENT vus, pas une variante. Ces hypothèses
    sont des ESTIMATIONS ajustables (jamais présentées comme certaines)."""
    from ..faisabilite.bilan import (
        CALCULETTE_COUT_DEFAUT_M2,
        CALCULETTE_MARGE_FRAIS_DEFAUT_PCT,
        compute_bilan_servi,
    )
    from ..faisabilite.db import parcel_faisabilite
    from ..faisabilite.engine import Hypotheses
    fz = parcel_faisabilite(db, row["id"])
    if not fz:
        return None
    _ctx, f = fz
    facts: dict = {}
    for i, s in enumerate(f.steps, 1):
        pv = _PROV_SOCLE.get(_faisa_step_prov(s.source, s.prov), "ESTIME")
        facts[f"etape_{i}"] = core_mod.Fact(f"{s.label} : {s.valeur} (source : {s.source})", pv)
    fo = f.fourchette or {}
    # LOGEMENTS-SOURCE-UNIQUE — plus de nombre de logements de l'ancien calcul de capacité dans les
    # faits (le tuple brut `(lo, hi)` était en plus imprimé tel quel) : SDP = maximum réglementaire
    # (mention volet D) et le nombre de logements renvoie à l'Étude de faisabilité.
    from ..capacite_max import MENTION_COURTE as _CAP_MENTION
    from ..capacite_max import RENVOI_ETUDE_PHRASE as _CAP_RENVOI
    facts["resultat"] = core_mod.Fact(
        f"gabarit {fo.get('niveaux')}, SDP {fo.get('surface_plancher_m2')} m² ({_CAP_MENTION}), "
        f"hauteur {fo.get('hauteur_m')} m ; {_CAP_RENVOI}", "ESTIME")
    # bilan (si capacité vendable) — MANDAT PRIX SORTIE CONSOMMATEURS (Vic 28/07/2026) : l'explication
    # IA porte sur LE MÊME bilan que la fiche (compute_bilan_servi), pas une variante. Non calculable
    # (social-dominant) → dit honnêtement.
    b, ps = compute_bilan_servi(db, row["id"], fz)
    if b is not None and ps["non_calculable"]:
        facts["charge_fonciere"] = core_mod.Fact(ps["motif"], "SOURCE")
    elif b is not None:
        for i, s in enumerate(b.steps, 1):
            facts[f"bilan_{i}"] = core_mod.Fact(f"{s.label} : {s.valeur}", _PROV_SOCLE.get(s.prov, "ESTIME"))
        cf = b.charge_fonciere or {}
        facts["charge_fonciere"] = core_mod.Fact(
            f"charge foncière médiane {cf.get('central')} € (~{cf.get('par_m2_terrain')} €/m² de terrain), "
            f"prix de sortie neuf {ps['label']}", "ESTIME")
        facts["prix_sortie_neuf"] = core_mod.Fact(f"prix de sortie neuf — {ps['label']}", "ESTIME")
    return facts


@router.get("/faisabilite/{idu}/explain")
def faisabilite_explain(idu: str, db: Session = Depends(get_db)) -> dict:
    """M11 Surface C : explication EN CLAIR de la dérivation du chiffrage, ancrée sur les STEPS du
    moteur (déterministes). L'IA narre, elle ne recalcule pas ; la couche 2 du socle rejette tout
    chiffre absent des étapes. Sur clic uniquement (coût) ; caché par (idu, run, question)."""
    idu = _check_idu(idu)   # M-K (P2-31)
    from ..ai import core
    QUESTION = "explication_faisabilite"

    # COHERENCE-FIX-1 (lot A) — même clé de fraîcheur que fiche_ask : run + empreinte (résiduel
    # servi, millésimes, code). Une dépendance bouge → l'explication d'hier n'est plus resservie.
    from ..fraicheur_caches import empreinte_courte
    cle_run = f"{runs.current()}+{empreinte_courte(db)}"
    hit = core.cache_get(db, idu, cle_run, QUESTION)
    if hit is not None:
        return {**hit, "cached": True}
    row = db.execute(text("SELECT id, round(surface_m2) AS s FROM parcels WHERE idu = :i"), {"i": idu}).mappings().first()
    if not row:
        raise HTTPException(404, _detail_parcelle_inconnue())
    facts = _faisa_explain_facts(db, row, core)
    if not facts:
        return {"disponible": False,
                "message": "Capacité constructible non résolue pour cette parcelle — rien à expliquer."}
    ctx = core.build_context(facts, allowed_fields=set(facts))
    res = core.complete(db, kind="explain-faisa", model=core.model_for("explain-faisa"), max_tokens=800,
                        system=_EXPLAIN_FAISA_SYSTEM, context=ctx, validate=True, require_sources=True)
    if res.degraded:
        return {"disponible": True, "degraded": True,
                "texte": "Explication momentanément indisponible — réessayez.", "reason": res.reason}
    if res.rejected:
        out = {"disponible": True, "rejected": True,
               "texte": "Je ne peux pas expliquer ce calcul de façon sûrement sourcée.",
               "sources": [], "provenance": {}}
    else:
        out = {"disponible": True, "rejected": False, "texte": res.text, "sources": res.sources,
               "provenance": {k: facts[k].provenance for k in res.sources if k in facts}}
    core.cache_put(db, idu, cle_run, QUESTION, out, kind="explain-faisa")
    return out


# M133 (B.1) — coefficient EXPLICITE surface utile/unité → SDP. Le champ « M²/UNITÉ » est une
# surface UTILE (habitable) ; la SDP ajoute circulations, murs et parties communes. +20 % est le bas
# de la fourchette 20-25 % du neuf collectif (M132 B.1 : l'ancien +15 % codé en dur sous-estimait le
# besoin, dans le sens du faux positif). Paramétré et affiché (cf. `criteres.calcul` / bandeau).
PROGRAMME_CIRCULATION_COEF = 1.20
# FAISABILITE-1 (lot C) — l'endpoint POST /modules/programme (« Par critères », SENS 2 : programme →
# parcelles) est RETIRÉ : « chercher des parcelles par capacité » passe par le groupe Capacité du
# panneau Filtre (endpoint /filtre, compteur SQL exact, entre dans l'URL/Mes vues/veille). Aucun autre
# appelant (grep). `ProgrammeIn`, `faisabilite_sens2` et la constante `_PROGRAMME_ETAGE_M` sont partis
# avec lui ; `PROGRAMME_CIRCULATION_COEF` reste la source unique du coef circulations (utilisée par
# l'aide-calcul du filtre + le cadrage projet).


@router.get("/verif-procedure/{idu}")
def verif_procedure(idu: str, db: Session = Depends(get_db)) -> dict:
    """M41 Phase 2.6 — outil « Vérif procédure » : un IDU → la commune a-t-elle une procédure PLU
    en cours (OUI/NON), et les conséquences parcellaires applicables. L'outil LIT le radar
    (labuse.veille_plu, point de calcul UNIQUE) — il ne calcule rien, mêmes libellés que la fiche.
    L'absence est DATÉE elle aussi (« aucune procédure connue au JJ/MM — dernier constat le X »)."""
    # RETOURS-12 O4 — NORMALISER l'IDU avant tout (doctrine T1 : casse, espaces, retour-ligne). Le bug
    # « Parcelle inconnue » sur un IDU VALIDE venait d'un lookup `WHERE idu = :i` sur l'IDU BRUT : un IDU
    # collé avec un espace/retour en queue, ou saisi en minuscules (97413000cj0096), ne matchait pas.
    idu = (idu or "").strip().upper()
    idu = _check_idu(idu)   # M-K (P2-31)
    from ..tz import today_reunion   # FIX-ORFEVRE-1 pt 3 (ORF-17) — « consulté le » au jour Réunion
    from ..verdict_servi import verdict_servi
    from .. import veille_plu as V

    p = db.execute(text("SELECT idu, commune FROM parcels WHERE idu = :i"), {"i": idu}).mappings().first()
    if not p:
        raise HTTPException(404, _detail_parcelle_inconnue())
    insee = idu[:5]
    try:
        tier = (verdict_servi(db, idu) or {}).get("tier")
    except Exception:  # noqa: BLE001 - l'outil ne doit jamais 500 sur le tier
        tier = None
    e = V.entry(insee)
    today = today_reunion().isoformat()
    out = {"idu": idu, "commune": p["commune"], "insee": insee, "tier_servi": tier,
           "consulte_le": today}
    if not e:
        out.update({"procedure_en_cours": None,
                    "message": "Commune hors registre radar — état de procédure inconnu."})
        return out
    radar = V.radar_parcelle(idu, tier)
    active = V.procedure_active(e)
    if active:
        syn = V.synthese_commune(insee) or {}
        # FIX-14 LOT 6 — le client lit une CITATION propre (organisme · objet · date · réf · lien), le
        # MÊME champ que la carte commune (fiche_commune.plu_statut.source_citation), jamais la note de
        # registre brute (« FIX-13 LOT 1 (pièces OUVERTES et lues) »). `source` BRUT reste servi pour
        # l'admin mais n'est plus affiché. Source UNIQUE de la citation : plu_statut.
        source_citation = None
        try:
            from .fiche_commune import plu_statut as _plu_statut
            _ps = _plu_statut(db, insee, p["commune"])
            source_citation = _ps.get("source_citation")
        except Exception:  # noqa: BLE001 — la citation propre ne doit jamais faire 500 l'outil
            source_citation = None
        out.update({
            "procedure_en_cours": True,
            "type": e["procedure"], "stade": e["stade"], "date_acte": e["date_acte"],
            "source": e["source"],   # BRUT (admin) — non affiché ; le client lit source_citation
            "source_citation": source_citation,   # FIX-14 LOT 6 — affiché au client (propre)
            "source_url": e.get("source_url"),
            "date_constat": e["date_constat"], "confiance": e["confiance"],
            "synthese": syn.get("etat"),
            "consequences": {
                "sursis": (radar or {}).get("sursis"),          # None tant que débat PADD non constaté
                "veille_au": (radar or {}).get("veille_au"),     # sur les déclassées zone-fermée/AU
                "debat_padd_tenu": syn.get("debat_padd_tenu"),   # FIX-12 LOT 2 — fait daté (≠ sursis)
                "sursis_autorise": syn.get("sursis_autorise"),       # FIX-14 LOT 5 — autorisation de surseoir (conseil)
                "debat_recherche_le": syn.get("debat_recherche_le"), # FIX-14 LOT 6 — recherche infructueuse datée
            },
        })
    else:
        # aucune procédure active servie (aucune / clôturée / dormante) — l'absence est datée
        detail = {"aucune": "aucune procédure PLU lourde",
                  "cloturee": "procédure Sudocuh sans suite connue (clôture probable, non servie)",
                  }.get(e["procedure"], f"procédure « {e['procedure']} » non servie au radar")
        stade = e.get("stade")
        if stade == "prescrite_dormante":
            detail = f"élaboration prescrite le {e['date_acte']} — dormante, aucun acte postérieur connu"
        out.update({
            "procedure_en_cours": False, "confiance": e["confiance"],
            "message": (f"Aucune procédure PLU en cours servie au {today} — {detail}. "
                        f"Dernier constat le {e['date_constat']}."),
        })
    return out


# ── M51 — Annuaire PLU interrogeable (verbatim sourcé) ───────────────────────────────────────────
import functools as _ft  # noqa: E402


@_ft.lru_cache(maxsize=1)
def _plu_millesimes() -> dict:
    """Vérité idurba/statut par commune (M40) — chargée une fois."""
    import pathlib

    import yaml
    p = pathlib.Path(__file__).resolve().parents[3] / "config" / "plu_millesimes.yaml"
    return yaml.safe_load(p.read_text())["communes"]


@_ft.lru_cache(maxsize=1)
def _plu_dates_gpu() -> dict:
    """OUTIL-PLU-FIX-1 (LOT 1) — dates distinctes (publication GPU, édition), modifications postérieures
    et procédures en cours, sourcées du contre-audit (config/plu_dates_gpu.yaml)."""
    import pathlib

    import yaml
    p = pathlib.Path(__file__).resolve().parents[3] / "config" / "plu_dates_gpu.yaml"
    try:
        return yaml.safe_load(p.read_text()).get("communes", {})
    except Exception:  # noqa: BLE001
        return {}


def _date_lot_plu(idurba: str | None) -> str | None:
    m = re.search(r"_(\d{4})(\d{2})(\d{2})$", idurba or "")
    return "-".join(m.groups()) if m else None


@router.get("/plu-annuaire/communes")
def plu_annuaire_communes(db: Session = Depends(get_db)) -> dict:
    """M51 — état du corpus par commune : SERVABLE (n extraits), RNU, révision non réconciliée,
    ou non ingéré. Réponse HONNÊTE (pas de trou masqué).
    MERGE RETOURS×CIRCUIT-2 — les deux apports cohabitent :
      · CIRCUIT-2 lot 1.6 : le calcul (statuts, compteurs, réconciliation veille_plu RETOURS-12 O4)
        vit au moteur nommé `commune_compteurs` (registre/moteurs/commune.py:etat_corpus_plu, ids
        registre n_extraits_plu, n_communes_rnu) — source unique, ce robinet appelle ;
      · RETOURS-13 R22 : le moteur ne renvoie PAS `n_plu_vigueur` (PLU EXISTANTS = communes − RNU, un
        PLU en révision restant en vigueur) ni `non_servis` (les trous de SOURCE nommés) → on les
        recalcule ICI depuis le résultat du moteur, sans redéfinir le reste (les statuts/compteurs
        O4 restent la source unique du moteur)."""
    from ..registre.moteurs.commune import etat_corpus_plu
    res = etat_corpus_plu(db, _plu_millesimes())
    res["n_plu_vigueur"] = res["n_communes"] - res["n_rnu"]
    res["non_servis"] = sorted(c["commune"] for c in res["communes"] if c["statut"] in ("revision", "non_ingere"))
    # OUTIL-PLU-FIX-1 (LOT 1) — on attache à chaque commune ses dates DISTINCTES (approbation de la
    # version = date_mairie ; publication GPU ; édition matérielle du PDF), ses actes postérieurs et
    # l'inventaire des procédures. L'écran dira laquelle il affiche ; l'absence de badge n'est plus lue
    # comme « aucune procédure ».
    dates = _plu_dates_gpu()
    for c in res["communes"]:
        dg = dates.get(c["insee"], {})
        c["date_approbation"] = dg.get("date_approbation_ecrite")
        c["derniere_modification_couverture"] = dg.get("derniere_modification_couverture")
        c["millesime_lot"] = _date_lot_plu(c.get("idurba"))
        c["publication_gpu"] = dg.get("publication_gpu")
        c["edition"] = dg.get("edition")
        c["modifications"] = dg.get("modifications")
        c["procedures_inventaire"] = dg.get("procedures")
        c["note_doc"] = dg.get("note")
    return res


@router.get("/plu-annuaire/pack/{insee}")
def plu_annuaire_pack(insee: str, db: Session = Depends(get_db)) -> dict:
    """RETOURS-15 U8 — le pack .zip du PLU EN VIGUEUR, résolu EN DIRECT sur le GPU (grid=insee) :
    une commune en révision doit quand même proposer sa dernière version en date. TROIS issues
    DISTINCTES, jamais confondues (même doctrine que U5) :
      · trouvé      → url du zip + millésime (document EN_VIGUEUR, sinon le plus récent) ;
      · GPU VIDE    → le GPU ne publie AUCUN document pour cette commune (vérifié à l'instant,
                      cas mesuré le 05/09/2026 : Saint-André ET Saint-Leu → `[]`) — on le DIT et
                      on donne la mairie (source K2) ;
      · injoignable → erreur réseau, dite comme telle (jamais déguisée en « rien au GPU »)."""
    import re as _re
    if not _re.fullmatch(r"974\d\d", insee):
        raise HTTPException(404, "Commune inconnue")
    mairie = db.execute(text(
        "SELECT nom, telephone, email, site_officiel FROM mairies WHERE insee = :i"),
        {"i": insee}).mappings().first()
    try:
        import requests as _rq
        r = _rq.get("https://www.geoportail-urbanisme.gouv.fr/api/document",
                    params={"grid": insee}, headers={"User-Agent": "labuse/1.0"}, timeout=12)
        r.raise_for_status()
        docs = [d for d in r.json() if (d.get("documentType") or d.get("type")) in ("PLU", "POS", "PLUI")]
    except Exception as e:  # noqa: BLE001 — l'échec réseau est DIT, jamais un faux « rien »
        logging.getLogger("labuse").warning("plu-annuaire pack %s : GPU injoignable (%s)", insee, e)
        return {"insee": insee, "disponible": False, "erreur": "gpu_injoignable",
                "message": "Géoportail de l'Urbanisme injoignable à l'instant — réessayez.",
                "mairie": dict(mairie) if mairie else None}
    if not docs:
        return {"insee": insee, "disponible": False, "erreur": None,
                "message": ("Le Géoportail de l'Urbanisme ne publie aucun document pour cette "
                            "commune (vérifié à l'instant). Le PLU en vigueur reste applicable — "
                            "demandez-le en mairie."),
                "mairie": dict(mairie) if mairie else None}
    # EN_VIGUEUR d'abord ; sinon le plus récent (les originalName portent la date AAAAMMJJ).
    docs.sort(key=lambda d: ((d.get("effectiveStatus") or d.get("status")) == "EN_VIGUEUR",
                             str(d.get("originalName") or "")), reverse=True)
    doc = docs[0]
    idurba = str(doc.get("originalName") or "")
    mdate = _re.search(r"(\d{4})(\d{2})(\d{2})$", idurba)
    return {"insee": insee, "disponible": True,
            "idurba": idurba,
            "millesime": f"{mdate.group(3)}/{mdate.group(2)}/{mdate.group(1)}" if mdate else None,
            "statut_gpu": doc.get("effectiveStatus") or doc.get("status"),
            "url": f"https://www.geoportail-urbanisme.gouv.fr/api/document/{doc.get('id')}/download/{idurba}.zip"}


# RETOURS-23 (pt 6) — TITRE d'article « en clair » pour la carte d'extrait (maquette 8-plu-articles).
# Le payload PLU ne porte pas de titre distinct : il est lu EN TÊTE du verbatim (après la référence
# d'article et un éventuel tiret/sous-numéro), puis remis en CASSE DE PHRASE quand le PDF l'a recopié
# tout en majuscules (« ASPECT EXTÉRIEUR… » → « Aspect extérieur… »). `corps` = le verbatim PRIVÉ de ce
# titre : l'aperçu 3 lignes de la carte, sans répéter le titre affiché au-dessus. Heuristique pure
# (aucune ré-ingestion), couverte par tests/test_plu_titre.py.
_PLU_DASH = "-–—"
_PLU_REF = re.compile(
    r"(?i)^\s*article\s+(?:\d*AU\s*indic[ée]e\s*\d+|[A-Za-zÀ-ÿ]{0,5}\s*\.?\s*\d*[A-Za-z0-9.\-]*)\s*")
_PLU_DEBUT_CORPS = re.compile(r"\b(?:\d{1,2}\.\d{1,2}|Se reporter au règlement)\b")


def _plu_mot_maj(mot: str) -> bool:
    """Un mot « de titre majuscule » : toutes ses lettres sont capitales (la ponctuation et les
    chiffres — « - », « DE », « & » — ne rompent pas le titre)."""
    lettres = [c for c in mot if c.isalpha()]
    return all(c == c.upper() for c in lettres)


def _plu_nettoie_titre(titre: str) -> str:
    titre = titre.strip(" " + _PLU_DASH + ":.,«»\"")
    lettres = [c for c in titre if c.isalpha()]
    # titre recopié TOUT EN MAJUSCULES du PDF → casse de phrase. Un titre déjà en casse mixte est laissé.
    if lettres and sum(1 for c in lettres if c == c.upper()) / len(lettres) > 0.7:
        titre = titre.capitalize()
    return titre


def plu_titre_corps(verbatim: str) -> tuple[str | None, str]:
    """Scinde un extrait d'article en (titre « en clair », corps). `titre` = None si rien d'exploitable
    (le corps vaut alors le verbatim entier)."""
    court = re.search(r"\n\s*(Non réglementé\.)\s*$", verbatim or "", re.I)
    if court and len(verbatim[:court.start()].strip().splitlines()) == 1:
        titre, _ = plu_titre_corps(verbatim[:court.start()])
        return titre, court[1]
    # les PDF de règlement sèment des puces Wingdings (zone d'usage privé U+F000–F0FF) et des puces
    # Unicode (•, ·, ▪…) en tête de liste → on les remplace par une espace avant de normaliser.
    sans_puces = re.sub(r"[\uf000-\uf0ff\u2022\u2023\u25aa\u25e6\u00b7\u2219]", " ", verbatim or "")
    plein = re.sub(r"\s+", " ", sans_puces).strip()
    reste = _PLU_REF.sub("", plein, count=1)
    reste = re.sub(r"^\s*[" + _PLU_DASH + r"]\s*", "", reste)
    reste = re.sub(r"^\d{1,2}\s*[" + _PLU_DASH + r"]\s*", "", reste)   # « 3 - » (sous-numéro collé au ref)
    if not reste:
        return None, plein
    sub = _PLU_DEBUT_CORPS.search(reste)
    tete = reste[: sub.start()].strip() if sub else reste
    mots = tete.split(" ")
    # motif dominant — en-tête TOUT EN MAJUSCULES : le titre = le préfixe majuscule, le corps commence
    # au premier mot en casse mixte (début de la phrase réglementaire).
    if mots and any(c.isalpha() for c in mots[0]) and _plu_mot_maj(mots[0]):
        pris: list[str] = []
        for mot in mots:
            if _plu_mot_maj(mot):
                pris.append(mot)
            else:
                break
        titre_brut = " ".join(pris)
        if len(titre_brut) >= 4:
            corps = reste[len(titre_brut):].strip() if reste.upper().startswith(titre_brut.upper()) else reste
            return _plu_nettoie_titre(titre_brut), corps
    # casse mixte / sans majuscules : titre = jusqu'au sous-article, borné (n'avale pas le corps).
    titre_brut = tete if (len(tete) <= 110 and len(mots) <= 14) else " ".join(mots[:14])
    corps = reste[len(titre_brut):].strip()
    return _plu_nettoie_titre(titre_brut), corps


# Pages physiques des fiches de l'édition 97410_PLU_20200206.
_FICHES_BENOIT = {
    **{f"NS{n}": page for debut, fin, page in (
        (20, 21, 74), (22, 22, 75), (23, 25, 76), (26, 34, 77), (35, 36, 78),
        (37, 40, 79), (41, 41, 80), (42, 46, 81)) for n in range(debut, fin + 1)},
    "NTA47": 82, "NTA48": 83, "NTA49": 84, "NTA50": 84, "NTA51": 84, "NTA52": 84,
    "NTA53": 86, "NTA54": 87,
}


def _plu_absence_documentaire(insee, idurba, zone, theme):
    from ..plu.destinations import reglement_meta

    secteur = (zone or "").strip().upper()
    if (idurba == "97408_PLU_20260625" and secteur == "UP" and theme == "hauteur"):
        document = "97408_reglement_20260625.pdf"
        nature, debut, fin = "rattachement_incertain", 7, 7
        texte = ("Zone Up : rattachement non établi dans le règlement écrit. La liste des zones urbaines "
                 "ne permet pas de déterminer la règle de hauteur applicable. À vérifier auprès du service urbanisme.")
    elif (idurba == "97410_PLU_20200206" and theme == "stationnement" and
          (secteur in {"A", "ACOR", "ACU", "AI", "N", "NCI", "NERL", "NP", "NPNR"} or secteur in _FICHES_BENOIT)):
        document = "97410_reglement_20200206.pdf"
        nature = "absence_documentee"
        debut, fin = (32, 39) if secteur.startswith("A") else (40, 48)
        texte = (f"Le chapitre de la zone {secteur[0]} ne comporte pas d’article propre au stationnement "
                 "et n’y fixe aucun nombre de places.")
    else:
        return None
    pdf = (reglement_meta(insee) or {}).get("url") or ""
    if not pdf.endswith("/" + document):
        return None
    carte = {"nature": nature, "document": document, "texte": texte, "page_debut": debut,
             "page_fin": fin, "url": f"{pdf}#page={debut}"}
    if secteur in _FICHES_BENOIT:
        page = _FICHES_BENOIT[secteur]
        note = "La fiche du secteur ne fixe pas de nombre de places."
        if secteur == "NTA53":
            note += " Elle donne une orientation : « Principe d’accès piéton depuis le parking du Grand Etang »."
        carte["complement"] = {"texte": note, "page": page, "url": f"{pdf}#page={page}"}
    return carte


@router.get("/plu-annuaire/search")
def plu_annuaire_search(q: str, insee: str | None = None, zone: str | None = None,
                        limit: int = Query(25, ge=1, le=200),   # FIX-C5
                        offset: int = Query(0, ge=0),           # OUTIL-PLU-FIX-1 LOT 5 — pagination réelle
                        db: Session = Depends(get_db)) -> dict:
    """M51 — recherche full-text (french) qui SERT DU VERBATIM SOURCÉ : chaque résultat porte
    commune, document, article, PAGE PDF, millésime, lien. Aucun résumé, aucun reformulé. `doute` et
    `pagination_ambigue` sont RENDUS. `insee` absent = île entière. RNU / commune non ingérée =
    réponse honnête."""
    from ..ingestion.plu_ingest import corpus_status, count_reglement, search_reglement, zone_renvoi_note
    q = (q or "").strip()
    if not q:
        raise HTTPException(400, "Requête vide.")
    # OUTIL-PLU-FIX-3 (point 9) — synonymes de « recul » RESSERRÉS : seulement ce qui parle
    # d'IMPLANTATION ou de RETRAIT (plus « limites », trop large). `terms` = mots servant à CITER la page
    # du mot dans l'article et à rendre l'extrait autour (points 2-3).
    q_fts = q
    terms = re.findall(r"[0-9A-Za-zÀ-ÿ]{2,}", q)
    if re.search(r"(?i)\brecul", q):
        q_fts = f"{q} OR retrait OR implantation"
        terms = terms + ["retrait", "implantation"]
    if insee:
        mil = _plu_millesimes().get(insee)
        if mil and mil["statut"] == "rnu":
            return {"query": q, "insee": insee, "commune": mil["commune"], "n": 0, "resultats": [],
                    "message": f"{mil['commune']} : RNU — pas de règlement communal à interroger."}
        if insee not in corpus_status(db):
            nm = mil["commune"] if mil else insee
            rev = mil and mil["statut"] == "opposabilite_en_attente"
            return {"query": q, "insee": insee, "commune": nm, "n": 0, "resultats": [],
                    "message": (f"{nm} : révision en cours — règlement non servi par le GPU, vérifier "
                                f"en mairie (complétion auto à l'approbation, veille M41).") if rev else
                               (f"{nm} : règlement non ingéré (hors corpus) — rien à servir. "
                                f"Voir /plu-annuaire/communes.")}
    # OUT-PLU-008 — `n_total` = total des articles correspondant (sans plafond) ; `n` = page servie.
    n_total = count_reglement(db, q_fts, insee, zone=zone, terms=terms)
    # OUTIL-PLU-FIX-9 (point 4) — le REGROUPEMENT À L'AFFICHAGE (ci-dessous) doit voir TOUS les extraits
    # identiques ENSEMBLE, pas seulement la page courante (les 7 « Article 10- » de Saint-Paul sont
    # dispersés dans le classement). On récupère donc l'ensemble des correspondances (plafond 1000 de
    # sécurité), on regroupe, PUIS on pagine la liste regroupée.
    fetch = min(n_total, 1000) if n_total else limit
    res = search_reglement(db, q_fts, insee, limit=fetch, zone=zone, offset=0, terms=terms)
    for r in res:
        r["millesime_lot"] = _date_lot_plu(r.get("idurba"))
        r["gpu_consult"] = "https://www.geoportail-urbanisme.gouv.fr/"
        # OUTIL-PLU-FIX-3 (points 2-3) — la page CITÉE est celle du mot dans l'article (`page_match`) ;
        # « p. X-Y » quand l'article court sur plusieurs pages ; le corps est l'extrait AUTOUR du mot,
        # « Lire tout » montrera l'article entier (texte_verbatim), exceptions comprises.
        r["page_pdf"] = r.get("page_match") or r.get("page_debut") or r.get("page_pdf")
        r["titre"], _corps = plu_titre_corps(r.get("texte_verbatim") or "")
        r["corps"] = r.get("extrait") or _corps
        if (r.get("document") == "97423_reglement_20220602.pdf" and
                r.get("article_ref") == "ARTICLE AUINDICEE 12" and r.get("page_debut") == 69 and r.get("pdf_url")):
            indice = re.fullmatch(r"[12]?AU([ABCET])", (zone or "").upper())
            if indice:
                cible, page = {"A": ("Ua", 21), "B": ("Ub", 36), "C": ("Uc", 50),
                               "E": ("Ue", 60), "T": ("Ub", 36)}[indice[1]]
                r["renvoi_article"] = {"article": cible + " 12", "page": page, "url": f"{r['pdf_url']}#page={page}"}
        r.pop("page_map", None)
        if r.get("pagination_ambigue"):
            r["pagination_note"] = ("pagination du document ambiguë (double numérotation) — la page "
                                    "citée est la PAGE PDF du fichier, pas la page imprimée.")
    # REGROUPEMENT : un même article générique (« Article 10- ») servi à l'identique sous plusieurs zones
    # (Saint-Paul sans filtre : AU1/AU3ST/AU4ST/AU5ST/AU6ST…) n'apparaît qu'UNE fois, avec la liste des
    # zones concernées (`zones_concernees`). La règle reste servable pour CHAQUE zone (rien n'est retiré de
    # la base ; le filtre d'une zone précise la ressert seule).
    # OUTIL-PLU-FIX-10 (LOT 3) — un même article RÉÉDITÉ par LIVRET (Saint-Paul Usdu : La Plaine p.200,
    # La Saline p.246, Guillaume p.306) reste accessible : on l'affiche UNE fois mais on JOINT la liste
    # (`livrets`) de ses rééditions {livret, page} pour que le lecteur retrouve le bassin de son terrain.
    import re as _re_grp
    _vus: dict[tuple[str, str | None], dict] = {}
    _group: list[dict] = []

    def _liv_entry(r: dict) -> dict:
        return {"livret": r.get("livret"), "page_pdf": r.get("page_match") or r.get("page_debut"),
                "page_debut": r.get("page_debut"), "page_fin": r.get("page_fin")}
    for r in res:
        k = _re_grp.sub(r"\s+", " ", (r.get("texte_verbatim") or "")).strip()
        group_key = (k, r.get("mention_rattachement"))
        if k and group_key in _vus:
            g = _vus[group_key]
            if r.get("zone") and r["zone"] not in g["zones_concernees"]:
                g["zones_concernees"].append(r["zone"])
            if r.get("livret") and all(e["livret"] != r.get("livret") for e in g["livrets"]):
                g["livrets"].append(_liv_entry(r))
        else:
            r["zones_concernees"] = [r["zone"]] if r.get("zone") else []
            r["livrets"] = [_liv_entry(r)] if r.get("livret") else []
            _vus[group_key] = r
            _group.append(r)
    for g in _group:
        g["zones_concernees"] = sorted(z for z in g["zones_concernees"] if z)
    if q.casefold() == "stationnement" and any(r.get("renvoi_article") for r in _group):
        _group.sort(key=lambda r: not r.get("renvoi_article"))
    n_brut = len(res)                              # extraits bruts (avant regroupement d'affichage)
    n_group = len(_group)                          # entrées distinctes après regroupement
    res = _group[offset: offset + limit]           # pagination SUR la liste regroupée
    # PLU-EXCEPTIONS-1 — quand la recherche est cadrée sur une zone (ouverture depuis la fiche/Copilote),
    # on joint les exceptions CALIBRÉES de cette zone (verbatim + article + page) pour les afficher SOUS
    # l'article. Aide à la lecture : n'entre dans aucun calcul (Lot C).
    exceptions_zone: list[dict] = []
    if insee and zone:
        try:
            from ..faisabilite.zonage import resolve_zone
            _zr = resolve_zone(zone, insee)
            for cle, lst in (getattr(_zr, "exceptions", None) or {}).items():
                for e in lst:
                    if (e.get("texte") or "").strip():
                        exceptions_zone.append({"regle": cle, "texte": e.get("texte"),
                                                "article": e.get("article"), "page_pdf": e.get("page_pdf"),
                                                "porte": e.get("porte")})
        except Exception:  # noqa: BLE001
            exceptions_zone = []
    # OUTIL-PLU-FIX-1 (LOT 5) — le bloc d'exceptions DIT d'où il vient (calibrage LABUSE, pas le texte
    # indexé) et il est renvoyé MÊME si aucun extrait n'est trouvé (le front l'affiche désormais hors du
    # bloc « résultats » — un filtre de zone erroné ne masque plus l'exception).
    exceptions_source = ("Exceptions issues du CALIBRAGE LABUSE (config/plu_destinations), pas du texte "
                         "indexé — vérifiez au règlement.") if exceptions_zone else None
    # OUT-PLU-008 — `n` = extraits AFFICHÉS (page servie, plafonnée par `limit`), `n_total` = total réel
    # des correspondances. L'écran dit « N affichés sur M » (jamais le compte plafonné pris pour le total).
    # OUTIL-PLU-FIX-2 (M2) — message explicite quand rien ne correspond (plus seulement le disclaimer).
    # (M4) — note de PÉRIMÈTRE servie dans le payload (pas seulement dans l'UI) : un consommateur non-UI
    # doit savoir que la recherche communale ne vérifie pas prescriptions/servitudes/PPR d'une parcelle.
    message = None
    if n_total == 0:
        message = (f"Aucun extrait indexé ne correspond à « {q} »"
                   + (f" en zone {zone}" if zone else "")
                   + " — le règlement complet (PDF) peut contenir d'autres passages.")
    # OUTIL-PLU-FIX-3 (point 8) — sous filtre de zone, on présente À PART les « Dispositions communes »
    # (articles sans zone propre, qui ne nomment aucune autre zone), jamais mélangées aux articles de
    # la zone demandée.
    communes_list: list[dict] = []
    if zone:
        communes_list = [r for r in res if r.get("zone") is None]
        res = [r for r in res if r.get("zone") is not None]
    # OUTIL-PLU-FIX-6 (point 1) — si le secteur filtré RENVOIE à une autre zone (AU3c→U3c), on le DIT.
    renvoi_note = zone_renvoi_note(zone, insee, db) if (zone and insee) else None
    absence_article = None
    if n_total == 0 and insee and zone:
        absence_article = _plu_absence_documentaire(insee, (mil or {}).get("idurba"), zone, q.casefold())
        if absence_article:
            message = absence_article["texte"]
    return {"query": q, "insee": insee, "n": len(res), "n_total": n_total, "absence_article": absence_article,
            "n_extraits": n_brut,       # OUTIL-PLU-FIX-9 — total d'extraits bruts (avant regroupement)
            "n_groupes": n_group,       # total d'entrées distinctes après regroupement d'affichage
            "limit": limit, "offset": offset, "message": message,
            "tronque": n_group > offset + len(res), "resultats": res,
            "dispositions_communes": communes_list, "renvoi_note": renvoi_note,
            "exceptions_zone": exceptions_zone, "exceptions_source": exceptions_source,
            "note_perimetre": ("Recherche communale (texte du règlement) : ne vérifie pas, à la parcelle, "
                               "les prescriptions graphiques, les servitudes (SUP) ni le PPR."),
            "avis": "Verbatim du règlement opposable (source GPU). Vérifiez toujours au document "
                    "(lien) ; ceci n'est pas un conseil juridique."}
