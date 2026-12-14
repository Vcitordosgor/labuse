"""CIRCUIT-6 — les sept garanties. Une phrase en français, un verrou qui casse la CI,
un endroit sur la page Circuit (le bloc « garanties » du Résumé, lot 8).

Doctrine : ces verrous lisent le CODE du registre (donnees/robinets/tables, la vérité) et les
tables d'exploitation (data_sources, source_veille…) — jamais le miroir registre_* (qui peut
être en retard d'une branche sur la base partagée). Même dataclass ResultatVerrou que
circuit_verrous (CIRCUIT-5) : verdict ok | casse | a_decider, preuve en une ligne.
"""
from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.orm import Session

from .circuit_verrous import ResultatVerrou

# ── G1 — toutes les sources, une seule fois ────────────────────────────────────────────

#: statuts admis pour une ligne data_sources (liste FERMÉE — un statut inventé casse G1).
STATUTS_ADMIS = frozenset({"connecte", "manuel", "a_faire", "retiree", "alias", "hub",
                           "partenariat_requis",     # REPARATIONS-1 lot 3
                           "interne",                # SOURCES-CORRECTION-2 lot 1 (référentiel interne)
                           "live"})                  # RETOUCHES-1 lot D.16 (producteur externe sans réservoir)

#: paires de sources qui portent le MÊME concept sans partager table/endpoint (détection
#: par recouvrement impossible) — déclarées ici, l'arbitrage reste exigé comme pour les autres.
CONCEPTS_PARTAGES: dict[str, tuple[str, ...]] = {
    "DVF (mutations foncières)": ("DVF / valeurs foncières", "DVF Réunion (Région, data.regionreunion.com)"),
    "SIRENE (entreprises)": ("SIRENE", "Recherche d'entreprises (DINUM)", "SIRENE établissements géolocalisés"),
}

#: jetons qui valent ARBITRAGE ÉCRIT dans une note (technical_notes de la base, ou note du
#: réservoir dans registre/tables.py) : le doublon est connu, tranché, la raison est lisible.
_JETONS_ARBITRAGE = ("DOUBLON", "ARBITRAGE", "LOGIQUE", "canonique", "échantillon", "témoin",
                     "subtype", "canal")

#: passerelles MUTUALISÉES : un même endpoint y sert N jeux distincts par paramètre
#: (typename WFS, requête Overpass, couche Carmen, catégorie GPU). Partager cette URL n'est
#: PAS un doublon — la détection par endpoint les ignore (les règles table/kind/concept restent).
PASSERELLES_MUTUALISEES = (
    # data.geopf.fr/wmts = passerelle de TUILES IGN (N couches par paramètre LAYER : SCAN 50, EduGéo,
    # contraintes EnR…) — mutualisée au même titre que /wfs et /wms (TESTS-FIX-1) ; partager cet
    # endpoint n'est pas un doublon.
    "data.geopf.fr/wfs", "data.geopf.fr/wms", "data.geopf.fr/wmts", "overpass-api.de",
    "ws.carmen.developpement-durable.gouv.fr", "apicarto.ign.fr/api/gpu",
    "georisques.gouv.fr/api",
    # SOURCES-2 lot 1 — le Lizmap DEAL remplace Carmen : même hub, N couches par
    # repository/project/typename (DPF, zones humides, ENS, 50 pas, aléas, état PPR).
    "deal974.lizmap.com/cartes/index.php/lizmap/service",
)


def _a_arbitrage(txt_: str | None) -> bool:
    t = txt_ or ""
    return any(j in t for j in _JETONS_ARBITRAGE)


def catalogue_compteurs(db: Session) -> dict:
    """G1 — les nombres CALCULÉS : total, vitrine, par statut. Jamais gravés."""
    from .sources_catalog import WHERE_AFFICHEES, masquees_param
    par_statut = {s: n for s, n in db.execute(text(
        "SELECT status, count(*) FROM data_sources GROUP BY status"))}
    total = sum(par_statut.values())
    vitrine = db.execute(text(
        f"SELECT count(*) FROM data_sources WHERE {WHERE_AFFICHEES}"),
        {"masquees": masquees_param()}).scalar() or 0
    return {"total": total, "vitrine": vitrine, "par_statut": par_statut,
            "hors_vitrine": total - vitrine}


def detecter_doublons(db: Session) -> list[dict]:
    """G1 — deux sources qui alimentent le même concept, partagent une table (hors
    spatial_layers), une couche (kind) ou un endpoint : signalées, avec leur arbitrage s'il
    est écrit (alias_de, note DOUBLON/ARBITRAGE en base, note LOGIQUE/… dans tables.py)."""
    rows = db.execute(text(
        "SELECT id, name, status, endpoint_url, technical_notes, alias_de"
        " FROM data_sources ORDER BY id")).mappings().all()
    return analyse_doublons([dict(r) for r in rows])


