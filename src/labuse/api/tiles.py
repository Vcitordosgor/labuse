"""Tuiles vectorielles MVT — la carte ÎLE ENTIÈRE (431k parcelles).

Le GeoJSON par commune (26 Mo à Saint-Paul) ne tient pas à l'échelle de l'île : on sert du
MVT depuis une table MATÉRIALISÉE `mvt_parcels` (statuts + propriétés de filtre pré-joints,
géométrie en 3857, GIST) reconstruite après chaque run de scoring (`labuse build-mvt`).
Doctrine perf (R1, revue Vic n°2) : TOUT dès z9 — simplification par palier (z9 : 10 m ≈
3,4 Mo/tuile · z10 : 5 m · z11 : 2 m · z12+ : brut ≈ 850 Ko max), cache LRU + navigateur.
Les propriétés portent EXACTEMENT les clés du GeoJSON commune (idu, status, q_score…) pour
que les expressions de filtre MapLibre soient IDENTIQUES sur les deux sources ; `flags` est
une chaîne CSV (le MVT ne porte pas de tableaux) — l'expression `['in', flag, ['get','flags']]`
fonctionne à l'identique sur chaîne et tableau.
"""
from __future__ import annotations

import hashlib
import threading
import time
from collections import OrderedDict

try:  # G1 lot 3 — brotli sur les tuiles vectorielles (repli gzip assuré par GZipMiddleware)
    import brotli as _brotli
except Exception:  # pragma: no cover — absent → on retombe sur gzip, rien ne casse
    _brotli = None

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import text
from sqlalchemy.orm import Session

router = APIRouter(tags=["tiles"])

from .. import runs
from .. import surface as _surface   # CHASSE-FIX-1 (A-2) — seuil anti-sliver sur la surface servie
_PROMUES = ("chaude", "a_surveiller", "a_creuser")


def get_db():  # branché sur la session app au moment de l'inclusion (cf. app.py)
    from .app import get_db as _g
    yield from _g()


def tuile_hors_grille(z: int, x: int, y: int) -> bool:
    """CHASSE-INVARIANTS-FIX-1 Lot 8 (E-14) — x ou y hors de la grille du zoom [0, 2^z) (ou négatif).
    `ST_TileEnvelope` lève « Invalid tile x value » sur ces coordonnées → HTTP 500 nu. On les détecte
    AVANT (un seul correctif, lu par les DEUX routes de tuiles) pour renvoyer une tuile vide (204)."""
    if z < 0:
        return True
    n = 1 << z
    return not (0 <= x < n and 0 <= y < n)


def _parcel_zone_plu_signature(db: Session) -> str:
    """CHASSE-INVARIANTS-FIX-1 Lot 4 (E-02) — signature des ENTRÉES de `parcel_zone_plu` (parcelles +
    zones PLU GPU). Quand elle change (ré-ingestion cadastre OU zonage), la dérivée est PÉRIMÉE et
    doit être reconstruite — pas seulement « quand elle est vide ». spatial_layers n'a pas d'updated_at
    → on signe par le compte, le max(id) et l'aire totale des zones (toute ré-ingestion les bouge)."""
    row = db.execute(text("""
        SELECT (SELECT count(*) FROM parcels),
               (SELECT COALESCE(max(updated_at)::text, '') FROM parcels),
               (SELECT count(*) FROM spatial_layers WHERE kind = 'plu_gpu_zone'),
               (SELECT COALESCE(max(id), 0) FROM spatial_layers WHERE kind = 'plu_gpu_zone'),
               (SELECT COALESCE(round(sum(ST_Area(geom_2975)))::bigint, 0)
                  FROM spatial_layers WHERE kind = 'plu_gpu_zone')
    """)).first()
    return "|".join(str(x) for x in row)


def parcel_zone_plu_perimee(db: Session) -> bool:
    """E-02 — vrai si `parcel_zone_plu` est ABSENTE, VIDE, ou PÉRIMÉE (signature des entrées changée)."""
    if not db.execute(text("SELECT to_regclass('parcel_zone_plu')")).scalar():
        return True
    if not db.execute(text("SELECT EXISTS(SELECT 1 FROM parcel_zone_plu LIMIT 1)")).scalar():
        return True
    stored = None
    if db.execute(text("SELECT to_regclass('parcel_zone_plu_version')")).scalar():
        stored = db.execute(text("SELECT sig FROM parcel_zone_plu_version LIMIT 1")).scalar()
    return stored != _parcel_zone_plu_signature(db)


def build_parcel_zone_plu(db: Session) -> int:
    """M6.1 item 1 — table dérivée `parcel_zone_plu` (idu PK, zone_lib, zone_fam) : la zone
    PLU DOMINANTE par surface d'intersection (spatial_layers kind='plu_gpu_zone', dédoublonné
    M6-2b). `zone_lib` = CODE COURT de zone (« U1e », « 1AUc ») dérivé du 1er token de
    `attrs.libelle` (source FIABLE du code fin, alignée sur la faisabilité) ; repli sur l'ancienne
    heuristique `name` quand libelle est absent. Correctif ingestion (arbitrage RE-RUN pt2.4) : le
    `name` GPU est hétérogène (parfois libelong « Zone urbaine… », parfois ID numérique Cilaos) →
    8 communes avaient leur zone_lib réduit à la FAMILLE (U/AU) ou à un ID, rendant la calibration
    au_statut/affichage inerte. `zone_fam` = famille dérivée du typezone (AU* → AU,
    U* → U, A, N, sinon autre). Géométries validées une fois par zone — appelée par
    build_mvt_table SI la table est absente, jointe ensuite en LEFT JOIN (une parcelle hors
    zonage GPU n'apparaît pas ici → colonnes NULL côté tuiles/geojson)."""
    db.execute(text("SET statement_timeout = 0"))
    db.execute(text("DROP TABLE IF EXISTS parcel_zone_plu"))
    # Matérialiser les CTE valide chaque zone une seule fois : leur inlining
    # refaisait ST_MakeValid pour chaque intersection parcellaire (millions d'appels).
    # ST_MakeValid sur les 5 848 zones (une géométrie GPU invalide ferait échouer
    # ST_Intersection) ; la jointure s'appuie sur idx_parcels_geom_2975 (nested loop côté zones).
    db.execute(text("""
        CREATE TABLE parcel_zone_plu AS
        WITH z0 AS MATERIALIZED (
            SELECT name, subtype, ST_MakeValid(geom_2975) AS g,
                   rtrim(split_part(btrim(name), ' ', 1), ':') AS tok,
                   -- SOURCE FIABLE du code fin (arbitrage RE-RUN pt2.4/ingestion) : le GPU met le
                   -- code court dans attrs.libelle (Ud, 1AUb, Uf…), alors que `name` est hétérogène
                   -- (parfois le libelong « Zone urbaine mixte… », parfois un ID numérique Cilaos).
                   -- On prend le 1er token du libelle (strip des suffixes OAP/secteur « 1AUa oap3 »
                   -- → « 1AUa », « Nto 1 » → « Nto »). MÊME source que la faisabilité (faisabilite/db.py
                   -- _CTX : COALESCE(attrs->>'libelle',…)) → parcel_zone_plu cesse de diverger d'elle.
                   rtrim(split_part(btrim(attrs->>'libelle'), ' ', 1), ':') AS lib_tok,
                   -- libellé COMPLET conservé (pt3 Vic) : le suffixe OAP (« 1AUa oap3 ») n'est PAS du
                   -- bruit — l'OAP prévaut sur le règlement ; on garde l'info pour le branchement OAP.
                   NULLIF(btrim(attrs->>'libelle'), '') AS lib_full,
                   CASE WHEN subtype ILIKE 'AU%' THEN 'AU'
                        WHEN subtype ILIKE 'U%'  THEN 'U'
                        WHEN subtype = 'A'       THEN 'A'
                        WHEN subtype = 'N'       THEN 'N'
                        ELSE 'autre' END AS fam
            FROM spatial_layers WHERE kind = 'plu_gpu_zone'
        ), z AS MATERIALIZED (
            SELECT g, CAST(fam AS varchar) AS fam, lib_full,
                   -- libelle (1er token) PRIORITAIRE ; repli sur l'ancienne heuristique name/tok/fam
                   -- (inchangée) quand libelle est absent → aucune régression là où name suffisait.
                   CAST(COALESCE(NULLIF(lib_tok, ''),
                        CASE WHEN name NOT LIKE '% %' THEN name
                             WHEN length(tok) BETWEEN 1 AND 10 AND (
                                  (fam = 'AU' AND tok ~* '^[0-9]{0,2}AU')
                               OR (fam = 'U'  AND tok ~* '^[0-9]{0,2}U')
                               OR (fam = 'A'  AND tok ~* '^A')
                               OR (fam = 'N'  AND tok ~* '^N'))
                             THEN tok ELSE fam END) AS varchar) AS lib
            FROM z0
        )
        SELECT DISTINCT ON (p.idu)
               p.idu, z.lib AS zone_lib, z.fam AS zone_fam, z.lib_full AS zone_libelle,
               -- M99 (arbitrage Vic) : clé NORMALISÉE du filtre, graphie réglementaire MAJUSCULE.
               -- La casse mixte est une graphie de canal d'ingestion (coexistence intra-commune
               -- nulle, règlement toujours en majuscules — AUDIT_M99_ZONAGE.md). zone_lib
               -- d'origine est CONSERVÉ (la fiche affiche la graphie officielle de sa commune) ;
               -- zone_filtre est LE critère servi au filtre — un critère, un endroit (ici).
               upper(z.lib) AS zone_filtre
        FROM parcels p
        JOIN z ON p.geom_2975 && z.g AND ST_Intersects(p.geom_2975, z.g)
        ORDER BY p.idu, ST_Area(ST_Intersection(p.geom_2975, z.g)) DESC
    """))
    db.execute(text("ALTER TABLE parcel_zone_plu ADD PRIMARY KEY (idu)"))
    db.execute(text("ANALYZE parcel_zone_plu"))
    n = db.execute(text("SELECT count(*) FROM parcel_zone_plu")).scalar() or 0
    # CHASSE-INVARIANTS-FIX-1 Lot 4 (E-02) — mémorise la signature des entrées : la prochaine
    # construction de tuiles saura si parcels/zones PLU ont bougé (péremption), au lieu de ne jamais
    # reconstruire tant que la table n'est pas vide.
    db.execute(text("CREATE TABLE IF NOT EXISTS parcel_zone_plu_version "
                    "(sig text, built_at timestamptz NOT NULL DEFAULT now())"))
    db.execute(text("DELETE FROM parcel_zone_plu_version"))
    db.execute(text("INSERT INTO parcel_zone_plu_version (sig) VALUES (:v)"),
               {"v": _parcel_zone_plu_signature(db)})
    db.commit()
    return int(n)


