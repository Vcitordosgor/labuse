"""Ingestion SITADEL — flux national SDES/Dido, dispositif Sitadel3  [✓ live 10/07/2026].

Source VIVANTE des autorisations d'urbanisme (l'ODS Région, cf. permits.py, est mort depuis
2023-09). Dataset Dido « Liste des permis de construire et autres autorisations d'urbanisme »
(id 6513f0189d7d312c80ec5b5b, licence LO, MAJ MENSUELLE, historique 2013+, Sitadel3 depuis
mars 2026) — page : statistiques.developpement-durable.gouv.fr/donnees-des-permis-de-construire…

Endpoint retenu (API Dido v1, VÉRIFIÉ live) — export CSV filtré serveur, par datafile :
  GET https://data.statistiques.developpement-durable.gouv.fr/dido/api/v1
      /datafiles/{rid}/csv?withColumnName=true&DEP_CODE=eq:974
      [&DATE_REELLE_AUTORISATION=gte:YYYY-MM-DD]        ← delta du refresh mensuel
4 datafiles : PC/DP logements · PC/DP locaux non résidentiels · PA · PD (rids ci-dessous).

Schéma Sitadel3 VÉRIFIÉ sur données réelles (endpoint /rows, 10/07/2026), pas deviné :
 - identifiant/type : TYPE_DAU + NUM_DAU (logements, locaux) ; NUM_PA ; NUM_PD
 - état : ETAT_DAU | ETAT_PA | ETAT_PD (code) ; dates : DATE_REELLE_AUTORISATION,
   DATE_REELLE_DAACT (logements/locaux seulement), DPC_* ;
 - nature : NB_LGT_TOT_CREES, SURF_HAB_CREEE, DESTINATION_PRINCIPALE (logements) ;
 - cadastre : SEC_CADASTREn/NUM_CADASTREn — 3 paires aujourd'hui, JUSQU'À 15 annoncées
   (déploiement progressif Sitadel3) → boucle GÉNÉRIQUE sur les colonnes présentes ;
 - pétitionnaire : DENOM_DEM / SIREN_DEM / SIRET_DEM présents dans le flux OPEN DATA
   (personnes morales seulement, les physiques sont anonymisées — champs vides) →
   stockés dans raw (petitioner_name / petitioner_siren / petitioner_siret), index
   d'interrogation sur (raw->>'petitioner_siret') posé par ensure_indexes() ;
 - photovoltaïque : ANNONCÉ par le SDES, PAS ENCORE dans le flux au 10/07/2026 —
   capté automatiquement dans raw['pv'] dès qu'une colonne PV*/I_PHOTOVOLT* apparaîtra.

Contrats PRÉSERVÉS : schéma sitadel_permits inchangé (les évolutions passent par idu_codes
et raw), clés raw identiques à l'ODS (nb_lgt, surf_hab, destination, daact, etat) pour que
_nature()/_statut() (permits.py) et le signal new_permit_nearby restent intacts.

CLI idempotente :  python -m labuse.ingestion.permits_sdes            (backfill complet 2013+)
                   python -m labuse.ingestion.permits_sdes --refresh  (delta, recouvrement 3 mois)
"""
from __future__ import annotations

import csv
import io
import json
import re
from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy import text
from sqlalchemy.orm import Session

from .. import constants
from ..config import get_settings
from .permits import _idu  # même reconstruction IDU 14 car. que la voie ODS historique

DIDO = "https://data.statistiques.developpement-durable.gouv.fr/dido/api/v1"
DATASET_ID = "6513f0189d7d312c80ec5b5b"
SOURCE_NAME = "SITADEL (autorisations d'urbanisme)"
DEP = "974"

#: rid Dido par famille (VÉRIFIÉS live 10/07/2026) + colonnes identifiant/état propres à chacune.
DATAFILES = {
    "logements": {"rid": "8b35affb-55fc-4c1f-915b-7750f974446a",
                  "num": "NUM_DAU", "type_col": "TYPE_DAU", "etat": "ETAT_DAU"},
    "locaux":    {"rid": "f8f0700f-806c-40a7-83b1-f21cf507e7c4",
                  "num": "NUM_DAU", "type_col": "TYPE_DAU", "etat": "ETAT_DAU"},
    "pa":        {"rid": "96883f50-538b-41f9-a059-c6eb97e6a23a",
                  "num": "NUM_PA", "type_fixe": "PA", "etat": "ETAT_PA"},
    "pd":        {"rid": "1a9a2f0c-56fe-4e69-84a7-fbbda2121f02",
                  "num": "NUM_PD", "type_fixe": "PD", "etat": "ETAT_PD"},
}

