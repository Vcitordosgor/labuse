"""TAXE-AMÉNAGEMENT-1 lot A — taux communaux de taxe d'aménagement (DGFiP, DELTA).

SOURCE AUTOMATIQUE trouvée et vérifiée live le 08/09/2026 : le jeu ouvert
`delta_deliberation_tam_17_01_23` (data.economie.gouv.fr, DGFiP — application DELTA)
« Taxe d'aménagement — éléments de taxation votés par les collectivités à partir de
2022 ». Publié DEUX fois par an (fin janvier + seconde quinzaine d'octobre).
⚠ La taxe d'aménagement n'est PAS dans le fichier REI (cf ingestion/rei.py) : sa
source est CE jeu, distinct.

Structure (une ligne = une délibération, grain PARCELLE quand la commune sectorise) :
  · departement + commune → INSEE (974 + 2 chiffres) ; libelle_commune ;
  · taux (%), date_effet (date d'effet légale de la délibération), date_fin (null = en
    vigueur), def_prov (DEFINITIF / PROVISOIRE), zone_application (Communale /
    Départementale) ; prefixe/section/parcelle remplis pour un secteur MAJORÉ.

Le TAUX COMMUNAL GÉNÉRAL d'une commune = la ligne zone_application=Communale SANS
parcelle, en vigueur (date_fin null). Mesuré au 08/09/2026 : 24/24 communes du 974
présentes, toutes DEFINITIF (1 % à 5 %). La part DÉPARTEMENTALE (zone_application=
Départementale, commune null) vaut 2,5 % — CONFIRMÉE par la source (le YAML la servait
en « plafond légal à confirmer »).

Doctrine « aucun taux inventé » respectée : chaque taux vient de la délibération
officielle portée par la DGFiP, avec sa date d'effet. Purge + upsert (idempotent).
"""
from __future__ import annotations

import httpx
from sqlalchemy import text
from sqlalchemy.orm import Session

from .. import constants
from ..config import get_settings
from ..taxe_amenagement import _SECTEUR_DDL, _TAUX_DDL

SOURCE_NAME = "Taxe d'aménagement — taux communaux (délibérations)"
DATASET = "delta_deliberation_tam_17_01_23"
API_BASE = ("https://data.economie.gouv.fr/api/explore/v2.1/catalog/datasets/"
            f"{DATASET}/records")
# TAXE-INGEST-EXPORT — l'API /records d'Opendatasoft v2.1 PLAFONNE la pagination à offset < 10 000
# (au-delà : HTTP 400). Les secteurs du 974 au grain parcelle dépassent ce seuil (~11 636 lignes) →
# on passe par /exports/json, qui renvoie TOUT le jeu filtré en un tableau JSON, sans pagination.
EXPORT_BASE = ("https://data.economie.gouv.fr/api/explore/v2.1/catalog/datasets/"
               f"{DATASET}/exports/json")
# Le taux communal GÉNÉRAL : zone communale, sans secteur, en vigueur.
_WHERE_COMMUNAL = ('departement="974" and zone_application="Communale" '
                   'and parcelle is null and date_fin is null and taux is not null')
# La part départementale (une seule ligne) : zone départementale, commune null.
_WHERE_DEPARTEMENTAL = ('departement="974" and zone_application="Départementale" '
                        'and date_fin is null and taux is not null')
# TAXE-FIX-1 point 3 — les SECTEURS À TAUX MAJORÉ : zone communale, portée à la PARCELLE
# (prefixe/section/parcelle remplis), en vigueur. Chaque ligne = une parcelle du secteur.
_WHERE_SECTEUR = ('departement="974" and zone_application="Communale" '
                  'and parcelle is not null and date_fin is null and taux is not null')
# Bornes de plausibilité : la part communale légale va de 1 à 5 %, jusqu'à 20 % en
# secteur à aménager (CGI art. 1635 quater E/F). Un taux hors [0 ; 20] est écarté + listé.
# (DELTA porte des lignes sentinelles à 99 % au grain parcelle : les bornes les excluent.)
_BORNE_MIN, _BORNE_MAX = 0.0, 20.0
from ..taxe_amenagement import TAUX_SECTEUR_NON_PUBLIE  # noqa: E402  (marqueur code 99)