def analyse_doublons(rows: list[dict]) -> list[dict]:
    """Le cœur PUR de la détection (testable sur des lignes construites)."""
    from .circuit_etats import NOM_VERS_SLUG
    from .registre.tables import RESERVOIR_TABLES
    par_nom = {r["name"]: r for r in rows}

    def note_reservoir(name: str) -> str:
        slug = NOM_VERS_SLUG.get(name)
        rt = RESERVOIR_TABLES.get(slug) if slug else None
        return (rt.note or "") if rt else ""

    def arbitrage(a: dict, b: dict) -> str | None:
        for r in (a, b):
            if r["alias_de"]:
                return f"alias (alias_de={r['alias_de']})"
            if _a_arbitrage(r["technical_notes"]):
                return "note en base"
            if _a_arbitrage(note_reservoir(r["name"])):
                return "note du réservoir (tables.py)"
        return None

    paires: dict[tuple[int, int], dict] = {}

    def signale(a: dict, b: dict, raison: str):
        cle = tuple(sorted((a["id"], b["id"])))
        if cle in paires:
            paires[cle]["raisons"].append(raison)
            return
        paires[cle] = {"ids": list(cle), "noms": [par_nom_id[cle[0]], par_nom_id[cle[1]]],
                       "raisons": [raison], "arbitrage": arbitrage(a, b)}

    par_nom_id = {r["id"]: r["name"] for r in rows}
    # (a) même endpoint — hors passerelles mutualisées (un endpoint, N jeux par paramètre)
    par_endpoint: dict[str, list[dict]] = {}
    for r in rows:
        ep = (r["endpoint_url"] or "").strip().rstrip("/")
        if ep and not any(p in ep for p in PASSERELLES_MUTUALISEES):
            par_endpoint.setdefault(ep, []).append(r)
    for ep, grp in par_endpoint.items():
        for i in range(len(grp)):
            for j in range(i + 1, len(grp)):
                signale(grp[i], grp[j], f"même endpoint ({ep.split('//')[-1][:60]})")
    # (b) même table hors spatial_layers · (c) même couche (kind)
    par_table: dict[str, list[dict]] = {}
    par_kind: dict[str, list[dict]] = {}
    for r in rows:
        slug = NOM_VERS_SLUG.get(r["name"])
        rt = RESERVOIR_TABLES.get(slug) if slug else None
        if not rt:
            continue
        for t in rt.tables:
            if t != "spatial_layers":
                par_table.setdefault(t, []).append(r)
        for k in rt.couches:
            par_kind.setdefault(k, []).append(r)
    for t, grp in par_table.items():
        for i in range(len(grp)):
            for j in range(i + 1, len(grp)):
                signale(grp[i], grp[j], f"même table ({t})")
    for k, grp in par_kind.items():
        for i in range(len(grp)):
            for j in range(i + 1, len(grp)):
                signale(grp[i], grp[j], f"même couche (kind {k})")
    # (d) même concept déclaré
    for concept, noms in CONCEPTS_PARTAGES.items():
        present = [par_nom[n] for n in noms if n in par_nom]
        for i in range(len(present)):
            for j in range(i + 1, len(present)):
                signale(present[i], present[j], f"même concept ({concept})")
    return sorted(paires.values(), key=lambda p: p["ids"])


def verrou_g1(db: Session) -> ResultatVerrou:
    pbs: list[str] = []
    cpt = catalogue_compteurs(db)
    # REPARATIONS-1 lot 4 — le compte n'est plus gravé dans la phrase (116 → 117 avec RNB) :
    # la phrase porte le total MESURÉ, la garantie reste la même.
    phrase = (f"La page Circuit montre les {cpt['total']} sources de la base, chacune avec son "
              "état (liste fermée), et signale tout doublon — aucun doublon sans arbitrage écrit.")
    inconnus = sorted(set(cpt["par_statut"]) - STATUTS_ADMIS)
    for s in inconnus:
        pbs.append(f"statut hors liste fermée : {s} ({cpt['par_statut'][s]} ligne(s))")
    doublons = detecter_doublons(db)
    sans_arb = [d for d in doublons if not d["arbitrage"]]
    for d in sans_arb:
        pbs.append("doublon sans arbitrage : " + " ↔ ".join(d["noms"])
                   + " — " + "; ".join(d["raisons"][:2]))
    preuve = (f"{cpt['total']} en base = {cpt['vitrine']} en vitrine + {cpt['hors_vitrine']} "
              f"hors vitrine ; {len(doublons)} recouvrement(s) signalé(s), "
              f"{len(sans_arb)} sans arbitrage")
    return ResultatVerrou("G1", phrase, "casse" if pbs else "ok", preuve, pbs[:10])


# ── G2 — visible ou pas, je le sais ────────────────────────────────────────────────────

def mesures_remplissage(db: Session, *, rapide: bool = True) -> dict[str, dict]:
    """Le remplissage des sources en vitrine sur les 12 témoins du jour (moteur lot 2).
    rapide=True : types parcelle/commune seulement (les couches carte ne peuvent pas être
    « invisibles » et leur mesure par kind×commune coûte ~1-2 s pièce — la nuit s'en charge)."""
    from .registre import remplissage as R
    temoins = R.temoins_du_jour(db)
    mesures = R.mesurer_vitrine(db, temoins, rapide=rapide)
    return mesures


def invisibles_mesures(db: Session) -> list[dict]:
    """Les sources BRANCHÉES MAIS VIDES (signature DPE : type parcelle, 0/12 témoins,
    table quasi vide) — le verdict INVISIBLE que la page doit afficher."""
    return sorted(
        ({"slug": slug, **m} for slug, m in mesures_remplissage(db).items() if m["quasi_vide"]),
        key=lambda m: m["slug"])


_CACHE_VIDES: dict = {"t": 0.0, "v": None}


def noms_vides_caches(db: Session, ttl: int = 300) -> set[str]:
    """Les NOMS de sources vides, avec un cache court (la page /sources et le catalogue les
    consultent à chaque rendu — la mesure vaut ~2 s, le cache 5 min l'amortit)."""
    import time
    now = time.monotonic()
    if _CACHE_VIDES["v"] is None or now - _CACHE_VIDES["t"] > ttl:
        _CACHE_VIDES["v"] = {m["nom"] for m in invisibles_mesures(db)}
        _CACHE_VIDES["t"] = now
    return _CACHE_VIDES["v"]