def build_parcel_adresse(db: Session) -> int:
    """M6.2 perf — table dérivée `parcel_adresse` (idu PK, ban_voie/ban_cp/ban_commune) : la
    MEILLEURE adresse BAN par parcelle, matérialisée une fois. Élimine le LATERAL par parcelle
    (regexp + tri, ~5,4 s pour 21k parcelles en mode commune) qui pesait sur geojson/liste/CSV.
    Sélection STRICTEMENT identique au lateral (_BAN_ORDER) via DISTINCT ON → mêmes adresses.
    Rebuild rapide (~1,5 s pour 257k) ; à relancer si la BAN est ré-ingérée (build-mvt le fait)."""
    if not db.execute(text("SELECT to_regclass('adresse_parcelles') IS NOT NULL"
                           " AND to_regclass('adresses') IS NOT NULL")).scalar():
        return 0
    db.execute(text("DROP TABLE IF EXISTS parcel_adresse"))
    db.execute(text(r"""
        CREATE TABLE parcel_adresse AS
        SELECT DISTINCT ON (ap.idu) ap.idu,
               trim(concat_ws(' ', a.numero, a.rep, a.voie)) AS ban_voie,
               a.code_postal AS ban_cp, a.commune AS ban_commune
        FROM adresse_parcelles ap JOIN adresses a ON a.id_ban = ap.id_ban
        ORDER BY ap.idu, (ap.source = 'principal') DESC, (a.numero IS NULL),
                 NULLIF(regexp_replace(a.numero, '\D', '', 'g'), '')::int NULLS LAST, a.id_ban
    """))
    db.execute(text("ALTER TABLE parcel_adresse ADD PRIMARY KEY (idu)"))
    db.execute(text("ANALYZE parcel_adresse"))
    n = db.execute(text("SELECT count(*) FROM parcel_adresse")).scalar() or 0
    db.commit()
    return int(n)


