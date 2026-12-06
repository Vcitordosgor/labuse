"""COUVERTURE-24 lot 3 — préemption SAFER : LES libellés servis (une seule source pour l'écriture en base,
la fiche, et le test qui les verrouille).

Base : décret n° 2017-1127 du 30 juin 2017 (JO du 2 juillet 2017, texte 21), art. 1 — la SAFER de La
Réunion peut préempter, sans condition de durée ni de superficie minimale, les biens entrant dans le champ
de l'article L. 143-1 du code rural et de la pêche maritime, sur toute l'île, et seulement si les droits de
préemption prioritaires du code de l'urbanisme n'ont pas été exercés. Décret lu par Vic le 01/12/2026.

Règle LABUSE : terrain en zone A ou N du PLU ⇒ « Préemption SAFER possible » + base légale + réserve.
Jamais « préempté » ni « soumis à préemption » sans réserve. Commune sans PLU (Saint-Philippe) : non
vérifié (la règle lit le zonage du PLU).
"""
from __future__ import annotations

LIBELLE = "Préemption SAFER possible — terrain en zone agricole ou naturelle du PLU"
BASE_LEGALE = ("Décret n° 2017-1127 du 30 juin 2017 (JO du 2 juillet 2017), art. 1 — SAFER de La Réunion, sans "
               "condition de durée ni de superficie minimale ; article L. 143-1 du code rural et de la pêche "
               "maritime")
RESERVE = ("sous réserve des exemptions du code rural (notamment bois et forêts) et après les droits de "
           "préemption de la commune")
#: libellé court de la ligne « non vérifié » (commune sans zonage A/N en base : RNU)
LIBELLE_COURT = "Préemption SAFER"
#: formulations interdites (affirmation sans réserve)
INTERDITS = ("préempté", "soumis à préemption", "soumise à préemption")


#: SOURCES-FIX-4 (F-03) — la ligne catalogue de la couche dérivée (id 160), plus l'id GPU (3) en dur.
SOURCE = "Préemption SAFER — zones A et N du PLU (règle LABUSE)"


def materialiser(session) -> int:
    """(Re)fabrique `spatial_layers.kind='safer_preemption'` depuis les zones A et N du PLU servi.
    Seul écrivain de la couche (le script COUVERTURE-24 l'appelle) ; data_source_id = sa ligne propre."""
    from sqlalchemy import text
    sid = session.execute(text("SELECT id FROM data_sources WHERE name = :n"), {"n": SOURCE}).scalar()
    if sid is None:
        raise RuntimeError(f"source « {SOURCE} » absente du catalogue — lancer le seed d'abord")
    session.execute(text("DELETE FROM spatial_layers WHERE kind = 'safer_preemption'"))
    # SOURCES-FIX-4 (G5) : la ligne propre (F-03) est datée à chaque fabrication
    session.execute(text("UPDATE data_sources SET last_sync_at = now() WHERE name = :n"), {"n": SOURCE})
    return session.execute(text(
        "INSERT INTO spatial_layers (kind, subtype, name, geom, attrs, data_source_id, commune) "
        "SELECT 'safer_preemption', attrs->>'typezone', CAST(:lib AS text), geom, "
        "jsonb_build_object('zone', attrs->>'libelle', 'typezone', attrs->>'typezone', "
        "'idurba', attrs->>'idurba', 'base_legale', CAST(:b AS text), 'reserve', CAST(:r AS text), "
        "'source', 'règle LABUSE sur le zonage GPU (zones A et N)'), :sid, commune "
        "FROM spatial_layers WHERE kind = 'plu_gpu_zone' AND attrs->>'typezone' IN ('A', 'N')"),
        {"lib": LIBELLE, "b": BASE_LEGALE, "r": RESERVE, "sid": sid}).rowcount
