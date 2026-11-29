"""L1 (rattrapage KelFoncier 2) — HISTORIQUE du propriétaire personne morale par millésime.

Lit la table versionnée `pm_proprietaires_millesimes` (millésimes DGFiP 2019→2024, Licence
Ouverte 2.0, situation au 1ᵉʳ janvier) UNIE au millésime SERVI 2025 (`parcelle_personne_morale`,
JAMAIS écrasé — lecture seule). Le millésime est une COLONNE, pas un écrasement.

Doctrine (mandat) :
  · Le diff est un CONSTAT, jamais une interprétation. « La parcelle est passée de la SCI A à la
    SCI B entre 2023 et 2024 » : oui. « La SCI B prépare une opération » : non.
  · RGPD : ces fichiers ne portent QUE des personnes morales. Aucune personne physique n'entre ici.
  · Hors scoring : l'historique s'affiche, il ne pondère rien.
"""
from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.orm import Session

SOURCE = "DGFiP — parcelles des personnes morales (millésimes annuels, Licence Ouverte 2.0)"

# Millésime servi (table de prod), ajouté à la volée SI la table versionnée ne le porte pas encore
# (KF-101 : l'ingestion M2 précède la publication amont du 2025). Le NOT EXISTS évite tout doublon
# le jour où un 2025 versionné serait ingéré.
# CHASSE-DONNEES-FIX-1 (Lot 5, D-57) — le millésime servi est DÉRIVÉ de la table
# (max(parcelle_personne_morale.millesime)), comme zone.py et proprietaire_facettes.py : plus un
# littéral « 2025 » qui resterait figé au millésime PM suivant. Repli sur l'ancien littéral si vide.
_MILLESIME_SERVI_REPLI = 2025


def _millesime_servi(db: Session) -> int:
    try:
        m = db.execute(text("SELECT max(millesime) FROM parcelle_personne_morale")).scalar()
        return int(m) if m is not None else _MILLESIME_SERVI_REPLI
    except Exception:  # noqa: BLE001 — jamais bloquant
        return _MILLESIME_SERVI_REPLI

# Situation au 1ᵉʳ janvier de l'année (date sémantique de chaque source, affichée en fiche).
def situation_le(millesime: int) -> str:
    return f"1ᵉʳ janvier {millesime}"


def siren_reel(siren: str | None) -> bool:
    """DONNEES-FIX-1 lot B — un VRAI SIREN DGFiP = 9 chiffres. Le pseudo-siren « U… » (attribué par
    LABUSE quand la DGFiP n'a pas résolu le SIREN, ~13 % des lignes) et le SIREN absent NE SONT PAS
    des identités juridiques comparables : on ne les fait jamais entrer dans un changement affirmé."""
    s = (siren or "").strip().upper()
    return bool(s) and not s.startswith("U")


def _denom_norm(d: str | None) -> str:
    """Dénomination comparable : majuscules, sans ponctuation ni espaces ni accents
    (« CONSERVATOIRE DE L ESPACE … » = « CONSERVATOIRE DE L'ESPACE … »)."""
    import unicodedata
    t = unicodedata.normalize("NFKD", (d or "").upper())
    return "".join(c for c in t if c.isalnum() and c.isascii())


def meme_entite(siren_a: str | None, denom_a: str | None, siren_b: str | None, denom_b: str | None) -> bool:
    """CORRECTION-1 — une transition « pseudo-SIREN U… → vrai SIREN » (ou l'inverse) à dénomination
    IDENTIQUE (normalisée) est la MÊME entité dont la DGFiP a résolu l'identifiant : ce n'est NI un
    changement NI une transition à signaler (ex. Conservatoire du littoral, U18885574 → 180005019)."""
    if siren_a == siren_b:
        return True
    if (not siren_reel(siren_a) or not siren_reel(siren_b)) and _denom_norm(denom_a) \
            and _denom_norm(denom_a) == _denom_norm(denom_b):
        return True
    return False


# Même règle en SQL (listes) : vrai si la paire (a, b) est la même entité.
SQL_MEME_ENTITE = (
    "((a.siren LIKE 'U%' OR b.siren LIKE 'U%' OR a.siren IS NULL OR b.siren IS NULL) "
    "AND regexp_replace(upper(coalesce(a.denomination, '')), '[^A-Z0-9]', '', 'g') <> '' "
    "AND regexp_replace(upper(coalesce(a.denomination, '')), '[^A-Z0-9]', '', 'g') "
    "  = regexp_replace(upper(coalesce(b.denomination, '')), '[^A-Z0-9]', '', 'g'))")