def _schemas_a_voir_nus() -> list[str]:
    """SOURCES-4 lot 4 (G2 étendu) — les champs de SCHEMAS.csv encore au verdict « à voir » NU :
    une source servie ne doit porter aucun champ « à voir » non tranché de plus de 30 jours (ici
    opérationnalisé strictement : plus AUCUN « à voir » nu — tout champ porte un verdict définitif
    MAXIMUM / PARTIEL — producteur / à ingérer — session dédiée). Best-effort : CSV absent → []."""
    import csv as _csv
    from pathlib import Path as _P
    # POSTDEPLOY-1027 (P2) — lu À L'EXÉCUTION (verrou G2 du Circuit) : vit sous `config/` (déployé),
    # pas sous `docs/` (exclu de deploy_app.sh), sinon le verrou ne voit aucun champ « à voir » en prod.
    p = _P(__file__).resolve().parents[2] / "config" / "circuit" / "schemas.csv"
    if not p.exists():
        return []
    nus = []
    for r in _csv.DictReader(p.open(encoding="utf-8")):
        if (r.get("verdict") or "").strip() == "à voir":
            nus.append(f"{r['source']} / {r['champ_ingere']}")
    return nus


def verrou_g2(db: Session) -> ResultatVerrou:
    phrase = ("Pour chaque source, la page dit sur quelle surface elle arrive et si sa fiche "
              "est réellement remplie — aucune source connectée de type parcelle vide sur "
              "l'ensemble des témoins sans un état INVISIBLE affiché ; et (SOURCES-4 lot 4) aucun "
              "champ de source servie ne reste au verdict « à voir » (tout champ tranché).")
    from .circuit_etats import etat_reservoir
    vides = invisibles_mesures(db)
    pbs: list[str] = []
    # SOURCES-4 lot 4 — extension G2 : aucun « à voir » nu dans SCHEMAS.csv.
    a_voir = _schemas_a_voir_nus()
    for av in a_voir:
        pbs.append(f"champ « à voir » non tranché (> 30 j) : {av}")
    for m in vides:
        # l'état que la PAGE affichera pour ce réservoir (le drapeau `invisible` est posé par
        # l'assembleur du dashboard depuis la MÊME mesure) — s'il ne sort pas rouge-INVISIBLE,
        # le circuit dit « à jour » sur une source vide : le mensonge DPE.
        couleur, libelle = etat_reservoir({"invisible": True, "mode": "cron_mensuel",
                                           "veille": {"statut": "ok"}, "filtre": {}})
        if not (couleur == "rouge" and "INVISIBLE" in libelle):
            pbs.append(f"{m['nom']} : vide mesurée ({m['remplis']}/{m['n_temoins']} témoins, "
                       f"table quasi vide) mais l'état affiché est « {libelle} » ({couleur})")
    preuve = (f"{len(vides)} source(s) vide(s) mesurée(s) sur les 12 témoins"
              + (f" ({', '.join(v['slug'] for v in vides)})" if vides else "")
              + f" ; {len([p for p in pbs if 'INVISIBLE' not in p and 'à voir' not in p])} sans état INVISIBLE"
              + f" ; {len(a_voir)} champ(s) « à voir » nu (SCHEMAS.csv — G2 étendu)")
    return ResultatVerrou("G2", phrase, "casse" if pbs else "ok", preuve, pbs[:10])


# ── G3 — je sais ce qui nourrit le score ───────────────────────────────────────────────

#: variable du modèle P servi → réservoir(s) qui la nourrissent. Liste FERMÉE : une feature
#: absente de cette carte casse G3 (on ne devine jamais). Curée depuis features.py (champ
#: source, texte libre) — la vérité lisible par variable.
FEATURE_RESERVOIRS: dict[str, tuple[str, ...]] = {
    "rot_nu": ("dvf",), "rot_bati": ("dvf",),
    "med_pm2_terrain_36m": ("dvf",), "med_pm2_bati_36m": ("dvf",),
    "tendance_pm2_bati": ("dvf",), "window_coverage": ("dvf",), "tenure_bin": ("dvf",),
    "permis_24m_norm": ("sitadel",), "permis_bin": ("sitadel",),
    "dens_bati_secteur": ("bd_topo",), "pct_bati_secteur": ("bd_topo",),
    "nu_constructible": ("bd_topo", "gpu_plu_api_carto"),
    "filo_snv_pp": ("filosofi_carreaux",), "filo_pct_pauv": ("filosofi_carreaux",),
    "filo_pct_prop": ("filosofi_carreaux",), "filo_dens_pop": ("filosofi_carreaux",),
    "qpv": ("qpv_2024",),
    "pente_moy_deg": ("rge_alti",),
    "acces_equipements": ("osm_overpass",),
    "zone_plu": ("gpu_plu_api_carto",),
    "surface_m2": ("cadastre_api_carto",),
    "dormance_droits": ("cosia", "gpu_plu_api_carto"),
    "sous_densite": ("cosia", "gpu_plu_api_carto"),
    "sdp_residuelle_m2": ("cosia", "gpu_plu_api_carto"),
    "canopee_pct": ("bd_ortho_irc",), "ndvi_moyen": ("bd_ortho_irc",),
    "friche": ("cartofriches",),
    "piscine": ("bd_ortho",), "pv_candidat": ("bd_ortho",),
}

#: kinds LOGIQUES de la cascade (config/cascade_rules.yaml) → kind physique / réservoir.
CASCADE_KIND_ALIASES = {
    "eau": "water", "risques": "georisque_alea", "zonage_plu_gpu": "plu_gpu_zone",
    "prescription_plu": "plu_gpu_prescription", "bati": "batiment", "acces": "voirie",
}
#: couches cascade SANS réservoir (calcul pur : surface de la parcelle, faux positifs curés).
CASCADE_SANS_RESERVOIR = frozenset({"surface", "osm_faux_positif"})


