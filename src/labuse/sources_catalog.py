"""M87 P0 — définition CANONIQUE des sources AFFICHÉES sur la page Sources & fraîcheur.

UN critère, UN endroit : le compteur d'accueil (`accueil.py`) ET la liste `/sources` lisent d'ici.
Exclusions de l'AFFICHAGE (l'ingestion et les tables restent, seul l'écran change) :
  · les DOUBLON de catalogue (même donnée qu'une ligne canonique — M71) ;
  · les sources MASQUÉES : mortes à l'affichage. M97 : le mécanisme reste, l'ensemble est VIDE.
    NOTE (SOURCES-FIX-1) : l'ancien exemple « Office de l'eau est SERVIE à la fiche » est PÉRIMÉ —
    depuis SOURCES-3 lot 0.2, l'ANC commune est porté par l'INSEE RP2022 EGOUL (anc_maille_taux) et
    Office de l'eau est RETIRÉE (statut 'retiree', plus aucun lecteur du code). Une source retirée
    sort de la vitrine par son statut (WHERE_AFFICHEES), pas par un masquage.
"""
from __future__ import annotations

#: statuts qui rendent une source AFFICHABLE (branchée auto OU alimentée à la main). UN seul jeu,
#: lu par le SQL (WHERE_AFFICHEES) ET par le prédicat Python (est_affichee) — pour qu'ils ne
#: puissent jamais diverger (FIX-SOURCES S1). Comparaison INSENSIBLE À LA CASSE (`lower(status)`) :
#: une casse aberrante (ex. 'CONNECTE' au lieu de 'connecte') ne peut plus effacer une source.
STATUTS_AFFICHES: frozenset[str] = frozenset({"connecte", "manuel", "live"})   # RETOUCHES-1 D.16 : + live

#: VESTIGIAL (CONNEXIONS-2 Lot 6.3) — le masquage n'est plus un ensemble EN DUR mais un FLAG EN BASE
#: `data_sources.affichage_desactive`, éditable au dashboard (admin) et propagé aux consommateurs.
#: L'ensemble reste vide et lu par le SQL (`name <> ALL(:masquees)`) pour ne pas casser les bindings
#: existants, mais la désactivation vivante passe désormais par la colonne, plus par ce code.
SOURCES_MASQUEES: frozenset[str] = frozenset()

#: fragment SQL commun. M123 — CORRECTION du piège des `manuel` : la vitrine ne filtre plus
#: `status='connecte'` STRICT (une source `manuel` CÂBLÉE ET ALIMENTÉE était invisible — cas Fichiers
#: fonciers). Elle affiche désormais `connecte` ∪ `manuel`, et exclut explicitement les DOUBLON, les
#: RETIRÉ (abandon arbitré, raison écrite) et les masquées. Une source retirée/vide porte son tag,
#: elle n'est plus exclue « par son statut » en silence.
#: RÈGLE VIC (M123) : « la vitrine ne montre que ce qui SERT ». Hors vitrine = DOUBLON (canal masqué),
#: RETIRÉ (abandon arbitré), DORMANT (ingéré/déclaré mais servi nulle part) — tous restent en base
#: avec leur note, seul l'écran les écarte.
#: FIX-SOURCES S1 — l'endpoint /sources SÉLECTIONNE désormais via CE fragment (comme le compteur
#: d'accueil), plus via `status=='connecte'` en dur : page rendue == chiffre annoncé, par construction.
#: CONNEXIONS-2 Lot 6.3 — `AND COALESCE(affichage_desactive, false) = false` : une source désactivée
#: au dashboard sort de la vitrine (et de tout compteur qui lit ce fragment), par construction.
WHERE_AFFICHEES = ("lower(status) IN ('connecte', 'manuel', 'live') "   # RETOUCHES-1 D.16 : + live
                   "AND COALESCE(technical_notes, '') NOT LIKE 'DOUBLON%' "
                   "AND COALESCE(technical_notes, '') NOT LIKE 'RETIRÉ%' "
                   "AND COALESCE(technical_notes, '') NOT LIKE 'DORMANT%' "
                   "AND COALESCE(affichage_desactive, false) = false "
                   "AND name <> ALL(:masquees)")


def masquees_param() -> list[str]:
    """Valeur à lier à `:masquees` (liste des noms masqués)."""
    return list(SOURCES_MASQUEES)


