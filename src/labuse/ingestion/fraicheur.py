"""POST-M7 · J+2 — LA CHAÎNE DE FRAÎCHEUR : détection de livraison, refresh incrémental, dérivés.

La promesse : « jamais en retard de plus de 48 h sur la DERNIÈRE PUBLICATION de chaque source »
(pas « J+2 du terrain »). La cadence réelle des sources fait partie du produit — elle s'affiche.

INTERDIT ABSOLU : ce module ne touche JAMAIS les tables de run (`parcel_p_score_v2`,
`p_score_v2_runs`, `dryrun_cascade_results`, `dryrun_parcel_evaluations`, `parcel_evaluations`) —
le rang servi reste gelé jusqu'à la prochaine grande passe (Mac, cf. sync-run.sh). La
désynchronisation badge/rang entre deux grandes passes est ASSUMÉE et documentée.
"""
from __future__ import annotations

import json
import logging
import re
from contextlib import contextmanager
from datetime import date

import httpx
from sqlalchemy import text

from ..tz import today_reunion   # FIX-ORFEVRE-1 pt 3 (ORF-17) — jour Réunion, pas le fuseau du process
from sqlalchemy.orm import Session

from .. import runs  # S3 : run servi relu à la requête

log = logging.getLogger("labuse.fraicheur")

#: tables que la chaîne de fraîcheur n'a PAS LE DROIT de toucher (garde-fou testé statiquement)
TABLES_RUN_INTERDITES = ("parcel_p_score_v2", "p_score_v2_runs", "dryrun_cascade_results",
                         "dryrun_parcel_evaluations", "parcel_evaluations")

# ── la matrice des sources : cadence RÉELLE de publication × où lire la dernière donnée ──
# `detection` : comment on sait qu'il y a du neuf. `auto` : la chaîne ingère seule ;
# False = détection/alerte seulement (couches de la CASCADE gelée : réingérer changerait les
# données sous le run servi → grande passe Mac requise, jamais un cron silencieux).
#: CORRECTION-2 LOT 1 — tables DVF RÉELLEMENT servies (lecture des écrans/PDF/Bilan) ; l'horizon
#: de fraîcheur est le plus ancien de leurs max(date_mutation) : la plus en retard gagne.
DVF_TABLES_SERVIES = ("dvf_mutations", "dvf_mutations_parcelle")
DVF_HORIZON_SQL = ("SELECT LEAST((SELECT max(date_mutation)::date FROM dvf_mutations), "
                   "(SELECT max(date_mutation)::date FROM dvf_mutations_parcelle))")