def sources_du_score() -> dict[str, dict]:
    """La liste fermée : slug réservoir → {variables score, couches cascade}. Calculée depuis
    features.py (via FEATURE_RESERVOIRS) et cascade_rules.yaml (kinds → réservoirs par la
    carte tables.py). C'est ce que la fiche d'une source affiche (« nourrit le score via… »)."""
    from .config import load_yaml_config
    from .registre.tables import RESERVOIR_TABLES
    out: dict[str, dict] = {}
    for feat, slugs in FEATURE_RESERVOIRS.items():
        for slug in slugs:
            out.setdefault(slug, {"variables": [], "cascade": []})["variables"].append(feat)
    kind_vers_slugs: dict[str, list[str]] = {}
    for slug, rt in RESERVOIR_TABLES.items():
        for k in rt.couches:
            kind_vers_slugs.setdefault(k, []).append(slug)
    regles = load_yaml_config("cascade_rules")
    for layer in regles.get("layers", []):
        kind = layer.get("kind") or layer.get("name") or ""
        if kind in CASCADE_SANS_RESERVOIR:
            continue
        k = CASCADE_KIND_ALIASES.get(kind, kind)
        for slug in kind_vers_slugs.get(k, []):
            entry = out.setdefault(slug, {"variables": [], "cascade": []})
            if kind not in entry["cascade"]:
                entry["cascade"].append(kind)
    return out


def repere_score(db: Session) -> dict:
    """Le repère de la page : N sources peuvent déclencher un run · dernière maj de l'une
    d'elles le … · run servi calculé le … (ce qui dit à Vic s'il doit recalculer)."""
    from .circuit_etats import NOM_VERS_SLUG
    slugs = set(sources_du_score())
    noms = [n for n, s in NOM_VERS_SLUG.items() if s in slugs]
    row = db.execute(text(
        "SELECT max(last_sync_at) FROM data_sources WHERE name = ANY(:n)"), {"n": noms}).scalar()
    from . import runs
    servi = None
    try:
        servi = runs.current()
    except Exception:  # noqa: BLE001
        pass
    return {"n_sources": len(slugs), "derniere_maj": row.isoformat() if row else None,
            "run_servi": servi}


def verrou_g3(db: Session, features=None) -> ResultatVerrou:
    phrase = ("Chaque source dit si elle nourrit le score ou la cascade, par quelle variable — "
              "et aucune variable du modèle servi n'est nourrie par une source hors registre, "
              "retirée, ou vide.")
    from .circuit_etats import NOM_VERS_SLUG
    if features is None:
        from .scoring.p_model.features import FEATURES
        features = [f.name for f in FEATURES]
    slugs_registre = set(NOM_VERS_SLUG.values())
    pbs: list[str] = []
    for feat in features:
        if feat not in FEATURE_RESERVOIRS:
            pbs.append(f"variable {feat} : aucune source déclarée (FEATURE_RESERVOIRS)")
    statuts = {s: st for s, st in db.execute(text(
        "SELECT name, status FROM data_sources"))}
    slug_vers_nom = {v: k for k, v in NOM_VERS_SLUG.items()}
    vides = {m["slug"] for m in invisibles_mesures(db)}
    for slug in sorted(sources_du_score()):
        if slug not in slugs_registre:
            pbs.append(f"réservoir {slug} : hors registre (pont NOM_VERS_SLUG)")
            continue
        st = statuts.get(slug_vers_nom.get(slug, ""))
        if st == "retiree":
            pbs.append(f"réservoir {slug} : source RETIRÉE nourrit encore le score")
        if slug in vides:
            pbs.append(f"réservoir {slug} : source VIDE (mesure témoins) nourrit le score")
    rep = repere_score(db)
    preuve = (f"{rep['n_sources']} sources nourrissent score/cascade · dernière maj "
              f"{(rep['derniere_maj'] or 'inconnue')[:10]} · run servi {rep['run_servi']}"
              f" ; {len(pbs)} problème(s)")
    return ResultatVerrou("G3", phrase, "casse" if pbs else "ok", preuve, pbs[:10])


# ── G4 — dernière version ou pas ───────────────────────────────────────────────────────

def verrou_g4(db: Session) -> ResultatVerrou:
    phrase = ("Chaque source connectée porte soit un état de version calculé (sonde), soit une "
              "raison de non-vérifiabilité écrite — jamais rien ; et « à jour » n'est jamais "
              "vrai sur une source vide (version ET remplissage).")
    from .etats_sources import lister_etats
    from .sentinelle import RAISONS_NON_SURVEILLEES
    from .sources_catalog import WHERE_AFFICHEES, masquees_param
    pbs: list[str] = []
    rows = db.execute(text(
        "SELECT d.name, v.methode FROM data_sources d"
        " LEFT JOIN source_veille v ON v.source_id = d.id"
        f" WHERE {WHERE_AFFICHEES}"), {"masquees": masquees_param()}).all()
    nus = sorted(n for n, m in rows if not m and n not in RAISONS_NON_SURVEILLEES)
    for n in nus:
        pbs.append(f"{n} : ni sonde ni raison de non-vérifiabilité")
    vides = noms_vides_caches(db)
    etats = {e["name"]: e for e in lister_etats(db)}
    for n in sorted(vides):
        e = etats.get(n)
        if e and e.get("etat_client") == "a_jour":
            pbs.append(f"{n} : VIDE mesurée mais l'état client dit « à jour »")
    n_sondees = sum(1 for _, m in rows if m)
    preuve = (f"{len(rows)} en vitrine : {n_sondees} sondées + "
              f"{len(rows) - n_sondees - len(nus)} avec raison écrite + {len(nus)} NUES ; "
              f"{len(vides)} vide(s) → état « pas à jour »")
    return ResultatVerrou("G4", phrase, "casse" if pbs else "ok", preuve, pbs[:10])


# ── G5 — date du dernier contrôle ──────────────────────────────────────────────────────

