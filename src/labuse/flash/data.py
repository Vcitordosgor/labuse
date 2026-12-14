"""Collecte des données du rapport Flash — une parcelle, sections CONDITIONNELLES.

Même résilience que le moteur de segments (segments/registry) : chaque section détecte
les tables/colonnes disponibles via information_schema et s'omet PROPREMENT sans donnée
— jamais de section vide, jamais d'erreur parce qu'un mandat n'est pas encore mergé.

Le rapport présente les attributs de LA parcelle en valeur ABSOLUE : aucun classement,
aucun percentile île, aucune comparaison multi-parcelles (mandat §2).
"""
from __future__ import annotations

import logging
import statistics
from datetime import date
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from ..api.export_commun import nettoyer_libelle_client  # M127-A3 — meme hygiene de libelle que la fiche
from ..dvf_fenetre import fenetre_dvf_sql  # E-04 — fenêtre DVF ancrée sur max(date_mutation)
from ..tz import today_reunion  # FIX-ORFEVRE-1 pt 3 (ORF-17/D-13) — date de génération au jour Réunion
from .. import runs  # S3 : run servi relu à la requête
from .. import surface as _surface  # CONTENANCE-1 (Lot B) — surface de terrain = contenance|dessin

log = logging.getLogger("labuse.flash")

# Rayons d'analyse (m) — projection locale 2975 (mètres vrais).
# MANDAT_DVF-B — le rayon/fenêtre DVF (profil secteur_dossier) vient de config/dvf_profils.yaml : plus
# aucun rayon/fenêtre DVF en dur. Lu au chargement (valeurs identiques → golden stable) ; le 500/3 n'est
# qu'un repli prudent si la config est absente. Les rayons PERMIS/ICPE ne sont pas des lectures DVF.
def _dvf_secteur_cfg() -> tuple[int, int]:
    try:
        from ..marche_service import profil_meta
        m = profil_meta("secteur_dossier")
        return int(m["rayon_m"]), int(m["fenetre_ans"])
    except Exception:  # noqa: BLE001 — config absente = repli, jamais un crash
        return 500, 3


RAYON_MARCHE_M, FENETRE_MARCHE_ANNEES = _dvf_secteur_cfg()


def _reserve_dvf() -> str:
    """MANDAT_DVF-B — la réserve de méthode DVF (helper UNIQUE marche_service.reserve_methode)."""
    try:
        from ..marche_service import reserve_methode
        return reserve_methode()
    except Exception:  # noqa: BLE001
        return ""
RAYON_PERMIS_M = 500
RAYON_ICPE_M = 500
FENETRE_PERMIS_MOIS = 24

# M73 — libellés client des COUCHES de la cascade servie (par layer_name). Le DÉTAIL de chaque
# ligne est déjà arbitré/libellé par served_cascade ; seul le libellé de couche est dérivé ici.
_LAYER_LABELS = {
    "risques": "Aléa / PPR (Géorisques · DEAL)",
    "sol_pollue": "Sites et sols pollués",
    "cavite": "Cavité souterraine (BRGM)",
    "icpe": "Installation classée (ICPE)",
    "mvt": "Mouvement de terrain (BRGM)",
    "pente": "Pente du terrain",
    "ravine": "Voisinage de ravine",
    "trait_de_cote": "Recul du trait de côte",
    "eau": "Hydrographie",
    "bruit_route": "Classement sonore routier",
    "cinquante_pas": "50 pas géométriques",
    "abf": "Monument historique / ABF",
    "ens": "Espace protégé réglementaire (INPN)",
    "qpv": "Quartier Prioritaire de la Ville",
    "friche": "Friche (Cartofriches)",
    "parc_national": "Parc National de La Réunion",
    "foret_publique": "Forêt publique (ONF)",
}


# ── Disponibilité (pattern segments/registry : information_schema, jamais d'exception) ──

def _existing_tables(db: Session, names: set[str]) -> set[str]:
    rows = db.execute(text(
        "SELECT table_name FROM information_schema.tables"
        " WHERE table_schema = 'public' AND table_name = ANY(:n)"
        " UNION SELECT table_name FROM information_schema.views"
        " WHERE table_schema = 'public' AND table_name = ANY(:n)"), {"n": list(names)})
    return {r[0] for r in rows}


def _existing_columns(db: Session, table: str) -> set[str]:
    rows = db.execute(text(
        "SELECT column_name FROM information_schema.columns"
        " WHERE table_schema = 'public' AND table_name = :t"), {"t": table})
    return {r[0] for r in rows}


_NEEDED_TABLES = {
    "parcels", "spatial_layers", "dvf_mutations", "v_parcel_dvf_last",
    "dvf_secteur_medianes", "sitadel_permits", "parcel_terrain", "parcel_residuel",
    "parcel_residuel_bati", "dryrun_parcel_evaluations", "rpls_commune",
    "filosofi_carreaux_200m", "data_sources",
    # M18 enrichissement Flash — contexte commune (chacune détectée, section omise si absente)
    # OUTIL-PERMIS-FIX-8 (LOT 3) — `m10_permit_delais` retiré : plus aucune section Flash ne lit la
    # couche des délais (bloc vélocité déjà supprimé FIX-5) ; la table est décommissionnée.
    "commune_contexte_sru", "commune_conso_enaf", "parcel_solar",
    # Mandats pas encore mergés — le jour où ils atterrissent, la section apparaît seule.
    "parcel_vegetation", "parcel_anc",
    # M75 — obligation APER (grand parking) : section omise si la table est absente.
    "parkings_aper",
    # M73 §F — faisceau de viabilisation (réseaux) dans « Terrain & réseaux ».
    "parcel_viabilisation",
}


def _f(v: Any) -> float | None:
    return float(v) if v is not None else None


def _i(v: Any) -> int | None:
    return int(round(float(v))) if v is not None else None


# ── Sections ─────────────────────────────────────────────────────────────────────────────

def _parcelle(db: Session, idu: str) -> dict | None:
    row = db.execute(text(
        """SELECT p.idu, p.commune, p.section, p.numero, p.surface_m2, p.contenance_m2,
                  ST_Y(ST_Transform(ST_Centroid(p.geom_2975), 4326)) AS lat,
                  ST_X(ST_Transform(ST_Centroid(p.geom_2975), 4326)) AS lon,
                  ST_AsGeoJSON(p.geom, 7) AS geojson,
                  round(ST_Area(p.geom_2975)::numeric) AS surface_geom_m2
           FROM parcels p WHERE p.idu = :idu"""), {"idu": idu}).mappings().first()
    if not row:
        return None
    return {
        "idu": row["idu"], "commune": row["commune"], "insee": idu[:5],
        "section": row["section"], "numero": row["numero"],
        "surface_m2": _i(row["surface_m2"]),   # DESSIN (compat)
        # CONTENANCE-1 (Lot B) : surface de terrain (contenance si présente, sinon dessin).
        **_surface.champs_terrain(row["surface_m2"], row["contenance_m2"]),
        "surface_geom_m2": _i(row["surface_geom_m2"]),
        "lat": round(row["lat"], 6), "lon": round(row["lon"], 6),
        "geojson": row["geojson"],
        # Préfixe commune + section + numéro tels que lus sur un extrait cadastral.
        "reference": f"{idu[:5]} {row['section'] or ''} {row['numero'] or ''}".strip(),
    }