SOURCES = {
    "sitadel": {"label": "SITADEL (permis, SDES/Dido)", "cadence": "mensuelle",
                "date_sql": "SELECT max(date)::date FROM sitadel_permits WHERE date <= now()",
                "ds_name": "SITADEL (autorisations d'urbanisme)", "auto": True,
                # M-R : cadence BORNABLE — SDES publie mensuellement, max(date) avance chaque mois
                # (permis fréquents sur l'île). check_fraicheur peut donc l'évaluer (seuil 2×30 j).
                "cadence_norme": "mensuel",
                # PROD-URGENT-1206 — le millésime (« AAAA-MM ») est ÉCRIT PAR L'INGESTER
                # (permits_sdes, horizon réel des permis). persist_millesime ne doit PAS l'écraser
                # par NULL en fin de job (cause du millésime vide en prod après ingest-sitadel).
                "millesime_par_ingester": True,
                "detection": "refresh delta quotidien (recouvrement 3 mois) — no-op si rien de neuf"},
    "bodacc": {"label": "BODACC (procédures collectives)", "cadence": "quotidienne",
               "date_sql": "SELECT max(date_annonce)::date FROM bodacc_procedures",
               "ds_name": "BODACC%", "auto": True,
               # M-R : PAS de cadence_norme — VÉRIFIÉ : l'horizon = max(date_annonce) parmi les SEULS
               # propriétaires suivis (~12,6k SIREN), donc des ÉVÉNEMENTS RARES (mesuré : ~37 j
               # d'ancienneté normale). Un seuil « quotidien » alarmerait en permanence sur une
               # absence d'événement, pas sur une donnée périmée → non bornable (event-driven).
               "detection": "re-interrogation batchée des 12,6k SIREN propriétaires (upsert annonce_id)"},
    "dvf": {"label": "DVF (mutations, Etalab geo-dvf)", "cadence": "semestrielle (avril / octobre)",
            # MINI-CORRECTIONS-1 (pt 5) — l'horizon de fraîcheur est lu sur les VENTES RÉELLEMENT SERVIES
            # (`dvf_mutations`, la table que `refresh_dvf` recharge et que `_dvf_couverture` sert comme
            # « ventes jusqu'à … »), PLUS sur la table de DÉTAIL par parcelle (`dvf_mutations_parcelle`).
            # Cette dernière, alimentée par la grande passe Mac, pouvait retarder la mention (« ventes
            # jusqu'au 31/12/2025 » alors que les mutations servies allaient jusqu'au 30/06/2026). Le prix
            # des terrains nus (dvf_secteur_medianes), lui, suit via la reconstruction chaînée au refresh
            # (jobs_impl.ingest_dvf → dvf-marche, dédup (id_mutation, id_parcelle)).
            # CORRECTION-2 LOT 1 — l'horizon est le PLUS ANCIEN des max(date_mutation) des DEUX tables
            # servies : `dvf_mutations` (agrégat, ventes « jusqu'à ») ET `dvf_mutations_parcelle`
            # (terrain nu, comparables Estimer, prix de sortie). Avant, seul l'agrégat était lu : le
            # registre disait « 2026-S1 · à jour » alors que la table par parcelle s'arrêtait au
            # 31/12/2025 (AUDIT-2 Assemblage n° 4).
            "date_sql": DVF_HORIZON_SQL,
            "ds_name": "DVF / valeurs foncières", "auto": True,
            # M32 Phase B §2 : millésime amont (vague 1 = DVF). `cadence_norme` = token servi ;
            # `prochain` = prochaine livraison géo-DVF (S1-2026 en octobre) ; `millesime` = édition
            # fournisseur (texte normé). L'horizon (max date_mutation) est CALCULÉ, pas figé ici.
            "cadence_norme": "semestriel", "prochain": "2027-04-01",
            # M124 — la profondeur DIT les deux canaux : prod geo-DVF 2021+ ET archives brutes
            # DGFiP 2014-2020 (dvf_mutations_histo, miroir cquest, Licence Ouverte).
            # FRAICHEUR-FIX-1 — le millésime servi est POSÉ dynamiquement par refresh_dvf (dernier
            # fichier `full-AAAA-sN` publié) ; cette valeur ne sert que de repli si aucun refresh.
            "millesime": "géo-DVF Etalab (5 ans glissants) + DGFiP 2014–2020",
            # FRAICHEUR-FIX-1 (point 1) — fini le HEAD sur l'arborescence legacy figée : détection par
            # la LISTE DES RESSOURCES du jeu data.gouv (fichiers semestriels `full-AAAA-sN`).
            "detection": "ressources data.gouv (full-AAAA-sN) — reload de la période modifiée uniquement"},
    "dpe": {"label": "DPE ADEME (logements existants)", "cadence": "hebdomadaire (flux continu)",
            "date_sql": "SELECT max(date_etablissement)::date FROM dpe_records",
            "ds_name": "DPE ADEME%", "auto": True,
            # M-R : cadence BORNABLE — flux ADEME continu, max(date_etablissement) avance chaque
            # semaine ; check_fraicheur l'évalue (seuil 2×7 j) et alerte si l'ingestion prend du retard.
            "cadence_norme": "hebdomadaire",
            "detection": "ré-ingestion API par commune (upsert numero_dpe)"},
    "ban": {"label": "BAN (adresses)", "cadence": "mensuelle",
            "date_sql": "SELECT max(refreshed_at)::date FROM adresses",
            "ds_name": "Base Adresse Nationale", "auto": True,
            # M-R : cadence BORNABLE — full reload mensuel, max(refreshed_at) avance chaque mois.
            "cadence_norme": "mensuel",
            "detection": "cron mensuel existant (full reload idempotent)"},
    "catnat": {"label": "CatNat (GASPAR)", "cadence": "au fil de l'eau (arrêtés JO)",
               "date_sql": "SELECT max(date_arrete) FROM catnat_arretes",
               "ds_name": "%CatNat%", "auto": True,
               "detection": "cron mensuel existant (upsert par arrêté)"},
    "gpu_plu": {"label": "GPU / PLU (zonage, prescriptions)", "cadence": "périodique (révisions)",
                "date_sql": "SELECT max(created_at)::date FROM spatial_layers WHERE kind LIKE 'plu_gpu%'",
                "ds_name": "Urbanisme PLU/GPU%", "auto": False,
                # M32 §2 : millésime amont du zonage. `cadence_norme` VOLONTAIREMENT absente (révisions
                # irrégulières, pas de fréquence → check_fraicheur ne l'évalue pas). Fraîcheur FINE =
                # par commune (config/plu_millesimes.yaml, servie en fiche via _plu_fraicheur).
                "millesime": "GPU/PLU par commune (révisions — détail en fiche)",
                "prochain": None,
                "detection": "DÉTECTION SEULE : le zonage nourrit la CASCADE GELÉE — une mise à jour "
                             "détectée = signalement healthz, la réingestion passe par la grande passe Mac"},
    "georisques": {"label": "Géorisques (aléas, cavités, MVT, SSP)", "cadence": "périodique",
                   "date_sql": "SELECT max(created_at)::date FROM spatial_layers "
                               "WHERE kind IN ('georisque_alea','cavite','mvt','sol_pollue')",
                   "ds_name": "Géorisques%", "auto": False,
                   "detection": "DÉTECTION SEULE (couches cascade) — même règle que GPU/PLU"},
    "sudocuh": {"label": "Sudocuh (suivi des procédures d'urbanisme)", "cadence": "annuelle (état au 31/12)",
                "date_sql": "SELECT max(millesime_date)::date FROM sudocuh_procedures",
                "ds_name": "Sudocuh%", "auto": False,
                # M41 (radar procédures PLU) : squelette du radar. `cadence_norme` VOLONTAIREMENT absente
                # (comme gpu_plu) → check_fraicheur ne l'ALARME PAS : un Sudocuh d'un an n'est pas une
                # faute (le registre curaté config/veille_plu.yaml est la chair servie, rafraîchi
                # trimestriellement — geste scripts/veille_plu_check.py). Horizon = l'état daté (31/12).
                "millesime": "Sudocuh — état au 31/12/2024 (Licence Ouverte 2.0)",
                "prochain": None,
                "detection": "DÉTECTION SEULE : publication annuelle data.gouv.fr ; le radar servi vient "
                             "du registre curaté, pas d'un ingest automatique. Re-vérif = geste trimestriel."},
    "ortho_piscine": {"label": "BD ORTHO 20 cm (IGN) — millésime imagerie (piscine/PV/pente)",
                      "cadence": "pluriannuelle (re-survol ~3-4 ans)",
                      "date_sql": "SELECT to_date(max(millesime),'YYYY')::date FROM ortho_tiles "
                                  "WHERE millesime ~ '^[0-9]{4}$'",
                      "ds_name": "BD ORTHO 20 cm (IGN)", "auto": False,
                      # M39 (dette #13) : millésime AMONT de la couche piscine — l'âge de l'image
                      # EST l'âge du signal. `cadence_norme` VOLONTAIREMENT absente (re-survol
                      # irrégulier ~3-4 ans → check_fraicheur ne l'évalue pas, comme gpu_plu : un
                      # signal à 3 ans ne doit pas déclencher d'alerte de retard). Horizon = ANNÉE du
                      # millésime (précision de prise de vue non publiée → jamais inventée, A1).
                      "millesime": "BD ORTHO IGN 974 — millésime 2025 (piscine, 90,7 %)",
                      "prochain": None,
                      "detection": "DÉTECTION SEULE : re-survol IGN ~3-4 ans → commande --refresh "
                                   "(wave-ortho Lot 7), jamais un cron ; la couche nourrit une RÈGLE "
                                   "produit (piscine_signal), pas la cascade gelée."},
    "cosia": {"label": "CoSIA (couverture du sol IA, IGN) — bâti vectorisé (PAU RNU)",
              "cadence": "pluriannuelle (re-survol imagerie ~3-4 ans)",
              # horizon = fait amont daté (editionDate du lot), porté au catalogue à l'ingestion
              "date_sql": "SELECT source_horizon_at FROM data_sources "
                          "WHERE name = 'CoSIA (couverture du sol IA, IGN)'",
              "ds_name": "CoSIA (couverture du sol IA, IGN)", "auto": False,
              # `cadence_norme` VOLONTAIREMENT absente (re-survol irrégulier → pas d'alerte de retard,
              # comme ortho_piscine/gpu_plu). La couche nourrit le recalcul PAU, pas la cascade gelée.
              "millesime": "CoSIA 2025 (PVA juil.-août 2025, 20 cm)",
              "prochain": None,
              "detection": "DÉTECTION SEULE : re-survol IGN ~3-4 ans → commande `labuse ingest-cosia` "
                           "après re-téléchargement du lot D974, jamais un cron."},
}