REFRESH_OVERLAP_MONTHS = 3   # recouvrement du delta : capte les états/DAACT tardifs
_RX_CAD = re.compile(r"^SEC_CADASTRE(\d+)$")
_RX_PV = re.compile(r"PHOTOVOLT|^PV_|^I_PV", re.IGNORECASE)


def _fetch_csv(rid: str, since: str | None = None, timeout: float = 300.0,
               millesime: str | None = None) -> str:
    """CSV du datafile, FILTRÉ SERVEUR (DEP 974 [+ date ≥ since]) — dernier millésime par défaut.
    `millesime` (ex. '2026-10') épingle un millésime précis (reproductibilité / millésime courant non
    encore diffusé pour certains datafiles)."""
    params = ["withColumnName=true", "withColumnDescription=false", "withColumnUnit=false",
              f"DEP_CODE=eq:{DEP}"]
    if since:
        params.append(f"DATE_REELLE_AUTORISATION=gte:{since}")
    if millesime:
        params.append(f"millesime={millesime}")
    url = f"{DIDO}/datafiles/{rid}/csv?" + "&".join(params)
    with httpx.Client(timeout=timeout, headers={"User-Agent": constants.USER_AGENT},
                      follow_redirects=True) as c:
        r = c.get(url)
        r.raise_for_status()
        return r.text


def dernier_millesime_publie(http_get=None) -> str | None:
    """PROD-URGENT-1206 — millésime (« AAAA-MM ») DIFFUSÉ par le SDES : le plus ancien des derniers
    millésimes des 4 datafiles ingérés (un millésime n'est « publié » que quand tous l'ont). None si Dido
    est illisible. `http_get(url) -> dict` injectable (tests)."""
    def _get(url):
        with httpx.Client(timeout=30.0, headers={"User-Agent": constants.USER_AGENT},
                          follow_redirects=True) as c:
            r = c.get(url)
            r.raise_for_status()
            return r.json()
    try:
        d = (http_get or _get)(f"{DIDO}/datasets/{DATASET_ID}")
        rids = {df["rid"] for df in DATAFILES.values()}
        derniers = [max(m["millesime"] for m in f.get("millesimes") or [])
                    for f in d.get("datafiles") or [] if f.get("rid") in rids and f.get("millesimes")]
    except Exception:  # noqa: BLE001 — Dido injoignable : on ne conclut pas
        return None
    return min(derniers) if len(derniers) == len(rids) else None


def _commune_map(session: Session) -> dict[str, str]:
    """INSEE → nom de commune, dérivé du référentiel parcelles (les 24 communes)."""
    rows = session.execute(text(
        "SELECT DISTINCT substring(idu FROM 1 FOR 5), commune FROM parcels")).all()
    return {r[0]: r[1] for r in rows}


def _cadastre_pairs(fieldnames: list[str]) -> list[tuple[str, str]]:
    """Paires (SEC_CADASTREn, NUM_CADASTREn) RÉELLEMENT présentes — génériques (3 → 15)."""
    pairs = []
    for f in fieldnames:
        m = _RX_CAD.match(f)
        if m and f"NUM_CADASTRE{m.group(1)}" in fieldnames:
            pairs.append((f, f"NUM_CADASTRE{m.group(1)}"))
    return sorted(pairs, key=lambda p: int(_RX_CAD.match(p[0]).group(1)))


# OUTIL-PERMIS-FIX-16 (LOT 3) — la clé d'un permis n'est PLUS le seul numéro : un même NUM_DAU porte
# parfois DEUX autorisations de TYPES différents (ex. 9744121620163 = un PC sur BO0239 ET un DP sur
# CO0082). Keyer sur le seul numéro faisait écraser l'un par l'autre (dernière ligne gagne), et le PC
# caduc sur BO0239 disparaissait du signal. La clé de conflit est donc (permit_id, type). Les lignes
# d'un MÊME (permit_id, type) — un permis mixte réparti sur les fichiers logements + locaux, ou un permis
# sur plusieurs parcelles — sont FUSIONNÉES en amont (union des parcelles) avant l'upsert.
_UPSERT = text(
    """INSERT INTO sitadel_permits (permit_id, type, date, date_depot, idu_codes, commune, geom, raw)
       SELECT :pid, :typ, :dt, :ddep, CAST(:idus AS jsonb), :c,
              (SELECT centroid FROM parcels WHERE idu = ANY(:idu_arr) LIMIT 1),
              CAST(:raw AS jsonb)
       ON CONFLICT (permit_id, type) DO UPDATE SET
         date = EXCLUDED.date, date_depot = EXCLUDED.date_depot,
         idu_codes = EXCLUDED.idu_codes,
         commune = EXCLUDED.commune,
         raw = CASE WHEN sitadel_permits.idu_codes = EXCLUDED.idu_codes
                         AND sitadel_permits.raw ? 'geoloc' AND EXCLUDED.geom IS NULL
                    THEN EXCLUDED.raw || jsonb_build_object('geoloc', sitadel_permits.raw->'geoloc')
                    ELSE EXCLUDED.raw END,
         geom = CASE WHEN sitadel_permits.idu_codes = EXCLUDED.idu_codes AND EXCLUDED.geom IS NULL
                     THEN sitadel_permits.geom ELSE EXCLUDED.geom END""")