def _identite(db: Session, idu: str, avail: set[str]) -> dict:
    """Zonage PLU + règles calibrées (LA valeur différenciante : calibrage premium fin)."""
    out: dict[str, Any] = {"zones": [], "prescriptions": [], "regles": None,
                           "zonage_verdict": None}
    # M73 « le dryrun servi fait foi » : le VERDICT de constructibilité du zonage vient de la ligne
    # SERVIE 'zonage_plu_gpu' (onglet 'regles'), arbitrée et libellée — jamais recalculé ici. Le
    # libellé de zone (A/U/RNU…) et la part de recouvrement restent lus en direct dans spatial_layers
    # (détail d'affichage non porté par le servi).
    from ..api.served_cascade import served_cascade_lines, served_group
    zline = next((l for l in served_group(served_cascade_lines(db, idu), "regles")
                  if l["layer_name"] == "zonage_plu_gpu"), None)
    if zline:
        _zdet = nettoyer_libelle_client(zline["layer_name"], zline["detail"])
        # M128-2-J : U = urbaine, AU = à urbaniser. Correction d'affichage des lignes servies AVANT
        # re-run cascade (le fix de source vit dans cascade/layers/phase1.py) — on tranche la famille.
        if _zdet and "urbaine / à urbaniser" in _zdet:
            import re as _re_z
            _mz = _re_z.search(r"«\s*([A-Za-z0-9]+)\s*»", _zdet)
            _famz = "à urbaniser" if (_mz and _mz.group(1).upper().startswith("AU")) else "urbaine"
            _zdet = _zdet.replace("urbaine / à urbaniser", _famz)
        out["zonage_verdict"] = {"result": zline["result"], "detail": _zdet}
    if "spatial_layers" in avail:
        # EXPORTS-1 lot 3 (3.6) : le bloc zones lit LA résolution unique (zone_servie.zone_dominante,
        # la même que l'écran et la faisabilité — ZONE-1) au lieu de recalculer ses propres parts.
        try:
            from ..faisabilite.zone_servie import zone_dominante
            _pid_z = db.execute(text("SELECT id FROM parcels WHERE idu = :i"), {"i": idu}).scalar()
            _zs = zone_dominante(db, _pid_z) if _pid_z else None
            # EXPORTS-REBRANCHEMENT-1 lot 0 — même seuil que le bloc règlement de la fiche
            # (_reglement_plu_block, 2 %) : un liseré de bord (Nerl 0,2 % → « 0 % ») ne fait plus
            # une ligne du tableau de zonage ; la dominante est toujours gardée.
            out["zones"] = ([{"classe": p["fam"], "libelle": p["zone"], "idurba": None,
                              "pct": round(p["pct"])}
                             for i, p in enumerate(_zs.parts)
                             if i == 0 or float(p["pct"]) >= 2.0]
                            if _zs and _zs.parts else [])
            if _zs and _zs.a_cheval:
                out["zones_a_cheval"] = True
        except Exception:  # noqa: BLE001 — zone indisponible → bloc omis
            out["zones"] = []
        presc = db.execute(text(
            """WITH p AS (SELECT geom_2975 FROM parcels WHERE idu = :idu)
               SELECT DISTINCT sl.attrs->>'libelle' AS libelle, sl.attrs->>'txt' AS code
               FROM spatial_layers sl, p
               WHERE sl.kind = 'plu_gpu_prescription'
                 AND ST_Intersects(sl.geom_2975, p.geom_2975)"""),
            {"idu": idu}).mappings().all()
        # EXPORTS-1 lot 6 : libellés GPU bruts nettoyés (« zone reglt Forte »…) — même hygiène
        # que les lignes servies (nettoyer_libelle_client).
        out["prescriptions"] = [{**dict(r),
                                 "libelle": nettoyer_libelle_client("prescription_plu", r["libelle"])}
                                for r in presc if r["libelle"]]
        # EXPORTS-1 (6.5, Q12) : sur 4 communes, les prescriptions sont INVÉRIFIABLES au GPU
        # (documents non téléversés) — silence ≠ absence, le drapeau est servi et le gabarit le dit.
        try:
            from ..faisabilite.zone_servie import prescriptions_verifiables
            _cm_p = db.execute(text("SELECT commune FROM parcels WHERE idu = :i"), {"i": idu}).scalar()
            _ok_p, _motif_p = prescriptions_verifiables(_cm_p, db)
            if not _ok_p:
                out["prescriptions_non_verifiables"] = _motif_p
        except Exception:  # noqa: BLE001
            pass
    # EXPORTS-1 lot 3 (3.1) : plus AUCUNE lecture de `parcel_residuel_bati` (table orpheline —
    # son `emprise_max_m2` fabriquait les « 127 m² » de l'audit A3). Les hauteurs de zone restent
    # servies depuis le PLU CALIBRÉ (resolve_zone, M129-2 A — même source que banquier/lettre/PC),
    # la zone venant de LA résolution unique (out["zones"], zone_dominante).
    _zc = next((z.get("libelle") or z.get("classe")
                for z in (out.get("zones") or []) if z.get("libelle") or z.get("classe")), None)
    if _zc:
        _cm = db.execute(text("SELECT commune FROM parcels WHERE idu = :i"), {"i": idu}).scalar()
        try:
            from ..faisabilite.zonage import resolve_zone
            _zr = resolve_zone(_zc, _cm) if _zc else None
        except Exception:  # noqa: BLE001
            _zr = None
        if _zr is not None:
            out["regles"] = {"zone": _zc}
            _he, _hf = getattr(_zr, "he_m", None), getattr(_zr, "hf_m", None)
            if isinstance(_he, (int, float)):
                out["regles"]["hauteur_egout_m"] = float(_he)
            if isinstance(_hf, (int, float)):
                out["regles"]["hauteur_faitage_m"] = float(_hf)
            out["regles"]["hauteur_source"] = (getattr(_zr, "sources", None) or {}).get("hauteur")
            # PLU-EXCEPTIONS-1 — le miroir registre porte les exceptions au règlement (verbatim +
            # article + page), servies SOUS la règle en note. N'entrent dans aucun calcul (Lot C).
            _exc = getattr(_zr, "exceptions", None) or {}
            if _exc:
                out["regles"]["exceptions"] = [
                    {"regle": cle, "texte": e.get("texte"), "article": e.get("article"),
                     "page_pdf": e.get("page_pdf"), "porte": e.get("porte")}
                    for cle, lst in _exc.items() for e in lst if (e.get("texte") or "").strip()]
    return out