def verrou_g5(db: Session) -> ResultatVerrou:
    phrase = ("Pour chaque source, la date du dernier contrôle est affichée — et une source "
              "jamais contrôlée le dit, en rouge, jamais en silence.")
    from .circuit_etats import etat_reservoir
    from .sources_catalog import WHERE_AFFICHEES, masquees_param
    rows = db.execute(text(
        "SELECT d.name, d.last_sync_at, d.mode_remplissage,"
        "       v.methode, v.dernier_passage_at, v.dernier_statut"
        " FROM data_sources d LEFT JOIN source_veille v ON v.source_id = d.id"
        f" WHERE {WHERE_AFFICHEES}"), {"masquees": masquees_param()}).mappings().all()
    pbs: list[str] = []
    jamais = 0
    for r in rows:
        derniers = [d for d in (r["dernier_passage_at"], r["last_sync_at"]) if d is not None]
        dernier_controle = max(derniers) if derniers else None
        mode = r["mode_remplissage"] or "one_shot"
        veille = ({"statut": r["dernier_statut"],
                   "passage": r["dernier_passage_at"]} if r["methode"] else None)
        couleur, libelle = etat_reservoir({"veille": veille, "dernier_controle": dernier_controle,
                                           "mode": mode, "filtre": {}})
        if libelle == "jamais vérifié":
            jamais += 1
            if couleur != "rouge":
                pbs.append(f"{r['name']} : jamais vérifié affiché en {couleur}, pas en rouge")
        elif (dernier_controle is None and "jamais" not in libelle and libelle != "vide"
              and mode != "sans_millesime"):
            # un état PARLANT (« vide », « … jamais alimenté ») couvre l'absence de date ; une source
            # SANS MILLÉSIME (P6) est « à jour par construction », son absence de date est légitime ;
            # tout le reste sans date est un blanc — la garantie casse.
            pbs.append(f"{r['name']} : aucune date de contrôle ET aucune mention "
                       f"« jamais » (état « {libelle} »)")
    preuve = (f"{len(rows)} en vitrine : {len(rows) - jamais} avec date de dernier contrôle "
              f"ou état parlant, {jamais} « jamais vérifié » (affichés ROUGE)")
    return ResultatVerrou("G5", phrase, "casse" if pbs else "ok", preuve, pbs[:10])


# ── G6 — quelle donnée alimente quoi (le graphe, dans les DEUX sens) ───────────────────

#: répertoires de src/labuse dont les fichiers ÉCRIVENT ou outillent les réservoirs — pas des
#: lecteurs d'affichage (l'ingestion remplit, la machinerie contrôle) : exemptés du sens inverse.
_REPERTOIRES_EXEMPTS_G6 = ("ingestion/", "connectors/", "registre/", "filtres/", "scoring/",
                           "migrations/")
_FICHIERS_EXEMPTS_G6 = ("circuit_verrous.py", "circuit_garanties.py", "circuit_etats.py",
                        "sonde_circuit.py", "sentinelle.py", "sources_catalog.py",
                        "etats_sources.py", "flux.py", "cli.py", "jobs_impl.py", "jobs.py",
                        "models.py", "db.py", "referentiel_communes.py", "bascule_flux.py",
                        "bascule_gardes.py", "manifeste.py", "runs.py")

#: lecteurs CONNUS et ASSUMÉS hors du champ `fonction` du registre — chaque entrée dit
#: pourquoi (déclaration lisible, même doctrine que ACTIONS_PROPOSEES pour les orphelines).
#: Vide au départ : le verrou G6 dit ce qui manque, et chaque ajout ici est un arbitrage écrit.
LECTEURS_ASSUMES_G6: dict[str, str] = {
    # SOURCES-CORRECTION-2 lot 3 — deux lecteurs de MACHINERIE (pas des chiffres de fiche), assumés :
    "api/couches_tuyau.py":
        "le tuyau vectoriel qui SERT les tuiles MVT des couches ; il lit ortho_detections "
        "(surface_m2, geom_2975) pour la couche des détections ortho — machinerie de tuilage, "
        "aucun chiffre de fiche.",
    "cascade/layers/fiche_couches4.py":
        "couche de cascade (FICHE-COUCHES-4) : lit la géométrie de la parcelle évaluée "
        "(parcels.geom_2975 WHERE id) pour ses croisements — machinerie de cascade, "
        "aucun chiffre servi directement.",
    # VERITE-TERRAIN-2 — modules d'AUDIT (lecture seule, hors produit servi) mergés dans main : ils
    # lisent les tables du produit pour COMPARER le servi aux sources officielles, ne servent aucun
    # chiffre de fiche ni robinet. Déclarés assumés ici (le scan G6 les voyait « non déclarés »).
    # JOHN-TAYLOR-1 — l'agent d'exploitation (le second de bord) lit l'état réel (jobs, incidents,
    # sources, runs, contrôles, sauvegardes, Radar, journaux) pour répondre à Vic. Lecture seule,
    # aucun chiffre de fiche servi : la lecture de pige_passes (radar_pige) est de la supervision.
    "john/contexte.py":
        "lectures d'EXPLOITATION de John Taylor (chat admin) : lit pige_passes pour dire si le Radar "
        "a tourné — supervision read-only, aucun chiffre de fiche ni robinet servi au client.",
    "verite_terrain_capacite.py":
        "audit volet D : lit parcels + sitadel_permits pour confronter la capacité LABUSE aux "
        "permis réellement autorisés — comparateur read-only, aucun chiffre servi.",
    "verite_terrain_dpe_permis.py":
        "audit volet C : lit adresses (BAN) + dpe_records + sitadel_permits pour confronter DPE et "
        "permis aux sources ADEME/Sit@del — comparateur read-only, aucun chiffre servi.",
    "verite_terrain_predictions.py":
        "audit volet E : lit dvf_mutations_parcelle pour le backtest daté du signal et du prix — "
        "comparateur read-only, aucun chiffre servi.",
    "verite_terrain_trajets.py":
        "audit volet B : lit parcels pour stratifier l'échantillon de trajets confronté à l'IGN — "
        "comparateur read-only, aucun chiffre servi.",
    # FIX-PRIX-ET-OPPORTUNITES lot 4 — instantané mensuel du Signal servi : lit parcels + "
    # dvf_mutations_parcelle pour FIGER (dans sa propre table) puis REJOUER forward le Signal contre les
    # ventes DVF ; aucun chiffre de fiche servi, n'écrit que `signal_instantanes`.
    "signal_instantane.py":
        "mesure forward du Signal servi (lot 4) : lit parcels + dvf_mutations_parcelle pour figer "
        "l'instantané daté dans sa table et le rejouer contre les ventes DVF — aucun chiffre de fiche, "
        "écrit uniquement signal_instantanes.",
}