def build_mvt_table(db: Session, run_label: str | None = None) -> int:
    """(Re)construit la table matérialisée servie en tuiles. À lancer APRÈS un run de scoring
    (le script d'extension île le fait) ; idempotent, ~1-2 min pour 431k parcelles."""
    if run_label is None:
        run_label = runs.current()
    # COHÉRENCE-RUN-1 (C1) — la carte EMBARQUE le tier v2 du run servi (`:v2run` = run_label) MAIS
    # l'étage 0 / flags / événements viennent de la CASCADE, qui peut être empruntée (q_v14 →
    # q_v13_sources1). Sans ça, le JOIN sur `dryrun_parcel_evaluations` (run_label = q_v14, 0 ligne)
    # bâtissait une `mvt_parcels` VIDE (constat lot A). On LIT donc la cascade au run résolu.
    from ..bascule_flux import resoudre_cascade_run
    cascade_run, _ = resoudre_cascade_run(db, run_label)
    cascade_run = cascade_run or run_label
    # M6.1 : le zonage PLU par parcelle est un prérequis des tuiles — construit une seule fois
    # (long) puis réutilisé tel quel à chaque rebuild (le zonage ne bouge pas avec les runs).
    # FIX-C6 (GB-049 étendu) — le heal crée un STUB VIDE de parcel_zone_plu (pour qu'une base
    # neuve ne 500 pas sur les ~20 lecteurs) ; on déclenche donc le vrai build si la table est
    # absente OU VIDE (le build fait DROP+CREATE AS, le stub est remplacé sans dommage).
    # CHASSE-INVARIANTS-FIX-1 Lot 4 (E-02) — ET SI ELLE EST PÉRIMÉE : parcels ou zones PLU ont
    # changé depuis le dernier build (signature des entrées) → 2 901 parcelles zonables restaient
    # orphelines (carte ≠ fiche). On reconstruit sur le vrai signal, plus seulement « table vide ».
    if parcel_zone_plu_perimee(db):
        build_parcel_zone_plu(db)
    # M6.2 : adresse BAN matérialisée (rapide) — reconstruite à chaque build-mvt (suit la BAN).
    build_parcel_adresse(db)
    db.execute(text("DROP TABLE IF EXISTS mvt_parcels"))
    # correctif M5 (verdict) : tier v2 embarqué dans les tuiles — la carte colore par le
    # verdict effectif (tier v2 quand un run existe, étage 0 du run servi prime).
    # M-L : le run v2 embarqué est ÉPINGLÉ au label servi (Q_A_RUN_LABEL = RUN, source unique
    # de vérité) — MÊME règle que la fiche (`score_v2._served_run`). Plus jamais « le dernier par
    # computed_at » : un run CANDIDAT calculé après le servi bâtirait les tuiles sur le mauvais
    # run et la carte contredirait la fiche. Label absent → échec bruyant, pas de repli silencieux.
    v2run = db.execute(text(
        "SELECT run_id FROM p_score_v2_runs WHERE run_id = :r"), {"r": run_label}).scalar()
    if v2run is None:
        raise RuntimeError(
            f"run servi « {run_label} » absent de p_score_v2_runs — "
            "lancer `labuse score-v2` ou vérifier LABUSE_SERVED_RUN.")
    # CLASSEMENT-USAGE-1 — 3e porte SDP (zone fermée au verdict), reproduite ICI pour que la carte
    # serve la MÊME SDP que la fiche. Conditionnelle : si les caches de constructibilité / statut AU
    # manquent (base de test nue), on n'ajoute ni jointure ni condition → comportement d'avant.
    _has_gate = bool(db.execute(text(
        "SELECT to_regclass('parcel_constructibilite') IS NOT NULL "
        "AND to_regclass('parcel_au_statut') IS NOT NULL")).scalar())
    if _has_gate:
        from ..faisabilite.potentiel_batir import sql_zone_fermee_verdict
        _fermee_join = ("LEFT JOIN parcel_constructibilite pc ON pc.parcel_id = p.id "
                        "LEFT JOIN parcel_au_statut au ON au.parcel_id = p.id")
        _fermee_cond = "AND NOT " + sql_zone_fermee_verdict("pc", "au")
    else:
        _fermee_join = _fermee_cond = ""
    db.execute(text(f"""
        CREATE TABLE mvt_parcels AS
        SELECT p.id, p.idu, p.commune,
               -- CHASSE-DONNEES-FIX-1 (Lot 1) — la tuile bake la surface de TERRAIN servie
               -- (contenance|dessin, comme fiche/liste/geojson/KMZ/partenaire), plus le dessin brut :
               -- le survol carte disait 27 156 m² quand la fiche sert 25 633 (CW0658, +5,9 %).
               round(COALESCE(p.contenance_m2, p.surface_m2))::int AS surface_m2,
               -- le drapeau d'incertitude (contenance ≷ ×2 du dessin) porté par la tuile aussi —
               -- aucun lecteur de masse ne le portait (DV0285 : carte 117 505 m², fiche 1 m²).
               (p.contenance_m2 IS NOT NULL AND p.surface_m2 IS NOT NULL AND p.surface_m2 > 0
                AND (p.contenance_m2 < p.surface_m2 / 2.0
                     OR p.contenance_m2 > 2.0 * p.surface_m2)) AS surface_incertaine,
               ST_Transform(p.geom, 3857) AS geom_3857,
               -- M48 (F4) : `matrice_statut` (v1 morte) N'EST PLUS bakée comme `status` — elle
               -- contredisait tier_v2. La carte colore par tier_v2 (+ etage0). `d.status` ci-dessous
               -- reste le statut d'EXCLUSION (exclue/faux_positif) qui alimente etage0, pas la matrice.
               -- M129-B : q/a (matrice morte) retirés des tuiles
               s2.tier AS tier_v2, s2.rang AS rang_v2, s2.mult_base AS mult_v2,
               (d.status IN ('exclue', 'faux_positif_probable'))::int AS etage0,
               -- COHERENCE-FIX-1 (banc après) — MÊME règle M125 que la fiche (« les lecteurs
               -- VIVANTS ne lisent que cause IS NULL ») : une ligne à cause (terrain_exigu,
               -- zone non constructible…) ne bake plus son 0 dans la tuile pendant que la fiche
               -- dit « non calculée » — 6 lignes FAUX-CLIENT « ∅ contre 0 » de l'audit.
               d.completeness_score,
               -- ECARTS-ZERO-1 — MÊME double porte que la fiche (_potentiel_transformation_block) :
               -- (1) cause résiduelle (M125, déjà là) ET (2) PRÉCÉDENCE DU SCORING — si score_labuse
               -- porte une cause (hors_classement : forêt publique, DPF, domaine inacquérable…) et que
               -- la cause résiduelle est nulle, la fiche sert ∅ : la tuile ne bake plus 77 m² de SDP là
               -- où la fiche n'en montre aucune (carte ↔ fiche, une seule valeur). Prend effet au
               -- prochain `rebuild_mvt_servies` (bascule / `labuse build-mvt`).
               -- CLASSEMENT-USAGE-1 — 3e porte : une ZONE FERMÉE à l'urbanisation (AU non ouverte,
               -- declasse_zone_fermee/non_constructible) ne bake plus de SDP dans la tuile, comme la
               -- fiche (`potentiel_batir`). Cas 97422000AX1253 (2AUe, 25 426 m²) + ses pareilles : la
               -- carte ↔ la fiche servent une seule valeur (∅). Prend effet au prochain `labuse build-mvt`.
               CASE WHEN r.cause IS NULL
                         AND NOT (sl.cause IS NOT NULL AND r.sdp_residuelle_m2 > 0)
                         """ + _fermee_cond + """
                    THEN r.sdp_residuelle_m2 END AS sdp_residuelle_m2,
               CASE WHEN r.cause IS NULL THEN r.sous_densite END AS sous_densite,
               CASE WHEN ev.parcel_id IS NOT NULL THEN 'rouge' END AS evenement,
               COALESCE(fl.flags, '') AS flags,
               zp.zone_lib, zp.zone_fam
        FROM parcels p
        JOIN dryrun_parcel_evaluations d ON d.parcel_id = p.id AND d.run_label = :run
        LEFT JOIN parcel_p_score_v2 s2 ON s2.parcelle_id = p.idu AND s2.run_id = :v2run
        LEFT JOIN score_labuse sl ON sl.parcel_id = p.id AND sl.run_label = :v2run
        LEFT JOIN parcel_zone_plu zp ON zp.idu = p.idu
        LEFT JOIN parcel_residuel r ON r.parcel_id = p.id
        """ + _fermee_join + f"""
        LEFT JOIN (SELECT DISTINCT parcel_id FROM dryrun_cascade_results
                   WHERE run_label = :run AND evenement = 'rouge') ev ON ev.parcel_id = p.id
        LEFT JOIN (SELECT parcel_id, string_agg(DISTINCT layer_name, ',') AS flags
                   FROM dryrun_cascade_results
                   WHERE run_label = :run AND (result = 'SOFT_FLAG'
                         OR (layer_name = 'abf' AND result = 'UNKNOWN'))
                   GROUP BY parcel_id) fl ON fl.parcel_id = p.id
        WHERE p.cadastre_disparue_le IS NULL   -- SOURCES-MAJ-1 : une parcelle sortie du cadastre ne peint plus
          -- CHASSE-FIX-1 (A-2) : plancher anti-sliver sur la surface SERVIE (contenance|dessin), le
          -- MÊME seuil que le compteur/liste/stats/geojson (_surface.SLIVER_MASK_SQL) → la carte et le
          -- compteur montrent le même total. Avant : AUCUN plancher ici → 638 slivers peints au z19.
          AND {_surface.SLIVER_MASK_SQL('p', str(_surface.MIN_DISPLAY_SURFACE_M2))}
    """), {"run": cascade_run, "v2run": v2run})  # C1 : :run = cascade (étage 0/flags), :v2run = score
    db.execute(text("CREATE INDEX mvt_parcels_gix ON mvt_parcels USING GIST (geom_3857)"))
    # M-L : index `mvt_parcels_status` SUPPRIMÉ — la colonne `status` n'est plus bakée depuis M48
    # (vestige d'avant M48 ; ce CREATE INDEX aurait levé au rebuild). Aucun index de remplacement :
    # `tier_v2` n'est QUE projeté (propriétés servies), jamais filtré/trié — le seul filtre à la
    # volée est spatial (`geom_3857 && env`), déjà couvert par le GIST ci-dessus.
    db.execute(text("ANALYZE mvt_parcels"))
    n = db.execute(text("SELECT count(*) FROM mvt_parcels")).scalar() or 0
    db.commit()
    _CACHE.clear()
    return int(n)


def build_parcel_flags_table(db: Session, run_label: str | None = None) -> dict:
    """M45 (P2) — DÉNORMALISE les vigilances (non-francs : SOFT_FLAG + abf/UNKNOWN) du run servi
    en une table (run_label, parcel_id, layer_name) INDEXÉE, pour que le filtre `flags` (vigilances
    par type) soit un PROBE indexé — le compteur île entière passait de 4-7 s à sous la barre.

    RUN-SCOPÉE : (re)bâtie dans le geste de bascule (comme les MVT), jamais à la main. GARDE DE
    COHÉRENCE : le compte par couche DOIT égaler la source (dryrun_cascade_results) — tout écart =
    REFUS bruyant (rollback + RuntimeError). Jamais une 2e vérité qui dérive en silence. Idempotent."""
    if run_label is None:
        run_label = runs.current()
    # COHÉRENCE-RUN-1 (C1) — parcel_flags est STAMPÉ du run servi (`:stamp`, ce que les lecteurs
    # filtrent) mais LIT la cascade au run résolu (`:cascade`, éventuellement emprunté q_v14 →
    # q_v13_sources1). Sans ça, un rebuild sur un run emprunteur écrivait 0 flag (constat lot A).
    from ..bascule_flux import resoudre_cascade_run
    cascade_run, _ = resoudre_cascade_run(db, run_label)
    cascade_run = cascade_run or run_label
    import time as _time
    t0 = _time.perf_counter()
    db.execute(text("DROP TABLE IF EXISTS parcel_flags"))
    db.execute(text("""
        CREATE TABLE parcel_flags AS
        SELECT DISTINCT CAST(:stamp AS varchar) AS run_label, parcel_id, layer_name
        FROM dryrun_cascade_results
        WHERE run_label = :cascade
          AND (result = 'SOFT_FLAG' OR (layer_name = 'abf' AND result = 'UNKNOWN'))
    """), {"stamp": run_label, "cascade": cascade_run})
    db.execute(text("CREATE INDEX parcel_flags_probe ON parcel_flags (run_label, layer_name, parcel_id)"))
    db.execute(text("ANALYZE parcel_flags"))
    # ── GARDE DE COHÉRENCE : par couche, parcel_flags (STAMP) == source cascade (DISTINCT parcelle) ──
    src = dict(db.execute(text(
        "SELECT layer_name, count(DISTINCT parcel_id) FROM dryrun_cascade_results "
        "WHERE run_label=:cascade AND (result='SOFT_FLAG' OR (layer_name='abf' AND result='UNKNOWN')) "
        "GROUP BY 1"), {"cascade": cascade_run}).all())
    got = dict(db.execute(text(
        "SELECT layer_name, count(*) FROM parcel_flags WHERE run_label=:stamp GROUP BY 1"),
        {"stamp": run_label}).all())
    ecarts = {k: (src.get(k), got.get(k)) for k in set(src) | set(got) if src.get(k) != got.get(k)}
    if ecarts:
        db.rollback()
        raise RuntimeError(f"parcel_flags INCOHÉRENT vs dryrun_cascade_results (couche: source/flags) : {ecarts}")
    n = db.execute(text("SELECT count(*) FROM parcel_flags")).scalar() or 0
    db.commit()
    return {"n": int(n), "couches": len(got), "coherence_ok": True,
            "seconds": round(_time.perf_counter() - t0, 2)}