def ensure_indexes(session: Session, log=print) -> None:
    """Contrainte unique (permit_id, TYPE) — OUTIL-PERMIS-FIX-16 (LOT 3) : un numéro porté par deux types
    (PC + DP…) reste DEUX permis distincts, aucun n'écrase l'autre. Les doublons préexistants d'un même
    (permit_id, type) sont purgés d'abord (le meilleur survit : géolocalisé, puis le plus récent) + index
    pétitionnaire (raw->>'petitioner_siret')."""
    # bascule depuis l'ancien index UNIQUE (permit_id) seul (qui empêcherait deux types du même numéro).
    session.execute(text("DROP INDEX IF EXISTS uq_sitadel_permit"))
    purged = session.execute(text(
        """DELETE FROM sitadel_permits s USING (
             SELECT id, row_number() OVER (PARTITION BY permit_id, type
                      ORDER BY (geom IS NOT NULL) DESC, id DESC) AS rn
             FROM sitadel_permits WHERE permit_id IS NOT NULL) d
           WHERE s.id = d.id AND d.rn > 1""")).rowcount
    if purged:
        log(f"  doublons préexistants (permit_id, type) purgés : {purged}")
    session.execute(text(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_sitadel_permit_type "
        "ON sitadel_permits (permit_id, type)"))
    session.execute(text(
        "CREATE INDEX IF NOT EXISTS ix_sitadel_petitioner_siret "
        "ON sitadel_permits ((raw->>'petitioner_siret'))"))
    session.flush()


def _date_autorisation(rec: dict, raw: dict, stats: dict) -> str | None:
    """DATE_REELLE_AUTORISATION VALIDÉE (correctif Vic 04/08 : un permis daté au FUTUR est
    passé en base sans que personne ne lise le champ — symptôme d'un parse aveugle).
    Invalide ou future → None, valeur brute tracée dans raw, compteur BRUYANT au rapport
    d'ingestion. On n'invente jamais une date ; on refuse d'en servir une fausse."""
    val = (rec.get("DATE_REELLE_AUTORISATION") or "").strip() or None
    if val is None:
        return None
    try:
        d = datetime.fromisoformat(val[:10]).date()
    except ValueError:
        stats["dates_invalides"] += 1
        raw["date_autorisation_brute"] = val
        return None
    if d > datetime.now(timezone.utc).date():
        stats["dates_futures"] += 1
        raw["date_autorisation_brute"] = val
        return None
    return val


def _date_depot(rec: dict, raw: dict, stats: dict) -> str | None:
    """M38 — DR_DEPOT (date de dépôt) VALIDÉE, même discipline que la date d'autorisation :
    invalide ou future → None (valeur brute tracée, compteur bruyant). Le dépôt précède
    toujours l'autorisation ; une date de dépôt future est une anomalie de source, jamais
    servie. On n'invente jamais une date."""
    val = (rec.get("DR_DEPOT") or "").strip() or None
    if val is None:
        return None
    try:
        d = datetime.fromisoformat(val[:10]).date()
    except ValueError:
        stats["depots_invalides"] += 1
        raw["date_depot_brute"] = val
        return None
    if d > datetime.now(timezone.utc).date():
        stats["depots_futurs"] += 1
        raw["date_depot_brute"] = val
        return None
    return val


def _fusionner(pending: dict, cle: tuple, params: dict) -> None:
    """OUTIL-PERMIS-FIX-16 (LOT 3) — accumule une ligne d'ingestion dans `pending[cle]` (cle =
    (permit_id, type)) : UNION des parcelles (`idus`), union des champs `raw` (on ne REMPLACE jamais un
    champ déjà renseigné — un permis mixte complète nb_lgt côté logements et surf côté locaux), date/dépôt
    = première valeur non nulle. Un permis sur plusieurs lignes garde ainsi TOUTES ses parcelles."""
    cur = pending.get(cle)
    if cur is None:
        pending[cle] = params
        return
    for i in params["_idus"]:
        if i not in cur["_idus"]:
            cur["_idus"].append(i)
    cur["dt"] = cur["dt"] or params["dt"]
    cur["ddep"] = cur["ddep"] or params["ddep"]
    cur["c"] = cur["c"] or params["c"]
    if params["_raw"].get("famille") == "locaux":
        for k in ("surf_loc", "surfaces_destinations"):
            if params["_raw"].get(k) not in (None, ""):
                cur["_raw"][k] = params["_raw"][k]
    for k, v in params["_raw"].items():
        if v not in (None, "") and cur["_raw"].get(k) in (None, ""):
            cur["_raw"][k] = v