# M-O P1-14 — noms EXACTS de `data_sources` par source, pour l'ÉCRITURE du millésime. Les patterns
# `%` de `ds_name` faisaient du fan-out : `Géorisques%` matchait 5 lignes (Géorisques, ICPE, cavités,
# MVT, sols pollués) → le MÊME `source_horizon_at` écrit à 5 sources dont plusieurs sans rapport avec
# les kinds mesurés. persist_millesime n'écrit désormais QUE ces lignes-là. Liste vide = aucune ligne
# catalogue dédiée (l'ancien `%CatNat%` matchait 0 : no-op conservé, explicitement). `ds_name` (motif)
# reste pour les LECTEURS (etat_sources, page Sources) — ce n'est pas lui qui écrivait le mauvais horizon.
DS_NAMES: dict[str, list[str]] = {
    "sitadel": ["SITADEL (autorisations d'urbanisme)"],
    "bodacc": ["BODACC (procédures collectives)"],
    "dvf": ["DVF / valeurs foncières"],
    "dpe": ["DPE ADEME (logements existants)"],
    "ban": ["Base Adresse Nationale"],
    "catnat": [],   # aucune ligne data_sources dédiée (ancien '%CatNat%' → 0 ligne : no-op explicite)
    "gpu_plu": ["Urbanisme PLU/GPU (API Carto)"],
    "georisques": ["Géorisques", "Géorisques — ICPE", "Géorisques — cavités souterraines",
                   "Géorisques — mouvements de terrain", "Géorisques — sites et sols pollués"],
    "sudocuh": ["Sudocuh (procédures d'urbanisme)"],
    "ortho_piscine": ["BD ORTHO 20 cm (IGN)"],
    "cosia": ["CoSIA (couverture du sol IA, IGN)"],
}

# M-O P1-14 — sources dont le `date_sql` lit max(created_at) de `spatial_layers` = la DATE
# D'INGESTION LABUSE, PAS un fait daté amont → `source_horizon_at` NULL (« horizon inconnu » servi
# tel quel). Doctrine : fraîcheur = date SOURCE amont, jamais date d'ingestion. Les autres `date_sql`
# lisent un vrai fait amont (max date_mutation / date_annonce / millesime…).
HORIZON_NON_AMONT = frozenset({"gpu_plu", "georisques"})

DDL = """
CREATE TABLE IF NOT EXISTS fraicheur_etat (
  cle          text PRIMARY KEY,          -- ex. 'dvf:lastmod:2025' ou 'dpe:compteur_reveil'
  valeur       text,
  updated_at   timestamptz DEFAULT now()
);
"""

GEO_DVF_URL = "https://files.data.gouv.fr/geo-dvf/latest/csv/{year}/departements/974.csv.gz"


def _ensure(session: Session) -> None:
    session.execute(text(DDL))


def _etat_get(session: Session, cle: str) -> str | None:
    _ensure(session)
    return session.execute(text("SELECT valeur FROM fraicheur_etat WHERE cle = :c"), {"c": cle}).scalar()


def _etat_set(session: Session, cle: str, valeur: str) -> None:
    _ensure(session)
    session.execute(text(
        "INSERT INTO fraicheur_etat (cle, valeur, updated_at) VALUES (:c, :v, now()) "
        "ON CONFLICT (cle) DO UPDATE SET valeur = EXCLUDED.valeur, updated_at = now()"),
        {"c": cle, "v": valeur})


# ─────────────────────────── J1/J4 · l'état des sources (la matrice vivante) ───────────────────────────

# VITESSE-3 (NU-F-006) — cache à CLÉ DE FRAÎCHEUR (pas un TTL arbitraire). Les 11 scans max(date)
# coûtent ~1,7 s mais l'état ne bouge qu'aux INGESTIONS et au changement de jour (le delta est en
# jours). La clé embarque donc TOUT ce dont dépend la sortie : jour Réunion + max(last_sync_at) +
# max(ingestion_runs.finished_at) — et M84 garantit que TOUTE ingestion laisse une trace dans
# ingestion_runs (`trace_ingestion`). Clé identique ⇒ octet pour octet la même liste ; clé
# différente ⇒ recalcul. Le cache reste donc chaud ENTRE deux ingestions (pas de péremption à 5 min)
# → la page Sources reste < 2 s même après une période d'inactivité. GARDES live : `force=True`.
_ETAT_SOURCES_CACHE: dict = {"cle": None, "v": None}