def titulaires_par_millesime(db: Session, idu: str) -> dict[int, dict]:
    """{millésime: {siren: {droit_code, droit_label, denomination}}} d'une parcelle, tous droits
    (parcelle_pm_droit, millésimes 2025-2026). Vide si la table est absente."""
    try:
        if not db.execute(text("SELECT to_regclass('parcelle_pm_droit') IS NOT NULL")).scalar():
            return {}
        out: dict[int, dict] = {}
        for m, s_, c, lab, den in db.execute(text(
                "SELECT millesime, siren, droit_code, droit_label, denomination FROM parcelle_pm_droit "
                "WHERE idu = :i ORDER BY ordre_titulaire"), {"i": idu}).all():
            if str(m).isdigit():
                out.setdefault(int(m), {}).setdefault(s_, {"droit_code": c, "droit_label": lab,
                                                           "denomination": den})
        return out
    except Exception:  # noqa: BLE001 — jamais bloquant
        return {}


def sql_encore_titulaire(db: Session) -> str:
    """Même règle en SQL (listes) : vrai si l'ancien SIREN (a) est encore titulaire de la parcelle au
    millésime b (parcelle_pm_droit) — re-qualification par la règle, pas une acquisition."""
    if not db.execute(text("SELECT to_regclass('parcelle_pm_droit') IS NOT NULL")).scalar():
        return "FALSE"
    return ("EXISTS (SELECT 1 FROM parcelle_pm_droit dt WHERE dt.idu = a.idu AND dt.siren = a.siren "
            "AND dt.millesime = CAST(b.millesime AS varchar))")


def changements_millesimes(rows: list[dict], titulaires: dict | None = None) -> list[dict]:
    """DONNEES-FIX-1 lot B — RÈGLE UNIQUE des changements de propriétaire PM, lue par la fiche
    §Identité ET la frise « Remonter le temps » (une seule règle, pas une copie E3).

    Un changement n'est AFFIRMÉ (`non_identifiable=False`) que si les deux SIREN sont réels (9
    chiffres, ni pseudo « U… » ni absent) ET différents. Toute autre transition apparente (un SIREN
    pseudo/absent d'un côté, ou dénomination changée sans SIREN réel) est marquée
    `non_identifiable=True` — « propriétaire PM non identifiable » —, jamais un changement inventé
    (cf. audit : SCI Laurent Grandpre, ONF). Une re-clé de dénomination à SIREN réel INCHANGÉ n'est
    pas un changement. `rows` = millésimes triés croissants (clés millesime/siren/denomination)."""
    out: list[dict] = []
    for prev, cur in zip(rows, rows[1:]):
        sa, sb = prev.get("siren"), cur.get("siren")
        da, db_ = prev.get("denomination"), cur.get("denomination")
        if sa != sb and meme_entite(sa, da, sb, db_):
            continue                           # CORRECTION-1 — identifiant résolu, même entité
        # CORRECTION-1 (après bascule) — l'ancien titulaire est TOUJOURS titulaire (gérant, emphytéote…) au
        # millésime suivant : seule la règle « propriétaire d'abord » a changé le titulaire servi, pas une
        # cession. `titulaires` = {millésime: {siren, …}} lu de parcelle_pm_droit (droits complets).
        if titulaires and sa and sa in titulaires.get(int(cur["millesime"]), ()):
            continue
        base = {
            "de_millesime": prev["millesime"], "a_millesime": cur["millesime"],
            "siren_avant": sa, "denomination_avant": da,
            "siren_apres": sb, "denomination_apres": db_,
        }
        if siren_reel(sa) and siren_reel(sb):
            if sa != sb:                       # deux identités réelles distinctes → VRAI changement
                out.append({**base, "non_identifiable": False})
            continue                           # même SIREN réel → même personne (re-clé de dénom ≠ chgt)
        # au moins un SIREN non réel : on ne peut PAS affirmer. Transition APPARENTE (le brut diffère,
        # côté SIREN OU côté dénomination) → « non identifiable », jamais un changement.
        if ((sa or "") != (sb or "")) or ((da or "") != (db_ or "")):
            out.append({**base, "non_identifiable": True})
    return out