def compter_vitrine(conn) -> int:
    """COCKPIT-1b (retour recette, point 6) — LE compteur CANONIQUE des sources EN VITRINE (99).

    UN seul endroit pour les TROIS surfaces : le compteur d'accueil (site public), la liste /sources
    (app cliente) ET le badge du dashboard admin branchent ici → fini « 100 d'un côté, 99 de l'autre ».
    Le 99 est le bon chiffre : la vitrine = ce qui SERT au client (`WHERE_AFFICHEES`). La source de
    statut `interne` est un RÉFÉRENTIEL lu par la pompe (le Circuit admin la montre pour la traçabilité)
    mais elle n'est PAS en vitrine — le dashboard comptait à tort sa liste de réservoirs (vitrine ∪
    interne = 100). `conn` est une Connection ou une Session (les deux savent `execute`)."""
    from sqlalchemy import text as _t
    return int(conn.execute(_t(f"SELECT count(*) FROM data_sources WHERE {WHERE_AFFICHEES}"),
                            {"masquees": masquees_param()}).scalar() or 0)


#: statuts candidats au COMPTE client : la vitrine + `interne` (une source interne peut servir un écran :
#: cadastre d'époque → « Remonter le temps »). Le compte ne dépend PAS du statut seul (règle ci-dessous).
STATUTS_CANDIDATS: frozenset[str] = STATUTS_AFFICHES | {"interne"}
#: natures de réservoir qui portent une donnée PROPRE (registre/tables.py, champ `nature`)
NATURES_PROPRES: frozenset[str] = frozenset({"propre", "flux", "code"})
_MOTIFS = {"logique": "sous-ensemble des lignes d'une autre source (comptée chez elle)",
           "hub": "catalogue parent sans donnée propre", "sans_donnee": "aucune donnée stockée ni flux"}


def reservoirs_lus() -> set[str]:
    """Les réservoirs LUS par au moins une donnée servie du registre (fiche, Dossier, Copilote, outils) :
    nommés (`reservoirs=`), par leur table (`table=`), ou par leurs couches (`kind=…`), plus ceux qui
    déclarent un lecteur client direct (fond de carte, couche raster : `ReservoirTables.lecteur`).
    UNE définition, partagée par le verrou V1d et le compte des sources."""
    import re

    from .circuit_verrous import table_declaree
    from .registre import tables as T
    from .registre.donnees import DONNEES

    couche_vers_slugs: dict[str, set[str]] = {}
    for slug, rt in T.RESERVOIR_TABLES.items():
        for k in rt.couches:
            couche_vers_slugs.setdefault(k, set()).add(slug)
    lus = {res for d in DONNEES.values() for res in d.reservoirs}
    for d in DONNEES.values():
        if not d.table:
            continue
        t = table_declaree(d.table)
        if t:
            lus.update(T.reservoirs_de(t))
        for k in re.findall(r"kind=([a-zA-Z_0-9]+)", d.table):
            lus.update(couche_vers_slugs.get(k, ()))
    lus.update(slug for slug, rt in T.RESERVOIR_TABLES.items() if rt.lecteur)
    return lus


def sources_comptees(conn) -> list[dict]:
    """COUVERTURE-24 — LA règle du nombre de sources (décision Vic, 01/12/2026) : une source COMPTE si
    elle a ses PROPRES données (tables/couches en base) ou un flux réellement affiché (raster, API, règle
    portée par le code), ET si au moins un écran, un export ou le Copilote la lit. Ne comptent pas : les
    alias/doublons/retirées/dormantes/désactivées, les réservoirs logiques (sous-ensemble d'une autre
    source), les hubs, ce qui n'a ni donnée ni lecteur. Rend chaque candidate avec `comptee` + `motif`."""
    from sqlalchemy import text as _t

    from .circuit_etats import slug_reservoir
    from .registre import tables as T

    lus = reservoirs_lus()
    rows = conn.execute(_t(
        "SELECT id, name, status, alias_de, technical_notes, affichage_desactive FROM data_sources "
        "ORDER BY id")).mappings().all()
    out = []
    for r in rows:
        tn = r["technical_notes"] or ""
        if ((r["status"] or "").lower() not in STATUTS_CANDIDATS or r["alias_de"] or r["affichage_desactive"]
                or tn.startswith(("DOUBLON", "RETIRÉ", "DORMANT")) or r["name"] in SOURCES_MASQUEES):
            continue
        slug = slug_reservoir(r["name"])
        rt = T.RESERVOIR_TABLES.get(slug or "")
        if rt is None:
            motif = "absente du registre des tables"
        elif rt.nature not in NATURES_PROPRES:
            motif = _MOTIFS.get(rt.nature, rt.nature)
        elif rt.nature == "propre" and not (rt.tables or rt.couches):
            motif = "aucune table ni couche en base"
        elif slug not in lus:
            motif = "lue par aucun écran, export ni Copilote"
        else:
            motif = None
        out.append({"id": r["id"], "name": r["name"], "slug": slug, "comptee": motif is None, "motif": motif})
    return out