def _cle_etat_sources(session: Session) -> str:
    row = session.execute(text(
        "SELECT coalesce(max(last_sync_at)::text, '∅') AS ds, "
        "       (SELECT coalesce(max(coalesce(finished_at, started_at))::text, '∅') "
        "          FROM ingestion_runs) AS ir "
        "FROM data_sources")).mappings().first()
    return f"jour={today_reunion()}|ds={row['ds']}|ir={row['ir']}"


def etat_sources(session: Session, *, force: bool = False) -> list[dict]:
    """Par source : cadence réelle, dernière DONNÉE en base, dernière INGESTION, delta en jours.
    C'est la surface honnête : les dates parlent seules. Caché par clé de fraîcheur (VITESSE-3) ;
    `force` recalcule (gardes qui exigent le live)."""
    cle = None
    if not force:
        try:
            cle = _cle_etat_sources(session)
            if _ETAT_SOURCES_CACHE["v"] is not None and _ETAT_SOURCES_CACHE["cle"] == cle:
                return _ETAT_SOURCES_CACHE["v"]
        except Exception:  # noqa: BLE001 — clé indisponible → calcul direct (jamais un cache menteur)
            cle = None
    out = []
    for key, s in SOURCES.items():
        try:
            # SAVEPOINT : une table absente (base de test, install partielle) n'avorte pas la TX
            with session.begin_nested():
                derniere_donnee = session.execute(text(s["date_sql"])).scalar()
        except Exception:  # noqa: BLE001 — table absente = source non ingérée ici
            derniere_donnee = None
        derniere_ingestion = session.execute(text(
            "SELECT max(last_sync_at)::date FROM data_sources WHERE name ILIKE :n"),
            {"n": s["ds_name"]}).scalar()
        delta = (today_reunion() - derniere_donnee).days if isinstance(derniere_donnee, date) else None
        out.append({"source": key, "label": s["label"], "cadence": s["cadence"],
                    "derniere_donnee": str(derniere_donnee) if derniere_donnee else None,
                    "derniere_ingestion": str(derniere_ingestion) if derniere_ingestion else None,
                    "delta_donnee_jours": delta, "seuil_jours": seuil_jours(key),
                    "statut": statut_fraicheur(key, delta),   # M84 — verdict live (anti-faux-positif)
                    "auto": s["auto"], "detection": s["detection"]})
    if cle is not None:
        _ETAT_SOURCES_CACHE.update(cle=cle, v=out)   # VITESSE-3 — mémo à clé de fraîcheur
    return out


# ─────────────── M84 · le SEUIL de fraîcheur, dérivé de la cadence (source unique de vérité) ───────────────
# La promesse du module — « jamais en retard de plus de 2× la cadence sur la DERNIÈRE PUBLICATION » —
# repose sur UN seuil, jamais un chiffre arbitraire : il se dérive de la cadence RÉELLE de chaque source
# (`cadence_norme`, déjà dans la matrice). Une source SANS cadence bornable (event-driven, annuelle,
# révisions irrégulières, re-survol pluriannuel) ne PEUT PAS être en retard — c'est le piège du faux
# positif (DVF semestriel à 226 j, SITADEL à 45 j, Sudocuh à un an) qu'on REFUSE de réintroduire.
# M84 : ce seuil est désormais l'UNIQUE référence — la garde de rebuild (`bascule_gardes.check_fraicheur`)
# l'importe d'ici, et le statut LIVE de la page Sources en découle. Deux surfaces, un seul seuil.

CADENCE_JOURS = {"hebdomadaire": 7, "hebdo": 7, "mensuel": 30, "trimestriel": 91,
                 "semestriel": 182, "annuel": 365}
SEUIL_FACTEUR = 2   # 2× la cadence : la marge d'UN cycle de publication manqué avant de crier au retard


def seuil_jours(source_key: str) -> int | None:
    """Seuil de retard d'une source = SEUIL_FACTEUR × sa cadence normée (en jours). None si la source
    n'a pas de cadence bornable → elle ne PEUT PAS être déclarée « en retard » (anti-faux-positif)."""
    base = CADENCE_JOURS.get((SOURCES.get(source_key, {}).get("cadence_norme") or "").lower())
    return int(base * SEUIL_FACTEUR) if base else None


def statut_fraicheur(source_key: str, delta_jours: int | None) -> str:
    """Verdict LIVE d'une source, du delta observé (max(date) en base) au seuil dérivé de sa cadence :
      • `en_retard`     — delta > seuil (2× cadence) : décrochage RÉEL, à voir et corriger ;
      • `a_jour`        — delta ≤ seuil : frais pour sa cadence (SITADEL 45 j < 60 j, DVF 226 j < 360 j) ;
      • `cadence_libre` — pas de cadence bornable → JAMAIS une alerte (event-driven / annuel / révisions) ;
      • `sans_donnee`   — aucune donnée datée en base.
    Cohérent AVEC la date affichée (`derniere_donnee`) : même delta, même source de vérité."""
    seuil = seuil_jours(source_key)
    if seuil is None:
        return "cadence_libre"
    if delta_jours is None:
        return "sans_donnee"
    return "en_retard" if delta_jours > seuil else "a_jour"


def retards_live(session: Session) -> list[dict]:
    """Les sources RÉELLEMENT en retard (statut live `en_retard`). Vide = tout est frais pour sa cadence.
    Lue par la sentinelle (CLI `check-fraicheur`, code de sortie) : un décrochage y est visible en un
    GET / une commande, jamais découvert en ratant une opportunité. L'alerte qui manquait aux surfaces."""
    return [e for e in etat_sources(session, force=True) if e["statut"] == "en_retard"]


# ─────────────── M84 · trace_ingestion : toute ingestion LAISSE UNE TRACE (échec compris) ───────────────