def _constructibilite(db: Session, idu: str, avail: set[str]) -> dict | None:
    out: dict[str, Any] = {}
    # M145 — LA SURFACE VIENT DU MOTEUR COMMUN, plus d'un générateur parallèle. Le résiduel BRUT plein
    # gabarit (`parcel_residuel`) ne pilote plus le héros ; on sert le SCÉNARIO RETENU (au sol, post-M144)
    # via `parcel_faisabilite` — EXACTEMENT ce que chiffrent la fiche, le dossier banquier et
    # l'argumentaire : `shab_vendable` au sol, plancher = vendable ÷ rendement (0,80, valeur testée de la
    # chaîne commune, AUCUNE constante propre à Flash). Deux dates via `_residuel_run_servi` (flag servi).
    pid = db.execute(text("SELECT id FROM parcels WHERE idu = :i"), {"i": idu}).scalar()
    fa = None
    if pid:
        try:
            from ..api.projets import _residuel_run_servi
            from ..faisabilite.db import parcel_faisabilite
            from ..faisabilite.engine import Hypotheses
            fa = parcel_faisabilite(db, pid)
            fo = (fa[1].fourchette or {}) if fa else {}
            vend = fo.get("shab_vendable_m2")
            if vend:
                rend = float(Hypotheses.charger().coef_rendement) or 0.80
                # LOGEMENTS-SOURCE-UNIQUE — plus de `logements_au_sol` (ancien calcul de capacité) :
                # le Flash imprime LE renvoi de la fiche (le nombre de logements vit dans l'Étude de
                # faisabilité) + la mention « maximum réglementaire » (volet D), comme la fiche.
                from ..capacite_max import MENTION_COURTE, RENVOI_ETUDE
                _run = _residuel_run_servi(db)
                if _run and _run.get("date"):  # DOCS-1 — date du run arrêté en jj/mm/aaaa, jamais l'ISO
                    _d = str(_run["date"])
                    _run = {**_run, "date": f"{_d[8:10]}/{_d[5:7]}/{_d[0:4]}" if len(_d) >= 10 else _d}
                # DOCS-1 (décision Vic) — SDP maximale réglementaire ET surface vendable = les MÊMES
                # valeurs que la fiche/Dossier : on lit le MÊME bloc (_potentiel_transformation_block,
                # point unique) au lieu de re-dériver un « vendable » de la fourchette (qui divergeait —
                # 118 m² « table rase » vs le « non calculable » de la fiche quand la capacité
                # bâti-conservé est nulle). sdp_max = calcul.sdp_max_m2 (= Dossier § SDP maximale).
                _pt = {}
                try:
                    from ..api.app import _potentiel_transformation_block
                    _cm = db.execute(text("SELECT commune FROM parcels WHERE idu = :i"),
                                     {"i": idu}).scalar()
                    _pt = _potentiel_transformation_block(db, idu, _cm) or {}
                except Exception as exc:  # noqa: BLE001
                    log.warning("potentiel_transformation Flash %s : %s", idu, exc)
                _vend_fiche = _pt.get("surface_vendable_m2")
                _sdp_max = (_pt.get("calcul") or {}).get("sdp_max_m2") or _pt.get("surface_plancher_m2")
                out["faisa"] = {
                    # DOCS-1 (décision Vic) — PPR-PARTIEL : la capacité (découpée du rouge) est à l'Étude ;
                    # le cartouche SDP/vendable RENVOIE, jamais « non calculable (capacité nulle) ».
                    "renvoi_etude": bool(_pt.get("ppr_partiel")),
                    "vendable_m2": int(_vend_fiche) if _vend_fiche is not None else None,
                    "sdp_max_m2": int(_sdp_max) if _sdp_max is not None else None,
                    "plancher_m2": round(_vend_fiche / rend) if _vend_fiche else None,
                    "rendement_pct": round(rend * 100),
                    "logements_renvoi": RENVOI_ETUDE,
                    "capacite_mention": MENTION_COURTE,
                    "vendable_silo_m2": fo.get("shab_vendable_silo_m2"),
                    "run": _run,
                }
        except Exception as exc:  # noqa: BLE001 — faisabilité indisponible → section sans héros de surface, jamais d'erreur
            log.warning("faisabilité commune %s : %s", idu, exc)
    # EXPORTS-1 lot 3 (3.1, arbitrage Q4) : la lecture de `parcel_residuel_bati` est SUPPRIMÉE —
    # table ORPHELINE (bâtisseur retiré du code actif le 24/07, spin-off Vues, données figées
    # 10-11/07) qui servait les « 127 m² » et la surélévation au FAÎTAGE (audit A3). Le potentiel
    # vient du bloc unique (moteur commun, 3.5) posé ci-dessous.
    if pid:
        try:
            from ..faisabilite.potentiel import bloc_potentiel
            _pot = bloc_potentiel(db, pid, fa)
            if _pot:
                # DOCS-1 (décision Vic) — la surface vendable du Flash = celle de la fiche/Dossier
                # (out["faisa"], lue de potentiel_transformation) partout, y compris la ligne « table
                # rase » et le verdict : jamais un « 118 m² » quand la fiche sert « non calculable ».
                _vf = (out.get("faisa") or {}).get("vendable_m2")   # None = non calculable (capacité nulle)
                _tr = _pot.get("table_rase") or {}
                # PPR-PARTIEL — le bloc a DÉJÀ renvoyé à l'Étude ; ne pas réintroduire « vendable non
                # calculable (capacité nulle) » (ce serait le défaut exact à corriger).
                if _pot.get("table_rase", {}).get("renvoi_etude"):
                    pass
                elif _tr.get("vendable_m2") != _vf:
                    _tr["vendable_m2"] = _vf
                    _tr["constructible"] = bool(_vf) and bool(_tr.get("constructible"))
                    _parts = [p for p in (_pot.get("verdict") or "").split(" · ")
                              if "table rase" not in p.lower() and "vendable" not in p.lower()]
                    _parts.append(f"en table rase : ~{int(_vf)} m² vendables" if _vf is not None
                                  else "surface vendable non calculable (capacité nulle)")
                    _vtxt = " · ".join(_parts)
                    _pot["verdict"] = (_vtxt[:1].upper() + _vtxt[1:]) if _vtxt else _vtxt
                out["potentiel"] = _pot
        except Exception as exc:  # noqa: BLE001 — potentiel indisponible → section omise
            log.warning("bloc potentiel %s : %s", idu, exc)
        # CLASSEMENT-USAGE-1 — le « potentiel à bâtir » (SDP restante / zone ouverte-fermée /
        # constructibilité / rien à bâtir) imprimé au PDF, lu par la MÊME fonction que fiche/Copilote.
        try:
            from ..faisabilite.potentiel_batir import potentiel_batir, POTENTIEL_ABSENT
            _pab = potentiel_batir(db, idu)
            if _pab != POTENTIEL_ABSENT:
                out["potentiel_a_batir"] = _pab
        except Exception as exc:  # noqa: BLE001 — jamais bloquant pour le PDF
            log.warning("potentiel à bâtir %s : %s", idu, exc)
    # M145 — la lecture du résiduel BRUT plein gabarit (`parcel_residuel.sdp_residuelle_m2`) est
    # SUPPRIMÉE : elle pilotait le héros parallèle (9 844 m² + coefficient ~15 % local). Le potentiel
    # constructible vient désormais du moteur commun (`out["faisa"]`, en tête de fonction).
    if "dryrun_parcel_evaluations" in avail:
        r = db.execute(text(
            """SELECT (d.status IN ('exclue', 'faux_positif_probable')) AS etage0
               FROM dryrun_parcel_evaluations d JOIN parcels p ON p.id = d.parcel_id
               WHERE p.idu = :idu AND d.run_label = :run"""),
            {"idu": idu, "run": runs.cascade()}).mappings().first()  # C1 : run de CASCADE (étage 0)
        # M-P (P2-67) : la grille matrice Q/A (out["score"], seuils scoring_matrice) est RETIRÉE du
        # Flash — document VENDU 79 €, l'acheteur n'a aucun contexte pour arbitrer un second verdict
        # issu d'un rail éteint (M37). Un seul verdict : le tier v2 (out["verdict_v2"]) ci-dessous.
        # M6 2a (P0 « une seule vérité ») : verdict v2 — le tier v2 pilote, l'étage 0 du run SERVI prime.
        etage0 = bool(r["etage0"]) if r else False
        v2 = None
        # M-L (P1-15) : sur la page de garde du Flash (document VENDU 79 €), le tier v2 est ÉPINGLÉ
        # au run SERVI (Q_A_RUN_LABEL) — EXACTEMENT le même run que l'étage 0 lu quelques lignes plus
        # haut (`d.run_label = Q_A_RUN_LABEL`). Plus jamais « le dernier run calculé » : sinon le
        # rapport mélangeait l'étage 0 du run servi et le tier v2 d'un run CANDIDAT non arbitré
        # (deux verdicts, un faux). Les deux DOIVENT lire le même run. Le garde `to_regclass` reste
        # la résilience propre du Flash (rail v2 pas déployé → section omise, jamais d'erreur) ; la
        # garantie « run servi matérialisé » est portée en amont par /readyz (state.served_run_status).
        if db.execute(text("SELECT to_regclass('p_score_v2_runs') IS NOT NULL")).scalar():
            v2 = db.execute(text(
                """SELECT s2.tier, s2.rang, s2.mult_base
                   FROM parcel_p_score_v2 s2
                   WHERE s2.parcelle_id = :idu AND s2.run_id = :run"""),
                {"idu": idu, "run": runs.current()}).mappings().first()
        if v2 or etage0:
            # M54-AB C1 : libellé CLIENT + motif = POINT DE TRADUCTION UNIQUE (verdict_servi),
            # jamais une table recopiée dans le générateur (l'ancienne, incomplète, laissait
            # « declasse_bati_sature » brut fuir au client). + dénominateur du rang.
            from ..verdict_servi import TIER_LABELS, verdict_servi, rang_total
            tier_eff = "ecartee" if etage0 else (v2["tier"] if v2 else None)
            if tier_eff:
                vs = verdict_servi(db, idu)
                out["verdict_v2"] = {
                    "tier": tier_eff, "libelle": TIER_LABELS.get(tier_eff, tier_eff),
                    "etage0": etage0,
                    "declasse": tier_eff.startswith("declasse_"),
                    # motif servi (« pourquoi ») — même phrase que l'écran ; jamais sur l'étage 0
                    # (l'exclusion dure a sa propre note ci-dessous).
                    "motif": (None if etage0 else vs.get("motif")),
                    "rang": (None if etage0 or not v2 else v2["rang"]),
                    "rang_total": (None if etage0 or not v2 else rang_total(db)),
                    "mult": (None if etage0 or not v2 or v2["mult_base"] is None
                             else round(float(v2["mult_base"]), 1))}
        # M-RENOUV (M127-A2) : UNE ligne conditionnelle FACTUELLE — segment d'appartenance
        # seul (« parcelle occupée, potentiel de renouvellement urbain »). Le rang, le score
        # et les composantes (analyse LABUSE) sont PURGÉS du dossier parcelle, aligné sur la
        # fiche : ce document présente des attributs, pas un classement.
        if db.execute(text("SELECT to_regclass('parcel_renouvellement') IS NOT NULL")).scalar():
            rn = db.execute(text(
                "SELECT 1 FROM parcel_renouvellement WHERE idu = :idu"),
                {"idu": idu}).mappings().first()
            if rn:
                out["renouvellement_ligne"] = (
                    "Parcelle occupée — potentiel de renouvellement urbain (reconstruction "
                    "ou densification sur le bâti existant).")
        # MANDAT RNU (B3) : étiquetage export — UNE ligne conditionnelle, flag commune-level
        # général (config/rnu_communes.yaml). Jamais d'affirmation de constructibilité RNU.
        from .. import rnu as _rnu
        blk = _rnu.rnu_block(idu, db)
        if blk:
            pau_txt = {True: " Parcelle DANS l'enveloppe urbanisée estimée.",
                       False: " Parcelle HORS de l'enveloppe urbanisée estimée.",
                       None: ""}[blk["dans_pau"]]
            out["rnu_ligne"] = (f"{blk['libelle']}. {blk['detail']}{pau_txt} "
                                f"{blk['avertissement_pau']} "
                                f"(statut vérifié le {blk['verifie_le']}).")
    # Constructibilité (déclassement tête-de-liste) — motif AFFICHÉ dès qu'un verdict moteur
    # existe, INDÉPENDAMMENT du tier servi : le défaut « tête de liste non constructible » est
    # signalé sur la fiche même AVANT la bascule du run avec déclassement. Trois motifs distincts
    # (A zone fermée / B parcelle inconstructible / C non vérifiable).
    if db.execute(text("SELECT to_regclass('parcel_constructibilite') IS NOT NULL")).scalar():
        cst = db.execute(text(
            "SELECT c.label, c.motif FROM parcel_constructibilite c "
            "JOIN parcels p ON p.id = c.parcel_id WHERE p.idu = :idu"),
            {"idu": idu}).mappings().first()
        if cst:
            out["constructibilite"] = {
                "label": cst["label"],
                "motif": nettoyer_libelle_client(None, cst["motif"])}
    # AU-OUVERTURE (Vic 30/07) — statut d'ouverture de la zone AU, LU INDÉPENDAMMENT du tier servi
    # (comme la constructibilité) → le motif SURVIT à la bascule et reste consultable AVANT elle.
    # Deux traitements selon la classe :
    #   · dimensions-seules (servie) : la mention se place EN TÊTE, dans le bloc VERDICT (exigence
    #     Vic « la mention doit être vue ») — jamais reléguée en bas de fiche.
    #   · générique (déclassée) : motif dédié, toujours consultable (bloc `au_statut`) ; après
    #     bascule le tier devient `declasse_au_statut_inconnu` et le libellé le porte aussi en tête.
    if db.execute(text("SELECT to_regclass('parcel_au_statut') IS NOT NULL")).scalar():
        au = db.execute(text(
            "SELECT a.classe, a.motif FROM parcel_au_statut a "
            "JOIN parcels p ON p.id = a.parcel_id WHERE p.idu = :idu"),
            {"idu": idu}).mappings().first()
        if au:
            out["au_statut"] = {"classe": au["classe"], "motif": au["motif"], "source": "Absent"}
            if isinstance(out.get("verdict_v2"), dict):
                # mention/motif remonté EN TÊTE (bloc VERDICT), vu avant tout le reste de la fiche.
                out["verdict_v2"]["mention_ouverture"] = au["motif"]
    return out or None