def ingest_sdes(session: Session, since: str | None = None, log=print,
                millesime: str | None = None) -> dict:
    """Ingestion (backfill si since=None, delta sinon) des 4 datafiles — idempotente (upsert).
    `millesime` épingle un millésime SDES précis (reproductibilité)."""
    communes = _commune_map(session)
    stats = {"lignes": 0, "upserts": 0, "sans_cadastre": 0, "petitioner": 0, "pv_col": None,
             "dates_futures": 0, "dates_invalides": 0, "depots_futurs": 0, "depots_invalides": 0}
    # OUTIL-PERMIS-FIX-16 (LOT 3) — on ACCUMULE toutes les lignes par (permit_id, type) AVANT d'upserter,
    # pour unir les parcelles d'un permis réparti sur plusieurs lignes (fichiers logements+locaux, ou
    # plusieurs parcelles). Un même numéro porté par deux types reste deux entrées distinctes.
    pending: dict[tuple, dict] = {}
    for key, df in DATAFILES.items():
        raw_csv = _fetch_csv(df["rid"], since=since, millesime=millesime)
        reader = csv.DictReader(io.StringIO(raw_csv), delimiter=";")
        fields = reader.fieldnames or []
        pairs = _cadastre_pairs(fields)
        pv_cols = [f for f in fields if _RX_PV.search(f)]
        if pv_cols and not stats["pv_col"]:
            stats["pv_col"] = pv_cols[0]
        n_file = 0
        for rec in reader:
            stats["lignes"] += 1
            insee = (rec.get("COMM") or "").strip()
            pid = (rec.get(df["num"]) or "").strip()
            if not insee or not pid:
                continue
            idus = []
            for sec_col, num_col in pairs:
                idu = _idu(insee, rec.get(sec_col), rec.get(num_col))
                if idu and idu not in idus:
                    idus.append(idu)
            if not idus:
                stats["sans_cadastre"] += 1
            raw = {"src": "SDES Dido — Sitadel3 (974)",
                   "sdes_courant": True,
                   "surf_loc": rec.get("SURF_LOC_CREEE"),
                   "nb_lgt": rec.get("NB_LGT_TOT_CREES"),
                   "surf_hab": rec.get("SURF_HAB_CREEE"),
                   "destination": rec.get("DESTINATION_PRINCIPALE"),
                   "daact": rec.get("DATE_REELLE_DAACT") or None,
                   "etat": rec.get(df["etat"]),
                   # OUTIL-PERMIS-FIX-4 (Point 2) — ANNÉE DE DÉPÔT (AN_DEPOT) : la SEULE date de dépôt
                   # fiable du flux. `DR_DEPOT` est corrompu (= date d'autorisation, ou postérieur dans
                   # 62,6 % des cas) → la couche des délais la lit ICI, pas DR_DEPOT (date_depot).
                   "an_depot": (rec.get("AN_DEPOT") or "").strip() or None,
                   "famille": key,
                   "insee": insee}
            if millesime:
                raw["sdes_millesime"] = millesime
            if key == "locaux":
                raw["surfaces_destinations"] = {
                    dest: rec[f"SURF_{dest}_CREEE"]
                    for dest in ("AGR", "COM", "PUB", "HEB", "BUR", "IND", "ENT")
                    if rec.get(f"SURF_{dest}_CREEE") not in (None, "", "0")
                }
            # RETOURS-13 R30 — l'ADRESSE DU TERRAIN (colonnes ADR_* du flux) voyage dans raw :
            # c'est le REPLI de géolocalisation quand la parcelle du permis a DISPARU du cadastre
            # (division/remembrement — cas du PC hôtel 97441816A0077, parcelle BC0328 divisée :
            # 10 799 permis sur 50 541 étaient sans geom, invisibles de la carte et des fiches).
            adr_num = (rec.get("ADR_NUM_TER") or "").strip()
            adr_voie = (rec.get("ADR_LIBVOIE_TER") or "").strip()
            adr_lieudit = (rec.get("ADR_LIEUDIT_TER") or "").strip()
            if adr_num or adr_voie or adr_lieudit:
                raw["adr_num"] = adr_num or None
                raw["adr_voie"] = adr_voie or None
                raw["adr_lieudit"] = adr_lieudit or None
            denom, siren, siret = (rec.get("DENOM_DEM") or "").strip(), \
                (rec.get("SIREN_DEM") or "").strip(), (rec.get("SIRET_DEM") or "").strip()
            if denom or siret or siren:   # personnes morales seulement (PP anonymisées → vides)
                raw.update({"petitioner_name": denom or None,
                            "petitioner_siren": siren or None,
                            "petitioner_siret": siret or None})
                stats["petitioner"] += 1
            for col in pv_cols:
                if rec.get(col) not in (None, ""):
                    raw["pv"] = rec[col]
            typ = (rec.get(df.get("type_col")) or df.get("type_fixe") or "").strip() or None
            # accumulation par (permit_id, type) — l'upsert (union des parcelles) est fait après.
            _fusionner(pending, (pid, typ or ""), {
                "pid": pid, "typ": typ,
                "dt": _date_autorisation(rec, raw, stats),
                "ddep": _date_depot(rec, raw, stats),   # M38 : date de dépôt Sitadel (DR_DEPOT)
                "c": communes.get(insee, insee),
                "_idus": list(idus), "_raw": raw})
            n_file += 1
        if not since and not n_file:
            raise ValueError(f"Publication Sitadel incomplète : fichier {key} vide")
        log(f"  ✓ {key} : {n_file} lignes lues")
    # upsert des permis fusionnés (une ligne par (permit_id, type), toutes parcelles unies).
    # Reconcile membership only after reading all four complete files. Retain the
    # historical records and their last known vintage for traceability.
    session.execute(text("SELECT pg_advisory_xact_lock(hashtext('labuse.ingest_sdes'))"))
    if since is None:
        session.execute(text("""
            UPDATE sitadel_permits s SET raw = s.raw || jsonb_build_object('sdes_courant', false)
            WHERE s.raw->>'src' LIKE 'SDES Dido%'
              AND s.raw->>'sdes_courant' IS DISTINCT FROM 'false'
              AND NOT EXISTS (
                SELECT FROM jsonb_to_recordset(CAST(:actes AS jsonb)) AS a(n text, t text)
                WHERE a.n = s.permit_id AND a.t = s.type)
        """), {"actes": json.dumps([{"n": n, "t": t} for n, t in pending])})
    for i, p in enumerate(pending.values(), 1):
        session.execute(_UPSERT, {
            "pid": p["pid"], "typ": p["typ"], "dt": p["dt"], "ddep": p["ddep"], "c": p["c"],
            "idus": json.dumps(p["_idus"]), "idu_arr": p["_idus"],
            "raw": json.dumps(p["_raw"], ensure_ascii=False)})
        stats["upserts"] += 1
        if i % 2000 == 0:
            session.flush()
            log(f"  upsert {i}/{len(pending)}…")
    session.flush()
    log(f"  ✓ {len(pending)} permis distincts (permit_id, type) upsertés")
    return stats