@contextmanager
def trace_ingestion(session: Session, label: str, ds_names: list[str] | None = None):
    """Journalise TOUTE ingestion dans `ingestion_runs` (running → ok | error). bodacc/dpe/georisques
    n'y laissaient AUCUNE trace : un échec y était donc INVISIBLE — le défaut de fond de M84 (une source
    peut décrocher six semaines en silence). Désormais un échec est ÉCRIT (status='error') PUIS remonté
    (jamais avalé) ; un succès pose aussi `data_sources.last_sync_at` (cohérence avec /healthz/crons).
    La trace est committée à part pour survivre à un rollback de l'ingestion elle-même."""
    rid = session.execute(text(
        "INSERT INTO ingestion_runs (commune, status) VALUES (:c, 'running') RETURNING id"),
        {"c": label}).scalar()
    session.commit()
    # CIRCUIT-1 lot 0.3 — le tampon ne doit plus MENTIR : un passage qui n'a RIEN interrogé
    # (ex. DPE : toutes communes sautées car peuplées) ne pose pas `last_sync_at`. L'appelant le
    # signale via `handle["tampon"] = False` ; défaut True (bodacc/géorisques ingèrent toujours).
    handle: dict = {"id": rid, "tampon": True}
    try:
        yield handle
    except Exception:
        session.rollback()
        session.execute(text(
            "UPDATE ingestion_runs SET finished_at = now(), status = 'error' WHERE id = :id"), {"id": rid})
        # M85 — un échec d'ingestion PRODUIT une notification systeme (pilote/admin, hors marché) :
        # visible à la cloche, pas seulement dans un log. Import paresseux (ingestion→api) + jamais
        # bloquant : une notif défaillante ne masque PAS l'échec d'origine (motif M84).
        try:
            from ..api.events import creer_notification
            creer_notification(session, kind="systeme", compte_id=None, source=f"Ingestion · {label}",
                               titre=f"Échec d'ingestion — {label}", lien="/sources",
                               detail="La trace ingestion_runs est passée en 'error'. Rejeu à vérifier.",
                               dedup=f"ingest-echec:{label}")
        except Exception:  # noqa: BLE001 — la notification ne doit JAMAIS empêcher la remontée de l'échec
            pass
        session.commit()
        raise
    session.execute(text(
        "UPDATE ingestion_runs SET finished_at = now(), status = 'ok' WHERE id = :id"), {"id": rid})
    if ds_names and handle["tampon"]:
        session.execute(text(
            "UPDATE data_sources SET last_sync_at = now() WHERE name = ANY(:names)"), {"names": ds_names})
    session.commit()


# ─────────────────────── M32 Phase B §2 · millésime amont persisté (spec Vic) ───────────────────────

def persist_millesime(session: Session, only: str | None = None, *, commit: bool = True) -> list[dict]:
    """Écrit dans `data_sources` (colonnes M32) le millésime AMONT de chaque couche : l'HORIZON
    (fait le plus récent DANS la donnée, CALCULÉ via `date_sql`), la cadence normée, l'édition
    fournisseur et la prochaine livraison attendue. `only='dvf'` = découpable par couche (ordre Vic :
    DVF d'abord). Une couche sans horizon calculable aujourd'hui → `source_horizon_at` NULL =
    « horizon inconnu » servi tel quel (jamais inventé). À appeler par l'ingester de chaque couche."""
    rendu = []
    for key, s in SOURCES.items():
        if only and key != only:
            continue
        names = DS_NAMES.get(key, [])
        if key in HORIZON_NON_AMONT:
            horizon = None                       # date_sql = date d'ingestion → horizon amont inconnu (NULL)
        else:
            try:
                with session.begin_nested():
                    horizon = session.execute(text(s["date_sql"])).scalar()
            except Exception:  # noqa: BLE001 — table absente = horizon inconnu, pas une erreur
                horizon = None
            horizon = horizon if isinstance(horizon, date) else None   # normalise (jamais un datetime)
        if names:                                # noms EXACTS (plus de pattern % : aucun fan-out)
            session.execute(text(
                "UPDATE data_sources SET source_horizon_at = :h, source_cadence = :c, "
                "source_millesime = CASE WHEN :garde THEN source_millesime "
                "WHEN :cle = 'dvf' AND source_millesime LIKE "
                "'géo-DVF Etalab — millésime %' THEN source_millesime ELSE :m END, "
                "prochain_millesime_at = :p, updated_at = now() "
                "WHERE name = ANY(:names)"),
                {"h": horizon, "cle": key, "c": s.get("cadence_norme"), "m": s.get("millesime"),
                 "garde": bool(s.get("millesime_par_ingester")),
                 "p": s.get("prochain"), "names": names})
        rendu.append({"source": key, "ds_names": names, "horizon": str(horizon) if horizon else None,
                      "cadence": s.get("cadence_norme"), "millesime": s.get("millesime"),
                      "prochain": s.get("prochain")})
    if commit:
        session.commit()
    return rendu


# ─────────────────────────── J2 · détection + refresh incrémentaux ───────────────────────────