# M73 — layers de l'onglet 'risques' présentés en section Risques (aléas/PPR/mvt/cavité/sol
# pollué/ICPE/pente/ravine/trait de côte/eau). ABF & ENS sont traités par _patrimoine.
_RISQUE_LAYERS = {"risques", "sol_pollue", "cavite", "icpe", "mvt", "pente", "ravine",
                  "trait_de_cote", "eau", "bruit_route", "cinquante_pas"}


def _risques(db: Session, idu: str, avail: set[str]) -> dict | None:
    if "spatial_layers" not in avail:
        return None
    # M73 « le dryrun servi fait foi » : les couches de risque viennent des lignes SERVIES
    # (dédupliquées + arbitrées + libellées) — un seul niveau d'aléa (le plus contraignant),
    # PPR réglementaire sans « intersection marginale < 10 % », libellés FR propres. Fini les
    # 3 niveaux d'aléa côte à côte lus en direct dans spatial_layers.
    from ..api.served_cascade import served_cascade_lines, served_group
    lines = served_group(served_cascade_lines(db, idu), "risques")
    items = []
    for l in lines:
        if l["layer_name"] not in _RISQUE_LAYERS:
            continue
        if l["result"] not in ("HARD_EXCLUDE", "SOFT_FLAG"):
            continue
        items.append({"kind": l["layer_name"],
                      "label": _LAYER_LABELS.get(l["layer_name"], l["layer_name"]),
                      "detail": nettoyer_libelle_client(l["layer_name"], l["detail"])})
    # Liste ICPE-proximité (5 plus proches, ST_Distance) : DÉTAIL non porté par le servi (une seule
    # ligne ICPE arbitrée) — conservée telle quelle (spatial_layers), pas une contradiction.
    icpe = db.execute(text(
        """WITH p AS (SELECT geom_2975 FROM parcels WHERE idu = :idu)
           SELECT sl.name, sl.subtype AS regime,
                  round(ST_Distance(sl.geom_2975, p.geom_2975))::int AS dist_m
           FROM spatial_layers sl, p
           WHERE sl.kind = 'icpe' AND ST_DWithin(sl.geom_2975, p.geom_2975, :r)
           ORDER BY dist_m LIMIT 5"""),
        {"idu": idu, "r": RAYON_ICPE_M}).mappings().all()
    return {"couches": sorted(items, key=lambda x: x["label"]),
            "icpe": [dict(r) for r in icpe]} if (items or icpe) else {"couches": [], "icpe": [],
                                                                       "rien": True}


def _patrimoine(db: Session, idu: str, avail: set[str]) -> dict | None:
    if "spatial_layers" not in avail:
        return None
    # ENS/QPV/friche/parc_national/foret_publique : DÉTAIL (nom de périmètre) non porté par le servi
    # → conservés en lecture directe spatial_layers.
    rows = db.execute(text(
        """WITH p AS (SELECT geom_2975 FROM parcels WHERE idu = :idu)
           SELECT DISTINCT sl.kind, sl.subtype, sl.name
           FROM spatial_layers sl, p
           WHERE sl.kind = ANY(ARRAY['ens', 'qpv', 'friche', 'parc_national', 'foret_publique'])
             AND ST_Intersects(sl.geom_2975, p.geom_2975)"""), {"idu": idu}).mappings().all()
    items = [{"kind": r["kind"], "label": _LAYER_LABELS.get(r["kind"], r["kind"]),
              "detail": nettoyer_libelle_client(r["kind"], r["name"] or r["subtype"] or "")}
             for r in rows]
    # M73 « le dryrun servi fait foi » : l'ABF vient de la LIGNE SERVIE (result/detail), plus de
    # ST_Distance à un tampon 500 m → fini le « 0 m » (distance-à-tampon). La couche ABF = tampons
    # + endpoint décommissionné M74 : on ne re-source pas, on cesse d'afficher une distance-à-tampon.
    from ..api.served_cascade import served_cascade_lines, served_group
    abf_raw = next((l["detail"] for l in served_group(served_cascade_lines(db, idu), "risques")
                    if l["layer_name"] == "abf" and l["result"] in ("HARD_EXCLUDE", "SOFT_FLAG",
                                                                     "UNKNOWN")), None)
    abf_note = nettoyer_libelle_client("abf", abf_raw) if abf_raw else None
    # COCORICO-3 lot 3 — la ligne des abords CITE le monument concerné (nom Mérimée porté par le
    # tampon ABF, lu EN DIRECT ; indépendant du run servi). Rien d'inventé : seulement le(s) nom(s).
    if abf_note:
        noms = [r[0].strip() for r in db.execute(text(
            "SELECT DISTINCT a.name FROM spatial_layers a, parcels p "
            "WHERE a.kind='abf' AND p.idu=:idu AND ST_Intersects(a.geom_2975, p.geom_2975) "
            "AND a.name IS NOT NULL ORDER BY a.name"), {"idu": idu}).all() if r[0] and r[0].strip()]
        if noms:
            extra = ", ".join(noms[:3]) + ("…" if len(noms) > 3 else "")
            abf_note = f"{abf_note.rstrip('.')}. Monument concerné : {extra}."
    return {"couches": sorted(items, key=lambda x: x["label"]), "abf_note": abf_note,
            "rien": not (items or abf_note)}


def _n_affiche_flash() -> int:
    """EXPORTS-1 (2.4) — le nombre de comparables AFFICHÉS est un paramètre du profil
    (dvf_profils.yaml, secteur_dossier.n_affiche), plus un `[:5]` en dur."""
    try:
        from .. import marche_service
        return int(marche_service.profil_meta("secteur_dossier").get("n_affiche") or 5)
    except Exception:  # noqa: BLE001 — config absente (base de test) → comportement historique
        return 5