def geocode_missing(session: Session, log=print, cap_pairs: int = 400) -> dict:
    """Fallback géoloc des permis SANS geom : centroïdes cadastraux via API Carto, PAR
    (commune, section) réellement référencée — version CIBLÉE de
    permits.geocode_permits_via_cadastre (qui balaye toutes les sections d'UNE commune).

    ⚠ Portée réelle (mesuré au backfill 10/07/2026) : le référentiel `parcels` EST le cadastre
    courant complet des 24 communes → une référence qui échoue la jointure parcels échoue
    aussi API Carto (parcelle disparue : remembrement/division depuis le permis). On ne
    requête donc QUE les sections ABSENTES du référentiel (bbox partielle, commune ajoutée…) ;
    le reliquat non géolocalisable est un état de fait de la source, pas un manque à combler."""
    from ..connectors.cadastre import CadastreConnector, parse_parcelles
    before = session.execute(text(
        "SELECT count(*) FROM sitadel_permits WHERE geom IS NOT NULL")).scalar()
    pairs = session.execute(text(
        """WITH miss AS (
             SELECT DISTINCT substring(idu FROM 1 FOR 5) AS insee, substring(idu FROM 9 FOR 2) AS sec
             FROM (SELECT jsonb_array_elements_text(idu_codes) AS idu
                   FROM sitadel_permits WHERE geom IS NULL) q WHERE idu IS NOT NULL)
           SELECT m.insee, m.sec FROM miss m
           WHERE NOT EXISTS (SELECT 1 FROM parcels p
                             WHERE p.idu LIKE m.insee || '000' || m.sec || '%')
           ORDER BY 1, 2""")).all()
    log(f"  géoloc fallback : {len(pairs)} sections hors référentiel à interroger")
    if len(pairs) > cap_pairs:
        log(f"  ⚠ plafonné à {cap_pairs} (relancer pour la suite)")
        pairs = pairs[:cap_pairs]
    conn = CadastreConnector()
    lookup: dict[str, str] = {}
    for insee, sec in pairs:
        try:
            fc = conn.fetch_by_section(insee, sec)
        except Exception:  # noqa: BLE001 — une section qui échoue n'arrête pas le lot
            continue
        for p in parse_parcelles(fc):
            if p.get("idu") and p.get("geometry"):
                lookup[p["idu"]] = json.dumps(p["geometry"])
    n = 0
    for pid, idus in session.execute(text(
            "SELECT id, idu_codes FROM sitadel_permits WHERE geom IS NULL")).all():
        gj = next((lookup[i] for i in (idus or []) if i in lookup), None)
        if gj:
            session.execute(text(
                "UPDATE sitadel_permits SET geom = ST_Centroid(ST_SetSRID(ST_GeomFromGeoJSON(:gj),4326)) "
                "WHERE id = :id"), {"gj": gj, "id": pid})
            n += 1
    session.flush()
    after = session.execute(text(
        "SELECT count(*) FROM sitadel_permits WHERE geom IS NOT NULL")).scalar()
    return {"avant": int(before), "ajoutes": n, "apres": int(after), "paires": len(pairs)}


