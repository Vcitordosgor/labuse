"""COCORICO-4 (lot M) — marquage « parcelle de voirie ou espace commun ».

Table À PART (`parcel_voirie`), lue à l'affichage. NE TOUCHE NI le scoring, NI le résiduel, NI les
runs servis : c'est un marqueur de lecture, calculé une fois sur toute l'île et rejouable
(`labuse voirie-compute`, idempotent — TRUNCATE + rebuild).

Deux règles (constat d'audit COCORICO-AUDIT-1, lot M) — une parcelle est marquée si l'une est vraie :

  Règle A (voie)     : un axe de voirie BD TOPO (hors Sentier/Escalier) parcourt la parcelle sur
                       plus de 10 m ET bâti CoSIA < 10 % ET sol imperméabilisé CoSIA > 50 %.
  Règle B (parking,  : pas d'axe (≤ 10 m) ET sol imperméabilisé > 85 % ET bâti < 5 % ET propriétaire
          placette)    public ou bailleur social (groupe parcelle_personne_morale ∈ {1..6, 9}).

Mesures (mêmes sources que la fiche) :
  · « sol imperméabilisé » = Σ CoSIA {Zone imperméable, Piscine, Serre} / dénominateur (le BÂTI est
    compté à part, jamais dans l'imperméabilisé — « sol » scellé hors bâtiment) ;
  · « bâti » = Σ CoSIA {Bâtiment} / dénominateur ;
  · dénominateur = max(surface cadastrale [contenance, sinon dessin], Σ CoSIA) — même borne que
    `bati._cosia_couverture` (ORF-05 : le raster CoSIA 20 cm déborde le dessin) ;
  · « longueur d'axe » = Σ ST_Length(axe ∩ parcelle) en mètres (EPSG 2975) ;
  · « indice de forme » = périmètre² / aire (ST_Perimeter²/ST_Area en 2975).

Une parcelle sans couverture CoSIA n'est jamais marquée (on ne peut rien mesurer). Rule A et rule B
sont exclusives (B exige l'absence d'axe) : pas de double marquage.
"""
from __future__ import annotations

from typing import Callable

from sqlalchemy import text
from sqlalchemy.orm import Session

#: Natures de voirie BD TOPO EXCLUES du test d'axe (ni voie carrossable, ni voie « commune »).
ROAD_NATURES_EXCLUES = ("Sentier", "Escalier")

#: Classes CoSIA du SOL imperméabilisé — hors « Bâtiment » (le bâti est une mesure distincte).
COSIA_SOL_IMPERMEABLE = ("Zone imperméable", "Piscine", "Serre")

#: Groupes DGFiP « public ou bailleur social » pour la règle B (1 État · 2 Région · 3 Département ·
#: 4 Commune · 5 Office HLM · 6 SEM · 9 Établissements publics). Même table que la section Identité.
GROUPES_PUBLICS_BAILLEUR = (1, 2, 3, 4, 5, 6, 9)

#: Seuils (COCORICO-4 — règle A à 50 %, abaissée de 60 % de l'audit pour marquer 97407000BB0009).
SEUIL_AXE_M = 10.0
SEUIL_A_IMPERM = 50.0
SEUIL_A_BATI = 10.0
SEUIL_B_IMPERM = 85.0
SEUIL_B_BATI = 5.0

#: Borne de prudence sur le Postgres partagé (statement_timeout partout, pas de verrou circuit).
_TIMEOUT_LOURD_MS = 45 * 60 * 1000  # 45 min — l'étape d'axe balaie ~27 k candidats × index voirie.
_TIMEOUT_LEGER_MS = 5 * 60 * 1000


#: DDL idempotent de la table À PART `parcel_voirie` (aucun lien avec les runs). Source UNIQUE,
#: partagée par le calcul (ensure_schema) et le heal de schéma (models._ensure_schema_steps) pour
#: que la table existe TOUJOURS, même vide, avant tout voirie-compute (sinon le filtre de liste
#: « masquer les voiries » référencerait une table absente).
CREATE_TABLE_SQL = (
    "CREATE TABLE IF NOT EXISTS parcel_voirie ("
    " idu varchar(14) PRIMARY KEY,"
    " regle char(1) NOT NULL,"            # 'A' (voie) ou 'B' (parking/placette)
    " axis_len_m double precision,"       # longueur d'axe BD TOPO dans la parcelle (m)
    " imperm_pct double precision,"       # % sol imperméabilisé (CoSIA, hors bâti)
    " bati_pct double precision,"         # % bâti (CoSIA)
    " forme double precision,"            # indice de forme périmètre²/aire
    " groupe smallint,"                   # groupe propriétaire (NULL si aucune personne morale)
    " denom_m2 double precision,"         # dénominateur des parts (provenance de la mesure)
    " computed_at timestamptz NOT NULL DEFAULT now())")