def _idu_from_delta(row: dict) -> str | None:
    """Reconstruit l'IDU cadastral (14 car.) d'une ligne DELTA au grain parcelle :
    INSEE(5=974+commune) + prefixe(3) + section(2) + parcelle(4), zéro-complétés. None si
    incomplet — on ne fabrique jamais un identifiant partiel."""
    dep = (row.get("departement") or "").strip()
    com = (row.get("commune") or "").strip()
    sec = (row.get("section") or "").strip()
    par = (row.get("parcelle") or "").strip()
    if dep != "974" or len(com) != 2 or not sec or not par:
        return None
    pre = (row.get("prefixe") or "").strip() or "000"
    idu = f"{dep}{com}{pre.zfill(3)}{sec.zfill(2)}{par.zfill(4)}"
    return idu if len(idu) == 14 else None

_SOURCE_LABEL = (f"DGFiP — application DELTA, jeu ouvert « {DATASET} » "
                 "(data.economie.gouv.fr), délibération {def_prov}")


def _fetch_records(where: str, *, client: httpx.Client) -> list[dict]:
    """Récupère les lignes de l'API ODS répondant au filtre (paginé, limit 100). ⚠ /records
    plafonne à offset < 10 000 : à réserver aux jeux courts (communal 24, départemental 1).
    Pour un jeu qui peut dépasser 10 000 lignes (secteurs), utiliser `_fetch_export`."""
    out: list[dict] = []
    offset = 0
    while True:
        r = client.get(API_BASE, params={"where": where, "limit": 100, "offset": offset})
        r.raise_for_status()
        results = r.json().get("results", [])
        out.extend(results)
        if len(results) < 100:
            break
        offset += 100
    return out


def _fetch_export(where: str, *, client: httpx.Client) -> list[dict]:
    """Récupère TOUTES les lignes répondant au filtre via /exports/json (aucune pagination, aucun
    plafond 10 000). Renvoie un tableau JSON complet — utilisé pour les secteurs (~11 636 lignes)."""
    r = client.get(EXPORT_BASE, params={"where": where})
    r.raise_for_status()
    data = r.json()
    # /exports/json renvoie un tableau direct (pas d'enveloppe {"results": …}).
    return data if isinstance(data, list) else data.get("results", [])