def rebuild_mvt_servies(db: Session, run_label: str | None = None, log=lambda *_: None) -> dict:
    """GESTE UNIQUE de matérialisation carte (M48) — « un geste = tout ou rien ». À appeler DANS
    chaque bascule du run servi (après le re-score) ET par `labuse build-mvt` : plus jamais un
    re-score sans tuiles à jour (constat M48 : la bascule M39 a régénéré le golden mais PAS les
    tuiles → 4 tiers + 7 854 SDP périmés sur la carte). Reconstruit d'un bloc `mvt_parcels` +
    overlays + `parcel_flags` (M45) + `parcel_renouvellement` (M47) + `score_e` (M50) et enregistre
    `mvt_meta`. Point d'orchestration UNIQUE — le CLI n'en est plus qu'un mince appelant."""
    if run_label is None:
        run_label = runs.current()
    import time as _t
    from .. import renouvellement as _renouv
    from ..ingestion import score_e as _score_e
    from ..bascule_gardes import (check_coherence_renouvellement, check_coherence_run_fiche,
                                  check_peremption_tuiles, check_coherence_tables_run_scopees,
                                  check_sources_declarees, check_unicite_pm)
    t0 = _t.perf_counter()
    n = build_mvt_table(db, run_label)
    # COUCHES-RETRAIT-1 lot 3 — l'overlay MVT V1 (mvt_overlays : zonage/PPR île) est retiré : ces
    # couches sont servies par le tuyau (/map/tiles/{kind}). Plus de build_overlay_mvt ici.
    pf = build_parcel_flags_table(db, run_label)
    log(f"✓ parcel_flags : {pf['n']} paires sur {pf['couches']} couches · cohérence OK · {pf['seconds']} s.")
    rr = _renouv.build(db, run_label=run_label, commit=False)
    cr = check_coherence_renouvellement(session=db)
    log(f"✓ parcel_renouvellement : {rr['n']} parcelles (run {rr['run_label']}) · cohérence {cr['statut']}.")
    # M50 : score_e (bilan CA, run-scopé) rejoint le geste — plus la seule table servie montée par
    # une commande isolée `labuse score-e` (dette M47 : score_e avait servi 428 marges d'un run mort).
    se = _score_e.build_score_e(db, run=run_label, commit=False)
    log(f"✓ score_e : {se['total']} parcelles ({se['estimables']} estimables), run {run_label}.")
    db.execute(text("""CREATE TABLE IF NOT EXISTS mvt_meta
                       (key varchar(48) PRIMARY KEY, value varchar(64), updated_at timestamptz)"""))
    db.execute(text("""INSERT INTO mvt_meta (key, value, updated_at) VALUES ('run_label', :l, now())
                       ON CONFLICT (key) DO UPDATE SET value = :l, updated_at = now()"""), {"l": run_label})
    # COHERENCE-FIX-1 (lot A) — les tuiles portent AUSSI le run RÉSIDUEL sur lequel elles sont bâties
    # (clé de fraîcheur) : un `residuel-serve` vers un run aux computed_at ANCIENS ne serait pas vu
    # par la seule comparaison de dates (amont < carte_le) — la clé, si.
    from ..fraicheur_caches import residuel_seq_servi as _seq_servi
    _seq = _seq_servi(db)
    db.execute(text("""INSERT INTO mvt_meta (key, value, updated_at) VALUES ('residuel_seq', :s, now())
                       ON CONFLICT (key) DO UPDATE SET value = :s, updated_at = now()"""),
               {"s": str(_seq) if _seq is not None else ""})
    log(f"✓ mvt_parcels : {n} parcelles · {round(_t.perf_counter() - t0, 1)} s "
        f"(run {run_label}).")
    # M48 : garde de péremption DANS le point unique → CLI `build-mvt` ET bascules la voient (post-build
    # elle confirme la fraîcheur ; entre deux builds elle crie si un re-score hors geste a eu lieu).
    per = check_peremption_tuiles(session=db)
    # M50 : garde de cohérence de TOUTES les tables servies run-scopées (le point unique les voit
    # toutes) — assertion « plus aucune table servie ne peut être silencieusement périmée ».
    coh = check_coherence_tables_run_scopees(session=db)
    # FIX-FICHE F5 : garde des DEUX pointeurs de run de la fiche (cascade vs v2). Si le label servi est
    # présent en cascade mais absent de p_score_v2_runs, le verdict de fiche retombe en repli legacy
    # SILENCIEUX — la garde le crie (bruyante, non bloquante) au lieu de compter sur la chance.
    coh_fiche = check_coherence_run_fiche(session=db)
    # M-H : garde de traçabilité source ↔ couche (aucune couche spatial_layers sans data_source_id) —
    # dans la MÊME séquence que les autres gardes (bruyante, non bloquante).
    srcs = check_sources_declarees(session=db)
    # M-A : garde d'unicité du lien PM ↔ parcelle (sinon le build V sert un propriétaire arbitraire
    # pour un idu multi-lié) — même séquence, bruyante, non bloquante.
    upm = check_unicite_pm(session=db)
    # CARTE-VITESSE-2 lot A : pré-génère les tuiles z9-z11 de l'île À LA FIN du geste unique (après
    # mvt_meta) → jamais un rebuild sans tuiles île pré-chauffées. La couverture cadastre passe par
    # `build-mvt` → ce hook la couvre aussi. Non bloquant : un échec de warm ne casse pas le rebuild.
    try:
        warm = warm_parcel_tiles(db, log=log)
    except Exception as e:  # noqa: BLE001
        db.rollback()
        log(f"⚠ tiles-warm a échoué (non bloquant) : {e}")
        warm = {"tuiles": 0}
    # VITESSE-CARTE-FIX-1 (G2) — DANS le même geste unique : pré-chauffe z9-z11 des OVERLAYS LOURDS
    # (couches servies depuis les méga-polygones subdivisés tuyau_subdivise/tuyau_sup — exactement les
    # 0,5–2,5 s à froid de l'audit G2). Les couches légères (points, ICPE, communes) restent en lazy-fill
    # (cache persistant alimenté au 1er GET), génération rapide. Non bloquant comme le warm parcelles.
    try:
        from .couches_tuyau import registre as _reg_tuyau, warm_overlay_tiles
        # couches LOURDES pré-chauffées z9-z11 :
        #  · méga-polygones subdivisés (tuyau_subdivise / tuyau_sup) — les 0,5–2,5 s à froid de l'audit ;
        #  · `limites_parcelles` (table mvt_parcels) — contour cadastral COCHÉ PAR DÉFAUT sur l'île
        #    (donc payé à 100 % des boots), ~2 s à froid, 5,6 Mo : la pire tuile froide du boot.
        # EXCLUS : le bâti 3D (extrusion, HORS_PANNEAU, bbox au bouton 3D) et `zonage_parcelle`
        # (source minzoom 11 côté front → z9/z10 jamais demandées ; lazy-fill au 1er z11 suffit).
        reg_t = _reg_tuyau()
        lourds = [k for k, c in reg_t.items()
                  if c.geometrie != "extrusion" and k != "zonage_parcelle"
                  and (c.table in ("tuyau_subdivise", "tuyau_sup") or k == "limites_parcelles")]
        warm_ov = warm_overlay_tiles(db, log=log, kinds=lourds)
    except Exception as e:  # noqa: BLE001
        db.rollback()
        log(f"⚠ overlays-warm a échoué (non bloquant) : {e}")
        warm_ov = {"tuiles": 0}
    return {"n": n, "parcel_flags": pf["n"], "renouvellement": rr["n"],
            "score_e": se["total"], "renouv_coherence": cr["statut"], "peremption_ok": per["ok"],
            "tables_coherence": coh, "run_fiche": coh_fiche.get("statut"), "sources_declarees": srcs,
            "unicite_pm": upm, "run_label": run_label, "tuiles_prechauffees": warm.get("tuiles", 0),
            "overlays_prechauffes": warm_ov.get("tuiles", 0)}


#: ALGO-FIX-1 (point 4) — seuil au-delà duquel la bascule N'ENCHAÎNE PAS le rebuild île (elle crée
#: une ligne « À faire » bloquante à la place). 15 min = décision du mandat.
SEUIL_RECONSTRUCTION_MIN = 15


