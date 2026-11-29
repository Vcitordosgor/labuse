"""Droits fonciers complets des personnes morales (OUTIL-SCAN-FIX-1, bloquant 1).

Le fichier DGFiP « parcelles des personnes morales » restitue UNE LIGNE PAR (parcelle, titulaire,
droit) — col. 17 « CODE DROIT RÉEL OU PARTICULIER » (P propriétaire, G gérant/mandataire/
gestionnaire, B bailleur à construction, U/N usufruit/nue-propriété, E emphytéote, F/D/T foncier,
S syndic, Z gestion d'un bien de l'État…). Le loader historique (`personnes_morales.py`) dédoublonne
par idu et JETTE le droit → une société seulement gestionnaire d'une parcelle apparaît « propriétaire ».

Ce module charge TOUS les titulaires et TOUS leurs droits dans `parcelle_pm_droit` (table COMPLÈTE,
plusieurs lignes par idu), SANS toucher les lecteurs existants. La table de prod
`parcelle_personne_morale` (une ligne / idu, lue par tout le socle) est, elle, recalculée à part comme
« TITULAIRE PRINCIPAL » par une règle déterministe (propriétaire d'abord, gestionnaire en dernier) :
`recompute_principal`. Deux exécutions donnent le même principal (tri total, aucun aléa).

Idempotent : chargement par (millesime, idu, siren, droit_code) ; purge du millésime avant réinsertion.
"""
from __future__ import annotations

import csv
import io
import zipfile
from pathlib import Path

import httpx
from sqlalchemy import text
from sqlalchemy.orm import Session

from .. import constants

SOURCE = "DGFiP — parcelles des personnes morales (droits complets)"
_BASE = ("https://data.economie.gouv.fr/api/v2/catalog/datasets/"
         "fichiers-des-locaux-et-des-parcelles-des-personnes-morales/attachments/")

#: attachment data.economie 2026 — la tranche « 61 à 976 » contient le 974 (graphie réelle du catalogue).
ATTACHMENT_2026_61_976 = "fichiers_des_parcelles_dpts_61_a_976_situation_2026zip"

#: positions (0-indexées) du CSV DGFiP 2026 — 24 colonnes, séparateur ';', VÉRIFIÉES sur l'entête réel
#: (descriptif officiel 2026). Nouveauté vs loader historique : `droit` = col. 17 (était sautée).
_COL = {"dep": 0, "direction": 1, "commune": 2, "prefixe": 4, "section": 5, "nplan": 6,
        "droit": 17, "siren": 19, "groupe": 20, "forme": 22, "denomination": 23}
_NB_COLONNES_ATTENDU = 24

#: Priorité du droit pour choisir le « titulaire principal » d'une parcelle (1 = gagne).
#: Ordre validé (LOT 0) : propriétaire d'abord → gestionnaire en dernier, autres droits ensuite.
#: Codes du descriptif DGFiP 2026 + Z (« gestion d'un bien de l'État », auto-décrit, hors tableau).
_RANG_DROIT = {
    "P": 1, "X": 1,              # propriétaire (X = La Poste occupant ET propriétaire)
    "U": 2,                      # usufruitier
    "N": 3,                      # nu-propriétaire
    "B": 4,                      # bailleur à construction (propriétaire du sol)
    "V": 5,                      # bailleur d'un bail à réhabilitation (propriétaire)
    # CORRECTION-1 — toute la famille « propriété » (P/X/U/N/B/V) passe AVANT les droits qui n'en
    # sont pas : V remonte de 7 à 5 (devant l'emphytéote), E et F/D/T reculent d'un rang.
    "E": 6,                      # emphytéote (preneur d'un bail emphytéotique, pas propriétaire)
    "F": 7, "D": 7, "T": 7,      # foncier / domanier / ténuyer (domaine congéable)
    "S": 8,                      # syndic de copropriété
    "G": 9, "Q": 9, "Z": 9,      # gérant / mandataire / gestionnaire
}
_RANG_AUTRE = 10                 # R, W, A, K, L, H, O, J, Y, vide… (non titulaires de propriété)