def _marche(db: Session, idu: str, avail: set[str]) -> dict | None:
    if "dvf_mutations" not in avail:
        return None
    # M54-AB C5 : bloc Marché condensé — tendance et liquidité restent COMMUNE (M-U) ; le prix de
    # l'ancien est désormais PARCELLAIRE (EXPORTS-1 1.3 : sector_price via marche_service, n +
    # rayon effectif + période imprimés — la ligne1 « commune-centroïde » est supprimée, Q2).
    commune_marche: list = []
    commune = db.execute(text("SELECT commune FROM parcels WHERE idu = :i"), {"i": idu}).scalar()
    if commune:
        from ..api.marche_bloc import bloc_condense
        commune_marche = bloc_condense(db, commune, ["tendance_12m", "liquidite"])
    try:
        from .. import marche_service
        _sp = marche_service.marche_dvf(db, idu, profil=marche_service.DVF_BANQUIER_ADAPTATIF)
        _ph = marche_service.phrase_prix_ancien(_sp)
        if _ph:
            commune_marche.insert(0, {"cle": "prix_ancien_parcelle", "phrase": _ph,
                                      "fiabilite": _sp.get("fiabilite")})
    except Exception:  # noqa: BLE001 — le prix parcellaire ne casse jamais le bloc marché
        pass
    stats = db.execute(text(
        f"""WITH p AS (SELECT geom_2975 FROM parcels WHERE idu = :idu)
           SELECT count(*) AS n,
                  percentile_cont(0.5) WITHIN GROUP (ORDER BY dm.valeur_fonciere
                      / NULLIF(dm.surface_reelle_bati, 0))
                      FILTER (WHERE dm.surface_reelle_bati >= 20) AS med_m2_bati,
                  percentile_cont(0.5) WITHIN GROUP (ORDER BY dm.valeur_fonciere
                      / NULLIF(dm.surface_terrain, 0))
                      FILTER (WHERE dm.surface_terrain >= 100
                              AND COALESCE(dm.surface_reelle_bati, 0) < 20) AS med_m2_terrain
           FROM dvf_mutations dm, p
           WHERE dm.geom IS NOT NULL
             AND {fenetre_dvf_sql('dm.date_mutation', annees_param='annees')}
             AND dm.nature_mutation ILIKE 'vente%'
             AND dm.valeur_fonciere > 0
             AND ST_DWithin(ST_Transform(dm.geom, 2975), p.geom_2975, :r)"""),
        {"idu": idu, "annees": FENETRE_MARCHE_ANNEES, "r": RAYON_MARCHE_M}).mappings().first()
    # RETOUCHES-1 (lot B.5) — médianes DVF par type (maison/appartement/terrain) : MÊME fonction que
    # la fiche (Mon secteur) → l'Étude de zone sert EXACTEMENT les mêmes chiffres que la fiche pour la
    # même parcelle (reference_locale + section cadastrale), plus jamais un chemin parallèle.
    from ..api.mon_secteur import medianes_par_type
    par_type = medianes_par_type(db, idu)
    if not stats or not stats["n"]:
        return {"n": 0, "rien": True, "rayon_m": RAYON_MARCHE_M, "annees": FENETRE_MARCHE_ANNEES,
                "commune_marche": commune_marche, "par_type": par_type, "reserve": _reserve_dvf()}
    # Comparables ANONYMISÉS : type, surface, prix, €/m² bâti, mois — JAMAIS d'adresse exacte (mandat).
    # M127-D7 : colonne €/m² bâti (valeur / surface bâtie ≥ 20 m²). M127-D6 : exclusion des ventes au
    # prix/m² ABERRANT, MÊME DOCTRINE que la fiche (z-score modifié médiane/MAD > 3,5) — écarte les
    # mutations multi-parcelles (ex. 6,2 M€ / 70 m²). On lit un vivier (≤ 15), on filtre, on affiche 5.
    comps = db.execute(text(
        f"""WITH p AS (SELECT geom_2975 FROM parcels WHERE idu = :idu)
           SELECT dm.type_local, dm.surface_reelle_bati, dm.surface_terrain,
                  dm.valeur_fonciere, to_char(dm.date_mutation, 'MM/YYYY') AS mois,
                  CASE WHEN dm.surface_reelle_bati >= 20
                       THEN round((dm.valeur_fonciere / dm.surface_reelle_bati)::numeric)
                       END AS prix_m2_bati
           FROM dvf_mutations dm, p
           WHERE dm.geom IS NOT NULL
             AND {fenetre_dvf_sql('dm.date_mutation', annees_param='annees')}
             AND dm.nature_mutation ILIKE 'vente%'
             AND dm.valeur_fonciere > 0 AND dm.type_local IS NOT NULL
             AND ST_DWithin(ST_Transform(dm.geom, 2975), p.geom_2975, :r)
           ORDER BY dm.date_mutation DESC LIMIT 15"""),
        {"idu": idu, "annees": FENETRE_MARCHE_ANNEES, "r": RAYON_MARCHE_M}).mappings().all()
    vivier = [dict(c) for c in comps]
    # EXPORTS-1 (2.1) : LE filtre unique (marche_service.filtre_ventes) remplace le z-MAD local —
    # mêmes bornes, même z-score, même seuil de vraisemblance par type que la fiche.
    from .. import marche_service as _msvc
    _fp = _msvc.filtre_params()
    gardees, _ecartees = _msvc.filtre_ventes(
        [dict(c) for c in vivier], cle_prix="prix_m2_bati", cle_type="type_local",
        bornes=_fp["bornes"], z_mad=_fp["z_mad"], seuil_type_m2=_fp["seuil_type_m2"])
    n_ecartees = len(_ecartees)
    # M145 B.2.3 — une surface de terrain < 10 m² est une anomalie DVF (terrain non renseigné / vente
    # de lot), pas une donnée : on ne la sert pas brute (« Maison · terrain 1 m² » muet). Le comparable
    # reste retenu (son €/m² BÂTI, lui, est valide et filtré des aberrants) — seul le terrain absurde
    # devient « — » (non renseigné), jamais un artefact affiché sans le dire.
    def _terr(v):
        vi = _i(v)
        return vi if (vi is not None and vi >= 10) else None
    comparables = [{"type_local": c["type_local"],
                    "surface_reelle_bati": _i(c["surface_reelle_bati"]),
                    "surface_terrain": _terr(c["surface_terrain"]),
                    "valeur_fonciere": _i(c["valeur_fonciere"]),
                    "prix_m2_bati": _i(c["prix_m2_bati"]),
                    "mois": c["mois"]} for c in gardees[:_n_affiche_flash()]]
    out = {"n": int(stats["n"]), "rayon_m": RAYON_MARCHE_M, "annees": FENETRE_MARCHE_ANNEES,
           "med_m2_bati": _i(stats["med_m2_bati"]), "med_m2_terrain": _i(stats["med_m2_terrain"]),
           # RETOUCHES-1 (lot B.5) — médianes PAR TYPE unifiées avec la fiche (même fonction) : ce sont
           # ces chiffres (maison/appartement/terrain) qui doivent coïncider avec la fiche pour une
           # même parcelle ; `med_m2_bati` reste l'indicateur local tous-types (rayon fixe), distinct.
           "par_type": par_type,
           "comparables": comparables, "n_ecartees": n_ecartees,
           "derniere_mutation": None, "secteur": [],
           # M-P (P2-66) : étiquette de MÉTHODE — ce bloc est un indicateur de marché LOCAL (tous
           # types, rayon fixe), DISTINCT du prix de sortie du bilan (sector_price : appartements,
           # rayon adaptatif 500→1500→commune). Les deux médianes peuvent légitimement différer —
           # la méthode l'explique, jamais un écart nu. M127-D6 : aberrants écartés des deux côtés.
           # EXPORTS-1 (1.5) : la médiane locale était calculée puis JAMAIS imprimée (audit A1.q5) —
           # elle est désormais DANS la phrase de méthode, ou la phrase dit qu'elle n'est pas calculable.
           "methode": ((f"Médiane observée : {_i(stats['med_m2_bati'])} €/m² bâti, tous types de "
                        f"biens, rayon {RAYON_MARCHE_M} m sur {FENETRE_MARCHE_ANNEES} ans"
                        if stats["med_m2_bati"] is not None else
                        f"Médiane locale non calculable (rayon {RAYON_MARCHE_M} m sur "
                        f"{FENETRE_MARCHE_ANNEES} ans)")
                       + " — indicateur de marché local, distinct du prix "
                       "de sortie du bilan (appartements, rayon adaptatif). Ventes au prix/m² "
                       "aberrant écartées du tableau des comparables."),
           # MANDAT_DVF-B — la réserve de méthode DVF voyage avec le chiffre (helper unique).
           "reserve": _reserve_dvf()}
    if "v_parcel_dvf_last" in avail:
        # CHASSE-FIX-1 (C02) — le flash sert AUSSI le drapeau multi_parcelles + n_parcelles
        # (avant : prix/m² d'une mutation groupée servi SANS la mention, seul lecteur à l'omettre).
        last = db.execute(text(
            "SELECT date_mutation, nature, valeur, prix_m2_bati, prix_m2_terrain, "
            "       multi_parcelles, n_parcelles "
            "FROM v_parcel_dvf_last WHERE idu = :idu"), {"idu": idu}).mappings().first()
        if last:
            dm = last["date_mutation"]
            out["derniere_mutation"] = {**dict(last),
                                        "date": dm.strftime("%d/%m/%Y") if dm else None}
    if "dvf_secteur_medianes" in avail:
        # FIX-7 LOT 1 — la fiche parcelle (bloc Marché) lit le prix de section par la fonction UNIQUE
        # `prix_sections` (seuil de diffusion appliqué) : mediane_prix_m2 = None sous le seuil (plus de
        # 133 €/m² sur 1 vente en tête du bloc Marché de CD). Mêmes clés qu'avant pour le front.
        from ..dvf_secteur import prix_sections
        out["secteur"] = [{"type_bien": p["type_bien"], "n_ventes": p["n_ventes"],
                           "mediane_valeur": p["mediane_valeur"], "mediane_prix_m2": p["mediane_prix_m2"],
                           "fenetre": p["fenetre"]} for p in prix_sections(db, idu[:10])]
        # EXPORTS-1 (1.3) : ces médianes sont un indicateur SECONDAIRE (grain secteur cadastral),
        # étiquetées comme telles — la tête de fiche et la synthèse = sector_price parcelle.
        out["secteur_etiquette"] = "médianes du secteur cadastral — indicateur secondaire"
    out["commune_marche"] = commune_marche
    return out