def millesimes_disponibles(db: Session) -> list[int]:
    """Millésimes PM connus, croissants : archives `pm_proprietaires_millesimes` ∪ millésime SERVI
    (`parcelle_personne_morale`). Source UNIQUE du couple « précédent → courant » (Communes, Étude de
    zone, fiche) — CORRECTION-1 : l'Étude de zone ne compare plus les deux dernières ARCHIVES en
    ignorant le millésime servi (elle disait 2023 → 2024 quand Communes disait 2024 → 2025)."""
    arch = {int(r[0]) for r in db.execute(text(
        "SELECT DISTINCT millesime FROM pm_proprietaires_millesimes")).all()}
    return sorted(arch | {_millesime_servi(db)})


def sql_unifie(filtre: str = "TRUE") -> str:
    """CTE `unifie(millesime, idu, siren, denomination)` = archives ∪ millésime servi (bind :servi).
    `filtre` : condition SQL sur `idu` commune aux deux branches."""
    return f"""unifie AS (
        SELECT millesime, idu, siren, denomination FROM pm_proprietaires_millesimes WHERE {filtre}
        UNION ALL
        SELECT :servi, idu, siren, denomination FROM parcelle_personne_morale
        WHERE {filtre}
          AND NOT EXISTS (SELECT 1 FROM pm_proprietaires_millesimes WHERE millesime = :servi))"""


def _timeline_sql(db: Session):
    """Timeline archives ∪ millésime servi. CORRECTION-1 (réarchivage) — avec le DROIT du titulaire
    quand l'archive porte `droit_code` (et la table servie aussi, après la bascule)."""
    def _col(table):
        return bool(db.execute(text(
            "SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema = 'public' "
            "AND table_name = :t AND column_name = 'droit_code')"), {"t": table}).scalar())
    da = "droit_code, droit_label" if _col("pm_proprietaires_millesimes") else "NULL AS droit_code, NULL AS droit_label"
    ds = "droit_code, droit_label" if _col("parcelle_personne_morale") else "NULL AS droit_code, NULL AS droit_label"
    return text(f"""
WITH unifie AS (
    SELECT millesime, idu, siren, denomination, forme_juridique, groupe_label, {da}
    FROM pm_proprietaires_millesimes
    UNION ALL
    SELECT :servi, idu, siren, denomination, forme_juridique, groupe_label, {ds}
    FROM parcelle_personne_morale
    WHERE NOT EXISTS (SELECT 1 FROM pm_proprietaires_millesimes WHERE millesime = :servi)
)
SELECT millesime, siren, denomination, forme_juridique, groupe_label, droit_code, droit_label
FROM unifie WHERE idu = :idu ORDER BY millesime
""")


def historique(db: Session, idu: str) -> dict | None:
    """Timeline propriétaire PM + changements CONSTATÉS, pour la fiche parcelle.

    Retourne None si la parcelle n'a AUCUN millésime PM (elle n'a jamais eu de propriétaire moral
    connu — on n'affiche rien plutôt qu'un bloc vide). RGPD : PM uniquement, par construction.
    """
    rows = [dict(r) for r in db.execute(
        _timeline_sql(db), {"idu": idu, "servi": _millesime_servi(db)}).mappings().all()]
    if not rows:
        return None

    titulaires = titulaires_par_millesime(db, idu)
    from .proprietaire_servi import est_propriete, role_titulaire

    def _role(r):
        """CORRECTION-1 — droit du titulaire servi ce millésime-là, quand le fichier des droits le donne
        (2025, 2026). None = inconnu (millésimes 2019-2024 archivés avec l'ancienne règle « 1re ligne »)."""
        d = titulaires.get(int(r["millesime"]), {}).get(r["siren"])
        if not d and r.get("droit_code"):          # droit porté par l'archive (réarchivage 2019-2024)
            d = {"droit_code": r["droit_code"], "droit_label": r.get("droit_label"), "denomination": None}
        if not d:
            return None, None
        if est_propriete(d["droit_code"]):
            return True, None
        return False, role_titulaire({**d, "denomination": r["denomination"] or d["denomination"]})

    millesimes = []
    for r in rows:
        est_p, role = _role(r)
        millesimes.append({
            "millesime": r["millesime"],
            "situation": situation_le(r["millesime"]),
            "siren": r["siren"],
            "denomination": r["denomination"],
            "forme_juridique": r["forme_juridique"],
            "groupe": r["groupe_label"],
            # True propriétaire · False titulaire non propriétaire (role = « Emphytéote : X ») · None inconnu
            "est_proprietaire": est_p,
            "role_titulaire": role,
        })

    # DONNEES-FIX-1 lot B — changements via la RÈGLE UNIQUE partagée avec la frise : un changement
    # n'est affirmé que si les deux SIREN sont réels et différents ; sinon « non identifiable ». Plus
    # de faux « changements » dus au pseudo-siren « U… » ou au SIREN absent des premiers millésimes.
    changements = changements_millesimes(rows, titulaires)
    n_reels = sum(1 for c in changements if not c["non_identifiable"])

    return {
        "source": SOURCE,
        "millesimes": millesimes,
        "n_millesimes": len(millesimes),
        "changements": changements,
        # n_changements = changements RÉELS (SIREN réels et différents), pas les transitions « non
        # identifiables ». n_transitions = tout ce qui est listé (réels + non identifiables).
        "n_changements": n_reels,
        "n_transitions": len(changements),
        # garde-fou de lecture (KF-102) : un changement n'est PAS une vente prouvée ; les premiers
        # millésimes ont une complétude SIREN croissante côté source.
        "note": "Constat de la source DGFiP (situation au 1ᵉʳ janvier). Un changement de propriétaire "
                "moral n'affirme pas une vente ; ce n'est pas un signal de scoring.",
    }