def ensure_schema(session: Session) -> None:
    """Crée `parcel_voirie` si absente (idempotent). Table À PART — aucun lien avec les runs."""
    session.execute(text(CREATE_TABLE_SQL))


def compute(session: Session, progress_cb: Callable[[str, int, int], None] | None = None) -> dict:
    """Recalcule `parcel_voirie` sur toute l'île (idempotent : TRUNCATE + rebuild atomique).

    Renvoie un dict de comptes (total, par règle). N'écrit RIEN hors de `parcel_voirie`."""
    def _step(phase: str, done: int, total: int) -> None:
        if progress_cb:
            progress_cb(phase, done, total)

    ensure_schema(session)
    # statement_timeout borné (jamais illimité sur le Postgres partagé).
    session.execute(text(f"SET statement_timeout = {_TIMEOUT_LEGER_MS}"))

    # 1) Candidats : CoSIA bâti < 10 % ET imperméabilisé > 50 % (sur-ensemble des deux règles ;
    #    la règle B exige > 85 % ⊂ > 50 % et bâti < 5 % ⊂ < 10 %). On ne calcule l'axe (coûteux)
    #    QUE pour ces candidats. Parcelle au cadastre (cadastre_disparue_le IS NULL) et couverte CoSIA.
    _step("candidats", 0, 3)
    session.execute(text(
        """CREATE TEMP TABLE _vc_cand ON COMMIT DROP AS
        WITH cos AS (
          SELECT idu,
                 SUM(m2) AS tot,
                 SUM(m2) FILTER (WHERE classe = 'Bâtiment') AS bati,
                 SUM(m2) FILTER (WHERE classe = ANY(:imperm)) AS imp
          FROM parcel_cosia_couverture GROUP BY idu)
        SELECT p.idu,
               p.geom_2975 AS g,
               ST_Area(p.geom_2975) AS area_geom,
               ST_Perimeter(p.geom_2975) AS perim,
               GREATEST(COALESCE(p.contenance_m2, ST_Area(p.geom_2975)), cos.tot) AS denom,
               COALESCE(cos.bati, 0) AS bati_m2,
               COALESCE(cos.imp, 0) AS imp_m2
        FROM parcels p
        JOIN cos ON cos.idu = p.idu
        WHERE p.cadastre_disparue_le IS NULL
          AND cos.tot > 0
          AND 100.0 * COALESCE(cos.bati, 0)
              / GREATEST(COALESCE(p.contenance_m2, ST_Area(p.geom_2975)), cos.tot) < :s_bati
          AND 100.0 * COALESCE(cos.imp, 0)
              / GREATEST(COALESCE(p.contenance_m2, ST_Area(p.geom_2975)), cos.tot) > :s_imp"""),
        {"imperm": list(COSIA_SOL_IMPERMEABLE), "s_bati": SEUIL_A_BATI, "s_imp": SEUIL_A_IMPERM})
    n_cand = session.execute(text("SELECT count(*) FROM _vc_cand")).scalar() or 0
    session.execute(text("CREATE INDEX _vc_cand_gix ON _vc_cand USING gist (g)"))

    # 2) Longueur d'axe de voirie DANS chaque candidat (hors Sentier/Escalier), via l'index
    #    partiel idx_spatial_layers_voirie_geom2975. Étape lourde → timeout élargi.
    _step("axe", 1, 3)
    session.execute(text("ALTER TABLE _vc_cand ADD COLUMN axis_len double precision"))
    session.execute(text(f"SET statement_timeout = {_TIMEOUT_LOURD_MS}"))
    session.execute(text(
        """UPDATE _vc_cand c SET axis_len = COALESCE((
             SELECT SUM(ST_Length(ST_Intersection(v.geom_2975, c.g)))
             FROM spatial_layers v
             WHERE v.kind = 'voirie'
               AND v.subtype <> ALL(:exclues)
               AND ST_Intersects(v.geom_2975, c.g)), 0)"""),
        {"exclues": list(ROAD_NATURES_EXCLUES)})
    session.execute(text(f"SET statement_timeout = {_TIMEOUT_LEGER_MS}"))

    # 3) Marquage atomique. Règle A : axe > 10 m (bâti/imperm déjà garantis par le filtre candidat).
    #    Règle B : pas d'axe (≤ 10 m) ET imperm > 85 % ET bâti < 5 % ET propriétaire public/bailleur.
    _step("marquage", 2, 3)
    session.execute(text("TRUNCATE parcel_voirie"))
    session.execute(text(
        """INSERT INTO parcel_voirie
             (idu, regle, axis_len_m, imperm_pct, bati_pct, forme, groupe, denom_m2)
        SELECT c.idu,
               CASE WHEN c.axis_len > :axe THEN 'A' ELSE 'B' END,
               round(c.axis_len::numeric, 1),
               round((100.0 * c.imp_m2 / c.denom)::numeric, 1),
               round((100.0 * c.bati_m2 / c.denom)::numeric, 1),
               round((c.perim * c.perim / NULLIF(c.area_geom, 0))::numeric, 1),
               pm.groupe,
               round(c.denom::numeric, 1)
        FROM _vc_cand c
        LEFT JOIN parcelle_personne_morale pm ON pm.idu = c.idu
        WHERE c.axis_len > :axe
           OR (c.axis_len <= :axe
               AND 100.0 * c.imp_m2 / c.denom > :bimp
               AND 100.0 * c.bati_m2 / c.denom < :bbati
               AND pm.groupe = ANY(:pub))"""),
        {"axe": SEUIL_AXE_M, "bimp": SEUIL_B_IMPERM, "bbati": SEUIL_B_BATI,
         "pub": list(GROUPES_PUBLICS_BAILLEUR)})
    _step("fini", 3, 3)

    par_regle = dict(session.execute(text(
        "SELECT regle, count(*) FROM parcel_voirie GROUP BY regle")).all())
    total = session.execute(text("SELECT count(*) FROM parcel_voirie")).scalar() or 0
    return {"candidats": int(n_cand), "total": int(total),
            "regle_A": int(par_regle.get("A", 0)), "regle_B": int(par_regle.get("B", 0))}


