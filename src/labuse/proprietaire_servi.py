"""CORRECTION-1 — LE point unique du « propriétaire servi » d'une parcelle (personnes morales).

Pourquoi : `parcelle_personne_morale` ne gardait qu'UN titulaire DGFiP par parcelle, sans son type de
droit. Un gérant, un syndic, un emphytéote ou un preneur à bail était alors affiché « propriétaire »,
alors que le fichier DGFiP nommait parfois le vrai propriétaire (875 parcelles en 2025) ou aucun
propriétaire personne morale (1 481 parcelles : le propriétaire est un particulier).

Règle UNIQUE (lue par la fiche, l'export, le Copilote, les Blocs, les Successions, le Courrier) :
  · famille « propriété » = `pm_droits.FAMILLE_PROPRIETE` (P, X, U, N, B, V) ;
  · le propriétaire servi est le titulaire de la famille « propriété » de plus haut rang
    (`ordre_titulaire`, propriétaire d'abord — `pm_droits._RANG_DROIT`) ;
  · un titulaire hors famille (G/Q/Z gestion, S syndic, E emphytéote, R preneur…) n'est JAMAIS
    présenté comme propriétaire : il est servi à part (« autres titulaires », avec son droit).

Sources, par ordre de préférence :
  1. `parcelle_pm_droit` (tous titulaires, tous droits, dernier millésime chargé) ;
  2. `parcelle_personne_morale.droit_code` (titulaire principal + son droit) ;
  3. base non basculée (pas de `droit_code`) : statut `inconnu_droit` — le titulaire reste servi
     comme aujourd'hui, mais rien n'AFFIRME qu'il est propriétaire.

RGPD : personnes morales uniquement (fichier DGFiP public), jamais une personne physique.
"""
from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.orm import Session

from .ingestion.pm_droits import FAMILLE_PROPRIETE

STATUT_PROPRIETAIRE = "pm_proprietaire"
STATUT_NON_PROPRIETAIRE = "titulaire_non_proprietaire"
STATUT_AUCUNE = "aucune_pm"
STATUT_INCONNU = "inconnu_droit"

_COLS = ("siren", "denomination", "forme_juridique", "groupe", "groupe_label",
         "droit_code", "droit_label")


def _table_existe(db: Session, table: str) -> bool:
    return bool(db.execute(text("SELECT to_regclass(:t) IS NOT NULL"), {"t": table}).scalar())


def _colonne_existe(db: Session, table: str, col: str) -> bool:
    return bool(db.execute(text(
        "SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema = 'public' "
        "AND table_name = :t AND column_name = :c)"), {"t": table, "c": col}).scalar())


def est_propriete(code: str | None) -> bool:
    return (code or "").strip().upper() in FAMILLE_PROPRIETE


def droits_connus(db: Session) -> bool:
    """La base porte-t-elle le droit du titulaire servi (bascule jouée) ?"""
    return _colonne_existe(db, "parcelle_personne_morale", "droit_code")


def sql_pm_proprietaire(db: Session, alias: str = "pm") -> str:
    """Fragment SQL à AJOUTER aux jointures sur `parcelle_personne_morale` : ne retient que les lignes
    dont le titulaire servi est de la famille « propriété ». Base non basculée (pas de `droit_code`) :
    `TRUE` (comportement d'avant — on ne peut pas filtrer sans le droit ; l'écran ne l'affirme pas)."""
    if not droits_connus(db):
        return "TRUE"
    codes = ", ".join(f"'{c}'" for c in sorted(FAMILLE_PROPRIETE))
    return f"{alias}.droit_code IN ({codes})"


def _ligne(r) -> dict:
    d = {k: r.get(k) for k in _COLS}
    d["est_proprietaire"] = est_propriete(d.get("droit_code"))
    return d


def _depuis_droits(db: Session, idu: str) -> list[dict] | None:
    if not _table_existe(db, "parcelle_pm_droit"):
        return None
    rows = db.execute(text(
        "SELECT siren, denomination, forme_juridique, groupe, groupe_label, droit_code, droit_label, "
        "       ordre_titulaire "
        "FROM parcelle_pm_droit "
        "WHERE idu = :i AND millesime = (SELECT max(millesime) FROM parcelle_pm_droit) "
        "ORDER BY ordre_titulaire NULLS LAST, siren"), {"i": idu}).mappings().all()
    return [_ligne(r) for r in rows] or None