def mesurer_rebuild_commune(db: Session, commune: str | None = None,
                            run_label: str | None = None) -> dict:
    """ALGO-FIX-1 (point 4) — MESURE le coût d'un rebuild de tuiles sur UNE commune, dans une TABLE
    TEMPORAIRE (jamais `mvt_parcels` servie), et EXTRAPOLE la durée de l'île entière au prorata du
    nombre de parcelles. Aucune écriture servie : la table temp disparaît en fin de session. Sert à
    la bascule pour décider d'ENCHAÎNER le rebuild (île < {SEUIL} min) ou de poser une ligne « À faire »
    bloquante. `commune` None → la commune la PLUS PEUPLÉE (mesure stable, prorata linéaire)."""
    import time as _t
    if run_label is None:
        run_label = runs.current()
    from ..bascule_flux import resoudre_cascade_run
    cascade_run, _ = resoudre_cascade_run(db, run_label)
    cascade_run = cascade_run or run_label
    v2run = db.execute(text(
        "SELECT run_id FROM p_score_v2_runs WHERE run_id = :r"), {"r": run_label}).scalar()
    if v2run is None:
        return {"mesure_ok": False, "motif": f"run « {run_label} » absent de p_score_v2_runs"}
    n_ile = db.execute(text("SELECT count(*) FROM parcels")).scalar() or 0
    if commune is None:
        commune = db.execute(text(
            "SELECT commune FROM parcels WHERE commune IS NOT NULL "
            "GROUP BY commune ORDER BY count(*) DESC LIMIT 1")).scalar()
    n_commune = db.execute(text(
        "SELECT count(*) FROM parcels WHERE commune = :c"), {"c": commune}).scalar() or 0
    if not n_commune:
        return {"mesure_ok": False, "motif": f"commune « {commune} » sans parcelle"}
    t0 = _t.perf_counter()
    # MÊME requête que build_mvt_table, SCOPÉE commune, dans une table TEMPORAIRE (ON COMMIT DROP :
    # jamais persistée, jamais servie). On mesure le cœur (mvt_parcels), le poste dominant du rebuild.
    db.execute(text("DROP TABLE IF EXISTS _algofix_mvt_mesure"))
    db.execute(text("""
        CREATE TEMPORARY TABLE _algofix_mvt_mesure ON COMMIT DROP AS
        SELECT p.id, p.idu, p.commune, p.surface_m2,
               ST_Transform(p.geom, 3857) AS geom_3857,
               s2.tier AS tier_v2, s2.rang AS rang_v2,
               (d.status IN ('exclue', 'faux_positif_probable'))::int AS etage0,
               r.sdp_residuelle_m2
        FROM parcels p
        JOIN dryrun_parcel_evaluations d ON d.parcel_id = p.id AND d.run_label = :run
        LEFT JOIN parcel_p_score_v2 s2 ON s2.parcelle_id = p.idu AND s2.run_id = :v2run
        LEFT JOIN parcel_residuel r ON r.parcel_id = p.id
        WHERE p.commune = :c
    """), {"run": cascade_run, "v2run": v2run, "c": commune})
    n_mesure = db.execute(text("SELECT count(*) FROM _algofix_mvt_mesure")).scalar() or 0
    duree_commune_s = _t.perf_counter() - t0
    db.execute(text("DROP TABLE IF EXISTS _algofix_mvt_mesure"))
    db.rollback()   # aucune trace : ni table temp, ni verrou — pur banc de mesure
    par_parcelle = duree_commune_s / n_commune if n_commune else 0.0
    estimation_ile_s = par_parcelle * n_ile
    return {"mesure_ok": True, "commune": commune, "n_commune": int(n_commune),
            "n_mesure": int(n_mesure), "n_ile": int(n_ile),
            "duree_commune_s": round(duree_commune_s, 2),
            "estimation_ile_s": round(estimation_ile_s, 1),
            "estimation_ile_min": round(estimation_ile_s / 60.0, 1),
            "tient_en_15min": estimation_ile_s <= SEUIL_RECONSTRUCTION_MIN * 60}


def planifier_reconstruction_tuiles(db: Session, run_label: str | None = None) -> dict:
    """ALGO-FIX-1 (point 4) — DÉCISION de la bascule pour les tuiles : mesure une commune (temp),
    extrapole l'île ; si l'île tient en < {SEUIL} min → « enchainer » (la bascule lance le rebuild) ;
    sinon → « bloquer » (ligne « À faire » bloquante + carte signalée périmée). Mesure impossible
    (run non scoré, base de test) → « enchainer » prudent par défaut (jamais d'oubli silencieux de
    rebuild) avec le motif."""
    if run_label is None:
        run_label = runs.current()
    m = mesurer_rebuild_commune(db, run_label=run_label)
    if not m.get("mesure_ok"):
        return {"strategie": "enchainer", "mesure": m,
                "raison": f"mesure impossible ({m.get('motif')}) — rebuild enchaîné par prudence."}
    if m["tient_en_15min"]:
        return {"strategie": "enchainer", "mesure": m,
                "raison": f"île estimée à {m['estimation_ile_min']} min (< {SEUIL_RECONSTRUCTION_MIN}) "
                          f"→ rebuild enchaîné par la bascule."}
    return {"strategie": "bloquer", "mesure": m,
            "raison": f"île estimée à {m['estimation_ile_min']} min (≥ {SEUIL_RECONSTRUCTION_MIN}) "
                      f"→ ligne « À faire » bloquante + carte signalée non à jour.",
            "duree_estimee_min": m["estimation_ile_min"]}


def tuiles_etat(db: Session) -> dict:
    """COHERENCE-FIX-1 (lot A) — LE prédicat UNIQUE de péremption des tuiles, partagé par
    `/map/tiles/meta` (bandeau carte), l'onglet « À faire » (dashboard `_tuiles_af`) et
    `/sante/fraicheur` + `labuse rebuild` — un seul mécanisme, jamais deux définitions.
    Périmé si : (a) run carte ≠ run servi ; (b) run résiduel au build ≠ résiduel servi (clé
    posée par rebuild_mvt_servies — attrape un `residuel-serve` vers un run plus ANCIEN que
    les dates ne voient pas) ; (c) amont recalculé depuis le build (règle FIX-CARTE T1)."""
    run_carte = carte_le = amont_le = seq_carte = None
    if db.execute(text("SELECT to_regclass('mvt_meta')")).scalar():
        row = db.execute(text(
            "SELECT value, updated_at FROM mvt_meta WHERE key = 'run_label'")).mappings().first()
        if row:
            run_carte, carte_le = row["value"], row["updated_at"]
        s = db.execute(text("SELECT value FROM mvt_meta WHERE key = 'residuel_seq'")).scalar()
        seq_carte = int(s) if s not in (None, "") else None
    run_servi = runs.current()
    from ..fraicheur_caches import residuel_seq_servi as _seq_servi
    seq_servi = _seq_servi(db)
    perime, motif, motif_detail = False, None, None
    if run_carte and carte_le is not None:
        sc = db.execute(text(
            "SELECT max(computed_at) FROM parcel_p_score_v2 WHERE run_id = :r"),
            {"r": run_carte}).scalar()
        rs = db.execute(text("SELECT max(computed_at) FROM parcel_residuel")).scalar()
        amont = max([d for d in (sc, rs) if d is not None], default=None)
        if amont is not None:
            amont_le = amont
        if run_carte != run_servi:
            perime, motif = True, "run"
            motif_detail = f"tuiles bâties sur « {run_carte} », l'app sert « {run_servi} »"
        elif seq_carte is not None and seq_servi is not None and seq_carte != seq_servi:
            perime, motif = True, "residuel"
            motif_detail = f"tuiles bâties sur le résiduel seq {seq_carte}, servi = seq {seq_servi}"
        elif amont is not None and amont > carte_le:
            perime, motif = True, "amont"
            motif_detail = "le résiduel/le score servi a été recalculé depuis le build des tuiles"
    elif run_carte is None:
        perime, motif, motif_detail = True, "absent", "mvt_parcels jamais bâtie"
    return {"perime": perime, "motif": motif, "motif_detail": motif_detail,
            "run_carte": run_carte, "run_servi": run_servi,
            "carte_le": carte_le.isoformat() if carte_le else None,
            "amont_le": amont_le.isoformat() if amont_le else None,
            "cle_attendue": f"run={run_servi}|residuel=seq{seq_servi}",
            "cle_reelle": f"run={run_carte}|residuel=seq{seq_carte}"}


# cache LRU en mémoire (les tuiles sont chères à générer et très re-demandées en navigation)
# CARTE-VITESSE-2 lot C : le LRU mémorise (octets, ETag) pour ne pas recalculer le md5 à chaque
# service d'une tuile chaude (l'ETag alimente la revalidation conditionnelle 304, cf. _tile_response).
_CACHE: OrderedDict[tuple, tuple[bytes, str]] = OrderedDict()
_CACHE_MAX = 4096
# M6.2 perf : cache navigateur des tuiles (le contenu ne change qu'au build-mvt). Appliqué
# AUSSI au chemin servi depuis le cache LRU serveur — il l'omettait, donc le navigateur
# re-téléchargeait les tuiles CHAUDES à chaque navigation.
# B1.3 : 1 h de fraîcheur + 24 h de grâce (stale-while-revalidate) — les tuiles ne changent
# qu'au build-mvt (post-run) ; le navigateur repeint instantanément et revalide en fond.
_TILE_HEADERS = {"Cache-Control": "public, max-age=3600, stale-while-revalidate=86400"}

# FIX-CARTE T3 — VERSION des tuiles servies = mvt_meta.updated_at (change à CHAQUE build-mvt).
# Elle entre dans la CLÉ du cache LRU : un rebuild (process CLI distinct) change la version →
# les octets périmés ne sont PLUS jamais retrouvés en cache (invalidation qui traverse le process,
# sans redémarrage). Lecture mémoïsée (TTL court) pour ne pas frapper la DB à chaque tuile.
_VERSION: dict = {"v": "", "at": -1e9}
_VERSION_TTL_S = 60.0            # COUCHES-RECETTE-1 : rafraîchie au plus toutes les 60 s
_VERSION_LOCK = threading.Lock()