# ─────────────────────────── Service de lecture (temps 2) ───────────────────────────
# Source UNIQUE des libellés servis (fiche, gabarit, étude, listes) — jamais réécrits côté front.
BADGE = "Voirie ou espace commun"
MOTIF = "Parcelle de voirie ou d'espace commun"
PHRASE_POTENTIEL = "Cette parcelle porte une voie ou un espace commun : aucun potentiel n'est chiffré."
SDP_MENTION = "voirie probable"


def lire_marquage(session: Session, idu: str) -> dict | None:
    """Marquage « voirie ou espace commun » d'une parcelle, ou None si non marquée. Lecture seule
    de `parcel_voirie` (jamais du scoring/résiduel). Porte les libellés servis (source unique)."""
    try:
        if not session.execute(text("SELECT to_regclass('parcel_voirie')")).scalar():
            return None
        r = session.execute(text(
            "SELECT regle, axis_len_m, imperm_pct, bati_pct, forme FROM parcel_voirie WHERE idu = :i"),
            {"i": idu}).mappings().first()
    except Exception:  # noqa: BLE001 — le marquage ne casse jamais la fiche
        session.rollback()
        return None
    if not r:
        return None
    return {
        "marquee": True,
        "regle": r["regle"],
        "badge": BADGE,
        "motif": MOTIF,
        "phrase_potentiel": PHRASE_POTENTIEL,
        "sdp_mention": SDP_MENTION,
        "mesures": {
            "axe_m": r["axis_len_m"], "imperm_pct": r["imperm_pct"],
            "bati_pct": r["bati_pct"], "forme": r["forme"],
        },
    }


def est_marquee(session: Session, idu: str) -> bool:
    """Vrai si la parcelle est marquée voirie/espace commun (lecture seule)."""
    try:
        if not session.execute(text("SELECT to_regclass('parcel_voirie')")).scalar():
            return False
        return bool(session.execute(text(
            "SELECT 1 FROM parcel_voirie WHERE idu = :i"), {"i": idu}).scalar())
    except Exception:  # noqa: BLE001
        session.rollback()
        return False


def comptes_par_commune(session: Session) -> list[dict]:
    """Nombre de parcelles marquées par commune et par règle (pour le rapport)."""
    rows = session.execute(text(
        """SELECT p.commune,
                  count(*) FILTER (WHERE v.regle = 'A') AS a,
                  count(*) FILTER (WHERE v.regle = 'B') AS b,
                  count(*) AS total
           FROM parcel_voirie v JOIN parcels p ON p.idu = v.idu
           GROUP BY p.commune ORDER BY total DESC, p.commune""")).mappings().all()
    return [dict(r) for r in rows]