def proprietaire_parcelle(db: Session, idu: str) -> dict:
    """{statut, proprietaire_pm, titulaire_principal, autres_titulaires, droits_connus}.

    `proprietaire_pm` : le titulaire de la famille « propriété » de plus haut rang, ou None.
    `titulaire_principal` : le premier titulaire DGFiP (propriétaire s'il y en a un).
    `autres_titulaires` : tous les autres titulaires (droit compris), dans l'ordre du fichier."""
    titulaires = _depuis_droits(db, idu)
    connus = True
    if titulaires is None:
        cols = "siren, denomination, forme_juridique, groupe, groupe_label"
        connus = droits_connus(db)
        cols += ", droit_code, droit_label" if connus else ", NULL AS droit_code, NULL AS droit_label"
        r = db.execute(text(f"SELECT {cols} FROM parcelle_personne_morale WHERE idu = :i"),
                       {"i": idu}).mappings().first()
        titulaires = [_ligne(r)] if r else []
    if not titulaires:
        return {"statut": STATUT_AUCUNE, "proprietaire_pm": None, "titulaire_principal": None,
                "autres_titulaires": [], "droits_connus": connus}
    if not connus:
        return {"statut": STATUT_INCONNU, "proprietaire_pm": None, "titulaire_principal": titulaires[0],
                "autres_titulaires": [], "droits_connus": False}
    proprio = next((t for t in titulaires if t["est_proprietaire"]), None)
    autres = [t for t in titulaires if t is not proprio]
    return {"statut": STATUT_PROPRIETAIRE if proprio else STATUT_NON_PROPRIETAIRE,
            "proprietaire_pm": proprio, "titulaire_principal": proprio or titulaires[0],
            "autres_titulaires": autres, "droits_connus": True}


#: Rôle CLIENT d'un titulaire qui n'est PAS propriétaire (code droit DGFiP → libellé court). Sert la
#: phrase unique « Emphytéote : X » / « Gérant / mandataire : X » (fiche, export, registre, Copilote).
ROLES_NON_PROPRIETAIRE = {
    "G": "Gérant / mandataire", "Q": "Gérant / mandataire", "Z": "Gestionnaire d'un bien de l'État",
    "S": "Syndic de copropriété", "E": "Emphytéote", "R": "Preneur à bail à construction",
    "A": "Locataire-attributaire", "O": "Titulaire d'une autorisation d'occupation temporaire",
    "H": "Associé d'une société en transparence fiscale", "C": "Fiduciaire",
    "F": "Foncier (domaine congéable)", "D": "Domanier", "T": "Ténuyer",
}


def role_titulaire(t: dict | None) -> str:
    """« Emphytéote : BONNE ESPERANCE » — le titulaire avec son VRAI rôle, jamais « propriétaire »."""
    if not t:
        return ""
    code = (t.get("droit_code") or "").strip().upper()
    role = ROLES_NON_PROPRIETAIRE.get(code) or (t.get("droit_label") or "Titulaire").strip()
    return f"{role} : {t.get('denomination') or '—'}"


MENTION_PROPRIETAIRE_NON_IDENTIFIE = ("n'est pas le propriétaire — propriétaire non identifié dans le "
                                      "fichier des personnes morales (DGFiP)")


def libelle_droit(t: dict | None) -> str:
    """« emphytéote », « gérant, mandataire, gestionnaire »… (libellé DGFiP en minuscules)."""
    if not t:
        return ""
    lib = (t.get("droit_label") or t.get("droit_code") or "droit inconnu").strip()
    return lib[:1].lower() + lib[1:]


_CACHE_DROITS = {"t": 0.0, "v": None}


def sql_pm_proprietaire_global(alias: str = "pm") -> str:
    """Même règle que `sql_pm_proprietaire`, pour les constructeurs de requêtes SANS session (filtres de
    la liste/carte) : la présence de `droit_code` est relue sur l'engine applicatif au plus toutes les
    60 s (le flip de la bascule est pris en compte sans redémarrage)."""
    import time
    if _CACHE_DROITS["v"] is None or time.monotonic() - _CACHE_DROITS["t"] > 60:
        from .db import engine
        with engine().connect() as c:
            _CACHE_DROITS["v"] = bool(c.execute(text(
                "SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema = 'public' "
                "AND table_name = 'parcelle_personne_morale' AND column_name = 'droit_code')")).scalar())
        _CACHE_DROITS["t"] = time.monotonic()
    if not _CACHE_DROITS["v"]:
        return "TRUE"
    codes = ", ".join(f"'{c}'" for c in sorted(FAMILLE_PROPRIETE))
    return f"{alias}.droit_code IN ({codes})"