def _mvt_version(db: Session) -> str:
    """COUCHES-RECETTE-1 — même garde single-flight que le tuyau (couches_tuyau._version) : un viewport
    charge des dizaines de tuiles ; sans verrou, à l'expiration du TTL elles frappaient TOUTES `mvt_meta`
    en même temps (stampede) → pression sur le pool. Un seul thread rafraîchit (TTL 60 s), les autres
    servent la version en cache."""
    now = time.monotonic()
    if now - _VERSION["at"] <= _VERSION_TTL_S:
        return _VERSION["v"]
    if not _VERSION_LOCK.acquire(blocking=_VERSION["at"] < 0):
        return _VERSION["v"]
    try:
        if time.monotonic() - _VERSION["at"] > _VERSION_TTL_S:
            v = db.execute(text(
                "SELECT to_char(updated_at, 'YYYYMMDDHH24MISSMS') FROM mvt_meta WHERE key = 'run_label'")).scalar()
            _VERSION["v"] = v or ""
            _VERSION["at"] = time.monotonic()
    finally:
        _VERSION_LOCK.release()
    return _VERSION["v"]


def _mvt_has_zone(db: Session) -> bool:
    """La table mvt_parcels SERVIE porte-t-elle zone_lib/zone_fam (build post-M6.1) ?"""
    return bool(db.execute(text(
        "SELECT 1 FROM information_schema.columns "
        "WHERE table_name = 'mvt_parcels' AND column_name = 'zone_fam'")).scalar())