def check_dvf_livraison(session: Session, *, http_get=None) -> dict:
    """FRAICHEUR-FIX-1 (point 1) — nouvelle livraison Etalab ? On lit la LISTE DES RESSOURCES du jeu
    data.gouv (nouveau format `full-AAAA[-sN].csv.gz`) et on compare le SEGMENT HORODATÉ de chaque
    ressource à l'état stocké (`dvf:res:<token>`). Une période dont le segment a changé (ou absente de
    l'état) est à recharger. Fin de l'ancien HEAD sur l'arborescence legacy FIGÉE (no-op perpétuel,
    FRAICHEUR-1 §4.1). `http_get(url)->bytes` injectable (tests)."""
    from . import dvf_etalab
    _ensure(session)
    ressources, last_update = dvf_etalab.lister_ressources(http_get=http_get)
    modifies = []
    for res in ressources:
        connu = _etat_get(session, f"dvf:res:{res.token}")
        if res.version and res.version != connu:
            modifies.append({"token": res.token, "version": res.version, "connu": connu})
    # CORRECTION-2 LOT 1 — période « connue » mais ABSENTE de la table par parcelle (version gravée
    # avant que `dvf_periode.actualiser` n'alimente `dvf_mutations_parcelle`) : SIGNALÉE, jamais
    # rechargée d'office (le rechargement bouge le Bilan → `labuse refresh-dvf --periode <token>`).
    incomplets = []
    for res in ressources:
        if _etat_get(session, f"dvf:res:{res.token}") and res.version:
            debut, fin = res.bornes
            try:
                with session.begin_nested():
                    n = session.execute(text(
                        "SELECT count(*) FROM dvf_mutations_parcelle WHERE date_mutation BETWEEN :d AND :f"),
                        {"d": debut, "f": fin}).scalar()
            except Exception:  # noqa: BLE001
                n = None
            if n == 0:
                incomplets.append(res.token)
    return {"modifies": modifies, "n": len(modifies), "incomplets": incomplets,
            "dernier_millesime": dvf_etalab.dernier_millesime(ressources),
            "last_update": last_update, "ressources": ressources}


def dvf_horizon_servi(session: Session) -> dict:
    """CORRECTION-2 LOT 1 — FONCTION UNIQUE de l'horizon DVF servi : max(date_mutation) de CHAQUE
    table servie, et le plus ancien (`horizon`) — la table la plus en retard gagne. Lecture seule."""
    par_table = {}
    for t in DVF_TABLES_SERVIES:
        try:
            with session.begin_nested():
                v = session.execute(text(f"SELECT max(date_mutation)::date FROM {t}")).scalar()
        except Exception:  # noqa: BLE001 — table absente = horizon inconnu
            v = None
        par_table[t] = v if isinstance(v, date) else None
    connus = [v for v in par_table.values() if v is not None]
    horizon = min(connus) if len(connus) == len(par_table) else None
    return {"horizon": horizon, "par_table": par_table}


def millesime_dvf_libelle(dernier: str | None, horizon: date | None) -> str:
    """Libellé du millésime DVF SERVI : la publication n'est dite « chargée » que si TOUTES les tables
    servies atteignent la fin de sa période ; sinon on dit jusqu'où les ventes sont chargées."""
    from . import dvf_etalab
    base = "géo-DVF Etalab"
    if not dernier:
        return f"{base} + DGFiP 2014–2020"
    m = re.fullmatch(r"(\d{4})(?:-S(\d))?", dernier)
    fin = dvf_etalab.periode_bornes(int(m.group(1)), int(m.group(2)) if m.group(2) else None)[1] if m else None
    if horizon is not None and fin is not None and horizon >= fin:
        return f"{base} — millésime {dernier} + DGFiP 2014–2020"
    # data_sources.source_millesime est un varchar(64) : libellé court, dit l'essentiel.
    jusqu = horizon.strftime("%d/%m/%Y") if horizon else "date inconnue"
    return f"{base} — ventes au {jusqu}, {dernier} incomplet"


def _millesime_dvf(session: Session, dernier: str | None, *, commit: bool) -> None:
    persist_millesime(session, only="dvf", commit=False)
    if dernier:
        session.execute(text(
            "UPDATE data_sources SET source_millesime=:m WHERE name='DVF / valeurs foncières'"),
            {"m": millesime_dvf_libelle(dernier, dvf_horizon_servi(session)["horizon"])})
    if commit:
        session.commit()


def refresh_dvf(session: Session, *, commit: bool = True, log_fn=print, http_get=None) -> dict:
    """Refresh DVF INCRÉMENTAL au FORMAT ETALAB ACTUEL : seules les PÉRIODES dont la ressource a changé
    sont rechargées. Chaque fichier `full-AAAA[-sN]` est full-France : on filtre le 974, on agrège PAR
    MUTATION (même agrégat que le legacy), on SUPPRIME la fenêtre de dates de la période puis on
    réinsère (idempotent, SANS doublon ; un double run = le même état). L'HISTORIQUE est conservé :
    `dvf_mutations_histo` (≤ 2020) n'est jamais touché ; les périodes hors fenêtre amont restent en base."""
    from . import dvf_etalab, dvf_periode
    from .layers_ingest import _geo_dvf_aggregate, insert_muts

    # Les lectures et écritures d'une publication, caches compris, partagent la transaction de l'appelant.
    session.execute(text("SELECT pg_advisory_xact_lock(hashtext('labuse_refresh_dvf'))"))
    check = check_dvf_livraison(session, http_get=http_get)
    par_token = {r.token: r for r in check["ressources"]}
    if not check["modifies"]:
        log_fn(f"DVF : aucune nouvelle livraison (format Etalab {check['dernier_millesime']}) — no-op")
        # MINI-CORRECTIONS-1 (pt 5) — MÊME en no-op, on rafraîchit l'horizon de fraîcheur depuis les
        # ventes servies (persist_millesime lit désormais max(date_mutation) de dvf_mutations) : la mention
        # ne doit pas rester figée en attendant une nouvelle livraison (cause du « ventes jusqu'au
        # 31/12/2025 » : persist_millesime n'était rejoué qu'à un rechargement, et sur la mauvaise table).
        _millesime_dvf(session, check["dernier_millesime"], commit=commit)
        return {"recharges": [], "no_op": True, "dernier_millesime": check["dernier_millesime"]}
    recharges = []
    # la version (segment horodaté) n'est gravée qu'APRÈS un rechargement RÉUSSI de sa période.
    reussis: list[tuple[str, str]] = []
    for m in check["modifies"]:
        res = par_token[m["token"]]
        debut, fin = res.bornes
        n_avant = session.execute(text(
            "SELECT count(*) FROM dvf_mutations WHERE date_mutation::date BETWEEN :d AND :f"),
            {"d": debut, "f": fin}).scalar()
        lignes = dvf_etalab.lignes_974(res, http_get=http_get)
        detail = dvf_periode.actualiser(session, res, lignes)
        muts = _geo_dvf_aggregate(lignes)
        if n_avant and not muts:
            raise ValueError(f"{res.token} ne contient aucune mutation comparable malgré le stock existant")
        # purge de la FENÊTRE exacte avant réinsertion (pas de doublon ni de trou) ; on ne supprime
        # que si l'amont a réellement renvoyé des mutations 974 (jamais remplacer du réel par du vide).
        if muts:
            session.execute(text(
                "DELETE FROM dvf_mutations WHERE date_mutation::date BETWEEN :d AND :f"),
                {"d": debut, "f": fin})
            n = insert_muts(session, muts, target="dvf_mutations")
        else:
            n = 0
        reussis.append((res.token, res.version))
        recharges.append({"token": res.token, "avant": n_avant, "apres": n, **detail,
                          "ajoutees": max(0, n - (n_avant or 0))})
        log_fn(f"DVF {res.token} : ressource {res.version} — {n_avant} → {n} mutations 974")
    from .dvf_marche import compute_medianes_secteur
    from .dvf_prix_neuf import build_prix_neuf
    compute_medianes_secteur(session)
    build_prix_neuf(session, commit=False, log=log_fn)
    for token, version in reussis:
        _etat_set(session, f"dvf:res:{token}", version)
    session.execute(text(
        "UPDATE data_sources SET last_sync_at = now() WHERE name = 'DVF / valeurs foncières'"))
    # CORRECTIFS-1 E3 — magasin VIVANT des millésimes (data_sources.source_millesime / horizon) à la
    # fin de l'ingestion ; FRAICHEUR-FIX-1 — le millésime amont servi suit le dernier fichier publié.
    _millesime_dvf(session, check["dernier_millesime"], commit=commit)
    return {"recharges": recharges, "no_op": False, "dernier_millesime": check["dernier_millesime"]}