def table_pm_proprietaire_global() -> str:
    """`parcelle_personne_morale` restreinte aux titulaires PROPRIÉTAIRES, à substituer au nom de table
    dans les sous-requêtes `EXISTS (SELECT 1 FROM … x WHERE x.idu = p.idu …)` des filtres."""
    frag = sql_pm_proprietaire_global("ppm_o")
    if frag == "TRUE":
        return "parcelle_personne_morale"
    return f"(SELECT * FROM parcelle_personne_morale ppm_o WHERE {frag})"


# ── Forme juridique PRÉCISE (CORRECTION-1, Successions) ─────────────────────────────────────────────
# Le fichier DGFiP 2026 code certaines sociétés avec le générique « STE » (« société ») là où les
# millésimes précédents portaient leur forme exacte (GFA GRAND MOKA : GFA de 2019 à 2025, « STE » en
# 2026). On n'élargit PAS les filtres à « STE » (trop large) : quand la forme servie est générique, on
# reprend la DERNIÈRE forme précise connue de la MÊME société (SIREN) dans les millésimes archivés.
# Une forme précise servie (ex. SARL → SAS en 2026) n'est jamais remplacée : c'est un fait de la source.
FORMES_GENERIQUES = ("STE",)


def _formes_generiques_sql() -> str:
    return ", ".join(f"'{f}'" for f in FORMES_GENERIQUES)


def sql_join_forme_precise(db: Session, alias: str = "pm", fp: str = "fp") -> str:
    """Jointure (LEFT JOIN … `fp`) à ajouter après la jointure sur `parcelle_personne_morale` `alias` :
    `fp.forme_juridique` = dernière forme précise archivée de la société, seulement quand la forme
    servie est générique. Une seule lecture de l'archive, restreinte aux SIREN à forme générique."""
    if not _table_existe(db, "pm_proprietaires_millesimes"):
        return ""
    g = _formes_generiques_sql()
    return f"""
        LEFT JOIN (
            SELECT DISTINCT ON (a.siren) a.siren, a.forme_juridique
              FROM pm_proprietaires_millesimes a
             WHERE a.siren IN (SELECT g.siren FROM parcelle_personne_morale g
                                WHERE upper(trim(g.forme_juridique)) IN ({g}))
               AND nullif(trim(a.forme_juridique), '') IS NOT NULL
               AND upper(trim(a.forme_juridique)) NOT IN ({g})
             ORDER BY a.siren, a.millesime DESC
        ) {fp} ON {fp}.siren = {alias}.siren AND upper(trim({alias}.forme_juridique)) IN ({g})"""


def sql_forme_precise(db: Session, alias: str = "pm", fp: str = "fp") -> str:
    """Expression de la forme juridique à retenir (va avec `sql_join_forme_precise`)."""
    if not _table_existe(db, "pm_proprietaires_millesimes"):
        return f"{alias}.forme_juridique"
    return f"coalesce({fp}.forme_juridique, {alias}.forme_juridique)"


# ── Note « deux millésimes » (runbook BASCULE-PROD, § Classement servi) ─────────────────────────────
# Tant que le V-score servi n'a pas été recalculé APRÈS le chargement des propriétaires en service, les
# écrans montrent un propriétaire d'un millésime à côté d'un classement bâti sur le précédent. La note
# est servie par CETTE fonction (fiche, Scan patrimoine › Possession, listes triées par classement) et
# disparaît d'elle-même quand le run servi est plus récent que le chargement des propriétaires.
def note_millesimes_classement(db: Session) -> dict | None:
    try:
        if not (_colonne_existe(db, "parcelle_personne_morale", "date_import")
                and _table_existe(db, "p_score_v2_runs")
                and _table_existe(db, "pm_proprietaires_millesimes")):
            return None
        servi, charge_le = db.execute(text(
            "SELECT max(millesime), max(date_import) FROM parcelle_personne_morale")).one()
        from . import runs
        run = runs.current()
        calcule_le = db.execute(text(
            "SELECT computed_at FROM p_score_v2_runs WHERE run_id = :r"), {"r": run}).scalar()
        if servi is None or charge_le is None or calcule_le is None or calcule_le >= charge_le:
            return None
        servi = int(servi)   # varchar selon les bases : comparé en entier
        photo = db.execute(text(
            "SELECT max(millesime::int) FROM pm_proprietaires_millesimes WHERE millesime::int < :s"),
            {"s": servi}).scalar()
        if photo is None:
            return None
    except Exception:  # noqa: BLE001 — une note d'information ne bloque jamais un écran
        return None
    return {
        "texte": (f"Propriétaires à jour ({int(servi)}) ; classement encore sur la photo {int(photo)}, "
                  "recalcul à venir."),
        "proprietaires_millesime": int(servi),
        "classement_millesime": int(photo),
        "run": run,
    }