def _parcel_tile_bytes(db: Session, z: int, x: int, y: int) -> bytes:
    """CARTE-VITESSE-2 lot A — SEUL point qui construit les octets d'une tuile `parcels`.
    Utilisé PAR LA ROUTE (à la volée, z≥12) ET par `warm_parcel_tiles` (pré-génération z9-z11) :
    même SQL, mêmes paliers de simplification, mêmes propriétés → octets STRICTEMENT identiques,
    quel que soit le chemin. Ne touche NI le LRU NI la table de cache (le décide l'appelant)."""
    exists = db.execute(text("SELECT to_regclass('mvt_parcels')")).scalar()
    if not exists:
        return b""  # table pas encore construite (run en cours)
    # table d'avant le correctif M5 (sans tier_v2) : repli legacy jusqu'au `labuse build-mvt`
    has_v2 = db.execute(text(
        "SELECT 1 FROM information_schema.columns "
        "WHERE table_name = 'mvt_parcels' AND column_name = 'tier_v2'")).scalar()
    # M6.1 : table d'avant l'item 1 (sans zone_lib/zone_fam) : repli — les tuiles embarqueront
    # le zonage au prochain `labuse build-mvt` (bascule q_v5), RIEN ne casse d'ici là.
    has_zone = _mvt_has_zone(db)
    # R1 (revue Vic n°2 : le cadastre d'abord) — TOUTES les parcelles dès z9, simplification
    # par palier pour tenir les poids. BLOC B (B1.3) : paliers recalibrés sur mesure réelle
    # (tuile centrale z9 = 5,6 Mo avec 10 m/4096) — à z9 1 px ≈ 285 m, la tolérance suit le
    # pixel et l'extent descend à 1024 (4 unités/px : les parcelles sub-pixel se quantifient,
    # l'aspect de la trame est inchangé — vérifié capture avant/après). Mesures : z9 5,57 Mo
    # → 0,61 Mo · z10 5,68 → 1,33 · z11 2,73 → 1,59. z12+ inchangé (brut, extent 4096).
    # G1-LOT3 — palier z8 : la carte est bornée à minZoom 8 (MapView `minZoom: 8`, « sous z8 l'île
    # déborde du cadre »). Le floor maxBounds MONTE avec le canvas (1440×900 → z9.4, 4K → z11.1), donc
    # z8 n'est atteint que par un petit canvas (fenêtre réduite / zoom navigateur) — mais z8 EST le
    # plancher dur, et sous z9 la route renvoyait 204 → l'île perdait parcelles+maillage = « île noire »
    # (essai 1 du lot 3). On sert donc z8. Tolérance 120 m : à z8 1 px ≈ 570 m, soit le DOUBLE de z9
    # (285 m/60 m) → même tolérance visuelle (~0,2 px) que z9, extension cohérente du même LOD. Mesuré
    # ≈ 0,10 Mo gz (cf. G1-MESURE §4), ride sur la tuile z8 unique de l'île (8/167/143), à la volée.
    simplify = {8: 120, 9: 60, 10: 30, 11: 15}.get(z, 0)
    # G1-LOT3 CORRECTIF « ZONES NOIRES » — extent 4096 dès z9 (était 1024 à z≤11). L'extent 1024
    # (≈ 5–19 m/unité à z9–z11) QUANTIFIAIT les parcelles de taille moyenne jusqu'à les rendre
    # dégénérées → ST_AsMVTGeom les ÉCARTE → dans les secteurs peu denses (hauts de l'île) une tuile
    # de maillage pouvait perdre l'essentiel de ses parcelles : zone VIDE à frontière droite (bord de
    # tuile), persistante, qui ne « s'affichait » qu'à z12 (où l'extent passait déjà à 4096). Ce
    # maillage LOD ne portait l'île QUE depuis le lot 2 (overlay `limites_parcelles` éteint) → le trou
    # n'existait pas sur main (overlay full-res). Couverture restaurée (overlay z11 9243 features vs
    # parcels-ile 1024→7276 / **4096→8828**, z10 76 %→8 % de pertes, z9 89 %→29 % = reste sub-pixel).
    # La simplification par palier RESTE (elle n'écarte que le détail sous le pixel → poids maîtrisé :
    # ouverture z9 ≈ 0,3→1,4 Mo br, toujours << overlay doublon 3,2 Mo). z8 garde 1024 (dézoom
    # extrême, tout y est sous-pixel : aucune parcelle visible n'est écartée). ⚠ purge du cache
    # z9-z11 requise après ce changement (tuiles cachées encore en extent 1024).
    extent = 1024 if z <= 8 else 4096
    buffer = max(extent // 64, 8)
    geom_expr = (f"ST_SimplifyPreserveTopology(m.geom_3857, {simplify})" if simplify
                 else "m.geom_3857")
    # z ≤ 11 : tuiles MAIGRES (status + commune seulement — 24 et 4 valeurs distinctes,
    # dédupliquées par l'encodage MVT). Les 13 propriétés complètes (idu unique en tête)
    # pesaient 15 Mo/tuile à z9 ; le clic passe par /parcels/at, le ping vole à z16.
    # tier_v2/etage0 dans les tuiles maigres aussi : c'est la couleur (verdict effectif)
    v2_props = "m.tier_v2, m.etage0, " if has_v2 else ""
    v2_props_full = "m.tier_v2, m.rang_v2, m.mult_v2, m.etage0, " if has_v2 else ""
    # zone_fam dans les tuiles maigres aussi (5 valeurs distinctes, dédupliquées par le MVT) :
    # c'est la COULEUR de la couche « Zonage PLU (parcelles) », visible dès z9 en mode île.
    zone_props = "m.zone_fam, " if has_zone else ""
    # FIX-CARTE T2 : `zone_lib` (libellé précis, texte) DIFFÉRÉ à z≥14 — il ne sert qu'au label z16
    # (sur-zoom de z15) et au popup au clic ; à z12-13 le popup retombe sur la famille (zone_fam gardée).
    zone_props_full = (("m.zone_lib, m.zone_fam, " if z >= 14 else "m.zone_fam, ") if has_zone else "")
    # M48 (F4) : `m.status` (matrice morte) retiré des propriétés servies — la carte lit tier_v2/etage0.
    # FIX-CARTE T2 : `m.flags` RETIRÉ des tuiles (CSV, 15 191 valeurs distinctes = la propriété texte la
    # plus lourde). Le filtre flags de la carte passe désormais par le repli serveur (getFiltreIdus,
    # motif M55-G) qui peint les IDU EXACTS ; la fiche/liste portent déjà les flags.
    props = (f"{v2_props}{zone_props}m.commune" if z <= 11 else
             "m.idu, m.commune, m.surface_m2, m.surface_incertaine, "  # M129-B : q/a retirés · M137-D : a_completude aussi · FIX-1 Lot 1 : surface terrain + drapeau
             f"{v2_props_full}{zone_props_full}"
             "m.completeness_score, m.sdp_residuelle_m2, "
             "m.sous_densite, m.evenement")
    # CARTE-VITESSE-2 lot A : `ORDER BY mvt.geom` dans l'agrégat → octets DÉTERMINISTES (le Parallel
    # Seq Scan renvoyait les lignes dans un ordre variable, donc l'encodage MVT différait à chaque
    # calcul — vérifié : deux calculs consécutifs de la MÊME tuile donnaient des md5 différents). L'ordre
    # des entités n'a AUCUN effet sur le rendu (mêmes pixels) ; il rend les tuiles reproductibles et donc
    # comparables (pré-génération == calcul à la volée == entre workers). `geom` est la colonne
    # géométrie consommée par ST_AsMVT → ordonner dessus n'ajoute aucune propriété à la tuile.
    # ⚠ G1 : le `ORDER BY` DOIT être en FIN d'arguments — `ST_AsMVT(mvt.* ORDER BY geom, 'parcels',
    # extent, 'geom')` fait avaler 'parcels'/extent/'geom' comme clés de tri → la tuile retombe au nom
    # `default` et extent 4096 (= le bug qui cassait `parcels-ile`, cf. docs/audit-2026-10/G1).
    # VITESSE-PROD-1 — départage TOTAL `mvt::text` après `mvt.geom` : le btree géométrie compare des
    # BOÎTES (égalités possibles) et l'égalité se départageait par l'ordre de scan → octets instables
    # sur certaines tuiles. Ordre total = octets reproductibles (cf. couches_tuyau._construire_tuile).
    data = db.execute(text(f"""
        WITH b AS (SELECT ST_TileEnvelope(:z, :x, :y) AS env),
        mvt AS (
SELECT ST_AsMVTGeom({geom_expr}, b.env, {extent}, {buffer}, true) AS geom,
                 {props}
          FROM mvt_parcels m, b
          WHERE m.geom_3857 && b.env
        )
        SELECT ST_AsMVT(mvt.*, 'parcels', {extent}, 'geom' ORDER BY mvt.geom, mvt::text) FROM mvt
    """), {"z": z, "x": x, "y": y}).scalar()
    return bytes(data) if data else b""


# ————————————— CARTE-VITESSE-2 lot A : cache PERSISTANT des tuiles z9-z11 —————————————
# Pourquoi une table et pas des fichiers : (1) le cache traverse les 5 workers uvicorn sans disque
# partagé ni chemin à configurer ; (2) même sauvegarde/réplication que le reste ; (3) invalidation
# transactionnelle avec le rebuild (`rebuild_mvt_servies`). Les z9-z11 de l'île = 26 tuiles (z9=4,
# z10=6, z11=16), figées entre deux `build-mvt` → un `ST_AsMVT` sur 40 166 parcelles (Seq Scan de
# `mvt_parcels`, l'index GiST ne sert pas à z9) devient un SELECT bytea indexé (~5 ms). z≥12 reste à
# la volée (l'index GiST porte, 43 ms). La colonne `version` = `mvt_meta.updated_at` (même horloge que
# le LRU) : après un rebuild, les lignes d'avant ne sont JAMAIS servies (WHERE version = courante).
_TILE_CACHE_DDL = """
CREATE TABLE IF NOT EXISTS mvt_tile_cache (
    version    varchar(64) NOT NULL,
    z          int NOT NULL,
    x          int NOT NULL,
    y          int NOT NULL,
    layer      varchar(32) NOT NULL DEFAULT 'parcels',
    data       bytea NOT NULL,
    etag       varchar(40) NOT NULL,
    built_at   timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (version, z, x, y, layer)
)"""

# VITESSE-PROD-1 — z12-z13 rejoignent le cache persistant (pré-générés au build ET alimentés au
# premier miss). Pourquoi : en prod (5 workers, LRU PAR process), chaque worker recalculait chaque
# tuile z≥12 à la volée à son premier passage — un pan à z13 = des dizaines de ST_AsMVT concurrents
# → pool saturé (effondrement du 06/10, cf. docs/audit-2026-10/VITESSE-PROD-1). z12-z13 = ~320
# tuiles sur l'île (ensemble BORNÉ, +~15 s de warm) ; z14-z15 restent à la volée (tuiles minuscules,
# ~1-30 ms après le correctif de prédicat SRID, et l'ensemble n'est plus borné raisonnablement).
_WARM_ZOOMS = (9, 10, 11, 12, 13)
_PERSIST_ZOOMS = _WARM_ZOOMS   # zooms lus/alimentés dans mvt_tile_cache par la route


def _etag(body: bytes) -> str:
    return hashlib.md5(body, usedforsecurity=False).hexdigest()  # hash de CONTENU (ETag), pas de sécurité


def _tile_cache_get(db: Session, version: str, z: int, x: int, y: int, layer: str = "parcels"):
    """Lit la tuile pré-générée (version courante). Retourne (data, etag) ou None. Tolère l'absence
    de table (pré-lot A / run en cours) sans bruit.

    VITESSE-CARTE-FIX-1 (G2) — `layer` généralise le mécanisme des parcelles aux 57 overlays du
    tuyau (couches_tuyau.couche_tuile) : MÊME table, MÊME clé (version, z, x, y, layer), MÊME lecture.
    Pour les overlays, `layer` = le kind-front (ppr, alea_mvt…) et `version` = la version du tuyau
    (run + fraîcheur spatial_layers). Défaut 'parcels' → les appelants parcelles sont inchangés."""
    try:
        row = db.execute(text(
            "SELECT data, etag FROM mvt_tile_cache "
            "WHERE version = :v AND z = :z AND x = :x AND y = :y AND layer = :l"),
            {"v": version, "z": z, "x": x, "y": y, "l": layer}).first()
    except Exception:
        db.rollback()
        return None
    if row is None:
        return None
    return bytes(row[0]), row[1]


def _tile_cache_put(db: Session, version: str, z: int, x: int, y: int, body: bytes, etag: str,
                    layer: str = "parcels") -> None:
    """Écrit (best-effort) une tuile dans le cache persistant. Sur le chemin GET c'est un bonus :
    un échec (course, table absente) ne doit jamais faire échouer la réponse.

    VITESSE-CARTE-FIX-1 (G2) — `layer` (défaut 'parcels') permet de stocker aussi les tuiles d'overlay
    (layer = kind-front) dans la MÊME table `mvt_tile_cache`, sans mécanisme parallèle."""
    try:
        db.execute(text("""
            INSERT INTO mvt_tile_cache (version, z, x, y, layer, data, etag)
            VALUES (:v, :z, :x, :y, :l, :d, :e)
            ON CONFLICT (version, z, x, y, layer) DO NOTHING"""),
            {"v": version, "z": z, "x": x, "y": y, "l": layer, "d": body, "e": etag})
        db.commit()
    except Exception:
        db.rollback()


def warm_parcel_tiles(db: Session, log=lambda *_: None) -> dict:
    """CARTE-VITESSE-2 lot A — pré-génère les tuiles `parcels` _WARM_ZOOMS (z9-z13 depuis
    VITESSE-PROD-1) couvrant l'île et les stocke
    dans `mvt_tile_cache` à la VERSION courante. Idempotente (ON CONFLICT DO NOTHING) et chronométrée.
    Appelée par `rebuild_mvt_servies` (après chaque build-mvt / bascule) et par `labuse tiles-warm`.
    Purge les versions périmées. Octets STRICTEMENT identiques à la route (même `_parcel_tile_bytes`)."""
    t0 = time.perf_counter()
    db.execute(text(_TILE_CACHE_DDL))
    db.commit()
    # Version LUE FRAÎCHE de mvt_meta (pas via _mvt_version, mémoïsé 60 s : après un rebuild dans le
    # même process il renverrait l'ancienne → on stockerait sous une version morte).
    version = db.execute(text(
        "SELECT to_char(updated_at, 'YYYYMMDDHH24MISSMS') FROM mvt_meta WHERE key = 'run_label'")).scalar() or ""
    if not version:
        log("⚠ pas de mvt_meta (build-mvt non joué) — rien à pré-chauffer.")
        return {"tuiles": 0, "version": "", "seconds": 0.0}
    # emprise réelle des parcelles → plages de tuiles XYZ par zoom (Web-Mercator, origine haut-gauche)
    ext = db.execute(text("SELECT ST_XMin(e), ST_XMax(e), ST_YMin(e), ST_YMax(e) "
                          "FROM (SELECT ST_Extent(geom_3857) e FROM mvt_parcels) t")).first()
    if not ext or ext[0] is None:
        log("⚠ mvt_parcels vide — rien à pré-chauffer.")
        return {"tuiles": 0, "version": version, "seconds": 0.0}
    xmin, xmax, ymin, ymax = ext
    W = 20037508.342789244
    n = 0
    for z in _WARM_ZOOMS:
        span = (2 * W) / (2 ** z)
        x0 = int((xmin + W) // span); x1 = int((xmax + W) // span)
        y0 = int((W - ymax) // span); y1 = int((W - ymin) // span)
        for x in range(x0, x1 + 1):
            for y in range(y0, y1 + 1):
                body = _parcel_tile_bytes(db, z, x, y)  # même octets que la route
                _tile_cache_put(db, version, z, x, y, body, _etag(body))
                n += 1
    # purge des versions périmées (garde uniquement la version servie)
    db.execute(text("DELETE FROM mvt_tile_cache WHERE version <> :v"), {"v": version})
    db.commit()
    secs = round(time.perf_counter() - t0, 2)
    log(f"✓ tiles-warm : {n} tuiles z9-z11 pré-générées (version {version}) · {secs} s.")
    return {"tuiles": n, "version": version, "seconds": secs}


@router.get("/map/tiles/meta")
def mvt_tiles_meta(db: Session = Depends(get_db)) -> dict:
    """Capacités ET FRAÎCHEUR des tuiles servies. Le front grise « Zonage PLU (parcelles) » si
    zone_fam absent, ET affiche la DATE de ce que la carte montre (`carte_le`) + un drapeau
    `perime` (FIX-CARTE T1). La péremption = tuiles bâties AVANT le dernier re-score/résiduel du
    run servi (la même règle que la garde de build check_peremption_tuiles) → visible au RUNTIME,
    pas seulement au build. Doctrine : la carte annonce la date de la donnée qu'elle peint."""
    # COHERENCE-FIX-1 (lot A) — le prédicat de péremption est UNIQUE (`tuiles_etat`) : la carte,
    # l'onglet « À faire » et /sante/fraicheur lisent la même règle (run ≠ servi, résiduel ≠ servi,
    # amont recalculé). Ici on ne fait que la SERVIR.
    et = tuiles_etat(db)
    run, carte_le, amont_le, perime = (et["run_carte"], et["carte_le"], et["amont_le"], et["perime"])
    # CARTE-VITESSE-2 lot A : fraîcheur du cache de tuiles pré-générées (built_at + nombre servi).
    tuiles_le = tuiles_n = None
    if db.execute(text("SELECT to_regclass('mvt_tile_cache')")).scalar() and run is not None:
        v = db.execute(text("SELECT to_char(updated_at, 'YYYYMMDDHH24MISSMS') FROM mvt_meta "
                            "WHERE key = 'run_label'")).scalar()
        tr = db.execute(text("SELECT max(built_at), count(*) FROM mvt_tile_cache WHERE version = :v"),
                        {"v": v}).first()
        if tr and tr[0] is not None:
            tuiles_le, tuiles_n = tr[0].isoformat(), tr[1]
    return {"run_label": run,
            "zonage_parcelle": _mvt_has_zone(db)
            if db.execute(text("SELECT to_regclass('mvt_parcels')")).scalar() else False,
            "carte_le": carte_le, "amont_le": amont_le,   # déjà isoformat (tuiles_etat)
            "perime": perime,
            "tuiles_prechauffees_le": tuiles_le, "tuiles_prechauffees_n": tuiles_n}


def _tile_response(request: Request, body: bytes, etag: str) -> Response:
    """CARTE-VITESSE-2 lot C (R3) — réponse tuile avec ETag FORT (hash du CONTENU, cf. _etag) et
    revalidation conditionnelle. L'audit CARTE-VITESSE-1 notait l'absence d'ETag sur cette route :
    le navigateur, une fois max-age écoulé (ou en revalidation SWR), re-téléchargeait la tuile
    ENTIÈRE même inchangée. Avec l'ETag, un `If-None-Match` correspondant renvoie **304** sans corps
    (~0 octet réseau) ; l'ETag change au rebuild-mvt (le contenu change) → invalidation propre. Un
    proxy amont (Caddy) peut de surcroît revalider/mettre en cache sur cette clé forte.

    G1 lot 3 — COMPRESSION. La tuile (protobuf) sort en **brotli** quand le client l'accepte
    (`Accept-Encoding: br`) — meilleur ratio que gzip sur le MVT binaire ; sinon on laisse passer
    le corps brut et le `GZipMiddleware` applique le **repli gzip**. On pose nous-même
    `Content-Encoding: br` → le middleware gzip ne ré-encode pas, et Caddy transmet tel quel
    (brotli bout-en-bout même sans module brotli côté Caddy). `Vary: Accept-Encoding` : les caches
    (navigateur, Caddy) ne servent jamais une variante brotli à un client qui ne l'accepte pas.
    L'ETag reste le hash du CONTENU (identique quelle que soit l'enveloppe de transport)."""
    quoted = f'"{etag}"'
    headers = {**_TILE_HEADERS, "ETag": quoted, "Vary": "Accept-Encoding"}
    inm = request.headers.get("if-none-match", "")
    if inm:
        # If-None-Match peut lister plusieurs valeurs, un "*", ou des tags faibles (W/"…").
        tags = {t.strip().lstrip("W/").strip().strip('"') for t in inm.split(",")}
        if "*" in tags or etag in tags:
            return Response(status_code=304, headers=headers)
    ae = request.headers.get("accept-encoding", "")
    if _brotli is not None and body and "br" in ae:
        # quality 5 : bon compromis ratio/CPU pour un corps 0,3–4 Mo servi derrière un cache
        # agressif (max-age 3600 + SWR 24 h + 304) — la compression est payée une fois par variante.
        comp = _brotli.compress(body, quality=5)
        headers["Content-Encoding"] = "br"
        return Response(content=comp, media_type="application/x-protobuf", headers=headers)
    # repli : corps brut. Si le client accepte gzip, GZipMiddleware l'encode ET pose lui-même
    # `Vary: Accept-Encoding` → on retire le nôtre pour ne pas le dupliquer. Sinon (identity) on
    # garde le `Vary` pour les caches partagés.
    if "gzip" in ae:
        headers.pop("Vary", None)
    return Response(content=body, media_type="application/x-protobuf", headers=headers)


@router.get("/map/tiles/{z}/{x}/{y}.pbf")
def mvt_tile(z: int, x: int, y: int, request: Request) -> Response:
    """Tuile MVT couche `parcels` — mêmes propriétés que le GeoJSON commune.
    CARTE-VITESSE-2 lot A (z9-z11) puis VITESSE-PROD-1 (z12-z13) : zooms _PERSIST_ZOOMS servis depuis
    le cache PERSISTANT `mvt_tile_cache` (pré-générés par `warm_parcel_tiles`) ; à défaut (tuile non
    chauffée / première demande après un rebuild) on génère à la volée ET on met en cache.
    z14-z15 : à la volée (l'index GiST porte, tuiles minuscules).
    Lot C : chaque réponse porte un ETag fort (304 si le client a déjà la même tuile).

    TUILES-TX-1 — la session est ouverte DANS le corps du handler (`with api_session()`), pas via
    `Depends(get_db)` : le commit/rollback/close est alors garanti par le `finally` de session_scope,
    exécuté de façon synchrone à la sortie du handler — succès, erreur OU client qui annule. La
    dépendance `Depends` déférait cette fermeture après la réponse ; à la déconnexion client ce report
    était sauté → transaction « idle in transaction » tenue jusqu'à saturer le pool (incident prod)."""
    # FIX-CARTE C2 : bornes ALIGNÉES sur la source front (parcels-ile minzoom 8 / maxzoom 15) —
    # au-delà de z15 le client sur-zoome, il ne demande jamais z16+ ; on ne sert donc que z8-15.
    # G1-LOT3 : borne basse z9→z8. La carte est bornée à minZoom 8 ; z8 = plancher dur atteignable
    # (petit canvas / zoom navigateur). Le servir évite l'« île noire » quand l'overlay doublon est
    # retiré (lot 2). z8 n'est PAS pré-chauffée (hors _WARM_ZOOMS) : 1 tuile île, générée à la volée.
    if z < 8 or z > 15:
        return Response(status_code=204)  # hors plage : aucune connexion ouverte
    if tuile_hors_grille(z, x, y):
        return Response(status_code=204)  # E-14 — x/y hors grille [0,2^z) → tuile vide, jamais 500
    from .app import api_session
    with api_session() as db:            # transaction bornée au handler → fermée dans tous les cas
        version = _mvt_version(db)       # FIX-CARTE T3 : clé versionnée → invalidation au rebuild
        key = (version, z, x, y)
        if key in _CACHE:                # 1) LRU en mémoire (par worker) — le plus rapide
            _CACHE.move_to_end(key)
            body, etag = _CACHE[key]
            return _tile_response(request, body, etag)
        body = None
        etag = None
        if z in _PERSIST_ZOOMS:          # 2) cache persistant (traverse les workers)
            got = _tile_cache_get(db, version, z, x, y)
            if got is not None:
                body, etag = got[0], got[1]
        if body is None:                 # 3) miss : générer à la volée
            if not db.execute(text("SELECT to_regclass('mvt_parcels')")).scalar():
                return Response(status_code=204)  # table pas encore construite (run en cours)
            body = _parcel_tile_bytes(db, z, x, y)
            etag = _etag(body)
            if z in _PERSIST_ZOOMS:      # …et alimenter le cache persistant (best-effort)
                _tile_cache_put(db, version, z, x, y, body, etag)
        if etag is None:                 # cache persistant sans etag (schéma ancien) : recalcul
            etag = _etag(body)
        _CACHE[key] = (body, etag)
        if len(_CACHE) > _CACHE_MAX:
            _CACHE.popitem(last=False)
        return _tile_response(request, body, etag)