#: familles servies à l'écran Possession (comptes + liste séparés).
#: CORRECTION-1 — FAMILLE « PROPRIÉTÉ » = P, X, U, N **+ B (bailleur à construction : il reste
#: propriétaire du sol, le preneur R construit) + V (bailleur d'un bail à réhabilitation)**. C'est la
#: règle UNIQUE du « propriétaire servi » (`labuse.proprietaire_servi`) : fiche, Blocs, Successions,
#: Courrier, Copilote. Hors propriété : gestion (G/Q/Z/S) et autres droits (E emphytéote, R preneur…).
FAMILLE_PROPRIETE = {"P", "X", "U", "N", "B", "V"}
FAMILLE_GESTION = {"G", "Q", "Z", "S"}
# tout le reste = « autres droits » (E, F, D, T, R, W, A, K, L, H, O, J, Y…)


def rang_droit(code: str | None) -> int:
    return _RANG_DROIT.get((code or "").strip().upper(), _RANG_AUTRE)


def famille_droit(code: str | None) -> str:
    c = (code or "").strip().upper()
    if c in FAMILLE_PROPRIETE:
        return "propriete"
    if c in FAMILLE_GESTION:
        return "gestion"
    return "autres"


def _split_code(v: str | None) -> tuple[str, str]:
    """« P - Propriétaire » → ('P', 'Propriétaire'). Garde la valeur nue si pas de séparateur."""
    v = (v or "").strip()
    if " - " in v:
        c, lib = v.split(" - ", 1)
        return c.strip()[:4], lib.strip()[:80]
    return v[:4], ""


def url_2026() -> str:
    return _BASE + ATTACHMENT_2026_61_976


def _est_974(r: list[str]) -> bool:
    dep = (r[_COL["dep"]] or "").strip()
    return dep == "974" or (dep == "97" and (r[_COL["direction"]] or "").strip() == "4")


def _build_idu(insee: str, prefixe: str, section: str, nplan: str) -> str | None:
    section = (section or "").strip()
    nplan = (nplan or "").strip()
    if not section or not nplan:
        return None
    pref = (prefixe or "").strip() or "000"
    return f"{insee}{pref.zfill(3)}{section.zfill(2)}{nplan.zfill(4)}"