def _dynamique(db: Session, idu: str, avail: set[str]) -> dict | None:
    if "sitadel_permits" not in avail:
        return None
    # Compte + logements : agrégats SQL (COUNT/SUM) sur toute la fenêtre — jamais une matérialisation
    # de toutes les lignes côté Python. n et total_logements restent donc EXACTS.
    agg = db.execute(text(
        """WITH p AS (SELECT geom_2975 FROM parcels WHERE idu = :idu)
           SELECT count(*) AS n,
                  COALESCE(sum(NULLIF(sp.raw->>'nb_lgt', '')::int), 0) AS total_lgt
           FROM sitadel_permits sp, p
           WHERE sp.geom IS NOT NULL
             AND sp.date >= (CURRENT_DATE - make_interval(months => :mois))
             AND ST_DWithin(ST_Transform(sp.geom, 2975), p.geom_2975, :r)"""),
        {"idu": idu, "mois": FENETRE_PERMIS_MOIS, "r": RAYON_PERMIS_M}).mappings().first()
    n = int(agg["n"]) if agg else 0
    if not n:
        # EXPORTS-1 (4.3) : même à zéro, la couverture est dite — un « 0 permis » sur une
        # couverture partielle est un minimum, pas une absence prouvée.
        cov0 = db.execute(text(
            "SELECT count(*) FILTER (WHERE geom IS NOT NULL) AS g, count(*) AS t "
            "FROM sitadel_permits")).mappings().first()
        return {"n": 0, "rien": True, "rayon_m": RAYON_PERMIS_M, "mois": FENETRE_PERMIS_MOIS,
                "couverture_pct": (round(100 * int(cov0["g"]) / int(cov0["t"]))
                                   if cov0 and int(cov0["t"] or 0) else None)}
    # P3-8 : seuls les 3 plus gros projets sont AFFICHÉS → LIMIT côté SQL (borne le payload en
    # secteur dense, où le rayon pouvait ramener des centaines de permis sans raison). Les compteurs
    # ci-dessus restent exacts ; « cohérent avec l'affichage » = on ne rapatrie que ce qui est montré.
    rows = db.execute(text(
        """WITH p AS (SELECT geom_2975 FROM parcels WHERE idu = :idu)
           SELECT sp.type, to_char(sp.date, 'MM/YYYY') AS mois,
                  NULLIF(sp.raw->>'nb_lgt', '')::int AS nb_lgt,
                  sp.raw->>'famille' AS famille
           FROM sitadel_permits sp, p
           WHERE sp.geom IS NOT NULL
             AND sp.date >= (CURRENT_DATE - make_interval(months => :mois))
             AND ST_DWithin(ST_Transform(sp.geom, 2975), p.geom_2975, :r)
             AND NULLIF(sp.raw->>'nb_lgt', '')::int > 0
           ORDER BY nb_lgt DESC NULLS LAST LIMIT 3"""),
        {"idu": idu, "mois": FENETRE_PERMIS_MOIS, "r": RAYON_PERMIS_M}).mappings().all()
    # EXPORTS-1 (4.3) : la COUVERTURE géolocalisée SITADEL voyage avec chaque compteur —
    # un « 0 permis » sur une couverture partielle est un minimum, jamais un zéro sec.
    cov = db.execute(text(
        "SELECT count(*) FILTER (WHERE geom IS NOT NULL) AS g, count(*) AS t "
        "FROM sitadel_permits")).mappings().first()
    couverture_pct = (round(100 * int(cov["g"]) / int(cov["t"]))
                      if cov and int(cov["t"] or 0) else None)
    return {"n": n, "rayon_m": RAYON_PERMIS_M, "mois": FENETRE_PERMIS_MOIS,
            "total_logements": int(agg["total_lgt"]),
            "couverture_pct": couverture_pct,
            "plus_gros": [dict(r) for r in rows]}


def _terrain(db: Session, idu: str, avail: set[str]) -> dict | None:
    out: dict[str, Any] = {}
    if "parcel_terrain" in avail:
        r = db.execute(text(
            "SELECT pente_moy_deg, pente_max_deg, flag_terrassement_lourd "
            "FROM parcel_terrain WHERE idu = :idu"), {"idu": idu}).mappings().first()
        if r and r["pente_moy_deg"] is not None:
            # M54-AB C7 : la pente est SERVIE en degrés ET en % (même source RGE ALTI), avec son
            # qualificatif — une seule mesure partout (fin du « ~10 % » coarse vs « 11,4° »).
            from ..pente_fmt import pente_pct, pente_label
            moy = round(float(r["pente_moy_deg"]), 1)
            out["pente"] = {"moy_deg": moy, "moy_pct": pente_pct(moy),
                            "label": pente_label(pente_pct(moy)),
                            "max_deg": round(float(r["pente_max_deg"]), 1)
                            if r["pente_max_deg"] is not None else None,
                            "max_pct": pente_pct(float(r["pente_max_deg"]))
                            if r["pente_max_deg"] is not None else None,
                            "terrassement_lourd": bool(r["flag_terrassement_lourd"])}
    # Mandats futurs (ANC & Végétation) : colonnes déclarées par le registre des
    # segments — la sous-section apparaît TOUTE SEULE le jour où la table est mergée.
    # M88 — point de calcul UNIQUE (anc_service.statut_anc), partagé avec la fiche écran et l'export.
    # CORRIGE le bug `bool(zone_anc)` (M59→M86-B) qui servait « ANC » aux 47 803 parcelles en COLLECTIF :
    # bool('collectif') = bool('anc') = True. Désormais Sourcé / Sourcé secteur (taux INSEE) / Absent
    # distincts, jamais un faux ANC, jamais un verdict de secteur (M88 a retiré l'Estimé proba_anc).
    if "parcel_anc" in avail and {"zone_anc"} <= _existing_columns(db, "parcel_anc"):
        from ..anc_service import statut_anc
        out["anc"] = statut_anc(db, idu)
    # M73-D — réhabilitation via le helper UNIQUE (compute_mode_b), jamais recalculée. Absence = état
    # affiché (« Non évaluée »), jamais masquée. Le template rend anc + mode_b par le bloc partagé.
    try:
        from ..faisabilite.bilan import compute_mode_b
        out["mode_b"] = compute_mode_b(db, idu)          # run=None → run servi (Q_A_RUN_LABEL)
    except Exception:  # noqa: BLE001
        pass
    if "parcel_vegetation" in avail:
        cols = _existing_columns(db, "parcel_vegetation")
        couvert = next((col for col in ("canopee_pct", "ombrage_pct") if col in cols), None)
        if couvert:
            valeur = db.execute(text(
                f"SELECT {couvert} FROM parcel_vegetation WHERE idu = :idu"
            ), {"idu": idu}).scalar()
            if valeur is not None:
                out["canopee"] = {"ombrage_pct": _i(valeur)}
    # M18 → M75 — gisement solaire PVGIS. POINT DE CALCUL UNIQUE partagé avec la fiche
    # (viabilisation_build.solaire_note) : le PDF affiche EXACTEMENT le même libellé que la fiche
    # (exigence Vic — une donnée, un libellé). Le score_solaire /100 (score LABUSE opaque) N'EST
    # PLUS exposé ; on garde le productible SOURCÉ (kWh/kWc/an, réserve SARAH3 dans la note).
    if "parcel_solar" in avail:
        from ..faisabilite.viabilisation_build import solaire_note
        sol = solaire_note(db, idu)
        if sol:
            out["solaire"] = sol
    # M73 §F — faisceau de VIABILISATION (réseaux) : la section « Terrain & réseaux » portait pente/
    # assainissement/solaire mais AUCUN réseau (le titre mentait). On branche le faisceau de preuves
    # servi (permis + DAACT « raccordements réalisés », façade sur voirie urbanisée), MÊME point de
    # calcul que la fiche (V.build_indicateur) — aucun tracé réseau fabriqué, jamais une certitude.
    if "parcel_viabilisation" in avail:
        from ..faisabilite import viabilisation as V
        from ..faisabilite.viabilisation_build import ilot_s3renr_note
        vr = db.execute(text(
            "SELECT zone_fam, c100, c200, c100_recent, c100_acheve, voie10, voie75, "
            "bati10, bati30, bati75, assainissement_zonage "
            "FROM parcel_viabilisation WHERE idu = :idu"), {"idu": idu}).mappings().first()
        if vr:
            ind = V.build_indicateur(dict(vr), elec_pv=ilot_s3renr_note(db), solaire=None)
            if ind:
                out["viabilisation"] = {
                    "libelle": ind.get("libelle"),
                    "preuves": [{"libelle": c.get("libelle"), "detail": c.get("detail")}
                                for c in (ind.get("contributions") or []) if c.get("signe") == "+"][:3]}
    return out or None