def geocode_par_adresse(session: Session, log=print) -> dict:
    """RETOURS-13 R30 — REPLI ADRESSE → PARCELLE pour les permis SANS geom dont la parcelle a
    disparu du cadastre (division/remembrement : ni `parcels`, ni l'API Carto ne la connaissent —
    seul le repli adresse reste). Appariement PRUDENT sur la BAN interne (`adresses`) :
    numéro + voie (insensible casse/accents) + commune EXACTS — jamais un « au plus proche »
    (faux positif = péché cardinal). Le permis géolocalisé par adresse est MARQUÉ
    (raw.geoloc = 'adresse') : la fiche peut dire que la position est celle de l'adresse."""
    session.execute(text("CREATE EXTENSION IF NOT EXISTS unaccent"))
    n = session.execute(text(
        """UPDATE sitadel_permits s
           SET geom = a.geom,
               raw = s.raw || jsonb_build_object(
                 'geoloc', 'adresse (BAN interne — parcelle du permis absente du cadastre courant)')
           FROM adresses a
           WHERE s.geom IS NULL
             AND s.raw->>'adr_voie' IS NOT NULL AND s.raw->>'adr_num' IS NOT NULL
             AND a.insee = s.raw->>'insee'
             AND lower(unaccent(a.voie)) = lower(unaccent(s.raw->>'adr_voie'))
             AND a.numero = s.raw->>'adr_num'
             AND a.geom IS NOT NULL""")).rowcount
    # 2e passe — ORTHOGRAPHE APPROCHÉE (le formulaire Cerfa écrit « ROLLAND GARROS », la BAN
    # « Roland Garros ») : similarité trigram ≥ 0,8, numéro + commune toujours EXACTS, et
    # UNIQUEMENT si UNE SEULE voie candidate dépasse le seuil (ambiguïté → on ne rattache pas).
    session.execute(text("CREATE EXTENSION IF NOT EXISTS pg_trgm"))
    n2 = session.execute(text(
        """WITH brut AS (
             SELECT s.id AS sid, a.geom, lower(unaccent(a.voie)) AS voie_n,
                    similarity(lower(unaccent(a.voie)), lower(unaccent(s.raw->>'adr_voie'))) AS sim
             FROM sitadel_permits s
             JOIN adresses a ON a.insee = s.raw->>'insee' AND a.numero = s.raw->>'adr_num'
             WHERE s.geom IS NULL AND s.raw->>'adr_voie' IS NOT NULL AND s.raw->>'adr_num' IS NOT NULL
               AND a.geom IS NOT NULL
               AND similarity(lower(unaccent(a.voie)), lower(unaccent(s.raw->>'adr_voie'))) >= 0.8),
           uniq AS (
             SELECT sid FROM brut GROUP BY sid HAVING count(DISTINCT voie_n) = 1),
           cand AS (
             SELECT b.sid, b.geom,
                    row_number() OVER (PARTITION BY b.sid ORDER BY b.sim DESC) AS rn
             FROM brut b JOIN uniq u USING (sid))
           UPDATE sitadel_permits s
           SET geom = c.geom,
               raw = s.raw || jsonb_build_object(
                 'geoloc', 'adresse (BAN interne, orthographe approchée — parcelle absente du cadastre courant)')
           FROM cand c
           WHERE s.id = c.sid AND c.rn = 1""")).rowcount
    n += int(n2)
    # 3e passe — NUMÉRO ABSENT DE LA BAN (trous de numérotation : « 50 av. Roland Garros » à
    # Sainte-Marie, la BAN saute de 20 à 62 — cas du PC hôtel 97441816A0077) : INTERPOLATION
    # linéaire entre les deux numéros ENCADRANTS de la même voie (voie appariée en orthographe
    # approchée sim ≥ 0,8, écart entre bornes ≤ 1 km). Position APPROXIMATIVE, marquée telle
    # quelle — un permis localisé « quelque part sur la bonne voie » vaut mieux qu'un permis
    # invisible, tant que la nature de la position est DITE.
    n3 = session.execute(text(
        """WITH cibles AS (
             SELECT s.id AS sid, s.raw->>'insee' AS insee,
                    lower(unaccent(s.raw->>'adr_voie')) AS voie_cible,
                    (s.raw->>'adr_num')::int AS num
             FROM sitadel_permits s
             WHERE s.geom IS NULL AND s.raw->>'adr_voie' IS NOT NULL
               AND s.raw->>'adr_num' ~ '^[0-9]+$'),
           bornes AS (
             SELECT c.sid, c.num,
                    (SELECT a.geom FROM adresses a
                      WHERE a.insee = c.insee AND a.geom IS NOT NULL AND a.numero ~ '^[0-9]+$'
                        AND similarity(lower(unaccent(a.voie)), c.voie_cible) >= 0.8
                        AND a.numero::int < c.num
                      ORDER BY a.numero::int DESC LIMIT 1) AS g_bas,
                    (SELECT a.numero::int FROM adresses a
                      WHERE a.insee = c.insee AND a.geom IS NOT NULL AND a.numero ~ '^[0-9]+$'
                        AND similarity(lower(unaccent(a.voie)), c.voie_cible) >= 0.8
                        AND a.numero::int < c.num
                      ORDER BY a.numero::int DESC LIMIT 1) AS n_bas,
                    (SELECT a.geom FROM adresses a
                      WHERE a.insee = c.insee AND a.geom IS NOT NULL AND a.numero ~ '^[0-9]+$'
                        AND similarity(lower(unaccent(a.voie)), c.voie_cible) >= 0.8
                        AND a.numero::int > c.num
                      ORDER BY a.numero::int ASC LIMIT 1) AS g_haut,
                    (SELECT a.numero::int FROM adresses a
                      WHERE a.insee = c.insee AND a.geom IS NOT NULL AND a.numero ~ '^[0-9]+$'
                        AND similarity(lower(unaccent(a.voie)), c.voie_cible) >= 0.8
                        AND a.numero::int > c.num
                      ORDER BY a.numero::int ASC LIMIT 1) AS n_haut
             FROM cibles c),
           interp AS (
             SELECT sid,
                    ST_LineInterpolatePoint(ST_MakeLine(g_bas, g_haut),
                      (num - n_bas)::float / NULLIF(n_haut - n_bas, 0)) AS g
             FROM bornes
             WHERE g_bas IS NOT NULL AND g_haut IS NOT NULL AND n_haut > n_bas
               AND ST_Distance(g_bas::geography, g_haut::geography) <= 1000)
           UPDATE sitadel_permits s
           SET geom = i.g,
               raw = s.raw || jsonb_build_object(
                 'geoloc', 'adresse interpolée entre numéros voisins de la voie (position approximative)')
           FROM interp i WHERE s.id = i.sid AND i.g IS NOT NULL""")).rowcount
    n += int(n3)
    session.flush()
    reste = session.execute(text(
        "SELECT count(*) FROM sitadel_permits WHERE geom IS NULL")).scalar()
    log(f"  géoloc par adresse : {n} permis rattachés (dont {n2} en orthographe approchée, "
        f"{n3} interpolés entre numéros) · {reste} restent sans geom "
        "(ni parcelle courante, ni adresse appariable — état de fait de la source, dit)")
    return {"rattaches_adresse": int(n), "restants_sans_geom": int(reste)}