def ingest_taxe_amenagement(
    session: Session, *,
    records_communaux: list[dict] | None = None,
    record_departemental: dict | None = None,
    records_secteurs: list[dict] | None = None,
    client: httpx.Client | None = None,
    log=print,
) -> dict:
    """Alimente `taxe_amenagement_taux` (taux GÉNÉRAUX) et `taxe_amenagement_secteur` (SECTEURS à
    taux majoré, au grain parcelle) depuis DELTA — ou depuis des `records_*` fournis (tests).

    Rend {"n", "communes", "manquantes", "hors_bornes", "taux_departemental_pct", "secteurs",
    "secteurs_communes", "secteurs_hors_bornes"}. Le taux départemental est REMONTÉ (confirmation)
    mais N'entre PAS dans la table communale — il reste porté par la config datée (décision Vic)."""
    from .run_all import REUNION_COMMUNES

    if records_communaux is None:
        own = client is None
        c = client or httpx.Client(
            timeout=max(get_settings().http_timeout_s, 120.0),
            headers={"User-Agent": constants.USER_AGENT}, follow_redirects=True)
        try:
            records_communaux = _fetch_records(_WHERE_COMMUNAL, client=c)
            if record_departemental is None:
                dep = _fetch_records(_WHERE_DEPARTEMENTAL, client=c)
                record_departemental = dep[0] if dep else None
            # TAXE-FIX-1 point 3 — les secteurs à taux majoré (grain parcelle) : réingérés ici même.
            # TAXE-INGEST-EXPORT — via /exports/json (le jeu dépasse le plafond 10 000 de /records).
            if records_secteurs is None:
                records_secteurs = _fetch_export(_WHERE_SECTEUR, client=c)
        finally:
            if own:
                c.close()

    session.execute(text(_TAUX_DDL))   # idempotent, sur la session (transaction-safe)

    # Dédup défensive : on garde, par commune, la délibération à la date d'effet la plus
    # récente (l'API filtre déjà date_fin null, mais deux effets successifs peuvent coexister).
    par_insee: dict[str, dict] = {}
    hors_bornes: list[str] = []
    for row in records_communaux:
        dep = (row.get("departement") or "").strip()
        com = (row.get("commune") or "").strip()
        if dep != "974" or not com:
            continue
        insee = f"{dep}{com}"
        if len(insee) != 5 or not insee.startswith("974"):
            continue
        taux = row.get("taux")
        try:
            taux = float(taux)
        except (TypeError, ValueError):
            continue
        if not (_BORNE_MIN <= taux <= _BORNE_MAX):
            hors_bornes.append(f"{insee}={taux}")
            continue
        effet = (row.get("date_effet") or "").strip() or None
        prev = par_insee.get(insee)
        if prev is None or (effet or "") > (prev.get("date_effet") or ""):
            par_insee[insee] = {"taux": taux, "date_effet": effet,
                                "def_prov": (row.get("def_prov") or "").strip() or "?",
                                "libelle": (row.get("libelle_commune") or "").strip()}

    # INJECTION-SOLIDE-3 — passe par `remplacer_servie` : les taux communaux vont dans une STAGING,
    # contrôlés (non vide, écart sous seuil) puis échangés ATOMIQUEMENT. Un DELTA vide / en panne est
    # REFUSÉ → la version servie est conservée (`InjectionRefusee`). Plus de `DELETE FROM
    # taxe_amenagement_taux` à vif. Table sans géométrie.
    from .injection_sure import remplacer_servie, alerte_injection

    def _charger_taux(conn, staging):
        for insee, d in sorted(par_insee.items()):
            conn.execute(text(
                f'INSERT INTO "{staging}" (insee, part_communale_pct, source, delib_date, maj_at) '
                "VALUES (:i, :t, :s, :d, now())"),
                {"i": insee, "t": d["taux"],
                 "s": _SOURCE_LABEL.format(def_prov=d["def_prov"]),
                 "d": d["date_effet"]})

    remplacer_servie(
        session, table="taxe_amenagement_taux", charger_staging=_charger_taux, a_geometrie=False,
        couverture_974_min=0, delta_max_pct=50.0,
        alerter=alerte_injection("taxe_amenagement_taux", "Taxe d'aménagement — taux (DELTA/DGFiP)"))
    session.flush()

    vus = set(par_insee)
    manquantes = sorted(nom for insee, nom in REUNION_COMMUNES if insee not in vus)
    if manquantes:
        log(f"  ⚠ taxe d'aménagement : communes absentes de DELTA : {manquantes}")
    if hors_bornes:
        log(f"  ⚠ taxe d'aménagement : taux hors bornes écartés : {hors_bornes}")

    taux_dep = None
    if record_departemental is not None:
        try:
            taux_dep = float(record_departemental.get("taux"))
        except (TypeError, ValueError):
            taux_dep = None

    # TAXE-FIX-1 point 3 — SECTEURS À TAUX MAJORÉ (grain parcelle → IDU exact). Purge + upsert,
    # même doctrine (bornes [0;20] excluent les sentinelles 99 %, dédup sur la date d'effet).
    session.execute(text(_SECTEUR_DDL))
    par_idu: dict[str, dict] = {}
    secteurs_hors_bornes: list[str] = []
    for row in (records_secteurs or []):
        idu = _idu_from_delta(row)
        if not idu:
            continue
        try:
            taux = float(row.get("taux"))
        except (TypeError, ValueError):
            continue
        # Décision C6-D2 (30/11/2026) — le code 99 (« taux non défini », notice DGFiP) est GARDÉ comme
        # marqueur « taux de secteur non publié » : `taux_parcelle` sert alors le taux GÉNÉRAL en le
        # disant (aucun montant ne bouge). Jamais lu comme un taux (`taux_secteur` l'écarte).
        sentinelle = taux == TAUX_SECTEUR_NON_PUBLIE
        if not sentinelle and not (_BORNE_MIN <= taux <= _BORNE_MAX):
            secteurs_hors_bornes.append(f"{idu}={taux}")
            continue
        effet = (row.get("date_effet") or "").strip() or None
        prev = par_idu.get(idu)
        if sentinelle and prev is not None and prev["taux"] != TAUX_SECTEUR_NON_PUBLIE:
            continue                       # un vrai taux publié pour la parcelle prime sur le marqueur
        if not sentinelle and prev is not None and prev["taux"] == TAUX_SECTEUR_NON_PUBLIE:
            prev = None
        if prev is None or (effet or "") > (prev.get("date_effet") or ""):
            par_idu[idu] = {"taux": taux, "date_effet": effet,
                            "def_prov": (row.get("def_prov") or "").strip() or "?"}
    # INJECTION-SOLIDE-3 — idem : STAGING + swap atomique. Plus de `DELETE FROM taxe_amenagement_secteur`
    # à vif. La table est LÉGITIMEMENT vide si DELTA ne publie aucun secteur à taux majoré
    # (`autoriser_vide=True` : on exige un compte LISIBLE, pas strictement positif).
    def _charger_secteur(conn, staging):
        for idu, d in sorted(par_idu.items()):
            conn.execute(text(
                f'INSERT INTO "{staging}" (idu, insee, part_communale_pct, source, delib_date, maj_at) '
                "VALUES (:i, :n, :t, :s, :d, now())"),
                {"i": idu, "n": idu[:5], "t": d["taux"],
                 "s": _SOURCE_LABEL.format(def_prov=d["def_prov"]), "d": d["date_effet"]})

    remplacer_servie(
        session, table="taxe_amenagement_secteur", charger_staging=_charger_secteur, a_geometrie=False,
        couverture_974_min=0, delta_max_pct=90.0, autoriser_vide=True,
        alerter=alerte_injection("taxe_amenagement_secteur", "Taxe d'aménagement — secteurs majorés (DELTA)"))
    session.flush()
    non_publies = sorted(i for i, d in par_idu.items() if d["taux"] == TAUX_SECTEUR_NON_PUBLIE)
    if non_publies:
        log(f"  taxe d'aménagement : {len(non_publies)} parcelles en code 99 (taux de secteur non publié)")
    par_idu_majores = {i: d for i, d in par_idu.items() if d["taux"] != TAUX_SECTEUR_NON_PUBLIE}
    secteurs_communes = sorted({idu[:5] for idu in par_idu_majores})
    if par_idu_majores:
        log(f"  taxe d'aménagement : {len(par_idu_majores)} parcelles en secteur à taux majoré "
            f"({len(secteurs_communes)} communes)")
    if secteurs_hors_bornes:
        log(f"  ⚠ taxe d'aménagement : secteurs hors bornes écartés : {len(secteurs_hors_bornes)}")

    # La clé de fraîcheur de la fiche dépend du catalogue des sources. Dater
    # seulement les lignes fiscales laisserait survivre une fiche en cache.
    session.execute(text("UPDATE data_sources SET last_sync_at=now(), updated_at=now() "
                         "WHERE name=:name"), {"name": SOURCE_NAME})

    return {"n": len(par_insee), "communes": sorted(vus),
            "manquantes": manquantes, "hors_bornes": hors_bornes,
            "taux_departemental_pct": taux_dep,
            "secteurs": len(par_idu_majores), "secteurs_communes": secteurs_communes,
            "secteurs_non_publies": len(non_publies),
            "secteurs_hors_bornes": secteurs_hors_bornes}