def _aper(db: Session, idu: str, avail: set[str]) -> dict | None:
    """M75 — obligation APER (grand parking > 1 500 m²). Point de calcul unique = fiche."""
    if "parkings_aper" not in avail:
        return None
    from ..faisabilite.viabilisation_build import aper_note
    return aper_note(db, idu)


# ── Sources & millésimes (page argument de vente, pas une annexe — mandat §3.9) ──────────

# M-P (P2-68) : sources référencées par NOM CANONIQUE data_sources (les serial `id` dépendent de
# l'ordre d'insertion du seed → sur une base reconstruite, le rapport VENDU attribuait la mauvaise
# date de synchro au mauvais bloc). Les noms sont déclarés « NE PAS renommer » (seed_sources).
# tuple : (clé section, libellé affiché, NOM data_sources | None, millésime statique).
_SECTION_SOURCES: list[tuple[str, str, str | None, str | None]] = [
    ("identite", "Cadastre Etalab (DGFiP)", "Cadastre Etalab (bulk DGFiP/Etalab)", None),
    ("identite", "PLU / GPU (API Carto, IGN)", "Urbanisme PLU/GPU (API Carto)", None),
    ("identite", "Droits résiduels — analyse LABUSE des règlements PLU", None,
     "analyse continue 2026"),
    ("risques", "Géorisques (BRGM / MTE)", "Géorisques", None),
    ("risques", "Géorisques — sites et sols pollués", "Géorisques — sites et sols pollués", None),
    ("risques", "Géorisques — cavités souterraines", "Géorisques — cavités souterraines", None),
    ("risques", "Géorisques — ICPE", "Géorisques — ICPE", None),
    ("risques", "Géorisques — mouvements de terrain", "Géorisques — mouvements de terrain", None),
    ("risques", "PPR / aléas (DEAL Réunion)", "DEAL Réunion — PPR / aléas", None),
    ("risques", "Classement sonore ITT (Cerema)", "Classement sonore ITT (Cerema)", None),
    ("risques", "Recul du trait de côte (Cerema / GéoLittoral)", "Cerema / GéoLittoral — indicateur d'érosion côtière", None),
    ("risques", "50 pas géométriques (DEAL)", "50 pas géométriques — limite haute (DEAL)", None),
    ("patrimoine", "Base Mérimée / ABF (Ministère de la Culture)", "ABF / Monuments historiques", None),
    ("patrimoine", "Espace protégé réglementaire (INPN)", "INPN / patrinat — espaces protégés", None),
    ("patrimoine", "QPV 2024 (ANCT)", "QPV 2024 (ANCT)", None),
    ("patrimoine", "Cartofriches (Cerema)", "Cartofriches (Cerema)", None),
    ("patrimoine", "Parc National de La Réunion (INPN)", "Parc National de La Réunion (INPN)", None),
    ("marche", "DVF — valeurs foncières (DGFiP / Cerema)", "DVF / valeurs foncières", None),
    ("dynamique", "Sitadel — autorisations d'urbanisme (SDES)", "SITADEL (autorisations d'urbanisme)", None),
    ("terrain", "RGE ALTI 5 m (IGN)", "RGE ALTI (altimétrie)", None),
    ("terrain", "PVGIS — gisement solaire (Commission européenne)", None, "modèle SARAH3"),
    ("carte", "Fond de carte © OpenStreetMap contributors (ODbL)", "OpenStreetMap / Overpass", None),
    ("adresse", "Base Adresse Nationale (DINUM / IGN)", "Base Adresse Nationale", None),
    # M18 — contexte commune
    ("contexte_commune", "Sitadel — délais d'instruction (SDES/Dido)", "SITADEL (autorisations d'urbanisme)", "historique 2013+"),
    ("contexte_commune", "Inventaire SRU / LLS (DHUP)", None, "inventaire 2024 · périmètre 2025"),
    ("contexte_commune", "QPV (ANCT)", "QPV 2024 (ANCT)", "génération 2024"),
    ("contexte_commune", "Consommation d'espace ENAF (Cerema)", None, "2009-2024 · publié 05/2025"),
    # FLASH-ZONE F2 — la section « Autour de cette parcelle » (étude de zone)
    ("zone", "INSEE Filosofi (carreaux 200 m)", "Filosofi INSEE (carreaux 200 m)", "millésime 2021"),
    ("zone", "SIRENE — établissements géolocalisés (INSEE)", "SIRENE établissements géolocalisés", None),
    ("zone", "BPE — base permanente des équipements (INSEE)", "BPE INSEE", "millésime 2025"),
    ("zone", "Isochrones IGN (Géoplateforme) — temps hors trafic", None, "service navigation/isochrone"),
]


def _contexte_commune(db: Session, idu: str, commune: str, avail: set[str]) -> dict | None:
    """M18 — contexte COMMUNE (agrégats sourcés, JAMAIS d'identité de personne physique) :
    vélocité d'instruction PC (Sitadel, dossiers accordés), leviers social/bailleur (SRU + QPV),
    consommation d'espace observée (Cerema ENAF). Le budget/horizon ZAN (estimé, Schéma d'Aménagement Régional (SAR) non
    territorialisé) est VOLONTAIREMENT EXCLU — donnée trop incertaine (garde-fou : pas de champ faux)."""
    out: dict[str, Any] = {}

    # 1) OUTIL-PERMIS-FIX-5 (Point 2) — la « Vélocité administrative » (délai médian d'instruction PC) est
    # RETIRÉE du PDF : le délai n'a jamais été mesuré (dépôt connu à l'année → +4 mois de gonflement médian).
    # « On ne montre pas un délai faux » (Vic). Le bloc `out["velocite"]` n'est plus produit (cf. template).

    # 2) Leviers social / bailleur — SRU (déficit LLS) + QPV (TVA réduite). Sourcé (millésime porté).
    sru = None
    if "commune_contexte_sru" in avail:
        r = db.execute(text(
            "SELECT statut, taux_lls, objectif_pct, millesime, (detail->>'nb_lls')::float AS nb_lls"
            " FROM commune_contexte_sru WHERE commune = :c"), {"c": commune}).mappings().first()
        if r:
            deficit = None
            tx, obj, nb = _f(r["taux_lls"]), _f(r["objectif_pct"]), r["nb_lls"]
            if tx and obj and nb and 0 < tx < obj:   # déficitaire → besoin estimé de LLS
                deficit = round(float(nb) * (obj - tx) / tx)
            sru = {"statut": r["statut"], "taux_lls": tx, "objectif_pct": obj,
                   "deficit_logements": deficit, "millesime": r["millesime"]}
    qpv = False
    if "spatial_layers" in avail:
        qpv = bool(db.execute(text(
            "WITH p AS (SELECT geom_2975 FROM parcels WHERE idu = :idu)"
            " SELECT 1 FROM spatial_layers sl, p WHERE sl.kind = 'qpv'"
            " AND ST_Intersects(sl.geom_2975, p.geom_2975) LIMIT 1"), {"idu": idu}).scalar())
    if sru or qpv:
        out["leviers"] = {"sru": sru, "qpv": qpv}

    # 3) Consommation d'espace OBSERVÉE (Cerema ENAF) — Sourcé. On montre le rythme, PAS de budget/
    # horizon ZAN (estimé, non territorialisé → exclu par garde-fou).
    if "commune_conso_enaf" in avail:
        e = db.execute(text(
            "SELECT conso_2011_2021_m2 AS c1, conso_2021_2024_m2 AS c2, millesime"
            " FROM commune_conso_enaf WHERE commune = :c"), {"c": commune}).mappings().first()
        if e and e["c1"] is not None:
            out["enaf"] = {
                "conso_1121_ha": round((e["c1"] or 0) / 10000, 1),
                "conso_2124_ha": round((e["c2"] or 0) / 10000, 1),
                "rythme_1121_m2an": round((e["c1"] or 0) / 10),   # 2011-2021 = 10 ans
                "rythme_2124_m2an": round((e["c2"] or 0) / 3),    # 2021-2024 = 3 ans
                "acceleration": (e["c2"] or 0) / 3 > (e["c1"] or 0) / 10,
                "millesime": e["millesime"]}
    return out or None