def refresh_since(session: Session) -> str | None:
    """OUTIL-PERMIS-FIX-1 (LOT 4) — CORRECTION-SAFE : renvoie None (re-fetch du millésime COMPLET).

    La borne du delta était max(date) − 3 mois, avec un filtre serveur `DATE_REELLE_AUTORISATION=gte:since`.
    Or le SDES publie un fichier CUMULATIF mensuel qui CORRIGE des permis anciens : la correction qui a
    déplacé 97440925G0371 de 12/12/2025 à 16/02/2026 — deux dates ANTÉRIEURES à la fenêtre de 3 mois —
    n'était jamais re-fetchée (le filtre l'excluait), donc la date périmée restait en base (constat du
    relecteur). L'API Dido ne filtre QUE sur la date d'autorisation (pas de date de MODIFICATION) : la
    seule voie pour réconcilier toute correction est de re-charger le millésime complet et de ré-upserter
    (idempotent, `ON CONFLICT`). Le volume (dép. 974, ~50 k lignes, quelques Mo) rend ce plein mensuel
    acceptable. La constante `REFRESH_OVERLAP_MONTHS` n'est donc plus une borne de date, elle est conservée
    pour mémoire (voir le compte-rendu OUTIL-PERMIS-FIX-1, LOT 4)."""
    return None