def _token_periode(periode: str) -> str:
    """« full-2026-s1 » / « 2026-s1 » / « 2026-S1 » / « 2024 » → token canonique « 2026-S1 » / « 2024 »."""
    p = periode.strip()
    p = re.sub(r"^full-", "", p, flags=re.I).replace(".csv.gz", "")
    m = re.fullmatch(r"(\d{4})(?:-[sS](\d))?", p)
    if not m:
        raise ValueError(f"période DVF illisible : {periode!r} (attendu full-AAAA[-sN])")
    return f"{m.group(1)}-S{m.group(2)}" if m.group(2) else m.group(1)


def forcer_periode_dvf(session: Session, periode: str, *, commit: bool = True, log_fn=print,
                       http_get=None) -> dict:
    """CORRECTION-2 LOT 1 — force `dvf_periode.actualiser` (table par parcelle + détails) pour UNE
    période, même si sa version est déjà enregistrée « à jour » dans `fraicheur_etat`. L'agrégat
    `dvf_mutations` n'est pas touché (il a déjà la période). La version n'est gravée QU'APRÈS succès :
    une exception laisse l'état inchangé (et la transaction de l'appelant est annulée)."""
    from . import dvf_etalab, dvf_periode
    token = _token_periode(periode)
    session.execute(text("SELECT pg_advisory_xact_lock(hashtext('labuse_refresh_dvf'))"))
    _ensure(session)
    ressources, _ = dvf_etalab.lister_ressources(http_get=http_get)
    par_token = {r.token: r for r in ressources}
    if token not in par_token:
        raise ValueError(f"période {token} absente des ressources publiées ({sorted(par_token)})")
    res = par_token[token]
    debut, fin = res.bornes
    avant = session.execute(text(
        "SELECT count(*) FROM dvf_mutations_parcelle WHERE date_mutation BETWEEN :d AND :f"),
        {"d": debut, "f": fin}).scalar()
    lignes = dvf_etalab.lignes_974(res, http_get=http_get)
    detail = dvf_periode.actualiser(session, res, lignes)
    apres = session.execute(text(
        "SELECT count(*) FROM dvf_mutations_parcelle WHERE date_mutation BETWEEN :d AND :f"),
        {"d": debut, "f": fin}).scalar()
    _etat_set(session, f"dvf:res:{token}", res.version)
    _millesime_dvf(session, dvf_etalab.dernier_millesime(ressources), commit=False)
    if commit:
        session.commit()
    log_fn(f"DVF {token} (forcé) : ressource {res.version} — lignes par parcelle {avant} → {apres}")
    return {"token": token, "version": res.version, "avant": avant, "apres": apres, **detail}


def ingest_bodacc_quotidien(session: Session, *, commit: bool = True, log_fn=print) -> dict:
    """BODACC quotidien : ré-interroge (batché, throttlé) les SIREN propriétaires — upsert par
    annonce_id (idempotent). La voie d'ingestion existante est reprise, pas dupliquée."""
    from ..connectors.bodacc import BodaccConnector
    from .bodacc import distinct_sirens, ingest_bodacc

    # M84 — trace ingestion_runs (running → ok | error) : un échec BODACC est désormais VISIBLE
    # (avant : aucune trace, décrochage silencieux). Le contexte gère aussi last_sync_at au succès.
    with trace_ingestion(session, "974 (BODACC quotidien)", DS_NAMES["bodacc"]):
        sirens = distinct_sirens(session)
        stats = ingest_bodacc(session, sirens, connector=BodaccConnector())
        # CORRECTIFS-1 E3 — magasin vivant des millésimes à la fin de l'ingestion BODACC.
        persist_millesime(session, only="bodacc", commit=False)
        if commit:
            session.commit()
        apres = session.execute(text("SELECT max(date_annonce)::date FROM bodacc_procedures")).scalar()
    log_fn(f"BODACC : {len(sirens)} SIREN interrogés, état {stats} — dernière annonce {apres}")
    return {"sirens": len(sirens), "stats": stats, "derniere_annonce": str(apres)}