from functools import lru_cache


@lru_cache(maxsize=1)
def _lecteurs_du_code_cache() -> dict[str, frozenset[str]]:
    return {t: frozenset(f) for t, f in _lecteurs_du_code_scan().items()}


def lecteurs_du_code() -> dict[str, set[str]]:
    """table de réservoir → fichiers qui la citent (scan statique, mis en cache : le code ne
    change pas pendant la vie du processus)."""
    return {t: set(f) for t, f in _lecteurs_du_code_cache().items()}


def lecteurs_par_slug() -> dict[str, list[str]]:
    """slug de réservoir → fichiers de src/labuse qui lisent une de ses tables (la page de
    détail d'une source affiche SES lecteurs — le sens source → app, calculé)."""
    from .registre.tables import reservoirs_de
    out: dict[str, set[str]] = {}
    for table, fichiers in lecteurs_du_code().items():
        for s in reservoirs_de(table):
            out.setdefault(s, set()).update(fichiers)
    return {s: sorted(f) for s, f in out.items()}


def _lecteurs_du_code_scan() -> dict[str, set[str]]:
    """table de réservoir → fichiers de src/labuse qui la citent (FROM/JOIN/UPDATE…)."""
    from pathlib import Path

    from .circuit_verrous import tables_citees
    from .registre.tables import RESERVOIR_TABLES
    racine = Path(__file__).parent
    cibles = {t for rt in RESERVOIR_TABLES.values() for t in rt.tables if t != "spatial_layers"}
    out: dict[str, set[str]] = {t: set() for t in cibles}
    for f in racine.rglob("*.py"):
        rel = f.relative_to(racine).as_posix()
        for t in tables_citees(f.read_text(encoding="utf-8")) & cibles:
            out[t].add(rel)
    return out


def _fichiers_declares_par_slug() -> dict[str, set[str]]:
    """slug → fichiers nommés par le champ `fonction` des chiffres qui le lisent."""
    import re as _re

    from .registre.donnees import DONNEES
    out: dict[str, set[str]] = {}
    for d in DONNEES.values():
        fichiers = set(_re.findall(r"src/labuse/([\w/]+\.py)", d.fonction or ""))
        for slug in d.reservoirs:
            out.setdefault(slug, set()).update(fichiers)
    return out


def lecteurs_non_declares() -> list[str]:
    """L'INDEX de la dette fine : fichiers qui lisent une table de réservoir sans être ni le
    `fonction` d'un chiffre de ce réservoir, ni une LECTURE FINE déclarée (registre/lectures —
    REPARATIONS-1 lot 2a : chaque arête instruite porte son chiffre + robinet, ou sa raison de
    machinerie). AFFICHÉ sur la page de détail de chaque source (les deux sens, calculés)."""
    from .registre.lectures import declarees
    from .registre.tables import reservoirs_de
    declares = _fichiers_declares_par_slug()
    fines = declarees()
    pbs: list[str] = []
    for table, fichiers in sorted(lecteurs_du_code().items()):
        slugs = reservoirs_de(table)
        ok = set().union(*(declares.get(s, set()) for s in slugs)) if slugs else set()
        for f in sorted(fichiers):
            if f.startswith(_REPERTOIRES_EXEMPTS_G6) or f in _FICHIERS_EXEMPTS_G6:
                continue
            if f in ok or f in LECTEURS_ASSUMES_G6 or (table, f) in fines:
                continue
            pbs.append(f"{table} ({'/'.join(slugs) or '?'}) lue par {f}")
    return pbs


def lectures_perimees() -> list[str]:
    """REPARATIONS-1 lot 2a — l'AUTRE sens du graphe : les lectures fines déclarées dont le
    fichier ne lit PLUS la table (refactor passé par là). Zéro attendu — sinon la ligne à
    retirer de registre/lectures.py est nommée."""
    from .registre.lectures import declarees
    code = lecteurs_du_code()
    return [f"{t} déclarée lue par {f} — le fichier ne la lit plus"
            for (t, f) in sorted(declarees()) if f not in code.get(t, set())]


def analyse_g6() -> list[str]:
    """Le verrou EXACT : (a) aucune table de réservoir lue par l'app alors que son réservoir
    est MUET (zéro chiffre → provenance impossible — le trou CatNat/Taxe/RTAA d'avant lot 0) ;
    (b) aucune table lue d'un réservoir dont la source est hors du pont NOM_VERS_SLUG."""
    from .circuit_etats import NOM_VERS_SLUG
    from .registre.donnees import DONNEES
    from .registre.tables import reservoirs_de
    slugs_avec_chiffre = {s for d in DONNEES.values() for s in d.reservoirs}
    slugs_pont = set(NOM_VERS_SLUG.values())
    pbs: list[str] = []
    for table, fichiers in sorted(lecteurs_du_code().items()):
        slugs = reservoirs_de(table)
        lecteurs_app = [f for f in sorted(fichiers)
                        if not f.startswith(_REPERTOIRES_EXEMPTS_G6)
                        and f not in _FICHIERS_EXEMPTS_G6]
        if not lecteurs_app:
            continue
        if not slugs:
            pbs.append(f"{table} lue par {lecteurs_app[0]} — table de réservoir sans slug")
            continue
        if not any(s in slugs_avec_chiffre for s in slugs):
            pbs.append(f"{table} ({'/'.join(slugs)}) lue par {', '.join(lecteurs_app[:3])} — "
                       f"réservoir MUET (aucun chiffre au registre : provenance impossible)")
        for s in slugs:
            if s not in slugs_pont:
                pbs.append(f"{table} : slug {s} hors du pont NOM_VERS_SLUG")
    return pbs