def acquisitions_recentes(db: Session, commune_insee: str, depuis_millesime: int = 2022,
                          limit: int = 200) -> dict:
    """« Acquisitions récentes par secteur » — changements de PM propriétaire dans une commune,
    du plus récent au plus ancien. CONSTAT sourcé, hors scoring. `commune_insee` = code INSEE 5c.
    """
    sql = text("""
    WITH unifie AS (
        SELECT millesime, idu, siren, denomination
        FROM pm_proprietaires_millesimes WHERE left(idu, 5) = :insee
        UNION ALL
        SELECT :servi, idu, siren, denomination
        FROM parcelle_personne_morale
        WHERE left(idu, 5) = :insee
          AND NOT EXISTS (SELECT 1 FROM pm_proprietaires_millesimes WHERE millesime = :servi)
    ),
    paires AS (
        SELECT a.idu,
               a.millesime AS de_m, a.siren AS s_av, a.denomination AS d_av,
               b.millesime AS a_m,  b.siren AS s_ap, b.denomination AS d_ap
        FROM unifie a JOIN unifie b
          ON b.idu = a.idu AND b.millesime = a.millesime + 1
        WHERE a.siren IS DISTINCT FROM b.siren
          AND NOT """ + SQL_MEME_ENTITE + """
          AND NOT """ + sql_encore_titulaire(db) + """
          AND b.millesime >= :depuis
    )
    SELECT idu, de_m, a_m, s_av, d_av, s_ap, d_ap
    FROM paires ORDER BY a_m DESC, idu LIMIT :lim
    """)
    count_sql = text("""
    WITH unifie AS (
        SELECT millesime, idu, siren, denomination FROM pm_proprietaires_millesimes WHERE left(idu, 5) = :insee
        UNION ALL
        SELECT :servi, idu, siren, denomination FROM parcelle_personne_morale
        WHERE left(idu, 5) = :insee
          AND NOT EXISTS (SELECT 1 FROM pm_proprietaires_millesimes WHERE millesime = :servi)
    )
    SELECT count(*) FROM unifie a JOIN unifie b
      ON b.idu = a.idu AND b.millesime = a.millesime + 1
    WHERE a.siren IS DISTINCT FROM b.siren AND NOT """ + SQL_MEME_ENTITE + """
      AND NOT """ + sql_encore_titulaire(db) + """ AND b.millesime >= :depuis
    """)
    _servi = _millesime_servi(db)
    n_total = db.execute(count_sql, {"insee": commune_insee, "servi": _servi,
                                     "depuis": depuis_millesime}).scalar() or 0
    rows = db.execute(sql, {"insee": commune_insee, "servi": _servi,
                            "depuis": depuis_millesime, "lim": limit}).mappings().all()
    items = [{
        "idu": r["idu"],
        "de_millesime": r["de_m"], "a_millesime": r["a_m"],
        "siren_avant": r["s_av"], "denomination_avant": r["d_av"],
        "siren_apres": r["s_ap"], "denomination_apres": r["d_ap"],
    } for r in rows]
    return {
        "source": SOURCE,
        "commune_insee": commune_insee,
        "depuis_millesime": depuis_millesime,
        "n": len(items),
        "n_total": n_total,
        "tronquee": n_total > len(items),
        "acquisitions": items,
        "note": "Constat DGFiP (changement de propriétaire moral d'un millésime au suivant). "
                "N'affirme pas une vente ; hors scoring.",
    }