def check_couches_cascade(session: Session, timeout: float = 20.0) -> dict:
    """GPU/PLU + Géorisques : DÉTECTION SEULE (jamais d'ingestion auto — couches de la cascade
    gelée). Sonde légère : date de màj annoncée par l'API Géorisques SSP + comptage GPU d'une
    commune témoin ; toute différence = signalement (healthz + rapport de cron)."""
    notes = []
    try:
        with httpx.Client(timeout=timeout) as c:
            r = c.get("https://www.georisques.gouv.fr/api/v1/ssp/conclusions",
                      params={"code_insee": "97415", "page": 1, "page_size": 1})
            if r.status_code == 200:
                notes.append({"source": "georisques", "sonde": "API SSP joignable",
                              "detail": f"HTTP {r.status_code}"})
            else:
                notes.append({"source": "georisques", "sonde": "API SSP", "detail": f"HTTP {r.status_code}"})
    except Exception as exc:  # noqa: BLE001
        notes.append({"source": "georisques", "sonde": "API SSP", "detail": f"injoignable ({type(exc).__name__})"})
    _ensure(session)
    _etat_set(session, "couches_cascade:derniere_sonde", json.dumps(notes, ensure_ascii=False))
    return {"notes": notes,
            "rappel": "toute mise à jour GPU/Géorisques s'ingère par GRANDE PASSE (Mac) — jamais en cron"}


# ─────────────────────────── J3 · la chaîne des dérivés (runs INTOUCHABLES) ───────────────────────────

SEUIL_REVEIL_DPE = 200   # F/G ∩ mono ∩ non-écarté ≥ 200 → réveil du badge en réserve (cycle 3)


def compteur_reveil_dpe(session: Session) -> dict:
    """Réévalue le critère de réveil du badge DPE en réserve (aujourd'hui ~7). Loggé à chaque
    refresh ; si le seuil est franchi un jour : événement visible (cron + healthz)."""
    n = session.execute(text("""
        SELECT count(DISTINCT d.parcelle_idu) FROM dpe_records d
        JOIN parcel_p_score_v2 s ON s.parcelle_id = d.parcelle_idu AND s.run_id = :run
        WHERE d.etiquette_dpe IN ('F', 'G') AND d.parcelle_idu IS NOT NULL
          AND s.tier <> 'ecartee' AND NOT s.copro"""),
        {"run": _run_servi()}).scalar() or 0
    franchi = n >= SEUIL_REVEIL_DPE
    _ensure(session)
    _etat_set(session, "dpe:compteur_reveil", json.dumps(
        {"n": int(n), "seuil": SEUIL_REVEIL_DPE, "franchi": franchi, "jour": str(today_reunion())}))
    return {"n": int(n), "seuil": SEUIL_REVEIL_DPE, "franchi": franchi}


def _run_servi() -> str:
    return runs.current()


def run_derives(session: Session, *, hebdo: bool = False, commit: bool = True, log_fn=print) -> dict:
    """La chaîne post-ingestion : recalcule les dérivés LÉGERS (lecture des sources fraîches,
    rebuilds idempotents). Un caduc qui reçoit une DAACT tardive SORT du badge au rebuild —
    l'honnêteté vaut dans les deux sens. NE TOUCHE JAMAIS les tables de run.

    Quotidien : pc_caducs · defisc_fenetres · surface_d. Hebdo (+) : m10 délais/vélocité
    (re-fetch réseau SDES, plus lourd)."""
    from . import defisc_fenetres, pc_caducs, surface_d

    # M-O P2-60 — chaque dérivé est COMMITÉ et ISOLÉ (contrat build_divisions : « une commune qui
    # casse est isolée, l'île continue »). Avant : un seul commit final → les verrous exclusifs des
    # cinq rebuilds s'accumulaient jusqu'au bout, et un échec de `surface_d` emportait pc_caducs +
    # defisc pourtant bons. L'ordre est EXPLICITE : surface_d lit defisc/pc_caducs, désormais
    # committés AVANT lui (plus de couplage d'ordre dans une transaction unique).
    # En mode transactionnel (commit=False, tests) on garde l'ancienne sémantique : une seule TX,
    # l'échec REMONTE (jamais masqué).
    out: dict = {}
    etapes = [
        ("pc_caducs", lambda: pc_caducs.build_pc_caducs(session, commit=commit, log=log_fn)),
        ("defisc_fenetres", lambda: defisc_fenetres.build_defisc_fenetres(session, commit=commit, log=log_fn)),
        ("surface_d", lambda: surface_d.build_events(session, commit=commit, log=log_fn)),
    ]
    for nom, fn in etapes:
        try:
            r = fn()
            out[nom] = r if isinstance(r, (int, dict)) else str(r)
        except Exception as exc:  # noqa: BLE001 — dérivé isolé : les précédents (committés) sont saufs
            if not commit:
                raise                                  # tests (TX unique) : ne pas masquer l'échec
            session.rollback()
            out[nom] = {"erreur": f"{type(exc).__name__}: {exc}"}
            log_fn(f"⚠ dérivé {nom} ÉCHOUÉ (isolé — les précédents sont conservés) : {exc}")
    out["dpe_reveil"] = compteur_reveil_dpe(session)
    if out["dpe_reveil"]["franchi"]:
        log_fn(f"⚑ RÉVEIL DPE : critère franchi ({out['dpe_reveil']['n']} ≥ {SEUIL_REVEIL_DPE}) — "
               "le badge en réserve peut être réinstruit (cf. A1_DPE_CADRAGE).")
    # OUTIL-PERMIS-FIX-8 (LOT 3) — le build hebdo de `m10_permit_delais` est RETIRÉ : la couche des
    # délais est décommissionnée (délai d'instruction jamais mesuré, axe retiré du classement). Plus
    # aucun calcul ni écran ne la lit ; la table résiduelle est dormante (suppression = migration prod).
    if commit:
        session.commit()                               # dpe_reveil (fraicheur_etat) + reliquat éventuel
    log_fn(f"dérivés rafraîchis : {list(out)}")
    return out