def verrou_g6(db: Session | None = None) -> ResultatVerrou:
    phrase = ("Depuis une source je vois tout ce qu'elle alimente, depuis un endroit de l'app "
              "toutes les sources qu'il lit — et aucune table de réservoir n'est lue par l'app "
              "avec un réservoir MUET (zéro chiffre : provenance impossible).")
    pbs = analyse_g6()
    n_tables = len(lecteurs_du_code())
    dette = len(lecteurs_non_declares())
    perimees = lectures_perimees()
    # REPARATIONS-1 lot 2a — le graphe est exact dans les DEUX sens : toute arête du code est
    # déclarée (dette 0) ET toute déclaration correspond à une lecture du code (périmées 0).
    # Une déclaration périmée casse le verrou : elle nomme la ligne à retirer de lectures.py.
    pbs += perimees
    from .registre.lectures import LECTURES
    n_fines = sum(1 for x in LECTURES if x.chiffre)
    n_machinerie = len(LECTURES) - n_fines
    preuve = (f"{n_tables} tables de réservoirs au crible ; {len(analyse_g6())} lecture(s) de "
              f"réservoir muet ; dette fine (lecteurs non déclarés) : {dette} ; lectures fines "
              f"déclarées : {n_fines} chiffre+robinet + {n_machinerie} machineries motivées ; "
              f"déclarations périmées : {len(perimees)}")
    return ResultatVerrou("G6", phrase, "casse" if pbs else "ok", preuve, pbs[:10])


# ── G7 — la même donnée partout ────────────────────────────────────────────────────────

#: au-delà de cet âge, la sonde « n'a pas tourné » : la garantie ne peut plus rien promettre.
G7_AGE_MAX_H = 48


def verrou_g7(db: Session) -> ResultatVerrou:
    phrase = ("Un même identifiant du registre servi par deux chemins donne la même valeur sur "
              "les témoins de la nuit — la sonde a tourné, et chaque écart ouvert est une ligne "
              "rouge complète (les deux chemins, les deux valeurs).")
    from datetime import datetime, timedelta, timezone
    pbs: list[str] = []
    dernier = db.execute(text(
        "SELECT ts, fuites_ouvertes FROM circuit_controles ORDER BY ts DESC LIMIT 1"
    )).first()
    if dernier is None:
        pbs.append("la sonde n'a JAMAIS tourné (circuit_controles vide)")
    else:
        age = datetime.now(tz=timezone.utc) - dernier[0]
        if age > timedelta(hours=G7_AGE_MAX_H):
            pbs.append(f"la sonde n'a pas tourné depuis {age.days} j "
                       f"(dernier passage {dernier[0]:%d/%m %H:%M}) — au-delà de {G7_AGE_MAX_H} h")
    fuites = db.execute(text(
        "SELECT id, chiffre_id, robinet_a, valeur_a, robinet_b, valeur_b"
        " FROM circuit_ecarts WHERE statut = 'ouvert'")).mappings().all()
    for f in fuites:
        manquants = [c for c in ("chiffre_id", "robinet_a", "valeur_a", "robinet_b", "valeur_b")
                     if not f[c]]
        if manquants:
            pbs.append(f"fuite ouverte #{f['id']} INCOMPLÈTE (sans {', '.join(manquants)}) — "
                       f"pas affichable en ligne rouge à deux chemins")
    preuve = (f"dernier passage sonde {dernier[0]:%d/%m %H:%M} ; " if dernier else "") + \
             (f"{len(fuites)} fuite(s) ouverte(s), toutes affichables (deux chemins, deux valeurs)"
              if not pbs else f"{len(fuites)} fuite(s) ouverte(s)")
    return ResultatVerrou("G7", phrase, "casse" if pbs else "ok", preuve, pbs[:10])


# ── l'assembleur (rempli garantie par garantie, lots 1→7) ─────────────────────────────

# ── G8 — personne ne contrôle une source hors sonde (CRON-1 lot 2) ─────────────────────
#: méthodes de sonde AMONT réelles (une requête HTTP qui vérifie le producteur) ; `rappel` n'en est
#: pas une (simple rappel d'une source manuelle), et l'absence de méthode non plus.
_METHODES_SONDE = ("api", "page", "entete", "temoin")


def classer_sans_controle(rows, seuil) -> list[dict]:
    """CRON-1 lot 2 — LOGIQUE PURE (testable sans DB) : parmi des lignes {name, methode, actif,
    dernier_passage_at}, celles que PERSONNE ne contrôle. Contrôlée = passage de sonde ≥ `seuil`, OU
    sonde configurée en attente de son 1er passage (surveillée). Sinon : aucune sonde (rappel/aucune) ou
    sonde en panne (dernier passage < seuil)."""
    out: list[dict] = []
    for r in rows:
        # CIRCUIT-P6 (tâche 2) — une source SANS MILLÉSIME est « à jour par construction » : aucun
        # producteur amont à contrôler (OSM en flux continu, INPI sans version datée, Coût interne).
        # Personne n'a à la contrôler — elle n'est pas « sans contrôleur », elle n'en a pas besoin.
        if r.get("mode") == "sans_millesime":
            continue
        a_sonde = r["methode"] in _METHODES_SONDE and bool(r["actif"])
        p = r["dernier_passage_at"]
        if p is not None and p >= seuil:
            continue                       # contrôlée récemment (sonde ou agent a écrit un passage)
        if a_sonde and p is None:
            continue                       # sonde configurée, 1er passage en attente — surveillée
        if a_sonde:
            motif = f"sonde configurée mais muette depuis le {p.strftime('%d/%m')}" if p else "sonde muette"
        elif r["methode"] == "rappel":
            motif = "rappel manuel — aucune sonde amont, l'agent est à 0 €"
        else:
            motif = "aucune sonde amont, l'agent est à 0 €"
        out.append({"name": r["name"], "motif": motif})
    return out