def compter_sources(conn) -> int:
    """LE nombre de sources servi au client, PARTOUT (accueil public, panneau gauche, page Sources,
    chargement de l'analyse, badge admin). Jamais écrit en dur : calculé par `sources_comptees`."""
    return sum(1 for s in sources_comptees(conn) if s["comptee"])


def est_affichee(name: str, technical_notes: str | None, status: str | None,
                 affichage_desactive: bool | None = False) -> bool:
    """Une source data_sources est-elle AFFICHÉE ? Prédicat CANONIQUE (même règle que WHERE_AFFICHEES,
    y compris le STATUT) — appliqué en SÉLECTION, pas seulement en masquage post-hoc (FIX-SOURCES S1).
    Casse du statut insensible : une source servie ne disparaît plus pour un 'CONNECTE' mal casé (S2).
    CONNEXIONS-2 Lot 6.3 : `affichage_desactive` (flag base, éditable au dashboard) masque aussi."""
    tn = technical_notes or ""
    return ((status or "").lower() in STATUTS_AFFICHES
            and not tn.startswith("DOUBLON de") and not tn.startswith("RETIRÉ")
            and not tn.startswith("DORMANT") and name not in SOURCES_MASQUEES
            and not bool(affichage_desactive))


def source_active(db, name_like: str) -> bool:
    """CONNEXIONS-2 Lot 6.3 (propagation) — une source est-elle ACTIVE pour un consommateur (couche,
    outil, moteur) ? False si elle est désactivée au dashboard (`affichage_desactive`) OU absente.
    `name_like` est un motif ILIKE ('%ortho%', 'DVF%'…). Un consommateur d'une source inactive doit
    servir « source désactivée » plutôt qu'un chiffre périmé (jamais un chiffre muet)."""
    from sqlalchemy import text as _t
    try:
        row = db.execute(_t(
            "SELECT bool_or(COALESCE(affichage_desactive, false)) AS off, count(*) AS n "
            "FROM data_sources WHERE name ILIKE :m"), {"m": name_like}).mappings().first()
    except Exception:  # noqa: BLE001 — en cas de doute on ne bloque pas le consommateur
        return True
    if not row or not row["n"]:
        return True                      # source inconnue du catalogue : on ne masque pas (prudence)
    return not row["off"]


def normalize_status(raw: str | None) -> str:
    """GARDE d'ingestion (FIX-SOURCES S2) : normalise un statut de source vers la VALEUR d'enum
    canonique (minuscule), et REFUSE tout statut hors enum. Toute écriture de `data_sources.status`
    doit passer par ici — une casse ou une graphie aberrante ne peut plus se retrouver en base et
    effacer silencieusement une source de la vitrine. Renvoie la valeur normalisée ('connecte', …)."""
    from .enums import DataSourceStatus

    val = (raw or "").strip().lower()
    valides = {m.value for m in DataSourceStatus}
    if val not in valides:
        raise ValueError(
            f"statut de source hors enum : {raw!r} (attendus : {sorted(valides)})")
    return val


#: sources CURÉES MANUELLEMENT (arbitrage M86/M87) : la table n'est pas lue directement, mais elle est
#: le SQUELETTE d'un registre curaté à la main qui, lui, est servi. Badge dédié (même visuel que proxy).
SOURCES_CUREES: frozenset[str] = frozenset({
    "Sudocuh (procédures d'urbanisme)",
})
CUREES_NOTE = ("Table non lue directement : le radar PLU servi lit un registre YAML curaté à la main "
               "(config/veille_plu.yaml) dont Sudocuh est le squelette. Source réelle, indirecte.")


def ids_comptees(db) -> list[int]:
    """Périmètre commun du compteur, des traitements du matin et des reçus."""
    return [s["id"] for s in sources_comptees(db) if s["comptee"]]