def _decode(raw: bytes) -> str:
    for enc in ("utf-8-sig", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1", errors="replace")


def fetch_974_csv(dest_dir: str | Path = "/tmp/dgfip_pm_2026") -> Path:
    """Télécharge le ZIP 2026 (tranche 61→976, ~149 Mo, cache disque) et extrait le CSV 974."""
    dest = Path(dest_dir)
    dest.mkdir(parents=True, exist_ok=True)
    zip_path = dest / f"{ATTACHMENT_2026_61_976}.zip"
    csv_path = dest / "PM_26_NB_974.csv"
    if csv_path.exists() and csv_path.stat().st_size > 0:
        return csv_path
    if not (zip_path.exists() and zip_path.stat().st_size > 0):
        with httpx.Client(timeout=1800.0, follow_redirects=True,
                          headers={"User-Agent": constants.USER_AGENT}) as c, \
             zip_path.open("wb") as f:
            with c.stream("GET", url_2026()) as r:
                r.raise_for_status()
                for chunk in r.iter_bytes():
                    f.write(chunk)
    zf = zipfile.ZipFile(zip_path)
    membre = next((n for n in zf.namelist() if "974" in n and n.lower().endswith(".csv")), None)
    if membre is None:
        raise RuntimeError(f"2026 : aucun CSV 974 dans le ZIP ({len(zf.namelist())} membres)")
    csv_path.write_bytes(zf.read(membre))
    return csv_path


def ensure_table(session: Session, table: str = "parcelle_pm_droit", commit: bool = True) -> None:
    # `table` paramétrable (tables d'ATTENTE de la bascule : « …_staging ») ; index/contrainte suffixés
    # par le nom de table pour éviter toute collision d'objet.
    suf = table.replace("parcelle_pm_droit", "pm_droit")
    session.execute(text(
        f'CREATE TABLE IF NOT EXISTS "{table}" ('
        " id bigserial PRIMARY KEY,"
        " idu varchar(14) NOT NULL,"
        " siren varchar(20), denomination varchar(200), forme_juridique varchar(20),"
        " groupe smallint, groupe_label varchar(80),"
        " droit_code varchar(4), droit_label varchar(80), ordre_titulaire smallint,"
        " millesime varchar(8), source varchar(120), url_source text,"
        " date_import timestamptz NOT NULL DEFAULT now(),"
        f' CONSTRAINT uq_{suf} UNIQUE (millesime, idu, siren, droit_code))'))
    session.execute(text(f'CREATE INDEX IF NOT EXISTS ix_{suf}_idu ON "{table}"(idu)'))
    session.execute(text(f'CREATE INDEX IF NOT EXISTS ix_{suf}_siren ON "{table}"(siren)'))
    if commit:
        session.commit()


def _sniff_header(txt: str) -> list[str]:
    header = next(csv.reader(io.StringIO(txt), delimiter=";"))
    if len(header) != _NB_COLONNES_ATTENDU:
        raise RuntimeError(f"{len(header)} colonnes (≠ {_NB_COLONNES_ATTENDU}) — schéma divergent : "
                           f"{header}")
    return header


def parse_droits(csv_path: str | Path) -> dict[str, list[dict]]:
    """Lecture PURE du CSV DGFiP 974 (aucune écriture) : {idu: [titulaires]} avec, pour chaque
    (idu, siren, droit), son `ordre` de priorité sur la parcelle (1 = principal, propriétaire d'abord).
    Source UNIQUE de la règle d'ordre : `ingest_droits` (chargement) ET la mesure CORRECTION-1 la lisent."""
    txt = _decode(Path(csv_path).read_bytes())
    _sniff_header(txt)
    reader = csv.reader(io.StringIO(txt), delimiter=";")
    next(reader, None)
    seen: set[tuple[str, str, str]] = set()
    lignes: dict[str, list[dict]] = {}
    n_lignes = 0
    for r in reader:
        if len(r) <= _COL["denomination"] or not _est_974(r):
            continue
        n_lignes += 1
        insee = "97" + (r[_COL["commune"]] or "").strip().zfill(3)
        idu = _build_idu(insee, r[_COL["prefixe"]], r[_COL["section"]], r[_COL["nplan"]])
        if not idu:
            continue
        siren = (r[_COL["siren"]] or "").strip()[:20]
        droit_code, droit_label = _split_code(r[_COL["droit"]])
        key = (idu, siren, droit_code)
        if key in seen:
            continue
        seen.add(key)
        groupe_raw = (r[_COL["groupe"]] or "").strip()
        groupe = int(groupe_raw[0]) if groupe_raw[:1].isdigit() else None
        groupe_label = groupe_raw.split(" - ", 1)[-1].strip() if " - " in groupe_raw else groupe_raw
        lignes.setdefault(idu, []).append({
            "idu": idu, "siren": siren, "droit_code": droit_code, "droit_label": droit_label,
            "groupe": groupe, "groupe_label": groupe_label[:80],
            "forme": (r[_COL["forme"]] or "").strip()[:20],
            "denomination": (r[_COL["denomination"]] or "").strip()[:200]})
    for lst in lignes.values():
        # rang de priorité par parcelle : (rang du droit, groupe, siren numérique d'abord)
        for i, x in enumerate(sorted(
                lst, key=lambda x: (rang_droit(x["droit_code"]), x["groupe"] if x["groupe"] is not None
                                    else 99, 0 if (x["siren"] or "").isdigit() else 1, x["siren"] or ""))):
            x["ordre"] = i + 1
        lst.sort(key=lambda x: x["ordre"])
    parse_droits.n_lignes = n_lignes   # type: ignore[attr-defined]  (compte informatif pour le journal)
    return lignes


#: Libellés officiels des codes droit (fichiers DGFiP 2024-2026). Les fichiers 2019-2023 ne portent que le
#: code (« P », « G »…) : le libellé est alors complété d'ici, jamais inventé.
LIBELLES_DROIT = {
    "A": "Locataire-attributaire", "B": "Bailleur à construction", "C": "Fiduciaire", "E": "Emphytéote",
    "F": "Foncier", "G": "Gérant, mandataire, gestionnaire",
    "H": "Associé dans une société en transparence fiscale", "N": "Nu-propriétaire",
    "O": "Autorisation d’occupation temporaire", "P": "Propriétaire", "R": "Preneur à construction",
    "S": "Syndic de copropriété", "U": "Usufruitier", "V": "Bailleur d’un bail à réhabilitation",
    "W": "Preneur d’un bail à réhabilitation", "Z": "Gestion d’un bien de l’État",
}


def principaux_depuis_csv(csv_path: str | Path) -> dict[str, dict]:
    """{idu: titulaire PRINCIPAL (ordre 1, propriétaire d'abord)} d'un fichier DGFiP — la règle de
    `parse_droits`, pour réarchiver un millésime ancien (2019-2024) par la même règle que 2025-2026."""
    out = {}
    for idu, lst in parse_droits(csv_path).items():
        if lst:
            t = dict(lst[0])
            t["droit_label"] = t.get("droit_label") or LIBELLES_DROIT.get((t.get("droit_code") or "").upper(), "")
            out[idu] = t
    return out


def ingest_droits(session: Session, csv_path: str | Path, millesime: str = "2026",
                  table: str = "parcelle_pm_droit", commit: bool = True, log=print) -> dict:
    """Charge 974 ENTIER → `table` (défaut `parcelle_pm_droit` ; la bascule charge d'abord une table
    d'ATTENTE), TOUS titulaires et TOUS droits conservés. Dédoublonnage par (idu, siren, droit_code)
    seulement. `ordre_titulaire` = rang de priorité du droit sur la parcelle (1 = principal).
    Idempotent : purge du millésime puis réinsertion. `commit=False` → laisse l'appelant valider.
    CORRECTION-1 — la lecture et l'ordre viennent de `parse_droits` (fonction pure partagée)."""
    ensure_table(session, table, commit=False)
    lignes = parse_droits(csv_path)
    n_lignes = getattr(parse_droits, "n_lignes", 0)
    session.execute(text(f'DELETE FROM "{table}" WHERE millesime = :m'), {"m": millesime})

    batch: list[dict] = []

    def flush():
        if batch:
            session.execute(text(
                f"""INSERT INTO "{table}"
                     (idu, siren, denomination, forme_juridique, groupe, groupe_label,
                      droit_code, droit_label, ordre_titulaire, millesime, source, url_source)
                   VALUES (:idu,:s,:d,:f,:g,:gl,:dc,:dl,:ord,:m,:src,:url)"""), batch)
            batch.clear()

    for idu, lst in lignes.items():
        for x in lst:
            batch.append({"idu": idu, "s": x["siren"], "d": x["denomination"], "f": x["forme"],
                          "g": x["groupe"], "gl": x["groupe_label"], "dc": x["droit_code"],
                          "dl": x["droit_label"], "ord": x["ordre"], "m": millesime,
                          "src": SOURCE, "url": url_2026()})
            if len(batch) >= 5000:
                flush()
    flush()
    if commit:
        session.commit()
    n_droits = sum(len(v) for v in lignes.values())
    log(f"parcelle_pm_droit {millesime} : {n_lignes} lignes 974 → {len(lignes)} parcelles, "
        f"{n_droits} (parcelle,titulaire,droit) distincts")
    return {"millesime": millesime, "lignes_csv": n_lignes, "parcelles": len(lignes),
            "droits": n_droits}


def archive_2025_courant(session: Session, log=print) -> int:
    """Condition 1 : AVANT tout écrasement, archive la situation 2025 SERVIE (table de prod
    `parcelle_personne_morale`) dans `pm_proprietaires_millesimes` (millesime 2025), pour que la
    timeline des changements de propriétaires (Communes) garde 2025. Idempotent (purge 2025 puis
    ré-insertion depuis la table servie). Ne touche PAS parcelle_personne_morale."""
    session.execute(text("DELETE FROM pm_proprietaires_millesimes WHERE millesime = 2025"))
    n = session.execute(text(
        """INSERT INTO pm_proprietaires_millesimes
             (millesime, idu, groupe, groupe_label, forme_juridique, denomination, siren, url_source)
           SELECT 2025, idu, groupe, groupe_label, forme_juridique, denomination, siren, url_source
           FROM parcelle_personne_morale""")).rowcount
    session.commit()
    log(f"archive 2025 → pm_proprietaires_millesimes : {n} parcelles")
    return n


def archive_principal_depuis_droits(session: Session, millesime: str, commit: bool = True, log=print) -> int:
    """SCAN-FIX-2 (M4 de la relecture) — archive dans `pm_proprietaires_millesimes` le TITULAIRE PRINCIPAL
    d'un millésime calculé par la MÊME RÈGLE que le millésime servi (ordre_titulaire=1 de
    `parcelle_pm_droit`), et non la vieille table servie « 1re ligne ». Sans quoi la chronologie Communes
    comparerait un principal 2025 « 1re ligne » à un principal 2026 « propriétaire-first » et afficherait
    ~1 496 changements ARTEFACTS de règle (aucune cession). Ici les deux bouts sont choisis par la même
    règle → seuls les VRAIS changements de titulaire subsistent. Idempotent (purge du millésime puis
    ré-insertion). Suppose `parcelle_pm_droit` chargée pour ce millésime."""
    m = int(millesime)
    session.execute(text("DELETE FROM pm_proprietaires_millesimes WHERE millesime = :m"), {"m": m})
    # CORRECTION-1 (réarchivage) — l'archive porte le DROIT du titulaire principal quand la table a les
    # colonnes (ajoutées par scripts/correction1_rearchivage.py) : l'historique dit alors « Emphytéote : X ».
    avec_droit = bool(session.execute(text(
        "SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema = 'public' "
        "AND table_name = 'pm_proprietaires_millesimes' AND column_name = 'droit_code')")).scalar())
    cols_droit = ", droit_code, droit_label" if avec_droit else ""
    n = session.execute(text(
        f"""INSERT INTO pm_proprietaires_millesimes
             (millesime, idu, groupe, groupe_label, forme_juridique, denomination, siren, url_source{cols_droit})
           SELECT :m, idu, groupe, groupe_label, forme_juridique, denomination, siren, url_source{cols_droit}
           FROM parcelle_pm_droit WHERE millesime = :ms AND ordre_titulaire = 1"""),
        {"m": m, "ms": millesime}).rowcount
    if commit:
        session.commit()
    log(f"archive {millesime} (règle principal) → pm_proprietaires_millesimes : {n} parcelles")
    return n


def recompute_principal(session: Session, millesime: str = "2026", commit: bool = True, log=print) -> dict:
    """FLIP (à exécuter sous fenêtre contrôlée) : recalcule `parcelle_personne_morale` = TITULAIRE
    PRINCIPAL de chaque parcelle (ordre_titulaire = 1 dans parcelle_pm_droit), au millésime donné.
    Conserve l'invariante « une ligne par idu » (garde-fou bascule_gardes vert) et ajoute
    droit_code/droit_label du principal (colonnes nullable, additives).

    INJECTION-SOLIDE — la table servie n'est JAMAIS vidée à vif : on passe par `remplacer_servie`
    (staging LIKE servie remplie, contrôles comptes/doublons, SWAP ATOMIQUE dans la transaction →
    les lecteurs ne voient jamais une table à moitié remplie ; refus = table servie intacte)."""
    from .injection_sure import remplacer_servie

    def preparer(s):
        s.execute(text("ALTER TABLE parcelle_personne_morale ADD COLUMN IF NOT EXISTS droit_code varchar(4)"))
        s.execute(text("ALTER TABLE parcelle_personne_morale ADD COLUMN IF NOT EXISTS droit_label varchar(80)"))

    def charger_staging(s, staging):
        s.execute(text(
            f'INSERT INTO "{staging}" (idu, groupe, groupe_label, forme_juridique, denomination, '
            " siren, droit_code, droit_label, millesime, source, url_source, date_import) "
            "SELECT idu, groupe, groupe_label, forme_juridique, denomination, siren, droit_code, "
            "       droit_label, millesime, source, url_source, now() "
            "FROM parcelle_pm_droit WHERE millesime = :m AND ordre_titulaire = 1"), {"m": millesime})

    remplacer_servie(session, table="parcelle_personne_morale", charger_staging=charger_staging,
                     preparer=preparer, a_geometrie=False, dedup_cols=["idu"], log=log)
    if commit:
        session.commit()
    n = int(session.execute(text("SELECT count(*) FROM parcelle_personne_morale")).scalar() or 0)
    log(f"recompute principal {millesime} : {n} parcelles (1 ligne/idu)")
    return {"millesime": millesime, "parcelles": n}