def _sources(db: Session, avail: set[str], sections_rendues: set[str]) -> list[dict]:
    # M-P (P2-68) : synchro indexée par NOM (stable), plus par id serial (dépendant du seed).
    # M54-AB F9 : on LIT `source_millesime` (millésime AMONT réel). Priorité : statique → millésime
    # amont → motif honnête.
    # EXPORTS-1 (6.4, audit B13) : millésime COMPOSÉ — source_millesime, sinon la date amont VUE
    # par la sentinelle (dernier_vu, quand c'est une date), sinon la date d'ingestion ÉTIQUETÉE
    # comme telle (jamais déguisée en millésime — doctrine M73 E respectée par le libellé).
    # 26/31 sources sans millésime retrouvent ainsi une date ; les orphelines masquent la cellule.
    # DOCS-1 (décision Vic) — le millésime affiché passe par LE producteur unique
    # (`millesime_source`), comme le Dossier : aucune note de cuisine interne (« (sentinelle) »,
    # « ingéré le … », « « latest » ingérée ») ni date ISO ne fuit plus dans un document client.
    from .. import millesime_source as _ms
    mill_amont: dict[str, str] = {}
    if "data_sources" in avail:
        _q = "SELECT name, source_millesime, last_sync_at FROM data_sources"
        for r in db.execute(text(_q)):
            lbl = _ms.libelle_date_source(r[1], ingere_le=r[2])
            if lbl:
                mill_amont[r[0]] = lbl
    out, vus = [], set()
    for section, label, src_name, statique in _SECTION_SOURCES:
        if section not in sections_rendues or label in vus:
            continue
        vus.add(label)
        if statique:
            millesime = statique
        elif src_name and mill_amont.get(src_name):
            millesime = mill_amont[src_name]
        else:
            # EXPORTS-1 (6.4) : plus aucune date nulle part (5 sources orphelines mesurées à
            # l'audit B13) → cellule MASQUÉE (None), plus le pavé « millésime non renseigné ».
            millesime = None
        out.append({"section": section, "source": label, "millesime": millesime})
    return out


_SECTION_LABELS = {"identite": "Identité parcellaire", "constructibilite": "Constructibilité",
                   "risques": "Risques", "patrimoine": "Patrimoine & environnement",
                   "marche": "Marché", "dynamique": "Dynamique locale",
                   "terrain": "Terrain & réseaux", "carte": "Carte de situation",
                   "adresse": "Adresse", "contexte_commune": "Contexte commune & leviers",
                   "zone": "Autour de cette parcelle (étude de zone)"}


# ── Point d'entrée ───────────────────────────────────────────────────────────────────────

def _rnu_flag(idu: str) -> bool:
    from .. import rnu as _rnu
    return _rnu.is_rnu_idu(idu)


def _marche_via_service(db: Session, idu: str, avail: set[str]) -> dict | None:
    """M73-B Volet C — le dossier LIT le marché par le point d'appel UNIQUE (profil nommé), qui délègue
    à `_marche` (calcul inchangé). `avail` est passé pour éviter une seconde résolution des tables."""
    from .. import marche_service
    return marche_service.marche_dvf(db, idu, profil=marche_service.DVF_SECTEUR_DOSSIER, avail=avail)


def _zone(db: Session, parcelle: dict) -> dict:
    """Section « Autour de cette parcelle » — CONSOMME `zone.etude_de_zone` (calcul à un seul endroit,
    aucune recopie). Zone atteignable depuis le centroïde (10 min en voiture, isochrone IGN).

    Renvoie TOUJOURS un dict rendable : si l'isochrone IGN est injoignable, la zone inhabitée, ou une
    erreur survient, `disponible=False` + une `raison` honnête — le rapport se génère quand même
    (jamais une page blanche, jamais une section muette, jamais un rapport qui échoue en entier).

    Pas de NAF transmis par le parcours Flash → aucun volet concurrence (finding FZ-001) : on ne
    bricole pas une activité par défaut."""
    base = {"disponible": False, "minutes": 10, "mode_lib": "en voiture"}
    lon, lat = parcelle.get("lon"), parcelle.get("lat")
    if lon is None or lat is None:
        return {**base, "raison": "parcelle sans centroïde géographique"}
    from ..zone import etude_de_zone
    try:
        z = etude_de_zone(db, float(lon), float(lat), 10, "voiture", naf=None)
    except Exception as exc:  # noqa: BLE001 — la zone ne fait JAMAIS échouer le rapport entier
        log.warning("section zone indisponible (%s: %s) — rapport sans étude de zone",
                    type(exc).__name__, exc)
        return {**base, "raison": "service d'isochrones (IGN) momentanément indisponible"}
    if not z.get("zone_disponible"):
        # raison CLIENT (le détail technique — classe d'exception — reste dans les logs, pas dans le PDF)
        log.info("section zone non tracée pour le rapport : %s", z.get("detail") or z.get("statut"))
        return {**base, "raison": "le service d'isochrones (IGN) n'a pas répondu — zone atteignable non tracée"}
    pop = z.get("population") or {}
    emp = z.get("emplois") or {}                     # LOT 2 : fourchette de postes salariés (SIRENE)
    postes = None
    if z.get("emplois_couverture") == "servie" and (emp.get("postes_max") or 0) > 0:
        postes = f"{emp['postes_min']}–{emp['postes_max']}{'+' if emp.get('postes_max_ouvert') else ''}"
    return {
        "disponible": True,
        "minutes": z.get("minutes", 10),
        "mode_lib": "en voiture" if z.get("mode") == "voiture" else "à pied",
        "inhabitee": bool(pop.get("inhabitee")),
        "population": None if pop.get("inhabitee") else pop,
        "postes_salaries": postes,                   # « postes salariés déclarés dans la zone » (fourchette)
        "equipements": z.get("equipements") or [],
        "generateurs": z.get("generateurs_flux") or [],
        "marche": z.get("marche") or {},
        "concurrence_absente": True,   # FZ-001 : le parcours Flash ne propose pas encore d'activité
        "geom": z.get("geom"),
    }


def collect_report_data(db: Session, idu: str, adresse: str | None = None) -> dict:
    """Assemble toutes les sections du rapport pour UNE parcelle.

    Lève ValueError si la parcelle est inconnue ; toute autre absence de donnée se traduit
    par une section None (le template l'omet proprement). M6 2a : si aucune adresse n'est
    fournie par l'appelant, l'adresse postale BAN rattachée en base est utilisée.
    """
    avail = _existing_tables(db, _NEEDED_TABLES)
    if "parcels" not in avail:
        raise RuntimeError("Table parcels absente — base non initialisée.")
    parcelle = _parcelle(db, idu)
    if not parcelle:
        raise ValueError(f"Parcelle {idu} inconnue.")
    from ..exports.builder import _donnees_labuse_au    # LA date des données (manifeste servi), 1 source
    if adresse is None:
        # import paresseux (évite tout cycle flash ↔ api au chargement des modules)
        from ..api.export_commun import adresse_ban_texte
        adresse = adresse_ban_texte(db, idu)

    data: dict[str, Any] = {
        "parcelle": parcelle,
        "adresse": adresse,
        "identite": _identite(db, idu, avail),
        "constructibilite": _constructibilite(db, idu, avail),
        "risques": _risques(db, idu, avail),
        "patrimoine": _patrimoine(db, idu, avail),
        "marche": _marche_via_service(db, idu, avail),   # M73-B Volet C — point d'appel UNIQUE
        "dynamique": _dynamique(db, idu, avail),
        "terrain": _terrain(db, idu, avail),
        "contexte_commune": _contexte_commune(db, idu, parcelle["commune"], avail),
        # M75 — obligation APER (grand parking) : MÊME libellé que la fiche (point de calcul unique).
        "aper": _aper(db, idu, avail),
        # DOCS-1 (décision Vic) — un seul format de date : jj/mm/aaaa, jamais l'ISO.
        "date_generation": today_reunion().strftime("%d/%m/%Y"),
        # DOCS-1 (décision Vic) — LA date des données = celle de la fiche (« Données LABUSE au … »),
        # même producteur que le Dossier (`builder._donnees_labuse_au`, manifeste servi).
        "donnees_labuse_au": _donnees_labuse_au() or today_reunion().strftime("%d/%m/%Y"),
        # FLASH-ZONE F2 — section « Autour de cette parcelle » (isochrone IGN + INSEE/BPE/SIRENE).
        # Consomme zone.etude_de_zone (calcul unique) ; toujours rendable (dégradé honnête).
        "zone": _zone(db, parcelle),
        # MANDAT RNU : flag top-level — le template remplace les règles de capacité par
        # « non applicable — RNU » (jamais un tableau vide qui laisserait croire à une
        # absence de contrainte — ajout Vic 26/07/2026).
        "rnu": _rnu_flag(idu),
    }
    rendues = {k for k in ("identite", "constructibilite", "risques", "patrimoine",
                           "marche", "dynamique", "terrain", "contexte_commune") if data.get(k)}
    if adresse:
        rendues.add("adresse")
    if (data.get("zone") or {}).get("disponible"):
        rendues.add("zone")   # crédite INSEE/SIRENE/BPE/IGN dans la section Sources
    data["sources"] = _sources(db, avail, rendues | {"carte"})
    data["section_labels"] = _SECTION_LABELS
    return data