#: les méthodes de veille dont l'amont est LISIBLE par la sonde de nuit (sinon : un agent LLM).
_METHODES_AMONT_LISIBLE = ("api", "page", "entete", "temoin")


def sources_sans_amont(db: Session) -> list[dict]:
    """CIRCUIT-P7 (portée des agents) — les sources COMPTÉES SANS amont lisible par la sonde : ni sonde
    (api/page/entete/temoin/dvf/ortho), ni rappel manuel, ni dépôt manuel, ni flux en direct / sans millésime.
    Ce sont celles qu'un AGENT LLM doit lire (page rendue en JS, aucune version datée en clair). C'est
    la portée PAR DÉFAUT des agents (le cron du dimanche, tous les 15 jours) ET le menu « sans amont ».
    Ensemble STABLE (rechecked chaque quinzaine), distinct de « jamais vérifiée » (état ponctuel)."""
    from .sources_catalog import ids_comptees
    rows = db.execute(text(
        "SELECT d.id, d.name FROM data_sources d LEFT JOIN source_veille v ON v.source_id = d.id"
        " WHERE d.id = ANY(:ids)"
        "   AND COALESCE(v.methode, '') NOT IN ('api', 'page', 'entete', 'temoin', 'dvf', 'ortho', 'rappel')"
        "   AND COALESCE(d.mode_remplissage, '') NOT IN ('en_direct', 'absente', 'sans_millesime', 'depot_manuel')"
        " ORDER BY d.id"), {"ids": ids_comptees(db)}).mappings().all()
    return [dict(r) for r in rows]


def sources_sans_controle(db: Session, jours: int = 7) -> list[dict]:
    """Les sources VITRINE que personne ne contrôle (cf. `classer_sans_controle`). Avec l'agent
    (agents-sources) plafonné à 0 €, une source hors sonde n'a plus aucun contrôleur."""
    from datetime import datetime, timezone, timedelta
    from .sources_catalog import WHERE_AFFICHEES, masquees_param
    rows = db.execute(text(
        "SELECT d.name, d.mode_remplissage AS mode, v.methode, v.actif, v.dernier_passage_at"
        " FROM data_sources d LEFT JOIN source_veille v ON v.source_id = d.id"
        f" WHERE {WHERE_AFFICHEES} ORDER BY d.name"), {"masquees": masquees_param()}).mappings().all()
    return classer_sans_controle(rows, datetime.now(timezone.utc) - timedelta(days=jours))


def radar_sans_depot(db: Session, jours: int | None = None) -> str | None:
    """Radar sans dépôt depuis plus que son échéance (env `LABUSE_RADAR_DEPOT_ECHEANCE_JOURS`, défaut
    14 j) — Radar n'a pas de cron (dépôt manuel) ; l'échéance vit ici. Retourne le motif si en retard."""
    import os
    from datetime import datetime, timezone
    if jours is None:
        try:
            jours = int(os.environ.get("LABUSE_RADAR_DEPOT_ECHEANCE_JOURS", "14") or 14)
        except ValueError:
            jours = 14
    try:
        last = db.execute(text("SELECT max(date_depot) FROM pige_depots")).scalar()
    except Exception:  # noqa: BLE001 — pas de table dépôts → rien à dire
        return None
    if last is None:
        return f"aucun dépôt Radar enregistré (échéance {jours} j)"
    age = (datetime.now(timezone.utc) - last).days
    return f"dernier dépôt Radar il y a {age} j (échéance {jours} j)" if age > jours else None


def verrou_g8(db: Session) -> ResultatVerrou:
    phrase = ("Aucune source vitrine sans contrôle depuis plus de 7 jours ; Radar sans dépôt depuis plus "
              "que son échéance. Avec l'agent plafonné à 0 €, une source hors sonde n'est contrôlée par "
              "personne — le verrou le dit, le Résumé la nomme.")
    from .sources_catalog import WHERE_AFFICHEES, masquees_param
    sans = sources_sans_controle(db, 7)
    radar = radar_sans_depot(db)
    pbs = [f"{x['name']} : {x['motif']}" for x in sans]
    if radar:
        pbs.append(f"Radar : {radar}")
    n_vit = db.execute(text(f"SELECT count(*) FROM data_sources d WHERE {WHERE_AFFICHEES}"),
                       {"masquees": masquees_param()}).scalar()
    preuve = (f"{len(sans)} source(s) vitrine sur {n_vit} sans contrôle récent (agent à 0 €)"
              + (f" · {radar}" if radar else " · Radar à jour"))
    return ResultatVerrou("G8", phrase, "casse" if pbs else "ok", preuve, pbs[:20])


def jouer_garanties(db: Session) -> list[ResultatVerrou]:
    """Joue les garanties implémentées, dans l'ordre. Le Résumé de la page Circuit et la CLI
    `labuse circuit verrous` les affichent avec les 16 verrous de CIRCUIT-5 (lot 8)."""
    jouees = [verrou_g1(db), verrou_g2(db), verrou_g3(db), verrou_g4(db), verrou_g5(db),
              verrou_g6(db), verrou_g7(db), verrou_g8(db)]
    return jouees