def run(refresh: bool = False, geocode: bool = True, log=print, millesime: str | None = None) -> dict:
    """Point d'entrée (CLI + cron) : ingestion + fallback géoloc + traçage ingestion_runs.
    `millesime` épingle un millésime SDES précis (reproductibilité ; millésime courant non diffusé)."""
    from ..db import session_scope

    with session_scope() as s:
        run_id = s.execute(text(
            "INSERT INTO ingestion_runs (commune, status) VALUES (:c, 'running') RETURNING id"),
            {"c": f"974 (SDES Sitadel3{' — refresh' if refresh else ' — backfill'})"}).scalar()
        s.commit()
        try:
            ensure_indexes(s, log=log)
            since = refresh_since(s) if refresh else None
            # OUTIL-PERMIS-FIX-1 (LOT 4) — refresh = réconciliation PLEINE (corrections SDES captées),
            # since vaut None dans les deux cas désormais (cf. refresh_since).
            log("SDES Sitadel3 — " + ("réconciliation mensuelle (millésime complet, corrections captées)"
                                       if refresh else "backfill complet 2013+"))
            stats = ingest_sdes(s, since=since, log=log, millesime=millesime)
            if geocode:
                stats["geocode"] = geocode_missing(s, log=log)
                # R30 — le repli ADRESSE passe APRÈS le repli cadastral (une parcelle disparue
                # n'est ni dans parcels ni à l'API Carto ; seule l'adresse du permis la localise).
                stats["geocode_adresse"] = geocode_par_adresse(s, log=log)
            # OUTIL-PERMIS-FIX-8 (LOT 3) — la couche des délais `m10_permit_delais` est DÉCOMMISSIONNÉE
            # (le délai d'instruction n'a jamais été mesuré ; axe retiré du classement, contre-audit
            # ASTRA-4). La ré-ingestion ne la reconstruit plus et ne (ré)installe plus son trigger : m10
            # ne nourrit plus aucun calcul ni écran. La table/déclencheur résiduels en base sont dormants
            # (zéro lecteur) ; leur suppression est une migration à passer en prod (cf. compte-rendu).
            s.execute(text(
                "UPDATE ingestion_runs SET finished_at = now(), status = 'ok', "
                "parcels_count = :n WHERE id = :id"), {"n": stats["upserts"], "id": run_id})
            # M38 : millésime canonique = horizon réel des données ingérées (dernier mois
            # couvert, dépôt OU autorisation). Point de calcul unique lu par le bloc fiche.
            s.execute(text(
                "UPDATE data_sources SET last_sync_at = now(), source_cadence = 'mensuelle', "
                "source_millesime = ("
                "  SELECT to_char(max(greatest(coalesce(date::date, date_depot), "
                "         coalesce(date_depot, date::date))), 'YYYY-MM') FROM sitadel_permits) "
                "WHERE name = :n"),
                {"n": SOURCE_NAME})
        except Exception:
            s.rollback()
            s.execute(text(
                "UPDATE ingestion_runs SET finished_at = now(), status = 'error' WHERE id = :id"),
                {"id": run_id})
            s.commit()
            raise
        s.commit()
    log(f"✓ SDES Sitadel3 : {stats}")
    return stats


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description="Ingestion SITADEL via SDES/Dido (Sitadel3, dep 974)")
    ap.add_argument("--refresh", action="store_true",
                    help="réconciliation mensuelle : re-charge le millésime complet et ré-upserte "
                         "(idempotent) — capte les CORRECTIONS SDES sur permis anciens (LOT 4)")
    ap.add_argument("--no-geocode", action="store_true",
                    help="sauter le fallback géoloc API Carto (réseau)")
    args = ap.parse_args()
    get_settings()  # échoue tôt si l'env DB est absent
    run(refresh=args.refresh, geocode=not args.no_geocode)
