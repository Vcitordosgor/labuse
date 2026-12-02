"""PLU-VEILLE-FIX-1 — la VEILLE PLU/GPU : voir un nouveau document, l'appliquer en entier, prévenir.

Thème du mandat (audit `docs/audit-2026-11/plu-veille-1/RAPPORT.md`) : la sonde quotidienne lisait
`totalFeatures` — un COMPTE de documents — donc AVEUGLE au remplacement 1→1 (le cas d'une révision
sur une commune déjà dotée d'un PLU). Et quand le document bougeait, les couches ne suivaient pas
ensemble (Saint-Denis : zonage 05/08 servi, prescriptions restées au 23/04, aucun signal client).

Ici on tranche par PREUVE, couche par couche :
  · le DOCUMENT PUBLIÉ au Géoportail — l'IDENTIFIANT (idurba), lu sur `/document?partition=DU_<insee>`
    (champ `name`, ex. `97411_PLU_20260805`), ou à défaut l'idurba ancré au catalogue
    `config/plu_millesimes.yaml` (confronté aux pièces en M40) ;
  · le DOCUMENT RÉELLEMENT INGÉRÉ par couche :
      - zonage        → `spatial_layers kind='plu_gpu_zone'`      (attrs->>'idurba') ;
      - prescriptions → `spatial_layers kind='plu_gpu_prescription'` ;
      - informations  → `spatial_layers kind='dpu'` (droit de préemption urbain, le cas servi) ;
      - règles        → le calibrage chiffré servi (`plu.destinations.etat_commune`).
Verdict par commune :
  · `a_jour`      — toutes les couches présentes portent le MÊME document que le Géoportail, et les
                    règles chiffrées sont calibrées sur ce document ;
  · `desync`      — au moins une couche porte un document plus ANCIEN que la référence (remplacement
                    non suivi), ou les règles sont « à relire » (nouveau document servi, calibrage pas
                    encore refait) ⇒ « PLU modifié — règles en cours de mise à jour » côté client ;
  · `rnu`         — commune au RNU (aucun PLU) ;
  · `inconnu`     — ni Géoportail ni catalogue ni ingéré lisibles.

Le remplacement 1→1 est détecté le jour même : on compare l'identifiant, pas le compte.
Module PUR côté comparaison ; les I/O (Géoportail, base, ré-ingestion) sont injectables pour les tests.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import text

GPU_BASE = "https://apicarto.ign.fr/api/gpu"

# Les couches spatiales qui DOIVENT porter le document communal, dans l'ordre d'affichage.
# (clé interne, kind spatial_layers, libellé client)
COUCHES_SPATIALES: list[tuple[str, str, str]] = [
    ("zonage", "plu_gpu_zone", "zonage"),
    ("prescriptions", "plu_gpu_prescription", "prescriptions (ER, EBC, mixité…)"),
    ("informations", "dpu", "informations (droit de préemption urbain)"),
]
LIBELLE_COUCHE = {c[0]: c[2] for c in COUCHES_SPATIALES}
LIBELLE_COUCHE["regles"] = "règles chiffrées (destinations)"

# PLU-VEILLE-FIX-1 (décision Vic — alerte PROPORTIONNELLE) : la gravité d'un décalage dépend de la
# couche qui bouge.
#   · `fort`          — zonage OU règles en retard : toute la commune « À vérifier » + bandeau
#                       « PLU modifié … — règles en cours de mise à jour » (les chiffres bougent).
#   · `prescriptions` — prescriptions seules : bandeau « Prescriptions … — intégration en cours » ;
#                       seules les parcelles QUI PORTENT une prescription DISCRIMINANTE passent
#                       « À vérifier » (les autres gardent leur bande).
#   · `informations`  — DPU seul : bandeau SEUL (aucune parcelle « À vérifier »).
NIVEAUX_FORTS = ("zonage", "regles")


def niveau_decalage(couches_en_retard: list[str]) -> str | None:
    if not couches_en_retard:
        return None
    if any(c in NIVEAUX_FORTS for c in couches_en_retard):
        return "fort"
    if "prescriptions" in couches_en_retard:
        return "prescriptions"
    if "informations" in couches_en_retard:
        return "informations"
    return "fort"


def bandeau_client(niveau: str | None, date_fr: str | None) -> str | None:
    """Le texte du bandeau client, PROPORTIONNEL au décalage (décision Vic)."""
    d = date_fr or "…"
    return {
        "fort": f"PLU modifié le {d} — règles en cours de mise à jour.",
        "prescriptions": f"Prescriptions du PLU mises à jour le {d} — intégration en cours.",
        "informations": f"Droit de préemption urbain mis à jour le {d} — intégration en cours.",
    }.get(niveau or "")


def cause_client(niveau: str | None) -> str | None:
    return {"fort": "PLU_MODIFIE_RECALIBRAGE", "prescriptions": "PLU_PRESCRIPTIONS_MAJ",
            "informations": "PLU_INFOS_MAJ"}.get(niveau or "")


def avec_a_verifier(niveau: str | None) -> bool:
    """Les parcelles passent-elles « À vérifier » pour ce niveau ? (pas pour `informations`.)"""
    return niveau in ("fort", "prescriptions")


# Prescriptions DISCRIMINANTES = celles que la cascade transforme en vrai verdict (exclusion / vigilance
# réelle), donc qui peuvent CHANGER ce que le client voit : ER, EBC, patrimoine bâti. Les périmètres
# informatifs qui nappent la commune (« zone tendue », ZAC, OAP, mixité, eaux pluviales) restent PASS —
# ils ne font PAS passer « À vérifier » (sinon toute la commune basculerait : l'inverse du proportionnel).
# Les codes typepsc sont LUS de config/cascade_rules.yaml (une seule vérité avec la cascade).
def _discriminants() -> tuple[set[str], str | None]:
    from .config import load_yaml_config
    try:
        cfg = load_yaml_config("cascade_rules") or {}
        regles = cfg.get("layers") or cfg.get("rules") or []
    except Exception:  # noqa: BLE001
        return {"05", "01", "07"}, None
    p = next((r.get("params", {}) for r in regles if r.get("name") == "prescription_plu"), {})
    codes: set[str] = set()
    for cle in ("emplacement_reserve_typepsc", "boise_classe_typepsc", "patrimoine_bati_typepsc"):
        codes.update(str(c) for c in (p.get(cle) or []))
    return (codes or {"05", "01", "07"}), p.get("er_libelle_rescue")


def parcelles_prescription(db, insee: str, commune: str) -> list[str]:
    """Les IDU des parcelles de la commune qui PORTENT une prescription DISCRIMINANTE (ER/EBC/
    patrimoine — + libellé ER « rescue »). C'est l'ensemble qui passe « À vérifier » (niveau
    prescriptions) ET la liste à recalculer pour que fiche == run."""
    codes, rescue = _discriminants()
    clause = "s.subtype = ANY(:codes)"
    params = {"commune": commune, "codes": list(codes)}
    if rescue:
        clause = f"({clause} OR s.attrs->>'libelle' ~* :rescue)"
        params["rescue"] = rescue
    rows = db.execute(text(
        f"SELECT DISTINCT p.idu FROM parcels p JOIN spatial_layers s "
        f"ON s.kind='plu_gpu_prescription' AND s.commune=:commune AND {clause} "
        f"AND ST_Intersects(p.geom_2975, s.geom_2975) WHERE p.commune=:commune"),
        params).scalars().all()
    return [r for r in rows if r]


def _date8(idurba: str | None) -> date | None:
    """`97411_PLU_20260805` → date(2026, 8, 5). None si pas de date AAAAMMJJ lisible."""
    if not idurba:
        return None
    m = re.search(r"(\d{8})", str(idurba))
    if not m:
        return None
    s = m.group(1)
    try:
        return date(int(s[:4]), int(s[4:6]), int(s[6:8]))
    except ValueError:
        return None


def _fr(d: date | None) -> str | None:
    return d.strftime("%d/%m/%Y") if d else None


# ─────────────────────────── PLU-MAJ-2 — la SIGNATURE du document publié ───────────────────────────
# LOT 1 : l'ancienne sonde lisait un COMPTE (totalFeatures) — aveugle au remplacement 1→1 et, pire,
# aveugle à une REPUBLICATION ou un changement de STATUT à identifiant CONSTANT (ex. Le Port, republié
# le 18/11/2025 « partiellement annulé » sous le même idurba 97407_PLU_20241209). On signe désormais le
# document par (IDENTIFIANT + DATE dans l'idurba + HORODATAGE GPU + STATUT). La signature change si
# l'un des quatre bouge — on ne rate plus un changement.

def _ts_date(ts: str | None) -> date | None:
    """`2025-11-18T06:36:20.630Z` → date(2025, 11, 18). None si illisible."""
    if not ts:
        return None
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", str(ts))
    if not m:
        return None
    try:
        return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None


def statut_catalogue(insee: str) -> str | None:
    """Le `statut` curaté du document (config/plu_millesimes.yaml) : a_jour | annule_partiel |
    opposabilite_en_attente | rnu. C'est la vérité d'annulation partielle ancrée sur pièces (TA/CAA)."""
    return (_catalogue().get(insee) or {}).get("statut")


def signature_gpu(gpu: dict | None, statut: str | None) -> str | None:
    """La SIGNATURE du document publié : `idurba|horodatage GPU|statut`. Change si l'identifiant, la
    date (portée par l'idurba), l'horodatage de republication OU le statut bouge — même à
    `totalFeatures` constant. None si le publié est inconnu."""
    if not gpu or not gpu.get("idurba"):
        return None
    return f"{gpu['idurba']}|{gpu.get('timestamp') or ''}|{statut or ''}"


def _republie_apres_approbation(idurba: str | None, gpu: dict | None) -> date | None:
    """La date de REPUBLICATION si le GPU a republié le document nettement APRÈS son approbation
    (horodatage GPU postérieur de > 45 jours à la date de l'idurba) — signature d'une correction, d'une
    annulation partielle jointe ou d'un versement de jugement à identifiant constant. None sinon."""
    d_idurba = _date8(idurba)
    d_ts = _ts_date((gpu or {}).get("timestamp"))
    if d_idurba and d_ts and (d_ts - d_idurba).days > 45:
        return d_ts
    return None


# ─────────────────────────── le catalogue des 24 communes ───────────────────────────

def _catalogue() -> dict[str, dict]:
    """Le catalogue `config/plu_millesimes.yaml` (insee → {commune, idurba, date_mairie, statut})."""
    from .plu import destinations
    return destinations._millesimes()


def communes() -> list[tuple[str, str]]:
    """Les (insee, nom) des communes du catalogue, triés par code."""
    return [(i, c.get("commune") or i) for i, c in sorted(_catalogue().items())]


# ─────────────────────────── lecture de l'ingéré (base) ───────────────────────────

def idurba_ingere(db, insee: str, commune: str) -> dict:
    """Pour chaque couche spatiale, le document RÉELLEMENT ingéré de la commune (idurba propre à
    l'insee, pour écarter les débordements de bbox d'un document voisin). Retourne
    {couche: {idurba, date, ingere_le, n} | None}. Plusieurs idurba propres = incohérence interne :
    on garde le plus RÉCENT (et le signale via `n_idurba`)."""
    out: dict[str, dict | None] = {}
    for cle, kind, _lib in COUCHES_SPATIALES:
        rows = db.execute(text(
            "SELECT attrs->>'idurba' AS idurba, count(*) AS n, min(created_at)::date AS ingere_le "
            "FROM spatial_layers WHERE kind = :k AND commune = :c "
            "AND left(attrs->>'idurba', 5) = :insee AND attrs->>'idurba' IS NOT NULL "
            "GROUP BY 1 ORDER BY 1 DESC"),
            {"k": kind, "c": commune, "insee": insee}).mappings().all()
        if not rows:
            out[cle] = None
            continue
        # plus récent d'abord (idurba trié desc = date desc car suffixe AAAAMMJJ)
        best = max(rows, key=lambda r: (_date8(r["idurba"]) or date.min))
        out[cle] = {"idurba": best["idurba"], "date": _date8(best["idurba"]),
                    "ingere_le": best["ingere_le"],
                    "n": sum(r["n"] for r in rows), "n_idurba": len(rows)}
    return out


def idurba_regles(insee: str) -> dict:
    """Document gravé au calibrage chiffré servi + son état (`plu.destinations.etat_commune`)."""
    from .plu import destinations
    e = destinations.etat_commune(insee)
    doc = e.get("document_gpu")
    return {"idurba": doc, "date": _date8(doc), "etat": e.get("etat"),
            "document_gpu_servi": e.get("document_gpu_servi")}


# ─────────────────────────── lecture du publié (Géoportail) ───────────────────────────

def fetch_gpu_idurba(insee: str, *, client=None) -> dict | None:
    """Interroge `/document?partition=DU_<insee>` et rend {idurba, du_type, timestamp} du document
    d'urbanisme servi (PLU préféré au POS/CC). None si injoignable, illisible ou aucun document.
    `client` httpx injectable (tests/politesse réseau)."""
    own = client is None
    if own:
        import httpx

        from . import constants
        from .config import get_settings
        client = httpx.Client(timeout=max(get_settings().http_timeout_s, 30.0),
                              headers={"User-Agent": constants.USER_AGENT}, follow_redirects=True)
    try:
        r = client.get(f"{GPU_BASE}/document", params={"partition": f"DU_{insee}"})
        r.raise_for_status()
        feats = r.json().get("features") or []
    except Exception:  # noqa: BLE001 — injoignable/illisible → publié inconnu (jamais une exception)
        return None
    finally:
        if own:
            client.close()
    if not feats:
        return None
    docs = [f.get("properties") or {} for f in feats]
    plu = [p for p in docs if (p.get("du_type") or "").upper() == "PLU"]
    p = (plu or docs)[0]
    name = p.get("name") or p.get("idurba")
    if not name:
        return None
    return {"idurba": name, "du_type": p.get("du_type"), "timestamp": p.get("gpu_timestamp")}


def fetch_gpu_ile(communes_insee: list[str] | None = None, *, fetch=None) -> dict[str, dict | None]:
    """Le document GPU de chaque commune (politesse : une requête par commune). `fetch` injectable."""
    import time
    fetch = fetch or fetch_gpu_idurba
    out: dict[str, dict | None] = {}
    insees = communes_insee or [i for i, _ in communes()]
    for k, insee in enumerate(insees):
        out[insee] = fetch(insee)
        if fetch is fetch_gpu_idurba and k + 1 < len(insees):
            time.sleep(1.5)
    return out


# ─────────────────────────── le verdict par commune ───────────────────────────

@dataclass
class EtatPlu:
    insee: str
    commune: str
    etat: str                                   # a_jour | desync | rnu | inconnu
    niveau: str | None = None                   # fort | prescriptions | informations (gravité, décision Vic)
    publie: str | None = None                   # idurba servi par le Géoportail (ou catalogue)
    publie_source: str | None = None            # 'geoportail' | 'catalogue'
    reference: str | None = None                # le document que tout devrait porter
    date_modif: date | None = None              # date du document de référence (le « PLU modifié le … »)
    couches: dict = field(default_factory=dict)  # couche → {idurba, date, en_retard, absente}
    couches_en_retard: list[str] = field(default_factory=list)
    recalibrage_pending: bool = False
    ancien: str | None = None
    nouveau: str | None = None
    gestes: list[str] = field(default_factory=list)
    # PLU-MAJ-2 LOT 1 — la signature du document publié et la vigilance de STATUT.
    signature: str | None = None                # idurba|horodatage GPU|statut — change = document bougé
    gpu_timestamp: str | None = None            # horodatage de (re)publication au Géoportail
    gpu_statut: str | None = None               # statut curaté (annule_partiel, opposabilite_en_attente…)
    vigilance_statut: bool = False              # annulation partielle / republication → portée à vérifier
    statut_motif: str | None = None             # le texte de la vigilance de statut

    def as_dict(self) -> dict:
        d = dict(self.__dict__)
        d["date_modif"] = self.date_modif.isoformat() if self.date_modif else None
        d["date_modif_fr"] = _fr(self.date_modif)
        for c in d["couches"].values():
            if isinstance(c, dict) and isinstance(c.get("date"), date):
                c["date"] = c["date"].isoformat()
        return d


def etat_commune(db, insee: str, *, gpu: dict | None = None, publie: str | None = None) -> EtatPlu:
    """Le verdict d'une commune. `gpu` = résultat de `fetch_gpu_idurba` (ou None → catalogue) ;
    `publie` force l'idurba publié (tests). RÈGLE : `a_jour` SEULEMENT si toutes les couches
    présentes portent la référence ET les règles sont calibrées dessus."""
    cat = _catalogue().get(insee) or {}
    commune = cat.get("commune") or insee
    if cat.get("statut") == "rnu":
        return EtatPlu(insee=insee, commune=commune, etat="rnu",
                       publie=None, publie_source="catalogue")

    # publié : Géoportail en priorité (le signal qui détecte le 1→1), repli catalogue.
    pub, pub_src = None, None
    if publie:
        pub, pub_src = publie, "test"
    elif gpu and gpu.get("idurba"):
        pub, pub_src = gpu["idurba"], "geoportail"
    elif cat.get("idurba"):
        pub, pub_src = cat["idurba"], "catalogue"

    ing = idurba_ingere(db, insee, commune)
    reg = idurba_regles(insee)
    return verdict_pur(insee, commune, pub, pub_src, ing, reg,
                       demande_fn=lambda ref: recalibrage_pending(db, insee, ref),
                       gpu=gpu, statut=cat.get("statut"))


def verdict_pur(insee: str, commune: str, pub: str | None, pub_src: str | None,
                ing: dict, reg: dict, *, demande_fn=lambda ref: False,
                gpu: dict | None = None, statut: str | None = None) -> EtatPlu:
    """Le VERDICT, pur (sans base) : à partir du publié, de l'ingéré par couche (`ing`), des règles
    (`reg`) et d'un prédicat `demande_fn(reference)` (drapeau « à recalibrer »). Testable seul.

    RÈGLE : `a_jour` SEULEMENT si toutes les couches présentes portent la référence ET les règles
    sont calibrées dessus (et aucun drapeau de recalibrage en cours)."""
    # référence = le document le plus récent entre le publié et tout ce qui est déjà en base.
    candidats = [c for c in ([pub, reg.get("idurba")] + [c["idurba"] for c in ing.values() if c]) if c]
    if not candidats:
        return EtatPlu(insee=insee, commune=commune, etat="inconnu",
                       publie=pub, publie_source=pub_src)
    reference = max(candidats, key=lambda c: (_date8(c) or date.min))
    ref_d = _date8(reference)

    couches: dict[str, dict] = {}
    en_retard: list[str] = []
    anciens: list[date] = []
    for cle, _kind, _lib in COUCHES_SPATIALES:
        c = ing.get(cle)
        if c is None:
            couches[cle] = {"idurba": None, "date": None, "absente": True, "en_retard": False}
            continue
        retard = bool(ref_d and c["date"] and c["date"] < ref_d)
        couches[cle] = {"idurba": c["idurba"], "date": c["date"], "ingere_le": c.get("ingere_le"),
                        "absente": False, "en_retard": retard}
        if retard:
            en_retard.append(cle)
            if c["date"]:
                anciens.append(c["date"])

    # règles chiffrées : « à relire » (document servi plus récent que le calibrage lu) OU calibrage
    # sur un document plus ancien que la référence OU drapeau « à recalibrer » posé par le geste
    # unique et pas encore validé (le client reste prévenu « règles en cours de mise à jour »).
    demande = bool(demande_fn(reference))
    reg_retard = demande or (reg.get("etat") == "a_relire") or bool(
        ref_d and reg.get("date") and reg["date"] < ref_d)
    couches["regles"] = {"idurba": reg.get("idurba"), "date": reg.get("date"),
                         "absente": reg.get("idurba") is None, "en_retard": reg_retard,
                         "etat_calibrage": reg.get("etat"), "demande_recalibrage": demande}
    if reg_retard:
        en_retard.append("regles")

    # PLU-MAJ-2 LOT 1 — la VIGILANCE DE STATUT, indépendante des couches : une annulation partielle
    # (statut `annule_partiel`) ou une republication nette après approbation (horodatage GPU > idurba
    # + 45 j) est un CHANGEMENT à surveiller MÊME à idurba et couches identiques (le cas Le Port). On
    # ne bascule PAS les parcelles « À vérifier » (le zonage servi reste le document en production) :
    # on lève une vigilance « portée à vérifier », et la commune entre au contrôle de millésime en
    # « à vérifier ».
    republie = _republie_apres_approbation(pub, gpu)
    vigilance = statut == "annule_partiel" or (bool(republie) and not en_retard)
    statut_motif = None
    if statut == "annule_partiel":
        quand = f" (republié au Géoportail le {_fr(republie)})" if republie else ""
        statut_motif = (f"PLU partiellement annulé{quand} — portée de l'annulation à vérifier ; "
                        "zonage résidentiel servi inchangé.")
    elif vigilance and republie:
        statut_motif = f"Document republié au Géoportail le {_fr(republie)} à identifiant constant — statut à vérifier."

    out = EtatPlu(insee=insee, commune=commune, etat="a_jour" if not en_retard else "desync",
                  niveau=niveau_decalage(en_retard),
                  publie=pub, publie_source=pub_src, reference=reference, date_modif=ref_d,
                  couches=couches, couches_en_retard=en_retard,
                  recalibrage_pending=bool(en_retard), nouveau=reference,
                  signature=signature_gpu(gpu, statut), gpu_statut=statut,
                  gpu_timestamp=(gpu or {}).get("timestamp"),
                  vigilance_statut=vigilance, statut_motif=statut_motif)
    out.ancien = (ing.get("prescriptions") or {}).get("idurba") if "prescriptions" in en_retard else \
        next((couches[c]["idurba"] for c in en_retard if couches[c].get("idurba")), None)
    out.gestes = _gestes(en_retard, couches, reference)
    return out


def _gestes(en_retard: list[str], couches: dict, reference: str | None) -> list[str]:
    """La liste des gestes à faire pour remettre la commune « à jour » — du concret, pas du jargon."""
    g: list[str] = []
    for c in en_retard:
        if c == "regles":
            g.append("Recalibrer les règles chiffrées (destinations) sur le nouveau document, "
                     "puis valider.")
        else:
            actuel = (couches.get(c) or {}).get("idurba") or "absent"
            g.append(f"Réingérer le {LIBELLE_COUCHE.get(c, c)} ({actuel} → {reference}).")
    if en_retard:
        g.append("Appliquer d'un seul geste : `labuse plu appliquer --insee <code>` "
                 "(zonage + prescriptions + informations + drapeau règles ensemble).")
    return g


def tableau_ile(db, *, gpu_par_insee: dict | None = None) -> list[dict]:
    """L'ÉTAT DES LIEUX des 24 communes : pour chacune, le document GPU face à l'ingéré par couche.
    `gpu_par_insee` = cache de `fetch_gpu_ile` (None → catalogue seul, hors réseau)."""
    gpu_par_insee = gpu_par_insee or {}
    out = []
    for insee, _nom in communes():
        e = etat_commune(db, insee, gpu=gpu_par_insee.get(insee))
        out.append(e.as_dict())
    return out


# ─────────────────────────── l'instantané de nuit (page Données) ───────────────────────────

_DDL = """
CREATE TABLE IF NOT EXISTS plu_veille_etat (
  insee           varchar(5) PRIMARY KEY,
  commune         text NOT NULL,
  etat            text NOT NULL,                 -- a_jour | desync | rnu | inconnu
  niveau          text,                          -- fort | prescriptions | informations (gravité, décision Vic)
  publie          text,                          -- idurba servi par le Géoportail (ou catalogue)
  publie_source   text,
  reference       text,
  date_modif      date,                          -- date du document de référence (le « PLU modifié le … »)
  couches_en_retard jsonb,
  recalibrage_pending boolean NOT NULL DEFAULT false,
  ancien          text,
  nouveau         text,
  gestes          jsonb,
  detecte_le      timestamptz NOT NULL DEFAULT now(),
  recalibre_le    timestamptz,                   -- quand les règles ont été revalidées (NULL = en cours)
  signature       text,                          -- idurba|horodatage GPU|statut (PLU-MAJ-2 LOT 1)
  gpu_timestamp   text,                          -- horodatage de (re)publication au Géoportail
  gpu_statut      text,                          -- statut curaté (annule_partiel…)
  vigilance_statut boolean NOT NULL DEFAULT false, -- annulation partielle / republication
  statut_motif    text,
  signature_changee boolean NOT NULL DEFAULT false -- la signature a bougé depuis le dernier passage
)
"""

_PLU_VEILLE_COLS = (
    ("signature", "text"), ("gpu_timestamp", "text"), ("gpu_statut", "text"),
    ("vigilance_statut", "boolean NOT NULL DEFAULT false"), ("statut_motif", "text"),
    ("signature_changee", "boolean NOT NULL DEFAULT false"),
)


def ensure_table(db) -> None:
    db.execute(text(_DDL))
    db.execute(text("ALTER TABLE plu_veille_etat ADD COLUMN IF NOT EXISTS niveau text"))
    for col, typ in _PLU_VEILLE_COLS:
        db.execute(text(f"ALTER TABLE plu_veille_etat ADD COLUMN IF NOT EXISTS {col} {typ}"))


def rejouer_nuit(db, *, gpu_par_insee: dict | None = None) -> dict:
    """Rejoue le tableau des 24 communes et écrit l'instantané `plu_veille_etat`. Préserve
    `recalibre_le` tant que le même document reste la référence (un recalibrage validé ne se
    « re-détecte » pas en boucle). Retourne les communes en `desync`."""
    import json
    ensure_table(db)
    ancien = {r["insee"]: dict(r) for r in db.execute(text(
        "SELECT insee, reference, recalibre_le, signature FROM plu_veille_etat")).mappings().all()}
    etats = tableau_ile(db, gpu_par_insee=gpu_par_insee)
    for e in etats:
        prec = ancien.get(e["insee"])
        # on garde recalibre_le SSI la référence n'a pas changé depuis le dernier passage.
        recalibre = (prec.get("recalibre_le") if prec and prec.get("reference") == e.get("reference")
                     else None)
        # PLU-MAJ-2 LOT 1 — la SIGNATURE a-t-elle bougé ? (idurba, date, horodatage OU statut) — on
        # ne rate plus un changement, republication/annulation à idurba constant comprise. Première
        # observation d'une commune (prec absent) = on enregistre sans crier au changement.
        sig_changee = bool(prec and prec.get("signature") is not None
                           and e.get("signature") != prec.get("signature"))
        db.execute(text(
            "INSERT INTO plu_veille_etat (insee, commune, etat, niveau, publie, publie_source, reference, "
            " date_modif, couches_en_retard, recalibrage_pending, ancien, nouveau, gestes, "
            " detecte_le, recalibre_le, signature, gpu_timestamp, gpu_statut, vigilance_statut, "
            " statut_motif, signature_changee) "
            "VALUES (:insee, :commune, :etat, :niveau, :publie, :psrc, :ref, :dmod, CAST(:cer AS jsonb), "
            " :recal, :anc, :nouv, CAST(:gestes AS jsonb), now(), :rl, :sig, :gts, :gst, :vig, :smot, :sc) "
            "ON CONFLICT (insee) DO UPDATE SET commune=EXCLUDED.commune, etat=EXCLUDED.etat, "
            " niveau=EXCLUDED.niveau, publie=EXCLUDED.publie, publie_source=EXCLUDED.publie_source, "
            " reference=EXCLUDED.reference, date_modif=EXCLUDED.date_modif, "
            " couches_en_retard=EXCLUDED.couches_en_retard, "
            " recalibrage_pending=EXCLUDED.recalibrage_pending, ancien=EXCLUDED.ancien, "
            " nouveau=EXCLUDED.nouveau, gestes=EXCLUDED.gestes, detecte_le=now(), "
            " recalibre_le=EXCLUDED.recalibre_le, signature=EXCLUDED.signature, "
            " gpu_timestamp=EXCLUDED.gpu_timestamp, gpu_statut=EXCLUDED.gpu_statut, "
            " vigilance_statut=EXCLUDED.vigilance_statut, statut_motif=EXCLUDED.statut_motif, "
            " signature_changee=EXCLUDED.signature_changee"),
            {"insee": e["insee"], "commune": e["commune"], "etat": e["etat"], "niveau": e["niveau"],
             "publie": e["publie"], "psrc": e["publie_source"], "ref": e["reference"], "dmod": e["date_modif"],
             "cer": json.dumps(e["couches_en_retard"]), "recal": e["recalibrage_pending"],
             "anc": e["ancien"], "nouv": e["nouveau"], "gestes": json.dumps(e["gestes"], ensure_ascii=False),
             "rl": recalibre, "sig": e.get("signature"), "gts": e.get("gpu_timestamp"),
             "gst": e.get("gpu_statut"), "vig": bool(e.get("vigilance_statut")),
             "smot": e.get("statut_motif"), "sc": sig_changee})
    desync = [e for e in etats if e["etat"] == "desync"]
    return {"total": len(etats), "desync": desync,
            "a_jour": sum(1 for e in etats if e["etat"] == "a_jour"),
            "vigilance_statut": [e for e in etats if e.get("vigilance_statut")],
            "signature_changee": [e for e in etats
                                  if bool(ancien.get(e["insee"]) and ancien[e["insee"]].get("signature")
                                          is not None and e.get("signature") != ancien[e["insee"]].get("signature"))]}


def lignes_controle_millesime(db) -> list[dict]:
    """PLU-MAJ-2 LOT 1 — FAIT ENTRER LE PLU DANS LE CONTRÔLE DE MILLÉSIME (le même qui attrape DVF /
    SITADEL). Chaque commune en décalage ressort comme une « source », au format d'`etats_sources` :
      · `en_retard`  — desync (document/couche servi plus ANCIEN que le Géoportail) : décrochage prouvé ;
      · `a_verifier` — vigilance de statut (annulation partielle / republication à idurba constant) :
                       le publié a bougé de statut, l'ingéré n'est pas « à jour » prouvé.
    Lit l'instantané `plu_veille_etat` (écrit par `rejouer_nuit`). Lève-tôt si la table n'existe pas."""
    ensure_table(db)
    rows = db.execute(text(
        "SELECT insee, commune, etat, reference, ancien, nouveau, vigilance_statut, statut_motif, "
        " gpu_statut, date_modif FROM plu_veille_etat WHERE etat='desync' OR vigilance_statut")).mappings().all()
    out: list[dict] = []
    for r in rows:
        ref_fr = _fr(_date8(r["reference"]) or r["date_modif"])
        if r["etat"] == "desync":
            out.append({
                "name": f"PLU — {r['commune']}", "etat": "en_retard",
                "millesime_publie": r["nouveau"] or r["reference"],
                "millesime_ingere": r["ancien"],
                "phrase_admin": f"PLU de {r['commune']} : le Géoportail sert {r['nouveau'] or r['reference']}"
                                f"{' (approuvé le ' + ref_fr + ')' if ref_fr else ''}, LABUSE sert encore "
                                f"{r['ancien'] or 'une version antérieure'}."})
        else:  # vigilance de statut (annulation partielle / republication)
            out.append({
                "name": f"PLU — {r['commune']}", "etat": "a_verifier",
                "millesime_publie": r["reference"],
                "millesime_ingere": r["reference"],
                "phrase_admin": r["statut_motif"] or f"PLU de {r['commune']} : statut à vérifier."})
    return out


def lire_etat(db, insee: str) -> dict | None:
    """L'état servi d'une commune (fiche/documents/exploitation). None si non encore sondé.

    FICHE-20-FIX-1 E16 — LECTURE PURE : plus de `ensure_table` (CREATE + 7 ALTER à chaque fiche). La
    table est créée au démarrage (heal schéma, app.py) et par le job de nuit (`rejouer_nuit`) ; absente
    → None (non encore sondé), jamais un DDL dans une lecture."""
    if not db.execute(text("SELECT to_regclass('plu_veille_etat')")).scalar():
        return None
    r = db.execute(text(
        "SELECT insee, commune, etat, niveau, publie, reference, date_modif, couches_en_retard, "
        " recalibrage_pending, ancien, nouveau, gestes, detecte_le, recalibre_le, "
        " vigilance_statut, statut_motif, gpu_statut, signature_changee "
        "FROM plu_veille_etat WHERE insee = :i"), {"i": insee}).mappings().first()
    if r is None:
        return None
    d = dict(r)
    d["date_modif"] = d["date_modif"].isoformat() if d["date_modif"] else None
    d["date_modif_fr"] = _fr(_date8(d["reference"]) or (
        date.fromisoformat(r["date_modif"].isoformat()) if r["date_modif"] else None))
    for k in ("detecte_le", "recalibre_le"):
        if d.get(k) is not None:
            d[k] = d[k].isoformat()
    # bandeau client PROPORTIONNEL + si les parcelles passent « À vérifier » (décision Vic).
    d["message"] = bandeau_client(d.get("niveau"), d["date_modif_fr"])
    d["avec_a_verifier"] = avec_a_verifier(d.get("niveau"))
    # PLU-MAJ-2 — vigilance de statut (annulation partielle / republication). Elle s'affiche MÊME
    # quand la commune est « à jour » sur ses couches : le document a bougé de statut, pas de contenu.
    if d.get("vigilance_statut") and not d.get("message"):
        d["message"] = d.get("statut_motif")
    return d


# ─────────────────────────── le drapeau « règles à recalibrer » ───────────────────────────
# Posé PAR LE GESTE UNIQUE (avec les couches), levé à la VALIDATION des règles recalibrées. Tant
# qu'il est posé, le client reste prévenu « règles en cours de mise à jour » et les parcelles sont
# « À vérifier » — même si zonage/prescriptions/informations portent déjà le nouveau document.

_DDL_RECAL = """
CREATE TABLE IF NOT EXISTS plu_recalibrage (
  insee       varchar(5) PRIMARY KEY,
  reference   text NOT NULL,              -- document pour lequel les règles sont à recalibrer
  demande_le  timestamptz NOT NULL DEFAULT now(),
  valide_le   timestamptz                 -- NULL = en cours ; horodaté = règles revalidées
)
"""


def _ensure_recal(db) -> None:
    db.execute(text(_DDL_RECAL))


def demander_recalibrage(db, insee: str, reference: str) -> None:
    """Pose le drapeau « règles à recalibrer » pour `reference` (remplace une demande antérieure)."""
    _ensure_recal(db)
    db.execute(text(
        "INSERT INTO plu_recalibrage (insee, reference, demande_le, valide_le) "
        "VALUES (:i, :r, now(), NULL) "
        "ON CONFLICT (insee) DO UPDATE SET reference = EXCLUDED.reference, "
        " demande_le = now(), valide_le = NULL"),
        {"i": insee, "r": reference})


def valider_recalibrage(db, insee: str) -> bool:
    """Lève le drapeau : les règles ont été recalibrées et validées. True si un drapeau était posé."""
    _ensure_recal(db)
    return bool(db.execute(text(
        "UPDATE plu_recalibrage SET valide_le = now() WHERE insee = :i AND valide_le IS NULL"),
        {"i": insee}).rowcount)


def recalibrage_pending(db, insee: str, reference: str | None) -> bool:
    """Un recalibrage est-il DÛ pour le document de référence (drapeau posé, pas encore validé) ?"""
    _ensure_recal(db)
    if not reference:
        return False
    return bool(db.execute(text(
        "SELECT 1 FROM plu_recalibrage WHERE insee = :i AND reference = :r AND valide_le IS NULL"),
        {"i": insee, "r": reference}).scalar())


# ─────────────────────────── l'archive datée de l'ancienne version (PLU-MAJ-2 LOT 2) ───────────────────────────
# Mandat : « l'ancienne version reste archivée et datée ». Avant que le geste unique ne purge/remplace
# les couches d'une commune, on COPIE l'ancien état (zonage + prescriptions + DPU) dans une archive
# horodatée, avec l'idurba porté par chaque ligne. Rien n'est perdu : on peut toujours montrer ce que
# LABUSE servait avant la mise à jour.

_DDL_LAYER_ARCHIVE = """
CREATE TABLE IF NOT EXISTS plu_layer_archive (
  id         bigserial PRIMARY KEY,
  insee      varchar(5),
  commune    text,
  kind       text NOT NULL,
  subtype    text,
  name       text,
  idurba     text,
  geom       geometry(Geometry, 4326),
  attrs      jsonb,
  archive_le timestamptz NOT NULL DEFAULT now(),
  motif      text
)
"""


def archiver_couches_plu(db, insee: str, commune: str, *, motif: str | None = None) -> dict:
    """Copie l'état COURANT des couches PLU de la commune (zonage, prescriptions, DPU) dans
    `plu_layer_archive`, horodaté, avec l'idurba de chaque ligne. Appelé juste AVANT une ré-ingestion
    (purge/remplacement) pour que l'ancienne version reste archivée et datée. Idempotent par horodatage
    (chaque archivage est un instantané)."""
    db.execute(text(_DDL_LAYER_ARCHIVE))
    bilan: dict[str, int] = {}
    for _cle, kind, _lib in COUCHES_SPATIALES:
        n = db.execute(text(
            "INSERT INTO plu_layer_archive (insee, commune, kind, subtype, name, idurba, geom, attrs, motif) "
            "SELECT :insee, :commune, kind, subtype, name, attrs->>'idurba', geom, attrs, :motif "
            "FROM spatial_layers WHERE kind = :k AND commune = :c"),
            {"insee": insee, "commune": commune, "k": kind, "c": commune, "motif": motif}).rowcount or 0
        bilan[kind] = n
    return bilan


# ─────────────────────────── le geste unique : appliquer un PLU EN ENTIER ───────────────────────────

def appliquer_plu(db, insee: str, *, commune: str | None = None, bbox=None, run_id=None,
                  archive: bool = True, log=print) -> dict:
    """LE GESTE UNIQUE. Applique un document d'urbanisme EN ENTIER, d'un seul tenant, dans UNE
    transaction : zonage + prescriptions + informations (DPU) ré-ingérés ensemble. Il n'existe AUCUN
    chemin qui mette à jour une couche sans les autres : le statut « à jour » d'une commune exige que
    toutes portent le même document. Rend un bilan par couche.

    Le drapeau « règles à recalibrer » n'est posé QUE si le ZONAGE ou les RÈGLES ont bougé (décision
    Vic, alerte proportionnelle) : les règles chiffrées ne dépendent QUE du zonage/règlement, pas des
    prescriptions. Un décalage de prescriptions seules (ER/EBC) ne déclenche donc pas le recalibrage —
    la commune repasse « à jour » dès les couches alignées (+ recalcul des parcelles portant une
    prescription, pour que fiche == run).

    N.B. serving : après ce geste, la prod rebâtit `parcel_zone_plu` puis `build-mvt`/`promote`
    (couche servie) — documenté dans la procédure prod, hors de cette transaction de données."""
    from .ingestion import gpu_infos, layers_ingest, run_all, seed_sources
    cat = _catalogue().get(insee) or {}
    commune = commune or cat.get("commune")
    if not commune:
        raise ValueError(f"commune inconnue pour l'insee {insee}")
    if cat.get("statut") == "rnu":
        raise ValueError(f"{commune} est au RNU — aucun PLU à appliquer")
    # gravité AVANT ré-ingestion : le drapeau règles ne se pose que pour un décalage « fort »
    # (zonage/règles) — un décalage de prescriptions seules ne requiert PAS de recalibrage.
    niveau_avant = etat_commune(db, insee).niveau
    seed_sources.seed(db)
    sids = layers_ingest._source_ids(db)
    bbox = bbox or run_all._commune_bbox(db, commune)
    if bbox is None:
        raise ValueError(f"aucune parcelle en base pour {commune} — ingère la commune d'abord")

    bilan: dict[str, object] = {}
    # 0) ARCHIVE DATÉE de l'ancienne version (mandat PLU-MAJ-2) — avant toute purge, on garde
    #    l'état servi, horodaté et idurba par ligne, dans `plu_layer_archive`.
    if archive:
        ancien_ref = etat_commune(db, insee).reference
        bilan["archive"] = archiver_couches_plu(
            db, insee, commune, motif=f"avant application — ancien {ancien_ref or '?'}")
    # 1) zonage — purge la commune puis ré-ingère
    db.execute(text("DELETE FROM spatial_layers WHERE kind='plu_gpu_zone' AND commune=:c"),
               {"c": commune})
    bilan["zonage"] = layers_ingest.ingest_gpu_zones(db, insee, bbox, commune, run_id, sids)
    # 2) prescriptions (ER, EBC, mixité…) — purge la commune puis ré-ingère
    db.execute(text("DELETE FROM spatial_layers WHERE kind='plu_gpu_prescription' AND commune=:c"),
               {"c": commune})
    bilan["prescriptions"] = layers_ingest.ingest_gpu_prescriptions(
        db, bbox, commune, run_id, sids, insee=insee)
    # 3) informations (DPU de la commune) — refresh ciblé
    sid_dpu = sids.get(gpu_infos.SOURCE_DPU)
    sid_peb = sids.get(gpu_infos.SOURCE_PEB)
    info = gpu_infos.ingest_gpu_infos(db, run_id=run_id, source_id_dpu=sid_dpu,
                                      source_id_peb=sid_peb, log=log, only_insee=insee)
    bilan["informations"] = info.get("dpu", 0)
    db.flush()

    # 4) le drapeau « règles à recalibrer » — SEULEMENT si le zonage/les règles ont bougé (fort).
    ing = idurba_ingere(db, insee, commune)
    candidats = [c["idurba"] for c in ing.values() if c]
    reference = max(candidats, key=lambda c: (_date8(c) or date.min)) if candidats else cat.get("idurba")
    recalibrage = (niveau_avant == "fort")
    if reference and recalibrage:
        demander_recalibrage(db, insee, reference)
    bilan["reference"] = reference
    bilan["commune"] = commune
    bilan["insee"] = insee
    bilan["recalibrage_requis"] = recalibrage
    suffixe = "règles à recalibrer." if recalibrage else "règles inchangées (prescriptions seules)."
    log(f"geste unique {commune} ({insee}) : {bilan['zonage']} zones, {bilan['prescriptions']} "
        f"prescriptions, {bilan['informations']} informations → {reference} ; {suffixe}")
    return bilan


def rafraichir_signal_client(db, *, run_label: str | None = None) -> dict:
    """Aligne le signal CLIENT (overlay « À vérifier » dans l'Analyse) sur l'instantané de veille,
    de façon PROPORTIONNELLE (décision Vic) :
      · `fort`          → toute la commune (parcelles chiffrées) « À vérifier » ;
      · `prescriptions` → SEULES les parcelles portant une prescription DISCRIMINANTE (ER/EBC/
                          patrimoine) ; les autres gardent leur bande ;
      · `informations`  → AUCUNE parcelle (bandeau seul).
    Les communes « à jour » sont restaurées. Le bandeau fiche/documents, lui, est servi par
    `lire_etat` (toutes les `desync`, y compris `informations`). Retourne le bilan d'overlay."""
    from .scoring import scenarios_v2_persist as persist
    ensure_table(db)
    rows = db.execute(text(
        "SELECT insee, commune, niveau, reference, date_modif FROM plu_veille_etat WHERE etat='desync'"
    )).mappings().all()
    plan: dict[str, dict] = {}
    for r in rows:
        niveau = r["niveau"]
        if not avec_a_verifier(niveau):               # informations → bandeau seul, pas d'overlay
            continue
        d = _date8(r["reference"]) or r["date_modif"]
        date_fr = _fr(d) if d else None
        idus = (parcelles_prescription(db, r["insee"], r["commune"])
                if niveau == "prescriptions" else None)
        plan[r["commune"]] = {"message": bandeau_client(niveau, date_fr),
                              "cause": cause_client(niveau), "idus": idus}
    return persist.synchroniser_recalibrage(db, plan, run_label=run_label)
