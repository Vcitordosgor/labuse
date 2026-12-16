"""FastAPI — endpoints LA BUSE.

- GET  /health
- GET  /sources                  page « Sources de données » (statut connecteurs)
- POST /sources/{id}/test        bouton « tester la connexion »
- GET  /parcels                  liste (commune) avec dernier verdict
- GET  /parcels/{idu}            FICHE parcelle (§8) : verdict + double score + cascade + sources + IA
- POST /parcels/{idu}/evaluate   relance la cascade (option ?ai=true)
- GET  /discover                 vue Découverte (offre B) : survivantes classées
- POST /feedback                 boucle de feedback (§10)
"""
from __future__ import annotations

import json
import logging
import os
import re
import threading
import time
from collections.abc import Iterator
from contextlib import asynccontextmanager, contextmanager
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import unquote

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from starlette.exceptions import HTTPException as StarletteHTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import event as sa_event
from sqlalchemy import func, select, text
from sqlalchemy.exc import DataError as _SA_DataError   # FIX-C5 — handler global 22xxx → 422
from sqlalchemy.orm import Session, joinedload

from ..parcelle_existe import detail_inconnue as _detail_parcelle_inconnue  # CORRECTION-4
from .. import config, models, prospection
from .. import surface as _surface   # CONTENANCE-1 (Lot B) — surface de terrain = contenance|dessin
from .. import cadastre_disparue as _cadastre_disparue   # CHASSE-DONNEES-FIX-1 (Lot 2) — garde unique
from .. import bati as _bati   # FICHE-1 lot 1 — bloc « Le bien » (producteur unique)
from .. import rnu as _rnu
from ..db import connexions_saturees, requete_bdd_indisponible, session_scope
from ..tz import today_reunion as _today_reunion   # F18 — « relance due » sur le jour Réunion
from ..enums import FeedbackVerdict
from .. import runs  # S3 : run servi relu à la requête (bascule à chaud)
from ..millesime_source import composer as _compose_millesime  # SOURCES-FIX-2 lot D — millésime unique
from ..scoring.score_v_constants import V_BAND_LABELS  # GB-012 : V_BRULANTE_THRESHOLD retiré (import mort)
from ..scoring.fraction_client import fraction_humaine as _fh, fraction_sql_case as _fraction_sql_case  # M135 P2
from ..scoring.p_v2.libelles_client import raison_dominante as _raison_dom   # M135 P3 — chip raison

# Couches EXCLUANTES / FLAGGANTES dont l'absence rend les verdicts partiels (§3).
# Tant qu'une de ces couches n'est pas ingérée, une "opportunité" peut masquer une
# contrainte → bandeau d'avertissement + distinction "opportunité vérifiée".
CRITICAL_LAYERS = {
    "sar": ("Potentiel foncier Région (indicatif)", ["sar"]),
    "risques": ("Risques (Géorisques / PPR — inondation, mouvement de terrain)", ["ppr", "georisque_alea"]),
    "foret_publique": ("Forêts publiques / régime forestier (ONF)", ["foret_publique"]),
    "ens": ("Espace protégé réglementaire (INPN)", ["ens"]),
    "safer": ("Parcelle déclarée agricole (RPG)", ["safer"]),
    "trait_de_cote": ("Recul du trait de côte", ["trait_de_cote"]),
    "abf": ("ABF / périmètres Monuments historiques", ["abf"]),
}
# Minimum requis pour qualifier une "opportunité VÉRIFIÉE" (consigne produit) : contrôle
# SAR + risques + forêts + littoral ingérés. Le SAR n'étant qu'un proxy de vocation à
# couverture partielle, « vérifiée » = contrôlée sur les couches disponibles, JAMAIS une
# garantie de constructibilité. Chaque clé -> liste de `kind` qui l'attestent.
RELIABLE_REQUIRED = ("sar", "risques", "foret_publique", "trait_de_cote")

# En deçà, ce sont des slivers cadastraux (artefacts) : masqués de la CARTE et de la
# DÉCOUVERTE (restent en base et dans les compteurs de volumétrie). CHASSE-FIX-1 (A-1) : le seuil
# teste la surface SERVIE (contenance|dessin) via `_surface.SLIVER_MASK_SQL`, plus le dessin seul.
MIN_DISPLAY_SURFACE_M2 = _surface.MIN_DISPLAY_SURFACE_M2

# FIX-P-1 (régression G-001) — GROUPES de flags du FILTRE CARTE (vocabulaire `parcel_flags` /
# `dryrun_cascade_results.layer_name`, PAS `spatial_layers.kind`). Un flag client peut recouvrir
# plusieurs couches cascade ; aujourd'hui chacun des flags proposés (sol_pollue, abf, icpe, risques,
# prescription_plu) EST son propre token dans `parcel_flags` → expansion identité. ⚠ NE PAS confondre
# avec CRITICAL_LAYERS, dont les `kind` (`ppr`, `georisque_alea`) décrivent les SOURCES ingérées dans
# `spatial_layers` (page Couverture) et n'existent PAS dans `parcel_flags`. FIX-NU3-2 avait mappé par
# erreur `risques → ['ppr','georisque_alea']` → le filtre carte renvoyait 0 parcelle sur toute l'île
# (le token réel de la couche cascade « risques » est `risques`). Doit rester le miroir EXACT du client
# `frontend/src/lib/filters.FLAG_GROUPES`.
PARCEL_FLAG_GROUPES: dict[str, list[str]] = {
    "risques": ["risques"],
}

def _journaliser_heal_echec(module: str, exc: Exception) -> None:
    """FIX-GB-011 — journalise un échec de heal de schéma dans event_log (kind `systeme`, compte NULL =
    visible admin/pilote, jamais aux clients). Best-effort : si event_log lui-même est indisponible, on
    n'aggrave pas le boot — l'échec reste dans les logs applicatifs et exposé par /readyz."""
    try:
        from .events import creer_notification
        with session_scope() as _s:
            creer_notification(_s, kind="systeme", compte_id=None, source="schema-heal",
                               titre=f"Heal schéma échoué : module « {module} »",
                               detail=(f"{type(exc).__name__}: {exc}")[:280],
                               lien="/readyz", dedup=f"heal:echec:{module}", permanent=True)
            _s.commit()
    except Exception:  # noqa: BLE001 — journalisation best-effort, ne doit jamais casser le boot
        pass


def _run_heal_steps(steps, on_echec=None, essais: int = 3, pause_s: float = 2.0,
                    on_retry=None) -> list[dict]:
    """FIX-GB-011 — exécute chaque step de heal `(nom, fn)` EN ISOLATION : l'échec d'un step n'arrête
    PLUS les suivants (avant, une exception cassait toute la boucle → cascade GB-011). Retourne la liste
    des échecs `[{module, error}]`. `on_echec(nom, exc)` est appelé à chaque échec DÉFINITIF (log + journal).

    REMISE-1 (Lot A) — chaque step est en outre RÉESSAYÉ `essais` fois (défaut 3 = 1 + 2 nouveaux essais)
    sur un conflit de VERROU (`OperationalError` : lock_timeout dépassé, deadlock), espacés de `pause_s`.
    Le DDL de heal est idempotent (`IF NOT EXISTS` / `ADD COLUMN IF NOT EXISTS`) → un réessai est sûr et
    ne persiste rien de partiel (chaque `engine.begin()` rollback sur exception). Avant, une simple
    collision passagère avec un lecteur concurrent (le job de réchauffage de l'étape 6 du déploiement)
    devenait un `heal_failed` DÉFINITIF → `readyz` 503 figé (incident DEPLOY-1028b). On ne réessaie QUE
    les erreurs de verrou ; une vraie erreur de schéma échoue tout de suite (inutile d'attendre). Couplé
    au `lock_timeout` court posé sur le moteur de heal dédié (cf. `_lifespan`), chaque essai échoue VITE
    au lieu de rester bloqué. `on_retry(nom, tentative, exc)` est notifié à chaque nouvelle tentative."""
    import time as _t

    from sqlalchemy.exc import OperationalError
    failures: list[dict] = []
    for name, fn in steps:
        derniere: Exception | None = None
        for tentative in range(essais):
            try:
                fn()
                derniere = None
                break
            except OperationalError as exc:  # conflit de verrou / deadlock → on réessaie
                derniere = exc
                if tentative == essais - 1:
                    break
                if on_retry is not None:
                    try:
                        on_retry(name, tentative + 1, exc)
                    except Exception:  # noqa: BLE001 — log best-effort
                        pass
                _t.sleep(pause_s)
            except Exception as exc:  # noqa: BLE001 — erreur NON-verrou : échec immédiat (pas de retry)
                derniere = exc
                break
        if derniere is not None:
            failures.append({"module": name, "error": f"{type(derniere).__name__}: {derniere}"})
            if on_echec is not None:
                try:
                    on_echec(name, derniere)
                except Exception:  # noqa: BLE001 — log/journal best-effort
                    pass
    return failures


#: VITESSE-2 (Lot 4) — témoins de réchauffage par défaut (surchargés par LABUSE_WARM_IDUS).
_WARM_IDUS_DEFAUT = ("97410000AE1369", "97415000BY0083", "97411000BZ1065")


#: VITESSE-3 (NU-C-003) — verrou consultatif dédié au préchauffage du contexte commune : un seul
#: worker recalcule les 24 fiches périmées (évite le double calcul par les 2 workers uvicorn).
_WARM_CONTEXTE_LOCK = 0x1ABE5C03


def _prechauffer_stripe(log) -> None:
    """VITESSE-3 (NU-F-005) — remplit le cache Stripe HORS requête, au boot : quand l'admin ouvre
    Pilotage, `apercu_affichage` sert un cache chaud (identique à l'avant), jamais 88 s d'attente."""
    try:
        from ..stripe_lecture import apercu, cle_restreinte
        if cle_restreinte():
            apercu(force=True)
            log.info("réchauffage : aperçu Stripe chaud (hors requête)")
    except Exception as e:  # noqa: BLE001 — jamais bloquant
        log.warning("réchauffage Stripe impossible : %s", e)


def _prechauffer_contexte_communes(log) -> None:
    """VITESSE-3 (NU-C-003) — (re)calcule le contexte des communes dont la clé de fraîcheur est
    PÉRIMÉE (après un déploiement, le code change → les 24 le sont) pour que le 1ᵉʳ client ne paie
    plus 6–18 s. Un seul worker (verrou consultatif). Par commune (session + commit isolés)."""
    from ..db import engine, session_scope
    from ..fraicheur_caches import empreinte_attendue
    lk = engine().connect()
    try:
        if not lk.execute(text("SELECT pg_try_advisory_lock(:k)"),
                          {"k": _WARM_CONTEXTE_LOCK}).scalar():
            return   # un autre worker s'en charge déjà
        try:
            with session_scope() as db:
                _ensure_contexte_cache(db)
                attendue = empreinte_attendue(db)
                communes = [r[0] for r in db.execute(text(
                    "SELECT DISTINCT commune FROM parcels WHERE commune IS NOT NULL "
                    "ORDER BY commune")).all()]
                deja = {r[0]: r[1] for r in db.execute(text(
                    "SELECT commune, cle_fraicheur FROM commune_contexte_cache")).all()}
            perimes = [c for c in communes if deja.get(c) != attendue]
            t0, ok = time.monotonic(), 0
            for c in perimes:
                try:
                    with session_scope() as db:
                        rafraichir_contexte_cache(db, c)   # upsert + commit (point d'écriture unique)
                    ok += 1
                except Exception as e:  # noqa: BLE001 — une commune ratée n'arrête pas le lot
                    log.warning("réchauffage contexte %s impossible : %s", c, e)
            log.info("réchauffage : contexte %s/%s communes (re)calculées en %.1fs",
                     ok, len(perimes), time.monotonic() - t0)
        finally:
            lk.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": _WARM_CONTEXTE_LOCK})
            lk.commit()
    except Exception as e:  # noqa: BLE001 — jamais bloquant
        log.warning("réchauffage contexte communes impossible : %s", e)
    finally:
        lk.close()


def _rechauffer_worker() -> None:
    """VITESSE-2 (Lot 4) + VITESSE-3 — réchauffe CE worker après un (re)démarrage : indicateurs
    partagés `raw_rows`, fiches TÉMOINS (→ `_FICHE_CACHE`), mémos d'outils (Sources NU-F-006,
    Successions NU-D-018), aperçu Stripe (NU-F-005) et contexte des 24 communes (NU-C-003). But :
    le 1ᵉʳ client ne paie plus l'amorçage à froid. Thread DÉMON (ne bloque JAMAIS le boot),
    best-effort, journalisé (logger labuse.rechauffage)."""
    import logging as _lg
    log = _lg.getLogger("labuse.rechauffage")
    try:
        from ..db import session_scope
        t0 = time.monotonic()
        with session_scope() as db:
            # COUVERTURE-24 — le registre de couverture d'abord : la fiche le lit (phrases d'absence) ; à froid
            # il coûte jusqu'à ~1 min sous charge (01/12/2026). Ensuite il se rafraîchit en arrière-plan.
            try:
                from .. import couverture as _cv_warm
                t_cv = time.monotonic()
                n_cv = _cv_warm.rafraichir(db)
                log.info("réchauffage : registre de couverture (%s familles) en %.1fs", n_cv, time.monotonic() - t_cv)
            except Exception as e:  # noqa: BLE001 — jamais bloquant
                db.rollback()
                log.warning("réchauffage couverture impossible : %s", e)
            try:
                from .comparateur import raw_rows
                n = len(raw_rows(db))   # L1 depuis le cache partagé DB (ou calcule+persiste si vide)
                log.info("réchauffage : indicateurs partagés (%s communes) chauds", n)
            except Exception as e:  # noqa: BLE001 — jamais bloquant
                log.warning("réchauffage raw_rows impossible : %s", e)
            idus = [x.strip() for x in os.environ.get(
                "LABUSE_WARM_IDUS", ",".join(_WARM_IDUS_DEFAUT)).split(",") if x.strip()]
            run = runs.current()
            ok = 0
            for idu in idus:
                try:
                    _fiche_servie(db, idu, run)   # → _FICHE_CACHE (fiche témoin chaude)
                    ok += 1
                except Exception as e:  # noqa: BLE001 — une fiche ratée n'arrête pas le réchauffage
                    log.warning("réchauffage fiche %s impossible : %s", idu, e)
            log.info("réchauffage worker : %s/%s fiches témoins chaudes en %.1fs",
                     ok, len(idus), time.monotonic() - t0)
            # VITESSE-3 — réchauffe les caches coûteux des outils : /sources chauffe
            # fraicheur.etat_sources + noms_vides_caches (NU-F-006) ; successions remplit
            # _SUCCESSIONS_MEMO par clé de fraîcheur (NU-D-018). Même fonction que l'endpoint.
            try:
                list_sources(db)
                log.info("réchauffage : caches Sources chauds (NU-F-006)")
            except Exception as e:  # noqa: BLE001
                log.warning("réchauffage Sources impossible : %s", e)
            try:
                # PDF-RETOUCHES-1 (n° 30) — classement île + 1re page chauds, puis VEILLE de fond : la clé
                # porte le jour, donc sans veille tout redevenait froid après minuit (≈ 45 s au 1er client).
                from ..cache_partage import calculs_executes as _cx
                from .modules import rechauffer_successions, veille_successions
                t_s, n_avant = time.monotonic(), _cx["n"]
                rechauffer_successions(db)
                log.info("réchauffage : Successions chaud en %.1fs (%s) (NU-D-018)", time.monotonic() - t_s,
                         "calculé par ce worker" if _cx["n"] > n_avant else "relu du calcul partagé")
                _veille_s = float(os.environ.get("LABUSE_SUCCESSIONS_VEILLE_S", "600") or 0)
                if _veille_s > 0:
                    import threading as _th_s
                    _th_s.Thread(target=veille_successions, args=(log, _veille_s),
                                 name="veille-successions", daemon=True).start()
            except Exception as e:  # noqa: BLE001
                db.rollback()
                log.warning("réchauffage Successions impossible : %s", e)
    except Exception as e:  # noqa: BLE001 — le réchauffage ne doit jamais faire tomber le worker
        log.warning("réchauffage worker impossible : %s", e)
    # Stripe (hors requête) : session dédiée, best-effort.
    _prechauffer_stripe(log)
    # POST-DEPLOY-1 — le tableau de bord Pilotage (agrège ~13 lectures, 5–7 s à froid) est pré-calculé
    # pour que le premier admin tape déjà chaud (< 1 s). Placé AVANT le contexte des 24 communes (lent,
    # ~12 min) dont le Pilotage ne dépend pas, pour ne pas en retarder le réchauffage. Best-effort.
    try:
        from .dashboard import _pilotage_rafraichir
        t1 = time.monotonic()
        _pilotage_rafraichir()
        log.info("réchauffage : Pilotage chaud en %.1fs", time.monotonic() - t1)
    except Exception as e:  # noqa: BLE001
        log.warning("réchauffage Pilotage impossible : %s", e)
    # Contexte des 24 communes (NU-C-003) : session dédiée, best-effort (le plus lent, en dernier).
    _prechauffer_contexte_communes(log)


#: AUTONOMIE-2 — nombre de steps du heal PRÉ-SERVICE (17 de base + 1 FK commune, cf. `pose_fk`), affiché
#: par la tuile « santé serveur » quand le worker saute le heal (LABUSE_SKIP_BOOT_HEAL=1). À garder EN
#: PHASE avec le tuple `_heal_steps` de `_executer_heal_schema`.
_NB_HEAL_STEPS = 18


def _executer_heal_schema(log, pose_fk: bool = False) -> dict:
    """AUTONOMIE-2 — LE heal de schéma, EXTRAIT du lifespan pour être jouable EN SÉRIE, UNE fois,
    AVANT l'ouverture du port (CLI `labuse schema-heal`, posée en `ExecStartPre` systemd).

    `pose_fk` (fix V4a) : pose+valide les clés étrangères de maille commune. UNIQUEMENT au
    PRÉ-SERVICE (CLI `schema-heal` → `pose_fk=True`), JAMAIS dans le heal de boot du worker ni en
    test (`pose_fk=False`) : poser cette FK ajoute une contrainte qui REJETTE l'entrée de communes
    hors référentiel — correct en prod, mais les fixtures de test insèrent des communes fictives
    (97499) ; la poser au boot cassait la base de test. C'est une opération de DÉPLOIEMENT (jadis
    `init-db` seul), pas de démarrage.

    Pourquoi : le heal tournait DANS CHAQUE worker uvicorn pendant que le service démarrait. Son
    `ALTER TABLE event_log ADD COLUMN IF NOT EXISTS …` (no-op quand la colonne existe, mais qui
    exige quand même un verrou ACCESS EXCLUSIVE) percutait les écritures `event_log` concurrentes
    du réchauffage/des sondes → `lock_timeout` → `heal_failed` → `/readyz` 503 FIGÉ sur ce worker
    (récurrence DEPLOY-1028b / DEPLOY-FINAL / DEPLOY-AUTONOMIE). Joué AVANT le port, en série, sans
    trafic : aucune contention → le heal aboutit, et les workers ne touchent plus au schéma pendant
    le service (cf. `LABUSE_SKIP_BOOT_HEAL` dans `_lifespan`). Rend le dict d'état (ok/failures/total).

    Réutilisé tel quel par le lifespan en dev/test (flag absent) : comportement inchangé localement."""
    from ..db import engine as _engine
    from ..db import make_engine as _make_engine
    from sqlalchemy import event as _sa_event
    from sqlalchemy.orm import sessionmaker as _sessionmaker
    # M6-A5 : la remédiation de schéma est sérialisée entre workers par un VERROU CONSULTATIF Postgres
    # (sans effet quand le heal est joué seul en pré-service — il prend le verrou pour lui).
    _SCHEMA_LOCK = 0x1ABE5C
    _lock_conn = None
    try:
        _lock_conn = _engine().connect()
        _lock_conn.execute(text("SELECT pg_advisory_lock(:k)"), {"k": _SCHEMA_LOCK})
        _lock_conn.commit()
        # REMISE-1 + NU4-FIX-1 (E/R6) — moteur de heal dédié à `lock_timeout` COURT, construit AVANT
        # tout DDL de boot. Même `models.ensure_schema` (ses `ALTER … ADD COLUMN IF NOT EXISTS` sur
        # event_log/parcels/sirene…, no-op mais ACCESS EXCLUSIVE) passe désormais par lui : un ALTER qui
        # percute un lecteur échoue en 5 s (puis retry du heal), au lieu de convoyer-bloquer les lectures
        # en local. En prod ce heal tourne de toute façon AVANT le port (SKIP_BOOT_HEAL + pré-service).
        _heal_eng = _make_engine()

        @_sa_event.listens_for(_heal_eng, "connect")
        def _heal_lock_timeout(_dbapi_conn, _rec):  # noqa: ANN001 — signature imposée par SQLAlchemy
            # DÉFAUT = 5 s (fail-fast, prod/local inchangé). Surcharge LOCALE via LABUSE_HEAL_LOCK_TIMEOUT
            # (ex. relancer_local.sh pose « 120s ») : sur une base chargée par un FLUX de lectures courtes
            # sans fenêtre libre, 5 s ne grappille jamais l'ACCESS EXCLUSIVE ; un délai long fait que l'ALTER/
            # CREATE VIEW se met EN FILE et l'obtient quand les lectures EN COURS finissent. Jamais touché en
            # prod (variable absente → 5 s). Validé `^\d+\s*(ms|s)?$` pour ne pas injecter dans le SET.
            import re as _re
            _lt = os.environ.get("LABUSE_HEAL_LOCK_TIMEOUT", "5s").strip()
            if not _re.fullmatch(r"\d+\s*(ms|s|min)?", _lt):
                _lt = "5s"
            _cur = _dbapi_conn.cursor()
            try:
                _cur.execute(f"SET lock_timeout = '{_lt}'")
            finally:
                _cur.close()

        models.ensure_schema(_heal_eng)
        from .courrier import ensure_tables as _courrier_ens
        from .events import ensure_tables as _events_ens
        from .ia import ensure_tables as _ia_ens
        from .modules import ensure_tables as _modules_ens
        from .partners import ensure_tables as _partners_ens
        from .projets import ensure_tables as _projets_ens
        from .protection import ensure_tables as _protection_ens
        from .crm_columns import ensure_tables as _crm_columns_ens
        from ..copilote_v2.veilles import ensure_tables as _veilles_ens
        from ..copilote_v2.historique import ensure_tables as _copv2_hist_ens
        from ..copilote_v2.telemetrie import ensure_tables as _copv2_tel_ens
        from ..comptes import ensure_tables as _comptes_ens
        from .tenant import ensure_scoping as _scoping_ens
        from .dashboard import ensure_tables as _dashboard_ens
        from ..pige.tables import ensure_tables as _pige_ens
        from ..promo.tables import ensure_tables as _promo_ens
        from .recherche import ensure_index as _recherche_ens
        from ..registre.remplissage import ensure_perf_indexes as _remplissage_perf_ens
        # REMISE-1 (Lot A) — toutes les étapes de heal passent par le moteur dédié `_heal_eng`
        # (lock_timeout 5 s, construit plus haut) : un ALTER qui percute un verrou concurrent échoue
        # en 5 s (puis retry) au lieu de bloquer les lectures.
        _heal_sess = _sessionmaker(bind=_heal_eng, expire_on_commit=False, future=True)

        @contextmanager
        def _heal_scope():
            _s = _heal_sess()
            try:
                yield _s
                _s.commit()
            except Exception:
                _s.rollback()
                raise
            finally:
                _s.close()

        def _zone_ens():
            with _heal_scope() as _s:
                from ..ingestion.sirene_etablissements import ensure_tables as _se_ens
                from ..ingestion.mobpro import ensure_tables as _mo_ens
                from ..zone import ensure_tables as _iso_ens
                _se_ens(_s); _mo_ens(_s); _iso_ens(_s)

        def _heal_comptes_scoping():
            with _heal_scope() as _s:
                _comptes_ens(_s)
                _scoping_ens(_s)

        # AUTONOMIE-2 (fix V4a) — les clés étrangères de maille commune (référentiel des 24) n'étaient
        # posées QUE par `labuse init-db` (jamais au déploiement) : en prod 21 tables sans FK → V4a
        # cassé. Posées ICI (heal pré-service, en série, sans contention) : `ADD CONSTRAINT NOT VALID`
        # (verrou bref) puis `VALIDATE CONSTRAINT`. Idempotent (saute les contraintes déjà là).
        def _referentiel_fk():
            with _heal_scope() as _s:
                from ..referentiel_communes import poser_fks
                poser_fks(_s)

        _heal_steps = (
            ("modules", lambda: _modules_ens(_heal_eng)),
            ("ia", lambda: _ia_ens(_heal_eng)),
            ("events", lambda: _events_ens(_heal_eng)),
            ("partners", lambda: _partners_ens(_heal_eng)),
            ("projets", lambda: _projets_ens(_heal_eng)),
            ("protection", lambda: _protection_ens(_heal_eng)),
            ("courrier", lambda: _courrier_ens(_heal_eng)),
            ("comptes+scoping", _heal_comptes_scoping),
            ("crm_columns", lambda: _crm_columns_ens(_heal_eng)),
            ("veilles", lambda: _veilles_ens(_heal_eng)),
            ("copilote_v2", lambda: (_copv2_hist_ens(_heal_eng), _copv2_tel_ens(_heal_eng))),
            ("dashboard", lambda: _dashboard_ens(_heal_eng)),
            ("pige", lambda: _pige_ens(_heal_eng)),
            ("promo", lambda: _promo_ens(_heal_eng)),
            ("zone", lambda: _zone_ens()),
            ("recherche", lambda: _recherche_ens(_heal_eng)),
            ("fiche_perf_index", lambda: _remplissage_perf_ens(_heal_eng)),
            # FICHE-20-FIX-1 E16 — tables lues par la fiche, créées ICI (au démarrage), plus à chaque fiche.
            ("fiche_cache", lambda: _heal_ddl(_heal_eng, _FICHE_CACHE_DB_DDL)),
            ("plu_veille_etat", lambda: _heal_plu_veille(_heal_eng)),
        )
        if pose_fk:   # fix V4a — pré-service uniquement (jamais au boot worker/test, cf. docstring)
            _heal_steps += (("referentiel_communes_fk", _referentiel_fk),)

        def _on_echec(_mod, _mexc):
            log.error("heal schéma — module « %s » a ÉCHOUÉ (après réessais) : %s", _mod, _mexc)
            _journaliser_heal_echec(_mod, _mexc)

        def _on_retry(_mod, _tent, _mexc):
            log.warning("heal schéma — module « %s » : conflit de verrou (essai %s), "
                        "nouvelle tentative dans 2 s… (%s)", _mod, _tent, type(_mexc).__name__)

        try:
            _heal_failures = _run_heal_steps(_heal_steps, on_echec=_on_echec, on_retry=_on_retry)
        finally:
            _heal_eng.dispose()   # moteur de heal jeté : son lock_timeout ne fuit pas vers le service
        return {"ok": not _heal_failures, "failures": _heal_failures, "total": len(_heal_steps)}
    except Exception as exc:  # noqa: BLE001 — verrou/ensure_schema KO : l'app doit démarrer ; /readyz dira la vérité
        return {"ok": False, "total": 0, "failures": [
            {"module": "verrou/ensure_schema", "error": f"{type(exc).__name__}: {exc}"}]}
    finally:
        if _lock_conn is not None:
            try:
                _lock_conn.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": _SCHEMA_LOCK})
                _lock_conn.commit()
            except Exception:  # noqa: BLE001 — le verrou tombe de toute façon à la fermeture de session
                pass
            _lock_conn.close()


@asynccontextmanager
async def _lifespan(app: FastAPI):
    """Auto-réconciliation LÉGÈRE du schéma au démarrage (recyclage d'environnement).

    Répare en quelques secondes : tables, colonnes critiques (geom_2975, prospection),
    triggers, index, cache enrichment. NE lance JAMAIS d'ingestion ni de backfill lourd
    (cf. models.ensure_schema). Best-effort : si la DB est injoignable, l'app démarre
    quand même (l'état est exposé par /readyz, jamais masqué)."""
    import logging

    # uvicorn ne configure pas le logger racine : sans ce basicConfig, les événements INFO
    # de LA BUSE (démarrage, connexions réussies) seraient invisibles. No-op si déjà configuré.
    logging.basicConfig(level=logging.INFO, format="%(levelname)s:     %(name)s — %(message)s")
    log = logging.getLogger("labuse")
    # AUTONOMIE-2 — LE HEAL DE SCHÉMA NE TOURNE PLUS PENDANT LE SERVICE. En prod (`LABUSE_SKIP_BOOT_HEAL=1`
    # posé par le unit systemd), il est joué AVANT l'ouverture du port, EN SÉRIE, par `ExecStartPre`
    # (`labuse schema-heal`) : plus aucun `ALTER event_log …` concurrent du réchauffage/des sondes, donc
    # fin de la récurrence `/readyz` 503 (DEPLOY-1028b / DEPLOY-FINAL / DEPLOY-AUTONOMIE). Un échec
    # pré-service fait échouer `ExecStartPre` → le service NE démarre PAS (heal raté = BRUYANT, jamais un
    # 503 silencieux) ; quand on arrive ici, le schéma est donc forcément sain. En dev/test (flag absent)
    # on garde le heal au boot du worker — aucune contention locale, comportement inchangé.
    if os.environ.get("LABUSE_SKIP_BOOT_HEAL") == "1":
        app.state.schema_heal = {"ok": True, "pre_service": True, "failures": [], "total": _NB_HEAL_STEPS}
        log.info("heal schéma : joué AVANT le port (ExecStartPre `labuse schema-heal`) — worker ne touche pas au schéma")
    else:
        app.state.schema_heal = _executer_heal_schema(log)
    # RV2-V1 — vérif AU DÉMARRAGE du répertoire de captures Radar (écriture). Pas un crash (l'app
    # doit démarrer) : log.error BRUYANT + état exposé à l'admin (radar_check) pour que le défaut se
    # sache AVANT le premier dépôt. En prod le répertoire vit hors de l'app ; s'il manque et que
    # l'utilisateur `labuse` ne peut pas le créer, la procédure serveur est dans docs/PIGE/EXPLOITATION.md.
    try:
        from ..pige.tables import captures_dir_writable as _cap_w
        _cap_ok, _cap_detail = _cap_w()
    except Exception as _cap_exc:  # noqa: BLE001 — la vérif ne doit jamais empêcher le démarrage
        _cap_ok, _cap_detail = False, f"vérif impossible ({_cap_exc})"
    app.state.pige_captures = {"ok": _cap_ok, "detail": _cap_detail}
    if not _cap_ok:
        log.error("RADAR — répertoire de captures INACCESSIBLE EN ÉCRITURE : %s. Le dépôt de captures "
                  "ÉCHOUERA en ligne — créer/chown le répertoire (voir docs/PIGE/EXPLOITATION.md § captures).",
                  _cap_detail)

    from . import auth
    s = config.get_settings()
    _heal = app.state.schema_heal
    _heal_txt = ("ok" if isinstance(_heal, dict) and _heal.get("ok")
                 else "ÉCHEC(" + ",".join(f["module"] for f in _heal.get("failures", [])) + ")"
                 if isinstance(_heal, dict) else str(_heal))
    log.info("LA BUSE démarrée · env=%s · auth=%s · schéma=%s",
             s.env,
             "active" if auth.enabled() else "désactivée (local)",
             _heal_txt)
    if auth.enabled() and not auth.configured():
        log.error("env=%s sans LABUSE_AUTH_PASSWORD : routes métier en 503 (fail-closed) "
                  "jusqu'à configuration.", s.env)
    # Fail-closed (P0-3) : hors 'local', LABUSE_SECRET_KEY est OBLIGATOIRE (sinon jeton de
    # paiement forgeable). Absente en prod/pilote → on refuse de démarrer, message clair.
    auth.exiger_secret_prod()
    # M149 L2 (audit M148 F4) : garde SYMÉTRIQUE — une clé de signature posée en env='local' trahit
    # un déploiement laissé en dev (auth désactivée = routes ouvertes). Boot refusé, pas ouvert.
    auth.exiger_env_deploiement()
    # PRE-DEPLOY-1 (lot A) : LABUSE_DEV_MODE=1 hors 'local' désactiverait tout l'anti-scraping sur
    # une machine publique. Boot refusé (le banc nocturne tourne en-process, sans ce flag).
    auth.exiger_pas_de_dev_mode_deploiement()
    if not s.secret_key:  # ici forcément 'local' : clé éphémère (sessions perdues au reboot)
        log.warning("LABUSE_SECRET_KEY absente (env=local) : clé de session éphémère "
                    "(les sessions ne survivront pas à un redémarrage).")
    # M-B : garde de CÂBLAGE scoring — BLOQUANTE au boot (statique, sans base, ~0 ms). Un câblage
    # incohérent (couche YAML sans implémentation ou l'inverse, sévérité inconnue, bonus_key absente
    # de la config) ne doit PAS servir. Fail-closed, comme exiger_secret_prod ci-dessus. La part DB
    # (kinds spatiaux, ~1,2 s) est déléguée au RUN de scoring, pas au boot.
    from ..cascade.cablage import check_cablage_scoring
    check_cablage_scoring()
    # VITESSE-2 (Lot 4) — RÉCHAUFFAGE de CE worker (détaché, ne bloque pas le boot). Chaque worker
    # (re)démarré charge lui-même ses caches à froid → le 1ᵉʳ client ne paie plus l'amorçage. Désactivé
    # sous pytest et en env=local par défaut (LABUSE_WARM_ON_BOOT=1 pour forcer, =0 pour couper).
    _warm = os.environ.get("LABUSE_WARM_ON_BOOT")
    if not os.environ.get("PYTEST_CURRENT_TEST") and (_warm == "1" or (_warm is None and s.env != "local")):
        import threading as _th
        _th.Thread(target=_rechauffer_worker, name="rechauffage", daemon=True).start()
    yield


app = FastAPI(
    title="LABUSE — radar foncier",
    version="0.1.0",
    description="La donnée publique ne suffit pas. LABUSE l'interprète. "
                "Pré-analyse — constructibilité/propriété/rentabilité jamais garanties.",
    lifespan=_lifespan,
)
# CORS par environnement : tout-venant utile en LOCAL (dev) seulement. En pilote/production,
# le front est servi par la même origine → aucun CORS requis, sauf LABUSE_PUBLIC_URL explicite.
_cors_origins = (["*"] if config.get_settings().env == "local"
                 else ([config.get_settings().public_url] if config.get_settings().public_url else []))
app.add_middleware(
    CORSMiddleware, allow_origins=_cors_origins, allow_methods=["*"], allow_headers=["*"],
)
# Compression gzip : les couches carte (/map/*.geojson) pèsent 20-30 Mo non compressées et
# échouaient à travers les tunnels d'aperçu distants ; gzip les divise par ~9 (charge fiable).
# N'affecte NI la DB NI le scoring NI les verdicts — uniquement le transport.
app.add_middleware(GZipMiddleware, minimum_size=1024)


#: CORRECTION-4 — routes à IDU EXEMPTÉES de la garde « parcelle introuvable » (nommées une par une) :
#: elles prennent un IDU qui n'est pas forcément une parcelle du cadastre ingéré, ou gèrent l'absence
#: elles-mêmes avec un sens métier propre.
GARDE_IDU_EXEMPTEES: dict[str, str] = {}
_ROUTES_IDU: list | None = None


def routes_a_idu() -> list:
    """Les routes FastAPI qui prennent un `idu` (chemin ou requête), hors exemptions nommées."""
    global _ROUTES_IDU
    if _ROUTES_IDU is None:
        from fastapi.routing import APIRoute
        out = []
        for r in app.routes:
            if not isinstance(r, APIRoute) or r.path in GARDE_IDU_EXEMPTEES:
                continue
            path = any(p.name == "idu" for p in r.dependant.path_params)
            query = any(p.name == "idu" for p in r.dependant.query_params)
            if path or query:
                out.append((r, path, query))
        _ROUTES_IDU = out
    return _ROUTES_IDU


def _etat_parcelle_requete(idu: str) -> str | None:
    """Verdict d'existence pour la garde. La session suit la MÊME source que les routes (surcharge de
    `get_db` si posée). Une panne de base n'est PAS un verdict : None → la route répond elle-même
    (503 « service chargé », jamais un faux « introuvable »)."""
    from ..parcelle_existe import etat_parcelle
    try:
        prov = app.dependency_overrides.get(get_db)
        if prov is not None:
            db = prov()
            db = next(db) if hasattr(db, "__next__") else db
            return etat_parcelle(db, idu)
        with session_scope() as s:
            return etat_parcelle(s, idu)
    except Exception:  # noqa: BLE001 — panne : la route décide (503), pas la garde
        return None


@app.middleware("http")
async def _garde_parcelle_introuvable(request, call_next):
    """CORRECTION-4 — UNE garde pour TOUTES les routes à IDU (`parcelle_existe.exiger_parcelle`) :
    une référence absente du cadastre → 404 `parcelle_inconnue`, mal formée → 422
    `reference_mal_formee`, AVANT tout calcul (plus de « 0 permis », de PDF Gabarit ou de lettre pour
    97411000ZZ9999). Une parcelle réelle passe sans aucun changement ; une parcelle DISPARUE passe aussi
    (chaque route la refuse déjà à sa façon, B-F1)."""
    # FIX-422 — la garde juge la route que le routeur SERT vraiment (la 1re qui correspond en entier,
    # dans l'ordre de déclaration), pas la 1re route à IDU dont le motif colle : sinon `/parcels/at`
    # (route fixe, déclarée avant) était pris pour `/parcels/{idu}` avec idu="at" → 422.
    from starlette.routing import Match
    idu = None
    a_idu = {id(r): (path, query) for r, path, query in routes_a_idu()}
    for r in app.router.routes:
        match, child = r.matches(request.scope)
        if match != Match.FULL:
            continue
        if id(r) in a_idu:
            path, query = a_idu[id(r)]
            idu = child.get("path_params", {}).get("idu") if path else None
            if idu is None and query:
                idu = request.query_params.get("idu")
        break
    if idu:
        etat = await run_in_threadpool(_etat_parcelle_requete, idu)
        if etat in ("inconnue", "mal_formee"):
            from fastapi.responses import JSONResponse
            from ..parcelle_existe import erreur
            e = erreur(etat, idu)
            return JSONResponse({"detail": e.detail}, status_code=e.status_code)
    return await call_next(request)


@app.middleware("http")
async def _security_headers(request, call_next):
    """AUDIT PAIEMENT · LEX-D — en-têtes de sécurité de base sur CHAQUE réponse (défense en
    profondeur : le Caddy prod en pose déjà, l'app les garantit aussi en local/QA)."""
    resp = await call_next(request)
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("X-Frame-Options", "DENY")
    resp.headers.setdefault("Referrer-Policy", "same-origin")
    # NU4-FIX-1 (A/m4) — deux durcissements manquants signalés par l'audit : Permissions-Policy
    # (coupe l'accès aux API navigateur sensibles que l'app n'utilise pas) et COOP (isole le
    # contexte de navigation des fenêtres ouvertes). Pas de COEP (casserait les tuiles cross-origin).
    resp.headers.setdefault("Permissions-Policy",
                            "geolocation=(), microphone=(), camera=(), payment=(), usb=()")
    resp.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
    # REVUE · R4 — Content-Security-Policy RAISONNABLE (le front est servi same-origin ; seules
    # sources externes RÉELLES : tuiles IGN data.geopf.fr et MNT 3D S3 terrarium en img/connect ;
    # maplibre crée ses workers via blob:). CORRECTIFS-1 C7 : polices auto-hébergées (@fontsource),
    # plus de Google Fonts. script-src 'self' suffit
    # (bundle local, zéro script inline) ; style-src autorise l'inline (styles React/maplibre au
    # runtime + pages serveur onboarding/pack) ; img-src data:/blob: pour les logos & photos base64.
    resp.headers.setdefault("Content-Security-Policy",
        "default-src 'self'; "
        "script-src 'self'; "
        # CORRECTIFS-1 C7 — polices auto-hébergées (@fontsource) : plus de domaines Google Fonts.
        "style-src 'self' 'unsafe-inline'; "
        "font-src 'self' data:; "
        "img-src 'self' data: blob: https://data.geopf.fr https://s3.amazonaws.com; "
        "connect-src 'self' https://data.geopf.fr https://s3.amazonaws.com; "
        "worker-src 'self' blob:; "
        # Street View (iframe Google) abandonné → plus aucun iframe tiers : frame-src reste 'self'
        # via default-src (toute tentative d'iframe externe est bloquée).
        "frame-ancestors 'none'; base-uri 'self'; object-src 'none'")
    # P1 : HSTS quand la requête est en HTTPS (derrière Caddy, uvicorn --proxy-headers lit
    # X-Forwarded-Proto). JAMAIS en clair : un HSTS posé sur du http local bloquerait l'accès
    # http à localhost. Absent du Caddy prod / commenté dans nginx → l'app le garantit.
    if request.url.scheme == "https":
        resp.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    return resp


@app.middleware("http")
async def _fix_double_encoded_query(request, call_next):
    """Répare les query-strings DOUBLE-ENCODÉES par certains tunnels/proxys d'aperçu.

    Symptôme : le navigateur envoie `?commune=Le%20Tampon` (espace = %20), mais le tunnel
    ré-encode le « % » → le serveur reçoit `Le%2520Tampon` → décodé une fois en `Le%20Tampon`
    LITTÉRAL → ne matche aucune commune → réponses VIDES (carte/KPIs à 0) pour toute commune à
    espace/accent (Le Tampon, Le Port, L'Étang-Salé…). On enlève la couche d'encodage en trop.
    Transport uniquement : ne touche NI la DB NI le scoring NI les verdicts. Inerte si pas de
    double-encodage (déclenché seulement si « %25 » est présent dans la query-string)."""
    qs = request.scope.get("query_string", b"")
    if b"%25" in qs:
        # FIX-C5 (GB-035) — `unquote` (utf-8) peut produire des caractères non-latin-1 (emoji brut,
        # %F0%9F%98%80…) que `.encode("latin-1")` ne sait pas ré-encoder → UnicodeError → 500. On rend
        # la réparation INERTE dans ce cas (query laissée telle quelle → validation normale = 422/400),
        # jamais un 500. Comportement inchangé pour le double-encodage ASCII/latin-1 légitime.
        try:
            request.scope["query_string"] = unquote(qs.decode("latin-1")).encode("latin-1")
        except UnicodeError:
            pass
    return await call_next(request)


# Anti-scraping (mandat wave-adresses Lot 3) — enregistré AVANT _auth_guard donc exécuté
# APRÈS lui (Starlette : dernier enregistré = plus externe) : seuls les appels authentifiés
# consomment quotas et rate limit.
from .protection import garde_protection as _garde_protection  # noqa: E402

app.middleware("http")(_garde_protection)


def _est_chemin_admin(path: str) -> bool:
    """FIX-NU3-2 (H-D02) — vrai pour toute route d'administration, repérée par son SEGMENT d'URL
    `/admin` (dashboard `/admin/*`, ops `/admin/*`, promo `/admin/programmes/*`, courrier
    `/courrier/admin/*`, protection `/protection/admin*`). Segment exact : jamais un faux positif
    sur un mot contenant « admin » (aucune route métier n'a ce segment). Sert de fail-safe au gate."""
    return path == "/admin" or path.endswith("/admin") or "/admin/" in path


def _chemin_regularisation(path: str) -> bool:
    """FIX-NU3-2 (I-CPT-01) — chemins TOUJOURS ouverts même en lecture seule : régularisation du
    paiement (onboarding/Stripe/facturation), déconnexion, et lecture du propre statut (/moi).
    Tout le reste des écritures est refusé (402) tant que l'abonnement n'est pas réglé."""
    return path.startswith(("/onboarding", "/stripe", "/facturation", "/logout", "/login", "/moi"))


@app.middleware("http")
async def _auth_guard(request, call_next):
    """Garde d'authentification (cf. api/auth.py) — protège TOUTES les routes métier.

    Publiques : /healthz, /health, /readyz (détails réduits sans session), /login, /logout
    (+ /docs en local uniquement). Navigation sans session → redirection /login ;
    appel API sans session → 401 JSON ; hors local sans mot de passe configuré → 503 (fail-closed)."""
    from fastapi.responses import JSONResponse

    from . import auth

    path = request.url.path
    # AUDIT PAIEMENT · SEC-IDOR — résout le compte de la session et le pose sur request.state
    # (scope Starlette partagé jusqu'à l'endpoint) : la cloison multi-tenant s'applique partout.
    cookie = request.cookies.get(auth.COOKIE)
    # VITESSE-PROD-1 — session_info ouvre une session BDD SYNCHRONE : exécutée dans le THREADPOOL,
    # plus jamais sur l'event loop. Sur le loop, chaque requête authentifiée (cookie « u.… ») gelait
    # TOUT le worker le temps du lookup — et jusqu'à 30 s (QueuePool timeout) quand le pool était
    # saturé par une rafale de tuiles : plus AUCUNE réponse ne partait, même statique/publique
    # (mesuré en prod 06/10 : SVG statique servi en 229 s, /moi en 319 s). Même résultat, même
    # cookie, mêmes règles — seul le FIL d'exécution change.
    info = await run_in_threadpool(auth.session_info, cookie)
    request.state.compte_id = info["compte_id"] if info else None
    # QUOTA-FICHE — le rôle de la session (lu du MÊME lookup) est posé sur request.state pour que
    # la garde anti-scraping (protection.garde_protection, plus externe) exempte les admins du
    # quota de consultation SANS rouvrir une session BDD. None = pilote/public/local.
    request.state.role = info.get("role") if info else None
    # DASHBOARD-V1 · D1 — attribue le coût IA de la requête au compte (ledger ia_log) : le socle
    # IA lit ce ContextVar, jamais le cookie (direction de dépendance propre).
    from ..ai import core as _ia_core
    _ia_core.poser_compte(request.state.compte_id)
    if not auth.enabled() or auth.is_public(path):
        return await call_next(request)
    if info is not None:
        # FIX-NU3-2 (H-D02) — FAIL-SAFE ADMIN STRUCTUREL. Les ~95 routes admin portent chacune un
        # `exiger_admin()` EN LIGNE (couverture complète aujourd'hui) ; mais une seule ligne oubliée
        # rouvrirait une route admin. Les routeurs étant MIXTES (admin + public dans le même routeur),
        # une dépendance de routeur gaterait aussi le public. On ferme donc le trou ICI, par segment
        # d'URL : toute route au segment `/admin` exige le rôle admin, même si le handler l'oubliait.
        # Les gardes en ligne RESTENT (défense en profondeur) — ceci ne retire rien, il ajoute un filet.
        if _est_chemin_admin(path) and info.get("role") != "admin":
            return JSONResponse(status_code=403,
                                content={"detail": "Action réservée aux administrateurs LABUSE."})
        # FIX-NU3-2 (I-CPT-01 / H-M02 — décision Vic) — ACCÈS EN LECTURE SEULE après la grâce de 7 j
        # d'un compte en défaut de paiement : la LECTURE (GET/HEAD/OPTIONS) et la connexion restent
        # ouvertes, mais toute ÉCRITURE est refusée (402) — sauf les chemins de RÉGULARISATION et de
        # déconnexion. Le front lit `acces` via /moi et affiche la page/bandeau de régularisation.
        request.state.acces = info.get("acces", "complet")
        if (info.get("acces") == "lecture_seule"
                and request.method not in ("GET", "HEAD", "OPTIONS")
                and not _chemin_regularisation(path)):
            return JSONResponse(status_code=402, content={
                "detail": "Abonnement à régulariser — accès en lecture seule.",
                "acces": "lecture_seule"})
        return await call_next(request)
    if cookie and not cookie.startswith("u.") and await run_in_threadpool(auth.token_ok, cookie):
        return await call_next(request)   # session banc en-process (jeton signé) = admin de fait
    # RADAR-FIX-2 (serveur) — l'extension de capture s'authentifie par en-tête X-Radar-Token (pas de
    # session). On laisse passer SES 3 endpoints UNIQUEMENT si le jeton est valide (temps constant) ;
    # sans jeton / jeton faux → on tombe dans le 401 habituel ci-dessous. La route garde _exiger_radar.
    if path in auth.RADAR_TOKEN_PATHS and auth.radar_token_header_ok(request):
        return await call_next(request)
    if not auth.configured():
        return JSONResponse(status_code=503, content={
            "detail": "Authentification non configurée (LABUSE_AUTH_PASSWORD absent) — accès fermé."})
    if auth.wants_html(path):
        return RedirectResponse("/login", status_code=302)
    return JSONResponse(status_code=401, content={"detail": "Authentification requise."})


# VITESSE-PROD-1 — le plafond `statement_timeout` est posé par un ÉCOUTEUR after_begin, plus JAMAIS
# par un execute dans le corps d'`api_session`. L'execute au setup prenait une connexion du pool
# PENDANT la phase « dépendances » (jeton threadpool rendu ensuite), puis le handler devait RÉ-acquérir
# un jeton derrière les setups des autres requêtes : sous rafale (> ~48 tuiles simultanées), TOUS les
# jetons finissaient bloqués dans pool.connect() pendant que TOUTES les connexions étaient tenues par
# des requêtes en attente de jeton — attente circulaire dénouée par cohortes de TimeoutError 30 s
# (reproduit : piles faulthandler, 40/40 fils dans QueuePool._do_get ; en prod le 06/10 : 75 idle in
# transaction = 5 workers × pool 15, tués par idle_in_transaction_session_timeout à 10 min, 224
# QueuePool TimeoutError/6 h). L'écouteur s'exécute au PREMIER execute de CHAQUE transaction — même
# jeton, zéro connexion tenue sans jeton, et le plafond est REPOSÉ après un commit intermédiaire (ex.
# _tile_cache_put) alors qu'un SET LOCAL mourait au premier commit. `api_session` ne fait plus que
# MARQUER la session (`s.info`) ; l'écouteur applique. SOURCE UNIQUE du plafond (plus de SET ailleurs).
@sa_event.listens_for(Session, "after_begin")
def _poser_statement_timeout_api(session: Session, transaction, connection) -> None:
    if transaction.nested:  # SAVEPOINT : le plafond de la transaction externe s'applique déjà
        return
    ms = session.info.get("api_statement_timeout_ms")
    if ms:
        connection.exec_driver_sql(f"SET LOCAL statement_timeout = {int(ms)}")


@contextmanager
def api_session() -> Iterator[Session]:
    """Portée de session d'une requête API : `session_scope` (commit si OK, rollback sinon, close
    TOUJOURS dans un finally) + le MARQUAGE du plafond `statement_timeout` (appliqué par l'écouteur
    `_poser_statement_timeout_api` ci-dessus — source UNIQUE, VITESSE-PROD-1).

    SOURCE UNIQUE utilisée de DEUX façons : (1) par `get_db` (dépendance FastAPI `Depends`) pour les
    routes classiques ; (2) EN DIRECT (`with api_session() as db:`) par les routes de tuiles.
    TUILES-TX-1 — la dépendance `Depends(get_db)` DÉFÈRE sa fermeture (commit/close) à la finalisation
    APRÈS réponse ; à la déconnexion/annulation du client ce report est sauté, la transaction auto-
    ouverte par un simple SELECT reste « idle in transaction » sur une connexion du pool → en prod 45
    connexions bloquées jusqu'à saturer le pool (site figé). En ouvrant la session DANS le corps du
    handler de tuile, le `finally` de close s'exécute de façon synchrone quoi qu'il arrive (succès,
    erreur, client qui annule) — jamais plus de transaction en suspens sur la route des tuiles."""
    with session_scope() as s:
        # VITESSE-FIX-1 lot A — plafond « anti-emballement » posé UNIQUEMENT sur les requêtes de l'API,
        # jamais sur le moteur partagé : les batchs CLI (ingestion, scoring, résiduel), qui n'empruntent
        # pas cette dépendance, gardent leurs requêtes longues légitimes. 0 = désactivé. Réglable par
        # LABUSE_API_STATEMENT_TIMEOUT_MS. Posé dans `s.info`, appliqué par _poser_statement_timeout_api.
        _to = config.get_settings().api_statement_timeout_ms
        if _to and _to > 0:
            s.info["api_statement_timeout_ms"] = int(_to)
        yield s


def get_db() -> Iterator[Session]:
    with api_session() as s:
        yield s


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "produit": "LABUSE"}


@app.get("/healthz")
def healthz() -> dict:
    """Niveau 1 — le PROCESS répond. Zéro accès DB : ne dit RIEN de l'état des données
    (c'est /readyz et /demo-status qui le disent — ne jamais confondre)."""
    return {"status": "ok"}


@app.get("/config/run")
def config_run() -> dict:
    """ALGO-FIX-1 (point 4) — le RUN SERVI VIVANT, lu à la requête (runs.current()). Le front le
    fetch AU DÉMARRAGE et fixe sa constante `SOURCE` dessus, au lieu de la valeur FIGÉE au build
    (VITE_RUN_LABEL, config/served_run.txt lu par vite.config). Après une bascule, un simple
    rechargement suffit à servir le nouveau run — plus de `npm run build` obligatoire pour que le
    front cesse d'épingler l'ancien run via `?source=`. Zéro accès DB (runs.current lit le pointeur)."""
    return {"run": runs.current()}


@app.get("/version")
def version(request: Request) -> dict:
    """COCKPIT-1 (Lot A) — ÉTAT SERVI, lecture seule : la version (run) que cette app sert réellement et
    la date de sa mise en ligne. Sert au Tableau de bord LOCAL (le Mac interroge /version de l'app en
    ligne, serveur à serveur) à comparer le run servi en prod au run calculé localement — il n'y lit que
    `run`/`promu_le`.

    FIX-FINAL-1 (NU-F-031) — `env` (nom d'environnement) et `par` (qui a déployé) ne sont PLUS servis à
    tout le monde : ce sont des détails d'exploitation (pas des secrets, mais inutiles au public). Ils ne
    sortent qu'à un admin authentifié. Le cœur public (run/run_precedent/promu_le) est inchangé — le Mac
    ne lisant que run/promu_le n'est pas affecté."""
    from .. import config, manifeste
    m = manifeste.lire() or {}
    out = {"run": runs.current(),
           "run_precedent": runs.precedent(),
           "promu_le": m.get("promoted_at")}
    try:
        from .auth import exiger_admin
        exiger_admin(request)            # lève si non-admin → on ne révèle pas env/par
        out["par"] = m.get("par")
        out["env"] = config.get_settings().env
    except Exception:  # noqa: BLE001 — appel public (dont le Mac) : détails d'exploitation omis
        pass
    return out


@app.get("/vocabulaire/paliers")
def vocabulaire_paliers() -> dict:
    """FRONT-CHIFFRES-2 (F13/F29) — LA DA DES PALIERS servie depuis la source unique
    (scoring/tiers_client) : chaque palier → chip, libellé long, jeton DA (variable CSS) et ton du
    Badge. La pastille (Projets) et le badge (Outils) LISENT cette carte au lieu de coder la
    correspondance palier→couleur ; à la bascule q_v15 (bandes A/B/C/D) un seul endroit change.
    Zéro accès DB (constantes du vocabulaire). Le front résout d'abord tier→code (codePalier, même
    mapping, garanti par le test anti-dérive), puis lit la couleur/ton ici."""
    from ..scoring.tiers_client import paliers_da
    return {"paliers": paliers_da()}


@app.get("/vocabulaire/scoring-fraction")
def vocabulaire_scoring_fraction() -> dict:
    """FRONT-CHIFFRES-2 (F26) — le SEUIL BAS de la fraction de probabilité (« sous 1/d → peu
    probable ») servi depuis la source unique (config/scoring_client.yaml, lu par fraction_client) :
    le front ne code plus « 1/50 » dans son texte, il lit `seuil_bas_denominateur`. Le VERDICT (la
    fraction ou « — ») est déjà calculé UNE fois au serveur (fraction_humaine) et cohérent partout
    (fiche, filtres, Dossier, Copilote) ; ici on sert juste le seuil pour le libellé. Zéro DB."""
    from ..scoring.fraction_client import _cfg, seuil_bas_denominateur
    return {"seuil_bas_denominateur": seuil_bas_denominateur(), "paliers": _cfg()["paliers"]}


@app.get("/sante/fraicheur")
def sante_fraicheur(request: Request, db: Session = Depends(get_db)) -> dict:
    """COHERENCE-FIX-1 (lot A) — L'ÉTAT DE FRAÎCHEUR de chaque cache (admin) : clé attendue /
    clé réelle / périmé, même prédicat que `labuse rebuild --dry-run` (fumée du déploiement) et
    que la page Données. Un cache qui se périme ne peut plus se taire : il s'affiche en rouge."""
    from .auth import exiger_admin
    exiger_admin(request)
    from ..fraicheur_caches import etat
    return etat(db)


# ── 404 de NAVIGATION habillé (revue UI/UX S68 · O3 : porté au design system coffre_ui) :
# une faute d'URL au navigateur ne montre plus du JSON brut sur fond blanc, et naît des mêmes
# tokens que la porte/les pages légales (zéro hex local), ton sobre, toujours une sortie (LOI-2).
# Les appels API (Accept: */* ou application/json) gardent le JSON FastAPI exact — golden et
# clients inchangés.
from . import coffre_ui as _coffre_ui  # noqa: E402

_NOT_FOUND_HTML = _coffre_ui.page("page introuvable", _coffre_ui.OISEAU + """
<div class="big"><h1>Page introuvable</h1>
<p class="sub">cette adresse n'existe pas</p>
<p style="font-size:13px">Vérifiez l'URL — ou revenez à votre espace.</p>
<p style="margin-top:20px"><a href="/" class="pill">← Revenir à LABUSE</a></p></div>""")


@app.exception_handler(StarletteHTTPException)
async def _http_exception(request: Request, exc: StarletteHTTPException):
    from fastapi.responses import HTMLResponse, JSONResponse

    if (exc.status_code == 404 and request.method == "GET"
            and "text/html" in (request.headers.get("accept") or "")):
        return HTMLResponse(_NOT_FOUND_HTML, status_code=404)
    # comportement FastAPI par défaut, à l'identique (detail + status + headers éventuels)
    return JSONResponse({"detail": exc.detail}, status_code=exc.status_code,
                        headers=getattr(exc, "headers", None))


@app.exception_handler(UnicodeError)
async def _unicode_error_400(request: Request, exc: UnicodeError):
    """FIX-C5 (GB-035) — une URL avec des octets non-ASCII BRUTS (emoji non percent-encodé) mélangés
    à d'autres params casse l'encodage (latin-1) au traitement de la requête → 500. Un client conforme
    percent-encode (%F0%9F%98%80 → 422 propre) ; l'URL brute est MALFORMÉE → **400**, jamais un 500."""
    from fastapi.responses import JSONResponse
    logging.getLogger("labuse.api").warning("UnicodeError→400 sur %s %s", request.method, request.url.path)
    return JSONResponse(status_code=400, content={"detail": "URL malformée (encodage de caractères)."})


@app.exception_handler(_SA_DataError)
async def _data_error_422(request: Request, exc: _SA_DataError):
    """FIX-C5 (GB-034/035/036) — HELPER PARTAGÉ contre la classe « entrée non bornée → 500 ».
    Une entrée hostile qui ATTEINT SQL (LIMIT négatif, entier de path > bigint 2^63, cast impossible,
    valeur hors bornes) lève une « data exception » Postgres (classe SQLSTATE **22xxx** → SQLAlchemy
    `DataError`). Ce n'est JAMAIS un bug interne (ceux-là = 42xxx syntaxe / XX000 interne) : c'est de
    la donnée client invalide → on répond **422 propre**, jamais un 500. La trace reste côté serveur.
    Couvre d'UN coup tous les `{id:int}` de path (impraticable à borner un par un) + tout `limit`/`offset`
    non borné résiduel. Le bornage per-param (Query ge/le) reste la ceinture qui coupe AVANT SQL."""
    from fastapi.responses import JSONResponse
    logging.getLogger("labuse.api").warning(
        "DataError→422 (%s) sur %s %s", getattr(getattr(exc, "orig", None), "sqlstate", "?"),
        request.method, request.url.path)
    return JSONResponse(status_code=422,
                        content={"detail": "Paramètre invalide ou hors bornes."})


def _service_charge(request: Request):
    from fastapi.responses import JSONResponse
    logging.getLogger("labuse.api").warning("Base momentanément indisponible sur %s %s", request.method, request.url.path)
    return JSONResponse(status_code=503, headers={"Retry-After": "5"},
                        content={"detail": "Service momentanément chargé, réessayez dans un instant."})


@app.middleware("http")
async def _saturation_bdd(request: Request, call_next):
    # Entoure aussi la résolution de session, en amont des handlers FastAPI.
    try:
        return await call_next(request)
    except Exception as exc:
        if requete_bdd_indisponible(exc):
            return _service_charge(request)
        raise


@app.exception_handler(Exception)
async def _catch_all_500(request: Request, exc: Exception):
    """FIX-NU3-2 (H-D01) — LA CEINTURE GÉNÉRIQUE. La promesse « jamais un 500 brut » était tenue
    cas par cas (StarletteHTTPException / UnicodeError / DataError) ; une seule exception Python
    imprévue oubliée (OverflowError sur `round(inf)`, OperationalError d'une coupure de base en
    plein calcul, etc.) remontait nue → corps texte « Internal Server Error ». Ce handler attrape
    TOUTE exception non gérée par les trois handlers ci-dessus, journalise la trace complète CÔTÉ
    SERVEUR (jamais exposée au client) et rend un 500 JSON neutre. C'est la ceinture qui ferme la
    famille « entrée/incident imprévu → 500 brut », pas seulement le cas du jour."""
    from fastapi.responses import JSONResponse
    logging.getLogger("labuse.api").exception(
        "Exception non gérée sur %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": "Erreur interne."})


# ───────────────────────────── Connexion pilote ─────────────────────────────

@app.get("/login", include_in_schema=False)
def login_page(request: Request):
    from fastapi.responses import HTMLResponse

    from . import auth

    # B2 (BLOC B) : le proto Vue « /app » est RETIRÉ (tag archive/proto-vue) — la cible
    # post-login est LA RACINE : en prod Caddy y sert le front, en local `/` → /socle/.
    if not auth.enabled():                       # auth désactivée (local) → rien à demander
        return RedirectResponse("/", status_code=302)
    if auth.token_ok(request.cookies.get(auth.COOKIE)):
        return RedirectResponse("/", status_code=302)
    return HTMLResponse(auth.login_page())


@app.post("/login", include_in_schema=False)
async def login_submit(request: Request):
    """Connexion : formulaire urlencodé (parse stdlib — zéro dépendance) ou JSON.
    Échec → message NEUTRE + petit délai (anti force-brute) + journalisation."""
    from urllib.parse import parse_qs

    from fastapi.responses import HTMLResponse

    from . import auth

    body = await request.body()
    password, identifiant, souvenir = "", "", False
    ctype = request.headers.get("content-type", "")
    if "json" in ctype:
        try:
            data = json.loads(body or b"{}")
            password = str(data.get("password") or "")
            identifiant = str(data.get("identifiant") or "")
            souvenir = bool(data.get("souvenir"))
        except ValueError:
            password = ""
    else:
        q = parse_qs(body.decode("utf-8", "replace"))
        password = (q.get("password") or [""])[0]
        identifiant = (q.get("identifiant") or [""])[0].strip()
        souvenir = (q.get("souvenir") or [""])[0] == "oui"
    # PARCOURS-FIX-1 (Lot 2.4) — « Se souvenir de moi » : None = défaut (12 h), sinon 30 j.
    souvenir_h = auth.souvenir_heures(souvenir)

    # PREMIER EURO · E1 — identifiant fourni = LOGIN UTILISATEUR NOMINATIF (email + argon2id, verrou
    # après N échecs, puis défi 2FA). POST-DEPLOY-1 (décision Vic) : le login PILOTE partagé (identifiant
    # vide + mot de passe partagé) est SUPPRIMÉ — seuls les comptes nominatifs se connectent.
    if identifiant:
        from ..comptes import creer_session, verifier_login
        from ..db import session_scope
        # A5 — empreinte HACHÉE (jamais l'IP/UA en clair) posée sur la session, pour observer le
        # partage de compte (plusieurs postes). HMAC via la clé de protection (même recette que sujet_de).
        import hashlib
        from .protection import ip_reelle
        _iph = hashlib.sha256(ip_reelle(request).encode()).hexdigest()[:32]
        _uah = hashlib.sha256(request.headers.get("user-agent", "").encode()).hexdigest()[:32]
        with session_scope() as db:
            u = verifier_login(db, identifiant, password)
            if not u:
                auth.log_event("login_failed", request)
                await run_in_threadpool(auth.slow_failure)
                return HTMLResponse(auth.login_page(error=True), status_code=401)
            # REPRISE DE PAIEMENT (né du test Vic) : identifiants corrects mais compte
            # jamais payé (Checkout refusé/abandonné) → on relance un Checkout NEUF au
            # lieu d'ouvrir l'app. Le token d'invitation consommé n'est plus un cul-de-sac.
            if u["statut_compte"] == "invite":
                auth.log_event("login_ok_paiement_du", request)
                # ROB-B — filet du pire cas : si le paiement a réussi mais le webhook a été
                # perdu, on RÉCONCILIE avec Stripe (souscription active) plutôt que de relancer
                # un Checkout (double paiement). « A payé ⇒ a accès ».
                from ..facturation import reconcile_abonnement
                if reconcile_abonnement(db, u["compte_id"], identifiant):
                    tok = creer_session(db, u["utilisateur_id"], ip_hash=_iph, ua_hash=_uah)
                    resp = RedirectResponse("/", status_code=303)
                    resp.set_cookie(value=f"u.{tok}", **auth.cookie_kwargs())
                    return resp
                # → écran de bascule Checkout (design validé partie E), la même page de
                # confiance que l'onboarding ; la mécanique de paiement reste inchangée.
                from .coffre_ui import pay_token
                return RedirectResponse(f"/onboarding/paiement?t={pay_token(u['compte_id'])}",
                                        status_code=303)
            # DASHBOARD-V1 · D4/D9 — compte SUSPENDU (suspension manuelle ou essai expiré) :
            # identifiants corrects → écran « abonnement à régulariser » + LIEN DE PAIEMENT
            # (Checkout officiel). Données intactes, réversible ; la session n'est PAS créée
            # (session_utilisateur la refuserait de toute façon — sécurité durcie inchangée).
            if u["statut_compte"] == "suspendu":
                auth.log_event("login_ok_suspendu", request)
                from .coffre_ui import pay_token
                from .onboarding import _page
                lien = f"/onboarding/paiement?t={pay_token(u['compte_id'])}"
                return HTMLResponse(_page("abonnement", f"""
<h1>Abonnement à régulariser</h1>
<p>Votre accès LABUSE est suspendu. <b>Vos données sont intactes</b> — projets, suivis et
réglages vous attendent tels quels.</p>
<p>Régularisez votre abonnement pour reprendre exactement où vous en étiez&nbsp;:</p>
<p style="margin-top:26px"><a href="{lien}" style="display:inline-flex;align-items:center;gap:8px;background:var(--mint);color:var(--mint-ink);font:600 15px inherit;padding:15px 32px;border-radius:var(--r);text-decoration:none">Régulariser l'abonnement →</a></p>
<p style="margin-top:18px;color:var(--mut);font-size:13px">Une question&nbsp;? Écrivez-nous&nbsp;: contact@labuse.immo</p>"""))
            # VPS · AC-025 — ADMIN : le mot de passe n'ouvre PAS la session, il ouvre un DÉFI
            # 2FA (cookie signé 5 min) → /login/2fa exige le code TOTP (ou l'enrôlement au
            # premier passage). Les autres rôles gardent le flux existant STRICT.
            if u.get("role") == "admin":
                auth.log_event("login_2fa_defi", request)
                resp = RedirectResponse("/login/2fa", status_code=303)
                resp.set_cookie(value=auth.defi_2fa(u["utilisateur_id"]), **auth.cookie_2fa_kwargs())
                return resp
            tok = creer_session(db, u["utilisateur_id"], heures=souvenir_h, ip_hash=_iph, ua_hash=_uah)
        auth.log_event("login_ok", request)
        resp = RedirectResponse("/", status_code=303)
        resp.set_cookie(value=f"u.{tok}", **auth.cookie_kwargs(hours=souvenir_h))
        return resp

    # POST-DEPLOY-1 (décision Vic) — le login PILOTE partagé est SUPPRIMÉ. Un POST sans identifiant
    # (ancienne voie « mot de passe partagé ») n'a plus AUCUN chemin d'authentification : échec NEUTRE
    # (401, même page) — identique à un couple email/mot de passe faux, rien ne révèle une voie disparue.
    auth.log_event("login_failed", request)
    await run_in_threadpool(auth.slow_failure)
    return HTMLResponse(auth.login_page(error=True), status_code=401)


# ─────────────────── VPS · AC-025 — seconde étape ADMIN (TOTP) ───────────────────

def _2fa_redirect_login() -> RedirectResponse:
    """Défi absent/expiré/épuisé → retour à la porte, cookie de défi nettoyé."""
    from . import auth
    resp = RedirectResponse("/login", status_code=302)
    resp.delete_cookie(auth.COOKIE_2FA, path="/")
    return resp


@app.get("/login/2fa", include_in_schema=False)
def login_2fa_page(request: Request):
    from fastapi.responses import HTMLResponse

    from . import auth
    from ..comptes import ensure_tables, totp_etat, totp_preparer
    from ..db import session_scope

    defi = auth.defi_2fa_lire(request.cookies.get(auth.COOKIE_2FA))
    if defi is None:
        return RedirectResponse("/login", status_code=302)
    uid, _ = defi
    # POST-DEPLOY-1 — plus de défi PILOTE sentinelle : seuls les comptes NOMINATIFS (uid réel ≥ 1)
    # ouvrent un défi 2FA, par enrôlement/code contre leur propre secret TOTP (table `utilisateurs`).
    with session_scope() as db:
        ensure_tables(db)                      # première install : les tables 2FA naissent ici
        etat = totp_etat(db, uid)
        if etat and etat["confirme"]:
            return HTMLResponse(auth.page_2fa_code())
        # jamais enrôlé (ou enrôlement interrompu) → QR + secret ; recharger ne change pas le QR
        secret = totp_preparer(db, uid)
        email = db.execute(text("SELECT email FROM utilisateurs WHERE id = :i"),
                           {"i": uid}).scalar() or "admin"
    from .. import totp as _totp
    qr = _totp.qr_svg(_totp.uri_otpauth(secret, email))
    return HTMLResponse(auth.page_2fa_enrolement(secret, qr))


@app.post("/login/2fa", include_in_schema=False)
async def login_2fa_submit(request: Request):
    """Vérifie le défi PUIS le code : TOTP (fenêtre ±1, anti-rejeu par pas de temps) ou code
    de secours (usage unique). Premier succès d'enrôlement → confirmation + les 8 codes de
    secours (affichés UNE fois). Échec → tentative comptée dans le jeton ; 5 → retour /login."""
    from urllib.parse import parse_qs

    from fastapi.responses import HTMLResponse

    from . import auth
    from ..comptes import (creer_session, enregistrer_echec_2fa, ensure_tables, reinit_echec_2fa,
                           totp_confirmer, totp_etat, totp_secours_consommer, totp_verifier,
                           verrou_2fa_restant)
    from ..db import session_scope

    defi = auth.defi_2fa_lire(request.cookies.get(auth.COOKIE_2FA))
    if defi is None:
        return _2fa_redirect_login()
    uid, tentatives = defi
    q = parse_qs((await request.body()).decode("utf-8", "replace"))
    code = (q.get("code") or [""])[0].strip()

    # POST-DEPLOY-1 — le défi PILOTE partagé (uid sentinelle, secret TOTP de config) est SUPPRIMÉ :
    # tout défi porte désormais un uid de compte NOMINATIF, vérifié contre son propre secret TOTP
    # (ou un code de secours à usage unique) en base. Un uid ≤ 0 n'existe pas → traité comme un échec.
    # même empreinte hachée que /login (A5 : observer le partage de compte, jamais l'IP en clair)
    import hashlib as _hl
    from .protection import ip_reelle
    _iph = _hl.sha256(ip_reelle(request).encode()).hexdigest()[:32]
    _uah = _hl.sha256(request.headers.get("user-agent", "").encode()).hexdigest()[:32]

    with session_scope() as db:
        ensure_tables(db)
        # NU4-FIX-1 (A/M1) — verrou EN BASE : au-delà de N échecs 2FA, plus aucune saisie acceptée
        # jusqu'à expiration, quel que soit le cookie `n` renvoyé. On tue le défi (retour à la porte).
        if verrou_2fa_restant(db, uid):
            auth.log_event("2fa_verrou", request)
            await run_in_threadpool(auth.slow_failure)
            resp = HTMLResponse(auth.page_2fa_code(
                error="Trop de tentatives. Réessayez dans quelques minutes."), status_code=429)
            resp.delete_cookie(auth.COOKIE_2FA, path="/")
            return resp
        etat = totp_etat(db, uid)
        enrolement = not (etat and etat["confirme"])
        ok_totp = totp_verifier(db, uid, code)                     # anti-rejeu inclus
        ok_secours = (not enrolement and not ok_totp
                      and totp_secours_consommer(db, uid, code))   # secours : jamais à l'enrôlement
        if ok_totp or ok_secours:
            reinit_echec_2fa(db, uid)                              # succès → compteur/verrou à zéro
            codes = totp_confirmer(db, uid) if enrolement else None
            tok = creer_session(db, uid, ip_hash=_iph, ua_hash=_uah)
            auth.log_event("2fa_enrole" if enrolement else
                           ("2fa_secours_ok" if ok_secours else "2fa_ok"), request)
            if codes is not None:
                # page intermédiaire : les codes de secours, puis « entrer » — la session est
                # DÉJÀ posée sur cette réponse (le bouton mène à la racine).
                resp = HTMLResponse(auth.page_2fa_secours(codes))
            else:
                resp = RedirectResponse("/", status_code=303)
            resp.set_cookie(value=f"u.{tok}", **auth.cookie_kwargs())
            resp.delete_cookie(auth.COOKIE_2FA, path="/")
            return resp
        # échec — compté EN BASE (NU4-FIX-1 A/M1 : verrou serveur) ET dans le jeton (UX). Au
        # Nᵉ échec base le compte est gelé ; le cookie reste un garde-fou UX secondaire.
        enregistrer_echec_2fa(db, uid)
        secret = etat["secret"] if etat else None
    auth.log_event("2fa_echec", request)
    await run_in_threadpool(auth.slow_failure)
    tentatives += 1
    if tentatives >= auth.DEFI_2FA_ESSAIS_MAX:
        return _2fa_redirect_login()
    erreur = "Code incorrect ou déjà utilisé."
    if enrolement and secret:
        from .. import totp as _totp
        with session_scope() as db:
            email = db.execute(text("SELECT email FROM utilisateurs WHERE id = :i"),
                               {"i": uid}).scalar() or "admin"
        page = auth.page_2fa_enrolement(secret, _totp.qr_svg(_totp.uri_otpauth(secret, email)),
                                        error=erreur)
    else:
        page = auth.page_2fa_code(error=erreur)
    resp = HTMLResponse(page, status_code=401)
    resp.set_cookie(value=auth.defi_2fa(uid, tentatives), **auth.cookie_2fa_kwargs())
    return resp


@app.get("/logout", include_in_schema=False)
def logout(request: Request):
    from . import auth

    auth.log_event("logout", request)
    # P1 : RÉVOQUER la session côté serveur, pas seulement supprimer le cookie — sinon le
    # jeton restait valide en base jusqu'à son expiration (12 h) et un cookie rejoué gardait
    # l'accès. Sessions utilisateur uniquement (« u.<token> ») ; le jeton pilote est sans état.
    cookie = request.cookies.get(auth.COOKIE)
    if cookie and cookie.startswith("u."):
        try:
            from ..comptes import detruire_session
            from ..db import session_scope
            with session_scope() as db:
                detruire_session(db, cookie[2:])
        except Exception:  # noqa: BLE001 — déconnexion best-effort : le cookie est supprimé quoi qu'il arrive
            pass
    resp = RedirectResponse("/login", status_code=302)
    resp.delete_cookie(auth.COOKIE, path="/")
    return resp


@app.get("/readyz")
def readyz(request: Request, commune: str | None = None):
    """Niveau 2+3 — schéma prêt ET données critiques présentes (503 sinon, avec l'action
    à lancer). Session ouverte à la main : une DB injoignable rend un 503 propre, pas un 500.

    PUBLIC pour le monitoring, mais DÉTAILS RÉDUITS sans session quand l'auth est active
    (un sonde externe voit ready/checked_at, pas la liste des couches ni la commune)."""
    from fastapi.responses import JSONResponse

    from .. import state
    from . import auth

    name = commune or config.get_settings().pilot_commune_name
    try:
        with session_scope() as s:
            st = state.readiness(s, name)
    except Exception as exc:  # noqa: BLE001 — DB down → 503 explicite
        return JSONResponse(status_code=503, content={
            "ready": False, "error": f"base injoignable : {type(exc).__name__}",
            "actions": ["vérifier PostgreSQL / LABUSE_DATABASE_URL"]})
    # FIX-GB-011 — /readyz DIT LA VÉRITÉ : si un heal de schéma a échoué au boot, on le reflète
    # (schema.ok=false + modules en cause) et on passe ready=false → 503. Avant, /readyz ne lisait que
    # state.readiness (qui ne surveille pas courrier_demandes) → affichait schema.ok:true PAR-DESSUS un
    # heal cassé (mensonge par omission qui a masqué toute la cascade GB-011). On l'applique AVANT la
    # réduction sans session : un sonde externe verra ready=false, sans le détail des modules.
    heal = getattr(request.app.state, "schema_heal", None)
    if isinstance(heal, dict) and not heal.get("ok", True):
        st = dict(st)
        st["ready"] = False
        _sch = dict(st.get("schema") or {})
        _sch["ok"] = False
        _sch["heal_failed"] = [f.get("module") for f in heal.get("failures", [])]
        st["schema"] = _sch
        st["heal"] = {"ok": False, "failures": heal.get("failures", [])}
    # COMPTE-3 (Lot 2) — expose l'URL de base des liens de mails et son verdict (garde localhost).
    # Détail complet quand la session est ouverte (ou local) ; NOM D'HÔTE SEUL pour une sonde externe
    # en prod (on ne divulgue pas l'URL complète à un anonyme).
    _base = config.get_settings().public_base_url or ""
    _liens_ok = config.base_url_probleme() is None
    if auth.enabled() and not auth.token_ok(request.cookies.get(auth.COOKIE)):
        from urllib.parse import urlparse
        host = urlparse(_base).hostname or _base
        st = {"ready": st["ready"], "checked_at": st["checked_at"],
              "mail_liens": {"host": host, "ok": _liens_ok}}
    else:
        st = dict(st)
        st["mail_liens"] = {"base_url": _base, "ok": _liens_ok,
                            "avert": config.base_url_probleme()}
        # OUTIL-PERMIS-FIX-2 (Défaut A) — SIGNALE si le score/classement (parcel_viabilisation) est plus
        # vieux que la couche de voisinage VIVANTE : l'opérateur voit qu'il faut relancer M-VIA (jamais un
        # instantané périmé servi en silence). Avertissement, pas un 503 (l'app reste servie).
        try:
            from ..faisabilite.viabilisation_build import bati_emprise_fraicheur, viabilisation_fraicheur
            with session_scope() as _s:
                _fr = viabilisation_fraicheur(_s)
                _bfr = bati_emprise_fraicheur(_s)   # OUTIL-PERMIS-FIX-2 (G2) — fraîcheur de la mesure de bâti
            st["viabilisation"] = _fr
            st["bati_emprise"] = _bfr
            _acts = list(st.get("actions") or [])
            if _fr.get("perimee"):
                _acts.append("relancer build-parcel-viabilisation (score de voisinage périmé vs couche vive)")
            if _bfr.get("perimee"):
                _acts.append("relancer la mesure de bâti (parcel_bati_emprise périmée vs BD TOPO)")
            st["actions"] = _acts
        except Exception:  # noqa: BLE001 — jamais faire tomber /readyz pour ce signal annexe
            pass
    # OUTIL-COMMUNES-FIX-9 LOT B — révision du code RÉELLEMENT CHARGÉE (figée à l'import, = git HEAD du
    # checkout au démarrage du process ; `scripts/relancer_local.sh` la compare au HEAD du dépôt et
    # échoue si elles diffèrent → plus de process survivant à une MAJ sans redémarrage). `code_sha()`
    # lit git HEAD ON-DISK (pas la mémoire) : on expose ici la révision de la MÉMOIRE.
    if isinstance(st, dict):
        st["code_rev"] = _FICHE_CODE_REV
    return JSONResponse(status_code=200 if st.get("ready") else 503, content=st)


# ── Cache mémoire TTL pour endpoints de lecture coûteux (safe-bugfix #6/#7) ───────────────
# EN MÉMOIRE process uniquement (rien en DB) ; résultat IDENTIQUE au calcul (mêmes données),
# borné en taille, péremption courte par TTL. Vidé par clear_mem_cache() (tests).
_MEM_CACHE: dict = {}
_MEM_LOCK = threading.Lock()
_MEM_MAX = 256
# M6.2 perf : verrous single-flight PAR CLÉ — sans eux, N requêtes concurrentes sur une clé
# expirée recalculent TOUTES en même temps (stampede : /stats P95 mesuré à ~4 s sous 10 req).
_MEM_FLIGHT: dict = {}
_MEM_FLIGHT_LOCK = threading.Lock()

# M6.2 perf : cache du GEOJSON COMMUNE (string). Le json_build_object de 51k features × 26
# propriétés coûte ~11 s côté Postgres (plancher incompressible, mesuré EXPLAIN ANALYZE) —
# on le paie UNE fois par (commune, run), pas à chaque requête. Borné en OCTETS (les grosses
# communes pèsent ~47 Mo) ; single-flight (une seule génération concurrente) ; TTL aligné sur
# le Cache-Control navigateur. Invalidé naturellement au changement de run (clé = source).
from collections import OrderedDict as _OrderedDict  # noqa: E402

_GEOJSON_CACHE: "_OrderedDict[tuple, tuple[float, str]]" = _OrderedDict()
_GEOJSON_BYTES = 0
_GEOJSON_MAX_BYTES = 220 * 1024 * 1024   # ~4-5 grosses communes ; le reste évincé (LRU)
_GEOJSON_TTL = 600.0
_GEOJSON_LOCK = threading.Lock()
_GEOJSON_FLIGHT: dict = {}


def _geojson_cached(key: tuple, compute) -> str:
    """Renvoie le geojson-string mémorisé sous `key` (single-flight + LRU borné en octets)."""
    now = time.monotonic()
    with _GEOJSON_LOCK:
        hit = _GEOJSON_CACHE.get(key)
        if hit is not None and (now - hit[0]) < _GEOJSON_TTL:
            _GEOJSON_CACHE.move_to_end(key)
            return hit[1]
    with _MEM_FLIGHT_LOCK:
        flight = _GEOJSON_FLIGHT.get(key)
        if flight is None:
            flight = _GEOJSON_FLIGHT[key] = threading.Lock()
    with flight:
        with _GEOJSON_LOCK:
            hit = _GEOJSON_CACHE.get(key)
            if hit is not None and (time.monotonic() - hit[0]) < _GEOJSON_TTL:
                _GEOJSON_CACHE.move_to_end(key)
                return hit[1]
        val = compute()
        global _GEOJSON_BYTES
        with _GEOJSON_LOCK:
            old = _GEOJSON_CACHE.pop(key, None)
            if old is not None:
                _GEOJSON_BYTES -= len(old[1])
            _GEOJSON_CACHE[key] = (time.monotonic(), val)
            _GEOJSON_BYTES += len(val)
            while _GEOJSON_BYTES > _GEOJSON_MAX_BYTES and len(_GEOJSON_CACHE) > 1:
                _, (_, ev) = _GEOJSON_CACHE.popitem(last=False)
                _GEOJSON_BYTES -= len(ev)
    return val


def clear_mem_cache() -> None:
    """Vide le cache mémoire des endpoints (tests / invalidation manuelle)."""
    with _MEM_LOCK:
        _MEM_CACHE.clear()


def _mem_cached(key, ttl: float, compute):
    """Renvoie compute() en le mémorisant `ttl` s sous `key` (lecture seule, en mémoire).

    M6.2 : SINGLE-FLIGHT — une seule exécution de `compute()` par clé à la fois. Les requêtes
    concurrentes sur une clé expirée attendent la 1re et réutilisent son résultat (fin du
    stampede) au lieu de recalculer chacune."""
    now = time.monotonic()
    with _MEM_LOCK:
        hit = _MEM_CACHE.get(key)
        if hit is not None and (now - hit[0]) < ttl:
            return hit[1]
    # un verrou par clé : le 1er calcule, les autres attendent puis relisent le cache frais.
    with _MEM_FLIGHT_LOCK:
        flight = _MEM_FLIGHT.get(key)
        if flight is None:
            flight = _MEM_FLIGHT[key] = threading.Lock()
    with flight:
        with _MEM_LOCK:                                      # re-vérif : déjà calculé pendant l'attente ?
            hit = _MEM_CACHE.get(key)
            if hit is not None and (time.monotonic() - hit[0]) < ttl:
                return hit[1]
        val = compute()
        with _MEM_LOCK:
            _MEM_CACHE[key] = (time.monotonic(), val)
            if len(_MEM_CACHE) > _MEM_MAX:                   # éviction simple des plus anciens
                for k in sorted(_MEM_CACHE, key=lambda k: _MEM_CACHE[k][0])[:64]:
                    _MEM_CACHE.pop(k, None)
    return val


@app.get("/demo-status")
def demo_status_endpoint(commune: str | None = None, db: Session = Depends(get_db)) -> dict:
    """Niveau 4 — état COMPLET de la démo (healthcheck 13 points, parcelles de démo
    conformes, cache chaud) + actions à lancer. Toujours 200 (informatif, panneau admin) ;
    le drapeau `ready_for_demo` fait foi. Résultat mémorisé (cache mémoire 30 s, #6)."""
    from .. import state

    name = commune or config.get_settings().pilot_commune_name
    return _mem_cached(("demo-status", name), 30.0, lambda: state.demo_status(db, name))


@app.get("/coverage")
def coverage(db: Session = Depends(get_db)) -> dict:
    """Couverture des couches excluantes/flaggantes : ce qui est intégré vs absent.

    Pilote le bandeau d'avertissement (verdicts partiels) et la notion d'opportunité
    fiable. `present` = au moins une entité de ce `kind` est ingérée.
    """
    present = {k for (k,) in db.execute(text("SELECT DISTINCT kind FROM spatial_layers")).all()}

    def _present(kinds: list[str]) -> bool:
        return any(k in present for k in kinds)

    layers = [{"kind": key, "label": label, "present": _present(kinds)}
              for key, (label, kinds) in CRITICAL_LAYERS.items()]
    missing = [label for _, (label, kinds) in CRITICAL_LAYERS.items() if not _present(kinds)]
    return {
        "critical_layers": layers,
        "missing": missing,
        "complete": not missing,
        "reliable_requires": [CRITICAL_LAYERS[k][0] for k in RELIABLE_REQUIRED],
        "reliable_ready": all(_present(CRITICAL_LAYERS[k][1]) for k in RELIABLE_REQUIRED),
    }


@app.get("/demo")
def demo_overview_endpoint(commune: str | None = None, db: Session = Depends(get_db)) -> dict:
    """Panneau « Démo guidée » : parcelles de démo (rôle, statut attendu, statut LIVE).

    Ne masque AUCUNE donnée réelle — simple raccourci vers des parcelles DÉJÀ validées,
    avec un drapeau `conforme` (statut live == attendu) pour repérer une dérive avant une démo."""
    from .. import demo as demo_mod

    name = commune or config.get_settings().pilot_commune_name
    parcels = demo_mod.demo_overview(db, name)
    return {"commune": name, "parcels": parcels, "all_conform": all(p["conforme"] for p in parcels)}


# ───────────────────────────── Sources de données ─────────────────────────────

#: UX V1 ajout A — rattache un run d'ingestion (libellé `commune`) à sa source de catalogue.
#: Les runs par commune sont l'ingestion du PARCELLAIRE (cadastre bulk) ; les runs « 974 (…) »
#: portent leur famille dans le libellé. Fonction pure, testée.
def _source_pour_run(commune: str | None) -> str | None:
    if not commune:
        return None
    if commune.startswith("974 (SDES Sitadel3"):
        return "SITADEL (autorisations d'urbanisme)"
    if commune.startswith("974 (tuiles ortho"):
        return "Géoplateforme IGN"
    # M84 — les ingestions J+2 laissent désormais une trace ingestion_runs : les câbler ICI, sinon le
    # `else` cadastre s'approprierait leur date d'ingestion (faux positif de fraîcheur sur le cadastre).
    if commune.startswith("974 (BODACC"):
        return "BODACC (procédures collectives)"
    if commune.startswith("974 (DPE ADEME"):
        return "DPE ADEME (logements existants)"
    if commune.startswith("974 (Géorisques"):
        return "Géorisques"
    return "Cadastre Etalab (bulk DGFiP/Etalab)"


from ..perf_cache import MemoLRU as _MemoLRU   # VITESSE-3 — mémos in-process (Étude de zone NU-C-003)


def _nom_source_affiche(source) -> str:
    if source.id in (66, 133):
        import re
        edition = re.match(r"RP\d{4}\b", source.source_millesime or "")
        if edition:
            return re.sub(r"^INSEE RP\d{4}\b", "INSEE " + edition.group(), source.name)
    return source.name


@app.get("/sources")
def list_sources(db: Session = Depends(get_db)) -> list[dict]:
    # VITESSE-3 (NU-F-006) — la page Sources mettait 14,8 s à froid. Mesure : le coût tient à DEUX
    # sous-appels (`fraicheur.etat_sources` ≈ 1,7 s = 11 scans max(date) sur la base de 44 Go ;
    # `noms_vides_caches` ≈ 1,2 s). Le reste (sélection data_sources, runs, checks) est < 30 ms et
    # reste LIVE → une désactivation de source, un changement de statut se voient immédiatement. On
    # ne cache donc PAS la réponse ; on cache les deux sous-appels coûteux (verdicts de fraîcheur qui
    # ne bougent qu'aux ingestions) : `noms_vides_caches` a déjà son cache 5 min, et VITESSE-3 en
    # pose un identique sur `etat_sources`. Préchauffés au boot (réchauffage worker) → 1er client
    # instantané. La sélection des sources affichées reste calculée en direct (identité préservée).
    from .. import sources_catalog as _srccat
    # COUVERTURE-24 — chaque ligne dit si elle COMPTE (règle unique `sources_comptees`) ; une source
    # comptée hors vitrine (statut interne lu par un écran : cadastre d'époque) est listée aussi, pour
    # que le nombre rendu par la page == `compter_sources` partout.
    _comptage = {c["id"]: c for c in _srccat.sources_comptees(db)}
    _ids_comptes = [i for i, c in _comptage.items() if c["comptee"]]
    rows = db.execute(
        select(models.DataSource)
        .where(text("id = ANY(:ids_comptes)"))
        .order_by(models.DataSource.category, models.DataSource.name),
        {"ids_comptes": _ids_comptes},
    ).scalars().all()
    # UX V1 ajout A (page « Sources & fraîcheur ») : la date affichée est LUE dans
    # ingestion_runs (jamais codée en dur) — max(finished_at|started_at) des runs ok par source.
    runs = db.execute(text(
        "SELECT commune, max(coalesce(finished_at, started_at)) AS fin, count(*) AS n "
        "FROM ingestion_runs WHERE status IN ('ok', 'success') GROUP BY commune")).mappings().all()
    # VUES item 4 : dernière VÉRIFICATION « à la dernière version publiée » par source —
    # lue dans source_checks (vide tant que le mandat d'audit data n'a pas tourné).
    # Le front n'affiche la mention QUE si la date existe : jamais une date inventée.
    checks = {int(r["data_source_id"]): r["verified_at"] for r in db.execute(text(
        "SELECT data_source_id, max(verified_at) AS verified_at "
        "FROM source_checks GROUP BY data_source_id")).mappings().all()}
    ingestions: dict[str, dict] = {}
    for r in runs:
        name = _source_pour_run(r["commune"])
        if not name:
            continue
        cur = ingestions.setdefault(name, {"derniere": None, "runs": 0})
        cur["runs"] += int(r["n"])
        if cur["derniere"] is None or (r["fin"] and r["fin"] > cur["derniere"]):
            cur["derniere"] = r["fin"]
    # J+2 (fraîcheur) : la date de la DERNIÈRE DONNÉE en base par source (≠ date d'ingestion) —
    # les dates parlent seules, wording sobre. Mapping via fraicheur.SOURCES (ds_name ILIKE).
    donnees: dict[str, str] = {}
    statuts: dict[str, dict] = {}   # M84 — verdict de fraîcheur live par source (statut « en retard »)
    try:
        from fnmatch import fnmatch

        from ..ingestion import fraicheur
        etats = fraicheur.etat_sources(db)
        for e in etats:
            motif = fraicheur.SOURCES[e["source"]]["ds_name"].lower().replace("%", "*")
            for src in rows:
                if fnmatch(src.name.lower(), motif):
                    if e["derniere_donnee"]:
                        donnees[src.name] = e["derniere_donnee"]
                    # statut dérivé du MÊME delta que la date affichée : cohérence (doctrine M73).
                    statuts[src.name] = {"statut": e["statut"], "seuil_jours": e["seuil_jours"],
                                         "delta_jours": e["delta_donnee_jours"]}
    except Exception:  # noqa: BLE001 — l'affichage de fraîcheur ne casse jamais la page Sources
        pass
    # B3 (BLOC B) : l'état du RADAR par source (dernière publication détectée amont) —
    # lecture seule, [] tant que `labuse radar-sources` n'a jamais tourné.
    from ..radar import etat_radar
    radar = {r["source_name"]: r for r in etat_radar(db)}
    # CRON-2 — le statut de fraîcheur SERVI aux badges vient du JOB `sources-fraicheur` (calculé sur les 59
    # affichées, persisté dans data_sources.fraicheur_statut) : plus estimé à la volée, un seul chiffre.
    # Repli sur le calcul live (M84, 11 sources bornables) tant que le job n'a jamais tourné.
    persistes: dict[str, str] = {}
    # garde par EXISTENCE de colonne (information_schema) — ne jamais lancer une requête qui AVORTE la
    # transaction si la colonne n'existe pas encore (job jamais posé, base de test) : le repli live suffit.
    col_ok = db.execute(text(
        "SELECT 1 FROM information_schema.columns WHERE table_name='data_sources' "
        "AND column_name='fraicheur_statut'")).first()
    erreurs: dict[str, dict] = {}
    if col_ok:
        persistes = {r[0]: r[1] for r in db.execute(text(
            "SELECT name, fraicheur_statut FROM data_sources WHERE fraicheur_statut IS NOT NULL")).all()}
        # CONNEXIONS-2 Lot 6.2 (KO-14) — date + motif du dernier échec d'ingestion, si le job les a posés
        # (garde par existence de colonne : base de test / job jamais lancé → dict vide, pas de crash).
        if db.execute(text("SELECT 1 FROM information_schema.columns WHERE table_name='data_sources' "
                           "AND column_name='fraicheur_erreur_at'")).first():
            erreurs = {r["name"]: {"at": r["at"], "message": r["message"]} for r in db.execute(text(
                "SELECT name, fraicheur_erreur_at AS at, fraicheur_erreur_message AS message "
                "FROM data_sources WHERE fraicheur_erreur_at IS NOT NULL")).mappings().all()}
    served = rows
    from .. import etats_sources as _es
    etats_client = {e["id"]: e for e in _es.lister_etats(db, ids=_ids_comptes)}
    return [
        {
            "id": s.id, "name": s.name, "display_name": _nom_source_affiche(s),
            "comptee": bool((_comptage.get(s.id) or {}).get("comptee")),
            "comptee_motif": (_comptage.get(s.id) or {}).get("motif"),
            "category": s.category, "provider": s.provider,
            # RETOUCHES-1 lot D.16 — statut exposé : `live` = servie en direct d'un producteur externe
            # SANS réservoir (overlay WMTS relayé) → le front affiche « En direct », jamais « à jour »/vide.
            "statut": (s.status.value if hasattr(s.status, "value") else s.status),
            "access_type": s.access_type,
            "status": s.status.value if s.status else None,
            "reliability_level": s.reliability_level.value if s.reliability_level else None,
            "rate_limit": s.rate_limit, "last_sync_at": s.last_sync_at,
            "documentation_url": s.documentation_url, "endpoint_url": s.endpoint_url,
            "legal_notes": s.legal_notes, "technical_notes": s.technical_notes,
            # REPARATIONS-1 lot 3 — la couverture réelle, dite (trou chez nous ou chez le
            # producteur, communes nommées) : jamais un « connecté » qui laisse croire à l'exhaustif.
            "couverture_note": s.couverture_note,
            # FIX-SOURCES S6 — la LICENCE (libellé court + lien) est DÉRIVÉE de `legal_notes` (vérité base)
            # côté serveur : plus AUCUNE licence codée en dur au front (l'ancienne carte de 7 noms qui
            # court-circuitait la base a disparu). Le libellé suit les MARQUEURS du texte légal, pas le nom.
            **_source_licence(s.legal_notes),
            # M86 — millésime amont CENTRALISÉ (data_sources.source_millesime, écrit par persist_millesime
            # ou seed) : le front le LIT au lieu de coder des dates en dur (correction factuelle M86).
            # SOURCES-FIX-2 lot D (row 97) — servi via le PRODUCTEUR UNIQUE `millesime_source.composer`
            # (le même que la fiche §Sources et l'admin), plus le millésime BRUT : les notes internes
            # (« édition non enregistrée », « latest ingérée », « proxy », dates sentinelle) sont nettoyées
            # une seule et même façon partout — plus de magasin/format divergent.
            "source_millesime": _compose_millesime(s.source_millesime,
                                                    source_horizon_at=s.source_horizon_at,
                                                    last_sync_at=s.last_sync_at),
            # M74 C bis — NOTE DE NATURE visible (proxy / servi par proxys) : une source proxy ne
            # doit JAMAIS être présentée comme la source officielle (doctrine anti-faux-positif).
            "nature": _source_nature(s.name, s.technical_notes),
            "testable": s.name in _connector_names(),
            "derniere_ingestion": ingestions.get(s.name, {}).get("derniere"),
            "derniere_donnee": donnees.get(s.name),
            "ingestion_runs": ingestions.get(s.name, {}).get("runs", 0),
            "verified_at": checks.get(s.id),
            "radar": radar.get(s.name),
            # M84 — statut de fraîcheur (en_retard / a_jour / cadence_libre / sans_donnee) : un
            # décrochage est VISIBLE sur la page Sources, distinct du radar amont (≠ millésime).
            "fraicheur_statut": persistes.get(s.name) or statuts.get(s.name, {}).get("statut"),
            "fraicheur_seuil_jours": statuts.get(s.name, {}).get("seuil_jours"),
            "fraicheur_delta_jours": statuts.get(s.name, {}).get("delta_jours"),
            # CONNEXIONS-2 Lot 6.2 (KO-14) — badge rouge « en erreur » + date + motif du dernier échec.
            "fraicheur_erreur_at": erreurs.get(s.name, {}).get("at"),
            "fraicheur_erreur_message": erreurs.get(s.name, {}).get("message"),
            # RETOURS-8 (R2) — état CLIENT à deux valeurs (jamais « en retard ») + publication producteur.
            "etat_client": etats_client.get(s.id, {}).get("etat_client", "pas_a_jour"),
            "publie_le": etats_client.get(s.id, {}).get("publie_le"),
            "cadence_mention": etats_client.get(s.id, {}).get("cadence"),
        }
        for s in served
    ]


#: FIX-SOURCES S6 — libellés courts de licence et leur texte officiel. Les LABELS sont DÉRIVÉS des
#: marqueurs présents dans `legal_notes` (la vérité en base), pas d'une carte par nom de source :
#: corriger la licence en base suffit, le front suit. `licence()` côté front est supprimé.
_LICENCE_URLS = {
    "Licence Ouverte 2.0 (Etalab)": "https://www.etalab.gouv.fr/licence-ouverte-open-licence",
    "Licence Ouverte (données État)": "https://www.etalab.gouv.fr/licence-ouverte-open-licence",
    "Licence Ouverte — usage encadré (art. L.112 A LPF)": "https://www.etalab.gouv.fr/licence-ouverte-open-licence",
    "ODbL 1.0 (OpenStreetMap)": "https://www.openstreetmap.org/copyright",
    "CC BY 4.0": "https://creativecommons.org/licenses/by/4.0/deed.fr",
    "Licence INPI — réutilisation encadrée (L. 323-2 CRPA)":
        "https://www.inpi.fr/sites/default/files/Licence%20donnees%20RNE_2024_0.pdf",
}


@app.get("/sources/couverture")
def sources_couverture(db: Session = Depends(get_db)) -> dict:
    """RETOURS-9 (Q11.5) — les chiffres de COUVERTURE qui parlent au client, LUS des données réelles :
    parcelles couvertes, communes (couvertes / total), transactions DVF analysées, annonces Radar
    suivies, et la date de la dernière analyse (run servi). Chaque valeur est gardée : une table absente
    (base partielle) rend `null`, jamais un 500 ni un chiffre inventé.
    CIRCUIT-2 lot 1.6 — le calcul (bloc entier) vit au moteur nommé `commune_compteurs`
    (registre/moteurs/commune.py:couverture_sources, id registre couverture_commune_pct)."""
    from ..registre.moteurs.commune import couverture_sources
    return couverture_sources(db)


def _source_licence(legal_notes: str | None) -> dict:
    """FIX-SOURCES S6 — libellé court + lien de licence, DÉRIVÉS de `legal_notes` (vérité base). Ordre =
    du plus spécifique au plus générique ; jamais un libellé inventé (défaut sûr « Licence à confirmer »)."""
    # Le libellé légal OUVRE toujours le texte (« Licence Ouverte… », « ODbL… », « Données État —
    # Licence Ouverte… ») : on clé sur le DÉBUT, jamais sur un mot noyé au milieu (sinon « … RNE INPI »
    # dans une note DINUM se ferait passer pour une licence INPI). Défaut sûr : « Licence à confirmer ».
    low = (legal_notes or "").strip().lower()
    def _starts(*prefixes: str) -> bool:
        return any(low.startswith(p) for p in prefixes)
    if not low:
        label = "Licence à confirmer"
    elif _starts("non intégré"):
        label = "Non intégré — aucune donnée"
    elif _starts("licence à confirmer"):
        label = "Licence à confirmer"
    elif _starts("licence inpi"):
        label = "Licence INPI — réutilisation encadrée (L. 323-2 CRPA)"
    elif _starts("odbl"):
        label = "ODbL 1.0 (OpenStreetMap)"
    elif _starts("cc by 4.0"):
        label = "CC BY 4.0"
    elif _starts("licence ouverte"):
        label = ("Licence Ouverte — usage encadré (art. L.112 A LPF)"
                 if ("l.112 a" in low or "l. 112 a" in low) else "Licence Ouverte 2.0 (Etalab)")
    elif _starts("données état"):
        label = "Licence Ouverte (données État)"
    elif _starts("textes officiels", "texte réglementaire", "texte officiel"):
        label = "Textes officiels (Légifrance)"
    elif _starts("documents publics"):
        label = "Documents publics — licence à confirmer"
    elif "licence ouverte" in low or "etalab" in low:
        label = "Licence Ouverte 2.0 (Etalab)"
    else:
        label = "Licence à confirmer"
    return {"license_label": label, "license_url": _LICENCE_URLS.get(label)}


def _source_nature(name: str, notes: str | None) -> dict | None:
    """M74 C bis / M87 P0 — NATURE d'une source (proxy / servi par proxys / curée manuellement), pour un
    affichage visible et non replié. `detail` = la 1re phrase explicative. None si directe. `curee=True`
    et `proxy=True` : le front les rend TOUS deux en pointillé (même visuel)."""
    from .. import sources_catalog as _srccat
    if name in _srccat.SOURCES_CUREES:
        return {"label": "curée manuellement", "detail": _srccat.CUREES_NOTE, "dashed": True}
    n = notes or ""
    if n.startswith("SERVI PAR PROXYS"):
        label = "servi par proxys"
    elif n.startswith("PROXY"):
        label = "proxy"
    else:
        return None
    detail = n.split(" : ", 1)[1] if " : " in n else n
    detail = detail.split(". ", 1)[0].rstrip(".") + "."
    return {"label": label, "detail": detail, "dashed": True}


def _connector_names() -> set[str]:
    from ..connectors import REGISTRY

    return set(REGISTRY.keys())


@app.post("/sources/{source_id}/test")
def test_source(source_id: int, request: Request, db: Session = Depends(get_db)) -> dict:
    # NU4-FIX-1 (A/Y2) — GATE ADMIN : énumère le catalogue de sources GLOBAL (404 vs résultat
    # distingue l'existence) et déclenche un appel sortant de connecteur (effet SSRF). Toutes les
    # autres routes de gestion de sources vivent sous /admin/sources/* (fail-safe) ; celle-ci était
    # la route égarée, montée sur `app`. Le garde doit être EN LIGNE (hors segment /admin).
    from . import auth
    auth.exiger_admin(request)
    src = db.get(models.DataSource, source_id)
    if not src:
        raise HTTPException(404, "Source inconnue")
    from ..connectors import get_connector

    connector = get_connector(src.name)
    if not connector:
        return {"source": src.name, "ok": False, "message": "Pas de connecteur live (import/manuel/à faire)."}
    return connector.test_connection().as_dict()


# ───────────────────────────── Parcelles ─────────────────────────────

def _latest_eval(db: Session, parcel_id: int) -> models.ParcelEvaluation | None:
    return db.execute(
        select(models.ParcelEvaluation)
        .where(models.ParcelEvaluation.parcel_id == parcel_id)
        .order_by(models.ParcelEvaluation.evaluated_at.desc())
        .limit(1)
    ).scalar_one_or_none()


#: exclusion dure de l'étage 0 (run SERVI) — la même expression partout (M5 règle 1).
_ETAGE0_SQL = "(d.status IN ('exclue', 'faux_positif_probable'))"


# ── Adresse BAN (M6 Phase 2a, §1.8) ──────────────────────────────────────────
# La MEILLEURE adresse BAN de la parcelle (index inverse `adresse_parcelles`, indexé idu) :
# priorité au rattachement direct du point ('principal'), puis numéro le plus bas —
# déterministe, MÊME règle que segments/registry.py (publipostage) et pre_dossier (CERFA).
_BAN_ORDER = ("(ap.source = 'principal') DESC, (a.numero IS NULL), "
              "NULLIF(regexp_replace(a.numero, '\\D', '', 'g'), '')::int NULLS LAST, a.id_ban")


def _ban_lateral(idu_expr: str) -> str:
    """Fragment LEFT JOIN LATERAL (colonnes ban_voie/ban_cp/ban_commune) — à joindre APRÈS
    la pagination (page de :lim lignes) : jamais de N+1, coût = 1 lookup indexé par ligne."""
    return ("LEFT JOIN LATERAL (SELECT trim(concat_ws(' ', a.numero, a.rep, a.voie)) AS ban_voie, "
            "a.code_postal AS ban_cp, a.commune AS ban_commune "
            "FROM adresse_parcelles ap JOIN adresses a ON a.id_ban = ap.id_ban "
            f"WHERE ap.idu = {idu_expr} ORDER BY {_BAN_ORDER} LIMIT 1) ban ON true")


def _ban_ready(db: Session) -> bool:
    """Tables BAN présentes ? (ingestion ban_adresses) — mémorisé 5 min. Absentes (base de
    test nue, install sans ingestion) → adresse None partout, le front affiche
    « Adresse non disponible » (jamais un champ vide ni une 500)."""
    return _mem_cached(("ban-ready",), 300.0, lambda: bool(db.execute(text(
        "SELECT to_regclass('adresses') IS NOT NULL"
        " AND to_regclass('adresse_parcelles') IS NOT NULL")).scalar()))


def _permits_ready(db: Session) -> bool:
    """RECETTE-3 (T4) — table Sitadel présente ? (pour le signal « un professionnel a déposé un permis »).
    OUTIL-PERMIS-FIX-16 (LOT 6) : le drapeau lit la SOURCE `sitadel_permits` (plus `p_model_permits`
    périmée) ; la garde ne teste donc plus que `sitadel_permits`. Absente → permis_pro=False (jamais 500)."""
    return _mem_cached(("permits-ready",), 300.0, lambda: bool(db.execute(text(
        "SELECT to_regclass('sitadel_permits') IS NOT NULL")).scalar()))


# RECETTE-3 (T4) — le signal « un professionnel a déposé un permis » (segment 1 du listing d'analyse) :
# PC à pétitionnaire SIREN (professionnel) autorisé dans les 36 mois SUR une parcelle de personne physique
# (owner_type = pp). OUTIL-PERMIS-FIX-16 (LOT 6) — lu à la SOURCE `sitadel_permits` (date d'autorisation
# `s.date`, explosion de `idu_codes`), PLUS la table dérivée `p_model_permits` qui est PÉRIMÉE (date de
# dépôt brute en date_autorisation, couples manquants — elle s'arrête à un millésime antérieur). Le filtre
# owner_type reste au SELECT (vs.owner_type). Sous-requête légère, matérialisée une fois.
_PRO_PC_CTE = ("pro_pc AS MATERIALIZED (SELECT DISTINCT j.idu FROM sitadel_permits s "
               "JOIN LATERAL jsonb_array_elements_text(s.idu_codes) j(idu) ON true "
               "WHERE s.type = 'PC' AND coalesce(s.raw->>'petitioner_siren','') <> '' "
               "AND s.date >= (CURRENT_DATE - INTERVAL '36 months'))")


def _zone_plu_ready(db: Session) -> bool:
    """Table dérivée `parcel_zone_plu` (M6.1 item 1 — zone PLU dominante par parcelle)
    présente ? Mémorisé 60 s (elle apparaît après le build one-shot) ; absente → colonnes
    zone_lib/zone_fam NULL dans le geojson, le front replie proprement."""
    return _mem_cached(("zone-plu-ready",), 60.0, lambda: bool(db.execute(text(
        "SELECT to_regclass('parcel_zone_plu') IS NOT NULL")).scalar()))


def _score_labuse_ready(db: Session) -> bool:
    """ANALYSE-1 — table `score_labuse` (run candidat du nouveau moteur) présente ? Mémorisé 60 s.
    Absente (base de test nue, sans run candidat) → l'Analyse sert bande/Signal/contributions NULL
    (le front replie proprement) et jamais une 500 : les JOINs sont OMIS quand elle manque."""
    return _mem_cached(("score-labuse-ready",), 60.0, lambda: bool(db.execute(text(
        "SELECT to_regclass('score_labuse') IS NOT NULL")).scalar()))


def _adresse_ready(db: Session) -> bool:
    """Cache matérialisé `parcel_adresse` (M6.2 — meilleure adresse BAN) FIABLE ?

    RETOURS-7 Z8 — le gate ne teste plus la seule EXISTENCE de la table mais sa COMPLÉTUDE :
    le snapshot doit couvrir TOUTES les parcelles adressables de la source live
    (`adresse_parcelles`). Un snapshot vide ou à moitié construit était la cause du bug
    « Adresse non disponible » sur TOUTE la liste (geojson île → `parcel_adresse`) alors que
    la FICHE — qui lit la source live `_ban_adresse` — affichait bien l'adresse : `_adresse_ready`
    renvoyait True dès que la table EXISTAIT (même à 0 ligne), et le LEFT JOIN rendait NULL partout.

    Désormais : snapshot incomplet ⇒ NON prêt ⇒ le geojson retombe sur le lateral BAN LIVE
    (`_ban_ready`), EXACTEMENT le chemin de la fiche. La liste ne peut plus diverger de la fiche.
    Mémorisé 60 s (le cache se complète après le build one-shot ; comparaison de comptes, indexée)."""
    return _mem_cached(("adresse-ready",), 60.0, lambda: bool(db.execute(text(
        "SELECT to_regclass('parcel_adresse') IS NOT NULL"
        " AND (SELECT count(*) FROM parcel_adresse)"
        "     >= (SELECT count(DISTINCT idu) FROM adresse_parcelles)")).scalar()))


def _fmt_ban(voie: str | None, cp: str | None, commune: str | None) -> str | None:
    """« 2 Impasse des Caramboles, 97414 Entre-Deux » — None si aucune adresse (le front
    porte le libellé d'absence, le payload reste honnête)."""
    if not voie:
        return None
    tail = " ".join(x for x in (cp, commune) if x)
    return f"{voie}, {tail}" if tail else voie


def _m28_badges(db: Session, idu: str) -> dict:
    """Badges M28 : `filtre_bati` (ratio, décision, motif, année étiquetée, source amont datée)
    + `geometrie` (largeur inscriptible, Polsby-Popper, contrainte <8 m ou PP<0,1 — Sourcé,
    cadastre Etalab 2026-06). Lecture seule des caches ; absents → clés absentes."""
    out: dict = {}
    fb = db.execute(text(
        "SELECT ratio_pct, etage, annee_construction, annee_etiquette, passoire, divisible, "
        "decision, motif FROM parcel_filtre_bati WHERE idu = :i"), {"i": idu}).mappings().first()
    if fb:
        _fb = dict(fb)
        # CHASSE-INVARIANTS-FIX-2 (2) — garde au service : une année de construction aberrante
        # (< 1800 ou future) n'est JAMAIS servie, même si le cache n'a pas encore été reconstruit
        # (le builder la borne déjà) → « année inconnue » (annee_construction NULL, étiquette Absent).
        _ac = _fb.get("annee_construction")
        if _ac is not None and (_ac < 1800 or _ac > _today_reunion().year):   # FIX-ORFEVRE-1 pt 3 (ORF-17)
            _fb["annee_construction"] = None
            _fb["annee_etiquette"] = "Absent"
        out["filtre_bati"] = {**_fb, "ratio_pct": round(_fb["ratio_pct"], 1),
                              "source": "max(BD TOPO éd. 2026-06-15, CoSIA PVA juil.-août 2025)"}
    # M29 (b)/(b) : signaux mérite/héritage (#9) + acquérabilité assemblage (#11) — fiche
    # seulement, AUCUN effet de classement. Libellés factuels arbitrés Vic 05/08.
    et = db.execute(text(
        "SELECT entree_le, geste, nature FROM parcel_entree_tete WHERE idu = :i"),
        {"i": idu}).mappings().first()
    if et:
        out["entree_tete"] = {
            "entree_le": et["entree_le"].isoformat(), "geste": et["geste"],
            "nature": et["nature"],
            "libelle": f"entrée dans la sélection à la bascule du {et['entree_le'].strftime('%d/%m/%Y')} — "
                       + ("signal inchangé" if et["nature"] == "signal_inchange"
                          else "signal en progression"),
            "etiquette": "Sourcé", "source": "archives de bascule (contrib_d/rang par run)"}
    aq = db.execute(text(
        "SELECT classe, n_meme_siren, n_siren_distincts, n_indetermine, source, "
        "source_millesime, etiquette FROM parcel_acquerabilite WHERE idu = :i"),
        {"i": idu}).mappings().first()
    if aq:
        lib = {"meme_proprietaire_pm": "même propriétaire (PM) — source DGFiP/Cerema"
                                       + (f", {aq['source_millesime']}" if aq["source_millesime"]
                                          else " (millésime amont non tracé — Estimé)"),
               "proprietaires_distincts_pm": "propriétaires distincts (PM)",
               "propriete_non_determinable": "propriété non déterminable"}[aq["classe"]]
        out["acquerabilite"] = {**dict(aq), "libelle": lib}
    g = db.execute(text(
        "SELECT largeur_inscriptible_m, polsby_popper FROM parcel_geometrie WHERE idu = :i"),
        {"i": idu}).mappings().first()
    if g and (float(g["largeur_inscriptible_m"]) < 8 or float(g["polsby_popper"]) < 0.1):
        out["geometrie"] = {**dict(g), "contrainte": True, "etiquette": "Sourcé",
                            "source": "cadastre Etalab 2026-06 (méthodes M-C)"}
    return out


def _ban_adresse(db: Session, idu: str) -> str | None:
    """Adresse BAN de LA parcelle (fiche, pipeline) — 1 lookup indexé, None si aucune."""
    if not _ban_ready(db):
        return None
    r = db.execute(text(
        "SELECT trim(concat_ws(' ', a.numero, a.rep, a.voie)) AS voie, a.code_postal AS cp, "
        "a.commune AS com FROM adresse_parcelles ap JOIN adresses a ON a.id_ban = ap.id_ban "
        f"WHERE ap.idu = :idu ORDER BY {_BAN_ORDER} LIMIT 1"), {"idu": idu}).mappings().first()
    return _fmt_ban(r["voie"], r["cp"], r["com"]) if r else None


def _voirie_block(db: Session, idu: str) -> dict | None:
    """COCORICO-4 (lot M) — marquage « voirie ou espace commun » servi à la fiche (badge sous
    l'adresse, SDP restante « — », ligne Potentiel). Lecture seule de `parcel_voirie`, None si non
    marquée. Robinet UNIQUE partagé par la fiche, le gabarit, l'étude et les listes."""
    from .. import voirie_compute
    return voirie_compute.lire_marquage(db, idu)


def _secteur_lieudit(db: Session, idu: str, rayon_m: float = 600.0) -> str | None:
    """GEOPF-3 — lieu-dit BD NYME le plus proche de la parcelle, dans un rayon BORNÉ (600 m par
    défaut) ; None au-delà (jamais un secteur « rattaché » à un lieu-dit à des kilomètres). Servi
    sous l'adresse de la fiche comme « Secteur : … »."""
    if db.execute(text("SELECT to_regclass('lieux_dits')")).scalar() is None:
        return None
    r = db.execute(text(
        "SELECT ld.toponyme FROM lieux_dits ld, parcels p "
        "WHERE p.idu = :idu AND ld.geom_2975 IS NOT NULL "
        "  AND ST_DWithin(ld.geom_2975, p.geom_2975, :ray) "
        "ORDER BY ld.geom_2975 <-> p.geom_2975 LIMIT 1"),
        {"idu": idu, "ray": rayon_m}).mappings().first()
    return r["toponyme"] if r else None


# M45 (P1, clôture RGPD) : couches cascade INTERDITES en critère de requête — dérivées d'une
# personne PHYSIQUE. Le verrou est CODE (refus API), pas une simple absence d'UI : un partenaire
# API ne doit pas pouvoir les requêter via `flags`/`flags_exclus`. Cf. cadrage M45 (gérant âgé).
FORBIDDEN_FLAGS_RGPD = frozenset({"age_dirigeant"})

# M45 (P2a) : capacité logements ESTIMÉE = SDP résiduelle / ce ratio (SDP moyenne par logement,
# ordre de grandeur métropole/DOM collectif). Point de calcul unique du filtre « capacité ≥ N » ;
# le front l'étiquette « Estimé ». Un logement ~ 70 m² de SDP (surface de plancher, pas habitable).
SDP_PAR_LOGEMENT_M2 = 70


def _guard_flags_rgpd(demandes: list[str]) -> None:
    """Refuse toute couche personne physique en critère de requête (RGPD, cadrage M45).
    Levé AVANT toute exécution SQL — vaut pour l'UI comme pour un partenaire API direct."""
    interdits = [f for f in demandes if f in FORBIDDEN_FLAGS_RGPD]
    if interdits:
        raise HTTPException(status_code=400,
                            detail=f"critère interdit (RGPD, personne physique) : {', '.join(interdits)}")


def _q_v2_where(run_label: str,
                surface_min: int | None, surface_max: int | None, sdp_min: int | None,
                evenement: bool, flags: str | None,
                communes: str | None = None, flags_exclus: str | None = None,
                tiers: str | None = None,
                hors_copro: bool = False, veille: bool = False,
                personne_morale: bool = False, zonage: str | None = None,
                sdp_max: int | None = None, constructibilite: str | None = None,
                etat_sol: str | None = None, capacite_min: int | None = None,
                zone_plu: str | None = None,
                sous_densite: bool = False, mult_min: float | None = None,
                rang_max: int | None = None, renouvellement: bool = False,
                division_or: bool = False, proprietaire_type: str | None = None,
                etat_societe: str | None = None, copro: str | None = None,
                npnru: bool = False, adresse_absente: bool = False,
                budget_max: int | None = None, charge_min: int | None = None,
                charge_max: int | None = None, prix_marche_min: int | None = None,
                prix_marche_max: int | None = None, marche_fiable: bool = False,
                ca_min: int | None = None, mode_b_rentable: bool = False,
                modeb_travaux_m2: float | None = None, modeb_loyer_m2: float | None = None,
                modeb_rendement_pct: float | None = None,
                signaux: str | None = None,
                droits_residuels: str | None = None,
                pm_denom: str | None = None, pm_siren: str | None = None,
                pm_forme: str | None = None, pm_ape: str | None = None,
                pm_dirig_min: int | None = None, pm_dirig_max: int | None = None,
                pm_age: str | None = None,
                zfang: str | None = None, frr: str | None = None,
                hauteur_min: float | None = None, hauteur_max: float | None = None,
                emprise_min: int | None = None, emprise_max: int | None = None,
                emprise_sature: bool = False,
                perimetre_lon: float | None = None, perimetre_lat: float | None = None,
                perimetre_rayon: int | None = None,
                epf: str | None = None,   # EPF-1 — 'seulement' | 'exclure'
                afficher_voiries: bool = False) -> tuple[str, dict]:   # COCORICO-4 (lot M)
    """Fragment WHERE partagé liste/stats — les MÊMES filtres que les chips du front. Mode
    « Toute l'île » : le client ne détient plus les 431k features en mémoire, le serveur
    filtre en SQL (chiffres SQL-exacts, mêmes clés que matchScope côté front).

    M5.1 : le PILOTAGE passe au scoring v2 — `tiers` (CSV) filtre par tier EFFECTIF
    (l'étage 0 du run servi prime : une parcelle en étage 0 est « écartée » quel que
    soit son tier v2 ; l'opt-in « ecartee » ne montre QUE l'étage 0 dur).

    M45 (P1) : params `statuts` (matrice morte M37), `v_signal` (Score V retiré, RR 0,51,
    anti-filtre cadrage) et `brulantes` (alias v1.3) RETIRÉS — plus aucun filtre sur une
    source morte. Garde RGPD : `flags`/`flags_exclus` refusent les couches personne physique."""
    # CORRECTION-1 — toutes les sous-requêtes « propriétaire personne morale » des filtres lisent la
    # table restreinte aux PROPRIÉTAIRES (famille P/X/U/N/B/V, point unique `proprietaire_servi`) :
    # un gérant/syndic/emphytéote ne fait plus passer une parcelle pour « détenue par une société ».
    from ..proprietaire_servi import table_pm_proprietaire_global
    _PPM = table_pm_proprietaire_global()
    conds: list[str] = []
    params: dict = {"runf": run_label}
    # COCORICO-4 (lot M, temps 2) — les parcelles marquées « voirie ou espace commun » (parcel_voirie,
    # table À PART, toujours présente via _ensure_schema_steps) sont MASQUÉES par défaut des listes ;
    # la case « Afficher les voiries et espaces communs » lève l'exclusion. Affichage pur : le scoring
    # et le résiduel sont inchangés (on filtre la LECTURE). Le compteur suit (stats/liste partagent ce WHERE).
    if not afficher_voiries:
        conds.append("NOT EXISTS (SELECT 1 FROM parcel_voirie pvo WHERE pvo.idu = p.idu)")
    if communes:   # secteurs du copilote cadreur (R2) : plusieurs communes à la fois
        conds.append("p.commune = ANY(:f_communes)")
        params["f_communes"] = [c.strip() for c in communes.split(",") if c.strip()]
    # PERIMETRE-1 — filtre « Périmètre » (adresse + rayon). ST_DWithin en MÈTRES sur la géométrie
    # PROJETÉE locale (geom_2975 = RGR92 / UTM 40S, EPSG:2975), avec l'index spatial GiST (le point
    # est TRANSFORMÉ une fois, pas par ligne → index utilisé). Combiné en ET avec tout le reste. Le
    # statement_timeout est déjà posé sur chaque session API (écouteur after_begin, VITESSE-PROD-1).
    if perimetre_lon is not None and perimetre_lat is not None and perimetre_rayon is not None:
        conds.append("ST_DWithin(p.geom_2975, "
                     "ST_Transform(ST_SetSRID(ST_MakePoint(:f_plon, :f_plat), 4326), 2975), :f_pray)")
        params["f_plon"] = perimetre_lon
        params["f_plat"] = perimetre_lat
        params["f_pray"] = perimetre_rayon
    if tiers:
        tset = [t.strip() for t in tiers.split(",") if t.strip()]
        # CHASSE-DONNEES-FIX-1 (Lot 7, C-30) — `tiers=` accepte les DEUX vocabulaires : la ventilation
        # relabellise les codes STOCKÉS (priorite/a_suivre) en clés d'affichage legacy (brulante/chaude),
        # mais le filtre matchait les codes stockés → `tiers=brulante` rendait 0. On étend chaque clé
        # demandée à son équivalent stocké/legacy (le front envoyait déjà les deux ; piège API direct).
        _ALIAS_TIERS = {"brulante": "priorite", "chaude": "a_suivre",
                        "priorite": "brulante", "a_suivre": "chaude"}
        tset = sorted({t for x in tset for t in (x, _ALIAS_TIERS.get(x, x))})
        actifs = [t for t in tset if t != "ecartee"]
        sub: list[str] = []
        if actifs:
            sub.append(f"(s2.tier = ANY(:f_tiers) AND NOT {_ETAGE0_SQL})")
            params["f_tiers"] = actifs
        if "ecartee" in tset:
            sub.append(_ETAGE0_SQL)
        if sub:
            conds.append("(" + " OR ".join(sub) + ")")
    if hors_copro:  # toggle copro (M5.1 lot 1.5) : masquer les copropriétés (hors classement)
        conds.append("NOT COALESCE(s2.copro, false)")
    if veille:      # veille succession (radar patrimonial)
        conds.append("EXISTS (SELECT 1 FROM parcel_veille_succession vw0 WHERE vw0.parcelle_id = p.idu)")
    # FIX-SCOREMIN : `score_min` RETIRÉ (verdict d'audit). La matrice q_score est morte (M129-B,
    # NULL sur 100 % du run servi) et aucune fiche n'affiche de score 0-100 → il n'existait aucun
    # « score du run servi » sur lequel filtrer. Le vestige est purgé de bout en bout (endpoint,
    # interface front, Copilote, veille, deep-link) plutôt que de rester silencieusement ignoré.
    # FILTRES-FIX-1 (lot 2) — la fiche AFFICHE la surface arrondie à l'entier (fmtM2 → fmtInt =
    # Math.round) ; le filtre compare donc la MÊME valeur arrondie. round(::numeric) arrondit au
    # plus proche, moitié à l'écart de zéro (comme Math.round sur des surfaces > 0). Sans ça, régler
    # la borne sur le nombre lu sur la fiche pouvait écarter la parcelle (ex. 4 500,50 m² affiché
    # « 4 501 » mais `>= 4501` faux). Une seule valeur, la même des deux côtés (front matchScope idem).
    # Pas d'index sur surface_m2 (aucune régression de plan) ; le miroir client vit dans matchScope.
    # CONTENANCE-1 (Lot B) : le filtre de surface porte sur la surface de TERRAIN (contenance si
    # présente, sinon dessin) — le client filtre sur le chiffre qu'il voit, cohérent fiche↔liste.
    if surface_min is not None:
        conds.append(f"round({_surface.SURFACE_TERRAIN_SQL('p')}::numeric) >= :f_smin")
        params["f_smin"] = surface_min
    if surface_max is not None:
        conds.append(f"round({_surface.SURFACE_TERRAIN_SQL('p')}::numeric) <= :f_smax")
        params["f_smax"] = surface_max
    if sdp_min is not None:
        conds.append("EXISTS (SELECT 1 FROM parcel_residuel r0 WHERE r0.parcel_id = p.id"
                     " AND r0.cause IS NULL AND r0.sdp_residuelle_m2 >= :f_sdp)")  # M125 : lignes calculées seules
        params["f_sdp"] = sdp_min
    if evenement:
        conds.append("EXISTS (SELECT 1 FROM dryrun_cascade_results c0 WHERE c0.parcel_id = p.id"
                     " AND c0.run_label = :run AND c0.evenement = 'rouge')")
    # M45 (P2) : les filtres de vigilance PROBENT `parcel_flags` (dénormalisée au geste de bascule,
    # non-francs déjà résolus, indexée) — le seq-scan de dryrun_cascade_results (4-7 s île entière)
    # devient un probe indexé. Table run-scopée cohérente-par-construction (garde au build).
    # FIX-P-1 (régression G-001) — EXPANSION des flags de GROUPE vers leurs couches cascade, via
    # PARCEL_FLAG_GROUPES (vocabulaire `parcel_flags`, PAS CRITICAL_LAYERS/`spatial_layers.kind`).
    # Le flag « risques » EST le token `risques` de la couche cascade (405 764 parcelles) : identité.
    # Même table/mêmes tokens que le geojson servi au client (dryrun_cascade_results.SOFT_FLAG) →
    # compteur serveur == carte client. L'ancien mapping `risques → ['ppr','georisque_alea']` ne
    # matchait AUCUNE ligne de parcel_flags → filtre vide sur toute l'île.
    def _expand_flags(toks: list[str]) -> list[str]:
        out: list[str] = []
        for t in toks:
            out.extend(PARCEL_FLAG_GROUPES.get(t, [t]))
        return out
    if flags:
        fl = _expand_flags([f.strip() for f in flags.split(",") if f.strip()])
        _guard_flags_rgpd(fl)
        conds.append("EXISTS (SELECT 1 FROM parcel_flags c1 WHERE c1.parcel_id = p.id"
                     " AND c1.run_label = :runf AND c1.layer_name = ANY(:f_flags))")
        params["f_flags"] = fl
    if flags_exclus:   # contraintes RÉDHIBITOIRES (copilote-projet) : écarter les parcelles portant le flag
        flx = _expand_flags([f.strip() for f in flags_exclus.split(",") if f.strip()])
        _guard_flags_rgpd(flx)
        conds.append("NOT EXISTS (SELECT 1 FROM parcel_flags c2 WHERE c2.parcel_id = p.id"
                     " AND c2.run_label = :runf AND c2.layer_name = ANY(:f_flags_x))")
        params["f_flags_x"] = flx
        # COUVERTURE-24 lot 1 — « sans X » n'est affirmable que là où la source de X couvre la commune
        # (registre de couverture) : les communes non couvertes sont ÉCARTÉES du résultat, au lieu d'y
        # présenter des parcelles comme « sans X » (ex. « sans risque » à Saint-Denis, carte d'aléa
        # mouvement de terrain absente ; « sans prescription » à Saint-André).
        from .. import couverture
        try:
            with session_scope() as _s_cv:      # registre mémorisé (TTL) : une lecture courte, au 1er appel
                _nc_flags = couverture.communes_non_couvertes_pour_flags(_s_cv, flx)
        except Exception:  # noqa: BLE001 — registre illisible : on n'affirme rien, on n'exclut rien de plus
            _nc_flags = []
        if _nc_flags:
            conds.append("p.commune <> ALL(:f_nc_flags)")
            params["f_nc_flags"] = _nc_flags
    # M45 (P1) : blocs `v_signal` (Score V) et `brulantes` (alias) RETIRÉS — cf. docstring.
    # M30 avait déjà supprimé `v_bands` (Score V, RR 0,51) ; M45 achève le retrait du dernier
    # vestige Score V côté filtre. Pour une brûlante : `tiers=brulante`.
    # ── M11 B2 : propriétaire PERSONNE MORALE (DGFiP open-data — SCI/société/commune/HLM/État…).
    # PRIVACY : parcelle_personne_morale ne contient QUE des personnes morales (données publiques :
    # SIREN, dénomination, forme juridique) ; une parcelle ABSENTE de la table = personne physique
    # (particulier) → JAMAIS exposée, jamais nommée. Le filtre est un simple test de présence.
    if personne_morale:
        conds.append("EXISTS (SELECT 1 FROM " + _PPM + " pm0 WHERE pm0.idu = p.idu)")
    # EPF-1 — « Terrains EPF » : porte sur la PROPRIÉTÉ ACTUELLE, lue EN DIRECT dans
    # parcelle_personne_morale (EPF = SIREN 444704977, droit Propriétaire), jamais copiée.
    # « seulement » = garde ces parcelles ; « exclure » = les écarte.
    if epf in ("seulement", "exclure"):
        _epf_ex = ("EXISTS (SELECT 1 FROM parcelle_personne_morale pmepf WHERE pmepf.idu = p.idu"
                   " AND pmepf.siren = '444704977' AND pmepf.droit_code = 'P')")
        conds.append(_epf_ex if epf == "seulement" else "NOT " + _epf_ex)
    # ── M11 B2 : ZONAGE PLU par famille (U/AU/A/N) — parcel_zone_plu, granularité fiable inter-communes.
    if zonage:
        # FIX-FILTRES F5 — normalisation UNIQUE : le pliage majuscule se fait en PG (upper()), comme
        # pour zone_plu (M99-B), au lieu d'un str.upper() Python (qui monte les accents ≠ upper() PG
        # locale C). Sans effet sur U/AU/A/N (ASCII), mais une seule convention des deux côtés.
        conds.append("EXISTS (SELECT 1 FROM parcel_zone_plu z0 WHERE z0.idu = p.idu"
                     " AND z0.zone_fam = ANY(SELECT upper(v) FROM unnest(CAST(:f_zonage AS text[])) v))")
        params["f_zonage"] = [z.strip() for z in zonage.split(",") if z.strip()]
    # FILTRES-FIX-1 (lot 4) — `defisc_active` et `pc_caduc` (booléens autonomes) RETIRÉS : doublons
    # morts des signaux `defisc` (defisc_fenetres) et `permis_caduc` (pc_caducs) ci-dessous, qui
    # portent la MÊME requête et sont, eux, exposés à l'écran (§3 Signaux de vie).
    # ── M55-D stage 6 : SIGNAUX DE VIE (liste validée Vic phase 2) — événements SOURCÉS, jamais
    # des jugements : filtrables SANS analyse. Composition = OU entre signaux du groupe, ET avec
    # le reste des filtres. Les 3 lourds (permis_actif/friche/assemblage_pm) lisent la table
    # PRÉ-CALCULÉE parcel_signaux_vie (labuse build-signaux-vie) — jamais de jointure lourde ici.
    if signaux:
        _SIG_SQL = {
            # toute procédure collective connue (arbitrage Vic : 658 — le « i » précise en cours ou récente)
            "procedure": ("EXISTS (SELECT 1 FROM " + _PPM + " pms "
                          "JOIN bodacc_procedures bps ON bps.siren = pms.siren WHERE pms.idu = p.idu)"),
            "permis_actif": ("EXISTS (SELECT 1 FROM parcel_signaux_vie sv1 "
                             "WHERE sv1.idu = p.idu AND sv1.signal = 'permis_actif')"),
            "permis_caduc": "EXISTS (SELECT 1 FROM pc_caducs pcv WHERE pcv.idu = p.idu)",
            "defisc": ("EXISTS (SELECT 1 FROM defisc_fenetres dfv "
                       "WHERE dfv.idu = p.idu AND dfv.fenetre_active)"),
            # M55-G point 11 (décision Vic) : signal LARGE — parcelle détenue par une société
            # PRIVÉE (groupe MAJIC 0), nu ET bâti confondus.
            # Volumétrie mesurée 12/08/2026 : 33 622 île / 7 460 servables (< plafond 100k).
            "pm_privee": ("EXISTS (SELECT 1 FROM " + _PPM + " pmt "
                          "WHERE pmt.idu = p.idu AND pmt.groupe = 0)"),
            "friche": ("EXISTS (SELECT 1 FROM parcel_signaux_vie sv2 "
                       "WHERE sv2.idu = p.idu AND sv2.signal = 'friche')"),
            # FILTRES-FIX-1 (lot 4) — branches `nu_pm` et `cession` RETIRÉES : retirées de l'UI
            # (SIGNAUX_KEYS) ET du hash (SIGNAUX_VALIDES) → aucune entrée ne les produisait plus.
            "assemblage": ("EXISTS (SELECT 1 FROM parcel_signaux_vie sv3 "
                           "WHERE sv3.idu = p.idu AND sv3.signal = 'assemblage_pm')"),
            # FILTRE-NETTOYAGE #4 — succession (veille patrimoniale) : société au capital exposé à
            # une succession (SCI dormante / dirigeant âgé). Table petite et indexée (PK parcelle_id,
            # 7 129 lignes) → probe EXISTS direct, comme permis_caduc/defisc. Sert carte + cadrage projet.
            "succession": ("EXISTS (SELECT 1 FROM parcel_veille_succession vsx "
                           "WHERE vsx.parcelle_id = p.idu)"),
        }
        picked = [_SIG_SQL[s] for s in
                  (x.strip() for x in signaux.split(",")) if s in _SIG_SQL]
        if picked:
            conds.append("(" + " OR ".join(picked) + ")")
    # FILTRES-FIX-1 (lot 4) — filtre `marge_min` (score_e.marge_estimee) RETIRÉ : aucun appelant
    # (ni panneau, ni hash, ni cadrage projet, ni Copilote) — mort de bout en bout.
    # ── M45 (P2a) — barre niveau 1 + tiroir « Puis-je construire ? » (facettes composables) ──
    if sdp_max is not None:   # SDP résiduelle plafonnée (barre niveau 1, borne haute)
        conds.append("EXISTS (SELECT 1 FROM parcel_residuel r1 WHERE r1.parcel_id = p.id"
                     " AND r1.cause IS NULL AND r1.sdp_residuelle_m2 <= :f_sdpmax)")  # M125
        params["f_sdpmax"] = sdp_max
    if constructibilite:
        # Constructibilité CALIBRÉE (le filtre différenciant) — dérivée du TIER effectif + zone,
        # PAS de la zone brute. constructible = tier vivant non déclassé ; au_conditionnelle =
        # AU fermée/statut inconnu ; fermee = zone fermée ; inconstructible = non constructible ;
        # rnu = hors PLU outillé (aucune zone au parcellaire).
        cl = [x.strip() for x in constructibilite.split(",") if x.strip()]
        sub = []
        if "constructible" in cl:
            sub.append("(s2.tier IN ('brulante','chaude','reserve_fonciere','a_creuser','priorite','a_suivre','sans_signal') AND NOT " + _ETAGE0_SQL + ")")
        if "au_conditionnelle" in cl:
            sub.append("s2.tier IN ('declasse_au_fermee','declasse_au_statut_inconnu')")
        if "fermee" in cl:
            sub.append("s2.tier = 'declasse_zone_fermee'")
        if "inconstructible" in cl:
            sub.append("s2.tier = 'declasse_non_constructible'")
        if "rnu" in cl:
            sub.append("NOT EXISTS (SELECT 1 FROM parcel_zone_plu zr WHERE zr.idu = p.idu)")
        if sub:
            conds.append("(" + " OR ".join(sub) + ")")
    if etat_sol:
        # M101 A2 (arbitrage Vic) : DEUX entrées seulement — « Terrain nu » / « Terrain bâti ».
        # Les tiers internes (saturé/révélé) sortent de l'interface de filtrage : c'est une
        # information de FIABILITÉ (désaccord BD TOPO/CoSIA), servie en fiche via le motif,
        # jamais un filtre. PARTITION EXACTE sur UN critère (emprise bâtie, seuil 5 % existant) :
        # nu = pas d'emprise ≥ 5 % connue ; bâti = emprise ≥ 5 % — disjoints, somme = parc
        # filtrable (contrôle chiffré Phase C). Clés legacy (bati_marginal/sature/revele des
        # URL/API antérieures) pliées sur 'bati' — jamais un no-op silencieux.
        cl = {x.strip() for x in etat_sol.split(",") if x.strip()}
        if cl & {"bati_marginal", "bati_sature", "bati_revele"}:
            cl = (cl - {"bati_marginal", "bati_sature", "bati_revele"}) | {"bati"}
        sub = []
        # CHASSE-DONNEES-FIX-1 (Lot 4, E-68) — « nu » = emprise RÉELLEMENT mesurée < 5 % (taux NON
        # NULL), plus « NOT EXISTS taux≥5 » qui avalait l'inconnu (taux NULL) comme du nu : le filtre
        # « Terrain nu » renvoyait des parcelles bâties à 85-132 % (taux jamais calculé).
        if "nu" in cl:
            sub.append("EXISTS (SELECT 1 FROM parcel_residuel rs WHERE rs.parcel_id = p.id"
                       " AND rs.taux_emprise_pct IS NOT NULL AND rs.taux_emprise_pct < 5)")
        if "bati" in cl:
            sub.append("EXISTS (SELECT 1 FROM parcel_residuel rs WHERE rs.parcel_id = p.id"
                       " AND rs.taux_emprise_pct IS NOT NULL AND rs.taux_emprise_pct >= 5)")
        # NU-B-002 — 3e état EXPLICITE « non mesuré » = emprise jamais calculée (pas de ligne
        # parcel_residuel, ou taux NULL). C'est le complément EXACT de nu∪bâti : les trois cochés
        # recouvrent toute la base filtrable (41,5 % ne disparaissent plus en silence).
        if "non_mesure" in cl:
            sub.append("NOT EXISTS (SELECT 1 FROM parcel_residuel rs WHERE rs.parcel_id = p.id"
                       " AND rs.taux_emprise_pct IS NOT NULL)")
        if sub:
            conds.append("(" + " OR ".join(sub) + ")")
        elif cl:
            # RECETTE-1 (E3) — l'écran a passé une valeur (ex. sentinelle « tout décoché »/« __aucun__ »)
            # mais AUCUNE case reconnue → 0 parcelle (et non « pas de filtre »). Un `etat_sol=` vide
            # (aucune case passée) n'arrive jamais ici (cl vide) → périmètre inchangé.
            conds.append("FALSE")
    if capacite_min is not None:
        # Capacité logements ESTIMÉE ≥ N — dérivée de la SDP résiduelle (≈ 70 m² SDP / logement).
        # Étiquette Estimé portée par le front. Le seuil SDP est le point de calcul unique.
        conds.append("EXISTS (SELECT 1 FROM parcel_residuel rc WHERE rc.parcel_id = p.id"
                     " AND rc.cause IS NULL AND rc.sdp_residuelle_m2 >= :f_capa)")  # M125
        params["f_capa"] = capacite_min * SDP_PAR_LOGEMENT_M2
    # FIX-FILTRES F4 — cumul ASSUMÉ : `zonage` (famille) et `zone_plu` (zone exacte) sont deux clauses
    # INDÉPENDANTES cumulées en ET. L'UI (ZoneSelector) les rend mutuellement exclusifs, mais un
    # deep-link (#f=) PEUT porter les deux : l'intersection est alors le comportement voulu (on ne
    # « ferme » pas le contrat de l'endpoint pour ne pas casser les liens sauvegardés). Verrou de
    # sémantique : tests/test_filtres_cumul.py::test_zonage_zone_plu_cumulent_en_et.
    if zone_plu:   # zone PLU EXACTE (tiroir droit).
        # M99 : le critère normalisé vit dans la TABLE (zone_filtre, écrit par
        # build_parcel_zone_plu + ensure_zone_filtre). M99-B : le PLIAGE du paramètre se fait
        # en PG AUSSI — str.upper() Python monte les accents (NDé→NDÉ) quand upper() PG
        # (locale C) ne les touche pas : la colonne porte « NDé » (Cilaos, 10 parcelles,
        # mesuré), le pliage Python renvoyait 0 silencieux sur un clic du menu. Même fonction
        # des deux côtés = même clé, toujours.
        conds.append("EXISTS (SELECT 1 FROM parcel_zone_plu zx WHERE zx.idu = p.idu"
                     " AND zx.zone_filtre = ANY(SELECT upper(v) FROM unnest(CAST(:f_zplu AS text[])) v))")
        params["f_zplu"] = [z.strip() for z in zone_plu.split(",") if z.strip()]
    # ── M45 (P2d) — tiroirs éco / mutation / propriété / veille (facettes composables) ──
    if droits_residuels:
        # M129-D P3 — facette « droits résiduels » (les DEUX états du bâti, fait M125) :
        # 'encore' = on peut encore construire (SDP résiduelle > 0, ligne calculée) ;
        # 'maximum' = construite au maximum (SDP = 0 vraie, ou cause structurée ≠ hors_plu).
        dr = [x.strip() for x in droits_residuels.split(",") if x.strip()]
        sub_dr = []
        if "encore" in dr:
            sub_dr.append("EXISTS (SELECT 1 FROM parcel_residuel dr1 WHERE dr1.parcel_id = p.id"
                          " AND dr1.cause IS NULL AND dr1.sdp_residuelle_m2 > 0)")
        if "maximum" in dr:
            sub_dr.append("EXISTS (SELECT 1 FROM parcel_residuel dr2 WHERE dr2.parcel_id = p.id"
                          " AND ((dr2.cause IS NULL AND dr2.sdp_residuelle_m2 = 0)"
                          "      OR (dr2.cause IS NOT NULL AND dr2.cause <> 'hors_plu')))")
        if sub_dr:
            conds.append("(" + " OR ".join(sub_dr) + ")")
    if sous_densite:   # éco/risques : bâti en sous-densité (parcel_residuel)
        conds.append("EXISTS (SELECT 1 FROM parcel_residuel rd WHERE rd.parcel_id = p.id AND rd.sous_densite)")
    if mult_min is not None:   # mutation : probabilité relative ×N (mult_base du scoring v2)
        conds.append("s2.mult_base >= :f_mult")
        params["f_mult"] = mult_min
    if rang_max is not None:   # mutation : têtes de liste (rang P ≤ N, cohérent Q3-M36)
        conds.append("s2.rang IS NOT NULL AND s2.rang <= :f_rang")
        params["f_rang"] = rang_max
    if renouvellement:
        # DENSIFIER-PLI (PISCINES-2 Lot B) — l'outil « Densifier l'existant » est plié dans les filtres :
        # cette case « Déjà bâti » (clé interne legacy `renouvellement`, hash `rnv`, conservée pour les
        # vues enregistrées) ne lit PLUS le précalcul figé `parcel_renouvellement` mais le BÂTI EXISTANT
        # BD TOPO (`p_model_bati.emprise_bati_m2 > 0`), à combiner avec « SDP restante ≥ X » (sdpMin, qui
        # lit `parcel_residuel` du run servi 10 — la même SDP que la fiche). Plus d'instantané figé.
        conds.append("EXISTS (SELECT 1 FROM p_model_bati pb WHERE pb.idu = p.idu AND pb.emprise_bati_m2 > 0)")
    if division_or:   # mutation : segment Division en or (O12) — CIRCUIT-1 2.3 : run servi SEUL
        conds.append("EXISTS (SELECT 1 FROM division_or_candidates dor WHERE dor.idu = p.idu "
                     "AND dor.run_label = :runf)")
    if proprietaire_type:
        # propriété : PM identifiée (SIREN) / bailleur (Office HLM ou SEM) / PP non déterminable (absence).
        pt = [x.strip() for x in proprietaire_type.split(",") if x.strip()]
        sub = []
        if "pm" in pt:
            sub.append("EXISTS (SELECT 1 FROM " + _PPM + " pmx WHERE pmx.idu = p.idu)")
        if "bailleur" in pt:
            sub.append("EXISTS (SELECT 1 FROM " + _PPM + " pmb WHERE pmb.idu = p.idu"
                       " AND (pmb.groupe_label ILIKE '%HLM%' OR pmb.groupe_label ILIKE '%conomie mixte%'))")
        if "pp" in pt:
            sub.append("NOT EXISTS (SELECT 1 FROM " + _PPM + " pmp WHERE pmp.idu = p.idu)")
        if "public" in pt:
            # M129-D P3 (dalle : le public négociable est VISIBLE) — groupes DGFiP 1-4/9
            # (État/Région/Département/Commune/établissements publics), la classification
            # de proprietaire_type.py servie en facette. CHASSE-FIX-2 (C35) — MÊME règle que le
            # badge « Propriétaire public » de la liste et de la fiche (PUBLIC_GROUPES_SQL).
            from ..proprietaire_type import PUBLIC_GROUPES_SQL
            sub.append("EXISTS (SELECT 1 FROM " + _PPM + " pmu WHERE pmu.idu = p.idu"
                       f" AND pmu.groupe IN {PUBLIC_GROUPES_SQL})")
        # COCORICO-4 (lot M, temps 2) — filtre « Propriétaire » (9 catégories depuis RETOUCHES-1216) de « Plus de filtres ».
        # MÊME source que la section Identité de la fiche : le GROUPE DGFiP (classify_dgfip). Partition :
        # Commune (4) · État (1) · Région (2) · Département (3) · Autre public (établissements publics 9) ·
        # Bailleur social (5) · SEM (6) · Société (personne morale privée : groupe 0/7/8 ou NULL) ·
        # Particulier ou non identifié ('pp' ci-dessus : aucune personne morale).
        if "commune" in pt:
            sub.append("EXISTS (SELECT 1 FROM " + _PPM + " pmco WHERE pmco.idu = p.idu AND pmco.groupe = 4)")
        # RETOUCHES-1216 (3) — « Autre public » DÉCOUPÉ en État (1) · Région (2) · Département (3) ·
        # Autre public = établissements publics (9, clé `etab_public`). Le code DGFiP porte nativement ces
        # trois collectivités (groupe + libellé « État »/« Région »/« Département ») — même source que
        # l'Identité de la fiche, aucun reclassement par le nom. `autre_public` reste ACCEPTÉ (clé legacy
        # des liens, vues et veilles enregistrés avant le découpage) avec son sens d'origine (1,2,3,9).
        if "etat" in pt:
            sub.append("EXISTS (SELECT 1 FROM " + _PPM + " pmet WHERE pmet.idu = p.idu AND pmet.groupe = 1)")
        if "region" in pt:
            sub.append("EXISTS (SELECT 1 FROM " + _PPM + " pmrg WHERE pmrg.idu = p.idu AND pmrg.groupe = 2)")
        if "departement" in pt:
            sub.append("EXISTS (SELECT 1 FROM " + _PPM + " pmdp WHERE pmdp.idu = p.idu AND pmdp.groupe = 3)")
        if "etab_public" in pt:
            sub.append("EXISTS (SELECT 1 FROM " + _PPM + " pmep WHERE pmep.idu = p.idu AND pmep.groupe = 9)")
        if "autre_public" in pt:
            sub.append("EXISTS (SELECT 1 FROM " + _PPM + " pmap WHERE pmap.idu = p.idu AND pmap.groupe IN (1,2,3,9))")
        if "bailleur_social" in pt:
            sub.append("EXISTS (SELECT 1 FROM " + _PPM + " pmbs WHERE pmbs.idu = p.idu AND pmbs.groupe = 5)")
        if "sem" in pt:
            sub.append("EXISTS (SELECT 1 FROM " + _PPM + " pmse WHERE pmse.idu = p.idu AND pmse.groupe = 6)")
        if "societe" in pt:
            sub.append("EXISTS (SELECT 1 FROM " + _PPM + " pmso WHERE pmso.idu = p.idu"
                       " AND (pmso.groupe IS NULL OR pmso.groupe NOT IN (1,2,3,4,5,6,9)))")
        if sub:
            conds.append("(" + " OR ".join(sub) + ")")
    if etat_societe:
        # propriété : état PUBLIC de la société (M43, factuel) — cessée / radiée / procédure collective.
        es = [x.strip() for x in etat_societe.split(",") if x.strip()]
        sub = []
        # SOURCES-3 lot 0.1 — DINUM débranché de l'affichage/facette/scan (réservé au Score V).
        # SIRENE (sirene_etablissements) n'ingère QUE les établissements ACTIFS : l'état « cessée »
        # d'une unité légale n'y est pas représentable (une société cessée est simplement absente,
        # indistinguable d'une société sans établissement réunionnais). Le filtre « cessée » est donc
        # retiré ; les états publics DATÉS restent servis par le BODACC (radiée, procédure collective).
        if "radiee" in es:
            sub.append("EXISTS (SELECT 1 FROM " + _PPM + " pr JOIN bodacc_annonces_owner br ON br.siren = pr.siren"
                       " WHERE pr.idu = p.idu AND br.famille = 'radiation')")
        if "procedure" in es:
            sub.append("EXISTS (SELECT 1 FROM " + _PPM + " pp2 JOIN bodacc_annonces_owner bp ON bp.siren = pp2.siren"
                       " WHERE pp2.idu = p.idu AND bp.famille = 'pcl')")
        if sub:
            conds.append("(" + " OR ".join(sub) + ")")
    # K1 — filtres propriétaire PERSONNE MORALE (DGFiP 2025 + INPI RNE). Chaque filtre = un EXISTS
    # sur parcelle_personne_morale (jointure idu), + jointures SIREN pour APE (SIRENE — SOURCES-3 lot 0.1,
    # plus DINUM) et dirigeants (v_pm_propension_vendre). Un filtre PM implique la présence d'une PM.
    if pm_denom and pm_denom.strip():
        conds.append("EXISTS (SELECT 1 FROM " + _PPM + " pmd WHERE pmd.idu = p.idu"
                     " AND pmd.denomination ILIKE :pm_denom)")
        params["pm_denom"] = f"%{pm_denom.strip()}%"
    if pm_siren and pm_siren.strip():
        sirens = [x.strip() for x in pm_siren.replace(" ", ",").split(",") if x.strip().isdigit()]
        if sirens:
            conds.append("EXISTS (SELECT 1 FROM " + _PPM + " pms WHERE pms.idu = p.idu"
                         " AND pms.siren = ANY(:pm_siren))")
            params["pm_siren"] = sirens
    if pm_forme and pm_forme.strip():
        formes = [x.strip().upper() for x in pm_forme.split(",") if x.strip()]
        if formes:
            conds.append("EXISTS (SELECT 1 FROM " + _PPM + " pmf WHERE pmf.idu = p.idu"
                         " AND pmf.forme_juridique = ANY(:pm_forme))")
            params["pm_forme"] = formes
    if pm_ape and pm_ape.strip():
        apes = [x.strip().upper() for x in pm_ape.split(",") if x.strip()]
        if apes:
            conds.append("EXISTS (SELECT 1 FROM " + _PPM + " pma"
                         " JOIN sirene_etablissements sea ON sea.siren = pma.siren"
                         " WHERE pma.idu = p.idu"
                         " AND substr(sea.naf,1,2)||'.'||substr(sea.naf,3) = ANY(:pm_ape))")
            params["pm_ape"] = apes
    if pm_dirig_min is not None or pm_dirig_max is not None:
        cond = ("EXISTS (SELECT 1 FROM " + _PPM + " pmg"
                " JOIN v_pm_propension_vendre vpg ON vpg.siren = pmg.siren"
                " WHERE pmg.idu = p.idu")
        if pm_dirig_min is not None:
            cond += " AND vpg.nb_dirigeants >= :pm_dirig_min"; params["pm_dirig_min"] = pm_dirig_min
        if pm_dirig_max is not None:
            cond += " AND vpg.nb_dirigeants <= :pm_dirig_max"; params["pm_dirig_max"] = pm_dirig_max
        conds.append(cond + ")")
    if pm_age and pm_age.strip():
        # KELFONCIER-FIX-1 (Lot B) — TRANCHE d'âge du dirigeant (JAMAIS l'âge exact) : <50 / 50-69 / ≥70.
        # Filtre sur `v_pm_propension_vendre.age_max_dirigeant` (âge MAX des dirigeants, déjà calculé et
        # déjà consommé en interne par la veille succession — aucune donnée personnelle NOUVELLE exposée,
        # et jamais l'âge exact : seule la tranche est un critère). OU entre tranches. Le contrôle exact-âge
        # (config filtre_age_dirigeant, garde FORBIDDEN_FLAGS_RGPD) reste fermé et intact.
        tranches = {x.strip() for x in pm_age.split(",") if x.strip()}
        _BUCKETS = {
            "moins50": "vpa.age_max_dirigeant < 50",
            "50_69": "vpa.age_max_dirigeant BETWEEN 50 AND 69",
            "70plus": "vpa.age_max_dirigeant >= 70",
        }
        picked_age = [_BUCKETS[t] for t in ("moins50", "50_69", "70plus") if t in tranches]
        if picked_age:
            conds.append("EXISTS (SELECT 1 FROM " + _PPM + " pmga"
                         " JOIN v_pm_propension_vendre vpa ON vpa.siren = pmga.siren"
                         " WHERE pmga.idu = p.idu AND vpa.age_max_dirigeant IS NOT NULL"
                         " AND (" + " OR ".join(picked_age) + "))")
    if copro:   # propriété : copropriété RNIC (avec / sans) — s2.copro
        cp = [x.strip() for x in copro.split(",") if x.strip()]
        if "avec" in cp and "sans" not in cp:
            conds.append("COALESCE(s2.copro, false)")
        elif "sans" in cp and "avec" not in cp:
            conds.append("NOT COALESCE(s2.copro, false)")
    if npnru:   # veille : proximité NPNRU/QPV — commune portant un quartier ANRU (granularité commune, dite).
        conds.append("EXISTS (SELECT 1 FROM anru_quartiers aq WHERE aq.commune = p.commune)")
    if adresse_absente:   # veille : adresse BAN absente (dite « Absente (BAN) »)
        conds.append("NOT EXISTS (SELECT 1 FROM adresse_parcelles ap0 WHERE ap0.idu = p.idu)")
    # COUCHES-2 point 4 — filtre par STATUT ZFANG / FRR de la commune. SOURCE UNIQUE : la table
    # territoire_fiscal_commune (la même qui peint la carte via dispositifs.py et qui alimente la
    # fiche commune via attributs_commune) — jamais un recalcul géométrique. Jointure par l'INSEE
    # (5 premiers caractères de l'IDU). Statuts ZFANG {renforce, standard}, FRR {totalite, partie, hors}.
    if zfang:
        conds.append("EXISTS (SELECT 1 FROM territoire_fiscal_commune tfc WHERE tfc.insee = left(p.idu, 5)"
                     " AND tfc.zfang_regime = ANY(CAST(:f_zfang AS text[])))")
        params["f_zfang"] = [x.strip() for x in zfang.split(",") if x.strip()]
    if frr:
        conds.append("EXISTS (SELECT 1 FROM territoire_fiscal_commune tfc WHERE tfc.insee = left(p.idu, 5)"
                     " AND tfc.frr_classement = ANY(CAST(:f_frr AS text[])))")
        params["f_frr"] = [x.strip() for x in frr.split(",") if x.strip()]
    # ── KELFONCIER-FIX-1 (Lot D) — FILTRES BÂTI (données à la maille parcelle) ──
    # Hauteur LiDAR (faîtage mesuré, batiment_hauteur_lidar) = la MÊME source que la fiche §3 Bâti
    # (hauteur_bati_m, id registre le_bien.hauteur_bati_m, faîtage LiDAR HD). Filtre min/max en mètres :
    # la parcelle doit porter un bâti mesuré au LiDAR dans la fourchette. Emprise bâtie en % = la colonne
    # taux_emprise_pct du RUN SERVI (parcel_residuel) — exactement celle qui partitionne « État du sol ».
    # CHASSE-INVARIANTS-FIX-2 (1) — le filtre hauteur lit la MÊME borne : une mesure aberrante
    # (≤ 0 ou > plafond) devient NULL et ne matche jamais la fourchette (pas une « hauteur »).
    if hauteur_min is not None:
        conds.append("EXISTS (SELECT 1 FROM batiment_hauteur_lidar bhl0 WHERE bhl0.idu = p.idu"
                     " AND labuse_hauteur_lidar_m(bhl0.faitage_m) >= :f_hmin)")
        params["f_hmin"] = hauteur_min
    if hauteur_max is not None:
        conds.append("EXISTS (SELECT 1 FROM batiment_hauteur_lidar bhl1 WHERE bhl1.idu = p.idu"
                     " AND labuse_hauteur_lidar_m(bhl1.faitage_m) <= :f_hmax)")
        params["f_hmax"] = hauteur_max
    # CHASSE-DONNEES-FIX-1 (Lot 4, E-81) — l'emprise non MESURÉE (taux NULL) ne passe plus les
    # bornes basses comme si elle valait 0 % : le filtre exige une valeur RÉELLE (IS NOT NULL).
    if emprise_min is not None:
        conds.append("EXISTS (SELECT 1 FROM parcel_residuel re0 WHERE re0.parcel_id = p.id"
                     " AND re0.taux_emprise_pct IS NOT NULL AND re0.taux_emprise_pct >= :f_empmin)")
        params["f_empmin"] = emprise_min
    if emprise_max is not None:
        conds.append("EXISTS (SELECT 1 FROM parcel_residuel re1 WHERE re1.parcel_id = p.id"
                     " AND re1.taux_emprise_pct IS NOT NULL AND re1.taux_emprise_pct <= :f_empmax)")
        params["f_empmax"] = emprise_max
    # CHASSE-INVARIANTS-FIX-1 (Lot 1, E-01) — « Saturé » est une VALEUR de filtre à part entière :
    # le bâti existant dépasse le plafond d'emprise (taux_emprise_pct > 100). Le même seuil que le
    # rendu « Saturé … » (fmt_taux_emprise) — la borne haute 0–100 du range ne peut donc jamais les
    # attraper ; cette case les retrouve explicitement.
    if emprise_sature:
        conds.append("EXISTS (SELECT 1 FROM parcel_residuel res WHERE res.parcel_id = p.id"
                     " AND res.taux_emprise_pct IS NOT NULL AND res.taux_emprise_pct > 100)")
    # ── M45-B (Lot 1) — tiroir ÉCONOMIE (câblage sur données existantes ; étiquettes Sourcé/Estimé) ──
    if budget_max is not None:
        # « Mon budget » : prix d'achat max admissible (charge foncière SUPPORTABLE, M22-A) ≤ budget.
        # score_e.charge_supportable = bilan à rebours (Estimé). Rend le preset « Mon budget » réel.
        conds.append("EXISTS (SELECT 1 FROM score_e sb WHERE sb.idu = p.idu AND sb.estimable"
                     " AND sb.charge_supportable <= :f_budget)")
        params["f_budget"] = budget_max
    if charge_min is not None:   # charge foncière supportable — borne basse (tranches)
        conds.append("EXISTS (SELECT 1 FROM score_e sc1 WHERE sc1.idu = p.idu AND sc1.estimable"
                     " AND sc1.charge_supportable >= :f_chmin)")
        params["f_chmin"] = charge_min
    if charge_max is not None:
        conds.append("EXISTS (SELECT 1 FROM score_e sc2 WHERE sc2.idu = p.idu AND sc2.estimable"
                     " AND sc2.charge_supportable <= :f_chmax)")
        params["f_chmax"] = charge_max
    if prix_marche_min is not None:   # prix marché DVF (€/m² terrain, dernière mutation de LA parcelle)
        conds.append("EXISTS (SELECT 1 FROM v_parcel_dvf_last dl1 WHERE dl1.idu = p.idu"
                     " AND dl1.prix_m2_terrain >= :f_pmmin)")
        params["f_pmmin"] = prix_marche_min
    if prix_marche_max is not None:
        conds.append("EXISTS (SELECT 1 FROM v_parcel_dvf_last dl2 WHERE dl2.idu = p.idu"
                     " AND dl2.prix_m2_terrain <= :f_pmmax)")
        params["f_pmmax"] = prix_marche_max
    if marche_fiable:
        # M103 P1 (défaut M100 n°1) : « fiable » = le seuil de la DOCTRINE, lu du profil
        # secteur_dossier (config/dvf_profils.yaml, n≥8 — sous n≈8 la médiane oscille ±44 %,
        # mesuré MANDAT_DVF). L'ancien 3 local étiquetait 29 228 parcelles « fiables » sur un
        # échantillon que notre propre mesure déclare instable. Un critère, un endroit.
        from ..marche_service import DVF_SECTEUR_DOSSIER, profil_meta
        conds.append("EXISTS (SELECT 1 FROM dvf_secteur_medianes dm WHERE dm.secteur = left(p.idu, 10)"
                     " AND dm.n_ventes >= :f_marche_seuil)")
        params["f_marche_seuil"] = int(profil_meta(DVF_SECTEUR_DOSSIER).get("seuil_effectif") or 8)
    if ca_min is not None:
        # bilan CA indicatif : prix de sortie neuf sectoriel × SDP résiduelle (Estimé, hors coûts).
        conds.append("EXISTS (SELECT 1 FROM parcel_residuel rca JOIN dvf_prix_sortie_neuf sn"
                     " ON sn.cle = left(p.idu, 10) WHERE rca.parcel_id = p.id AND rca.cause IS NULL"  # M125
                     " AND rca.sdp_residuelle_m2 * sn.prix_m2_neuf >= :f_camin)")
        params["f_camin"] = ca_min
    if mode_b_rentable:
        # Mode B rentable AU PARAMÈTRE COURANT (curseur session : travaux/loyer/rendement). Même
        # forme que la fiche (M44) : achat_max = loyer_annuel / rendement − travaux ; rentable si
        # achat_max ≥ prix probable du foncier. SDP ≈ surface exploitable (Estimé). Défauts sûrs.
        conds.append(
            "EXISTS (SELECT 1 FROM parcel_residuel rmb JOIN score_e smb ON smb.idu = p.idu"
            " WHERE rmb.parcel_id = p.id AND smb.estimable AND rmb.sdp_residuelle_m2 > 0"
            " AND (rmb.sdp_residuelle_m2 * :f_loyer * 12.0 / (:f_rend / 100.0)"
            "      - rmb.sdp_residuelle_m2 * :f_travaux) >= smb.prix_probable)")
        params["f_loyer"] = modeb_loyer_m2 if modeb_loyer_m2 is not None else 12.21
        params["f_rend"] = modeb_rendement_pct if modeb_rendement_pct is not None else 6.0
        params["f_travaux"] = modeb_travaux_m2 if modeb_travaux_m2 is not None else 1200.0
    return (" AND " + " AND ".join(conds)) if conds else "", params


@dataclass
class FiltreCriteres:
    """M45 (P1) — critères composables du filtrage unifié. UN SEUL point d'entrée des filtres :
    les endpoints s'y adossent, et une nouvelle facette (P2) s'ajoute ICI + dans `_q_v2_where`,
    puis coule partout. Les champs deviennent des query-params (FastAPI `Depends`)."""
    source: str | None = None
    commune: str | None = None
    surface_min: int | None = None
    surface_max: int | None = None
    sdp_min: int | None = None
    evenement: bool = False
    flags: str | None = None
    communes: str | None = None
    flags_exclus: str | None = None
    tiers: str | None = None
    hors_copro: bool = False
    veille: bool = False
    personne_morale: bool = False
    zonage: str | None = None
    # FILTRES-FIX-1 (lot 4) — champs `defisc_active` / `pc_caduc` / `marge_min` retirés (morts,
    # doublons des signaux `defisc`/`permis_caduc` ou sans aucun appelant).
    # M45 (P2a) — barre niveau 1 + tiroir « Puis-je construire ? »
    sdp_max: int | None = None
    constructibilite: str | None = None
    etat_sol: str | None = None
    capacite_min: int | None = None
    zone_plu: str | None = None
    # FAISABILITE-1 (lot B) — groupe « Capacité » : destination autorisée (sous-destination R151-28,
    # slug). Écarte les parcelles dont la zone INTERDIT la destination au règlement (plu_destinations
    # validées) ; « calibration en cours » (non calibrée / non lue) = NON filtrée (dit tel quel).
    # Traitée à l'endpoint /filtre (accès base pour lever les verdicts), pas dans _q_v2_where (pur).
    destination: str | None = None
    # M45 (P2d) — tiroirs éco / mutation / propriété / veille
    sous_densite: bool = False
    mult_min: float | None = None
    rang_max: int | None = None
    renouvellement: bool = False
    division_or: bool = False
    proprietaire_type: str | None = None
    droits_residuels: str | None = None   # M129-D P3 : 'encore' / 'maximum' (fait M125)
    etat_societe: str | None = None
    copro: str | None = None
    npnru: bool = False
    adresse_absente: bool = False
    # M45-B (Lot 1+2) — tiroir Économie + curseur mode B (paramètres de session)
    budget_max: int | None = None
    charge_min: int | None = None
    charge_max: int | None = None
    prix_marche_min: int | None = None
    prix_marche_max: int | None = None
    marche_fiable: bool = False
    ca_min: int | None = None
    mode_b_rentable: bool = False
    modeb_travaux_m2: float | None = None
    modeb_loyer_m2: float | None = None
    modeb_rendement_pct: float | None = None
    # M55-D stage 6 — SIGNAUX DE VIE (CSV parmi : procedure, permis_actif, permis_caduc,
    # defisc, pm_privee, friche, assemblage, succession). OU dans le groupe, ET avec le reste.
    signaux: str | None = None
    # K1 (rattrapage KelFoncier) — FILTRES PROPRIÉTAIRE PERSONNE MORALE (données DGFiP millésime
    # 2025 + INPI RNE, déjà en base). denomination (autocomplétion), siren (CSV), forme juridique
    # (CSV de codes réels), APE (CSV de codes NAF réels via SIRENE — SOURCES-3 lot 0.1), nb dirigeants.
    pm_denom: str | None = None
    pm_siren: str | None = None
    pm_forme: str | None = None
    pm_ape: str | None = None
    pm_dirig_min: int | None = None
    pm_dirig_max: int | None = None
    # KELFONCIER-FIX-1 (Lot B) — tranche d'âge du dirigeant (CSV parmi moins50 / 50_69 / 70plus).
    pm_age: str | None = None
    # COUCHES-2 point 4 — statut ZFANG (renforce/standard) et FRR (totalite/partie/hors), CSV.
    zfang: str | None = None
    frr: str | None = None
    # KELFONCIER-FIX-1 (Lot D) — filtres bâti : hauteur LiDAR faîtage (m) et emprise bâtie (%).
    hauteur_min: float | None = None
    hauteur_max: float | None = None
    emprise_min: int | None = None
    emprise_max: int | None = None
    emprise_sature: bool = False   # CHASSE-INVARIANTS-FIX-1 (Lot 1, E-01) — « Saturé » (taux > 100 %)
    # PERIMETRE-1 — filtre « Périmètre » : point (lon/lat WGS84) + rayon en mètres. Query-params
    # `perimetre_lon` / `perimetre_lat` / `perimetre_rayon` (noms = ces champs, via Depends). Le libellé
    # d'adresse n'est PAS un champ serveur : le filtre ne dépend que du point et du rayon.
    perimetre_lon: float | None = None
    perimetre_lat: float | None = None
    perimetre_rayon: int | None = None
    # EPF-1 — filtre « Terrains EPF » (propriété actuelle) : 'seulement' | 'exclure' | None.
    epf: str | None = None
    # CLASSEMENT-USAGE-1 — tri par usage « À construire » : ne garde que les parcelles où l'on peut
    # RÉELLEMENT bâtir (zone ouverte ET SDP restante > 0, MÊME règle que `potentiel_batir`). Exprimé
    # en prédicat (EXISTS) → coule dans le compteur, la page ET la liste d'IDU de la carte à l'identique.
    a_construire: bool = False
    # COCORICO-4 (lot M, temps 2) — case « Afficher les voiries et espaces communs » (défaut faux :
    # les parcelles marquées parcel_voirie sont masquées des listes). Query-param `afficher_voiries`.
    afficher_voiries: bool = False

    def where(self) -> tuple[str, dict]:
        w, p = self._where_base()
        if self.a_construire:
            from ..faisabilite.potentiel_batir import where_a_construire
            w = f"{w}{where_a_construire('p')}"
        return w, p

    def _where_base(self) -> tuple[str, dict]:
        return _q_v2_where(self.source, self.surface_min, self.surface_max,
                           self.sdp_min, self.evenement, self.flags, self.communes, self.flags_exclus,
                           self.tiers, self.hors_copro, self.veille, self.personne_morale,
                           self.zonage,
                           self.sdp_max, self.constructibilite, self.etat_sol, self.capacite_min,
                           self.zone_plu, self.sous_densite, self.mult_min, self.rang_max,
                           self.renouvellement, self.division_or, self.proprietaire_type,
                           self.etat_societe, self.copro, self.npnru, self.adresse_absente,
                           self.budget_max, self.charge_min, self.charge_max, self.prix_marche_min,
                           self.prix_marche_max, self.marche_fiable, self.ca_min, self.mode_b_rentable,
                           self.modeb_travaux_m2, self.modeb_loyer_m2, self.modeb_rendement_pct,
                           signaux=self.signaux,
                           droits_residuels=self.droits_residuels,
                           pm_denom=self.pm_denom, pm_siren=self.pm_siren, pm_forme=self.pm_forme,
                           pm_ape=self.pm_ape, pm_dirig_min=self.pm_dirig_min, pm_dirig_max=self.pm_dirig_max,
                           pm_age=self.pm_age,
                           zfang=self.zfang, frr=self.frr,
                           hauteur_min=self.hauteur_min, hauteur_max=self.hauteur_max,
                           emprise_min=self.emprise_min, emprise_max=self.emprise_max,
                           emprise_sature=self.emprise_sature,
                           perimetre_lon=self.perimetre_lon, perimetre_lat=self.perimetre_lat,
                           perimetre_rayon=self.perimetre_rayon,   # PERIMETRE-1
                           epf=self.epf,   # EPF-1
                           afficher_voiries=self.afficher_voiries)   # COCORICO-4 (lot M)

    def cache_key(self) -> tuple:
        return ("filtre", self.source, self.commune, self.surface_min,
                self.surface_max, self.sdp_min, self.evenement, self.flags, self.communes,
                self.flags_exclus, self.tiers, self.hors_copro, self.veille,
                self.personne_morale, self.zonage,
                self.sdp_max, self.constructibilite, self.etat_sol, self.capacite_min, self.zone_plu,
                self.sous_densite, self.mult_min, self.rang_max, self.renouvellement, self.division_or,
                self.proprietaire_type, self.etat_societe, self.copro, self.npnru, self.adresse_absente,
                self.budget_max, self.charge_min, self.charge_max, self.prix_marche_min,
                self.prix_marche_max, self.marche_fiable, self.ca_min, self.mode_b_rentable,
                self.modeb_travaux_m2, self.modeb_loyer_m2, self.modeb_rendement_pct,
                self.signaux, self.droits_residuels,
                self.pm_denom, self.pm_siren, self.pm_forme, self.pm_ape,
                self.pm_dirig_min, self.pm_dirig_max, self.pm_age, self.zfang, self.frr, self.a_construire,
                self.hauteur_min, self.hauteur_max, self.emprise_min, self.emprise_max,   # KELFONCIER-FIX-1 Lot D
                self.emprise_sature,   # CHASSE-INVARIANTS-FIX-1 (Lot 1, E-01) — « Saturé »
                self.perimetre_lon, self.perimetre_lat, self.perimetre_rayon,   # PERIMETRE-1
                self.epf,   # EPF-1
                self.afficher_voiries,   # COCORICO-4 (lot M)
                self.destination)   # FAISABILITE-1 lot B — la destination reste le DERNIER élément de la clé (test faisabilite1_capacite)


@app.get("/parcels")
def list_parcels(commune: str | None = None,
                 limit: int = Query(100, ge=1, le=1000), offset: int = Query(0, ge=0),
                 source: str | None = None,
                 surface_min: int | None = None, surface_max: int | None = None,
                 sdp_min: int | None = None, evenement: bool = False,
                 flags: str | None = None, communes: str | None = None,
                 flags_exclus: str | None = None,
                 tiers: str | None = None,
                 hors_copro: bool = False, veille: bool = False,
                 personne_morale: bool = False, zonage: str | None = None,
                 sort: str | None = Query(None, pattern="^(v|rang|mult|surface|commune)$"),
                 db: Session = Depends(get_db)) -> list[dict]:
    """Liste PAGINÉE (commune OU île entière), pilotée par le scoring v2.

    M5.1 — le scoring v2 PILOTE : périmètre par défaut = univers v2 HORS étage 0 du run
    servi ; tri par défaut = rang P. Filtres v2 : `tiers`, `hors_copro`, `veille`, etc.

    M45 (P1) : `source` (run q_v*) est REQUIS. L'ancien repli sans `source` lisait la table
    morte `parcel_evaluations` en IGNORANT tous les filtres (piège dormant) — il renvoie
    désormais un 404 explicite au lieu de mentir en silence. Params `statuts`/`v_signal`/
    `brulantes` retirés (sources mortes)."""
    if not (source and source.startswith("q_v")):
        raise HTTPException(status_code=404,
                            detail="source requise : préciser ?source=<run q_v*> (run servi)")
    extra, extra_params = _q_v2_where(source, surface_min, surface_max,
                                      sdp_min, evenement, flags, communes, flags_exclus,
                                      tiers, hors_copro, veille,
                                      personne_morale, zonage)
    return _q_v2_list(db, commune, limit, offset, run_label=source,
                      extra_where=extra, extra_params=extra_params, sort=sort)


# SUITE-1 S7 — `/parcels/export.csv` SUPPRIMÉ (code + endpoint sans appelant). L'export CSV de la
# liste avait été retiré du front en RETOURS-7 Z11 (décision Vic) ; l'endpoint survivait sans aucun
# appelant (grep front : 0). Les exports CSV du PROJET (`/projets/{id}/export.csv`) et des SIGNALEMENTS
# (`/signalements/export.csv`) sont DISTINCTS et conservés (toujours servis).


_TIERS_HAUTS_SQL = "s.tier IN ('brulante', 'chaude', 'priorite', 'a_suivre')"


def _tiers_hauts_commune(db: Session, source: str, commune: str):
    vivant = _cadastre_disparue.filtre_vivant_sql(db, "p")
    return db.execute(text(f"""
        SELECT count(*) AS chaudes, count(DISTINCT pm.siren) AS dossiers
        FROM parcel_p_score_v2 s JOIN parcels p ON p.idu = s.parcelle_id
        LEFT JOIN parcelle_personne_morale pm ON pm.idu = p.idu
        WHERE s.run_id = :run AND {_TIERS_HAUTS_SQL} AND p.commune = :c{vivant}
        HAVING count(*) > 0 OR EXISTS (SELECT 1 FROM parcels p WHERE p.commune = :c{vivant})
    """), {"run": source, "c": commune}).mappings().first()


def _communes_data(db: Session, source: str) -> list[dict]:
    """Compteurs par commune (tiers du run servi) — POINT DE CALCUL UNIQUE, mémoïsé 5 min.
    Consommé par /communes (sélecteur et marqueurs carte). La fiche utilise le même
    prédicat de tiers hauts sur la seule commune demandée.

    M35 Lot D : « chaudes » = brûlantes + chaudes du run servi (même convention que /stats) ;
    `evaluees` = parcelles présentes au run servi."""
    def _compute() -> list[dict]:
        _vivant = _cadastre_disparue.filtre_vivant_sql(db, "p")  # FIX-1 Lot 2 : parc vivant (résilient test)
        rows = db.execute(text(
            f"""
            SELECT p.commune,
                   substring(min(p.idu) from 1 for 5)                       AS insee,
                   count(*)                                                 AS parcelles,
                   count(*) FILTER (WHERE {_TIERS_HAUTS_SQL}) AS chaudes,
                   count(DISTINCT pm.siren) FILTER (WHERE {_TIERS_HAUTS_SQL}
                         AND pm.siren IS NOT NULL)                          AS dossiers,
                   count(*) FILTER (WHERE {_TIERS_HAUTS_SQL}
                         AND pm.siren IS NULL)                              AS chaudes_sans_identite,
                   count(s.parcelle_id)                                     AS evaluees,
                   ST_XMin(ST_Extent(p.geom)) AS x1, ST_YMin(ST_Extent(p.geom)) AS y1,
                   ST_XMax(ST_Extent(p.geom)) AS x2, ST_YMax(ST_Extent(p.geom)) AS y2
            FROM parcels p
            LEFT JOIN parcel_p_score_v2 s ON s.parcelle_id = p.idu AND s.run_id = :run
            LEFT JOIN parcelle_personne_morale pm ON pm.idu = p.idu
            WHERE true{_vivant}   -- FIX-1 Lot 2 : sélecteur = parc vivant (comme la carte)
            GROUP BY p.commune ORDER BY 4 DESC, 3 DESC
            """), {"run": source}).mappings().all()
        # cas documenté (pré-vol île) : Saint-Philippe est au RNU — pas de PLU opposable,
        # capacité non calculable ; le front affiche ce bandeau plutôt qu'un score creux muet
        notes = {"Saint-Philippe": "RNU — pas de PLU opposable : capacité non calculable, "
                                   "signaux qualité/accessibilité seuls"}
        return [{
            "commune": r["commune"], "insee": r["insee"], "parcelles": int(r["parcelles"]),
            "chaudes": int(r["chaudes"] or 0), "dossiers": int(r["dossiers"] or 0),
            "chaudes_sans_identite": int(r["chaudes_sans_identite"] or 0),
            "evaluees": int(r["evaluees"] or 0),
            "bbox": [r["x1"], r["y1"], r["x2"], r["y2"]],
            "note": notes.get(r["commune"]),
        } for r in rows]
    return _mem_cached(("communes", source), 300.0, _compute)


@app.get("/communes")
def list_communes(source: str | None = None, db: Session = Depends(get_db)) -> list[dict]:
    """Les 24 communes pour le SÉLECTEUR : nom, INSEE, volumétrie, chaudes, bbox (recadrage
    carte). Trié par nombre de chaudes décroissant. Source unique : _communes_data."""
    return _communes_data(db, source or runs.current())


def _foncier_commune(db: Session, commune: str) -> dict:
    """M83 C1 — LE FONCIER DE LA COMMUNE (le produit). Métriques CALCULÉES réutilisées des points de
    calcul EXISTANTS (M79 : `ligne2_terrain_zone` pour le prix terrain nu, `ligne6_offre_engagee` pour
    les permis 12 mois) — aucun recalcul. Les comptes (parcelles, surface, zonage, évaluées, sans-zonage,
    mutations 12 m) sont des AGRÉGATS DIRECTS sur les tables (pas la duplication d'une métrique calculée).
    « UNKNOWN » n'existe pas comme statut : c'est l'absence de zonage publié au GPU (→ écartée)."""
    from ..faisabilite.marche_commune import ligne2_terrain_zone, ligne6_offre_engagee

    def scal(sql: str):
        return db.execute(text(sql), {"c": commune, "r": runs.current()}).scalar()

    # CIRCUIT-2 lot 1.6 — le compte de parcelles est calculé par le moteur nommé `commune_compteurs`
    # (id registre n_parcelles_commune) : ce robinet ne calcule plus, il appelle.
    from ..registre.moteurs.commune import compte_parcelles_commune
    n_parcelles = compte_parcelles_commune(db, commune)
    # CHASSE-INVARIANTS-FIX-1 Lot 8 (E-12) — surface_ha sur le MÊME parc que n_parcelles : le PARC
    # VIVANT. Sans ce filtre, la surface sommait aussi les parcelles disparues (fusionnées/redécoupées)
    # → +153 ha fantômes à Saint-Paul, +120 à Saint-André (22/24 communes), alors que n_parcelles les
    # excluait. Même garde-fou (filtre_vivant_sql) que le compteur.
    _vivant = _cadastre_disparue.filtre_vivant_sql(db, "parcels")
    surface_ha = db.execute(text(
        f"SELECT round((sum(surface_m2) / 10000.0)::numeric)::int FROM parcels WHERE commune = :c{_vivant}"),
        {"c": commune}).scalar()
    # OUTILS-6 C1 → CIRCUIT-1 lot 2.1 — la RÉPARTITION DU ZONAGE (parts de SURFACE, somme = 100 %)
    # est désormais calculée par LE moteur unique registre/moteurs/zonage.py (ids part_zone_*_pct) :
    # ce robinet ne calcule plus, il demande. La définition (les parts de parcelles ne représentent
    # pas le territoire) vit dans le moteur.
    from ..registre.moteurs.zonage import parts_zonage_surface
    zonage = parts_zonage_surface(db, commune)
    evaluees = scal("SELECT count(*) FROM parcels p JOIN parcel_p_score_v2 s ON s.parcelle_id = p.idu "
                    "WHERE p.commune = :c AND s.run_id = :r") or 0
    sans_zonage = scal("SELECT count(*) FROM parcels p WHERE p.commune = :c AND NOT EXISTS "
                       "(SELECT 1 FROM parcel_zone_plu z WHERE z.idu = p.idu)") or 0
    # 12 DERNIERS MOIS DE DONNÉES de la commune (pas relatif à now() : DVF est publié avec retard,
    # une fenêtre calendaire donnerait un volume partiel trompeur).
    # MANDAT_DVF-B — SIGNAL d'agrégat COMMUNE (un COMPTE de mutations, PAS un prix de parcelle) : reste
    # HORS marche_service et hors profils (ne pas mélanger deux grandeurs). Jamais lu comme un €/m².
    # CIRCUIT-2 lot 1.6 — calculé par le moteur nommé `commune_compteurs` (id mutations_12m_n).
    from ..registre.moteurs import commune as _moteur_commune
    mutations_12m = _moteur_commune.mutations_12m(db, commune)
    terrain = ligne2_terrain_zone(db, commune)     # point de calcul M79 (réutilisé, pas recréé)
    offre = ligne6_offre_engagee(db, commune)      # permis 12 mois (Sitadel), réutilisé
    # OUTILS-6 C2 — STOCK FONCIER : parcelles brûlantes + chaudes du run servi, EN PARCELLES ET EN HA
    # (même définition et même run que la colonne « stock » du comparateur → le compte est identique
    # des deux côtés, la maquette demandant d'afficher LES DEUX unités depuis la même requête).
    stock = db.execute(text(
        "SELECT count(*) n, coalesce(sum(p.surface_m2), 0) m2 FROM parcel_p_score_v2 s "
        "JOIN parcels p ON p.idu = s.parcelle_id WHERE p.commune = :c AND s.run_id = :r "
        "AND s.tier IN ('brulante', 'chaude', 'priorite', 'a_suivre')"), {"c": commune, "r": runs.current()}).mappings().first()
    return {
        "n_parcelles": int(n_parcelles),
        "surface_ha": int(surface_ha) if surface_ha is not None else None,
        "repartition_zonage": zonage,
        "stock_opportunites": {"n": int(stock["n"]), "ha": round(float(stock["m2"]) / 10000)},
        "classement": {"evaluees": int(evaluees), "sans_zonage": int(sans_zonage),
                       "raison_sans_zonage": "zonage non publié au GPU"},
        "prix_terrain_nu": {"par_zone": (terrain.get("valeurs") or {}).get("par_zone"),
                            "calculable": terrain.get("calculable"), "motif": terrain.get("motif"),
                            "seuil_n": 10, "etiquette": terrain.get("etiquette")},
        "mutations_12m": int(mutations_12m),
        "permis_12m": {"n": (offre.get("valeurs") or {}).get("permis_12m") or 0,
                       "reserve": "accordés seulement (les refus et abandons ne sont pas publiés)"},
    }


# FICHE-COMMUNE-2 (C1) — CACHE de la fiche commune. L'assemblage (`_compute_commune_contexte`)
# coûte 20–27 s (mesuré) : comparateur 6-joins, Radar, Filosofi spatial, densifiables, 8 requêtes
# foncier, PPR spatial… Le job nocturne `fiche-commune-cache` (registre CRON) précalcule le payload
# ENTIER par commune et l'écrit ici ; l'endpoint le SERT tel quel (lecture jsonb = quelques ms). La
# date du calcul (`computed_at`) part au front pour le pied « compteurs précalculés le … ». Cache
# MANQUANT → calcul en direct (honnête, lent) en attendant le prochain job — jamais un faux zéro.
_CONTEXTE_CACHE_DDL = """
CREATE TABLE IF NOT EXISTS commune_contexte_cache (
  commune varchar(160) PRIMARY KEY,
  insee varchar(5),
  payload jsonb NOT NULL,
  computed_at timestamptz NOT NULL DEFAULT now()
)
"""


def _ensure_contexte_cache(db: Session) -> None:
    from .exposition_commune import assurer_cache
    assurer_cache(db)
    db.execute(text(_CONTEXTE_CACHE_DDL))
    # COHERENCE-FIX-1 (lot A) — chaque ligne porte SA clé de fraîcheur (run servi + résiduel servi +
    # millésimes sources + version du code). Clé ≠ attendue → l'entrée est INVALIDE : l'endpoint la
    # recalcule à la lecture (et la re-stocke), `labuse rebuild` la régénère en lot. C'est le
    # correctif RACINE du FAUX-CLIENT n° 1 (aléa mvt de terrain servi 5 mois périmé sans le dire).
    # RECETTE-PROD-1 (11) — garde par EXISTENCE de colonne (information_schema, lecture sans verrou)
    # avant l'ALTER : un `ALTER … ADD COLUMN IF NOT EXISTS` reste un no-op MAIS exige quand même un
    # ACCESS EXCLUSIVE ; cet endpoint est appelé à CHAQUE ouverture de fiche commune → en prod
    # (workers + lecteurs concurrents sur la table) le no-op se met en file derrière un lecteur,
    # atteint le statement_timeout API (60 s) et renvoie 500 (« fiche commune ne s'ouvre pas »).
    # La colonne existant déjà partout, ce test rend la DDL morte au chemin chaud (cf. BOOT-VERROU-1).
    if not db.execute(text(
            "SELECT 1 FROM information_schema.columns WHERE table_name='commune_contexte_cache' "
            "AND column_name='cle_fraicheur'")).first():
        db.execute(text("ALTER TABLE commune_contexte_cache ADD COLUMN cle_fraicheur text"))


def _contexte_cache_json(payload: dict) -> str:
    """Sérialise le payload contexte en JSON tolérant (Decimal/date/datetime → primitives)."""
    import json as _json
    from datetime import date as _date, datetime as _dt
    from decimal import Decimal as _Dec

    def _default(o):
        if isinstance(o, _Dec):
            return float(o)
        if isinstance(o, (_date, _dt)):
            return o.isoformat()
        raise TypeError(f"non sérialisable : {type(o)}")
    return _json.dumps(payload, ensure_ascii=False, default=_default)


def rafraichir_contexte_cache(db: Session, commune: str) -> None:
    """FICHE-COMMUNE-2 (C1) — (re)calcule et STOCKE le payload contexte d'une commune. Point d'écriture
    UNIQUE (job nocturne + « lançable à la main »). Idempotent (upsert), non destructif ailleurs."""
    _ensure_contexte_cache(db)
    from ..fraicheur_caches import empreinte_attendue
    cle = empreinte_attendue(db)
    payload = _compute_commune_contexte(db, commune)
    _enregistrer_contexte_cache(db, commune, payload, cle)


def _enregistrer_contexte_cache(db: Session, commune: str, payload: dict, cle: str) -> None:
    db.execute(text(
        "INSERT INTO commune_contexte_cache (commune, insee, payload, computed_at, cle_fraicheur) "
        "VALUES (:c, :i, CAST(:p AS jsonb), now(), :k) "
        "ON CONFLICT (commune) DO UPDATE SET insee = EXCLUDED.insee, "
        "payload = EXCLUDED.payload, computed_at = now(), cle_fraicheur = EXCLUDED.cle_fraicheur"),
        {"c": commune, "i": payload.get("insee"), "p": _contexte_cache_json(payload),
         "k": cle})


@app.get("/communes/{commune}/contexte")
def commune_contexte(commune: str, db: Session = Depends(get_db),
                     request: Request = None, trace: int = 0) -> dict:
    """VOLET CONTEXTE COMMUNE — servi depuis le CACHE `commune_contexte_cache` (précalculé chaque nuit
    par le job `fiche-commune-cache`) : ouverture < 500 ms. `cache_calcule_le` = date du calcul (pied
    de fiche). Cache absent (base neuve, avant 1er job) → calcul EN DIRECT, lent mais jamais un faux
    zéro (`cache_calcule_le` = null → le front dit « calcul en direct »)."""
    from ..communes import insee_officiel, nom_officiel
    insee = insee_officiel(commune)
    if not insee:
        raise HTTPException(404, f"Commune inconnue : {commune}")
    commune = nom_officiel(insee)
    _ensure_contexte_cache(db)
    hit = db.execute(text(
        "SELECT payload, computed_at, cle_fraicheur FROM commune_contexte_cache WHERE commune = :c"),
        {"c": commune}).mappings().first()
    # COHERENCE-FIX-1 (lot A) — CLÉ DE FRAÎCHEUR vérifiée À LA LECTURE : si une dépendance a bougé
    # (bascule de run, residuel-serve, millésime de source, nouveau code), l'entrée est INVALIDE —
    # on la recalcule et on la RE-STOCKE ici même (seul le premier lecteur paie, ~20 s), au lieu de
    # servir des mois de retard en silence (FAUX-CLIENT n° 1 : aléa mvt 0,1 % au lieu de 100 %).
    from ..fraicheur_caches import empreinte_attendue
    if hit and hit["cle_fraicheur"] != empreinte_attendue(db):
        # OUTIL-COMMUNES-FIX-13 LOT 4 (ask 1/2) — le rafraîchissement sur clé périmée RECALCULE tout le
        # payload (dont le tableau des 24 communes) sur la requête du lecteur : « à froid » + contention,
        # il expire. On le TENTE, mais sur expiration/conflit on ROLLBACK PROPREMENT et on SERT LE RÉSULTAT
        # DÉJÀ CALCULÉ (le `hit` en place, DATÉ par computed_at — le front dit « compteurs précalculés le … » :
        # stale DATÉ, jamais un faux zéro NI un 500). La fraîcheur se rétablit dès que la base respire (ou au
        # prochain job nocturne `fiche-commune-cache`).
        try:
            rafraichir_contexte_cache(db, commune)
            db.commit()
            hit = db.execute(text(
                "SELECT payload, computed_at, cle_fraicheur FROM commune_contexte_cache WHERE commune = :c"),
                {"c": commune}).mappings().first()
        except Exception as exc:  # noqa: BLE001 — annulation PROPRE : la requête qui expire ne 500 pas
            db.rollback()
            if connexions_saturees(exc):
                raise
            logging.getLogger("labuse.api").warning(
                "contexte commune %s : rafraîchissement différé (%s) — cache DATÉ servi (pas de 500)",
                commune, type(exc).__name__)
    if hit:
        # RETOURS-12 O8 — les indicateurs PARTAGÉS avec le tableau des 24 communes (comparable :
        # permis 5 ans, prix neuf, prix ancien, vélocité, stock · + SRU) sont resservis LIVE depuis
        # le MÊME moteur (comparateur.raw_rows / commune_contexte_sru) que le tableau. Le cache
        # nocturne les FIGEAIT → l'utilisateur voyait deux chiffres divergents (ex. St-Denis prix neuf
        # 4 998 live vs 4 275 cache ; permis 5 ans décalés par la fenêtre glissante). Un seul moteur,
        # deux écrans d'accord. Les blocs lourds/statiques (population, risques, ANRU…) restent cachés.
        payload = {**_rafraichir_partages(db, commune, dict(hit["payload"])),
                   "cache_calcule_le": hit["computed_at"].isoformat()}
    else:
        # Cache ABSENT (base neuve / avant 1er job) → calcul EN DIRECT. Chaque bloc est isolé
        # (_contexte_bloc) : une requête lourde qui expire dégrade SON bloc. Si une requête LÉGÈRE
        # précoce expire quand même, on ROLLBACK proprement et on rend un 503 honnête (« réessayez »)
        # plutôt qu'un 500 à transaction avortée (FIX-13 LOT 4 — annulation propre).
        try:
            cle = empreinte_attendue(db)
            transaction = db.get_transaction()
            payload = _compute_commune_contexte(db, commune)
            # Un bloc en erreur fait un rollback puis laisse les suivants s'afficher.
            # Servir cette fiche partielle sans la figer pour les prochains lecteurs.
            if payload.get("insee") and transaction is db.get_transaction():
                _enregistrer_contexte_cache(db, commune, payload, cle)
            payload = {**payload, "cache_calcule_le": None}
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            if connexions_saturees(exc):
                raise
            logging.getLogger("labuse.api").warning(
                "contexte commune %s : calcul direct indisponible (%s) — 503 réessayez (pas de 500)",
                commune, type(exc).__name__)
            raise HTTPException(503, "Contexte commune en cours de calcul (base froide) — réessayez "
                                     "dans un instant.") from exc
    if trace:
        # CIRCUIT-1 lot 1.4 — MODE TRAÇAGE (admin seulement, 403 sinon) : tampon de chaque chiffre
        # déclaré pour les 15 cartes de la fiche commune (registre.robinets fiche_commune_*).
        from .auth import exiger_admin
        from .. import registre
        exiger_admin(request)
        cids = sorted({cid for rid, r in registre.ROBINETS.items()
                       if rid.startswith("fiche_commune") for cid in r.chiffres})
        payload["_trace"] = registre.tampons_pour(db, cids)
    return payload


def _rafraichir_partages(db: Session, commune: str, payload: dict) -> dict:
    """RETOURS-12 O8 — réinjecte dans le payload caché les indicateurs PARTAGÉS avec le comparateur,
    calculés LIVE (source unique raw_rows + commune_contexte_sru) → la fiche et le tableau ne peuvent
    plus diverger. Idempotent, sans effet sur les blocs statiques."""
    # COMMUNE-RANGEMENT-1 lot 3 — un cache nocturne antérieur au lot transporte encore `acquisitions_pm`
    # (retirée du calcul). On la retire aussi du payload caché : plus aucune fiche ne la transporte.
    payload.pop("acquisitions_pm", None)
    # Une ancienne entrée peut avoir été calculée sans classement et sans INSEE.
    from ..communes import insee_officiel
    from . import fiche_commune
    insee = insee_officiel(commune)
    payload["insee"] = insee
    try:
        with db.begin_nested():
            payload["plu_statut"] = fiche_commune.plu_statut(db, insee, commune)
    except Exception as exc:
        if connexions_saturees(exc):
            raise
        _FICHE_LOG.warning("Urbanisme indisponible pour %s (%s)", commune, type(exc).__name__)
        payload["plu_statut"] = dict(fiche_commune._FALLBACK["plu_statut"])

    try:
        from .fiche_commune import comparable as _comparable
        live = _comparable(db, commune)
        if live is not None:
            payload["comparable"] = live
            pb = payload.get("permis_bloc")
            if isinstance(pb, dict):
                payload["permis_bloc"] = {**pb, "permis_5a": live.get("permis_5a")}
        # RETOURS-12 O8 — le SRU se lit par INSEE (comme le tableau), plus par NOM : le join par nom
        # était sensible à la casse (« La Plaine-Des-Palmistes » en base SRU vs « …-des-… » côté parcels)
        # → la fiche perdait le SRU d'une commune que le tableau, lui, servait. Repli nom si INSEE absent.
        # RETOURS-12 O8 — le DÉFICIT (objectif − taux, en points) est calculé EN SQL (numeric), la MÊME
        # arithmétique que la colonne « Déficit SRU (pts) » du tableau — sinon un arrondi float au point
        # 0,05 (Saint-Louis 5,35) faisait diverger la fiche (5,4) du tableau (5,3). Servi, plus recalculé côté front.
        # MÊME arithmétique que comparateur.py : greatest(...) EN SQL (numeric), puis round(float(x), 1)
        # EN PYTHON — pas round() SQL (half-up) qui redonnerait 5,4 là où le tableau donne 5,3.
        _sru_sql = "SELECT *, greatest(objectif_pct - taux_lls, 0) AS deficit_brut FROM commune_contexte_sru WHERE "
        sru = None
        if insee:
            sru = db.execute(text(_sru_sql + "insee = :i"), {"i": insee}).mappings().first()
        if not sru:
            sru = db.execute(text(_sru_sql + "lower(commune) = lower(:c)"), {"c": commune}).mappings().first()
        if sru:
            d = dict(sru); d.pop("importe_le", None)
            db_ = d.pop("deficit_brut", None)
            d["deficit"] = round(float(db_), 1) if db_ is not None else None
            payload["sru"] = d
        # RECETTE-4 U1/U2 — la taxe foncière (TFPB, REI) et le zonage A/B/C (DHUP) sont des
        # passe-plats bon marché (une ligne). Le CACHE nocturne les figeait à `null` (il précède
        # SOURCES-1) : un client ne voyait NI le taux foncier NI la zone de tension pourtant en base.
        # On les resservit LIVE (même doctrine O8 que comparable/SRU) → jamais périmés, toujours servis.
        from .fiche_commune import fiscalite as _fiscalite, zonage_abc as _zonage_abc, parc_social as _parc_social
        fisc = _fiscalite(db, insee)
        if fisc is not None:
            payload["fiscalite"] = fisc
        # COMMUNE-FIX-1 (D10) — le taux communal de taxe d'aménagement est un passe-plat bon marché
        # (une ligne, même source que l'outil Taxe) : re-servi LIVE, jamais périmé (doctrine O8).
        from .fiche_commune import taxe_amenagement as _taxe_amenagement
        payload["taxe_amenagement"] = _taxe_amenagement(db, insee)
        zab = _zonage_abc(db, insee)
        if zab is not None:
            payload["zonage_abc"] = zab
        # COMMUNE-RANGEMENT-1 lot 2 — le parc social RPLS est un passe-plat bon marché (une ligne) que le
        # CACHE nocturne (antérieur au lot) ignore encore : re-servi LIVE (même doctrine O8/RECETTE-4).
        psoc = _parc_social(db, insee)
        if psoc is not None:
            payload["parc_social"] = psoc
        # COMMUNE-RANGEMENT-2 lot 2 — le neuf observé (commune) est un passe-plat bon marché absent du
        # cache nocturne antérieur : re-servi live (même doctrine O8).
        from .fiche_commune import prix_neuf_observe as _pno
        pno = _pno(db, insee)
        payload["prix_neuf_observe"] = pno   # None inclus (le front affiche « — » sinon absent)
    except Exception as exc:  # une source indisponible laisse les valeurs datées du cache
        if connexions_saturees(exc):
            raise
        db.rollback()
        _FICHE_LOG.exception("fiche commune · rafraîchissement des indicateurs partagés (O8) impossible")
    return payload


# FICHE-COMMUNE-2 (C2) — SIGNAUX NOMMÉS. Le badge « signal : prudence » (retiré) venait de
# `marche_commune.market_signal` (score < 40 = liquidité DVF faible + offre Sitadel forte) : une boîte
# noire sans règle lisible, qu'un client ne peut ni contester ni adopter. On le remplace par des signaux
# dont CHACUN porte sa RÈGLE en constante nommée, et qui n'apparaissent QUE si vrais.
ZAN_SEUIL_ANS = 5              # ZAN — épuisé sous 5 ans → signal
SEUIL_PPR_PART_PCT = 30.0      # PPR — au-delà de 30 % des parcelles → signal
# (SRU : taux LLS < objectif · tendance : évolution 12 mois < 0 — seuils intrinsèques, la règle EST la comparaison)
# OUTIL-COMMUNES-FIX-1 bloquant 3 — la série Cerema ENAF INGÉRÉE : conso 2009-2024 (publiée 12/05/2025),
# donc fenêtre récente 2021-2024, terme = 2024. À BUMPER quand une série plus récente est ingérée (le
# signal ZAN DATE l'épuisement à partir de ce terme ; un horizon sans date est trompeur lu plus tard).
ZAN_SERIE_FIN = 2024
ZAN_SERIE_LABEL = "Cerema conso 2021-2024"


def _zan_horizon_ans(db: Session, insee: str | None) -> float | None:
    """Années avant épuisement de l'enveloppe ZAN (même formule que rarete.py : reste / rythme). None si
    non projetable (rythme nul / données absentes) ; 0.0 si déjà dépassé."""
    if not insee:
        return None
    r = db.execute(text(
        "SELECT (conso_2011_2021_m2 * 0.5 - conso_2021_2024_m2) / 10000.0 AS reste_ha, "
        "       conso_2021_2024_m2 / 3.0 / 10000.0 AS rythme_ha_an "
        "FROM commune_conso_enaf WHERE insee = :i"), {"i": insee}).mappings().first()
    if not r or r["rythme_ha_an"] is None or float(r["rythme_ha_an"]) <= 0 or r["reste_ha"] is None:
        return None
    reste = float(r["reste_ha"])
    return 0.0 if reste <= 0 else round(reste / float(r["rythme_ha_an"]), 1)


def _zan_signal(h: float | None, *, fin: int = ZAN_SERIE_FIN, serie: str = ZAN_SERIE_LABEL) -> dict | None:
    """OUTIL-COMMUNES-FIX-1 bloquant 3 — le signal ZAN COURT porte le mot « scénario » ET une DATE.

    Avant : « ZAN épuisé dans 1,1 an » — un futur relatif SANS date, trompeur lu en novembre 2026 alors
    que le calcul était juste au terme de la série (fin 2024). Et le budget = 50 % de la conso 2011-2021
    est une HYPOTHÈSE comparative (scénario −50 %, loi Climat & Résilience / TRACE), PAS une enveloppe
    réglementaire opposable attribuée à la commune. On exprime donc l'épuisement en ANNÉE ABSOLUE (terme
    de la série + horizon), on NOMME le scénario et on DATE la série. Fonction PURE (testable sans base).
    None si non projetable (`h is None`) ou au-delà du seuil (`h >= ZAN_SEUIL_ANS`)."""
    if h is None or h >= ZAN_SEUIL_ANS:
        return None
    corps = f"solde simulé épuisé vers {fin + int(round(h))}" if h > 0 else "solde simulé déjà dépassé"
    return {"code": "zan", "ton": "orange",
            "libelle": f"ZAN — scénario −50 % : {corps} ({serie})"}


def _sru_signal(sru: dict | None) -> dict | None:
    """OUTIL-COMMUNES-FIX-1 bloquant 2 — le signal SRU SUIT LE STATUT officiel, jamais la seule
    soustraction objectif − taux. Une commune EXEMPTÉE (obligations SRU suspendues sur la période,
    décret) ou CONFORME ne porte JAMAIS « déficitaire », même si taux < objectif — Cilaos (2,94 / 25)
    et Saint-Philippe (9,57 / 20) sont EXEMPTÉES et affichaient un faux signal rouge. Le taux, l'objectif,
    le statut et l'année restent montrés SÉPARÉMENT par la carte SRU de la fiche ; le signal est DATÉ
    (jamais un « déficitaire » intemporel — on ne prolonge pas l'exemption 2025 sans source). Renvoie le
    signal (ou None pour exemptée / conforme / donnée absente). Fonction PURE (testable sans base)."""
    if not sru or sru.get("taux_lls") is None or not sru.get("objectif_pct"):
        return None
    statut = (sru.get("statut") or "").strip().lower()
    taux, obj = float(sru["taux_lls"]), float(sru["objectif_pct"])
    import re as _re
    annees = _re.findall(r"(?:19|20)\d{2}", str(sru.get("millesime") or ""))
    an = f" · SRU {annees[-1]}" if annees else ""
    # Le STATUT officiel fait foi (M101 B2 / bloquant 2). M3 (relecture) — un statut INATTENDU (nouvelle
    # valeur de millésime, NULL, faute de frappe) ne doit JAMAIS disparaître en silence NI devenir
    # « déficitaire » par défaut : on l'affiche « statut inconnu » pour qu'il soit RELU, jamais interprété.
    if statut == "carencee":
        return {"code": "sru", "ton": "rouge",
                "libelle": f"SRU carencée ({taux:.1f} % / {obj:.0f} %){an}".replace(".", ",")}
    if statut == "deficitaire":
        return {"code": "sru", "ton": "rouge",
                "libelle": f"SRU déficitaire ({taux:.1f} % / {obj:.0f} %){an}".replace(".", ",")}
    if statut in ("exemptee", "conforme"):
        return None   # statuts BÉNINS connus → aucune alerte (statut daté porté par la carte SRU)
    return {"code": "sru", "ton": "orange",   # statut HORS référentiel → dit, jamais « déficitaire »
            "libelle": f"SRU : statut inconnu « {statut or '—'} » ({taux:.1f} % / {obj:.0f} %){an}".replace(".", ",")}


def _signaux_commune(db: Session, commune: str, insee: str | None,
                     sru: dict | None, risques: dict | None) -> list[dict]:
    """C2 — les signaux nommés de la commune (règle en constante, n'apparaissent que si VRAIS)."""
    out: list[dict] = []
    s_sru = _sru_signal(sru)
    if s_sru:
        out.append(s_sru)
    s_zan = _zan_signal(_zan_horizon_ans(db, insee))
    if s_zan:
        out.append(s_zan)
    ppr = (risques or {}).get("ppr_pct")
    if ppr is not None and float(ppr) > SEUIL_PPR_PART_PCT:   # PPR > 30 % des parcelles
        # RECETTE-PROD-1 (F) — MÊME arrondi (1 décimale) que la section Risques de la fiche commune
        # (qui affiche « 34,5 % ») : le signal arrondissait à l'entier (« 34 % ») → divergence.
        out.append({"code": "ppr", "ton": "orange",
                    "libelle": f"PPR sur {float(ppr):.1f} % des parcelles".replace(".", ",")})
    try:
        from ..faisabilite.marche_commune import ligne4_tendance
        d = (ligne4_tendance(db, commune).get("valeurs") or {}).get("delta_pct")
        if d is not None and float(d) < 0:                # tendance 12 mois < 0
            out.append({"code": "marche", "ton": "rouge",
                        "libelle": f"marché {d:.1f} % / 12 mois".replace(".", ",")})
    except Exception:  # noqa: BLE001 — signal optionnel, jamais bloquant
        pass
    return out


def _contexte_bloc(db: Session, nom: str, fn, defaut=None):
    """OUTIL-COMMUNES-FIX-13 LOT 4 — exécute un producteur de bloc ; en cas d'EXPIRATION de requête
    (statement_timeout → QueryCanceled) ou d'autre échec, fait un ROLLBACK PROPRE de la session (sinon
    la transaction reste avortée et les blocs SUIVANTS échouent en cascade → 500 de toute la fiche
    commune) et rend `defaut` (indisponible, honnête — jamais un faux zéro). Même doctrine que
    `fiche_commune._safe`, appliquée aux producteurs appelés DIRECTEMENT par `_compute_commune_contexte`
    (classement/tableau, mairie, foncier, signaux), hors du `build()` déjà protégé bloc par bloc."""
    try:
        return fn()
    except Exception as exc:  # noqa: BLE001 — une requête qui expire ne doit pas tomber les suivantes
        if connexions_saturees(exc):
            raise
        logging.getLogger("labuse.api").warning(
            "contexte commune %s : bloc « %s » indisponible (%s) — rollback propre, blocs suivants préservés",
            nom, type(exc).__name__, exc if len(str(exc)) < 120 else type(exc).__name__)
        db.rollback()
        return defaut


def _compute_commune_contexte(db: Session, commune: str) -> dict:
    """L'ASSEMBLAGE réel (coûteux) du contexte commune — appelé par le CACHE (job nocturne), pas
    directement par l'endpoint. SRU + ANRU + PLH + marché INSEE + blocs OUTILS-6. Donnée de CONTEXTE
    sourcée (échelle commune), hors scoring. Chaque bloc porte sa source ; introuvable = null.

    OUTIL-COMMUNES-FIX-13 LOT 4 — chaque producteur appelé ici est ISOLÉ (`_contexte_bloc`) : une
    requête qui expire dégrade SON bloc (indisponible) sans faire tomber les suivants (plus de cascade
    InFailedSqlTransaction → 500). Le `build()` est déjà protégé bloc par bloc en interne."""
    def _one(sql: str, p: dict) -> dict | None:
        r = db.execute(text(sql), p).mappings().first()
        return dict(r) if r else None

    # RETOURS-12 O8 — casse-insensible (« La Plaine-Des-Palmistes » en base SRU vs « …-des-… » parcels).
    sru = _one("SELECT * FROM commune_contexte_sru WHERE lower(commune) = lower(:c)", {"c": commune})
    insee_log = _one("SELECT * FROM commune_insee_logement WHERE commune = :c", {"c": commune})
    anru = [dict(r) for r in db.execute(text(
        "SELECT nom, interet, code_qpv, source_nom, source_url FROM anru_quartiers"
        " WHERE commune = :c ORDER BY nom"), {"c": commune}).mappings().all()]
    # CIRCUIT-2 lot 1.6 — les QPV de la commune sont lus par le moteur nommé `commune_compteurs`
    # (id registre qpv_n) : ce robinet ne calcule plus, il appelle.
    from ..registre.moteurs.commune import autres_loges_pct as _autres_loges, qpv_commune
    qpv = qpv_commune(db, commune)
    # rattachement EPCI (référentiel BANATIC, config/epci_974.yaml) + PLH
    epci_cfg = config.load_yaml_config("epci_974")["epci"]
    epci = next((k for k, v in epci_cfg.items() if commune in v["communes"]), None)
    plh = _one("SELECT * FROM plh_epci WHERE epci = :e", {"e": epci}) if epci else None
    for d in (sru, insee_log, plh):
        if d:
            d.pop("importe_le", None)
    # CIRCUIT-1 lot 2.4 — « autres logés gratuitement » CALCULÉ AU SERVEUR (id registre
    # `autres_loges_pct`). Le front (ContextePanel:526) faisait 100 − locataires − propriétaires
    # lui-même : le nombre affiché n'existait nulle part côté serveur. Même arithmétique —
    # CIRCUIT-2 lot 1.6 : elle vit au moteur nommé `commune_compteurs` (un seul chemin).
    if insee_log and insee_log.get("locataires_pct") is not None \
            and insee_log.get("proprietaires_pct") is not None:
        insee_log["autres_loges_pct"] = _autres_loges(
            insee_log["locataires_pct"], insee_log["proprietaires_pct"])
    # La fiche ne lit que les tiers hauts de sa commune. Le sélecteur conserve
    # son agrégat des 24 communes et leurs emprises cartographiques.
    from ..communes import insee_officiel
    _insee_c = insee_officiel(commune)
    _cd = (_contexte_bloc(db, "classement", lambda: _tiers_hauts_commune(db, runs.current(), commune))
           if _insee_c else None)
    classement = ({
        "tiers_hauts": _cd["chaudes"], "dossiers": _cd["dossiers"],
        "libelle": (f"{_cd['chaudes']} parcelles brûlantes ou chaudes au classement servi"
                    if _cd["chaudes"] != 1 else
                    "1 parcelle brûlante ou chaude au classement servi"),
        "source": "Classement servi LABUSE (tiers brûlante + chaude) — recalculé à chaque "
                  "bascule, jamais figé",
    } if _cd else None)
    # M55-C point 1 (arbitrage Vic) : bandeau RNU générique — toute commune SANS document local
    # (source de vérité config/rnu_communes.yaml via labuse.rnu). Wording DOCTRINAL réutilisé.
    from .. import rnu as rnu_mod
    rnu = ({"libelle": rnu_mod.LIBELLE_RNU, "detail": rnu_mod.DETAIL_RNU}
           if rnu_mod.is_rnu_insee(_insee_c) else None)
    # K2 — coordonnées de la mairie (Annuaire de l'administration). Champs absents = null → « Absent ».
    from ..ingestion.mairies import mairie_de
    mairie = _contexte_bloc(db, "mairie", lambda: mairie_de(db, commune))
    # COMMUNE-RANGEMENT-1 lot 3 — les acquisitions PM récentes ne sont PLUS calculées ici. Elles avaient
    # quitté la fiche (RETOURS-1 R3 → outil Communes « Acquisitions récentes ») ; le payload continuait
    # pourtant de les calculer (acquisitions_recentes, requête coûteuse) et de les transporter, sans qu'aucune
    # carte ne les rende. Elles restent servies par l'endpoint dédié /communes/{c}/acquisitions-pm (ci-dessous).
    # OUTILS-6 (C2/C5/C6) — les blocs AJOUTÉS + les compteurs des passerelles, chacun servi depuis le
    # moteur de son outil d'origine (aucun recalcul, cf. fiche_commune). Le front les range en accordéons.
    from . import fiche_commune as _fc
    blocs = _fc.build(db, commune, _insee_c)
    # FICHE-COMMUNE-2 (C2) — signaux nommés (remplacent « signal : prudence »), calculés une fois et cachés.
    signaux = _contexte_bloc(db, "signaux",
                             lambda: _signaux_commune(db, commune, _insee_c, sru, blocs["risques"]))
    return {"commune": commune, "insee": _insee_c, "epci": epci,
            "signaux": signaux,
            "epci_nom": epci_cfg[epci]["nom"] if epci else None,
            "rnu": rnu,
            "mairie": mairie,                           # K2 — adresse/tél/e-mail/site + fraîcheur
            # FIX-13 LOT 4 — foncier isolé (8 agrégats) : une requête qui expire dégrade CE bloc, pas la fiche.
            "foncier": _contexte_bloc(db, "foncier", lambda: _foncier_commune(db, commune)),
            "comparable": blocs["comparable"],          # C2 — chiffres communs (identiques au comparateur)
            "marche_annonces": blocs["marche_annonces"],# C5 — Radar (annonces + écart demandé/acté)
            "risques": blocs["risques"],                # C5 — PPR / mouvement / CatNat / Parc National
            "population": blocs["population"],           # C5 — habitants / ménages / niveau de vie
            "plu_statut": blocs["plu_statut"],          # C5 — statut PLU calculé + recherche verbatim
            "permis_bloc": blocs["permis"],             # C5 — construire ici + permis au point mort
            "densifiables": blocs["densifiables"],      # C5 — gisement de densification
            "loyer": blocs["loyer"],                    # C5 — loyer médian SOURCÉ
            "parc_social": blocs["parc_social"],        # COMMUNE-RANGEMENT-1 lot 2 — parc social RPLS (SDES)
            "prix_neuf_observe": blocs["prix_neuf_observe"],  # COMMUNE-RANGEMENT-2 lot 2 — neuf observé (commune)
            "zonage_abc": blocs["zonage_abc"],          # SOURCES-1 lot 1 — zone A/B/C (DHUP)
            "fiscalite": blocs["fiscalite"],            # SOURCES-1 lot 5 — taux TFPB/TEOM (REI)
            "taxe_amenagement": blocs["taxe_amenagement"],  # COMMUNE-FIX-1 (D10) — taux communal taxe d'aménagement
            "ort": blocs["ort"],                        # SOURCES-1 lot 5 — ACV/PVD/ORT (Denormandie)
            "zfang_frr": blocs["zfang_frr"],            # COUCHES-2 point 4 — ZFANG/FRR (source unique territoire_fiscal)
            "outils": blocs["outils"],                  # C6 — compteurs des passerelles
            "scot": blocs.get("scot"),                  # NU5-FIX-1 (E-1) — SCOT calculé par build() mais
            #   JAMAIS remis au payload → la ligne SCOT ne s'affichait sur aucune fiche. Servi avec son
            #   vrai statut (données SCOT corrigées : geste prod docs/.../gestes-prod/scot.sql).
            "classement": classement,
            "qualite": _qualite_commune(_insee_c),   # M52 L4 — encart qualité commune DITE
            "sru": sru, "anru": anru, "qpv": qpv, "plh": plh, "marche": insee_log,
            "notes": ["ZUS et ZFU sont des zonages abrogés (réforme 2014), devenus QPV — déjà "
                      "couverts par la couche QPV. Volet fiscal ZFU-Territoires Entrepreneurs : "
                      "pas de source spécifique à La Réunion identifiée à ce jour.",
                      "Données de CONTEXTE : aucune n'entre dans le scoring."]}


@app.get("/communes/{commune}/acquisitions-pm")
def commune_acquisitions_pm(commune: str,
                            # RETOURS-13 R14 — le plafond de 50 en dur (« 50 servis sur 773 » chez
                            # Vic) devient une PAGINATION pilotée par le front (« Voir plus — N / M
                            # chargés », par 200 — règle des listes longues).
                            limit: int = Query(200, ge=1, le=5000),
                            db: Session = Depends(get_db)) -> dict:
    """RETOURS-1 R3 (Vic) — LISTING des changements de propriétaire PM récents d'une commune
    (outil Communes › « Acquisitions récentes »). MÊME point de calcul que l'ex-bloc de la fiche
    contexte (acquisitions_recentes, KF-2 L1), borne élargie pour un listing. CONSTAT sourcé
    (« changement de millésime, n'affirme pas une vente »), hors scoring."""
    from ..communes import insee_officiel
    insee = insee_officiel(commune)
    if not insee:
        return {"commune": commune, "commune_insee": None, "depuis_millesime": 2022,
                "n": 0, "n_total": 0, "tronquee": False, "acquisitions": [],
                "source": None, "note": "Commune inconnue du référentiel — aucun constat servi."}
    from ..proprietaire_historique import acquisitions_recentes
    out = acquisitions_recentes(db, insee, depuis_millesime=2022, limit=limit)
    out["commune"] = commune
    return out


@app.get("/parcels/at")
def parcel_at(lon: float, lat: float, db: Session = Depends(get_db)) -> dict:
    """Résolution point → parcelle (C7, décision produit Vic : clic UNIVERSEL — n'importe
    quelle parcelle de la trame cadastrale ouvre sa fiche, promue ou écartée).

    MINI-CORRECTIONS-1 (pt 4) — ne rend JAMAIS « rien » quand un point tombe HORS de toute parcelle
    (point BAN posé sur la voirie / le trottoir, adresse hors cadastre) : à défaut d'une parcelle
    CONTENANTE, on renvoie la parcelle la PLUS PROCHE avec sa distance en mètres. Ainsi la barre
    d'adresse atterrit toujours sur une parcelle (la bonne, ou la plus proche en l'annonçant) — plus
    de « aucune adresse » après un choix dans la liste des suggestions. `distance_m` : 0 si contenante,
    > 0 pour la plus proche, None seulement si la base est vide."""
    pt = "ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)"
    row = db.execute(text(
        f"""SELECT p.idu FROM parcels p
            WHERE ST_Contains(p.geom, {pt})
            LIMIT 1"""), {"lon": lon, "lat": lat}).first()
    if row:
        return {"idu": row[0], "distance_m": 0.0}
    # Pas de parcelle contenante → la PLUS PROCHE (KNN index GiST via l'opérateur `<->`), distance
    # mesurée en mètres sur la géographie (geography) pour un chiffre honnête quelle que soit la latitude.
    near = db.execute(text(
        f"""SELECT p.idu, ST_Distance(p.geom::geography, {pt}::geography) AS d
            FROM parcels p
            ORDER BY p.geom <-> {pt}
            LIMIT 1"""), {"lon": lon, "lat": lat}).first()
    if near:
        return {"idu": near[0], "distance_m": round(float(near[1]), 1)}
    return {"idu": None, "distance_m": None}


@app.get("/parcels/{idu}/geojson")
def parcel_geojson(idu: str, db: Session = Depends(get_db)) -> dict:
    """OUTILS-2 (O2-4) — géométrie cadastrale d'UNE parcelle (Feature GeoJSON), pour tracer son contour
    sur un écran secondaire (« Remonter le temps ») sans charger tout le GeoJSON d'une commune. Lecture
    seule ; même trame `parcels.geom` (4326) que la carte principale + centroïde pour recentrer."""
    row = db.execute(text(
        """SELECT ST_AsGeoJSON(p.geom) AS g, ST_X(ST_Centroid(p.geom)) AS lon,
                  ST_Y(ST_Centroid(p.geom)) AS lat
           FROM parcels p WHERE p.idu = :idu LIMIT 1"""), {"idu": idu}).mappings().first()
    if not row or not row["g"]:
        raise HTTPException(404, "parcelle introuvable")
    import json as _json
    return {"type": "Feature", "geometry": _json.loads(row["g"]),
            "properties": {"idu": idu}, "centroid": [row["lon"], row["lat"]]}


@app.get("/parcels/{idu}.kmz")
def parcel_kmz(idu: str, db: Session = Depends(get_db)) -> Response:
    """LIENS-1 (lot 1) — contour de la parcelle en KMZ (KML zippé), à ouvrir dans Google Earth.
    MÊME géométrie que la carte (`parcels.geom`, 4326, le DESSIN) : le KML est produit par PostGIS
    (`ST_AsKML`), jamais reconstruit à la main. Nom = IDU ; description = commune + surface de TERRAIN
    (contenance si présente, sinon dessin — identique à la fiche, CONTENANCE-1). Téléchargé au clic."""
    from xml.sax.saxutils import escape as _xesc

    row = db.execute(text(
        """SELECT commune, surface_m2, contenance_m2, cadastre_disparue_le, ST_AsKML(geom, 7) AS kml
           FROM parcels WHERE idu = :idu LIMIT 1"""), {"idu": idu}).mappings().first()
    if not row or not row["kml"]:
        raise HTTPException(404, "parcelle introuvable")
    surface = _surface.surface_terrain(row["surface_m2"], row["contenance_m2"]).valeur
    desc = row["commune"] or ""
    if surface:
        desc = f"{desc} — {surface:d} m²" if desc else f"{surface:d} m²"
    # CHASSE-DONNEES-FIX-1 (Lot 2) — parcelle disparue du cadastre : le contour reste utile mais la
    # description PORTE la disparition (comme la fiche), plus une surface servie sans mention (C-35).
    _disp = _cadastre_disparue.info_disparue(db, idu)
    if _disp:
        desc = _cadastre_disparue.phrase_disparue(_disp)
    kml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<kml xmlns="http://www.opengis.net/kml/2.2"><Document>'
        f"<name>{_xesc(idu)}</name>"
        '<Style id="labuse"><LineStyle><color>ff2f8f4f</color><width>2</width></LineStyle>'
        '<PolyStyle><color>332f8f4f</color></PolyStyle></Style>'
        f"<Placemark><name>{_xesc(idu)}</name><description>{_xesc(desc)}</description>"
        f"<styleUrl>#labuse</styleUrl>{row['kml']}</Placemark>"
        "</Document></kml>"
    )
    import io
    import zipfile
    buf = io.BytesIO()
    # Convention Google Earth : le KML racine d'un KMZ s'appelle `doc.kml`.
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("doc.kml", kml.encode("utf-8"))
    return Response(
        content=buf.getvalue(),
        media_type="application/vnd.google-earth.kmz",
        headers={"Content-Disposition": f'attachment; filename="{idu}.kmz"'})


# PARCOURS-EXPERT-19-10 (B) — détection d'une commune dans la saisie pour la traiter en FILTRE.
_COMMUNES_ADR_CACHE: list[tuple[str, str]] = []   # (forme pliée hyphen→espace, nom original en base)


def _fold_commune(s: str) -> str:
    """Pliage pour la DÉTECTION de commune : minuscules, sans accents ni apostrophes, tirets et
    espaces unifiés (« L'Étang-Salé » → « letang sale », « Saint-Paul » → « saint paul »)."""
    import unicodedata
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    s = s.replace("'", "").replace("’", "").replace("-", " ")
    return " ".join(s.split())


def _communes_adresses(db: Session) -> list[tuple[str, str]]:
    """Les communes RÉELLES de la table adresses (plié, nom original), en cache process, triées les
    plus longues d'abord pour un match le plus spécifique (« saint paul » avant « saint »)."""
    if not _COMMUNES_ADR_CACHE:
        noms = db.execute(text("SELECT DISTINCT commune FROM adresses WHERE commune IS NOT NULL")).scalars().all()
        paires = sorted(((_fold_commune(n), n) for n in noms), key=lambda p: len(p[0]), reverse=True)
        _COMMUNES_ADR_CACHE.extend(p for p in paires if p[0])
    return _COMMUNES_ADR_CACHE


def _commune_en_filtre(db: Session, needle: str) -> tuple[str | None, str]:
    """PARCOURS-EXPERT-19-10 (B) — un nom de commune reconnu dans la saisie devient un FILTRE ; il
    n'est plus cherché comme texte dans « numéro voie ». Reconnu si la saisie EST une commune (filtre
    seul) ou se TERMINE par une commune (« voie commune » → filtre + voie). Le suffixe le plus long
    gagne (commune la plus complète). Retourne (commune_filtre | None, texte_restant)."""
    import re
    nf = _fold_commune(needle)
    communes = _communes_adresses(db)
    for plie, nom in communes:          # saisie = commune seule
        if nf == plie:
            return nom, ""
    for m in re.finditer(r"\S+", needle):   # commune en SUFFIXE (début de mot le plus à gauche)
        i = m.start()
        if i == 0 or needle[i - 1] not in " -,":
            continue
        suffixe = _fold_commune(needle[i:])
        for plie, nom in communes:
            if suffixe == plie:
                return nom, needle[:i].rstrip(" -,").strip()
    return None, needle


@app.get("/adresses/autocomplete")
def adresses_autocomplete(q: str = Query(..., min_length=3),
                          limit: int = Query(6, ge=1, le=12),
                          db: Session = Depends(get_db)) -> dict:
    """M13-B1 — autocomplétion d'adresse INTERNE, adossée à la table `adresses` (BAN rattachée
    aux parcelles, ~99,99 %). Plus fiable que l'API BAN externe (pas d'appel navigateur sortant)
    et alignée sur notre trame : chaque suggestion porte déjà son `idu` + ses coordonnées, donc
    la sélection atterrit directement sur la fiche sans second aller-retour de géocodage.

    Recherche insensible aux accents/casse sur « numéro voie », priorité au préfixe puis à la
    voie la plus courte. On ne renvoie que des adresses géolocalisées ET rattachées à une
    parcelle (jamais une chaîne libre)."""
    needle = q.strip()
    if len(needle) < 3:
        return {"features": []}
    # M103 P2/P6 — pliage PARTAGÉ (constants.sql_plie : casse + accents + ligatures œ/æ +
    # apostrophe typographique) — même fonction des deux côtés, même point que le patrimoine.
    from ..constants import params_pliage, sql_plie
    _col = sql_plie("coalesce(numero,'') || ' ' || voie")
    # PARCOURS-EXPERT-19-10 (B) — une commune reconnue FILTRE (commune = …) au lieu d'être cherchée
    # comme texte dans « numéro voie » : « Saint-Paul » ne ramène plus « Rue de Saint-Paul, Le Port »,
    # et « rue des Béliers Saint-Paul » ne ramène que Saint-Paul. RECHERCHE-2 Lot 3a vit dans
    # recherche.py (endpoint /api/recherche/suggest, distinct) — aucune de ses règles n'est touchée ici.
    commune_f, reste = _commune_en_filtre(db, needle)
    where = ["idu IS NOT NULL", "geom IS NOT NULL"]
    params: dict = {"lim": limit, **params_pliage()}
    if commune_f:
        where.append("commune = :commune")
        params["commune"] = commune_f
    txt = reste if commune_f else needle
    if txt:
        like_expr = sql_plie("'%' || :q || '%'")
        prefixe_expr = sql_plie(":q || '%'")
        where.append(f"{_col} LIKE {like_expr}")
        params["q"] = txt
        order = f"({_col} LIKE {prefixe_expr}) DESC, length(voie), voie, numero"
    else:
        order = "length(voie), voie, numero"
    # CHASSE-APP-FIX-2 (point 2) — DÉDOUBLONNAGE : la table `adresses` porte parfois plusieurs
    # `id_ban` pour une MÊME adresse (même parcelle, même « numéro voie », géométries à quelques
    # cm près) → la liste /flash affichait « 15 Rue des Beliers, Saint-Leu » DEUX fois. On garde la
    # meilleure ligne par (idu, « numéro voie » plié, commune) via row_number sur l'ORDRE existant,
    # puis on reclasse sur ce même ordre (rk). Deux parcelles distinctes à la même adresse (idu
    # différents) restent toutes deux présentes. L'ordre d'affichage n'est pas touché.
    rows = db.execute(text(
        f"""
        SELECT id_ban, label_court, commune, code_postal, idu, lon, lat FROM (
          SELECT id_ban,
                 trim(coalesce(numero, '') || ' ' || voie) AS label_court,
                 commune, code_postal, idu,
                 ST_X(geom) AS lon, ST_Y(geom) AS lat,
                 row_number() OVER (
                   PARTITION BY idu, {sql_plie("coalesce(numero,'') || ' ' || voie")}, commune
                   ORDER BY {order}) AS rn,
                 row_number() OVER (ORDER BY {order}) AS rk
          FROM adresses
          WHERE {" AND ".join(where)}
        ) t
        WHERE rn = 1
        ORDER BY rk
        LIMIT :lim
        """), params).mappings().all()
    feats = []
    for r in rows:
        label = r["label_court"]
        if r["commune"]:
            label = f"{label}, {r['commune']}"
            if r["code_postal"]:
                label = f"{label} ({r['code_postal']})"
        feats.append({
            "label": label, "lon": float(r["lon"]), "lat": float(r["lat"]),
            "idu": r["idu"], "commune": r["commune"], "postcode": r["code_postal"],
            "type": "housenumber",
        })
    return {"features": feats}


@app.get("/parcels/search")
def search_parcels(q: str = Query(..., min_length=2), commune: str | None = None,
                   source: str | None = None, limit: int = Query(10, ge=1, le=50),
                   db: Session = Depends(get_db)) -> list[dict]:
    """Recherche IDU/section pour l'omnibox en mode île (le client n'a plus les features en
    mémoire). Matche la fin d'IDU (section+numéro, ex. « AC0253 ») ou l'IDU complet.
    M5.1 : le tier v2 effectif accompagne chaque résultat (chip v2 en premier) et pilote
    l'ordre (brûlante → chaude → réserve → à creuser → écartée, puis rang).
    M6 2a (§1.8) : l'adresse BAN accompagne chaque résultat — jointure APRÈS le LIMIT
    (sous-requête paginée), jamais un lookup par parcelle scannée."""
    source = source or runs.cascade()   # C1 : :run alimente la cascade (d.run_label) ; v2run = score v2
    needle = q.strip().upper().replace(" ", "")
    ban_ok = _ban_ready(db)
    ban_cols = (", ban.ban_voie, ban.ban_cp, ban.ban_commune" if ban_ok
                else ", NULL AS ban_voie, NULL AS ban_cp, NULL AS ban_commune")
    ban_join = _ban_lateral("s.idu") if ban_ok else ""
    # RETOURS-26 (pt 7) — la boîte parcelle unique affiche « IDU · zone · surface » : on joint la zone PLU
    # dominante (parcel_zone_plu, table dérivée) APRÈS le LIMIT (≤ 10 lignes), jamais un scan par parcelle.
    zone_ok = _zone_plu_ready(db)
    zone_cols = (", COALESCE(z.zone_lib, z.zone_fam) AS zone_plu" if zone_ok else ", NULL AS zone_plu")
    zone_join = " LEFT JOIN parcel_zone_plu z ON z.idu = s.idu" if zone_ok else ""
    rows = db.execute(text(
        f"""
        SELECT s.idu, s.commune, s.surface_m2, s.contenance_m2, s.status, s.tier_v2, s.rang_v2, s.etage0
               {ban_cols}{zone_cols}
        FROM (
            SELECT p.idu, p.commune, p.surface_m2, p.contenance_m2,  -- RETOURS-12 T1 : surface pour désambiguïser une réf. courte
                   d.status AS status, d.opportunity_score,  -- M129-B : matrice morte → statut cascade
                   s2.tier AS tier_v2, s2.rang AS rang_v2,
                   {_ETAGE0_SQL} AS etage0,
                   CASE WHEN {_ETAGE0_SQL} THEN 5
                        WHEN s2.tier IN ('brulante', 'priorite') THEN 0 WHEN s2.tier IN ('chaude', 'a_suivre') THEN 1
                        WHEN s2.tier = 'reserve_fonciere' THEN 2 WHEN s2.tier IN ('a_creuser', 'sans_signal') THEN 3
                        ELSE 4 END AS ord
            FROM parcels p
            LEFT JOIN dryrun_parcel_evaluations d ON d.parcel_id = p.id AND d.run_label = :run
            LEFT JOIN parcel_p_score_v2 s2 ON s2.parcelle_id = p.idu AND s2.run_id = :v2run
            WHERE p.idu ILIKE :pat AND (CAST(:c AS text) IS NULL OR p.commune = :c)
              AND p.cadastre_disparue_le IS NULL   -- SOURCES-MAJ-1 : jamais une disparue dans l'omnibox
            ORDER BY ord, s2.rang ASC NULLS LAST, p.idu
            LIMIT :lim
        ) s
        {ban_join}{zone_join}
        ORDER BY s.ord, s.rang_v2 ASC NULLS LAST, s.idu
        """), {"pat": f"%{needle}", "c": commune, "run": source, "lim": limit,
               "v2run": _score_v2_run_id(db)}).mappings().all()
    return [{"idu": r["idu"], "commune": r["commune"], "surface_m2": r["surface_m2"],
             **_surface.champs_terrain(r["surface_m2"], r["contenance_m2"]),  # CONTENANCE-1 (B)
             "status": r["status"], "tier_v2": r["tier_v2"],
             "rang_v2": r["rang_v2"], "etage0": bool(r["etage0"]),
             "zone_plu": r["zone_plu"],   # RETOURS-26 (pt 7) — zone PLU dominante pour la boîte parcelle
             "adresse": _fmt_ban(r["ban_voie"], r["ban_cp"], r["ban_commune"])} for r in rows]


@app.get("/parcels/apercu/{idu}")
def parcel_apercu(idu: str, db: Session = Depends(get_db)) -> dict:
    """RETOURS-27 (pt 1) — aperçu RAPIDE d'UNE parcelle par IDU EXACT (adresse BAN · zone PLU · surface),
    pour la boîte parcelle des outils. Lookup indexé `p.idu = :idu` (≠ le `ILIKE '%…'` de l'omnibox, qui
    scanne l'île ~3 s) → la boîte s'affiche d'un coup (adresse+IDU+zone+surface ensemble, rien à moitié)."""
    idu = (idu or "").strip().upper().replace(" ", "")
    if not idu:
        raise HTTPException(404, _detail_parcelle_inconnue())
    ban_ok = _ban_ready(db)
    ban_cols = (", ban.ban_voie, ban.ban_cp, ban.ban_commune" if ban_ok
                else ", NULL AS ban_voie, NULL AS ban_cp, NULL AS ban_commune")
    ban_join = _ban_lateral("s.idu") if ban_ok else ""
    zone_ok = _zone_plu_ready(db)
    zone_cols = (", COALESCE(z.zone_lib, z.zone_fam) AS zone_plu" if zone_ok else ", NULL AS zone_plu")
    zone_join = " LEFT JOIN parcel_zone_plu z ON z.idu = s.idu" if zone_ok else ""
    r = db.execute(text(
        f"""
        SELECT s.idu, s.commune, s.surface_m2, s.contenance_m2 {ban_cols}{zone_cols}
        FROM (
            SELECT p.idu, p.commune, p.surface_m2, p.contenance_m2
            FROM parcels p WHERE p.idu = :idu AND p.cadastre_disparue_le IS NULL
            LIMIT 1
        ) s
        {ban_join}{zone_join}
        """), {"idu": idu}).mappings().first()
    if not r:
        raise HTTPException(404, _detail_parcelle_inconnue())
    return {"idu": r["idu"], "commune": r["commune"], "surface_m2": r["surface_m2"],
            **_surface.champs_terrain(r["surface_m2"], r["contenance_m2"]),
            "zone_plu": r["zone_plu"],
            "adresse": _fmt_ban(r["ban_voie"], r["ban_cp"], r["ban_commune"])}


@app.get("/stats/entonnoir")
def stats_entonnoir(commune: str | None = None, source: str | None = None,
                    db: Session = Depends(get_db)) -> dict:
    """L'ENTONNOIR PAR MOTIF (C4, revue Vic) : « LABUSE a analysé N parcelles et trié pour
    vous » — décomposition SQL-exacte des écartées par garde (matérialisée post-matrice ;
    une parcelle peut cumuler des motifs, affiché tel quel). Pédagogique ET auditable.

    M5.1 : « opportunités détectées » = brûlantes v2 + chaudes v2 (le run v2 est la
    source) ; la ventilation par tier accompagne les motifs d'écartement."""
    source = source or runs.current()
    # FIX-C6 (GB-058) — comme /stats, l'entonnoir est MÉMORISÉ 30 s : deux agrégations
    # pleine-île (motifs + _q_v2_stats) le rendaient à ~9,8 s p95 au cycle 6 (non caché,
    # contrairement à /stats). Même clé (commune, source), même TTL, single-flight partagé.
    key = commune or "__ile__"

    def _compute():
        rows = db.execute(text(
            "SELECT motif, n FROM entonnoir_motifs WHERE run_label = :r AND commune = :c ORDER BY ord"),
            {"r": source, "c": key}).mappings().all()
        stats_row = _q_v2_stats(db, commune, run_label=source)
        return {"commune": commune, "analysees": stats_row["total"],
                "opportunites": stats_row["opportunites"],
                "tiers": stats_row["tiers"],
                "motifs": [dict(r) for r in rows],
                "note": ("Opportunités = brûlantes v2 + chaudes v2 (scoring P×C, hors étage 0 du run "
                         "servi). Une parcelle peut cumuler plusieurs motifs (les pourcentages se "
                         "recouvrent). « Qualité insuffisante » = survivante du filtre dur mais Q<50.")}

    return _mem_cached(("stats-entonnoir", key, source), 30.0, _compute)


@app.get("/stats")
def stats(commune: str | None = None, source: str | None = None,
          surface_min: int | None = None, surface_max: int | None = None,
          sdp_min: int | None = None, evenement: bool = False,
          flags: str | None = None, communes: str | None = None,
          flags_exclus: str | None = None,
          tiers: str | None = None,
          hors_copro: bool = False, veille: bool = False, legacy: bool = False,
          personne_morale: bool = False, zonage: str | None = None,
          db: Session = Depends(get_db)) -> dict:
    """Cartouches du dashboard : volumétrie + TIERS v2 effectifs — le COMPTEUR EN DIRECT.
    `legacy=1` (deprecated) ajoute la ventilation matrice historique. Mêmes paramètres de
    filtre que /parcels — compteurs SQL-exacts, mémorisés 30 s (#7).

    M45 (P1) : `source` (run q_v*) REQUISE, comme /parcels. L'ancien repli sans source lisait
    la table morte `parcel_evaluations` en ignorant les filtres → 404 explicite. Params morts
    `statuts`/`v_signal`/`brulantes` retirés."""
    if not (source and source.startswith("q_v")):
        raise HTTPException(status_code=404,
                            detail="source requise : préciser ?source=<run q_v*> (run servi)")
    extra, extra_params = _q_v2_where(source, surface_min, surface_max,
                                      sdp_min, evenement, flags, communes, flags_exclus,
                                      tiers, hors_copro, veille,
                                      personne_morale, zonage)
    key = ("stats_qv2", source, commune, surface_min, surface_max,
           sdp_min, evenement, flags, communes, flags_exclus,
           tiers, hors_copro, veille, legacy,
           personne_morale, zonage)
    return _mem_cached(key, 30.0, lambda: _q_v2_stats(
        db, commune, run_label=source, extra_where=extra, extra_params=extra_params,
        legacy=legacy))




def _scenario_selection_sql(db: Session, c: "FiltreCriteres",
                            idus_restrict: list[str] | None = None) -> tuple[str, dict]:
    """ECRANS-NOV-2 — la SÉLECTION de l'écran Analyse = EXACTEMENT celle de l'analyse actuelle (le
    jeu de filtres complet). On réutilise la résolution d'IDU de la liste carte (`/filtre?idus=1`) :
    MÊME gate étage 0, MÊME masque des slivers < 2 m², MÊMES filtres `_q_v2_where` — mais SANS
    plafond (les effectifs portent sur toute la sélection) et SANS les filtres Analyse bande/Signal
    de l'ancien écran (les puces V2 sont appliquées en aval, sur le scénario). Renvoie une sous-requête
    `SELECT p.idu` + ses paramètres."""
    extra, extra_params = c.where()
    if c.destination:
        from ..plu.destinations import SOUS_DESTINATIONS
        if c.destination not in SOUS_DESTINATIONS:
            raise HTTPException(status_code=400, detail=f"sous-destination inconnue : {c.destination}")
        interdit = _mem_cached(("dest_interdit", c.destination), 300.0,
                               lambda: _destination_interdit_keys(db, c.destination))
        if interdit:
            extra += (" AND NOT EXISTS (SELECT 1 FROM parcel_zone_plu zd WHERE zd.idu = p.idu"
                      " AND (p.commune || '||' || zd.zone_lib) = ANY(:f_dest_x))")
            extra_params["f_dest_x"] = interdit
    run_idus = _cascade_run(db, c.source)
    # On N'EXCLUT PAS l'étage 0 ici : l'analyse actuelle COMPTE toutes les parcelles filtrées (les
    # exclues dures = « Hors classement », rendues « Hors projet » côté scénario), comme le compteur
    # /filtre. La carte, elle, ne peint naturellement que les BANDES (les HC ne sont pas une bande).
    params = {"c": c.commune, "run": run_idus, "v2run": _score_v2_run_id(db),
              "minsurf": MIN_DISPLAY_SURFACE_M2, **extra_params}
    restr = ""
    if idus_restrict:
        restr = "AND p.idu = ANY(:scn_idus)"
        params["scn_idus"] = idus_restrict
    sql = f"""
        SELECT p.idu
        FROM dryrun_parcel_evaluations d JOIN parcels p ON p.id = d.parcel_id
        LEFT JOIN parcel_p_score_v2 s2 ON s2.parcelle_id = p.idu AND s2.run_id = :v2run
        WHERE d.run_label = :run AND (CAST(:c AS text) IS NULL OR p.commune = :c)
          AND {_surface.SLIVER_MASK_SQL('p')}
          {extra} {restr}
    """
    return sql, params


@app.get("/analyse/scenarios")
def analyse_scenarios(
    c: FiltreCriteres = Depends(),
    idus: str | None = Query(None, description="liste d'IDU (détail/enrich) séparés par des virgules"),
    mode: str = Query("potential", pattern="^(sale|potential)$"),
    scenario: str = Query("keep", pattern="^(keep|rebuild|divide)$"),
    sort: str | None = Query(None, pattern="^(signal|capacity|gain|area|id)$"),
    # ECRANS-NOV-2 — COHORTES cochées (cases à cocher multiples) : narrowent la LISTE servie, jamais
    # les effectifs. En potentiel, des bandes (parcelles estimées) et/ou des statuts nommés (union) ;
    # en prospection, des niveaux de Signal. CSV ; vides = liste vide (l'écran coche au moins une case).
    bands: str | None = Query(None, description="bandes cochées (CSV de A,B,C,D)"),
    statuts: str | None = Query(None, description="statuts cochés (CSV)"),
    niveaux: str | None = Query(None, description="niveaux de Signal cochés (CSV, prospection)"),
    carte: bool = Query(False, description="renvoie les IDU des cohortes cochées (≤ 20 000) pour la carte"),
    inclure_foncier_public: bool = Query(False,
        description="FONCIER-PUBLIC-1 — inclut le terrain public SANS équipement (décoché par défaut)"),
    enrich: bool = Query(False, description="calcule C/E live (reconstruction exacte) — plus lent"),
    limit: int = Query(100, ge=0, le=1000), offset: int = Query(0, ge=0),
    db: Session = Depends(get_db)) -> dict:
    """ALGO-FIX-1 / ECRANS-NOV-2 — Analyse LABUSE V2 par SCÉNARIO, en LECTURE SEULE sur le run servi.

    La SÉLECTION = EXACTEMENT celle de l'analyse actuelle (le JEU DE FILTRES COMPLET, `FiltreCriteres`,
    PAS seulement commune/IDU) : même gate que la liste d'IDU de la carte. Effectifs par statut / bande
    (potentiel) ou par niveau de Signal (prospection) sur TOUTE la sélection (ils font le total) ; la
    liste est triée et NARROWÉE par la puce. Le Signal est RELAYÉ depuis `score_labuse` (D6).

    `enrich=1` + `idus=` est une trappe de calcul LIVE (≤ 500 parcelles) pour la reconstruction exacte
    à la demande (le DÉTAIL d'une parcelle) : elle ne touche pas la sélection filtrée."""
    from ..scoring import scenarios_v2_build as _sv2
    from ..scoring import scenarios_v2_persist as _persist
    run_label = c.source or runs.current()
    wanted = [i.strip() for i in idus.split(",") if i.strip()] if idus else None
    if idus and not wanted:
        raise HTTPException(status_code=400, detail="aucun IDU fourni")
    # DÉTAIL : enrich + IDU → calcul live par parcelle (inchangé).
    if enrich:
        if not wanted and not c.commune:
            raise HTTPException(status_code=400, detail="enrich : préciser ?idus=… (détail d'une parcelle)")
        sql = "SELECT sl.id FROM parcels sl JOIN score_labuse s ON s.parcel_id=sl.id WHERE s.run_label=:r"
        p = {"r": run_label}
        if c.commune:
            sql += " AND s.commune=:c"
            p["c"] = c.commune
        if wanted:
            sql += " AND sl.idu = ANY(:i)"
            p["i"] = wanted
        ids = [r[0] for r in db.execute(text(sql), p)]
        if len(ids) > 500:
            raise HTTPException(status_code=413,
                                detail="enrich limité à 500 parcelles par requête (coût live C/E)")
        return _sv2.analyse_scenarios_payload(
            db, ids, mode=mode, scenario=scenario, sort=sort, run_label=run_label,
            enrich=True, limit=limit, offset=offset, as_of=datetime.now(timezone.utc).isoformat())
    # LISTE : la sélection du jeu de filtres complet (comme l'analyse actuelle), effectifs + page en SQL.
    sel_sql, sel_params = _scenario_selection_sql(db, c, idus_restrict=wanted)
    # Les EFFECTIFS (par statut/bande/Signal) sont CACHÉS 30 s par (filtre × mode × scénario) — ils
    # sont stables, la sélection n'est résolue qu'une fois, et basculer objectif/scénario redevient
    # instantané après le premier calcul (plus de 10 s à l'échelle île, plus d'« effectifs périmés »).
    eff_key = ("scn_eff", c.cache_key(), mode, scenario, tuple(sorted(wanted or ())),
               inclure_foncier_public)
    eff = _mem_cached(eff_key, 30.0, lambda: _persist.effectifs_filtre(
        db, scn_run=run_label, mode=mode, scenario=scenario, sel_sql=sel_sql, sel_params=sel_params,
        inclure_foncier_public=inclure_foncier_public))
    return _persist.analyse_payload_filtre(
        db, scn_run=run_label, mode=mode, scenario=scenario, sort=sort,
        sel_sql=sel_sql, sel_params=sel_params, bands=bands, statuts=statuts, niveaux=niveaux,
        effectifs=eff, avec_idus=carte, inclure_foncier_public=inclure_foncier_public,
        limit=limit, offset=offset, as_of=datetime.now(timezone.utc).isoformat())


#: M55-G suite (point 1) — plafond de la liste d'IDU servie à la carte : au-delà, un filtre
#: MapLibre « in literal » devient coûteux ; le front replie sur l'expression par critères
#: carte et le DIT (toast, règle no-silent-caps).
_FILTRE_IDUS_CAP = 20_000


@app.get("/zonage/zones")
def zonage_zones(communes: str | None = Query(None), db: Session = Depends(get_db)) -> dict:
    """M99 Phase 3 — les zones du sélecteur par famille. Familles triées par volume RÉEL,
    zones en graphie réglementaire MAJUSCULE (`zone_filtre`, le critère du filtre — un
    critère, un endroit) avec leur compte de parcelles CALCULÉ (jamais en dur : il suit les
    recalibrages PLU). Portée : l'île par défaut, les communes passées sinon — une zone à 0
    dans la portée est ABSENTE de la liste (comportement explicite : le front affiche la
    portée en tête de liste). La fiche, elle, garde `zone_lib` (graphie officielle).

    CIRCUIT-1 lot 2.1 — ce compte est `parcelles_par_zone_n` au registre : un NOMBRE pour les
    filtres (« parcelles en zone … »), JAMAIS servi ni affiché comme une « part » (les parts de
    zonage sont les parts de SURFACE du moteur unique registre/moteurs/zonage.py). Le robinet
    ne calcule plus : il demande au moteur."""
    coms = [x.strip() for x in (communes or "").split(",") if x.strip()]
    from ..registre.moteurs.zonage import parcelles_par_zone
    return parcelles_par_zone(db, coms or None)


def _destination_interdit_keys(db: Session, sous_destination: str) -> list[str]:
    """FAISABILITE-1 lot B — clés « Commune||zone_lib » des couples dont le règlement INTERDIT la
    sous-destination (plu_destinations validées). Les zones NON calibrées / non lues NE sont PAS
    interdites (« calibration en cours » = laissée passer). Une seule zone par parcelle
    (parcel_zone_plu, vérifié 1 ligne/idu) → le filtre exclut exactement les parcelles interdites.
    Verdicts levés une fois par couple RÉEL en base (verdict() est lru_caché) ; le résultat est
    mémorisé 300 s à l'appelant (compteur SQL stable)."""
    from ..plu.destinations import verdict
    rows = db.execute(text(
        "SELECT DISTINCT p.commune AS commune, z.zone_lib AS zone "
        "FROM parcel_zone_plu z JOIN parcels p ON p.idu = z.idu "
        "WHERE z.zone_lib IS NOT NULL")).all()
    out: list[str] = []
    for r in rows:
        v = verdict(r.commune or "", r.zone or "", sous_destination)
        # non calibrée / non lue → PAS interdite (le mandat : « calibration en cours » n'écarte pas).
        if v.get("etat_calibration") == "non_calibree":
            continue
        if v.get("statut_effectif") == "interdit":
            out.append(f"{r.commune}||{r.zone}")
    return out


@app.get("/filtre")
def filtre(c: FiltreCriteres = Depends(),
           limit: int = Query(20, ge=0, le=200), offset: int = Query(0, ge=0),
           sort: str | None = Query(None, pattern="^(rang|mult|surface|surface_asc|commune|potentiel|adresse|labuse|labuse_potentiel|labuse_vente|labuse_surface|distance)$"),
           idus: int = Query(0, ge=0, le=1),
           groupes: int = Query(0, ge=0, le=1),
           segment: str | None = Query(None, pattern="^(permis_pro|terrain_nu|bati_densifier|reste)$"),
           # ANALYSE-1 — filtres PROPRES à l'Analyse (run candidat) : Signal de mutation + groupe de bande.
           signal: str | None = Query(None, pattern="^(fort|moyen|faible)$"),
           bande: str | None = Query(None, pattern="^(qualite|nc|zero|A|B|C|D)$"),
           db: Session = Depends(get_db)) -> dict:
    """Filtrage UNIFIÉ (M45 P1) — le « théâtre » : compteur EXACT + ventilation par tier + page
    d'aperçu en UN appel (une requête par ajustement de filtre). Critères composables via
    `FiltreCriteres` → `_q_v2_where`. Compteur mémorisé 30 s (SQL exact, index `ix_p_v2_run_rang`).
    `source` (run q_v*) REQUISE — jamais de repli sur une source morte.

    M55-G suite (point 1) : `idus=1` ajoute la liste des IDU du résultat (mêmes critères,
    plafond _FILTRE_IDUS_CAP + drapeau `idus_tronque`) — la CARTE raccorde sa palette au
    résultat exact de la liste, y compris pour les critères non exprimables en tuiles
    (signaux de vie, état du sol, constructibilité…).

    M55-H : `sort=surface_asc` (point 4, sens inverse du tri Surface) ; `groupes=1`
    (point 5, décision Vic) — la page se groupe par tier (brûlantes → … → potentiel
    épuisé), le tri choisi s'appliquant DANS chaque groupe."""
    if not (c.source and c.source.startswith("q_v")):
        raise HTTPException(status_code=404,
                            detail="source requise : préciser ?source=<run q_v*> (run servi)")
    extra, extra_params = c.where()
    # FAISABILITE-1 lot B — Destination autorisée : écarte les parcelles dont la zone INTERDIT la
    # sous-destination (verdicts plu_destinations). Levé et mémorisé 300 s (config + couples réels
    # en base, stables). Slug inconnu → 400 explicite (jamais un filtre silencieux). Injecté dans
    # `extra` → compteur, page ET liste d'IDU (carte) partagent la même restriction.
    if c.destination:
        from ..plu.destinations import SOUS_DESTINATIONS
        if c.destination not in SOUS_DESTINATIONS:
            raise HTTPException(status_code=400, detail=f"sous-destination inconnue : {c.destination}")
        interdit = _mem_cached(("dest_interdit", c.destination), 300.0,
                               lambda: _destination_interdit_keys(db, c.destination))
        if interdit:
            extra += (" AND NOT EXISTS (SELECT 1 FROM parcel_zone_plu zd WHERE zd.idu = p.idu"
                      " AND (p.commune || '||' || zd.zone_lib) = ANY(:f_dest_x))")
            extra_params["f_dest_x"] = interdit
    stats = _mem_cached(c.cache_key(), 30.0, lambda: _q_v2_stats(
        db, c.commune, run_label=c.source, extra_where=extra, extra_params=extra_params,
        exclure_slivers=True))   # FIX-FILTRES F2 : compteur = liste (slivers < 2 m² masqués des deux)
    page = _q_v2_list(db, c.commune, limit, offset, run_label=c.source,
                      extra_where=extra, extra_params=extra_params, sort=sort,
                      groupes=bool(groupes), segment=segment,
                      signal_niveau=signal, bande_groupe=bande) if limit else []
    out = {
        **stats,                                     # total, tiers, opportunites, opportunites_evenement,
                                                     # dossiers_* — la LISTE et les cartouches lisent LE MÊME
                                                     # point (M45-B L3) : plus jamais un compteur et une liste
                                                     # qui divergent sur les facettes.
        "compte": stats["total"],                    # le compteur (« 3 847 → 47 »)
        "page": page, "limit": limit, "offset": offset, "sort": sort or "rang",
    }
    if idus:
        # COHERENCE-FIX-1 (lot C) — MÊME périmètre que le compteur : le masque des slivers < 2 m²
        # manquait ICI seul → 13 972 idus contre compte 13 970 DANS LA MÊME réponse (audit).
        # CHASSE-FIX-2 (D05) — MÊME run que compteur/liste/stats : on résout la cascade (C1).
        # dryrun_parcel_evaluations s'arrête à l'étage 0 réel (q_v13_sources1) ; sans _cascade_run
        # la jointure sur `c.source` brut (q_v16) ne matchait AUCUNE ligne → carte peinte à 0
        # pendant que le compteur (lui résolu) disait N. Régression née de la bascule q_v15→q_v16.
        run_idus = _cascade_run(db, c.source)
        # CHASSE-DONNEES-FIX-1 (suite 2d, C-12 + C-29) — la liste d'IDU (ce que la CARTE peint) doit
        # avoir EXACTEMENT le périmètre de la PAGE d'aperçu : (1) hors étage 0 par défaut (C-12 : sinon
        # idus=205 contre page=[] sur une commune 100 % écartée → carte pleine / liste vide) ; (2) les
        # filtres Analyse `bande`/`signal` appliqués ICI aussi (C-29 : sinon un appelant idus=1&bande=A
        # peignait TOUTE la commune). Même gate et mêmes prédicats `sl` que _q_v2_list.
        _idus_base = "" if ("f_tiers" in (extra_params or {}) or "s2.tier" in extra
                            or _ETAGE0_SQL in extra) else f"AND NOT {_ETAGE0_SQL}"
        _sl_rdy = _score_labuse_ready(db)
        _idus_sl_join = ("LEFT JOIN score_labuse sl ON sl.parcel_id = p.id AND sl.run_label = :sl_run"
                         if _sl_rdy else "")
        _idus_sl = []
        _idus_params = {"c": c.commune, "run": run_idus, "v2run": _score_v2_run_id(db),
                        "minsurf": MIN_DISPLAY_SURFACE_M2, **extra_params}
        if _sl_rdy and signal in ("fort", "moyen", "faible"):
            _idus_sl.append("sl.signal_niveau = :sig"); _idus_params["sig"] = signal
        if _sl_rdy and bande in _BANDE_GROUPES_SQL:
            _idus_sl.append(_BANDE_GROUPES_SQL[bande]); _idus_base = ""   # la bande pilote seule (lève étage 0)
        if _sl_rdy:
            _idus_params["sl_run"] = _score_labuse_run()
        _idus_sl_where = ("AND " + " AND ".join(_idus_sl)) if _idus_sl else ""
        rows = db.execute(text(
            f"""
            SELECT p.idu
            FROM dryrun_parcel_evaluations d JOIN parcels p ON p.id = d.parcel_id
            LEFT JOIN parcel_p_score_v2 s2 ON s2.parcelle_id = p.idu AND s2.run_id = :v2run
            {_idus_sl_join}
            WHERE d.run_label = :run AND (CAST(:c AS text) IS NULL OR p.commune = :c)
              AND {_surface.SLIVER_MASK_SQL('p')}
              {extra} {_idus_base} {_idus_sl_where}
            LIMIT {_FILTRE_IDUS_CAP + 1}
            """), _idus_params).scalars().all()
        tronque = len(rows) > _FILTRE_IDUS_CAP
        out["idus"] = None if tronque else list(rows)
        out["idus_tronque"] = tronque
    return out


# COCORICO-1 (pt 10) — plafond de lignes d'un export Excel : protège la base partagée (une liste énorme
# ne doit pas lancer une requête lourde) et tient sous les 30 s. Au-delà, l'écran feuillette déjà ; le
# rapport de recette documente ce plafond.
_EXPORT_LISTE_CAP = 3000


@app.get("/export/liste.xlsx")
def export_liste_xlsx(c: FiltreCriteres = Depends(),
                      sort: str | None = Query(None, pattern="^(rang|mult|surface|surface_asc|commune|potentiel|adresse|labuse|labuse_potentiel|labuse_vente|labuse_surface|distance)$"),
                      signal: str | None = Query(None, pattern="^(fort|moyen|faible)$"),
                      bande: str | None = Query(None, pattern="^(qualite|nc|zero|A|B|C|D)$"),
                      analyse: int = Query(0, ge=0, le=1),
                      nom: str = Query("Liste"),
                      db: Session = Depends(get_db)) -> Response:
    """COCORICO-1 (pt 10) — export Excel de la « Liste brute » / de l'« Analyse LABUSE ». Réutilise
    EXACTEMENT la requête de liste de l'écran (`_q_v2_list`, mêmes critères et même run servi) : les
    valeurs sont celles déjà servies, aucun recalcul. Bornée à `_EXPORT_LISTE_CAP` lignes. La colonne
    « pièges et risques » n'est pas servie à ce niveau (son calcul serait géométrique lourd, interdit
    ici) : elle reste vide. L'analyse ajoute Score LABUSE (bande) et Signal."""
    from ..exports.listes_xlsx import MEDIA_XLSX, classeur_liste_bytes, nom_fichier
    if not (c.source and c.source.startswith("q_v")):
        raise HTTPException(status_code=404, detail="source requise : préciser ?source=<run q_v*> (run servi)")
    if analyse:
        # COCORICO-1 (reprise, pt 3) — l'« Analyse LABUSE » n'est PAS la même requête que la liste brute :
        # l'écran lit les scénarios persistés (`parcel_scenario_v2_runs`), SÉLECTION du jeu de filtres
        # complet, étage 0 inclus et foncier public sans équipement EXCLU (FONCIER-PUBLIC-1). On réutilise
        # EXACTEMENT cette sélection (même sous-requête `_scenario_selection_sql` + même jointure + même
        # clause foncier) pour que le nombre de lignes exportées ÉGALE le « N parcelles analysées » affiché.
        # Valeurs servies telles quelles (bande = Score, Signal depuis score_labuse, zone/surface/état) ;
        # aucun recalcul. Les colonnes que la carte d'analyse ne porte pas (SDP restante, propriétaire)
        # restent vides.
        from ..scoring.scenarios_v2_persist import ensure_table
        from ..scoring import scenarios_v2_build as _scn_build
        ensure_table(db)
        sel_sql, sel_params = _scenario_selection_sql(db, c)
        rows = db.execute(text(f"""
            WITH sel AS ({sel_sql})
            SELECT sv.idu, sv.commune, sv.surface_m2, sv.band AS bande,
                   sv.zone_prod_zone AS zone, sv.existing_m2, sl.signal_niveau AS signal_niveau
            FROM sel
            JOIN parcel_scenario_v2_runs sv ON sv.idu = sel.idu
                 AND sv.run_label = :scnrun AND sv.scenario = 'keep'
            LEFT JOIN score_labuse sl ON sl.run_label = sv.run_label AND sl.idu = sv.idu
            WHERE NOT (sv.public_land AND sv.public_facility IS NULL)
            ORDER BY sv.idu
            LIMIT :cap
        """), {**sel_params, "scnrun": c.source, "cap": _EXPORT_LISTE_CAP}).mappings().all()
        adr = _scn_build.adresses_pour(db, [r["idu"] for r in rows]) if rows else {}
        def _etat_scn(ex: int | None) -> str | None:
            return None if ex is None else ("bati" if ex > 0 else "nu")
        lignes = [{
            "idu": r["idu"], "adresse": adr.get(r["idu"]), "commune": r["commune"],
            "surface_cadastrale_m2": r["surface_m2"], "zone_plu": r["zone"],
            "etat_bien": _etat_scn(r["existing_m2"]), "sdp_restante_m2": None, "proprietaire_pm": None,
            "bande": r["bande"], "signal_niveau": r["signal_niveau"],
        } for r in rows]
    else:
        extra, extra_params = c.where()
        if c.destination:
            from ..plu.destinations import SOUS_DESTINATIONS
            if c.destination not in SOUS_DESTINATIONS:
                raise HTTPException(status_code=400, detail=f"sous-destination inconnue : {c.destination}")
            interdit = _mem_cached(("dest_interdit", c.destination), 300.0,
                                   lambda: _destination_interdit_keys(db, c.destination))
            if interdit:
                extra += (" AND NOT EXISTS (SELECT 1 FROM parcel_zone_plu zd WHERE zd.idu = p.idu"
                          " AND (p.commune || '||' || zd.zone_lib) = ANY(:f_dest_x))")
                extra_params["f_dest_x"] = interdit
        page = _q_v2_list(db, c.commune, _EXPORT_LISTE_CAP, 0, run_label=c.source,
                          extra_where=extra, extra_params=extra_params, sort=sort,
                          signal_niveau=signal, bande_groupe=bande)
        lignes = [{
            "idu": r.get("idu"), "adresse": r.get("adresse"), "commune": r.get("commune"),
            "surface_cadastrale_m2": r.get("surface_m2"),
            "zone_plu": r.get("zone_fam") or r.get("zone_lib"),
            "etat_bien": r.get("etat_bien"), "sdp_restante_m2": r.get("sdp_residuelle_m2"),
            "proprietaire_pm": r.get("proprio"),
        } for r in page]
    octets = classeur_liste_bytes(nom, lignes, analyse=bool(analyse))
    return Response(content=octets, media_type=MEDIA_XLSX,
                    headers={"Content-Disposition": f'attachment; filename="{nom_fichier(nom)}"'})


def _owner_famille(groupe, forme, denom) -> str:
    """Famille de propriétaire (public/prive/inconnu) pour le filtre carte (1.A — DGFiP). Source
    unique : classify_dgfip. `inconnu` = parcelle absente du fichier des morales (= particulier)."""
    if groupe is None and not denom:
        return "inconnu"
    from ..proprietaire_type import classify_dgfip
    return classify_dgfip(groupe, forme, denom)["famille"]


# ── K1 — facettes des filtres PROPRIÉTAIRE (valeurs réelles, comptes, millésime) ──

@app.get("/proprietaires/facettes")
def proprietaires_facettes(commune: str | None = None, db: Session = Depends(get_db)) -> dict:
    """Listes réelles pour les filtres propriétaire PM : formes juridiques et codes APE avec leurs
    comptes, couverture PM (pour « non couvert »), millésime de la source, et l'état du drapeau RGPD
    « âge du dirigeant » (l'UI ne montre le contrôle âge que s'il est ouvert)."""
    from ..proprietaire_facettes import facettes
    return facettes(db, commune)


@app.get("/proprietaires/autocomplete")
def proprietaires_autocomplete(q: str, commune: str | None = None,
                               db: Session = Depends(get_db)) -> dict:
    """Autocomplétion de la dénomination sur les noms RÉELS en base (jamais inventés)."""
    from ..proprietaire_facettes import autocomplete
    return {"suggestions": autocomplete(db, q, commune)}


# ── L1 (KF-2) — historique propriétaire PM par millésime + acquisitions récentes (CONSTAT, hors scoring) ──

@app.get("/proprietaires/note-classement")
def proprietaires_note_classement(db: Session = Depends(get_db)) -> dict:
    """CORRECTION-1 — note du runbook (BASCULE-PROD § Classement servi) pour les listes triées par
    classement : `{"note": {...}}` tant que le run servi est antérieur au chargement des propriétaires,
    `{"note": null}` ensuite. Même fonction que la fiche et le Scan patrimoine."""
    from ..proprietaire_servi import note_millesimes_classement
    return {"note": note_millesimes_classement(db)}


@app.get("/proprietaires/{idu}/historique")
def proprietaires_historique(idu: str, db: Session = Depends(get_db)) -> dict:
    """Timeline du propriétaire personne morale d'une parcelle (millésimes DGFiP 2019→2025) + les
    changements CONSTATÉS. `{}` si la parcelle n'a jamais eu de propriétaire moral connu. PM seulement."""
    from ..proprietaire_historique import historique
    return historique(db, idu) or {}


@app.get("/proprietaires/acquisitions")
def proprietaires_acquisitions(commune: str, depuis: int = 2022, limit: int = 200,
                               db: Session = Depends(get_db)) -> dict:
    """« Acquisitions récentes par secteur » : changements de propriétaire moral dans une commune,
    du plus récent au plus ancien. `commune` = nom de commune (résolu en INSEE). Constat, hors scoring."""
    from ..proprietaire_historique import acquisitions_recentes
    insee = db.execute(text("SELECT insee FROM commune_insee_logement WHERE commune = :c LIMIT 1"),
                       {"c": commune}).scalar()
    if not insee:
        return {"commune": commune, "n": 0, "acquisitions": [], "non_couvert": True}
    return {"commune": commune, **acquisitions_recentes(db, insee, depuis, limit)}


# ── K3 — calculette de taxe d'aménagement (formule publique, config datée, aucun taux inventé) ──

@app.get("/outils/taxe-amenagement/config")
def taxe_amenagement_config(idu: str | None = None) -> dict:
    """Valeurs forfaitaires + plafonds + source/année (config datée) — pour l'écran de la calculette."""
    from ..taxe_amenagement import config
    c = config(idu)
    return {"meta": c["meta"], "formules_locales": c["formules_locales"], "exonerations_locales": c["exonerations_locales"], "valeur_forfaitaire_m2": c["valeur_forfaitaire_m2"],
            "abattement": c["abattement"], "forfaits": c["forfaits"], "taux": c["taux"],
            "exoneration_surface_min_m2": c.get("exoneration_surface_min_m2")}  # RV2-V2 — CGI 1635 quater D


@app.get("/outils/taxe-amenagement/prefill")
def taxe_amenagement_prefill(idu: str, db: Session = Depends(get_db)) -> dict:
    """Contexte d'une parcelle pour pré-remplir : zone PLU, surface du TERRAIN (référence) et —
    RETOURS-13 R26 — la SDP CONSTRUCTIBLE AU GABARIT (résiduel du run servi) : LABUSE pré-remplit
    la surface taxable avec ce qu'il SAIT (étiqueté « pré-rempli, modifiable ») ; la surface du
    PROJET reste celle du client s'il la connaît — le champ reste éditable, rien n'est deviné
    au-delà de ce que le moteur calcule déjà."""
    _check_idu(idu)
    # RETOURS-15 U6 — provenance VÉRIFIÉE : `parcel_residuel` est la VUE M135 sur
    # parcel_residuel_runs WHERE is_served (run servi m135-run2-ile), PAS la table morte
    # parcel_residuel_bati. `deja_batie` (emprise > 0) est servi pour que l'écran nomme le
    # chiffre pour ce qu'il est : une SDP RESTANTE (résiduel), pas le gabarit entier.
    row = db.execute(text(
        # CONTENANCE-1 (Lot B) : la surface de terrain (base taxable pré-remplie) = contenance si
        # présente, sinon dessin.
        "SELECT p.commune, round(COALESCE(p.contenance_m2, p.surface_m2)) AS surface_terrain_m2, z.zone_libelle, z.zone_fam,"
        "       r.sdp_residuelle_m2 AS sdp_gabarit_m2, r.taux_emprise_pct,"
        # CHIRURGICAL-FIX-1 (E117) — emprise bâtie servie (BD TOPO/CoSIA), peuplée même pour une
        # parcelle NON constructible (donc absente de parcel_residuel). Repli de `deja_batie`.
        "       pmb.emprise_bati_m2"
        " FROM parcels p LEFT JOIN parcel_zone_plu z ON z.idu = p.idu"
        " LEFT JOIN parcel_residuel r ON r.parcel_id = p.id"
        " LEFT JOIN p_model_bati pmb ON pmb.idu = p.idu"
        " WHERE p.idu = :i"),
        {"i": idu}).mappings().first()
    if not row:
        raise HTTPException(404, _detail_parcelle_inconnue())
    sdp = row["sdp_gabarit_m2"]
    # OUTILS-FIX-5 L2 — le taux communal PUBLIC de la parcelle, par le MÊME id/résolution que la
    # fiche §7 (_taxe_amenagement_block : taux_communal_public(db, idu[:5])) et le Financier. Avant,
    # l'outil n'envoyait jamais `insee` et faisait recopier à la main un taux que LABUSE connaît
    # (24/24 communes en base) : total_eur restait null tant que l'utilisateur ne saisissait rien.
    # On sert donc l'insee (clé de la table) + le taux public daté, pour un affichage identique.
    # TAXE-FIX-1 point 3 — résolution PAR PARCELLE : secteur à taux majoré s'il existe, sinon taux
    # communal général (taux_parcelle). `secteur_majore` dit lequel. Même id que la fiche §7.
    from .. import taxe_amenagement as _tax
    pub = _tax.taux_parcelle(db, idu)
    return {"idu": idu, "commune": row["commune"], "insee": idu[:5],
            "surface_terrain_m2": row["surface_terrain_m2"],
            "zone_plu": row["zone_libelle"] or row["zone_fam"],
            # FRONT-CHIFFRES-2 (F28) — la FAMILLE de zone (U/AU/A/N) servie : le front décide
            # « locaux agricoles exonérés » sur `zone_famille === 'A'` au lieu d'une regex `/^A(?!U)/`
            # sur le libellé (même notion que la fiche §PLU, cf. F01a).
            "zone_famille": row["zone_fam"],
            "sdp_gabarit_m2": int(sdp) if (sdp is not None and sdp > 0) else None,
            # CHASSE-DOCS-FIX-1 (Lot 5) — ce pré-remplissage est la SDP RÉSIDUELLE (droits à bâtir
            # restants, bâti conservé), DISTINCTE de la « SDP du scénario » de l'Étude de faisabilité :
            # on le libelle pour que l'utilisateur ne confonde pas les deux.
            "sdp_gabarit_libelle": ("SDP résiduelle (droits à bâtir restants, bâti conservé)"
                                    if (sdp is not None and sdp > 0) else None),
            "deja_batie": bool((row["taux_emprise_pct"] and float(row["taux_emprise_pct"]) > 0)
                               or (row["emprise_bati_m2"] and float(row["emprise_bati_m2"]) > 0)),
            "taux_communal_pct": (pub["part_communale_pct"] if pub else None),
            "taux_communal_source": ("public" if pub else None),
            "taux_communal_millesime": (pub["millesime"] if pub else None),
            "taux_communal_perime": (pub["perime"] if pub else None),
            "secteur_majore": bool(pub and pub.get("secteur_majore"))}


from ..taxe_amenagement import LotTaxe, ProgrammeTaxe


@app.post("/outils/taxe-amenagement")
@app.get("/outils/taxe-amenagement")
def taxe_amenagement(
    # NU5-FIX-1 (A-O4) — SAISIES BORNÉES, comme la Calculette foncière (strictement bornée, 422).
    # Le calcul DIRECT acceptait toute valeur (statut 200) : surface 1e9 → 66,9 Md€, taux −5 % →
    # taxe NÉGATIVE, taux 9999 → 8,9 M€. On borne à la SOURCE (FastAPI rend 422 hors bornes) :
    # surfaces ≥ 0 et plafonnées (1 000 000 m² = 100 ha de plancher, déjà absurde) ; taux communal
    # 0–20 % (plafond légal du secteur majoré, CGI art. 1635 quater F) ; part départementale 0–2,5 %
    # (plafond légal). Une surface négative n'est plus « ramenée à 0 » en silence : elle est refusée.
    surface_taxable_m2: float = Query(0.0, ge=0, le=1_000_000),
    lots: list[LotTaxe] | ProgrammeTaxe | None = None,
    terrain_rehabilite: bool = False,
    ptz: bool = False, monument: bool = False,
    surface_existante_m2: float = Query(0.0, ge=0, le=1_000_000),
    residence_principale: bool = False, logement_aide: bool = False,
    nb_logements: int | None = Query(None, ge=1, le=100_000),
    surface_exoneree_m2: float = Query(0.0, ge=0, le=1_000_000),
    motif_exoneration: str | None = None,
    piscine_m2: float = Query(0.0, ge=0, le=100_000),
    pv_sol_m2: float = Query(0.0, ge=0, le=1_000_000),
    stationnement_ext_places: int = Query(0, ge=0, le=100_000),
    forfait_stationnement_eur: int | None = Query(None, ge=0),
    eoliennes_mats: int = Query(0, ge=0, le=10_000),
    taux_communal_pct: float | None = Query(None, ge=0, le=20),
    taux_departemental_pct: float | None = Query(None, ge=0, le=2.5),
    insee: str | None = None,
    idu: str | None = None,
    db: Session = Depends(get_db)) -> dict:
    """Estimation INDICATIVE, détaillée ligne par ligne. CIRCUIT-3 lot 6.2 : si un taux communal
    PUBLIC existe pour la commune (`insee`), la calculette l'utilise et N'EXIGE PLUS un taux saisi ;
    saisi + public présents → l'écart est exposé. Sans aucun des deux, le total n'est pas calculé.
    TAXE-FIX-1 point 1 — `surface_exoneree_m2` + `motif_exoneration` portent une exonération de
    plein droit (CGI 1635 quater D) : cette surface ne produit aucune part. TAXE-FIX-1 point 3 —
    `idu` fourni → le taux résolu PAR PARCELLE (secteur à taux majoré prioritaire) ; sinon `insee`
    → taux communal général. NU5-FIX-1 (A-O4) : saisies bornées (422 hors bornes, comme la Calculette)."""
    from ..taxe_amenagement import calculer, taux_communal_public, taux_parcelle
    surfaces = lots.surfaces if isinstance(lots, ProgrammeTaxe) else []
    if isinstance(lots, ProgrammeTaxe):
        lots = lots.lots
    if surfaces:
        formules = taxe_amenagement_config()["formules_locales"]
        for local in surfaces:
            formule = formules.get(local.categorie)
            if not formule or formule.get("projet_entier"):
                raise HTTPException(422, "Catégorie de surface inconnue.")
            if "seuil_principal_exclusif" in formule and local.surface_principale is None:
                raise HTTPException(422, "Indiquez la surface principale totale de la boutique.")
        surface_totale = (surface_taxable_m2 + surface_exoneree_m2 + sum(l.surface for l in surfaces)
                          + sum(l.surface * l.nombre for l in lots or []))
        if surface_totale > 1_000_000:
            raise HTTPException(422, "Surface totale du projet supérieure à 1 000 000 m².")
    if lots is not None and (not lots or len(lots) > 200 or sum(x.nombre * x.surface for x in lots) > 1_000_000
                             or any((surface_taxable_m2, surface_existante_m2, surface_exoneree_m2, nb_logements,
                                     residence_principale, logement_aide, motif_exoneration, ptz, monument))):
        raise HTTPException(422, "Programme collectif invalide ou surfaces saisies deux fois.")
    if ptz and (not residence_principale or logement_aide):
        raise HTTPException(422, "Le PTZ concerne une résidence principale hors régime social.")
    if forfait_stationnement_eur is not None:
        forfaits = taxe_amenagement_config()["forfaits"]
        if not forfaits["stationnement_ext_place"] <= forfait_stationnement_eur <= forfaits["stationnement_ext_place_max_delib"]:
            raise HTTPException(status_code=422, detail="Forfait de stationnement hors du barème annuel.")
    pub = taux_parcelle(db, idu) if idu else (taux_communal_public(db, insee) if insee else None)
    return calculer(
        lots=lots, surfaces=surfaces, terrain_rehabilite=terrain_rehabilite, ptz=ptz, monument=monument, idu_projet=idu, commune_projet=idu[:5] if idu else insee,
        forfait_stationnement_eur=forfait_stationnement_eur, surface_existante_m2=surface_existante_m2,
        surface_taxable_m2=surface_taxable_m2, residence_principale=residence_principale,
        logement_aide=logement_aide, nb_logements=nb_logements, surface_exoneree_m2=surface_exoneree_m2,
        motif_exoneration=motif_exoneration, piscine_m2=piscine_m2, pv_sol_m2=pv_sol_m2,
        stationnement_ext_places=stationnement_ext_places, eoliennes_mats=eoliennes_mats,
        taux_communal_pct=taux_communal_pct, taux_departemental_pct=taux_departemental_pct,
        taux_communal_public_pct=(pub or {}).get("part_communale_pct"),
        taux_communal_public_source=(pub or {}).get("source"),
        taux_communal_public_millesime=(pub or {}).get("millesime"),
        taux_communal_public_delib_date=(pub or {}).get("delib_date"),
        taux_communal_public_maj_at=(pub or {}).get("maj_at"),
        taux_communal_public_perime=(pub or {}).get("perime"),
        taux_communal_secteur_majore=bool((pub or {}).get("secteur_majore")))


@app.get("/map/parcels.geojson")
def parcels_geojson(commune: str | None = None, limit: int = Query(60000, ge=0, le=200000),
                    source: str | None = None, db: Session = Depends(get_db)) -> dict:
    """Parcelles (géométrie simplifiée 4326) + verdict SERVI, pour la carte colorée.

    M37 : DÉFAUT = run servi (`Q_A_RUN_LABEL`, lu du point de vérité unique
    `config/served_run.txt`) → toujours le scoring premium v2 (`dryrun_parcel_evaluations`),
    tier servi. Le fallback legacy `parcel_evaluations.status` (rail éteint M37) est SUPPRIMÉ —
    un seul chemin, une seule vérité. Le front envoyait déjà `?source=…` via le helper `q()`."""
    return _q_v2_geojson(db, commune, limit, run_label=source or runs.cascade())  # C1 : run cascade


#: statuts de la matrice premium v2 (dryrun) — source de vérité du Socle V1.
_Q_V2_STATUTS = ("chaude", "a_surveiller", "a_creuser", "ecartee", "exclue")


def _cascade_run(db: Session, run_label: str | None = None) -> str:
    """COHÉRENCE-RUN-1 (C1) — le run dont LIRE la cascade (dryrun_*) pour un run demandé. Le front
    envoie `?source=<run servi>` (scoring) ; ce run peut RÉUTILISER l'étage 0 d'un autre (q_v14 →
    q_v13_sources1). On résout donc TOUJOURS (pas seulement quand `run_label is None`) : sinon la
    cascade passée en clair par l'URL court-circuitait l'alias et servait 0 ligne. Égal au run
    demandé pour tout run qui possède sa propre cascade (cas normal)."""
    from ..bascule_flux import resoudre_cascade_run
    rl = run_label or runs.current()
    # VITESSE-FICHE-2 — la résolution est une CONSTANTE du run (lit `p_score_v2_runs.params` +
    # sonde la présence de cascade) qui ne change qu'à une bascule/rescoring, mais coûtait ~4
    # requêtes/fiche dont 2 sondes `dryrun_parcel_evaluations` lentes (plan générique → 60-180 ms
    # mesurés). Mémorisée par run (TTL 60 s, même cadence que le cache de fiche) : résultat
    # IDENTIQUE, calculé une fois par run servi au lieu d'à chaque fiche.
    return _mem_cached(("cascade-run", rl), 60.0,
                       lambda: (resoudre_cascade_run(db, rl)[0] or rl))


def _score_v2_run_id(db: Session) -> str | None:
    """Dernier run scoring v2 (P×C) — None si la table n'existe pas ou est vide.
    Correctif M5 (verdict d'en-tête) : quand un run v2 existe, le tier v2 pilote le
    verdict affiché partout (fiche, listes, carte) ; l'étage 0 du run SERVI prime
    (`etage0`, calculé sur d.status — le pipeline v2 peut lire un autre run cascade).
    None → LEFT JOIN sur run_id NULL → colonnes NULL → repli legacy silencieux.

    ÉPINGLÉ AU LABEL (fix pré-lancement) : le run v2 servi est celui de `Q_A_RUN_LABEL`
    (source unique de vérité du run servi), PAS « le dernier run v2 par timestamp ». Un run
    v2 futur sous un autre label ne devient donc JAMAIS servi tant que Q_A_RUN_LABEL n'a pas
    été changé (= décision explicite, comme une bascule) — ferme la bombe latente du diagnostic.
    Si le label n'est pas (encore) présent en table → None → repli legacy."""
    if not db.execute(text("SELECT to_regclass('p_score_v2_runs')")).scalar():
        return None
    return db.execute(text(
        "SELECT run_id FROM p_score_v2_runs WHERE run_id = :label LIMIT 1"),
        {"label": runs.current()}).scalar()


#: cache mémoire du nombre de parcelles analysées par run (théâtre M52 L2). Le compte est GELÉ
#: à l'écriture du run (`p_score_v2_runs.n_parcelles`) — pas un COUNT(*) par fiche.
_PARC_ANALYSEES: dict[str, int | None] = {}


def _parc_analysees(db: Session, run: str | None) -> int | None:
    """Nombre de parcelles analysées du run servi (théâtre « N parcelles analysées »). Lit le
    compte GELÉ dans `p_score_v2_runs.n_parcelles` (aucun COUNT par requête). Requête EN
    begin_nested (contrat savepoint : toute requête ajoutée au build de fiche est isolée)."""
    if not run:
        return None
    if run not in _PARC_ANALYSEES:
        with db.begin_nested():
            _PARC_ANALYSEES[run] = db.execute(text(
                "SELECT n_parcelles FROM p_score_v2_runs WHERE run_id = :r"), {"r": run}).scalar()
    return _PARC_ANALYSEES[run]


def _qualite_commune(insee: str | None) -> dict | None:
    """M52 L4 — qualité PAR COMMUNE, DITE (mesure réelle gelée : `config/qualite_commune.yaml`,
    dérivé de l'audit RR fold 2025 OOS). Renvoie le RR intra-commune, l'échantillon, le drapeau
    « fragile » (<5 positifs → fréquence indicative) et une phrase honnête. `degradee` arme le
    rappel discret en fiche parcelle. PRÉSENTATION SEULE : aucun tier, aucun seuil, aucun modèle."""
    if not insee:
        return None
    try:
        cfg = config.load_yaml_config("qualite_commune")
    except FileNotFoundError:
        return None
    c = (cfg.get("communes") or {}).get(insee)
    if not c:
        return None
    rr_ile = (cfg.get("ile") or {}).get("rr_1158")
    # M52-B micro-correction (règle Lot D audit RR : JAMAIS la fausse précision) — le RR île
    # affiché est un ordre de grandeur, pas une mesure au centième. On DIT « ~6,7 » (une décimale,
    # virgule FR, tilde d'approximation) au lieu de « 6.73 ». La valeur brute reste en config.
    rr_ile_dit = f"~{rr_ile:.1f}".replace(".", ",") if isinstance(rr_ile, (int, float)) else None
    fragile = bool(c.get("positifs_faibles"))
    nom = c.get("commune")
    n = c.get("n_hors_copro")
    rr = c.get("rr_intra")
    n_fr = f"{n:,}".replace(",", " ") if isinstance(n, int) else str(n)   # espace fine insécable comme séparateur de milliers
    if fragile:
        libelle = (f"{nom} : marché peu actif ({n_fr} parcelles analysées, base {c.get('taux_base_pct')} %) — "
                   "le classement reste fiable, la fréquence exacte est indicative (échantillon limité : "
                   "pouvoir discriminant mesuré sur moins de 5 ventes dans le haut du classement).")
    else:
        libelle = (f"{nom} : pouvoir discriminant RR {rr} mesuré sur {n_fr} parcelles (robuste, "
                   f"≥ 5 ventes dans le haut du classement) — île {rr_ile_dit or rr_ile}.")
    return {
        "commune": nom, "insee": insee, "rr_intra": rr, "rr_ile": rr_ile, "rr_ile_dit": rr_ile_dit,
        "echantillon": n, "taux_base_pct": c.get("taux_base_pct"),
        "fragile": fragile, "degradee": fragile, "libelle": libelle,
        "source": "audit RR fold 2025 (out-of-sample) · mesure seule",
    }


def _division_fiche(db: Session, idu: str, surface_m2: float | None) -> dict | None:
    """M129-C P3 — la ligne « Division » de la fiche (un seul juge : division_or_candidates).

    CIRCUIT-1 lot 2.3 — SCOPÉ AU RUN SERVI : les candidats d'un run mort (q_v10_m129 restait
    servi 2 runs après sa bascule) ne sont PLUS montrés. Tant que le run courant n'a pas ses
    candidats (recalcul au geste Calculer, lot 3), la fiche dit « divisibilité non recalculée
    pour ce run » plutôt qu'une valeur d'un run mort. Lot 3.1 : le run lu est celui du
    MANIFESTE (`manifeste.division_run()`, repli runs.current() tant qu'il n'est pas posé)."""
    from .. import manifeste as _manifeste
    run = _manifeste.division_run()
    r = db.execute(text(
        "SELECT residuel_m2, residuel_facade_m, type_division, "
        "       (coalesce(note_revue,'') <> '') AS revue "
        "FROM division_or_candidates WHERE idu = :i AND run_label = :r"),
        {"i": idu, "r": run}).mappings().first()
    if not r:
        # un candidat existe pour un AUTRE run → l'honnêteté : non recalculé, jamais la vieille valeur
        autre = db.execute(text(
            "SELECT 1 FROM division_or_candidates WHERE idu = :i LIMIT 1"), {"i": idu}).scalar()
        if autre:
            return {"lot_m2": None, "facade_m": None, "type": None, "statut_revue": None,
                    "potentiel_lots": None, "potentiel_source": None, "non_recalcule": True,
                    "ligne": "divisibilité non recalculée pour ce run"}
        return None
    try:
        from .. import config as _cfg
        lot_type = float(_cfg.seuils_geometrie()["division_or"].get("lot_type_m2_defaut", 350))
    except Exception:  # noqa: BLE001
        lot_type = 350.0
    pot = max(1, int((surface_m2 or 0) // lot_type)) if surface_m2 else None
    return {
        "lot_m2": int(r["residuel_m2"]) if r["residuel_m2"] is not None else None,
        "facade_m": float(r["residuel_facade_m"]) if r["residuel_facade_m"] is not None else None,
        "type": r["type_division"],
        "statut_revue": "vérifié" if r["revue"] else "calculé, non revu",
        "potentiel_lots": pot,                       # ESTIMÉ — surface ÷ lot type (config)
        "potentiel_source": "Estimé — surface ÷ lot type de la zone (config), pas une promesse",
        "ligne": (f"1 lot détachable de {int(r['residuel_m2'])} m²"
                  + (f" (façade {r['residuel_facade_m']:.0f} m)" if r["residuel_facade_m"] else "")
                  + (f" · potentiel total ~{pot} lots (Estimé)" if pot else "")),
    }


def _data_sources_fiche(db: Session, parcel_id: int, run_label: str) -> list[dict]:
    """M52 L3 — « Les données » : sources RÉELLEMENT utilisées sur CETTE fiche (distinct des
    couches cascade), avec millésime et fiabilité. Réutilise la table `data_sources` (0 nouvelle
    donnée). Requête EN begin_nested (contrat savepoint : requête ajoutée au build de fiche)."""
    with db.begin_nested():
        # EXPORTS-1 (6.4, audit B13) : millésime COMPOSÉ — millésime amont, sinon date amont VUE
        # par la sentinelle, sinon date d'ingestion ÉTIQUETÉE comme telle ; sinon cellule masquée.
        _has_sv = bool(db.execute(text(
            "SELECT to_regclass('source_veille') IS NOT NULL")).scalar())
        _sv_col = "sv.dernier_vu" if _has_sv else "NULL AS dernier_vu"
        _sv_join = "LEFT JOIN source_veille sv ON sv.source_id = ds.id" if _has_sv else ""
        rows = db.execute(text(
            f"""SELECT DISTINCT ds.name, ds.category, ds.provider,
                      ds.source_millesime, ds.source_horizon_at, ds.reliability_level,
                      {_sv_col}, ds.last_sync_at
               FROM dryrun_cascade_results cr JOIN data_sources ds ON ds.id = cr.data_source_id
               {_sv_join}
               WHERE cr.run_label = :run AND cr.parcel_id = :pid
               ORDER BY ds.category, ds.name"""),
            {"run": run_label, "pid": parcel_id}).mappings().all()
    # CIRCUIT-6 lot 0 — libellés de fiabilité RATTACHÉS (vocabulaires.py, un littéral un endroit).
    # M70 décision 4 : « suivie », jamais « vérifiée » (source_checks vide, rien ne l'adosse).
    from ..vocabulaires import FIABILITE_LIBELLES as _FIAB
    # CIRCUIT-6 lot 7 (fuite n°1) — le manifeste devient PAR PARCELLE : la participation
    # cascade (même batterie partout → liste quasi identique) ne suffit plus ; une source de
    # type parcelle/commune ne reste que si elle a RÉELLEMENT une valeur pour CETTE parcelle
    # (moteur de remplissage G2, jointures rapides ; les couches carte et les API en direct
    # restent — la cascade a bien participé).
    try:
        from ..circuit_etats import NOM_VERS_SLUG as _nvs_m
        from ..registre import remplissage as _rempl_m
        _p = db.execute(text("SELECT idu, commune FROM parcels WHERE id = :pid"),
                        {"pid": parcel_id}).first()
        if _p:
            _temoin = [(_p[0], _p[0][:5], _p[1] or "")]
            # VITESSE-FICHE-2 — introspection du catalogue (table → colonnes du schéma public),
            # PARTAGÉE par tous les appels remplissage_source. Sans elle, chaque source refaisait
            # `to_regclass` + `information_schema.columns` PAR table de son réservoir (≈ 40 requêtes
            # catalogue/fiche — le gros des 55 requêtes du bloc). C'est le chemin pour lequel le
            # paramètre `schema` a été ajouté (mesurer_vitrine/admin). MÉMORISÉE (TTL 60 s) : le
            # catalogue est une CONSTANTE du jeu de données et `schema_public` scanne TOUT
            # `information_schema.columns` (coûteux) — inutile de le refaire par fiche. Valeurs servies
            # IDENTIQUES : schema_public donne la même existence/colonnes que to_regclass et
            # information_schema sur le schéma public ; les count(...) réels sont inchangés.
            _schema = _mem_cached(("schema-public",), 60.0, lambda: _rempl_m.schema_public(db))
            _gardees = []
            for r in rows:
                _slug = _nvs_m.get(r["name"])
                if _slug:
                    _m = _rempl_m.remplissage_source(db, _slug, _temoin, sans_carte=True, schema=_schema)
                    if _m["type"] in ("parcelle", "commune") and not _m["remplis"]:
                        continue        # branchée mais RIEN pour cette parcelle : pas au manifeste
                _gardees.append(r)
            rows = _gardees
    except Exception:  # noqa: BLE001 — le manifeste ne casse jamais la fiche
        pass
    out = []
    # RECETTE-8 W16 — le millésime affichable vient du PRODUCTEUR UNIQUE (millesime_source.composer),
    # le même que le pied de section (registre/valeur.py) → une source, une seule vérité par document.
    from ..millesime_source import composer as _composer_mill, nettoyer_notes_internes
    # FIX-NU3-3 (L-MIL-01) — l'INSEE de la parcelle, pour dater le PPR par SA commune (pas la date la
    # plus récente d'AILLEURS). Dérivé de l'IDU (5 premiers car.), lecture légère en savepoint.
    _insee_fiche = None
    try:
        with db.begin_nested():
            _idu_fiche = db.execute(text("SELECT idu FROM parcels WHERE id = :pid"),
                                    {"pid": parcel_id}).scalar()
        _insee_fiche = str(_idu_fiche)[:5] if _idu_fiche else None
    except Exception:  # noqa: BLE001
        _insee_fiche = None
    from .. import ppr as _ppr
    _PPR_SOURCE_NOM = "DEAL Réunion — PPR / aléas"
    for r in rows:
        # composer nettoie déjà le millésime (D6) ; on nettoie aussi le fournisseur (« propre non
        # public ») — le catalogue data_sources partagé n'est PAS modifié (nettoyage au bord).
        mill = _composer_mill(r["source_millesime"], source_horizon_at=r["source_horizon_at"],
                              dernier_vu=r["dernier_vu"], last_sync_at=r["last_sync_at"])
        # FIX-NU3-3 (L-MIL-01) — le PPR est COMMUNAL : on date par la commune de la parcelle.
        if r["name"] == _PPR_SOURCE_NOM:
            _mc = _ppr.libelle_millesime_commune(db, _insee_fiche)
            if _mc:
                mill = _mc
        # EXPORTS-FIX-4 — personnes morales : le millésime RÉELLEMENT servi (2026), pas le panel 2019→2025.
        from ..faits_parcelle import SOURCE_PM_NOM, millesime_pm_servi
        if r["name"] == SOURCE_PM_NOM:
            mill = millesime_pm_servi(db) or mill
        out.append({
            "nom": r["name"], "categorie": r["category"],
            "fournisseur": nettoyer_notes_internes(r["provider"]),
            "millesime": mill,
            "fiabilite": _FIAB.get(r["reliability_level"], r["reliability_level"]),
        })
    # CHASSE-DONNEES-FIX-1 (suite 2d, D-58) — le SOCLE hors-cascade RÉELLEMENT servi sur CHAQUE fiche
    # (Cadastre = contenance/géométrie, BAN = adresse, CatNat = arrêtés commune) : jamais dans la
    # cascade donc jamais listé ici, son millésime jamais montré alors que le docstring promet « les
    # sources RÉELLEMENT utilisées ». On l'ajoute (dédup par nom). SAVEPOINT : jamais bloquant.
    try:
        with db.begin_nested():
            _vus = {o["nom"] for o in out}
            _socle = db.execute(text(
                "SELECT name, category, provider, source_millesime, source_horizon_at, "
                "       reliability_level, last_sync_at FROM data_sources "
                "WHERE lower(name) LIKE 'cadastre%' OR lower(name) LIKE '%adresse nationale%' "
                "   OR lower(name) LIKE 'catnat%' OR lower(name) LIKE 'ban%' "
                "ORDER BY category, name")).mappings().all()
        for r in _socle:
            if r["name"] in _vus:
                continue
            out.append({
                "nom": r["name"], "categorie": r["category"],
                "fournisseur": nettoyer_notes_internes(r["provider"]),
                "millesime": _composer_mill(r["source_millesime"], source_horizon_at=r["source_horizon_at"],
                                            dernier_vu=None, last_sync_at=r["last_sync_at"]),
                "fiabilite": _FIAB.get(r["reliability_level"], r["reliability_level"]),
                "socle": True,   # hors cascade : fondation de la fiche (contenance, adresse, aléas)
            })
    except Exception:  # noqa: BLE001 — ajout additif, jamais bloquant pour la fiche
        pass
    return out


def _q_v2_geojson(db: Session, commune: str | None, limit: int, run_label: str | None = None) -> dict:
    """Parcelles + matrice premium v2 (dryrun_parcel_evaluations). `status` = matrice_statut ;
    Q/A + complétude + événement rouge exposés (exigences #1/#2/#4). Une parcelle exclue à
    l'étage 0 apparaît en `ecartee` ; les `evenement='rouge'` (BODACC ouvert) sont marquées.
    M6 2a (§1.8) : l'adresse BAN entre dans les properties (cartes de résultats mode commune) —
    lateral indexé, mesuré +0,3 s / +1,7 MB sur Saint-Paul (51k parcelles, base 8,2 s / 38,6 Mo).

    COHÉRENCE-RUN-1 (C1) : ici `:run` alimente la CASCADE (dryrun d.run_label / cascade_results) et
    `:v2run` le score v2 — deux params SÉPARÉS. Le run de cascade par défaut est `runs.cascade()`
    (= scoring sauf run à étage 0 emprunté, q_v14 → q_v13_sources1) ; sinon la carte perdait ses
    flags/événements sous un tel run (constat lot A)."""
    run_label = _cascade_run(db, run_label)   # C1 : résout la cascade (empruntée si étage 0 réutilisé)
    # M6.2 perf (#1) : adresse BAN via la table matérialisée `parcel_adresse` (LEFT JOIN PK
    # indexé) quand elle existe — sinon repli sur le LATERAL par-parcelle (~5,4 s pour 21k en
    # commune). Les deux produisent la MÊME adresse (DISTINCT ON = même ORDER BY que le lateral).
    if _adresse_ready(db):
        ban_cols = ", pa.ban_voie, pa.ban_cp, pa.ban_commune"
        ban_join = "LEFT JOIN parcel_adresse pa ON pa.idu = p.idu"
    elif _ban_ready(db):
        ban_cols = ", ban.ban_voie, ban.ban_cp, ban.ban_commune"
        ban_join = _ban_lateral("p.idu")
    else:
        ban_cols = ", NULL AS ban_voie, NULL AS ban_cp, NULL AS ban_commune"
        ban_join = ""
    # M6.1 item 1 : zone PLU dominante (jointure PK légère) — NULL si table pas encore bâtie
    zone_ok = _zone_plu_ready(db)
    zone_cols = (", zp.zone_lib, zp.zone_fam" if zone_ok
                 else ", NULL AS zone_lib, NULL AS zone_fam")
    zone_join = "LEFT JOIN parcel_zone_plu zp ON zp.idu = p.idu" if zone_ok else ""
    # RECETTE-3 (T4) — segment « un pro a déposé un permis » côté CARTE/commune (parité avec le
    # listing île) : le CTE pro_pc en tête du WITH, la jointure et la colonne dans base. + etat_bien
    # (nu/bati_encore/bati_max) exposé aux properties pour la segmentation client en mode commune.
    _permits = _permits_ready(db)
    geo_pro_cte = f"{_PRO_PC_CTE},\n        " if _permits else ""
    geo_pro_join = "LEFT JOIN pro_pc gpc ON gpc.idu = p.idu" if _permits else ""
    geo_pro_col = ("(gpc.idu IS NOT NULL AND coalesce(vs.owner_type,'pp') = 'pp')"
                   if _permits else "false")
    # M6.2 perf (#1) : la FeatureCollection est assemblée EN SQL (json_build_object + json_agg) et
    # renvoyée en STRING BRUTE — l'ancienne version faisait `json.loads(g)` × 51k puis FastAPI
    # re-sérialisait (~13 s côté Python pour ~1 s de SQL). Le SELECT interne est INCHANGÉ (mêmes
    # colonnes/jointures) ; les transformations Python (round, _fmt_ban, "rouge", bool…) sont
    # traduites 1:1 en SQL. Sortie vérifiée BYTE-À-BYTE identique (Salazie 7032 + Saint-Paul 51005).
    # Le json_build de 51k features reste ~11 s côté Postgres (plancher mesuré) → résultat CACHÉ
    # par (commune, run) via _geojson_cached : payé une fois, instantané ensuite.
    v2run = _score_v2_run_id(db)
    # CLOISON exfiltration (P0) : le nom du propriétaire (PM) ne sort JAMAIS par le dump ÎLE
    # ENTIÈRE (commune absente) — ce canal de masse ne doit pas déverser l'identité des
    # propriétaires. En mode COMMUNE (borné, usage normal de la carte), proprio/owner_type
    # restent exposés. Le front sert l'île en TUILES (les tuiles ne portent aucun propriétaire).
    _own_proprio = "b.proprio" if commune else "NULL"
    _frac_case = _fraction_sql_case("b.p_raw")   # M135 — fraction humaine EN SQL (geojson caché), config-driven
    _own_type = "b.owner_type" if commune else "NULL"
    _geo_sql = text(
        f"""
        WITH {geo_pro_cte}base AS (
        SELECT p.idu, p.surface_m2, p.contenance_m2,
               ST_AsGeoJSON(ST_SimplifyPreserveTopology(p.geom, 0.00002)) AS g,
               s2.tier AS tier_v2, s2.rang AS rang_v2, s2.mult_base AS mult_v2,
               s2.p_raw AS p_raw, s2.top5_contributions AS top5,   -- M135 : fraction + raison (carte)
               s2.copro AS copro_v2, s2.event_date,
               (vw.parcelle_id IS NOT NULL) AS veille,
               (d.status IN ('exclue', 'faux_positif_probable')) AS etage0,
               d.status AS status, d.opportunity_score,  -- M129-B : matrice morte → statut cascade
               d.completeness_score, r.sdp_residuelle_m2, r.sous_densite, r.taux_emprise_pct,
               {geo_pro_col} AS permis_pro,     -- RECETTE-3 (T4) : « un pro a déposé un permis »
               (ev.parcel_id IS NOT NULL) AS evenement_rouge, fl.flags,
               cl.n AS cluster, COALESCE(cl.denom, own.denomination) AS proprio,
               vs.v_score, vs.v_band, vs.owner_type,
               -- CRED-4 : fraîcheur du signal V daté le plus récent (BODACC/cessation/DPE)
               (SELECT max(s1->>'date_evenement') FROM jsonb_array_elements(vs.signals) s1
                 WHERE s1->>'date_evenement' IS NOT NULL)    AS v_dernier_signal,
               (SELECT array_agg(s0->>'code') FROM jsonb_array_elements(vs.signals) s0) AS v_sig
               {ban_cols}{zone_cols}
        FROM parcels p
        {ban_join}
        {zone_join}
        JOIN dryrun_parcel_evaluations d ON d.parcel_id = p.id AND d.run_label = :run
        LEFT JOIN parcel_p_score_v2 s2 ON s2.parcelle_id = p.idu AND s2.run_id = :v2run
        LEFT JOIN parcel_veille_succession vw ON vw.parcelle_id = p.idu
        LEFT JOIN parcel_v_score vs ON vs.parcelle_id = p.idu
        LEFT JOIN parcelle_personne_morale own ON own.idu = p.idu AND {_sql_pmp(db, 'own')}
        LEFT JOIN (SELECT pm2.siren, count(*) AS n, max(pm2.denomination) AS denom
                   FROM dryrun_parcel_evaluations d2
                   JOIN parcels p2 ON p2.id = d2.parcel_id
                   JOIN parcel_p_score_v2 s22 ON s22.parcelle_id = p2.idu AND s22.run_id = :v2run
                   JOIN parcelle_personne_morale pm2 ON pm2.idu = p2.idu AND {_sql_pmp(db, 'pm2')}
                   WHERE d2.run_label = :run AND s22.tier IN ('brulante', 'chaude', 'priorite', 'a_suivre')
                     AND NOT (d2.status IN ('exclue', 'faux_positif_probable'))
                     AND pm2.siren IS NOT NULL
                   GROUP BY pm2.siren HAVING count(*) > 1) cl ON cl.siren = own.siren
        LEFT JOIN parcel_residuel r ON r.parcel_id = p.id AND r.cause IS NULL
        {geo_pro_join}
        LEFT JOIN (SELECT DISTINCT parcel_id FROM dryrun_cascade_results
                   WHERE run_label = :run AND evenement = 'rouge') ev ON ev.parcel_id = p.id
        -- flags actifs par parcelle (filtres métier) : couches en SOFT_FLAG + ABF non instruit.
        -- M6.2 perf (#1) : SCOPÉ à la commune (join parcels) — sinon cette agrégation scanne les
        -- 14 M lignes de dryrun_cascade_results à l'île entière (~5,4 s FIXE) à CHAQUE requête
        -- commune. Les flags sont PAR PARCELLE (indépendants entre parcelles) → scoper est
        -- sémantiquement identique. Commune NULL (mode île, rare en geojson) = comportement inchangé.
        LEFT JOIN (SELECT cr.parcel_id, array_agg(DISTINCT cr.layer_name) AS flags
                   FROM dryrun_cascade_results cr
                   JOIN parcels pf ON pf.id = cr.parcel_id
                        AND (CAST(:c AS text) IS NULL OR pf.commune = :c)
                   WHERE cr.run_label = :run AND (cr.result = 'SOFT_FLAG'
                         OR (cr.layer_name = 'abf' AND cr.result = 'UNKNOWN'))
                   GROUP BY cr.parcel_id) fl ON fl.parcel_id = p.id
        WHERE (CAST(:c AS text) IS NULL OR p.commune = :c)
          AND {_surface.SLIVER_MASK_SQL('p')}
        LIMIT :lim
        )
        SELECT json_build_object('type', 'FeatureCollection', 'features',
          coalesce(json_agg(json_build_object(
            'type', 'Feature',
            'geometry', b.g::json,
            'properties', json_build_object(
              'idu', b.idu,
              'surface_m2', CASE WHEN b.surface_m2 IS NULL OR b.surface_m2 = 0 THEN NULL
                                 ELSE round(b.surface_m2)::int END,
              -- CONTENANCE-1 (Lot B) : surface de terrain (contenance si présente, sinon dessin) —
              -- le filtre carte et le survol portent sur ce chiffre, cohérent avec la fiche/liste.
              'surface_terrain_m2', CASE WHEN COALESCE(b.contenance_m2, b.surface_m2) IS NULL
                                              OR COALESCE(b.contenance_m2, b.surface_m2) = 0 THEN NULL
                                         ELSE round(COALESCE(b.contenance_m2, b.surface_m2))::int END,
              'adresse', CASE WHEN b.ban_voie IS NULL OR b.ban_voie = '' THEN NULL
                              ELSE b.ban_voie || CASE
                                WHEN NULLIF(concat_ws(' ', b.ban_cp, b.ban_commune), '') IS NOT NULL
                                THEN ', ' || concat_ws(' ', b.ban_cp, b.ban_commune) ELSE '' END END,
              'status', b.status,
              'tier_v2', b.tier_v2, 'rang_v2', b.rang_v2, 'mult_v2', b.mult_v2,
              'fraction', {_frac_case}, 'top5', b.top5,   -- M135 : fraction (SQL) + top5 (raison au front)
              'etage0', b.etage0,
              -- M129-B : q_score/a_score/a_completude retirés (matrice morte)
              'completeness_score', b.completeness_score,
              'sdp_residuelle_m2', b.sdp_residuelle_m2, 'sous_densite', b.sous_densite,
              -- RECETTE-3 (T4) : état du bien + signal « pro a déposé un permis » (segmentation client)
              'etat_bien', CASE WHEN b.taux_emprise_pct IS NULL THEN 'non_mesure'  -- FIX-1 Lot 4 (E-67)
                                WHEN b.taux_emprise_pct < 5 THEN 'nu'
                                WHEN COALESCE(b.sdp_residuelle_m2, 0) > 0 THEN 'bati_encore'
                                ELSE 'bati_max' END,
              'permis_pro', b.permis_pro,
              'evenement', CASE WHEN b.evenement_rouge THEN 'rouge' ELSE NULL END,
              'evenement_date', CASE WHEN b.event_date IS NULL THEN NULL ELSE b.event_date::text END,
              'flags', to_jsonb(coalesce(b.flags, '{{}}')),
              'cluster', CASE WHEN b.cluster IS NULL OR b.cluster = 0 THEN NULL ELSE b.cluster::int END,
              'proprio', {_own_proprio}, 'v_score', b.v_score, 'v_dernier_signal', b.v_dernier_signal,
              'v_band', b.v_band, 'owner_type', {_own_type},
              'copro_v2', coalesce(b.copro_v2, false), 'veille', b.veille,
              'v_sig', to_jsonb(coalesce(b.v_sig, '{{}}')),
              'zone_lib', b.zone_lib, 'zone_fam', b.zone_fam
            )
          )), '[]'::json))::text
        FROM base b WHERE b.g IS NOT NULL
        """)

    def _compute() -> str:
        return db.execute(_geo_sql, {"c": commune, "run": run_label, "lim": limit,
                                     "minsurf": MIN_DISPLAY_SURFACE_M2, "v2run": v2run}).scalar() \
            or '{"type":"FeatureCollection","features":[]}'

    # Cache serveur en mode COMMUNE (le cas lourd, 51k features) ; île = tuiles (pas ce chemin).
    fc = _geojson_cached((commune, run_label, v2run, limit), _compute) if commune else _compute()
    # source=<run> pinné dans l'URL → le contenu ne change qu'au re-run (rare) : cache navigateur court.
    return Response(content=fc, media_type="application/json",
                    headers={"Cache-Control": "public, max-age=600"})


#: tris de la liste (M5.1 lot 1.3) — rang P par défaut ; ×N, surface, commune en options ;
#: 'v' (vendabilité) accepté mais deprecated (disparu du sélecteur). Deux formes : sur les
#: alias de la requête de page (p/d/s2/ev/vs) et sur la page matérialisée (pg).
# ── ANALYSE-1 — le NOUVEAU moteur (Score LABUSE + Signal de mutation) lu par l'écran Analyse ──
# SOURCES-FIX-2 lot B — POINTEUR UNIQUE : le Score LABUSE (bande + Signal) suit le RUN SERVI
# (`runs.current()` = point de vérité unique config/served_manifest.json / served_run.txt), la MÊME
# source que la carte, la fiche, les filtres, la page Données et le Dossier. Il n'est PLUS figé sur le
# run CANDIDAT « q_v15 » : deux « Classement LABUSE » de deux runs ne coexistent plus dans le produit.
# Le candidat ne se lit QUE depuis l'admin — la bascule (page Données) le promeut sous son nom, ou
# l'override explicite `LABUSE_SCORE_RUN=q_v15` le nomme pour un contrôle admin. Tant que le run servi
# n'a pas de lignes dans `score_labuse` (cas actuel : q_v11_m137 absent de la table), le Score LABUSE
# reste NULL partout (fiche/Analyse/Comparer) — cohérent avec la carte ; la bascule le rend visible d'un
# coup. Aucune recette de bascule ici : on fixe le pointeur sur ce qui est servi aujourd'hui.
# ALGO-FIX-1 (point 2) — LU À CHAQUE REQUÊTE, plus figé à l'import (E7). Avant, `SCORE_LABUSE_RUN`
# était une CONSTANTE évaluée une fois au chargement du module → une bascule à chaud (manifeste relu
# par runs.current()) laissait l'Analyse et la fiche sur l'ANCIEN run Score LABUSE jusqu'au
# redémarrage, alors que tout le reste du produit basculait. La fonction relit le pointeur vivant
# (même doctrine que runs.current()) ; l'override admin `LABUSE_SCORE_RUN` reste prioritaire.
def _score_labuse_run() -> str:
    """Le run du Score LABUSE (bande + Signal), relu À LA REQUÊTE. `LABUSE_SCORE_RUN` (override admin)
    prioritaire, sinon le run servi vivant (`runs.current()`) — jamais une constante figée à l'import."""
    return os.environ.get("LABUSE_SCORE_RUN") or runs.current()
# Le CLASSEMENT LEXICOGRAPHIQUE (décision Vic, V3) : bande de Score d'abord (A>B>C>D), puis « Analyse
# incomplète » (NC) — JAMAIS tout en bas comme si elle était mauvaise —, puis « Sans potentiel
# constructible » (bande 0) en toute fin. Le Signal départage DANS la bande (signal_p décroissant).
_BANDE_RANG_SQL = ("CASE sl.bande WHEN 'A' THEN 0 WHEN 'B' THEN 1 WHEN 'C' THEN 2 "
                   "WHEN 'D' THEN 3 WHEN 'NC' THEN 4 WHEN '0' THEN 5 ELSE 6 END")
_BANDE_RANG_PAGE_SQL = ("CASE pg.bande WHEN 'A' THEN 0 WHEN 'B' THEN 1 WHEN 'C' THEN 2 "
                        "WHEN 'D' THEN 3 WHEN 'NC' THEN 4 WHEN '0' THEN 5 ELSE 6 END")
#: familles de bande pour le filtre serveur de l'Analyse. `qualite` = les 4 bandes de qualité ;
#: A/B/C/D = une bande PRÉCISE (filtre CLASSEMENT, ANALYSE-2) ; nc/zero = les groupes de fin de liste.
_BANDE_GROUPES_SQL = {"qualite": "sl.bande IN ('A','B','C','D')",
                      "A": "sl.bande = 'A'", "B": "sl.bande = 'B'",
                      "C": "sl.bande = 'C'", "D": "sl.bande = 'D'",
                      "nc": "sl.bande = 'NC'", "zero": "sl.bande = '0'"}

# PERIMETRE-1 — distance (m) de la parcelle au point du filtre « Périmètre », sur la géométrie
# projetée locale (geom_2975). MÊME point que le prédicat ST_DWithin (paramètres f_plon/f_plat).
# Sert à la fois à la COLONNE `distance_m` (page) et au TRI `distance` ; référence les paramètres
# f_plon/f_plat, donc n'est employé QUE lorsqu'un périmètre est posé (garde dans _q_v2_list).
_PERIM_DIST_SQL = ("ST_Distance(p.geom_2975, "
                   "ST_Transform(ST_SetSRID(ST_MakePoint(:f_plon, :f_plat), 4326), 2975))")

_Q_V2_ORDERS = {
    "rang": "s2.rang ASC NULLS LAST, s2.mult_base DESC NULLS LAST, "
            "(ev.parcel_id IS NOT NULL) DESC, d.opportunity_score DESC",  # M129-B
    # PERIMETRE-1 — tri « par distance » : les plus proches du point d'abord (page générale, alias p).
    "distance": f"{_PERIM_DIST_SQL} ASC NULLS LAST, p.idu ASC",
    # ANALYSE-1 — le tri du nouveau moteur : bande LEXICOGRAPHIQUE puis Signal de mutation (signal_p
    # décroissant), puis SDP résiduelle, puis IDU (ordre TOTAL, déterministe). `sl` = score_labuse joint.
    "labuse": (f"{_BANDE_RANG_SQL} ASC, sl.signal_p DESC NULLS LAST, "
               "COALESCE(sl.sdp_residuelle_m2,0) DESC, p.idu ASC"),
    # ECRANS-NOV-1 §2 — « Classer par » À L'INTÉRIEUR de la bande (la bande reste le 1er critère, comme
    # `labuse`) : potentiel à bâtir (SDP résiduelle exploitable ↓), chance de vente (proba du Signal ↓),
    # surface (contenance ↓). Seule la clé SECONDAIRE change ; `p.idu` ferme l'ordre (total, déterministe).
    "labuse_potentiel": (f"{_BANDE_RANG_SQL} ASC, COALESCE(sl.sdp_residuelle_m2,0) DESC NULLS LAST, "
                         "sl.signal_p DESC NULLS LAST, p.idu ASC"),
    "labuse_vente": (f"{_BANDE_RANG_SQL} ASC, sl.signal_p DESC NULLS LAST, "
                     "COALESCE(sl.sdp_residuelle_m2,0) DESC NULLS LAST, p.idu ASC"),
    "labuse_surface": (f"{_BANDE_RANG_SQL} ASC, COALESCE(p.contenance_m2, p.surface_m2) DESC NULLS LAST, p.idu ASC"),
    "mult": "s2.mult_base DESC NULLS LAST, s2.rang ASC NULLS LAST",
    # CONTENANCE-1 (Lot B) : tri Surface = surface de TERRAIN (contenance si présente, sinon dessin).
    "surface": "COALESCE(p.contenance_m2, p.surface_m2) DESC NULLS LAST, s2.rang ASC NULLS LAST",
    # M55-H point 4 : le tri Surface gagne son sens INVERSE (re-clic sur la pill) —
    # même clé, ordre ASC (les slivers < 2 m² restent masqués par MIN_DISPLAY_SURFACE_M2).
    "surface_asc": "COALESCE(p.contenance_m2, p.surface_m2) ASC NULLS LAST, s2.rang ASC NULLS LAST",
    "commune": "p.commune ASC, s2.rang ASC NULLS LAST",
    # CLASSEMENT-USAGE-1 — tri « À construire » : on ne GARDE en tête que les parcelles où l'on peut
    # bâtir (filtre `sql_a_construire` injecté dans le WHERE) ; À L'INTÉRIEUR, on les classe par
    # PROBABILITÉ DE VENTE (= le rang servi). Même ordre que « rang » ; seul le périmètre change.
    "a_construire": "s2.rang ASC NULLS LAST, s2.mult_base DESC NULLS LAST, "
                    "(ev.parcel_id IS NOT NULL) DESC, d.opportunity_score DESC",
    # RECETTE-3 (T3, décision Vic) — le tri « Potentiel » du listing FACTUEL : les parcelles
    # ADRESSÉES d'abord (l'ancien « surface » remontait des emprises géantes sans adresse), puis
    # celles où il RESTE le plus à bâtir (SDP résiduelle), puis surface. Mesuré (top 30) : 30/30
    # adressées + 30/30 avec potentiel de construction réel, sur 10 communes — vs surface : 16/30
    # adressées, 4/30 avec potentiel. `rp`/`pa` = résiduel + adresse joints à la page (chemin non-rang).
    "potentiel": "(pa.idu IS NOT NULL) DESC, COALESCE(rp.sdp_residuelle_m2, 0) DESC NULLS LAST, "
                 "p.surface_m2 DESC NULLS LAST",
    # RECETTE-5 (V2, décision Vic) — le tri « Adresse » du listing FACTUEL : ADRESSÉES d'abord, puis
    # SURFACE décroissante. Que du fait cadastral — aucune SDP résiduelle (calcul LABUSE) dans l'ordre.
    "adresse": "(pa.idu IS NOT NULL) DESC, p.surface_m2 DESC NULLS LAST",
    "v": "vs.v_score DESC NULLS LAST, (ev.parcel_id IS NOT NULL) DESC, "
         "d.opportunity_score DESC",  # M129-B
}
_Q_V2_ORDERS_PAGE = {
    "rang": "pg.rang_v2 ASC NULLS LAST, pg.mult_v2 DESC NULLS LAST, "
            "pg.evenement_rouge DESC, pg.opportunity_score DESC",  # M129-B
    # PERIMETRE-1 — tri « par distance » au niveau page : la distance est pré-calculée en colonne
    # `pg.distance_m` (cf. _q_v2_list), donc l'ORDER BY extérieur la lit directement.
    "distance": "pg.distance_m ASC NULLS LAST, pg.idu ASC",
    # ANALYSE-1 — même ordre lexicographique au niveau page (bande via pg.bande, signal via pg.signal_p).
    "labuse": (f"{_BANDE_RANG_PAGE_SQL} ASC, pg.signal_p DESC NULLS LAST, "
               "COALESCE(pg.sdp_residuelle_m2,0) DESC, pg.idu ASC"),
    # ECRANS-NOV-1 §2 — « Classer par » au niveau page (même tête de bande, clé secondaire au choix).
    "labuse_potentiel": (f"{_BANDE_RANG_PAGE_SQL} ASC, COALESCE(pg.sdp_residuelle_m2,0) DESC NULLS LAST, "
                         "pg.signal_p DESC NULLS LAST, pg.idu ASC"),
    "labuse_vente": (f"{_BANDE_RANG_PAGE_SQL} ASC, pg.signal_p DESC NULLS LAST, "
                     "COALESCE(pg.sdp_residuelle_m2,0) DESC NULLS LAST, pg.idu ASC"),
    "labuse_surface": (f"{_BANDE_RANG_PAGE_SQL} ASC, COALESCE(pg.contenance_m2, pg.surface_m2) DESC NULLS LAST, pg.idu ASC"),
    "mult": "pg.mult_v2 DESC NULLS LAST, pg.rang_v2 ASC NULLS LAST",
    "surface": "COALESCE(pg.contenance_m2, pg.surface_m2) DESC NULLS LAST, pg.rang_v2 ASC NULLS LAST",
    "surface_asc": "COALESCE(pg.contenance_m2, pg.surface_m2) ASC NULLS LAST, pg.rang_v2 ASC NULLS LAST",
    "commune": "pg.commune ASC, pg.rang_v2 ASC NULLS LAST",
    # CLASSEMENT-USAGE-1 — « À construire » au niveau page : classé par probabilité de vente (rang).
    "a_construire": "pg.rang_v2 ASC NULLS LAST, pg.mult_v2 DESC NULLS LAST, "
                    "pg.evenement_rouge DESC, pg.opportunity_score DESC",
    # RECETTE-3 (T3) — même ordre au niveau page (adresse via parcel_adresse `pa_o`, résiduel via `rb`).
    "potentiel": "(pa_o.idu IS NOT NULL) DESC, COALESCE(rb.sdp_residuelle_m2, 0) DESC NULLS LAST, "
                 "pg.surface_m2 DESC NULLS LAST",
    # RECETTE-5 (V2) — même ordre « Adresse » au niveau page (adresse via `pa_o`, surface décroissante).
    "adresse": "(pa_o.idu IS NOT NULL) DESC, pg.surface_m2 DESC NULLS LAST",
    "v": "vs.v_score DESC NULLS LAST, pg.evenement_rouge DESC, "
         "pg.opportunity_score DESC",  # M129-B
}

# M55-H point 5 (décision Vic) — GROUPEMENT PAR TIER : la liste d'analyse se groupe
# brûlantes → chaudes → potentiel long terme → à creuser → potentiel épuisé (declasse_*) ;
# le tri choisi s'applique DANS chaque groupe (l'ORDER BY est préfixé par ce CASE).
# PALIERS-1 — les DEUX vocabulaires triés pareil : servi (par rang) + q_v14 (paliers v2).
_TIER_GROUPE_SQL = (
    "CASE WHEN (d.status IN ('exclue', 'faux_positif_probable')) THEN 6 "
    "WHEN s2.tier IN ('brulante', 'priorite') THEN 0 WHEN s2.tier IN ('chaude', 'a_suivre') THEN 1 "
    "WHEN s2.tier = 'reserve_fonciere' THEN 2 WHEN s2.tier IN ('a_creuser', 'sans_signal') THEN 3 "
    "WHEN s2.tier LIKE 'declasse%' THEN 4 ELSE 5 END")
_TIER_GROUPE_PAGE_SQL = (
    "CASE WHEN pg.etage0 THEN 6 "
    "WHEN pg.tier_v2 IN ('brulante', 'priorite') THEN 0 WHEN pg.tier_v2 IN ('chaude', 'a_suivre') THEN 1 "
    "WHEN pg.tier_v2 = 'reserve_fonciere' THEN 2 WHEN pg.tier_v2 IN ('a_creuser', 'sans_signal') THEN 3 "
    "WHEN pg.tier_v2 LIKE 'declasse%' THEN 4 ELSE 5 END")

# M131 P3 — ÉTAT DU BIEN (affichage pur du FAIT M125/M129-D, aucun recalcul) : partition
# EXACTE sur les colonnes existantes de parcel_residuel (1 ligne/parcelle, PK parcel_id).
# nu = emprise bâtie < 5 % (même seuil que etat_sol=nu) ; sinon bâti, deux états par la SDP
# résiduelle (cause NULL) : « encore construire » (>0) / « construite au maximum » (=0).
# Mesuré sur le vivier servi : nu 67 250 · encore 110 053 · maximum 108 478 = 285 781.
_ETAT_BIEN_SQL = (
    # CHASSE-DONNEES-FIX-1 (Lot 4, E-67) — l'ABSENCE de mesure (taux_emprise_pct NULL, jamais
    # calculé quand une cause écarte la parcelle) n'est PLUS confondue avec un vrai 0 : 'non_mesure'
    # au lieu de 'nu' (la fiche de la même parcelle dit « Parcelle déjà bâtie »). Seul un taux
    # RÉELLEMENT mesuré < 5 % fait « nu ».
    "CASE WHEN rb.taux_emprise_pct IS NULL THEN 'non_mesure' "
    "WHEN rb.taux_emprise_pct < 5 THEN 'nu' "
    "WHEN COALESCE(rb.sdp_residuelle_m2, 0) > 0 THEN 'bati_encore' ELSE 'bati_max' END")


def _q_v2_list(db: Session, commune: str | None, limit: int, offset: int, run_label: str | None = None,
               extra_where: str = "", extra_params: dict | None = None,
               sort: str | None = None, groupes: bool = False, segment: str | None = None,
               signal_niveau: str | None = None, bande_groupe: str | None = None) -> list[dict]:
    """Liste pilotée par le scoring v2 (M5.1) : tri par défaut = RANG P (croissant, copros
    en queue), périmètre par défaut = univers v2 HORS étage 0 du run servi — une brûlante
    v2 « écartée matrice » APPARAÎT. Un filtre `tiers` explicite (extra_where) remplace ce
    périmètre (l'opt-in « ecartee » = étage 0 dur uniquement).

    M55-H point 5 : `groupes=True` préfixe l'ORDER BY par l'ordre des tiers (groupement) —
    le tri choisi devient secondaire, DANS chaque groupe."""
    run_label = _cascade_run(db, run_label)   # C1 : résout la cascade (empruntée si étage 0 réutilisé)
    from ..proprietaire_type import PUBLIC_GROUPES_SQL as _PUB_SQL   # C35 — règle unique du badge public
    xp = extra_params or {}
    # PERIMETRE-1 — un filtre « Périmètre » est posé si _q_v2_where a lié son point (f_plon). Le tri
    # « distance » et la colonne `distance_m` référencent f_plon/f_plat : SANS périmètre, le tri
    # retombe sur « rang » (jamais un ORDER BY sur un paramètre non lié) et la colonne reste NULL.
    _has_perim = "f_plon" in xp
    sort_key = sort if (sort or "rang") in _Q_V2_ORDERS else "rang"
    if sort_key == "distance" and not _has_perim:
        sort_key = "rang"
    order = _Q_V2_ORDERS[sort_key or "rang"]
    if groupes:
        order = f"{_TIER_GROUPE_SQL}, {order}"
    # périmètre par défaut : hors étage 0 servi, sauf filtre tier explicite qui scope déjà
    base = "" if ("f_tiers" in xp
                  or "s2.tier" in extra_where or _ETAGE0_SQL in extra_where) \
        else f"AND NOT {_ETAGE0_SQL}"
    # ANALYSE-1 — filtres PROPRES à l'Analyse, lus sur le run SERVI (score_labuse `sl`, SCORE_LABUSE_RUN) : le Signal
    # de mutation (fort/moyen/faible) et le groupe de bande (qualité A-D / incomplète NC / sans potentiel
    # 0). Un groupe de bande demandé pilote SEUL le périmètre (« Sans potentiel » n'est jamais masqué) :
    # il LÈVE l'exclusion étage 0 du run servi, sinon les 145 k écartées disparaîtraient de l'Analyse.
    _sl_ready = _score_labuse_ready(db)
    _zpl_ready = _zone_plu_ready(db)
    # colonnes/jointures CONDITIONNELLES : NULL typé si la table manque (base de test nue) → jamais une 500.
    _sl_cols = ("""sl.bande AS bande, sl.signal_niveau AS signal_niveau, sl.signal_p AS signal_p,
                   sl.contributions AS contributions, sl.cause AS cause,
                   sl.non_calculable AS non_calculable,
                   -- CHASSE-DONNEES-FIX-1 (Lot 4, C-13) — UNE convention partout : une parcelle
                   -- écartée (cause présente) sert « — » (null) + la cause, comme la tuile/le geojson
                   -- (règle M125). Le listing servait 0, la carte « — » : deux conventions. La cause
                   -- (sl.cause) accompagne toujours la valeur.
                   CASE WHEN sl.cause IS NULL THEN sl.sdp_residuelle_m2 END AS sdp_residuelle_m2"""
                if _sl_ready else
                """NULL::text AS bande, NULL::text AS signal_niveau, NULL::double precision AS signal_p,
                   NULL::jsonb AS contributions, NULL::text AS cause,
                   NULL::boolean AS non_calculable, NULL::integer AS sdp_residuelle_m2""")
    _zpl_cols = ("zpl.zone_fam AS zone_fam, zpl.zone_lib AS zone_lib" if _zpl_ready
                 else "NULL::text AS zone_fam, NULL::text AS zone_lib")
    _sl_join = "LEFT JOIN score_labuse sl ON sl.parcel_id = p.id AND sl.run_label = :sl_run" if _sl_ready else ""
    _zpl_join = "LEFT JOIN parcel_zone_plu zpl ON zpl.idu = p.idu" if _zpl_ready else ""
    sl_conds = []
    if _sl_ready and signal_niveau in ("fort", "moyen", "faible"):
        sl_conds.append("sl.signal_niveau = :sig")
    if _sl_ready and bande_groupe in _BANDE_GROUPES_SQL:
        sl_conds.append(_BANDE_GROUPES_SQL[bande_groupe])
        base = ""
    sl_where = ("AND " + " AND ".join(sl_conds)) if sl_conds else ""
    # M31 PC4 (arbitrage M30) : ALIGNER la LISTE sur la CARTE — les slivers cadastraux < 2 m²
    # (MIN_DISPLAY_SURFACE_M2), masqués de la carte/geojson depuis toujours, l'étaient PAS de la
    # liste (asymétrie relevée à l'inventaire M30). Même plancher d'AFFICHAGE ici : les slivers
    # restent en base et dans les compteurs de volumétrie (comme la carte), simplement pas listés.
    _sliver = "AND " + _surface.SLIVER_MASK_SQL("p")
    # Adresse BAN (M6 2a) : jointure APRÈS pagination (page de :lim lignes seulement) —
    # 1 lookup indexé par ligne servie, mesuré +0,03 s sur la liste île (contrainte 1,5 s OK).
    ban_ok = _ban_ready(db)
    ban_cols = (", ban.ban_voie, ban.ban_cp, ban.ban_commune" if ban_ok
                else ", NULL AS ban_voie, NULL AS ban_cp, NULL AS ban_commune")
    ban_join = _ban_lateral("pg.idu") if ban_ok else ""
    # RECETTE-3 (T4) — signal « un pro a déposé un permis » (q_v14) : injecté seulement si les tables
    # Sitadel existent (sinon permis_pro=False partout, jamais une 500 sur base de test nue).
    _permits = _permits_ready(db)
    # RECETTE-12 B2 — pro_pc placé EN TÊTE du WITH (matérialisé une fois) : réutilisé par la page
    # (filtre segment) ET par le SELECT extérieur (colonne permis_pro). Avant, il était en queue et
    # la page ne pouvait pas le voir → sous-requête inline non matérialisée, lente à froid.
    _pro_cte_prefix = f"{_PRO_PC_CTE},\n        " if _permits else ""
    _pro_join = "LEFT JOIN pro_pc prpc ON prpc.idu = pg.idu" if _permits else ""
    _pro_col = "(prpc.idu IS NOT NULL AND coalesce(vs.owner_type,'pp') = 'pp')" if _permits else "false"
    # RECETTE-12 B2 — filtrage PAR SEGMENT côté serveur : chaque segment (permis pro / terrain nu /
    # bâti à densifier / reste) est paginé à 200 SUR SES PROPRES lignes, dès le 1er appel (avant, le
    # front tranchait la fenêtre globale de 200 triée par rang → un petit segment tombait à « 9 sur 72 »).
    # Le prédicat reprend EXACTEMENT la définition des compteurs (_q_v2_stats) : jamais deux règles.
    # Le chemin GÉNÉRAL (ci-dessous) joint déjà `vs` (owner_type) et `rp` (résiduel) ; il ne manque que
    # pro_pc — injecté ici en sous-requête (pas en CTE, pour ne pas dupliquer le nom pro_pc du WITH).
    seg_join = seg_where = ""
    if segment in ("permis_pro", "terrain_nu", "bati_densifier", "reste"):
        # pro_pc est MATÉRIALISÉ en tête du WITH (voir _pro_cte_prefix) → on le RÉUTILISE ici plutôt
        # qu'une sous-requête inline (qui, non matérialisée, faisait 4,5 s à froid sur l'île entière).
        _pro = "(prpc2.idu IS NOT NULL AND coalesce(vs.owner_type,'pp') = 'pp')" if _permits else "false"
        _nu = "(rp.taux_emprise_pct IS NOT NULL AND rp.taux_emprise_pct < 5)"  # etat='nu' RÉEL (FIX-1 Lot 4 E-68)
        _sdp = "COALESCE(rp.sdp_residuelle_m2, 0) > 0"               # etat = 'bati_encore'
        if segment == "permis_pro":
            # permis_pro est RARE (~518/430 000) : un ORDER BY rang qui scanne l'index profondément
            # coûtait 5 s à froid. On PART de pro_pc (INNER JOIN, ~518 lignes) → le tri porte sur un
            # tout petit ensemble. Sans tables Sitadel : aucun permis_pro (prédicat impossible).
            seg_join = "JOIN pro_pc prpc2 ON prpc2.idu = p.idu" if _permits else ""
            seg_where = "AND (coalesce(vs.owner_type,'pp') = 'pp')" if _permits else "AND (false)"
        else:
            seg_join = "LEFT JOIN pro_pc prpc2 ON prpc2.idu = p.idu" if _permits else ""
            seg_where = {
                "terrain_nu":     f"AND NOT ({_pro}) AND ({_nu})",
                "bati_densifier": f"AND NOT ({_pro}) AND NOT ({_nu}) AND ({_sdp})",
                "reste":          f"AND NOT ({_pro}) AND NOT ({_nu}) AND NOT ({_sdp})",
            }[segment]
    # perf (M5.1) : tri + filtres d'abord (page de :lim lignes), PUIS les jointures
    # d'affichage (propriétaire, cluster, veille, signaux) sur cette page seulement —
    # 3,6 s → <1 s sur l'île entière (baseline legacy : 4,1 s).
    #
    # perf (BLOC B · B1.2) : pour le TRI PAR DÉFAUT (rang), la page se construit en
    # PARCOURANT L'INDEX `ix_p_v2_run_rang` (top-N sans scan ni tri : ~2 ms au lieu de
    # ~1 s sur l'île). Préconditions VÉRIFIÉES en base : s2 couvre 100 % des parcelles du
    # run (le LEFT JOIN historique ≡ INNER) et `rang` est UNIQUE quand non nul (les
    # tiebreakers historiques n'ordonnaient réellement que la queue rang IS NULL = les
    # copros). La queue est petite et se lit par le même index (rang IS NULL) ; l'union
    # rejoue l'ordre historique + un tiebreaker p.idu explicite qui rend TOTAL un ordre
    # que l'ancien plan laissait flotter sur les égalités de queue (constaté au garde-fou
    # avant/après). Les autres tris (mult/surface/commune/v) gardent la requête historique.
    _page_cols = f"""p.id, p.idu, p.commune, p.surface_m2, p.contenance_m2, p.section,
                   d.status AS status, d.opportunity_score,  -- M129-B : matrice morte → statut cascade
                   d.completeness_score,
                   s2.tier AS tier_v2, s2.rang AS rang_v2, s2.mult_base AS mult_v2, s2.p_raw AS p_raw,
                   s2.top5_contributions AS top5,   -- M135 P3 : la raison dominante (affichage)
                   s2.copro AS copro_v2, s2.event_date,
                   (d.status IN ('exclue', 'faux_positif_probable')) AS etage0,
                   (ev.parcel_id IS NOT NULL) AS evenement_rouge,
                   -- ANALYSE-1 : le NOUVEAU moteur (run candidat) — bande, Signal, contributions FR, cause NC.
                   -- Colonnes conditionnelles : NULL typé quand la table `score_labuse`/`parcel_zone_plu`
                   -- manque (base de test), pour ne jamais casser la liste servie sur une base nue.
                   {_sl_cols},
                   {_zpl_cols},
                   {(_PERIM_DIST_SQL + ' AS distance_m') if _has_perim else 'NULL::double precision AS distance_m'}"""
    v2run = _score_v2_run_id(db)
    # chemin rapide seulement si un run v2 existe : sans lui, le LEFT JOIN historique
    # sert le repli legacy (colonnes v2 NULL) — le chemin s2-driven renverrait vide.
    # (groupes : le chemin rapide « index rang » ne sait pas préfixer par tier → requête générale)
    if sort_key == "rang" and v2run is not None and not groupes and not seg_where:
        _fast_from = f"""
            FROM parcel_p_score_v2 s2
            JOIN parcels p ON p.idu = s2.parcelle_id
            JOIN dryrun_parcel_evaluations d ON d.parcel_id = p.id AND d.run_label = :run
            LEFT JOIN (SELECT DISTINCT parcel_id FROM dryrun_cascade_results
                       WHERE run_label = :run AND evenement = 'rouge') ev ON ev.parcel_id = p.id
            {_sl_join}   -- ANALYSE-1 (run candidat, conditionnel)
            {_zpl_join}  -- ANALYSE-1 (zone ligne, conditionnel)
            WHERE s2.run_id = :v2run
              AND (CAST(:c AS text) IS NULL OR p.commune = :c)
              {_sliver}
              {base}
              {extra_where}
              {sl_where}"""
        page_sql = f"""
        page AS (
            SELECT * FROM (
                (SELECT {_page_cols} {_fast_from} AND s2.rang IS NOT NULL
                 ORDER BY s2.rang ASC LIMIT :need)
                UNION ALL
                (SELECT {_page_cols} {_fast_from} AND s2.rang IS NULL
                 ORDER BY s2.mult_base DESC NULLS LAST, (ev.parcel_id IS NOT NULL) DESC,
                          d.opportunity_score DESC, p.idu ASC LIMIT :need)  -- M129-B
            ) page_u
            ORDER BY rang_v2 ASC NULLS LAST, mult_v2 DESC NULLS LAST,
                     evenement_rouge DESC, opportunity_score DESC, idu ASC  -- M129-B
            LIMIT :lim OFFSET :off
        )"""
    else:
        # RECETTE-3 (T3) — `rp` (résiduel) + `pa` (adresse) joints ici pour le tri « potentiel » du
        # listing factuel (1 ligne/parcelle, jointures indexées ; sans effet sur les autres tris).
        page_sql = f"""
        page AS (
            SELECT {_page_cols}
            FROM parcels p
            JOIN dryrun_parcel_evaluations d ON d.parcel_id = p.id AND d.run_label = :run
            LEFT JOIN parcel_p_score_v2 s2 ON s2.parcelle_id = p.idu AND s2.run_id = :v2run
            LEFT JOIN parcel_v_score vs ON vs.parcelle_id = p.idu
            LEFT JOIN parcel_residuel rp ON rp.parcel_id = p.id
            LEFT JOIN parcel_adresse pa ON pa.idu = p.idu
            {_sl_join}   -- ANALYSE-1 (run candidat, conditionnel)
            {_zpl_join}  -- ANALYSE-1 (zone ligne, conditionnel)
            {seg_join}
            LEFT JOIN (SELECT DISTINCT parcel_id FROM dryrun_cascade_results
                       WHERE run_label = :run AND evenement = 'rouge') ev ON ev.parcel_id = p.id
            WHERE (CAST(:c AS text) IS NULL OR p.commune = :c)
              {_sliver}
              {base}
              {extra_where}
              {seg_where}
              {sl_where}
            ORDER BY {order}
            LIMIT :lim OFFSET :off
        )"""
    rows = db.execute(text(
        f"""
        WITH {_pro_cte_prefix}{page_sql},
        /* B1.2 : le cluster même-proprio est MATÉRIALISÉ (une exécution, ~11 ms) — en
           sous-requête jointe, le planner le ré-exécutait PAR LIGNE dès que la page
           devenait bon marché (4,8 ms × lignes servies, constaté au plan). */
        cl AS MATERIALIZED (
            SELECT pm2.siren, count(*) AS n, max(pm2.denomination) AS denom
            FROM dryrun_parcel_evaluations d2
            JOIN parcels p2 ON p2.id = d2.parcel_id
            JOIN parcel_p_score_v2 s22 ON s22.parcelle_id = p2.idu AND s22.run_id = :v2run
            JOIN parcelle_personne_morale pm2 ON pm2.idu = p2.idu AND {_sql_pmp(db, 'pm2')}
            WHERE d2.run_label = :run AND s22.tier IN ('brulante', 'chaude', 'priorite', 'a_suivre')
              AND NOT (d2.status IN ('exclue', 'faux_positif_probable'))
              AND pm2.siren IS NOT NULL
            GROUP BY pm2.siren HAVING count(*) > 1
        )
        SELECT pg.*, (vw.parcelle_id IS NOT NULL) AS veille,
               cl.n AS cluster, COALESCE(cl.denom, own.denomination) AS proprio,
               vs.v_score, vs.v_band, vs.owner_type,
               -- CHASSE-FIX-2 (C35) — propriétaire PUBLIC (badge ligne), MÊME règle DGFiP que le
               -- filtre d'exclusion (groupes 1-4/9), lue EN DIRECT (jamais le owner_type matérialisé
               -- qui peut dater d'un ancien run) : badge et filtre ne divergent plus.
               COALESCE(own.groupe IN {_PUB_SQL}, false) AS proprio_public,
               {_ETAT_BIEN_SQL} AS etat_bien,   -- M131 P3 : état du bien (affichage pur)
               {_pro_col} AS permis_pro,        -- RECETTE-3 (T4) : segment « un pro a déposé un permis »
               -- CRED-4 : fraîcheur du signal V daté le plus récent (BODACC/cessation/DPE)
               (SELECT max(s1->>'date_evenement') FROM jsonb_array_elements(vs.signals) s1
                 WHERE s1->>'date_evenement' IS NOT NULL)    AS v_dernier_signal
               {ban_cols}
        FROM page pg
        {ban_join}
        LEFT JOIN parcel_veille_succession vw ON vw.parcelle_id = pg.idu
        LEFT JOIN parcelle_personne_morale own ON own.idu = pg.idu AND {_sql_pmp(db, 'own')}
        LEFT JOIN parcel_v_score vs ON vs.parcelle_id = pg.idu
        LEFT JOIN parcel_residuel rb ON rb.parcel_id = pg.id   -- M131 P3 : 1 ligne/parcelle
        LEFT JOIN parcel_adresse pa_o ON pa_o.idu = pg.idu     -- RECETTE-3 (T3) : tri « potentiel »
        {_pro_join}
        LEFT JOIN cl ON cl.siren = own.siren
        ORDER BY {(_TIER_GROUPE_PAGE_SQL + ', ') if groupes else ''}{_Q_V2_ORDERS_PAGE[sort_key or "rang"]}
        """), {"c": commune, "run": run_label, "lim": limit, "off": offset,
               "need": limit + offset, "minsurf": MIN_DISPLAY_SURFACE_M2,
               "v2run": v2run, "sl_run": _score_labuse_run(), "sig": signal_niveau, **xp}
    ).mappings().all()
    from ..faisabilite.engine import cause_libelle as _cause_libelle   # D04 — badge de cause de liste
    return [{
        "idu": r["idu"], "commune": r["commune"], "surface_m2": round(r["surface_m2"]) if r["surface_m2"] else None,
        **_surface.champs_terrain(r["surface_m2"], r["contenance_m2"]),  # CONTENANCE-1 (B)
        "adresse": _fmt_ban(r["ban_voie"], r["ban_cp"], r["ban_commune"]),
        "lieu_dit": r["commune"], "status": r["status"],  # M129-B : q/a (matrice morte) retirés
        "completeness_score": r["completeness_score"],
        "evenement": "rouge" if r["evenement_rouge"] else None,
        "evenement_date": str(r["event_date"]) if r["event_date"] else None,
        "cluster": int(r["cluster"]) if r["cluster"] else None,
        "proprio": r["proprio"],
        "v_score": r["v_score"], "v_band": r["v_band"], "owner_type": r["owner_type"],
        # CHASSE-FIX-2 (C35) — propriétaire public (État/collectivité/commune/EPCI/établissement
        # public) : reste au classement, badge « Propriétaire public » sur la ligne. Même règle que
        # le filtre (groupes DGFiP 1-4/9), lue en direct.
        "proprietaire_public": bool(r["proprio_public"]),
        "v_dernier_signal": r["v_dernier_signal"],
        "tier_v2": r["tier_v2"], "rang_v2": r["rang_v2"],
        "mult_v2": float(r["mult_v2"]) if r["mult_v2"] is not None else None,
        # M135 P2 — la fraction humaine (« 1/5 sous 1 an ») de la proba calibrée servie ; None = « — »
        "fraction": (_fh(r["p_raw"]) or {}).get("texte"),
        # M135 P3 — la raison dominante (chip court, reason code n°1 positif) ; None = pas de badge
        "raison": _raison_dom(r["top5"]),
        "copro_v2": bool(r["copro_v2"]), "veille": bool(r["veille"]),
        "etage0": bool(r["etage0"]),
        "etat_bien": r["etat_bien"],   # M131 P3 : nu | bati_encore | bati_max (affichage)
        "permis_pro": bool(r["permis_pro"]),   # RECETTE-3 (T4) : segment « un pro a déposé un permis »
        # ANALYSE-1 — le NOUVEAU moteur (run candidat) : bande, Signal de mutation, contributions FR,
        # cause d'incomplétude. Servis TELS QUELS (le moteur produit déjà le vocabulaire ; l'écran ne
        # recalcule ni ne re-classe rien). zone_fam/zone_lib = la zone PLU dominante pour la ligne.
        "bande": r["bande"], "signal_niveau": r["signal_niveau"],
        "contributions": r["contributions"], "cause": r["cause"],
        # CHASSE-FIX-2 (D04) — la cause de non-retenue est NOMMÉE sur la ligne de liste (badge), plus
        # jamais une bande 0 muette. Libellé coarse (la raison fine du terrain exigu reste un détail
        # de fiche — pas de recalcul live par ligne). MÊME helper que la fiche/PDF/Copilote.
        "cause_libelle": _cause_libelle(r["cause"]),
        "non_calculable": bool(r["non_calculable"]) if r["non_calculable"] is not None else None,
        "sdp_residuelle_m2": int(r["sdp_residuelle_m2"]) if r["sdp_residuelle_m2"] is not None else None,
        "zone_fam": r["zone_fam"], "zone_lib": r["zone_lib"],
        # PERIMETRE-1 — distance (m) au point du filtre « Périmètre » (arrondie à l'entier) ; None hors périmètre.
        "distance_m": round(r["distance_m"]) if r["distance_m"] is not None else None,
    } for r in rows]


# ───────── CONNEXIONS-2 Lot 5 (KO-7) — parité filtre carte ↔ veille de recherche ─────────
# POINT UNIQUE : un hash de filtres (filtersToHash, 35 dimensions) → un FiltreCriteres → la MÊME
# requête que la carte (_q_v2_list). La veille de recherche évalue donc TOUTES les dimensions
# filtrables, plus les 5 dimensions hard-codées d'avant (fini la sur-alerte silencieuse).

#: hash → champ FiltreCriteres. MÊMES clés que filtersToHash (frontend/src/lib/filters.ts).
_HASH_NUM = {"smin": "surface_min", "smax": "surface_max", "sdp": "sdp_min", "sdpx": "sdp_max",
             "cap": "capacite_min", "rm": "rang_max", "bud": "budget_max", "chmin": "charge_min",
             "chmax": "charge_max", "pmin": "prix_marche_min", "pmax": "prix_marche_max",
             "ca": "ca_min", "pdmin": "pm_dirig_min", "pdmax": "pm_dirig_max",
             "emin": "emprise_min", "emax": "emprise_max",   # KELFONCIER-FIX-1 Lot D — emprise bâtie (% entier)
             "pray": "perimetre_rayon"}   # PERIMETRE-1 — rayon (m entier) du filtre « Périmètre »
# KELFONCIER-FIX-1 Lot D — hauteur LiDAR (mètres, décimale) : évaluée comme `mm` (float, hors _HASH_NUM int).
# PERIMETRE-1 — lon/lat du point (décimales WGS84), évalués comme flottants.
_HASH_FLOAT = {"hmin": "hauteur_min", "hmax": "hauteur_max",
               "plon": "perimetre_lon", "plat": "perimetre_lat"}
_HASH_BOOL = {"ev": "evenement", "vs2": "veille", "hc": "hors_copro", "pm": "personne_morale",
              "sd": "sous_densite", "rnv": "renouvellement", "np": "npnru", "aa": "adresse_absente",
              "mf": "marche_fiable", "mb": "mode_b_rentable",
              "esa": "emprise_sature"}   # CHASSE-INVARIANTS-FIX-1 (Lot 1, E-01) — « Saturé » (emprise > 100 %)
_HASH_STR = {"fx": "flags_exclus", "cs": "communes", "zf": "zonage", "sv": "signaux",
             "cst": "constructibilite", "es": "etat_sol", "zpx": "zone_plu",
             "pt": "proprietaire_type", "soc": "etat_societe", "cp": "copro",
             "drr": "droits_residuels", "pmf": "pm_forme", "pma": "pm_ape",
             "pmd": "pm_denom", "pms": "pm_siren", "pag": "pm_age",   # KELFONCIER-FIX-1 (Lot B) — tranche d'âge dirigeant
             "zfa": "zfang", "frr": "frr",   # FILTRES-FIX-1 (lot 1) — ZFANG/FRR évalués par la veille (même moteur que la carte)
             "epf": "epf"}   # EPF-1 — « Terrains EPF » (seulement|exclure), propriété actuelle
#: dimensions du hash RÉELLEMENT évaluables (les seules connues du mappage) — pour l'annonce
#: « cette veille surveille : … » et le signalement de ce qui n'est PAS retenu (KO-7 point 2).
#: FILTRES-FIX-1 (lot 3) — `mm` (multiplicateur min) EST appliqué par filtre_from_hash (branche
#: dédiée `mult_min`) : il est donc évaluable, plus jamais étiqueté « non évaluable » alors qu'il
#: filtre. Il figure déjà dans _DIM_LABELS → annoncé dans « cette veille surveille : … ».
DIMENSIONS_VEILLE_EVALUABLES = frozenset({"tv", "mm", *_HASH_NUM, *_HASH_FLOAT, *_HASH_BOOL, *_HASH_STR})


def filtre_from_hash(hash_str: str) -> "FiltreCriteres":
    """Lit un hash de filtres en un FiltreCriteres complet — le MÊME objet que la carte (`/filtre`)."""
    from urllib.parse import parse_qs
    q = parse_qs((hash_str or "").lstrip("#"))
    g = lambda k: q.get(k, [None])[0]  # noqa: E731
    c = FiltreCriteres()
    if g("tv"):
        c.tiers = g("tv")
    for k, field in _HASH_NUM.items():
        v = g(k)
        if v not in (None, ""):
            setattr(c, field, int(v))
    if g("mm") not in (None, ""):
        c.mult_min = float(g("mm"))
    for k, field in _HASH_FLOAT.items():   # KELFONCIER-FIX-1 Lot D — hauteur LiDAR (m, décimale)
        v = g(k)
        if v not in (None, ""):
            setattr(c, field, float(v))
    for k, field in _HASH_BOOL.items():
        if g(k) == "1":
            setattr(c, field, True)
    for k, field in _HASH_STR.items():
        v = g(k)
        if v:
            setattr(c, field, v)
    return c


def dimensions_hash_non_evaluees(hash_str: str) -> list[str]:
    """Clés présentes dans le hash mais NON reconnues par le mappage (rien de surveillé en silence)."""
    from urllib.parse import parse_qs
    q = parse_qs((hash_str or "").lstrip("#"))
    # `f`/`al`/`z` (marqueur, toggle scoring, zone géo) ne sont pas des dimensions de matching.
    # PERIMETRE-1 — `padr` (libellé d'adresse) est de l'AFFICHAGE : le matching du périmètre se fait
    # sur plon/plat/pray (évalués). On l'ignore ici pour ne pas le signaler « non surveillé » à tort.
    ignore = {"f", "al", "z", "padr"}
    return [k for k in q if k not in DIMENSIONS_VEILLE_EVALUABLES and k not in ignore]


def parcelles_matchant_hash(db: Session, hash_str: str, run_label: str,
                            idus: list[str], *, sans_tiers: bool = False) -> set[str]:
    """CONNEXIONS-2 Lot 5 (KO-7) — parmi `idus`, celles qui vérifient le filtre `hash_str`, évaluées
    par le MÊME moteur que la carte (`_q_v2_list` + `FiltreCriteres.where()`). `sans_tiers` retire la
    dimension tier de la requête (l'appelant l'évalue au run_to — le tier est run-sensible, le reste non).
    Retourne l'ensemble des IDU correspondants."""
    if not idus:
        return set()
    c = filtre_from_hash(hash_str)
    if sans_tiers:
        c.tiers = None
    where, params = c.where()
    extra = where + " AND p.idu = ANY(:_veille_cand)"
    params = {**params, "_veille_cand": list(idus)}
    rows = _q_v2_list(db, c.commune, len(idus), 0, run_label=run_label,
                      extra_where=extra, extra_params=params)
    return {r["idu"] for r in rows}


def _q_v2_stats(db: Session, commune: str | None, run_label: str | None = None,
                extra_where: str = "", extra_params: dict | None = None,
                legacy: bool = False, exclure_slivers: bool = True) -> dict:
    """Comptes par TIER v2 EFFECTIF (M5.1) — l'étage 0 du run servi prime : une parcelle
    en étage 0 compte « écartée » quel que soit son tier. « Opportunités » = brûlantes v2
    + chaudes v2 (définition produit, tooltip « pourquoi ? »). `legacy=True` (deprecated)
    ajoute la ventilation matrice historique.

    DOSSIERS (unité de prospection) : parmi les OPPORTUNITÉS v2, propriétaires uniques
    identifiés — clé = SIREN (personnes morales, DGFiP). Limite consignée : les personnes
    physiques n'ont pas d'identité en base (doctrine) → « sans identité »."""
    run_label = _cascade_run(db, run_label)   # C1 : résout la cascade (empruntée si étage 0 réutilisé)
    params = {"c": commune, "run": run_label, "v2run": _score_v2_run_id(db),
              **(extra_params or {})}
    # FIX-FILTRES F2 + COHERENCE-FIX-1 (lot C) — UNE SEULE définition du « nombre de parcelles »
    # partout : les slivers cadastraux < 2 m² (masqués de la liste, de la carte et du compteur du
    # panneau depuis F2) sont exclus PAR DÉFAUT, /stats et l'entonnoir compris. L'audit COHERENCE-1
    # (FAUX-CLIENT n° 4) mesurait Saint-Paul 51 005 au panneau contre 51 129 à la page Stats — deux
    # périmètres pour le même mot. La définition servie est « parcelles filtrables » (RETOURS-14 P6,
    # note Sources) ; `exclure_slivers=False` reste possible pour un usage interne explicite.
    sliver = ""
    if exclure_slivers:
        sliver = "AND " + _surface.SLIVER_MASK_SQL("p")
        params["minsurf"] = MIN_DISPLAY_SURFACE_M2
    join_v2 = ("LEFT JOIN parcel_p_score_v2 s2 ON s2.parcelle_id = p.idu"
               " AND s2.run_id = :v2run")
    # COHERENCE-FIX-1 (lot C) — les tiers `declasse_*` se replient dans « écartée » (c'est leur
    # sens produit) : la ventilation par tiers SOMME au total (l'audit mesurait 40 405 ≠ total,
    # les déclassées ne tombant dans aucun compteur).
    eff = (f"(CASE WHEN {_ETAGE0_SQL} THEN 'ecartee' "
           f"WHEN COALESCE(s2.tier, 'ecartee') LIKE 'declasse_%' THEN 'ecartee' "
           f"ELSE COALESCE(s2.tier, 'ecartee') END)")
    row = db.execute(text(
        f"""
        SELECT count(*) AS total,
               count(*) FILTER (WHERE NOT ({_ETAGE0_SQL})) AS instruire,
               count(*) FILTER (WHERE {eff} IN ('brulante', 'priorite')) AS t_brulante,
               count(*) FILTER (WHERE {eff} IN ('chaude', 'a_suivre'))   AS t_chaude,
               count(*) FILTER (WHERE {eff} = 'reserve_fonciere')  AS t_reserve,
               count(*) FILTER (WHERE {eff} = 'a_creuser')         AS t_a_creuser,
               count(*) FILTER (WHERE {eff} = 'sans_signal')       AS t_sans_signal,
               count(*) FILTER (WHERE {eff} = 'ecartee')           AS t_ecartee,
               count(*) FILTER (WHERE {eff} IN ('brulante', 'chaude', 'priorite', 'a_suivre') AND EXISTS (
                   SELECT 1 FROM dryrun_cascade_results ev WHERE ev.parcel_id = d.parcel_id
                     AND ev.run_label = :run AND ev.evenement = 'rouge')) AS opportunites_evenement
        FROM dryrun_parcel_evaluations d JOIN parcels p ON p.id = d.parcel_id
        {join_v2}
        WHERE d.run_label = :run AND (CAST(:c AS text) IS NULL OR p.commune = :c)
          {extra_where} {sliver}
        """), params).mappings().one()
    dossiers = db.execute(text(
        f"""
        SELECT count(DISTINCT pm.siren) FILTER (WHERE pm.siren IS NOT NULL) AS dossiers,
               -- CRED-3 : le compteur MANQUANT qui rend la somme lisible — les PARCELLES
               -- couvertes par un dossier, au lieu d'un « 80 (+36) » illisible
               count(*) FILTER (WHERE pm.siren IS NOT NULL)                 AS avec_dossier,
               count(*) FILTER (WHERE pm.siren IS NULL)                     AS sans_identite
        FROM dryrun_parcel_evaluations d
        JOIN parcels p ON p.id = d.parcel_id
        {join_v2}
        LEFT JOIN parcelle_personne_morale pm ON pm.idu = p.idu
        WHERE d.run_label = :run AND {eff} IN ('brulante', 'chaude', 'priorite', 'a_suivre')
          AND (CAST(:c AS text) IS NULL OR p.commune = :c)
          {extra_where} {sliver}
        """), params).mappings().one()
    # NU-B-001 — « à instruire » = ce que la CARTE peint réellement (hors étage 0, même gate
    # `NOT _ETAGE0_SQL` que la liste d'IDU). Le bouton « Voir les N parcelles » garde le TOTAL mais
    # affiche le split « N à instruire · M écartées » (décision Vic « total partout, split visible ») :
    # l'écartée n'est plus cachée sans perdre le total que Projets reproduit. `ecartees = total − instruire`
    # (somme garantie, jamais deux périmètres).
    _total = int(row["total"] or 0)
    _instruire = int(row["instruire"] or 0)
    out = {
        "total": _total,
        "instruire": _instruire,
        "ecartees": max(0, _total - _instruire),
        "tiers": {"brulante": int(row["t_brulante"] or 0), "chaude": int(row["t_chaude"] or 0),
                  "reserve_fonciere": int(row["t_reserve"] or 0),
                  "a_creuser": int(row["t_a_creuser"] or 0),
                  # PALIERS-1 — comptes canoniques : brulante/chaude AGRÈGENT déjà priorite/a_suivre
                  # (deux vocabulaires) ; sans_signal (runs v2) fondu avec réserve+à creuser à l'affichage.
                  "sans_signal": int(row["t_sans_signal"] or 0),
                  "ecartee": int(row["t_ecartee"] or 0)},
        "opportunites": int(row["t_brulante"] or 0) + int(row["t_chaude"] or 0),
        "opportunites_evenement": int(row["opportunites_evenement"] or 0),
        "dossiers_opportunites": int(dossiers["dossiers"] or 0),
        "opportunites_avec_dossier": int(dossiers["avec_dossier"] or 0),
        "opportunites_sans_identite": int(dossiers["sans_identite"] or 0),
    }
    # RECETTE-3 (T4, décision Vic) — les compteurs des 4 SEGMENTS du listing d'analyse (hors étage 0,
    # ordre fixe) : (1) un pro a déposé un permis [q_v14], (2) terrain nu constructible, (3) bâti à
    # densifier, (4) le reste. Un pro déposant un permis prime sur l'état du bien.
    _permits = _permits_ready(db)
    _seg_pro = "(prpc.idu IS NOT NULL AND coalesce(vs.owner_type,'pp') = 'pp')" if _permits else "false"
    _seg_cte = f"WITH {_PRO_PC_CTE}" if _permits else ""
    _seg_join = "LEFT JOIN pro_pc prpc ON prpc.idu = p.idu" if _permits else ""
    seg = db.execute(text(
        f"""
        {_seg_cte}
        SELECT
          count(*) FILTER (WHERE permis_pro)                                          AS s_permis_pro,
          count(*) FILTER (WHERE NOT permis_pro AND etat = 'nu')                       AS s_nu,
          count(*) FILTER (WHERE NOT permis_pro AND etat = 'bati_encore')              AS s_densif,
          count(*) FILTER (WHERE NOT permis_pro AND etat NOT IN ('nu', 'bati_encore')) AS s_reste
        FROM (
          SELECT {_seg_pro} AS permis_pro,
                 CASE WHEN rb.taux_emprise_pct IS NULL THEN 'non_mesure'  -- FIX-1 Lot 4 (E-67)
                      WHEN rb.taux_emprise_pct < 5 THEN 'nu'
                      WHEN COALESCE(rb.sdp_residuelle_m2, 0) > 0 THEN 'bati_encore'
                      ELSE 'bati_max' END AS etat
          FROM dryrun_parcel_evaluations d JOIN parcels p ON p.id = d.parcel_id
          {join_v2}
          LEFT JOIN parcel_residuel rb ON rb.parcel_id = p.id
          LEFT JOIN parcel_v_score vs ON vs.parcelle_id = p.idu
          {_seg_join}
          WHERE d.run_label = :run AND NOT ({_ETAGE0_SQL})
            AND (CAST(:c AS text) IS NULL OR p.commune = :c)
            {extra_where} {sliver}
        ) q
        """), params).mappings().one()
    out["segments"] = {"permis_pro": int(seg["s_permis_pro"] or 0), "terrain_nu": int(seg["s_nu"] or 0),
                       "bati_densifier": int(seg["s_densif"] or 0), "reste": int(seg["s_reste"] or 0)}
    # ANALYSE-1 — la ventilation par BANDE du run SERVI (score_labuse, SCORE_LABUSE_RUN) : Excellente (A) / Bonne (B) /
    # À étudier (C) / Faible (D) / Sans potentiel constructible (0) / Analyse incomplète (NC). Sur MÊME
    # périmètre (mêmes filtres globaux) mais SANS l'exclusion étage 0 du run servi — le récapitulatif
    # « LABUSE a analysé les N parcelles » compte TOUTE la trame du candidat (rien n'est masqué). Comptes
    # bruts du moteur, aucun quota/rang/percentile ; recouvrement 1:1 vérifié (431 663 parcelles).
    vb: dict = {}
    if _score_labuse_ready(db):   # base de test nue (sans run candidat) → ventilation à zéro, jamais une 500
        bandes = db.execute(text(
            f"""
            SELECT sl.bande AS bande, count(*) AS n
            FROM dryrun_parcel_evaluations d JOIN parcels p ON p.id = d.parcel_id
            {join_v2}
            JOIN score_labuse sl ON sl.parcel_id = p.id AND sl.run_label = :sl_run
            WHERE d.run_label = :run AND (CAST(:c AS text) IS NULL OR p.commune = :c)
              {extra_where} {sliver}
            GROUP BY sl.bande
            """), {**params, "sl_run": _score_labuse_run()}).mappings().all()
        vb = {r["bande"]: int(r["n"]) for r in bandes}
    # CF-013 — « Hors classement » (HC : forêt publique, voirie, domaine public écartés en dur par la
    # cascade) est une catégorie À PART mais DOIT figurer dans la ventilation et le total, sinon
    # `bande_total` sous-compte (425 691 au lieu du vrai 432 350) et contredit « rien n'est masqué ».
    out["bandes"] = {k: vb.get(k, 0) for k in ("A", "B", "C", "D", "0", "NC", "HC")}
    out["bande_total"] = sum(out["bandes"].values())
    # ANALYSE-2/3 — le CROISEMENT bande × Signal de mutation sur TOUTES les bandes (A-D + Non retenue 0
    # + NC), pour un compteur filtré COHÉRENT (« X / Y » = le vrai total du couple Classement+Signal) ET
    # le cross-filtrage des 5 pastilles de l'encart par le Signal (ANALYSE-3 : les compteurs sont revenus
    # dans l'encart). Somme des bandes = total ; Fort+Moyen+Faible = Tous, par construction (un seul
    # GROUP BY). Comptes bruts, mêmes filtres globaux.
    xtab: dict = {}
    if _score_labuse_ready(db):
        cr = db.execute(text(
            f"""
            SELECT sl.bande AS bande, sl.signal_niveau AS signal, count(*) AS n
            FROM dryrun_parcel_evaluations d JOIN parcels p ON p.id = d.parcel_id
            {join_v2}
            JOIN score_labuse sl ON sl.parcel_id = p.id AND sl.run_label = :sl_run
            WHERE d.run_label = :run AND (CAST(:c AS text) IS NULL OR p.commune = :c)
              {extra_where} {sliver}
            GROUP BY sl.bande, sl.signal_niveau
            """), {**params, "sl_run": _score_labuse_run()}).mappings().all()
        for r in cr:
            xtab.setdefault(r["bande"], {})[r["signal"] or "faible"] = int(r["n"])
    out["bandes_signal"] = {b: {s: xtab.get(b, {}).get(s, 0) for s in ("fort", "moyen", "faible")}
                            for b in ("A", "B", "C", "D", "0", "NC", "HC")}
    if legacy:  # M129-B : la matrice est MORTE — la ventilation legacy est retirée, DIT.
        out["legacy"] = {"mort": "matrice retirée (M129) — statut cascade + tier v2 la remplacent"}
    return out


#: axe A (pur vendeur) — cf. config/scoring_matrice.yaml a_layers. Tout le reste = Q.
_A_LAYERS = {"proprietaire", "age_dirigeant", "bodacc"}  # M71 B1 : dpe_passoire retiré du scoring
#: rattachement couche → onglet de la fiche (Synthèse/Bilan sont des vues, pas des groupes de lignes).
#: SOURCE UNIQUE dans served_cascade (M73 §1) — importé ici pour que fiche et documents partagent
#: le même rattachement (bruit_route/cinquante_pas classés en 'risques', pas en 'regles').
from .served_cascade import _ONGLET, _LAYER_ONGLET  # noqa: E402


#: CRED-2 (revue externe 12/07) — les lignes DVF STOCKÉES des runs antérieurs disent
#: « médiane 699 €/m² » sans dire que c'est un prix de TERRAIN (valeur ÷ surface terrain,
#: tous biens) : illisible face à la médiane BÂTI du Bilan (2 745 €/m²). Re-libellé à la
#: LECTURE (les données stockées ne bougent pas) ; les nouveaux runs sont nommés à la
#: source (cascade/layers/phase2.py). Fonction pure, testée.
def _relabel_dvf_terrain(layer: str, detail: str | None) -> str | None:
    if layer == "dvf" and detail and "médiane " in detail and "terrain" not in detail:
        return detail.replace("médiane ", "médiane terrain ", 1).replace(
            " €/m².", " €/m² (valeur ÷ surface terrain, tous biens).", 1)
    return detail


def _dvf_terrain_detail_servi(db: Session, idu: str) -> str:
    """OUTIL-COMMUNES-FIX-10 LOT 1 — la ligne DVF terrain du bloc Marché est RE-DÉRIVÉE À LA LECTURE
    via la fonction UNIQUE `dvf_secteur.prix_section` (seuil public = 8), JAMAIS la phrase STOCKÉE dans
    le run q_v20 (qui, calculée au build avec un plancher de 3, pouvait rester « 50 €/m² · 6 ventes ·
    Contexte de marché favorable » alors que la section ne compte plus qu'1 vente — défaut ASTRA-7 §1).
    Sous le seuil : échantillon insuffisant, AUCUN prix, AUCUN qualificatif de marché. On ne touche pas
    au run stocké (interdit) : le score garde son éventuel bonus, mais l'ÉCRAN ne ment plus."""
    from ..dvf_secteur import prix_section
    p = prix_section(db, str(idu)[:10], "terrain")   # seuil par défaut = seuil_section() = 8
    n = int(p.get("n") or 0)
    if p.get("prix_m2") is not None:
        fen = p.get("fenetre") or "période n/d"
        return f"Prix médian terrain {p['prix_m2']:,.0f} €/m² — {n} ventes, secteur cadastral, {fen}.".replace(",", " ")
    if n == 0:
        return "Prix médian terrain : aucune vente de terrain dans le secteur."
    return f"Prix médian terrain : échantillon insuffisant ({n} vente{'s' if n > 1 else ''} dans le secteur)."


def _secteur_opportunites(db: Session, idu: str) -> dict:
    """fiche-secteur — le compte d'opportunités de la SECTION cadastrale (`left(idu,10)`, la même que
    l'ex-carnet). Opportunités = parcelles des tiers `brulante` (chip « Priorité ») + `chaude` (chip
    « À suivre ») du run servi — RIEN de plus (pas de score, pas de promesse). Run-scopé `Q_A_RUN_LABEL`."""
    section = idu[:10]
    # GB-024a — PERF (92 % du temps de fiche mesuré, 3958 ms→~2 ms) : `left(parcelle_id,10)=:s` seul
    # forçait un SEQ SCAN des ~431k lignes du run (l'expression fonctionnelle n'utilise aucun index).
    # On BORNE le scan par une plage de préfixe sur `parcelle_id` (index `uq_p_v2_run_parcelle`) et on
    # GARDE `left()=:s` comme filtre d'EXACTITUDE (collation-immune) : la valeur servie est IDENTIQUE
    # (vérifiée à l'octet sur plusieurs sections), seul le plan change. `'ÿ'` = borne haute > tout idu ASCII.
    n = db.execute(text(
        "SELECT count(*) FILTER (WHERE tier IN ('brulante', 'chaude', 'priorite', 'a_suivre')) "
        "FROM parcel_p_score_v2 "
        "WHERE run_id = :run AND parcelle_id >= :s AND parcelle_id < :s || 'ÿ' "
        "  AND left(parcelle_id, 10) = :s"),
        {"run": runs.current(), "s": section}).scalar() or 0
    return {"section": section, "n": int(n)}


# FRONT-CHIFFRES-2 (F01b) — LA BANDE DE PENTE (vocabulaire cartes.gouv), ICI une fois. Le front
# (fiche §1.2 et §2 Terrain) ne classe plus la pente par des seuils 5/15/30° codés en dur : il lit
# `terrain.pente_bande`. Bornes en degrés du grade absolu moyen (RGE ALTI).
_PENTE_BANDES = ((5.0, "plat"), (15.0, "modérée"), (30.0, "forte"))


_PENTE_RANG = {"plat": 0, "modérée": 1, "forte": 2, "très forte": 3}


def _pente_classe(deg: float) -> str:
    for borne, libelle in _PENTE_BANDES:
        if deg < borne:
            return libelle
    return "très forte"


def _pente_bande(deg: float | None, pente_max: float | None = None,
                 flag_terrassement: bool = False) -> str | None:
    """FAISA-REGLES-1 (A-006) — la classe de pente tient compte de la pente MAXIMALE, pas seulement de la
    moyenne : une falaise (un pan ≥ 30°) n'est jamais « modérée ». On classe la moyenne, puis on REMONTE
    la bande si un pan est fort (≥ 30° → au moins « forte » ; ≥ 40° → « très forte ») ou si le terrassement
    lourd est signalé — jamais sous la moyenne. (NU-A-006 : EY0173 moy 14,9° mais max 43,9° lue « modérée ».)"""
    if deg is None:
        return None
    bande = _pente_classe(deg)
    planchers: list[str] = []
    if flag_terrassement:
        planchers.append("forte")
    if pente_max is not None:
        if pente_max >= 40.0:
            planchers.append("très forte")
        elif pente_max >= 30.0:
            planchers.append("forte")
    for p in planchers:
        if _PENTE_RANG[p] > _PENTE_RANG[bande]:
            bande = p
    return bande


def _avec_plancher_a_retenir(db: Session, idu: str, pab: dict | None) -> dict | None:
    """EXPORTS-FIX-4 (F4) — sur une parcelle NON BÂTIE constructible, la fiche porte LE plancher mis en
    avant par les documents (règle unique `surface_a_retenir`, comme le Dossier/Comparatif/Bilan), pour que
    la tuile écran dise le même nombre. Rien ne change sur une parcelle bâtie (SDP « bâti conservé »)."""
    if not isinstance(pab, dict) or not pab.get("constructible") or not pab.get("sdp_restante_m2"):
        return pab
    try:
        from .. import bati as _bati_mod
        from ..faits_parcelle import etat_bati
        if etat_bati({"le_bien": _bati_mod.le_bien_block(db, idu)}) != "nu":
            return pab
        from ..faisabilite.surface_retenue import estimation_rapide_m2, surface_a_retenir
        from ..exports.etude_faisabilite import scenario_etude_persiste
        est = estimation_rapide_m2(db, idu)
        scn = scenario_etude_persiste(db, idu)
        if est in (None, "") and scn is None:
            return pab
        sar = surface_a_retenir(est, scn)
        if sar.get("valeur_m2") is None:
            return pab
        return {**pab, "plancher_a_retenir": {"valeur_m2": sar["valeur_m2"], "phrase": sar.get("phrase"),
                                              "source": sar.get("source")}}
    except Exception:  # noqa: BLE001 — complément d'affichage, jamais un 500 sur la fiche
        db.rollback()
        return pab


def _q_v2_fiche(db: Session, idu: str, run_label: str | None = None) -> dict:
    """Fiche premium v2 (dryrun) : en-tête matrice + lignes cascade TRACÉES (axe Q/A, onglet,
    source cliquable, date), flags, événement. « La traçabilité EST le produit »."""
    run_label = _cascade_run(db, run_label)   # C1 : résout la cascade (empruntée si étage 0 réutilisé)
    head = db.execute(text(
        f"""SELECT p.id, p.idu, p.commune, p.surface_m2, p.contenance_m2,
                  ST_Y(ST_Transform(ST_Centroid(p.geom_2975), 4326)) AS lat,
                  ST_X(ST_Transform(ST_Centroid(p.geom_2975), 4326)) AS lon,
                  d.status AS status, d.completeness_score,  -- M129-B : matrice morte
                  (d.status IN ('exclue', 'faux_positif_probable')) AS etage0,
                  -- CORRECTIFS-2 (Lot 1) — l'état du bien (nu/bâti) était calculé en direct dans la
                  -- liste (_q_v2_list), la carte (_q_v2_geojson) et les projets, mais ABSENT de la
                  -- fiche servie (0/434 582 parcelles le portaient — constat ANNONCE-3). On le sert
                  -- ici avec la MÊME source que le résiduel (parcel_residuel.taux_emprise_pct) et la
                  -- MÊME expression que la liste (_ETAT_BIEN_SQL, alias `rb`) : fiche et liste ne
                  -- divergent plus.
                  {_ETAT_BIEN_SQL} AS etat_bien
           FROM parcels p JOIN dryrun_parcel_evaluations d ON d.parcel_id = p.id AND d.run_label = :run
           LEFT JOIN parcel_residuel rb ON rb.parcel_id = p.id
           WHERE p.idu = :idu"""), {"idu": idu, "run": run_label}).mappings().first()
    if not head:
        # M102 P1.4 — jamais un identifiant de run dans un message susceptible d'atteindre
        # l'écran (mesuré : servi brut via le Copilote). Le run reste dans les logs serveur.
        raise HTTPException(404, f"Parcelle {idu} inconnue de l'analyse en cours.")
    _st_head = _surface.surface_terrain(head["surface_m2"], head["contenance_m2"])  # CONTENANCE-1 (B)
    # CONTENANCE-1 (garde-fou) — contenance < moitié du dessin : surface indéterminée. La fiche
    # montre les deux chiffres + badge, aucune capacité ni prix au m² (cf. faisabilité « Analyse
    # incomplète » et suppression de `valeur_terrain_secteur_eur` plus bas).
    _surf_incertaine = _surface.surface_incertaine(head["surface_m2"], head["contenance_m2"])

    # Correctif M5 (verdict d'en-tête) : tier v2 du run SERVI (`_score_v2_run_id` = Q_A_RUN_LABEL,
    # épinglé — PAS « le dernier run par timestamp ») — pilote la bannière/badge quand il existe ;
    # l'étage 0 du run SERVI (head.etage0) prime toujours (règle 1).
    v2run = _score_v2_run_id(db)
    s2 = db.execute(text(
        "SELECT tier, rang, mult_base, p_raw, percentile, copro, icd, icd_detail, top5_contributions "
        "FROM parcel_p_score_v2 "
        "WHERE run_id = :r AND parcelle_id = :idu"),
        {"r": v2run, "idu": idu}).mappings().first() if v2run else None
    score_v2 = None
    if s2:
        from ..scoring.echelle_verbale import enrichir_verbal
        from ..scoring.p_v2.libelles_client import enrichir_contributions
        # NU-E-011 — une COPROPRIÉTÉ est hors univers de classement : pas de ×N (taux de base dont
        # elle est exclue) ni de fraction de vente. On les supprime pour une copro → `enrichir_verbal`
        # ne porte alors ni mot ni réglette, et la fiche ne montre plus « 1/20 … » à côté de
        # « hors univers de classement ». Vaut pour tout run (neuf comme ancien).
        _copro = bool(s2["copro"])
        _mult = None if _copro else (float(s2["mult_base"]) if s2["mult_base"] is not None else None)
        # M135 P2 — MÊME fraction que la carte de tri (calcul unique fraction_client)
        _fraction = None if _copro else (_fh(s2["p_raw"]) or {}).get("texte")
        _top5 = s2["top5_contributions"]
        if isinstance(_top5, str):
            _top5 = json.loads(_top5)
        # M54-AB F1 : le VERDICT servi (libellé client + motif) vient du POINT DE TRADUCTION
        # UNIQUE (verdict_servi) — jamais le code technique du tier, jamais une table recopiée.
        # + dénominateur du rang (un rang seul ne dit rien).
        from ..verdict_servi import (verdict_servi as _verdict_servi, rang_total as _rang_total,
                                      DECLASSE_COLOR as _DECLASSE_COLOR, COPRO_MOTIF as _COPRO_MOTIF)
        _vs = _verdict_servi(db, idu, run=v2run)
        score_v2 = {"tier": s2["tier"], "rang": s2["rang"], "mult_base": _mult,
                    "fraction": _fraction,   # M135 P2 — « 1/5 » ou None (« — »)
                    "percentile": float(s2["percentile"]) if s2["percentile"] is not None else None,
                    "copro": bool(s2["copro"]),
                    # libellé/motif client = source unique verdict_servi (miroir de l'écran)
                    "label": _vs["label"], "motif": _vs["motif"], "declasse": _vs["declasse"],
                    "exception_registre": _vs["exception_registre"],
                    "couleur_hex": _DECLASSE_COLOR if _vs["declasse"] else None,
                    "rang_total": _rang_total(db, v2run),
                    # M52 Lot 1 (présentation, 0 calcul) : mot verbal + ⓘ + fréquence par tier (config)
                    # + « pourquoi » (top5 traduites, libelles_client existant).
                    "verbal": enrichir_verbal(_mult, s2["tier"]),
                    "pourquoi": enrichir_contributions(_top5) if _top5 else []}
        # M89 — copropriété sans rang : on DIT pourquoi (jamais un vide). Clé AJOUTÉE seulement pour une
        # copro non classée (absente sinon → golden baseline inchangé). Libellé unique verdict_servi.
        if bool(s2["copro"]) and s2["rang"] is None:
            score_v2["hors_classement"] = _COPRO_MOTIF
    # M9 lot 1 — Indice de confiance données (ICD). Méta d'AFFICHAGE, CLOISONNÉE du score P :
    # ne modifie ni le tier, ni le rang, ni p_raw (cf. scoring/icd.py). Bloc annexe.
    icd_block = _icd_block(s2)

    rows = db.execute(text(
        """SELECT cr.layer_name, cr.result, cr.severity, cr.weight_applied, cr.detail,
                  cr.source_table, cr.source_id, cr.evenement, cr.created_at,
                  ds.name AS source, ds.source_millesime
           FROM dryrun_cascade_results cr LEFT JOIN data_sources ds ON ds.id = cr.data_source_id
           WHERE cr.run_label = :run AND cr.parcel_id = :pid
           -- `cr.id` : tiebreaker DÉTERMINISTE — une couche peut émettre 2 lignes de même |poids|
           -- (ex. zonage mixte : « Zonage mixte… » + « Zone PLU U… », poids nul tous deux). Sans
           -- lui, l'ordre des ex æquo suivait l'ordre physique (heap) → un gros UPDATE de la table
           -- le rebattait. L'ordre d'émission (= id croissant) est stable et fixe le « premier ».
           ORDER BY abs(COALESCE(cr.weight_applied, 0)) DESC, cr.layer_name, cr.id"""),
        {"pid": head["id"], "run": run_label}).mappings().all()

    lines, flags, evenement_detail = [], [], None
    _seen: set = set()
    # M124-B (audit) — nettoyage CLIENT des libellés (RGPD personne physique + codes techniques
    # bruts), au POINT UNIQUE de service de la fiche : écran ET pdf premium lisent ces `lines`.
    from .export_commun import nettoyer_libelle_client
    # FIX-NU3-3 (L-MIL-02) — le MÊME nettoyeur de notes internes que « Les données » (fiche) pour le
    # millésime amont des lignes de cascade (plus de « édition non enregistrée », « proxy », « typeinf »).
    from ..millesime_source import nettoyer_notes_internes as _nettoyer_notes_millesime
    # FIX-NU3-3 (L-MIL-01) — date PPR par commune pour les lignes de cascade PPR (idu → insee).
    from .. import ppr as _ppr_mod
    _mill_ppr_commune = _ppr_mod.libelle_millesime_commune(db, str(idu)[:5])
    for r in rows:
        # M46 (Lot D) : DÉDUP des contraintes servies — une même contrainte peut être produite en
        # double par la cascade (intersections multiples d'une même source, ex. « PPR zone rouge
        # (inconstructible) » x2 sur 97421000AC0156, ou un aléa niveau moyen x3). Point de calcul
        # unique : une contrainte identique (couche + résultat + détail) = UNE ligne servie.
        _k = (r["layer_name"], r["result"], r["detail"])
        if _k in _seen:
            continue
        _seen.add(_k)
        w = r["weight_applied"]
        line = {
            "layer": r["layer_name"],
            "axis": "a" if r["layer_name"] in _A_LAYERS else "q",
            "onglet": _LAYER_ONGLET.get(r["layer_name"], "regles"),
            "result": r["result"],
            "severity": r["severity"],
            "weight": round(w) if w is not None else None,
            # FIX-10 LOT 1 — la ligne « dvf » (prix de terrain du secteur) est RE-DÉRIVÉE à la lecture
            # (seuil 8, fonction unique), jamais servie depuis la phrase stockée du run.
            "detail": nettoyer_libelle_client(
                r["layer_name"],
                _dvf_terrain_detail_servi(db, idu) if r["layer_name"] == "dvf"
                else _relabel_dvf_terrain(r["layer_name"], r["detail"])),
            "source": r["source"],
            "source_table": r["source_table"],
            "source_id": r["source_id"],
            "date": r["created_at"].date().isoformat() if r["created_at"] else None,
            # M73 E : millésime AMONT réel de la source (data_sources.source_millesime) — c'est LUI
            # la fraîcheur par ligne, pas la date de run (uniforme = date pipeline, trompeuse).
            # FIX-NU3-3 (L-MIL-02) — NETTOYÉ comme « Les données » de la même fiche : la cascade
            # affichait le BRUT (« BD TOPO® V3 — édition non enregistrée », « GPU typeinf 04 —
            # partiel, non-publiées listées », « proxy RPG.LATEST »…) alors que « Les données »
            # servait la version nettoyée → jargon interne au client + divergence intra-écran.
            "millesime_amont": (_mill_ppr_commune if (_mill_ppr_commune and r["source_millesime"]
                                                       and "PPR" in str(r["source_millesime"])
                                                       and "approuvé" in str(r["source_millesime"]))
                                else _nettoyer_notes_millesime(r["source_millesime"])),
        }
        lines.append(line)
        if r["evenement"] == "rouge":
            evenement_detail = r["detail"]

    # M73 §1 — arbitrage & libellés client des lignes de risque (POINT DE CALCUL UNIQUE) : un seul
    # niveau par aléa (le plus contraignant, nommé), régime PPR réglementaire > intersection
    # géométrique marginale, aucun libellé technique brut. Consommé par les 5 documents via la
    # fiche servie (premium/dossier/banquier/fiche écran lisent ces lignes arbitrées).
    from .risques_arbitrage import arbitrer_risques
    lines = arbitrer_risques(lines)
    # EXPORTS-1 lot 5 (5.2/5.3/5.4) : les MÊMES gardes de lecture que les générateurs de
    # documents (served_cascade._gardes_lot5) — accès voirie (test viabilisation, plus jamais
    # l'intersection stricte), ICPE (alerte seulement si CLASSÉE), propriétaire (« non
    # renseigné » rebranché sur le fichier PM). Écran = documents, un seul point de vérité.
    from .served_cascade import _gardes_lot5
    _garde = _gardes_lot5(db, idu, [{**l, "layer_name": l.get("layer_name") or l.get("layer")}
                                    for l in lines])
    lines = [{k: v for k, v in l.items() if k != "layer_name"} for l in _garde]
    # COUVERTURE-24 lot 1 — le REGISTRE de couverture (calculé depuis la base) s'applique aux lignes
    # servies (issues du run figé) : une absence (« hors… », « aucun… ») n'est servie que si la source
    # couvre RÉELLEMENT la commune ; sinon « … non vérifié pour cette commune — à confirmer en mairie ».
    # Occupation du sol = l'OCS GE à la parcelle ; ravines = le domaine public fluvial de la DEAL.
    from .. import couverture
    lines = couverture.filtrer_lignes(db, lines, head["commune"], idu)
    lines = _reformuler_lignes_surface(lines, {"contenance_m2": head.get("contenance_m2"),
                                               "surface_m2": head.get("surface_m2")})
    # COCORICO-3 lot 3 — la ligne des ABORDS cite le MONUMENT concerné (nom Mérimée porté par le
    # tampon ABF, lu EN DIRECT ; indépendant du run servi, rien d'inventé). Une seule ligne 'abf'.
    _abf_line = next((l for l in lines if l.get("layer") == "abf" and (l.get("detail") or "").strip()), None)
    if _abf_line:
        _noms_mh = [r[0].strip() for r in db.execute(text(
            "SELECT DISTINCT a.name FROM spatial_layers a, parcels p "
            "WHERE a.kind = 'abf' AND p.idu = :idu AND ST_Intersects(a.geom_2975, p.geom_2975) "
            "AND a.name IS NOT NULL ORDER BY a.name"), {"idu": idu}).all() if r[0] and r[0].strip()]
        if _noms_mh and "Monument concerné" not in (_abf_line.get("detail") or ""):
            _extra_mh = ", ".join(_noms_mh[:3]) + ("…" if len(_noms_mh) > 3 else "")
            _abf_line["detail"] = f"{_abf_line['detail'].rstrip('.')}. Monument concerné : {_extra_mh}."
    flags = [l for l in lines
             if l["weight"] in (None, 0) and l["result"] in ("SOFT_FLAG", "HARD_EXCLUDE", "UNKNOWN")]

    pm = _pm_block(db, idu)   # CHASSE-DONNEES-FIX-1 (C-19) — point UNIQUE PM (fiche premium + export legacy)
    # L1 (KF-2) — historique propriétaire PM par millésime + diff annuel CONSTATÉ (hors scoring,
    # PM uniquement). None si la parcelle n'a jamais eu de propriétaire moral connu.
    from ..proprietaire_historique import historique as _pm_historique
    pm_historique = _pm_historique(db, idu)
    # LOT 1 (data-gap) : dernière mutation DVF de LA parcelle + médianes du secteur cadastral.
    dvf_last = db.execute(text(
        "SELECT date_mutation, nature, valeur, prix_m2_bati, prix_m2_terrain, multi_parcelles, "
        "       n_parcelles "
        "FROM v_parcel_dvf_last WHERE idu = :idu"), {"idu": idu}).mappings().first()
    # ESTIMER-2 (fix/estimer-2, D-1) — la vue `v_parcel_dvf_last` ne porte que le géo-DVF 2021→. Quand la
    # parcelle n'a AUCUNE vente depuis 2021 mais une vente RÉELLE entre 2014 et 2020 (historique Etalab,
    # `dvf_mutations_histo` — 37 488 parcelles, ESTIMER-AUDIT-1 §2), on replie sur la dernière vente de
    # TOUT l'historique : « Dernière vente » dit alors la vraie date (06/2017…) au lieu du faux « aucune
    # depuis 2014 ». REPLI SEULEMENT : une parcelle qui a déjà une vente 2021+ garde EXACTEMENT sa valeur
    # servie (le géo-DVF est toujours plus récent) → aucune cohérence fiche/Dossier/Copilote touchée.
    if not dvf_last:
        from ..pige.api import derniere_vente_parcelle
        _dv = derniere_vente_parcelle(db, idu)
        if _dv:
            dvf_last = {"date_mutation": _dv["date_mutation"], "nature": _dv["nature_mutation"],
                        "valeur": _dv["valeur"], "prix_m2_bati": _dv["prix_m2_bati"],
                        "prix_m2_terrain": _dv["prix_m2_terrain"],
                        "multi_parcelles": _dv["multi_parcelles"], "n_parcelles": _dv["n_parcelles"]}
    # FIX-7 LOT 1 — prix de section via la fonction UNIQUE `prix_sections` (seuil de diffusion appliqué) :
    # plus aucune lecture directe de dvf_secteur_medianes ici (mediane_prix_m2 = None sous le seuil).
    from ..dvf_secteur import prix_sections
    dvf_secteur = [{"type_bien": p["type_bien"], "n_ventes": p["n_ventes"], "mediane_valeur": p["mediane_valeur"],
                    "mediane_prix_m2": p["mediane_prix_m2"], "fenetre": p["fenetre"]}
                   for p in prix_sections(db, idu[:10])]
    # EXPORTS-REBRANCHEMENT-1 lot 0 — la fenêtre STOCKÉE porte encore « (millésimes géo-DVF
    # disponibles) » (jargon de source, interdit côté client depuis PAGE-SOURCES-1 18/09) :
    # normalisée AU SERVICE en « ventes 2021-2025 » ; la constante d'ingestion (dvf_marche.FENETRE)
    # est corrigée pour les prochains rebuilds de dvf_secteur_medianes.
    for _r in dvf_secteur:
        if _r.get("fenetre"):
            _r["fenetre"] = str(_r["fenetre"]).split(" (")[0]
        # COHERENCE-FIX-2 (lot B) — le PÉRIMÈTRE voyage avec la valeur : ces médianes sont celles de
        # la SECTION CADASTRALE (clé left(idu,10)), jamais un rayon. Le front n'affiche plus « secteur »
        # seul — il rend ce libellé. (≠ mon-secteur par_type = rayon adaptatif, autre notion.)
        _r["perimetre"] = "section cadastrale"
    # SOURCES-4 lot 2 (DVF+) — adresse / nombre de pièces / surfaces Carrez / nombre de lots de la
    # DERNIÈRE mutation de la parcelle, depuis la table latérale dvf_mutation_detail (ne nourrit NI le
    # scoring NI le marché). Jointe via la dernière mutation (id_mutation) de la parcelle.
    dvf_detail = None
    if dvf_last:
        dvf_detail = db.execute(text(
            "SELECT d.adresse, d.code_postal, d.nombre_pieces, d.surface_carrez_m2, d.nombre_lots "
            "FROM dvf_mutation_detail d JOIN ("
            "  SELECT id_mutation FROM dvf_mutations_parcelle WHERE id_parcelle = :idu "
            "  ORDER BY date_mutation DESC LIMIT 1) last ON last.id_mutation = d.id_mutation "
            "WHERE d.id_parcelle = :idu"), {"idu": idu}).mappings().first() \
            if db.execute(text("SELECT to_regclass('dvf_mutation_detail') IS NOT NULL")).scalar() else None
    # FRONT-CHIFFRES-2 (F46) — « Valeur au prix du secteur » = contenance × médiane terrain du secteur.
    # Ce produit vivait au front (marche.tsx) ALORS QUE le back le calcule déjà (score_e « prix probable »
    # = médiane terrain × surface) : divergence possible fiche↔Dossier↔Copilote. Servi ICI (même
    # arithmétique exacte : round(surface) × médiane entière) pour une source unique ; estimé, pas vénal.
    _terr_med = next((r for r in dvf_secteur
                      if r.get("type_bien") == "terrain" and r.get("mediane_prix_m2")), None)
    # CONTENANCE-1 (Lot C) : « valeur au prix du secteur » = surface de TERRAIN (contenance si
    # présente) × médiane — c'est un prix, donc un ratio du terrain, pas du dessin. Le commentaire
    # F46 disait déjà « contenance × médiane » ; c'est désormais exact.
    _surf_i = _st_head.valeur
    # Garde-fou surface incertaine : pas de prix au m² (on ne multiplie pas une surface indéterminée).
    valeur_terrain_secteur_eur = (_surf_i * int(_terr_med["mediane_prix_m2"])
                                  if _surf_i and _terr_med and not _surf_incertaine else None)
    dvf_parcelle = None
    if dvf_last or dvf_secteur:
        # EXPORTS-1 (1.4, arbitrage Q3) : UN SEUL « neuf » servi — `resolve_prix_neuf_marche`
        # (le prix de sortie du bilan). Le profil `neuf_vefa_commune` (VEFA déclaré à l'acte,
        # 5 ans, M101 B2) SORT de la fiche : deux « neuf » sans définition côte à côte étaient
        # la contradiction 4 730 vs 4 742 de l'audit A1.q3. Le profil reste vivant pour l'outil
        # VEFA (/outils/vefa-neuf), qui l'étiquette.
        dvf_parcelle = {
            "derniere_mutation": ({**dict(dvf_last),
                                   "date_mutation": dvf_last["date_mutation"].isoformat()
                                   if dvf_last["date_mutation"] else None,
                                   # DVF+ (SOURCES-4) : adresse/pièces/Carrez/lots, None si non détaillé
                                   **({"adresse": dvf_detail["adresse"],
                                       "code_postal": dvf_detail["code_postal"],
                                       "nombre_pieces": dvf_detail["nombre_pieces"],
                                       "surface_carrez_m2": (float(dvf_detail["surface_carrez_m2"])
                                                             if dvf_detail["surface_carrez_m2"] is not None else None),
                                       "nombre_lots": dvf_detail["nombre_lots"]}
                                      if dvf_detail else {})}
                                  if dvf_last else None),
            "secteur": dvf_secteur,
            # FRONT-CHIFFRES-2 (F46) — valeur estimée au prix du secteur (contenance × médiane terrain),
            # décidée au back ; None si pas de médiane terrain ou pas de surface. Le front ne multiplie plus.
            "valeur_terrain_secteur_eur": valeur_terrain_secteur_eur,
            # EXPORTS-1 (1.3) : grain dit — indicateur secondaire, jamais la tête de fiche.
            "secteur_etiquette": "médianes du secteur cadastral — indicateur secondaire",
            "caveat": "valeur = mutation entière (multi-parcelles possible) ; fenêtre 2021-2025",
        }
    # LOT 9 (data-gap) : terrain (pente RGE ALTI 5 m) — hypothèses affichées, jamais un « 0 » muet.
    terrain = db.execute(text(
        "SELECT pente_moy_deg, pente_max_deg, flag_terrassement_lourd "
        "FROM parcel_terrain WHERE idu = :idu"), {"idu": idu}).mappings().first()
    # LOT 10 (data-gap) : copropriété(s) RNIC rattachées à la parcelle (cible MdB, hors scoring).
    # SOURCES-4 lot 1 — la fiche ne servait que 9 colonnes ; le reste dormait dans `raw`. On surface
    # le SIRET du syndic (colonne déjà en base, jamais servie), les lots de stationnement et de
    # commerce/bureaux, la résidence-service et le caractère coopératif du syndicat (raw ANAH). Chaque
    # champ vient du producteur RNIC/ANAH — information de copropriété, jamais un verdict.
    copros = [dict(r) for r in db.execute(text(
        "SELECT numero_immatriculation, nom_usage, adresse, nb_lots_total, nb_lots_habitation, "
        "       periode_construction, syndic_type, syndic_nom, syndic_siret, rattachement, "
        "       (raw->>'nombre_de_lots_de_stationnement')::int AS nb_lots_stationnement, "
        "       raw->>'nombre_total_de_lots_a_usage_d_habitation_de_bureaux_ou_de_comm' AS nb_lots_hab_bur_com, "
        "       raw->>'residence_service' AS residence_service, "
        "       raw->>'syndicat_cooperatif' AS syndicat_cooperatif "
        "FROM rnic_coproprietes WHERE parcelle_idu = :idu ORDER BY nb_lots_total DESC NULLS LAST"),
        {"idu": idu}).mappings().all()]
    # RADAR P3 (C3) — un bien du Radar RATTACHÉ à cette parcelle s'y voit : le fait, le statut, le lien.
    # VALIDÉ seulement, statuts vivants (active/en_vente_longue). Discret, faits + lien, jamais l'annonce.
    _radar = db.execute(text(
        "SELECT b.bien_id, b.statut, b.rattachement_niveau, f.prix, f.type_bien, "
        "       a.portail, a.url_sortante FROM pige_biens b JOIN pige_faits f ON f.bien_id = b.bien_id "
        "LEFT JOIN LATERAL (SELECT portail, url_sortante FROM pige_annonces WHERE bien_id = b.bien_id "
        "                   ORDER BY date_saisie DESC LIMIT 1) a ON true "
        "WHERE b.idu = :idu AND f.valide_at IS NOT NULL AND b.statut IN ('active','en_vente_longue') "
        "ORDER BY b.date_derniere_confirmation DESC LIMIT 1"), {"idu": idu}).mappings().first()
    radar_bien = dict(_radar) if _radar else None
    # LOT 11 (data-gap) : contexte marché du secteur — carreau Filosofi 2021 (200 m, INSEE)
    # au centroïde + parc social RPLS de la commune. Contexte fiche, hors scoring.
    carreau = db.execute(text(
        """SELECT f.ind, f.men, f.men_pauv, f.men_prop,
                  round((f.ind_snv / NULLIF(f.ind, 0))::numeric) AS nivvie_moyen_eur
           FROM filosofi_carreaux_200m f JOIN parcels p2 ON p2.idu = :idu
           WHERE ST_Contains(f.geom, ST_Transform(p2.centroid, 2975)) LIMIT 1"""),
        {"idu": idu}).mappings().first()
    rpls = db.execute(text(
        "SELECT nb_logements, construct_median, pct_qpv, millesime FROM rpls_commune "
        "WHERE insee = substring(:idu FROM 1 FOR 5)"), {"idu": idu}).mappings().first()
    marche_secteur = None
    if carreau or rpls:
        # RETOURS-11F F7 — « parc social 100,0 % en QPV » était FAUX : `pct_qpv` vaut 100,0 pour LES
        # 24 communes (mesuré base réelle → champ non discriminant, mal ingéré). Doctrine : jamais un
        # stat faux à l'écran. On ne sert PAS `pct_qpv` (l'écran/PDF gardent déjà `is not None`). Le
        # vrai % QPV du parc social exige un croisement RPLS↔polygones QPV non disponible ici (noté).
        rpls_dict = None
        if rpls:
            rpls_dict = {k: v for k, v in dict(rpls).items() if k not in ("pct_qpv", "millesime")}
            # CHASSE-DONNEES-FIX-1 (Lot 5, D-54) — millésime DÉRIVÉ de rpls_commune.millesime.
            _rmill = (rpls["millesime"] or "")[:4]
            rpls_dict["millesime"] = f"RPLS 01/01/{_rmill}" if _rmill else "RPLS"
        marche_secteur = {
            "filosofi_200m": ({**dict(carreau),
                               "taux_pauvrete_pct": round(100 * carreau["men_pauv"] / carreau["men"])
                               if carreau["men"] else None,
                               # FRONT-CHIFFRES-2 (F58) — part de propriétaires (100 × men_prop / men)
                               # décidée ICI (le front la recalculait, la MÊME formule vit dans
                               # solaire.py pour le scoring : notion à source unique). Valeur inchangée.
                               "part_proprietaires_pct": (round(100 * carreau["men_prop"] / carreau["men"])
                                                          if carreau["men"] else None),
                               "millesime": "Filosofi 2021 (INSEE, carreaux 200 m)"}
                              if carreau else None),
            "rpls_commune": rpls_dict,
        }
    # Score V (Vendabilité, Stage 3 additif) : score + panneau « Pourquoi ce score » (signaux
    # JSONB §5.4, lus tels quels) + badges spéciaux (public/bailleur/copro/partiel).
    vrow = db.execute(text(
        "SELECT v_score, v_band, v_coverage, v_confidence, owner_type, owner_siren, "
        "       owner_denomination, signals, computed_at FROM parcel_v_score "
        "WHERE parcelle_id = :idu"), {"idu": idu}).mappings().first()
    score_v = None
    if vrow:
        badge = {"public": "Foncier public — démarche dédiée",
                 "bailleur": "Bailleur social",
                 "copro": "Copro — acquisition complexe"}.get(vrow["owner_type"])
        if badge is None and vrow["v_coverage"] == "partial":
            badge = "Signaux partiels"
        score_v = {
            "v_score": vrow["v_score"], "v_band": vrow["v_band"],
            "v_band_label": V_BAND_LABELS.get(vrow["v_band"] or "na"),
            "v_coverage": vrow["v_coverage"],
            "v_confidence": float(vrow["v_confidence"]) if vrow["v_confidence"] is not None else None,
            "owner_type": vrow["owner_type"], "owner_siren": vrow["owner_siren"],
            "owner_denomination": vrow["owner_denomination"],
            # M5.1 lexical : « brûlante » = tier v2 uniquement — le flag v1.3 (chaude ∧ V≥17)
            # n'est plus exposé ; les signaux vendeur restent le dossier propriétaire.
            "badge": badge,
            "signals": vrow["signals"] or [],
            "computed_at": vrow["computed_at"].isoformat() if vrow["computed_at"] else None,
        }
    # NPNRU (contexte, hors scoring) : parcelle DANS un périmètre de renouvellement urbain,
    # ou ADJACENTE (<= 100 m) — l'environnement immédiat d'un programme se transforme
    anru = db.execute(text(
        """SELECT a.name, a.attrs->>'interet' AS interet,
                  ST_Intersects(p2.geom_2975, a.geom_2975) AS dans
           FROM spatial_layers a JOIN parcels p2 ON p2.idu = :idu
           WHERE a.kind = 'anru' AND ST_DWithin(p2.geom_2975, a.geom_2975, 100)
           ORDER BY ST_Intersects(p2.geom_2975, a.geom_2975) DESC LIMIT 1"""),
        {"idu": idu}).mappings().first()
    # EXPORTS-1 (1.3, arbitrage Q1) : le prix de l'ancien de la TÊTE DE FICHE = sector_price
    # PARCELLE (marche_service, point d'appel unique), n + rayon effectif + période — la même
    # synthèse que les exports (le test doré compare écran ↔ PDF sur cette phrase).
    try:
        from .. import marche_service as _msvc
        _prix_ancien = _msvc.marche_dvf(db, idu, profil=_msvc.DVF_BANQUIER_ADAPTATIF)
        _marche_synthese = _msvc.phrase_prix_ancien(_prix_ancien)
    except Exception:  # noqa: BLE001 — le marché ne casse jamais la fiche
        _prix_ancien, _marche_synthese = None, None
    # FP-B-039 — le « Signal de marché » (DVF liquidité + offre Sitadel) EST servi par la fiche
    # premium : `marche.tsx:187` lit `f.market_signal`. Il était calculé par `_build_fiche` (legacy)
    # mais absent de `_q_v2_fiche` (servi depuis FIX-FICHE F3) → le bloc ne s'affichait jamais.
    try:
        from ..faisabilite.marche_commune import market_signal as _mkt_signal
        _market_signal = _mkt_signal(db, head["commune"])
    except Exception:  # noqa: BLE001 — indicateur marché optionnel, jamais bloquant
        _market_signal = None
    # EXPORTS-1 (6.5, Q12) : drapeau « prescriptions non vérifiables » — point de vérité unique
    # (zone_servie), lu par l'écran et tous les documents.
    # COUVERTURE-24 lot 1 — le drapeau est CALCULÉ par le registre de couverture (plus une liste écrite
    # à la main) : « vérifiable » = la commune a des prescriptions publiées ; commune au RNU à part.
    _presc_etat = couverture.etat_prescriptions(db, head["commune"])
    _presc_ok = _presc_etat["etat"] != "non_verifie"
    _presc_motif = _presc_etat["detail"] if _presc_etat["etat"] == "non_verifie" else None
    from . import fiche_commune as _fiche_commune   # RECETTE-5 (V4) — TFPB part communale sur l'en-tête
    from . import fiche_blocs3 as _blocs3           # RETOUCHES-1 lot C (FICHE-3) — 6 blocs sourcés
    return {
        "idu": head["idu"], "commune": head["commune"],
        "prix_ancien": _prix_ancien, "marche_synthese": _marche_synthese,
        "market_signal": _market_signal,   # FP-B-039 — signal marché DVF (actes) + Sitadel (autorisations)
        "prescriptions_verifiables": _presc_ok,
        # COUVERTURE-24 — état de couverture de la commune (registre), lu par le Dossier et le Copilote.
        "couverture": couverture.etat_fiche(db, head["commune"]),
        "prescriptions_non_verifiables_motif": _presc_motif,
        # M6 2a (§1.8) : la meilleure adresse BAN rattachée — None si aucune (le front
        # affiche « Adresse non disponible », jamais un champ vide)
        "adresse": _ban_adresse(db, idu),
        # COCORICO-4 (lot M, temps 2) — marquage « voirie ou espace commun » (table parcel_voirie,
        # lue à l'affichage ; ne touche NI scoring, NI résiduel). None si non marquée → le front
        # n'affiche ni badge, ni override SDP/Potentiel. Source UNIQUE des libellés (voirie_compute).
        "voirie": _voirie_block(db, idu),
        # GEOPF-3 — « Secteur » : lieu-dit BD NYME le plus proche (rayon borné), sous l'adresse. None sinon.
        "secteur": _secteur_lieudit(db, idu),
        # M28 (gaté LABUSE_M28_BADGES=1, servi à la bascule phase B) : badges filtre bâti +
        # géométrie contrainte — signaux de fiche, étiquetés, jamais un déclassement ici.
        **(_m28_badges(db, idu) if os.environ.get("LABUSE_M28_BADGES") == "1" else {}),
        "proprietaire_moral": pm,   # M43 : + etat_societe (fait public PM, si présent)
        "proprietaire_historique": pm_historique,   # L1 KF-2 : timeline millésimes + diff (constat)
        "anru": {"quartier": anru["name"], "interet": anru["interet"],
                 "position": "dans" if anru["dans"] else "adjacente"} if anru else None,
        # ECARTS-ZERO-1 (décision Vic) — surface DESSIN servie BRUTE (plus d'arrondi dans le
        # producteur) : la tuile MVT et la colonne parcels.surface_m2 la servent déjà brute, l'arrondir
        # ici créait le seul écart fiche↔carte↔SQL (11 vs 11,306). L'arrondi d'affichage se fait UNE
        # fois au bord, via lib/format `fmtM2` (front) et `registre_fmt.fmt_m2` (PDF).
        "surface_m2": head["surface_m2"] if head["surface_m2"] else None,  # DESSIN (compat)
        # CONTENANCE-1 (Lot B) : la surface de terrain affichée = contenance si présente, sinon
        # dessin. `surface_dessin_m2` sert la ligne discrète « Dessin du plan » (B3).
        **_surface.champs_terrain(head["surface_m2"], head["contenance_m2"]),
        # CONTENANCE-1 (garde-fou) : surface indéterminée (contenance < moitié du dessin) → la fiche
        # affiche les deux chiffres + ce libellé, aucune capacité ni prix au m².
        "surface_incertaine": _surf_incertaine,
        "surface_incertaine_libelle": (_surface.MSG_SURFACE_INCERTAINE if _surf_incertaine else None),
        # M48 (F4) : le champ mort `statut` (matrice_statut v1, éteinte M37) est RETIRÉ du payload —
        # il contredisait le tier (71 115 parcelles) et a servi de munition à l'IA (F1). Le classement
        # se lit sur `score_v2.tier` (via verdictMeta au front) ; la matrice reste un signal interne.
        "score_v2": score_v2, "etage0": bool(head["etage0"]),  # M129-B : q/a retirés
        # CORRECTIFS-2 (Lot 1) — état du bien servi sur la FICHE (était absent du cache), même source
        # et même expression que la liste : nu | bati_encore | bati_max | non_mesure (affichage pur).
        "etat_bien": head["etat_bien"],
        "parc_analysees": _parc_analysees(db, v2run),   # M52 L2 — théâtre « N parcelles analysées » (compte gelé du run)
        "data_sources": _data_sources_fiche(db, head["id"], run_label),   # M52 L3 — « Les données » (sources utilisées)
        "qualite_commune": _qualite_commune(idu[:5] if idu else None),     # M52 L4 — qualité commune DITE
        "icd": icd_block,
        "reglement_plu": _reglement_plu_block(db, idu, head["commune"]),
        # KELFONCIER-FIX-1 (Lot A) — statut d'ouverture de la zone AU (§4 Urbanisme + cause §10).
        "au_ouverture": _au_ouverture_block(db, idu),
        "plu_fraicheur": _plu_fraicheur(idu, db),   # M32 §2 : fraîcheur GPU-vs-mairie du zonage
        "plu_modifie": _plu_modifie(db, idu),   # PLU-VEILLE-FIX-1 : bandeau « PLU modifié — règles en cours »
        "radar_procedure": _radar_proc(idu, (score_v2 or {}).get("tier")),   # M41 — radar procédures PLU
        "historique_site": _historique_site(db, idu),      # M42 — « Sur cette parcelle » (permis + caduc)
        "voisinage_proche": _voisinage_proche(db, idu),    # M42 — « Autour, à moins de 100 m »
        "potentiel_transformation": _potentiel_transformation_block(db, idu, head["commune"]),
        # CLASSEMENT-USAGE-1 — « POTENTIEL À BÂTIR », l'information à part servie partout de la même
        # façon (UNE fonction de lecture) : SDP restante bornée à 0 en zone fermée, zone ouverte/fermée,
        # constructibilité, « rien à bâtir » quand la SDP est nulle. Jamais présenté comme le palier.
        "potentiel_a_batir": _avec_plancher_a_retenir(db, idu, _potentiel_a_batir(db, idu)),
        # KELFONCIER-FIX-1 (Lot H) — « Établissements sur la parcelle » (§3 Bâti), rattachement BAN.
        "etablissements": _etablissements_block(db, idu),
        "completeness_score": head["completeness_score"],  # M129-B : a_completude (matrice) retiré
        "coords": [round(head["lon"], 6), round(head["lat"], 6)],
        "evenement": "rouge" if evenement_detail else None, "evenement_detail": evenement_detail,
        "lines": lines, "flags": flags,
        "score_v": score_v,
        "dvf_parcelle": dvf_parcelle,
        # FRONT-CHIFFRES-2 (F01b) — + la bande de pente servie (plat/modérée/forte/très forte).
        "terrain": {**dict(terrain), "pente_bande": _pente_bande(
            terrain["pente_moy_deg"], terrain.get("pente_max_deg"),
            bool(terrain.get("flag_terrassement_lourd")))} if terrain else None,
        "coproprietes": copros,
        "radar_bien": radar_bien,   # RADAR P3 (C3) — bien en vente rattaché (fait + statut + lien)
        "marche_secteur": marche_secteur,
        # fiche-secteur — le compte d'opportunités de la section (ex-carnet), cliquable côté front.
        "secteur_opportunites": _secteur_opportunites(db, idu),
        # M-VIA : indicateur de viabilisation (faisceau de preuves) + gestionnaires.
        "viabilisation": _viabilisation_block(db, idu),
        # M86-B — assainissement (ANC / tout-à-l'égout) : contrainte de constructibilité, point de
        # calcul UNIQUE partagé avec le PDF/export (anc_service). Toujours servi (Absent = un état).
        "anc": _anc_block(db, idu),
        "gestionnaires": _gestionnaires_block(head["commune"]),
        # M75 — obligation APER (ombrières PV) portant sur la parcelle → tiroir Urbanisme. Information.
        "aper": _aper_block(db, idu),
        # M-RENOUV : segment Renouvellement (table additive, lecture seule) — le verdict
        # d'en-tête reste « Écartée » ; ce bloc n'ajoute qu'un badge + un « pourquoi ».
        "renouvellement": _renouvellement_block(db, idu),
        # MANDAT RNU (B3) : étiquetage commune sans document local — flag GÉNÉRAL
        # (config/rnu_communes.yaml), jamais un cas Saint-Philippe codé en dur.
        "rnu": _rnu.rnu_block(idu, db),
        # M33 — MODE B (réhabilitation) : lecture de fiche sur la population des 2 tiers
        # déclassés bâti (rien persisté, aucun tier touché, TOUJOURS Estimé). Hors
        # population → disponible=False, le front n'affiche rien.
        "mode_b": _mode_b_block(db, idu, run_label),
        # M106 P3 — dispositifs fiscaux TERRITORIAUX (ZFANG / FRR ex-ZRR) : attribut de
        # COMMUNE (patron M95), point de service unique territoire_fiscal.attributs_commune.
        # Des ÉTATS sourcés/datés + lien vers le texte — JAMAIS un chiffre fiscal (interdit
        # absolu du mandat) ; None si table absente (l'absence ne casse pas la fiche).
        "territoire_fiscal": _territoire_fiscal_block(db, idu),
        # M106 P4 — PROXIMITÉS (arbitrage : distance, jamais un booléen) : arrêt, pôle
        # d'échange (statut + concordance OSM↔GTFS dite), téléphérique, ligne HT (contrainte).
        "proximites": _proximites_block(db, idu),
        # DONNEES-1216 (2) — nom de la voie de desserte : voie NOMMÉE la plus proche (≤ 15 m) de la
        # couche voirie (attrs.nom_voie, BD TOPO IGN, Licence Ouverte 2.0). None si aucune — rien d'inventé.
        "voie_desserte": _voie_desserte_block(db, idu),
        # RETOURS-7 Z5 — « À proximité » : équipements du quotidien nommés + distance (moteur BPE déjà
        # branché, aucun nouveau calcul). Une ligne compacte, pas un bloc.
        "proximites_equipements": _proximites_equipements_block(db, idu),
        # M125-2 — activité de dépôt récente (Sitadel3), branchée à la premium (était legacy-only).
        "depots": _depots_block(db, head["id"]),
        # FICHE-1 lot 1 — « Le bien » : le bâtiment existant (emprise, hauteur, nombre, surface
        # libre) + nature/pente du toit (LiDAR, cache seul). None si couche bâtiments non ingérée
        # (le front omet le tiroir). Producteur unique bati.le_bien_block, aucun calcul au front.
        "le_bien": _bati.le_bien_block(db, idu),
        # FICHE-1 lot 2 — DPE rétabli dans « Le bien » : dernier DPE connu du BÂTIMENT rattaché
        # (M71 B1 : info fiche SEULE, jamais un signal de classement). None → « non déterminée ».
        "dpe_connu": _dpe_connu_block(db, idu),
        # FICHE-1 lot 3 — aléas EN DÉTAIL (nature, niveau, part, réf. PPR) dérivés des MÊMES lignes
        # servies que « Pièges et risques » (cascade arbitrée, point de vérité unique M73).
        "aleas": _aleas_block(db, idu, lines),
        # FICHE-1 lot 5 — taxe d'aménagement estimée pour le scénario table rase du potentiel
        # (moteur taxe_amenagement). None si pas de scénario constructible. Taux communal PUBLIC
        # si connu, sinon « non renseigné » — jamais un taux inventé (CIRCUIT-3 lot 6.2).
        "taxe_amenagement": _taxe_amenagement_block(db, idu, head["id"]),
        # RECETTE-5 (V4) — TAXE FONCIÈRE (part communale, TFPB) portée sur l'en-tête de fiche : même
        # source/point de service que la fiche commune (REI DGFiP via fiche_commune.fiscalite), keyée
        # par l'INSEE de la parcelle (idu[:5]). Passe-plat sourcé + daté (drapeau `perime`) ; None si
        # non ingéré — la tuile écrit alors « — » avec sa raison, jamais un zéro (V7).
        "fiscalite": _fiche_commune.fiscalite(db, idu[:5] if idu else None),
        # FICHE-1 lot 6 — les annonces Radar RATTACHÉES à la parcelle (validées), datées, avec prix
        # demandé, statut (en cours / retirée / vendue), lien fiche annonce + écart demandé/acté.
        "radar_annonces": _radar_annonces_block(db, idu),
        # SOURCES-1 lot 3 — « Sols » : périmètre SIS intersecté (obligations L556-2/L125-7
        # dites), site CASIAS/instruction le plus proche (≤ 100 m) — mêmes règles que la
        # cascade sol_pollue. None si couche non ingérée.
        "sols": _sols_block(db, idu),
        # SOURCES-1 lot 6 — historique cadastral OFFICIEL (filiation DFI) : mères/filles datées.
        # None si la parcelle n'apparaît dans aucun DFI (absence normale, dite au front).
        "filiation": _filiation_block(db, idu),
        # SOURCES-1 lot 6 — le quartier INSEE (IRIS) de la parcelle : vacance, âge du bâti,
        # taille des ménages, 60+ — maille IRIS DITE (affine la commune). None si non ingéré.
        "iris_quartier": _iris_quartier_block(db, idu),
        # SOURCES-1 lot 1 — « Dispositifs et périmètres » : ER (part), EBC (part), DPU, zone PEB,
        # SUP par catégorie — intersections live des couches servies, mêmes familles/typepsc que
        # la cascade (source unique cascade_rules.yaml). None si aucune couche ingérée.
        "dispositifs": _dispositifs_block(db, idu),
        # SOURCES-1 lot 5 — fibre Arcep : immeuble le plus proche (≤ 100 m), raccordable FttH +
        # opérateurs, DISTANCE DITE. None si la source n'est pas ingérée (le front omet la ligne).
        "fibre": _fibre_block(db, idu),
        # RETOUCHES-1 lot C (FICHE-3) — six blocs de données DÉJÀ en base, chacun sourcé/millésimé,
        # « sans objet » (disponible=False) quand vide. §Risques : Cartofriches + CatNat ; §Marché :
        # loyers OLL + acquisitions PM voisines ; §Réseaux : trafic RN ; §Identité : ancienneté.
        "cartofriches": _blocs3.cartofriches(db, idu),
        "loyers_oll": _blocs3.loyers_oll(db, idu),
        "trafic_rn": _blocs3.trafic_rn(db, idu),
        "catnat": _blocs3.catnat(db, idu),
        "pm_voisines": _blocs3.pm_voisines(db, idu),
        "anciennete_detention": _blocs3.anciennete_detention(db, idu),
        # SOURCES-FIX-1 (A1/A2/A3) — 3 contraintes qui touchent la parcelle et manquaient à la fiche :
        # zone EnR interdite hors toiture (APER) + mesures compensatoires (§Risques), SCOT (§Urbanisme).
        # Mêmes couches que la carte (spatial_layers), intersection LIVE, même libellé.
        "enr_exclue_toiture": _blocs3.enr_exclue_toiture(db, idu),
        "mesures_compensatoires": _blocs3.mesures_compensatoires(db, idu),
        "scot": _blocs3.scot(db, idu),
    }


_SOLS_SQL = text("""
SELECT sl.subtype, coalesce(sl.attrs->>'statut', '') AS statut, sl.name,
       sl.attrs->>'identifiant_ssp' AS identifiant_ssp,
       sl.attrs->>'fiche_risque' AS fiche_risque,
       ST_Area(ST_Intersection(p.geom_2975, sl.geom_2975))
         / NULLIF(ST_Area(p.geom_2975), 0) AS part,
       ST_Distance(p.geom_2975, sl.geom_2975) AS dist
FROM parcels p
JOIN spatial_layers sl
  ON sl.kind = 'sol_pollue' AND ST_DWithin(p.geom_2975, sl.geom_2975, 100)
WHERE p.idu = :idu
ORDER BY ST_Distance(p.geom_2975, sl.geom_2975)
""")


def _table_presente(db: Session, table: str) -> bool:
    """SOURCES-1 lot 6 — existence de table SANS exception : un try/except + rollback au
    milieu d'une requête détruirait les fixtures non committées (tests) et l'état de la
    transaction — on interroge information_schema, jamais l'erreur."""
    return bool(db.execute(text(
        "SELECT 1 FROM information_schema.tables WHERE table_name = :t"),
        {"t": table}).first())


def _filiation_block(db: Session, idu: str) -> dict | None:
    """SOURCES-1 lot 6 — passe-plat de la filiation DFI (ingestion/dfi.py). Table absente
    (source non ingérée) → None, jamais un 500."""
    if not _table_presente(db, "dfi_filiation"):
        return None
    from ..ingestion.dfi import filiation_parcelle
    return filiation_parcelle(db, idu)


def _iris_quartier_block(db: Session, idu: str) -> dict | None:
    """SOURCES-1 lot 6 — le quartier INSEE (IRIS) de la parcelle (ingestion/iris_rp.py)."""
    if not _table_presente(db, "iris_rp"):
        return None
    from ..ingestion.iris_rp import iris_de_parcelle, stats_iris
    code = iris_de_parcelle(db, idu)
    return stats_iris(db, code) if code else None


def _sols_block(db: Session, idu: str) -> dict | None:
    """SOURCES-1 lot 3 — l'état des sols de la parcelle (clé fiche `sols`, servie aux
    données `sis_classe` et `casias_statut` ; DOCS-COHERENCE-1 B5 : bundle `sols_parcelle` retiré).

    SIS : périmètre intersecté → obligations DITES (étude de sols au changement d'usage
    L556-2 CE, information écrite de l'acheteur/locataire L125-7 CE). CASIAS/instruction :
    le site le plus proche ≤ 100 m (même rayon que la cascade sol_pollue) — inventaire
    historique, pas une pollution avérée. None si le kind n'est pas ingéré."""
    present = db.execute(text(
        "SELECT EXISTS (SELECT 1 FROM spatial_layers WHERE kind = 'sol_pollue')")).scalar()
    if not present:
        return None
    rows = db.execute(_SOLS_SQL, {"idu": idu}).mappings().all()
    sis = None
    casias = None
    for r in rows:
        if r["subtype"] == "sis" and float(r["part"] or 0) > 0 and sis is None:
            sis = {"nom": r["name"], "part_pct": round(float(r["part"]) * 100, 1),
                   "identifiant_ssp": r["identifiant_ssp"], "fiche_risque": r["fiche_risque"]}
        elif r["subtype"] in ("casias", "instruction") and casias is None:
            d = float(r["dist"] or 0)
            casias = {"nom": r["name"], "subtype": r["subtype"],
                      "statut": r["statut"] or None, "distance_m": round(d),
                      "sur_place": d < 0.5, "fiche_risque": r["fiche_risque"]}
    return {"sis": sis, "sis_classe": "dans" if sis else "hors",
            "casias": casias,
            "casias_statut": ("sur_place" if casias and casias["sur_place"] else
                              "proche_100m" if casias else "hors")}


def _fibre_block(db: Session, idu: str) -> dict | None:
    """SOURCES-1 lot 5 — raccordabilité FttH (Arcep) de l'immeuble le plus proche. Passe-plat
    de arcep_fibre.fibre_parcelle ; None si table absente (source non ingérée)."""
    try:
        from ..ingestion.arcep_fibre import fibre_parcelle
        return fibre_parcelle(db, idu)
    except Exception:  # noqa: BLE001 — table absente = source non ingérée, jamais un 500
        db.rollback()
        return None


#: SOURCES-2 lot 2 — état DPU des communes SANS périmètre au GPU (mesuré 13/09/2026 : seuls
#: Saint-Denis 41, Saint-Paul 158, Sainte-Marie 1 et Le Tampon 2 publient — PAS Saint-Pierre ni
#: Saint-Benoît, contrairement au rapport producteurs). L'absence au GPU n'est JAMAIS une
#: absence de droit : l'EPF Réunion est délégataire du droit de préemption pour plus de 80 %
#: des communes (Cour des comptes, rapport EPFR). Institutions DOCUMENTÉES hors GPU :
_DPU_HORS_GPU: dict[str, str] = {
    "Saint-Pierre": ("DPU institué, périmètre non publié au GPU — délégataire EPF Réunion "
                     "(convention n°16 24 01, délib. 35/1689-1690 du CM du 21/10/2024, simple + "
                     "renforcé) ; périmètre consultable en mairie (saintpierre.re)"),
    # Saint-Benoît RETIRÉ (COUVERTURE-24, décision Vic 01/12/2026) : la « délib. DEL 079 09 2022 » citée
    # ici n'a pas été retrouvée avec son URL (dossier public « SUITE DEL/30 sept 22 » de saint-benoit.re :
    # DEL 075 en ligne, DEL 079 → 404 ; GPU : seule la délib. 078-10-2015 visant le PLU de 2006). Sans
    # texte, la commune reçoit la phrase du registre (« non vérifié pour cette commune — à confirmer en
    # mairie »), comme toute commune sans périmètre publié.
    "Saint-Philippe": ("commune au RNU (aucun document d'urbanisme au GPU, zonage quasi absent "
                       "— le drapeau GPU is_rnu=False n'est corroboré par aucun document) : "
                       "pas de DPU possible sans PLU/POS/carte communale"),
}
#: COUVERTURE-24 (décision Vic 01/12/2026) — plus de « un DPU s'applique très probablement en zones U/AU
#: (… plus de 80 % des communes) » : une probabilité n'est pas un texte. Sans périmètre publié ni texte
#: par zones : la phrase du registre de couverture, rien de plus.
_DPU_NON_PUBLIE_DEFAUT = "périmètre du DPU non publié au Géoportail de l'urbanisme"

#: SOURCES-2 lot 2 — procédures d'évolution des PLU EN COURS, servies sur TOUTES les parcelles
#: de la commune. Saint-Leu : révision générale, enquête publique du 1er septembre au
#: 9 octobre 2026 (arrêté municipal n°579/2026/DAD, avis MRAe du 12/03/2026) ; le PLU actuel
#: (~17 ans) reste opposable jusqu'à l'approbation. Le document de Saint-Leu est ABSENT du GPU
#: (0 zone-urba DU_97413, vérifié 13/09/2026) : la sentinelle guette son APPARITION au GPU.
_PLU_PROCEDURES: dict[str, dict] = {
    "Saint-Leu": {
        "etat": "revision_en_cours",
        "detail": "PLU en révision — enquête publique menée en 2026 (arrêté n°579/2026/DAD) ; "  # CHASSE-FIX-1 (C36) : plus de date-butoir figée qui périme
                  "le PLU actuel reste opposable jusqu'à l'approbation (visée fin 2026/T1 2027)",
        "lien": "https://www.registre-numerique.fr/revision-plu-stleu",
    },
}


# AU VOL (repli) — expression historique. VITESSE-FIX-1 lot B : conservée telle quelle comme REPLI
# quand la table matérialisée est absente/périmée (fraîcheur désalignée) → jamais de surface périmée.
_DISPOSITIFS_SQL = text("""
SELECT sl.kind, sl.subtype, coalesce(sl.attrs->>'libelle', sl.name) AS libelle,
       sl.attrs->>'txt' AS er_txt,
       sl.attrs->>'nomsuplitt' AS nomsuplitt, sl.attrs->>'zone' AS peb_zone,
       sl.attrs->>'etiquette' AS etiquette,
       ds.source_millesime, ds.source_horizon_at,
       COALESCE(ds.last_sync_at, ds.updated_at)::date AS ingere_le,
       ST_Area(ST_Intersection(p.geom_2975, sl.geom_2975))
         / NULLIF(ST_Area(p.geom_2975), 0) AS part
FROM parcels p
JOIN spatial_layers sl
  ON ST_Intersects(p.geom_2975, sl.geom_2975)
 AND (sl.kind IN ('dpu', 'peb', 'sup')
      OR (sl.kind = 'plu_gpu_prescription' AND sl.subtype IN ('01', '05')))
LEFT JOIN data_sources ds ON ds.id = sl.data_source_id
WHERE p.idu = :idu
""")
# MATÉRIALISÉ (VITESSE-FIX-1 lot B) — mêmes colonnes, mêmes valeurs : `area_m2` rangé =
# `ST_Area(ST_Intersection(p, sl))` (numérateur EXACT), attrs lus FRAIS par PK sur spatial_layers.
# `part` = area_m2 / ST_Area(parcelle) (parcelle seule, peu coûteux). Prédicat de kind IDENTIQUE.
_DISPOSITIFS_SQL_MAT = text("""
SELECT sl.kind, sl.subtype, coalesce(sl.attrs->>'libelle', sl.name) AS libelle,
       sl.attrs->>'txt' AS er_txt,
       sl.attrs->>'nomsuplitt' AS nomsuplitt, sl.attrs->>'zone' AS peb_zone,
       sl.attrs->>'etiquette' AS etiquette,
       ds.source_millesime, ds.source_horizon_at,
       COALESCE(ds.last_sync_at, ds.updated_at)::date AS ingere_le,
       pci.area_m2 / NULLIF(ST_Area(p.geom_2975), 0) AS part
FROM parcels p
JOIN parcel_couche_intersection pci
  ON pci.parcel_id = p.id
 AND (pci.kind IN ('dpu', 'peb', 'sup')
      OR (pci.kind = 'plu_gpu_prescription' AND pci.subtype IN ('01', '05')))
JOIN spatial_layers sl ON sl.id = pci.layer_id
LEFT JOIN data_sources ds ON ds.id = sl.data_source_id
WHERE p.idu = :idu
""")


def _reformuler_lignes_surface(lines: list[dict], mesures: dict) -> list[dict]:
    """FICHE-20-FIX-1 C12 — la ligne de cascade `surface` (« Surface utile 626 m² », aire du plan) est
    servie avec les deux mesures nommées (faits_parcelle.texte_surface) ; les autres lignes : inchangées."""
    from ..faits_parcelle import texte_surface
    t = texte_surface(mesures)
    if not t:
        return lines
    return [({**l, "detail": t} if l.get("layer") == "surface" else l) for l in lines]


def _epf_fiche(db: Session, idu: str) -> dict | None:
    """EPF-1 (étape 3) — ligne « Foncier EPF » de la fiche parcelle. Trois cas, rien d'autre :
      A. propriétaire ACTUEL = EPF (SIREN 444704977, via la règle unique du propriétaire servi) →
         « Propriété de l'EPF Réunion », source DGFiP + millésime ; si rattachée à une fiche 2021,
         ajoute année d'acquisition / destination / programme / repreneur prévu + « fiche EPF de 2021 » ;
      B. parcelle d'une fiche EPF qui N'appartient PLUS à l'EPF → « Ancien portage EPF », année
         d'acquisition, année de rétrocession (si la fiche la donne), destination, et le propriétaire
         ACTUEL tel que la donnée de propriété le donne ;
      C. indéterminé / non rattaché / anomalie (fiche « rétrocédé » mais encore EPF) → AUCUNE ligne.
    La propriété actuelle n'est JAMAIS copiée (lecture directe), pour suivre les prochains millésimes."""
    if not db.execute(text("SELECT to_regclass('epf_portages')")).scalar():
        return None   # table pas encore chargée sur ce serveur : aucune ligne, jamais une 500
    # CORRECTION-1 — le propriétaire ACTUEL passe par la règle UNIQUE du propriétaire servi
    # (proprietaire_servi.proprietaire_parcelle) : aucune lecture directe du nom du titulaire DGFiP.
    from ..proprietaire_servi import STATUT_INCONNU, proprietaire_parcelle
    pp = proprietaire_parcelle(db, idu)
    prop = pp.get("proprietaire_pm")   # titulaire de famille « propriété »
    owned_epf = bool(prop and prop.get("siren") == "444704977")    # EPF Réunion (EPIC)
    if prop is None and pp.get("statut") == STATUT_INCONNU:
        # Base sans le droit du titulaire (`droit_code` absent, cas de la prod au 14/12/2026) : le
        # propriétaire ne peut pas être établi, mais le titulaire principal l'est. EPF titulaire
        # principal → propriété de l'EPF (mêmes règles que la vue v_foncier_epf tolérante ; vérifié le
        # 13/12/2026 : les 847 titulaires EPF de la prod sont tous de droit « propriété » au fichier
        # 2026). Sans cela, une parcelle encore détenue par l'EPF était dite « Ancien portage EPF ».
        principal = pp.get("titulaire_principal") or {}
        owned_epf = principal.get("siren") == "444704977"
    # Millésime DGFiP servi (année ; pas de nom de titulaire lu) — affichage court « 2026 », inchangé.
    dgfip_mill = db.execute(text("SELECT max(millesime) FROM parcelle_personne_morale")).scalar()
    fiche = db.execute(text(
        "SELECT statut_fiche, annee_acquisition, annee_retrocession, destination, programme, "
        "       repreneur, avancement "
        "FROM epf_portages WHERE idu = :idu "
        "ORDER BY (statut_fiche = 'en_portage') DESC, annee_acquisition DESC NULLS LAST LIMIT 1"),
        {"idu": idu}).mappings().first()
    # C — anomalie : fiche « rétrocédé » mais encore propriété EPF (ex. La Plaine 97406000AK0079) → rien.
    if fiche and fiche["statut_fiche"] == "retrocede" and owned_epf:
        return None
    if owned_epf:   # A
        out = {"cas": "A", "statut": "Propriété de l'EPF Réunion",
               "source": "DGFiP — parcelles des personnes morales", "millesime": dgfip_mill,
               "fiche_epf": bool(fiche)}
        if fiche:
            # Deux sources (comme le cas B) : la fiche EPF 2021 pour acquisition/destination/repreneur,
            # DGFiP (source/millesime ci-dessus) pour la propriété actuelle.
            out.update({"mention": "fiche EPF de 2021",
                        "fiche_source": "EPF Réunion, fiches d'acquisitions", "fiche_millesime": "2021",
                        "annee_acquisition": fiche["annee_acquisition"],
                        "destination": fiche["destination"], "programme": fiche["programme"],
                        "repreneur": fiche["repreneur"], "avancement": fiche["avancement"]})
        return out
    if fiche:   # B — fiche EPF, n'appartient plus à l'EPF
        return {"cas": "B", "statut": "Ancien portage EPF",
                "source": "EPF Réunion, fiches d'acquisitions", "millesime": "2021",
                "annee_acquisition": fiche["annee_acquisition"],
                "annee_retrocession": fiche["annee_retrocession"],
                "destination": fiche["destination"],
                "proprietaire_actuel": prop["denomination"] if prop else None,
                "proprietaire_actuel_source": ("DGFiP — parcelles des personnes morales"
                                               if prop else None),
                "proprietaire_actuel_millesime": dgfip_mill if prop else None}
    return None   # C — non concerné / non rattaché


def _dispositifs_block(db: Session, idu: str) -> dict | None:
    """SOURCES-1 lot 1 — « Dispositifs et périmètres » du droit des sols, à la parcelle.

    ER (part de parcelle, seuil cascade 50 %), EBC (part, seuil 80 %, part soustraite de
    l'assiette du potentiel), DPU (simple/renforcé — « non déterminée — non publié par la
    commune » si la commune n'a rien au GPU), zone PEB (A/B/C/D — couverture partielle dite),
    SUP par catégorie. Intersections LIVE des couches servies (registre `dispositifs_parcelle`),
    mêmes familles/typepsc que la cascade. None si aucune des couches n'est ingérée."""
    # VITESSE-FIX-1 lot B — table matérialisée si FRAÎCHE (version sources alignée), sinon calcul au vol.
    # VITESSE-FICHE-2 — la clé de fraîcheur (`serv_version` : `max(created_at) || count(*)` sur
    # spatial_layers + compte/max(id) parcels) est une CONSTANTE du jeu de données recalculée à chaque
    # fiche (~35-80 ms, 2 agrégats). Mémorisée en process (TTL 60 s) : le choix table-matérialisée/vol
    # est IDENTIQUE tant que les sources ne bougent pas (un rebuild de la dérivée est espacé de ≫ 60 s).
    from ..couche_intersection import fraiche as _inter_fraiche
    _sql = _DISPOSITIFS_SQL_MAT if _mem_cached(("inter-fraiche",), 60.0,
                                               lambda: _inter_fraiche(db)) else _DISPOSITIFS_SQL
    rows = db.execute(_sql, {"idu": idu}).mappings().all()
    kinds_presents = {k for (k,) in db.execute(text(
        "SELECT DISTINCT kind FROM spatial_layers "
        "WHERE kind IN ('dpu', 'peb', 'sup', 'plu_gpu_prescription')")).all()}
    if not kinds_presents:
        return None
    er: list[dict] = []
    ebc: list[dict] = []
    sup: list[dict] = []
    dpu: dict | None = None
    peb: dict | None = None
    for r in rows:
        part = round(float(r["part"] or 0.0) * 100, 1)
        if r["kind"] == "plu_gpu_prescription":
            from .servitudes import SEUIL_ER_PART_PCT   # FICHE-20-FIX-1 A3 — seuil unique
            if part < SEUIL_ER_PART_PCT:
                continue
            if r["subtype"] == "05":
                # COCORICO-3 lot 2 — le NUMÉRO d'ER (attrs->txt) servi, le libellé composé, l'objet
                # manquant DIT (lien PLU côté front). `commune` sert à ouvrir l'Annuaire PLU.
                from ..emplacement_reserve import afficher as _er_afficher
                vue = _er_afficher(r["libelle"], r["er_txt"])
                er.append({"libelle": vue["libelle"], "part_pct": part,
                           "numero": vue["numero"], "objet_absent": vue["objet_absent"]})
            else:
                ebc.append({"libelle": r["libelle"], "part_pct": part})
        elif r["kind"] == "dpu":
            renforce = (r["subtype"] == "dpu_renforce")
            if dpu is None or renforce:
                dpu = {"statut": "renforce" if renforce else "simple", "libelle": r["libelle"],
                       # COUVERTURE-24 — périmètre établi d'après un TEXTE (annexes du PLU / délibération) :
                       # sa base est dite (« d'après les annexes du PLU approuvé le 02/10/2018 »).
                       "base": r.get("etiquette")}
        elif r["kind"] == "peb":
            z = (r["peb_zone"] or (r["subtype"] or "").upper())
            # zone la plus contraignante si multi-zones (A < B < C < D)
            if peb is None or z < peb["zone"]:
                peb = {"zone": z, "libelle": r["libelle"], "part_pct": part}
        elif r["kind"] == "sup":
            # RETOUCHES-1 point 7 — libellé daté nommé selon sa provenance : « millésime <X> » si
            # publié en amont (data_sources.source_millesime), sinon « ingéré le JJ/MM/AAAA » (repli).
            from ..millesime_source import libelle_date_source as _date_source
            _m = _date_source(r["source_millesime"], source_horizon_at=r["source_horizon_at"],
                              ingere_le=r["ingere_le"])
            sup.append({"categorie": (r["subtype"] or "?").upper(),
                        "libelle": r["nomsuplitt"] or r["libelle"], "part_pct": part, "millesime": _m})
    # DPU : distinguer « hors périmètre publié » de « commune non publiée » (règle 3 du mandat).
    # SOURCES-2 lot 2 — JAMAIS « pas de DPU » : quand rien n'est au GPU, l'état par commune
    # dit ce qui est PROUVÉ (institution documentée, délégataire, RNU) — cf. _DPU_HORS_GPU.
    commune = db.execute(text(
        "SELECT commune FROM parcels WHERE idu = :idu"), {"idu": idu}).scalar()
    dpu_etat: dict
    if dpu is not None:
        dpu_etat = {"etat": "servi", **dpu}
    else:
        # COUVERTURE-24 lot 1 — « hors périmètre » seulement si le registre prouve que le périmètre
        # du DPU SIMPLE est connu sur la commune (un périmètre RENFORCÉ seul ne le prouve pas : Le
        # Tampon, Sainte-Marie). Sinon : non vérifié pour cette commune — à confirmer en mairie.
        from .. import couverture
        _cv = couverture
        if couverture.couvre(db, "dpu", commune):
            dpu_etat = {"etat": "hors"}
        elif commune in _cv.communes_rnu():
            dpu_etat = {"etat": "non_determinee",
                        "detail": _DPU_HORS_GPU.get(commune or "", _cv.PHRASE_NON_VERIFIE)}
        elif bool(db.execute(text(
                "SELECT 1 FROM spatial_layers WHERE kind = 'dpu' AND subtype = 'dpu_renforce' "
                "AND commune = :c LIMIT 1"), {"c": commune}).first()):
            dpu_etat = {"etat": "non_determinee",
                        "detail": ("DPU renforcé publié sur une partie de la commune ; périmètre du DPU "
                                   f"simple non publié — {_cv.PHRASE_NON_VERIFIE}")}
        else:
            dpu_etat = {"etat": "non_determinee",
                        "detail": (f"{_cv.PHRASE_NON_VERIFIE} ("
                                   + _DPU_HORS_GPU.get(commune or "", _DPU_NON_PUBLIE_DEFAUT) + ")")}
            # (Le Port n'arrive jamais ici : son périmètre est servi d'après les annexes du PLU.)
    er.sort(key=lambda x: -x["part_pct"])
    ebc.sort(key=lambda x: -x["part_pct"])
    sup.sort(key=lambda x: (x["categorie"], -x["part_pct"]))
    # dédoublonnage SUP (une assiette peut être subdivisée en plusieurs entités)
    sup_vus: set[tuple] = set()
    sup = [s for s in sup
           if (cle := (s["categorie"], s["libelle"])) not in sup_vus and not sup_vus.add(cle)]
    # CHASSE-FIX-1 (C23) — même honnêteté que le DPU pour les SUP : une liste vide ne dit
    # « aucune » QUE si la commune a des assiettes publiées ; sinon l'état « non couvert »
    # est servi (l'absence de donnée n'est pas une absence de servitude).
    sup_etat = "servi" if sup else (
        "hors" if db.execute(text(
            "SELECT 1 FROM spatial_layers WHERE kind = 'sup' AND commune = :c LIMIT 1"),
            {"c": commune}).first() else "non_couvert")
    from .. import couverture as _cv2
    from .. import preemption_safer as _safer
    # COUVERTURE-24 lot 3 — les AUTRES droits de préemption (ZAD, ENS du Département, Conservatoire du
    # littoral, SAFER) : intersections live ; chaque ligne porte sa base (texte, date). Rien n'est dit
    # quand la couche est absente (pas d'absence affirmée).
    _pre_lib = {"zad": "Zone d'aménagement différé (ZAD)",
                "ens_preemption": "Zone de préemption ENS (Département)",
                "cdl_intervention": "Périmètre d'intervention du Conservatoire du littoral",
                "safer_preemption": _safer.LIBELLE}
    preemption_autres = []
    try:
        with db.begin_nested():
            for _r in db.execute(text(
                    "SELECT s.kind, s.name, s.attrs, round((ST_Area(ST_Intersection(s.geom_2975, p.geom_2975)) "
                    "/ NULLIF(ST_Area(p.geom_2975), 0))::numeric * 100, 1) AS part "
                    "FROM parcels p JOIN spatial_layers s ON s.kind IN ('zad', 'ens_preemption', "
                    "'cdl_intervention', 'safer_preemption') AND ST_Intersects(s.geom_2975, p.geom_2975) "
                    "WHERE p.idu = :idu"), {"idu": idu}).mappings():
                _a = _r["attrs"] or {}
                if float(_r["part"] or 0) < 0.1:
                    continue
                preemption_autres.append({
                    "type": _r["kind"], "libelle": _pre_lib[_r["kind"]], "nom": _r["name"],
                    "part_pct": float(_r["part"] or 0),
                    "detail": _a.get("base_legale") or _a.get("citation") or _a.get("source"),
                    "reserve": _safer.RESERVE if _r["kind"] == "safer_preemption" else None,
                    "etat": "servi",
                    "date": _a.get("datvalid") or _a.get("deliberation_date")})
    except Exception:  # noqa: BLE001 — jamais une 500 sur la fiche
        preemption_autres = []
    # une ligne par (type, nom) ; les zones de même libellé sont DISJOINTES (zones A et N du PLU pour la
    # SAFER, constaté à l'écran sur AT2092 : A 79 % + N 21 % affichait 79,3 %) → parts ADDITIONNÉES.
    _par_cle: dict = {}
    for x in preemption_autres:
        k = (x["type"], x["nom"])
        if k in _par_cle:
            _par_cle[k]["part_pct"] = min(100.0, round(_par_cle[k]["part_pct"] + x["part_pct"], 1))
        else:
            _par_cle[k] = dict(x)
    preemption_autres = sorted(_par_cle.values(), key=lambda x: -x["part_pct"])
    # SAFER : la règle lit le zonage A/N du PLU — commune où elle n'est pas couverte (RNU : Saint-Philippe,
    # ou couche non chargée) ⇒ « non vérifié », jamais un silence qui vaudrait « pas de préemption ».
    try:
        if not _cv2.couvre(db, "safer_preemption", commune):
            preemption_autres.append({
                "type": "safer_preemption", "libelle": _safer.LIBELLE_COURT, "nom": None, "part_pct": None,
                "detail": _cv2.phrase("safer_preemption"), "reserve": None, "etat": "non_verifie",
                "date": None})
    except Exception:  # noqa: BLE001
        pass
    # PROD-URGENT-1206 — couche VIDE en base (jamais chargée sur ce serveur) : « donnée indisponible »,
    # jamais un silence qui vaudrait « hors périmètre » (cas prod 06/12/2026 : 0 ligne pour les 4 kinds).
    try:
        with db.begin_nested():
            _vides = [k for k in ("zad", "ens_preemption", "cdl_intervention")
                      if not db.execute(text("SELECT 1 FROM spatial_layers WHERE kind = :k LIMIT 1"),
                                        {"k": k}).first()]
        for _k in _vides:
            preemption_autres.append({
                "type": _k, "libelle": _pre_lib[_k], "nom": None, "part_pct": None,
                "detail": f"{_pre_lib[_k]} : donnée indisponible", "reserve": None, "etat": "non_verifie",
                "indisponible": True, "date": None})
    except Exception:  # noqa: BLE001
        pass
    return {
        "preemption_autres": preemption_autres or None,
        "er": er or None,
        "ebc": ebc or None,
        # COUVERTURE-24 lot 1 — l'ABSENCE d'ER/EBC ne vaut que si la commune a publié ses prescriptions
        # (registre) ; commune au RNU : sans objet (pas de PLU).
        "prescriptions": _cv2.etat_prescriptions(db, commune),
        "dpu": dpu_etat,
        "sup_etat": sup_etat,
        "sup_note": ("SUP : non couvert par la source sur cette commune (assiettes GPU)."
                     if sup_etat == "non_couvert" else None),
        "plu_procedure": _PLU_PROCEDURES.get(commune or ""),
        "peb": ({"zone": peb["zone"], "part_pct": peb["part_pct"], "libelle": peb["libelle"]}
                if peb else
                ({"zone": "hors",
                  "detail": "Roland-Garros (annexes GPU) et Pierrefonds (DGAC/STAC, arrêté du "
                            "29/03/2017) tous deux servis"}
                 if "peb" in kinds_presents else
                 {"zone": "non_determinee", "detail": "PEB non ingéré"})),
        "sup": sup or None,
        "epf": _epf_fiche(db, idu),   # EPF-1 — ligne « Foncier EPF » (A/B), None pour C
    }


_RADAR_STATUT_LIBELLE = {
    "active": "en cours", "en_vente_longue": "en cours (longue)",
    "retiree": "retirée", "retiree_sans_vente": "retirée (sans vente)",
    "vendue": "vendue",
}


def _radar_annonces_block(db: Session, idu: str) -> dict | None:
    """FICHE-1 lot 6 — annonces Radar VALIDÉES rattachées à la parcelle (RADAR P3 : validées seules).

    Chaque annonce : date, prix demandé, type, statut lisible, lien vers la fiche annonce (interne).
    Pour une annonce EN COURS avec une mutation DVF sur la parcelle : l'écart prix demandé vs prix
    acté (concept `ecart_demande_acte_pct`, ici à la maille parcelle). None si aucune annonce."""
    rows = db.execute(text(
        "SELECT b.bien_id, b.statut, b.rattachement_niveau, "
        "       COALESCE(b.date_publication, b.date_premiere_saisie) AS date_annonce, "
        "       f.prix, f.prix_m2, f.type_bien, f.surface_hab, b.vendue_valeur, b.vendue_le, b.retiree_le, "
        "       a.portail, a.url_sortante "
        "FROM pige_biens b JOIN pige_faits f ON f.bien_id = b.bien_id "
        "LEFT JOIN LATERAL (SELECT portail, url_sortante FROM pige_annonces WHERE bien_id = b.bien_id "
        "                   ORDER BY date_saisie DESC LIMIT 1) a ON true "
        "WHERE b.idu = :idu AND f.valide_at IS NOT NULL "
        "ORDER BY COALESCE(b.date_publication, b.date_premiere_saisie) DESC NULLS LAST"),
        {"idu": idu}).mappings().all()
    if not rows:
        return None
    # prix acté de référence : dernière mutation DVF de la parcelle (Sourcé), pour l'écart.
    dvf = db.execute(text(
        "SELECT valeur, prix_m2_bati, date_mutation FROM v_parcel_dvf_last WHERE idu = :i"),
        {"i": idu}).mappings().first()
    liste: list[dict] = []
    for r in rows:
        en_cours = r["statut"] in ("active", "en_vente_longue")
        ecart_pct = None
        if en_cours and dvf and r["prix"]:
            # écart sur €/m² si disponible des deux côtés (plus comparable), sinon sur le prix total.
            if r["prix_m2"] and dvf["prix_m2_bati"]:
                dem, act = float(r["prix_m2"]), float(dvf["prix_m2_bati"])
            elif dvf["valeur"]:
                dem, act = float(r["prix"]), float(dvf["valeur"])
            else:
                dem = act = None
            if act and act > 0:
                ecart_pct = round(100 * (dem - act) / act)
        liste.append({
            "bien_id": r["bien_id"],
            "date": r["date_annonce"].isoformat() if r["date_annonce"] else None,
            "prix_demande_eur": int(r["prix"]) if r["prix"] is not None else None,
            "type_bien": r["type_bien"],
            "statut": _RADAR_STATUT_LIBELLE.get(r["statut"], r["statut"]),
            "en_cours": en_cours,
            "portail": r["portail"],
            "url_sortante": r["url_sortante"],
            "ecart_demande_acte_pct": ecart_pct,     # None si pas d'annonce en cours + DVF
        })
    return {"n": len(liste), "liste": liste,
            "dvf_date": dvf["date_mutation"].isoformat() if dvf and dvf["date_mutation"] else None}


def _taxe_amenagement_block(db: Session, idu: str, parcel_id: int) -> dict | None:
    """RECETTE-8 W2 — la taxe d'aménagement se paie, en droit, sur la surface de plancher CRÉÉE
    par un PROJET (art. L331 c. urb.). Sur la fiche et le Dossier, aucun projet n'est saisi : LABUSE
    ne connaît pas cette surface et ne l'invente pas. Ce bloc ne sert donc QUE le taux communal
    (public, daté) et la part départementale de droit, pour dire sur quoi la taxe se calculera —
    JAMAIS un montant en euros ni une assiette prise sur un scénario que personne n'a choisi (avant
    RECETTE-8 il imprimait « 22 469 € pour 458 m² de table rase », W1). Le MONTANT n'est chiffré
    qu'au Financier, sur la SDP du projet saisi (`exports.builder._financier_contexte`).
    Taux communal PUBLIC (`taxe_amenagement_taux`) si connu, sinon « non renseigné » (CIRCUIT-3 6.2).
    None si la commune est inconnue (pas d'IDU)."""
    if not idu or len(idu) < 5:
        return None
    from .. import taxe_amenagement as _tax
    # TAXE-FIX-1 point 3 — résolution PAR PARCELLE (secteur à taux majoré prioritaire).
    pub = _tax.taux_parcelle(db, idu)
    # calculer(surface=0) ne chiffre aucune part surface : on n'en lit QUE les taux + le message.
    res = _tax.calculer(
        surface_taxable_m2=0.0,
        taux_communal_public_pct=(pub["part_communale_pct"] if pub else None),
        taux_communal_public_source=(pub["source"] if pub else None),
        taux_communal_public_millesime=(pub["millesime"] if pub else None),
        taux_communal_public_delib_date=(pub["delib_date"] if pub else None),
        taux_communal_public_perime=(pub["perime"] if pub else None),
        taux_communal_secteur_majore=bool(pub and pub.get("secteur_majore")),
    )
    return {
        # projet_saisi=False : ce bloc ne porte JAMAIS de montant sur la fiche/le Dossier.
        "projet_saisi": False,
        "total_eur": None,
        "taux_communal_pct": res["taux_communal_pct"],
        "taux_communal_source": res["taux_communal_source"],      # 'public' | None
        # TAXE-AMÉNAGEMENT-1 lot C — millésime + fraîcheur du taux public.
        "taux_communal_millesime": res["taux_communal_millesime"],
        "taux_communal_perime": res["taux_communal_perime"],
        # TAXE-FIX-1 point 3 — le taux servi vient-il d'un secteur à taux majoré ?
        "taux_communal_secteur_majore": res["taux_communal_secteur_majore"],
        "taux_departemental_pct": res["taux_departemental_pct"],
        "taux_departemental_confirme": res["part_departementale_confirmee"],
        "taux_communal_manquant": res["taux_communal_manquant"],
        "message_taux_communal": res["message_taux_communal"],
        "annee": res["annee"], "source": res["source"], "url": res["url"],
    }


_ALEA_NIVEAU_RANG = {"tres_fort": 4, "tres_eleve": 4, "fort": 3, "eleve": 3,
                     "moyen": 2, "faible": 1, "negligeable": 0}


def _alea_nature(detail: str) -> str:
    """Nature lisible de l'aléa, lue sur le libellé déjà arbitré (jamais un recalcul géométrique)."""
    d = (detail or "").lower()
    if d.startswith("ppr"):
        return "PPR — zonage réglementaire"
    if "inondation" in d:
        return "Inondation"
    if "mouvement de terrain" in d:
        return "Mouvement de terrain"
    if "submersion" in d or "houle" in d or "recul du trait" in d or "littoral" in d:
        return "Submersion marine / littoral"
    if "incendie" in d or "feu de for" in d:
        return "Feux de forêt"
    return "Aléa naturel"


def _ppr_reference_commune(db: Session, insee: str) -> list[dict] | None:
    """Référence RÉGLEMENTAIRE de commune : l'arrêté d'approbation du PPR (document + date), par
    type de document, le plus récent. Ce n'est PAS une décision d'aléa (celle-ci vient de la
    cascade servie — M73) : seulement la citation de l'arrêté communal, adossée à l'aléa déjà
    retenu (esprit CIRCUIT-4 « chaque calcul adossé à sa référence »)."""
    rows = db.execute(text(
        "SELECT attrs->>'document' AS document, max(attrs->>'approbation') AS approbation "
        "FROM spatial_layers WHERE kind = 'ppr' AND attrs->>'code_insee' = :i "
        "AND attrs->>'approbation' IS NOT NULL GROUP BY attrs->>'document' ORDER BY 1"),
        {"i": insee}).mappings().all()
    return [{"document": r["document"], "approbation": r["approbation"]} for r in rows] or None


def _ppr_documents_couvrant(db: Session, idu: str) -> set[str]:
    """CHIRURGICAL-FIX-1 (LOT J pt3f) — les documents PPR qui COUVRENT réellement la parcelle (leur zonage
    l'intersecte), à distinguer de ceux qui EXISTENT seulement dans la commune (AM0838 : seul le PPR 2016
    la touche ; le PPRL 2017 existe dans la commune mais ne la couvre pas). Repli : set vide (jamais un crash)."""
    try:
        rows = db.execute(text(
            "WITH p AS (SELECT geom_2975 g FROM parcels WHERE idu = :idu) "
            "SELECT DISTINCT sl.attrs->>'document' AS document FROM spatial_layers sl CROSS JOIN p "
            "WHERE sl.kind = 'ppr' AND sl.geom_2975 IS NOT NULL AND ST_Intersects(sl.geom_2975, p.g) "
            "AND sl.attrs->>'document' IS NOT NULL"), {"idu": idu}).scalars().all()
        return {r for r in rows if r}
    except Exception:  # noqa: BLE001
        return set()


def _aleas_block(db: Session, idu: str, lines: list[dict] | None = None) -> dict | None:
    """PIEGES-RISQUES-2 (Lot C) — la LISTE des aléas de la fiche §Pièges & risques lit désormais la MÊME
    fonction que l'outil (`servitudes.aleas_parcelle`, couches `spatial_layers` EN DIRECT) au lieu de la
    cascade servie : l'outil et la fiche ne divergent plus (mêmes libellés, mêmes %, même source/millésime).
    La PRÉSENTATION est INCHANGÉE (le front consomme toujours `{n, liste:[{nature, niveau, part_pct,
    libelle, redhibitoire, source, millesime, ppr}]}`). Le paramètre `lines` (cascade) n'est plus lu — il
    reste dans la signature pour ne pas toucher l'appelant. Le « risque » chiffré éventuel de la cascade
    reste du scoring, hors de cette liste."""
    from .servitudes import aleas_parcelle
    from .. import couverture as _cv
    al = aleas_parcelle(db, idu)
    _commune_al = db.execute(text("SELECT commune FROM parcels WHERE idu = :i"), {"i": idu}).scalar()
    # COUVERTURE-24 lot 1 — familles d'aléas NON couvertes sur la commune : dites, jamais tues.
    _non_verif = [_cv.NOM_ALEA[k] for k in _cv.non_couvertes(db, _cv.LIGNE_FAMILLE["risques"], _commune_al)]
    if not al:
        return ({"n": 0, "n_hazards": 0, "liste": [], "non_verifie": _non_verif,
                 "non_verifie_phrase": _cv.PHRASE_NON_VERIFIE} if _non_verif else None)
    ppr_ref = _ppr_reference_commune(db, idu[:5])
    # CHIRURGICAL-FIX-1 (LOT J pt3f) — on distingue le plan qui COUVRE la parcelle (son zonage l'intersecte)
    # de celui qui EXISTE seulement dans la commune. On N'adosse à l'aléa PPR que le(s) document(s) couvrant(s)
    # (AM0838 : le PPR 2016, pas le PPRL 2017) ; les autres plans de la commune sont listés à part.
    _couvrants = _ppr_documents_couvrant(db, idu)
    ppr_couvre = [p for p in (ppr_ref or []) if p["document"] in _couvrants] or None
    ppr_commune_autres = ([p for p in ppr_ref if p["document"] not in _couvrants]
                          if ppr_ref else None) or None
    items: list[dict] = []
    for a in al:
        is_ppr = a["nature"].startswith("PPR")
        items.append({
            "nature": a["nature"],
            # PPR : le rouge/bleu est déjà dans `nature` → pas de « niveau » redondant ; aléas : le niveau.
            "niveau": None if is_ppr else a["niveau"],
            "libelle": a["libelle"],
            "part_pct": a["part_pct"],
            "redhibitoire": a["redhibitoire"],
            "source": a["source"],
            "millesime": a["millesime"],
            "ppr": ppr_couvre if is_ppr else None,
            "provenance_alea": a.get("provenance_alea"),
        })
    items.sort(key=lambda a: (not a["redhibitoire"],
                              -_ALEA_NIVEAU_RANG.get((a["niveau"] or "").lower(), 0)))
    # FRONT-CHIFFRES-2 (F01e) — SYNTHÈSE du niveau de risque des aléas, décidée ICI (le moteur qui
    # ordonne la sévérité), pas au front : « redhibitoire » si un aléa l'est, sinon « fort » si un
    # niveau est fort/élevé, sinon None. La tuile Risques lit `synthese` au lieu de refaire le test.
    def _est_fort(niveau: str | None) -> bool:
        n = (niveau or "").lower()
        return "fort" in n or "élev" in n or "elev" in n
    synthese = ("redhibitoire" if any(a["redhibitoire"] for a in items)
                else "fort" if any(_est_fort(a["niveau"]) for a in items)
                else None)
    # NU-3-J#4 / NU-G-014 — `n_hazards` = nombre de familles d'aléas DISTINCTES (fusion PPR + aléa +
    # niveaux multiples d'un même aléa), le MÊME compteur que l'outil « Estimer » et le PDF
    # (`distinct_hazards`). `n` (= nb de lignes, décomposition par niveau conservée pour le détail NU-A-007)
    # reste servi pour la liste ; la tuile « Aléas » affiche `n_hazards` pour ne plus diverger d'Estimer.
    from ..pige.api import distinct_hazards as _distinct_hazards
    return {"n": len(items), "n_hazards": len(_distinct_hazards(items)),
            "liste": items, "synthese": synthese,
            # LOT J pt3f — plans de prévention présents dans la commune mais qui NE COUVRENT PAS la parcelle.
            "ppr_commune_autres": ppr_commune_autres,
            # COUVERTURE-24 lot 1 — familles d'aléas non couvertes sur la commune (registre).
            "non_verifie": _non_verif, "non_verifie_phrase": _cv.PHRASE_NON_VERIFIE}


def _dpe_connu_block(db: Session, idu: str) -> dict | None:
    """FICHE-1 lot 2 — DPE rattaché à la parcelle (passe-plat de `dpe_records`, jamais un calcul).

    Sert le PLUS RÉCENT (classe énergétique, classe GES, date, type de bâtiment) et le NOMBRE de
    DPE connus. C'est le dernier DPE du BÂTIMENT (rattachement adresse/BAN → parcelle), pas de la
    parcelle. None si aucun DPE ne se rattache — DONNEES-1 lot 2 : le front et le Dossier
    n'affichent alors AUCUNE ligne (plus de « non déterminée » : DPE non obligatoire en DROM,
    ~0,3 % de couverture). M71 B1 : info de fiche uniquement, jamais un signal de classement."""
    rows = db.execute(text(
        "SELECT etiquette_dpe, etiquette_ges, date_etablissement, type_batiment "
        "FROM dpe_records WHERE parcelle_idu = :i AND etiquette_dpe IS NOT NULL "
        "ORDER BY date_etablissement DESC NULLS LAST"), {"i": idu}).mappings().all()
    if not rows:
        return None
    top = rows[0]
    d = top["date_etablissement"]
    return {
        "etiquette": top["etiquette_dpe"],
        "etiquette_ges": top["etiquette_ges"],
        "date": d.isoformat() if d else None,
        "annee": d.year if d else None,
        "type_batiment": top["type_batiment"],
        "n": len(rows),                         # combien de DPE connus (le plus récent est servi)
        "source": "DPE ADEME",
    }


#: KELFONCIER-FIX-1 (Lot F) — libellés des dispositifs de commune ANCT (source unique commune_ort).
_ANCT_PROGRAMME_LIBELLE = {
    "pvd": "Petites Villes de Demain (PVD)",
    "acv": "Action Cœur de Ville (ACV)",
}


def _dispositif_commune_ort(db: Session, insee: str) -> dict | None:
    """KELFONCIER-FIX-1 (Lot F) — un dispositif de COMMUNE (PVD / ACV / ORT signée) pour la fiche §7,
    lu par la MÊME fonction que la fiche commune (`ingestion.ort.ort_commune`, table commune_ort,
    DGALN/ANCT). None si la commune n'est dans aucun programme (ni PVD/ACV, ni ORT signée) → aucune
    ligne. L'ORT signée porte en plus l'éligibilité Denormandie (déjà calculée par ort_commune)."""
    try:
        from ..ingestion.ort import ort_commune
        o = ort_commune(db, insee)
    except Exception:  # noqa: BLE001 — jamais de 500 sur la fiche
        return None
    if not o:
        return None
    statut = o.get("statut")
    prog = _ANCT_PROGRAMME_LIBELLE.get(statut)
    ort_signee = bool(o.get("ort_signee"))
    if not prog and not ort_signee:
        return None   # commune hors dispositif (statut 'autre'/'hors' sans ORT signée) → pas de ligne
    titre = prog or "Opération de Revitalisation de Territoire (ORT)"
    if prog and ort_signee:
        titre += " · ORT signée"
    parts = []
    if statut == "pvd":
        parts.append("La commune est lauréate du programme national « Petites Villes de Demain » "
                     "(ANCT) — ingénierie et crédits dédiés à la revitalisation des centres-bourgs.")
    elif statut == "acv":
        parts.append("La commune est engagée dans « Action Cœur de Ville » (ANCT) — revitalisation "
                     "du cœur de ville, financements ANAH/Banque des Territoires.")
    if ort_signee:
        parts.append("Convention ORT signée : " + str(o.get("denormandie")))
    else:
        parts.append(str(o.get("denormandie")))
    date_sig = o.get("date_signature")
    src = f"DGALN/ANCT — {o.get('millesime', 'table ORT')}"
    return {"libelle": titre + (f" (signée le {date_sig})" if date_sig else ""),
            "detail": " ".join(parts), "source": src}


def _territoire_fiscal_block(db: Session, idu: str) -> dict | None:
    from ..territoire_fiscal import attributs_commune, frr_position, frr_libelle_partie
    base = attributs_commune(db, idu[:5])
    # RECETTE-11 D3 — commune FRR « en partie » : on TRANCHE la position de LA parcelle (les Hauts,
    # couche frr), jamais « dépend de la localisation exacte » ; « non déterminé » si périmètre absent.
    if base and (base.get("frr") or {}).get("classement") == "partie":
        pos = frr_position(db, idu)
        base["frr"]["position"] = pos or "non_determine"
        base["frr"]["libelle"] = frr_libelle_partie(pos)
    # M134 — les PÉRIMÈTRES FINS qui touchent LA parcelle (ZFANG/FRR sont à la commune) : QPV
    # (dedans) ou, à défaut, la bande des 500 m (dérivée). En français, sourcés, jamais un sigle nu.
    qpv = db.execute(text(
        "SELECT sl.name FROM spatial_layers sl JOIN parcels p ON p.idu = :idu "
        "WHERE sl.kind = 'qpv' AND ST_Intersects(p.geom_2975, sl.geom_2975) LIMIT 1"),
        {"idu": idu}).scalar()
    tva = db.execute(text(
        "SELECT 1 FROM spatial_layers sl JOIN parcels p ON p.idu = :idu "
        "WHERE sl.kind = 'tva_primo' AND ST_Intersects(p.geom_2975, sl.geom_2975) LIMIT 1"),
        {"idu": idu}).first()
    anru = db.execute(text(
        "SELECT sl.name FROM spatial_layers sl JOIN parcels p ON p.idu = :idu "
        "WHERE sl.kind = 'anru' AND ST_Intersects(p.geom_2975, sl.geom_2975) LIMIT 1"),
        {"idu": idu}).scalar()
    # PISCINES-2 — PISCINE détectée SUR la parcelle depuis la source UNIQUE `piscines` (FLAIR ∪ CoSIA
    # dédoublonnées, statut `servie`), la MÊME que l'outil Piscines et la carte. Élément bâti IMPOSABLE
    # (taxe foncière ; à déclarer, art. 1406 CGI). Corrections « pas une piscine » exclues.
    # CORRECTION-3 LOT 1 — POINT UNIQUE `piscines_servies` (même source et même statut que l'outil
    # Piscines) : une piscine « à confirmer » de l'outil apparaît aussi sur la fiche, avec son statut.
    from .. import piscines_servies as _ps
    _pi = _ps.piscines_parcelle(db, idu)
    piscine = _pi["confirmees"]
    perimetres = []
    if piscine:
        perimetres.append({
            "libelle": f"Piscine détectée — {piscine} bassin{'s' if piscine > 1 else ''}",
            "detail": "Une piscine est un élément bâti IMPOSABLE : elle majore la taxe foncière et "
                      "doit être déclarée aux impôts dans les 90 jours de l'achèvement (art. 1406 CGI). "
                      "Source fusionnée FLAIR ∪ CoSIA (orthophoto 20 cm 2025) — à confirmer sur place.",
            "source": "Détection FLAIR ∪ CoSIA (IGN, 20 cm 2025)", "derive": True})
    elif _pi["a_confirmer"]:
        perimetres.append({
            "libelle": f"Piscine à confirmer — {_pi['a_confirmer']} détection{'s' if _pi['a_confirmer'] > 1 else ''}",
            "detail": "Détection de précision moyenne (30–60 % mesurés) : listée « à confirmer » dans l'outil "
                      "Piscines, non comptée comme piscine tant qu'elle n'est pas vérifiée sur place.",
            "source": "Détection FLAIR ∪ CoSIA (IGN, 20 cm 2025)", "derive": True, "statut": "a_confirmer"})
    if anru:
        perimetres.append({
            "libelle": "Renouvellement urbain — NPNRU / ANRU",
            "detail": f"La parcelle est dans le périmètre « {anru} » d'un programme national de "
                      "renouvellement urbain : opérations d'aménagement pilotées par l'ANRU, "
                      "maîtrise foncière publique active.",
            "source": "DEAL Réunion / ANCT", "derive": False})
    if qpv:
        perimetres.append({
            "libelle": "Quartier prioritaire — QPV",
            "detail": f"La parcelle est dans le quartier « {qpv} » : un logement neuf destiné à "
                      "l'accession y ouvre la TVA réduite pour l'accession sociale (sous conditions "
                      "de ressources de l'acquéreur).",
            "source": "ANCT — quartiers de génération 2024", "derive": False})
    elif tva:
        perimetres.append({
            # RETOURS-11F3 F10 — le CGI (art. 278 sexies) ouvre la TVA réduite accession sociale dans
            # les QPV ET une bande de 300 m autour (pour les NPNRU sous convention, 500 m). Le calque
            # `tva_primo` de LABUSE est dérivé à 500 m (majorant prudent) : on le DIT, à confirmer.
            "libelle": "Bande autour d'un quartier prioritaire (TVA réduite accession)",
            "detail": "La parcelle est à moins de 500 m d'un QPV. Le CGI (art. 278 sexies) ouvre la TVA "
                      "réduite pour l'accession sociale dans les QPV et une bande de 300 m autour "
                      "(500 m pour un quartier NPNRU sous convention). Le calque LABUSE est dérivé à "
                      "500 m (majorant) — à confirmer, ce n'est pas une source officielle.",
            "source": "LABUSE — dérivé des QPV (500 m) · CGI art. 278 sexies", "derive": True})
    # RETOURS-11F3 F10 — dispositifs fiscaux valables sur TOUTE La Réunion (constants, hors table),
    # rapatriés de « Constructibilité » (F0) : le zonage d'investissement (B1) et les taux de TVA DOM.
    # Faits territoriaux datés/sourcés, JAMAIS un calcul fiscal par projet (interdit du mandat).
    # RECETTE-4 U2 — le zonage A/B/C conditionne les DISPOSITIFS (PTZ, plafonds outre-mer, prix
    # bailleur) : c'est une information de PARCELLE, pas seulement de commune. On le fait descendre à
    # la maille parcelle depuis la zone RÉELLE de sa commune (DHUP), au lieu d'affirmer « B1 » pour
    # toute l'île — c'était FAUX pour les 4 communes classées zone A (Saint-Paul, Saint-Leu, Les
    # Avirons, L'Étang-Salé). None si non ingérée → on n'invente aucune zone.
    from ..ingestion.zonage_abc import zonage_commune as _zonage_commune
    _zab = _zonage_commune(db, idu[:5])
    if _zab is not None:
        _z = _zab["zone"]
        dispositifs_dom = [
            {"libelle": f"Zonage d'investissement locatif : {_z}",
             "detail": (f"La commune est classée en zone {_z} (arrêté zonage A/B/C, DHUP) — la zone "
                        "commande l'éligibilité PTZ dans le neuf, les plafonds de loyer et de "
                        "ressources des dispositifs, et le prix de vente au bailleur social."),
             "source": f"Arrêté de zonage A/B/C (DHUP) — {_zab['millesime']}"},
        ]
    else:
        dispositifs_dom = [
            {"libelle": "Zonage d'investissement locatif : non déterminé",
             "detail": "Zone A/B/C de la commune non ingérée — le classement conditionne l'éligibilité "
                       "PTZ, les plafonds des dispositifs et le prix bailleur.",
             "source": "Arrêté de zonage A/B/C (DHUP)"},
        ]
    dispositifs_dom += [
        {"libelle": "TVA outre-mer : 8,5 % (taux normal DOM) · 2,1 % logement locatif social",
         "detail": "Dans les DOM, le taux normal de TVA est 8,5 % ; la construction/vente de logements "
                   "locatifs sociaux (LLS/LLTS) relève du taux de 2,1 %. Repères territoriaux — le "
                   "régime exact dépend de l'opération.",
         "source": "CGI (TVA DOM, art. 296 et 278 sexies)"},
    ]
    # KELFONCIER-FIX-1 (Lot F) — DISPOSITIFS DE LA COMMUNE : Petites Villes de Demain (PVD), à côté
    # d'ORT et Action Cœur de Ville (ACV). MÊME fonction que la fiche commune (ort.ort_commune, source
    # unique DGALN/ANCT). Ajouté à `dispositifs_dom` → rendu en fiche §7 ET, comme A/B/C et la TVA,
    # miroir au Dossier. Aucune ligne si la commune n'est dans aucun programme (statut hors/autre sans ORT).
    _ort_disp = _dispositif_commune_ort(db, idu[:5])
    if _ort_disp:
        dispositifs_dom.append(_ort_disp)
    if base is None and not perimetres:
        return {"perimetres": [], "dispositifs_dom": dispositifs_dom}
    return {**(base or {}), "perimetres": perimetres, "dispositifs_dom": dispositifs_dom}


# CIRCUIT-2 lot 1.6 — le KNN vit au moteur nommé `parcelle_proximites`
# (registre/moteurs/parcelle.py:plus_proche, id registre distance_arret_m) : alias local conservé
# pour les blocs de fiche (proximités, équipements) — même fonction, pas une copie.
from ..registre.moteurs.parcelle import plus_proche as _plus_proche  # noqa: E402


_FICHE_LOG = logging.getLogger("labuse.fiche")


def _bloc_indisponible(nom: str) -> dict:
    """M125 (boussole : pas de constat non sourcé) — un bloc de fiche qui LÈVE (panne technique)
    ne renvoie plus None (= « rien à signaler »). Il renvoie un ÉTAT DISTINCT, LOGGÉ (traceback),
    que l'écran ET le PDF rendent en clair (« donnée indisponible — erreur technique »). À appeler
    DEPUIS un `except` (log.exception lit la trace courante). L'ABSENCE réelle reste None."""
    _FICHE_LOG.exception("fiche · bloc « %s » indisponible (erreur technique)", nom)
    return {"indisponible": True, "raison": "erreur technique"}


def _depots_block(db: Session, parcel_id: int) -> dict | None:
    """M125-2 — activité de DÉPÔT récente (Sitadel3 `date_depot`) BRANCHÉE à la fiche premium (elle
    n'était servie que par la fiche legacy). Informatif : lu par aucun calcul servi, ne touche ni
    tier ni verdict. None = hors couverture (pas de bloc vide) ; PANNE = état distinct (M125)."""
    try:
        from ..ingestion.permits import depots_recents
        return depots_recents(db, parcel_id)
    except Exception:  # noqa: BLE001
        return _bloc_indisponible("depots")


# RETOURS-11F3 F0 — SEUILS DE PERTINENCE par famille (mètres) : au-delà, l'objet n'est PAS une
# information (Vic : « une ligne HT à 3 887 m ou un téléphérique à 24 km ne sont pas des infos »).
# Gravés dans le code (F0), jamais dans la tête. None = pas de seuil (l'axe porte déjà son libellé).
SEUILS_PROXIMITE_M = {
    "arret": 1500,        # arrêt de bus au-delà de ~1,5 km : hors marche quotidienne
    "pole": 3000,         # pôle d'échange : structurant, rayon plus large
    "telepherique": 2000, # un téléphérique à 24 km n'a aucun sens pour la parcelle
    "ligne_ht": 500,      # servitude I4 : au-delà de 500 m, ni contrainte ni recul
    # FICHE-COUCHES-2 lot 1 — le thème « ligne électrique » (ligne_ht) et « transport » (arrêt/pôle)
    # étaient déjà croisés ; on étend au kind manquant :
    "ligne_mt": 50,       # HTA (moyenne tension) : nuisance/recul de PROXIMITÉ (aérien), rayon serré
    "transport_ligne": 400,  # desserte par un TRACÉ de transport public : ~5 min à pied
    # GEOPF-3 — poste de transformation (BD TOPO) : la distance pèse sur le coût de RACCORDEMENT ;
    # au-delà de 300 m, l'information cesse d'être un signal utile pour la parcelle.
    "poste_transformation": 300,
}


#: FICHE-20-FIX-1 A6 — un « pôle d'échange » affiché est un VRAI pôle : confirmé (OSM + GTFS) ou vu au
#: GTFS ; un point OSM seul n'est retenu que s'il a un exploitant ou un nom de pôle (gare, pôle,
#: échangeur). Écartés : points de taxi 4x4 (« départ rando Mafate »), dépôts d'autocars, collège,
#: impasse, stations sans nom. Affichage de la fiche seulement (la cascade n'est pas touchée).
POLE_ECHANGE_VRAI_SQL = (
    "(COALESCE(sl.attrs->>'concordance', '') <> 'osm_seul' "
    " OR NULLIF(sl.attrs->>'operateur', '') IS NOT NULL "
    " OR (COALESCE(sl.attrs->>'sans_nom', 'false') <> 'true' "
    "     AND sl.name ~* '(gare|p[ôo]le|échangeur)' AND sl.name !~* '(4x4|taxi|dépôt)'))")


# VITESSE-FICHE-2 — les 7 « plus proches » de kind distinct du bloc proximités étaient 7
# allers-retours KNN (`plus_proche` une fois par kind). Chacun est un `ORDER BY geom_2975 <-> g
# LIMIT 1` indépendant sur l'index GiST ; on les exécute EN UNE requête via `UNION ALL` de 7
# branches identiques à `plus_proche` (cf. _plus_proche_multi — forme choisie pour préserver le
# départage sur les égalités de distance). (sel, kind, subtype), littéraux du code.
_PROX_KNN_SPECS = (
    ("arret", "transport_arret", None),
    ("pole", "pole_echange", None),
    ("tele", "telepherique", "station"),
    ("ht", "ligne_ht", None),
    ("mt", "ligne_mt", None),
    ("lgn", "transport_ligne", None),
    ("poste", "poste_transformation", None),
)


def _plus_proche_multi(db: Session, idu: str,
                       specs: tuple[tuple[str, str, str | None], ...]) -> dict[str, dict | None]:
    """Les N plus-proches (un par kind) EN UNE SEULE requête. Chaque branche d'`UNION ALL` est, à
    l'identique, la requête de `plus_proche` (même `FROM spatial_layers sl, parcels p … ORDER BY
    geom_2975 <-> geom_2975 LIMIT 1`) → MÊME plan par kind, donc MÊME ligne choisie, y compris sur
    les ÉGALITÉS de distance (plusieurs couches équidistantes : le départage implicite de l'index est
    préservé — un LATERAL sur VALUES, lui, le changeait). Résultat octet-pour-octet IDENTIQUE à N
    appels `plus_proche` (vérifié : 0 écart sur 300 parcelles, dont les 5 cas d'égalité repérés). Les
    kind/subtype sont des littéraux du code (jamais une entrée client) → interpolation sûre."""
    branches = []
    params: dict = {"idu": idu}
    for i, (_sel, kind, st) in enumerate(specs):
        st_ok = "TRUE" if st is None else f"sl.subtype = :st{i}"
        if kind == "pole_echange":
            st_ok += f" AND {POLE_ECHANGE_VRAI_SQL}"   # FICHE-20-FIX-1 A6 — vrais pôles seulement
        if st is not None:
            params[f"st{i}"] = st
        branches.append(
            f"(SELECT {i} AS ord, sl.name, sl.subtype, sl.attrs, "
            f"        round(ST_Distance(sl.geom_2975, p.geom_2975))::int AS d "
            f" FROM spatial_layers sl, parcels p "
            f" WHERE p.idu = :idu AND sl.kind = :k{i} AND sl.geom_2975 IS NOT NULL AND {st_ok} "
            f" ORDER BY sl.geom_2975 <-> p.geom_2975 LIMIT 1)")
        params[f"k{i}"] = kind
    rows = db.execute(text("\nUNION ALL\n".join(branches)), params).mappings().all()
    out: dict[str, dict | None] = {sel: None for sel, _k, _s in specs}
    order = [sel for sel, _k, _s in specs]
    for r in rows:
        out[order[r["ord"]]] = {"nom": r["name"], "subtype": r["subtype"],
                                "attrs": r["attrs"] or {}, "distance_m": r["d"]}
    return out


def _proximites_block(db: Session, idu: str) -> dict | None:
    """M106 P4 — proximité transport (arrêt / pôle d'échange / téléphérique) et ligne HT.
    Données absentes (base de test, ingestion pas passée) → None : l'absence ne casse pas.
    RETOURS-11F3 F0 — chaque famille a un SEUIL de pertinence (SEUILS_PROXIMITE_M) : au-delà,
    l'objet est écarté (pas affiché) — plus de « téléphérique à 24 km » ni de « ligne HT à 3 887 m »."""
    def _sous_seuil(obj, cle):
        return obj if (obj and obj["distance_m"] <= SEUILS_PROXIMITE_M[cle]) else None
    try:
        # VITESSE-FICHE-2 — 7 KNN en 1 requête (cf. _plus_proche_multi), au lieu de 7 allers-retours.
        pp = _plus_proche_multi(db, idu, _PROX_KNN_SPECS)
        arret = _sous_seuil(pp["arret"], "arret")
        pole = _sous_seuil(pp["pole"], "pole")
        tele = _sous_seuil(pp["tele"], "telepherique")
        ht = _sous_seuil(pp["ht"], "ligne_ht")
        # FICHE-COUCHES-2 lot 1 — extension du même patron KNN : moyenne tension (HTA) et tracé de
        # transport public (desserte). Mêmes seuils de pertinence (SEUILS_PROXIMITE_M).
        mt = _sous_seuil(pp["mt"], "ligne_mt")
        lgn = _sous_seuil(pp["lgn"], "transport_ligne")
        # GEOPF-3 — POSTE DE TRANSFORMATION le plus proche (BD TOPO) : signal de coût de raccordement.
        poste = _sous_seuil(pp["poste"], "poste_transformation")
        # RETOURS-13 R5 — le fait BAOBAB (distance à l'axe, seuil 500 m) est REMPLACÉ : la distance
        # se mesure À LA STATION TCSP EN SERVICE la plus proche (kind tcsp_station — arrêts GTFS sur
        # une voie bus en site propre OSM), À VOL D'OISEAU (Conseil d'État 2022), jamais au tracé ni
        # par la voirie. Seuil légal : 800 m (art. L151-36 c. urb., loi n° 2025-1129 du 26/11/2025,
        # art. 20 — vérifié sur Légifrance le 05/09/2026). Seuil de pertinence d'affichage : 1,5 km.
        tcsp_row = db.execute(text(
            "SELECT s.name AS nom, round(ST_Distance(s.geom::geography, p.geom::geography))::int AS d "
            "FROM spatial_layers s, parcels p "
            "WHERE p.idu = :idu AND s.kind = 'tcsp_station' "
            "ORDER BY s.geom <-> p.geom LIMIT 1"), {"idu": idu}).mappings().first()
    except Exception:
        db.rollback()
        return _bloc_indisponible("proximites")   # M125 — panne ≠ absence
    tcsp = (dict(tcsp_row) if (tcsp_row and tcsp_row["d"] is not None and tcsp_row["d"] <= 1500)
            else None)
    if not any((arret, pole, tele, ht, tcsp, mt, lgn, poste)):
        return None
    out: dict = {}
    if arret:
        out["arret"] = {"nom": arret["nom"], "reseau": arret["attrs"].get("reseau"),
                        "distance_m": arret["distance_m"]}
    if pole:
        a = pole["attrs"]
        est_osm = pole["subtype"] == "osm"
        out["pole"] = {
            "nom": pole["nom"], "distance_m": pole["distance_m"],
            # le STATUT dit la nature : Sourcé (station OSM) ou Estimé (dérivé GTFS, critère dit)
            "statut": "Sourcé" if est_osm else "Estimé",
            "source": "station OSM" if est_osm else a.get("critere", "dérivé GTFS"),
            # une contradiction entre les deux sources se DIT, jamais tranchée en silence
            "concordance": a.get("concordance"),
            "nb_lignes": a.get("nb_lignes"),
        }
    if tele:
        out["telepherique"] = {"station": tele["nom"], "distance_m": tele["distance_m"],
                               "licence": "OSM (ODbL)"}
    # M106-B P3 — l'AXE STRUCTURANT le plus proche (BD TOPO, hiérarchie « importance » IGN 1-2,
    # jamais une hiérarchie inventée). Le libellé porte LES DEUX FACES : accessibilité ET
    # nuisance — jamais un avantage nu. Le recul L. 111-6 des axes classés n'est pas cartographié
    # en donnée ouverte (dit) ; le classement SONORE est déjà évalué au tiroir Risques
    # (couche bruit_route) — pointé, pas dupliqué.
    try:
        axe = _plus_proche(db, idu, "axe_structurant")
    except Exception:
        db.rollback()
        # M125 — sous-requête isolée : on ne masque plus l'échec en silence (log), mais le bloc
        # garde ses autres proximités réelles ; l'axe est simplement omis (dégradation partielle).
        _FICHE_LOG.exception("fiche · bloc « proximites.axe » indisponible (erreur technique)")
        axe = None
    # F0 — seuil de pertinence : un axe structurant à plus d'1 km ne desservt ni ne nuit à la parcelle.
    if axe and axe["distance_m"] > 1000:
        axe = None
    if axe:
        nat = (axe["attrs"].get("nature") or "route")
        d = axe["distance_m"]
        out["axe"] = {
            "nom": axe["nom"], "nature": nat, "distance_m": d,
            "libelle": (f"Axe structurant {axe['nom']} ({nat.lower()}) "
                        + ("au contact de la parcelle" if d <= 5 else f"à ~{d} m")
                        + " — deux faces : accessibilité (desserte rapide) ET nuisances "
                        "potentielles (bruit, pollution ; recul le long des axes classés, "
                        "art. L. 111-6 — non cartographié en donnée ouverte, à vérifier au PLU). "
                        "Le classement sonore, lui, est évalué au tiroir Risques."),
            "source": "BD TOPO IGN — hiérarchie « importance » de l'IGN (niveaux 1-2)",
        }
    if ht:
        t = ht["attrs"].get("tension") or "tension non renseignée"
        out["ligne_ht"] = {
            "distance_m": ht["distance_m"], "tension": t,
            # CONTRAINTE, pas un avantage — et la servitude I4 n'est pas cartographiée : on le dit.
            "libelle": (f"Ligne haute tension ({t}) "
                        + ("au contact de la parcelle" if ht["distance_m"] <= 5
                           else f"à ~{ht['distance_m']} m")
                        + " — contrainte potentielle (servitudes, reculs). La servitude I4 n'est "
                        "pas cartographiée en donnée ouverte : à vérifier auprès du gestionnaire "
                        "de réseau (EDF SEI)."),
            "source": "BD TOPO IGN (aérien seul — le souterrain n'y figure pas)",
        }
    # FICHE-COUCHES-2 lot 1 — MOYENNE TENSION (HTA) : même famille que la HT, contrainte de proximité
    # (recul/nuisance). Non couverte par la servitude I4 (réservée à la HTB) → simple distance dite.
    if mt:
        t = (mt["attrs"] or {}).get("tension") or "HTA"
        out["ligne_mt"] = {
            "distance_m": mt["distance_m"], "tension": t,
            "libelle": (f"Ligne moyenne tension ({t}) "
                        + ("au contact de la parcelle" if mt["distance_m"] <= 5
                           else f"à ~{mt['distance_m']} m")
                        + " — contrainte de proximité (recul, sécurité). À vérifier auprès du "
                        "gestionnaire de réseau (EDF SEI)."),
            "source": "EDF — réseau HTA (open data ; aérien et souterrain)",
        }
    # FICHE-COUCHES-2 lot 1 — TRACÉ de transport public : les arrêts/pôles étaient déjà servis, pas la
    # ligne elle-même. Signal de DESSERTE (accès), jamais une nuisance.
    if lgn:
        rez = (lgn["attrs"] or {}).get("reseau") or lgn["nom"]
        out["transport_ligne"] = {
            "nom": lgn["nom"], "reseau": rez, "distance_m": lgn["distance_m"],
            "libelle": (f"Ligne de transport public{f' ({rez})' if rez else ''} "
                        + ("au contact de la parcelle" if lgn["distance_m"] <= 5
                           else f"à ~{lgn['distance_m']} m")
                        + " — desserte (le tracé passe à proximité)."),
            "source": "réseaux de transport public — tracés (OSM / GTFS)",
        }
    # GEOPF-3 — POSTE DE TRANSFORMATION : distance au poste le plus proche = signal de coût de
    # raccordement (au contact = raccordement a priori simple ; loin = extension de réseau à chiffrer).
    # Le coût réel dépend du gestionnaire (EDF SEI) : on donne la distance, jamais un montant.
    if poste:
        d = poste["distance_m"]
        nom = poste["nom"] or "poste de transformation"
        out["poste_transformation"] = {
            "nom": nom, "distance_m": d,
            "libelle": (f"Poste de transformation électrique "
                        + ("au contact de la parcelle" if d <= 5 else f"à ~{d} m")
                        + " — signal de coût de raccordement (à confirmer auprès d'EDF SEI)."),
            "source": "BD TOPO IGN — postes de transformation (emprises)",
        }
    if tcsp:
        d = tcsp["d"]
        # CIRCUIT-4 lot 6 (correction E1, arithmétique pure) — L151-36 : « situées à MOINS de
        # huit cents mètres » = STRICT. L'ancien `d <= 800` servait « sous 800 m » pour d = 800
        # exactement, à tort. Avant/après : seul d = 800 change (distance entière) — témoin
        # tests/regles/test_distance_knn.py::test_drapeau_800_strict (ex-xfail, levé ici).
        proche = d < 800
        # RETOURS-13 R5 — le plafond de l'art. L151-36 S'IMPOSE au PLU (« nonobstant toute
        # disposition du plan local d'urbanisme ») : ce n'est pas une faculté. Ce qui reste à
        # instruire : la QUALITÉ DE LA DESSERTE (condition du texte) et la nature exacte de
        # l'aménagement (BHNS/site propre oui ; un simple couloir bus ne déclenche jamais ce fait —
        # les stations dérivées ne couvrent que les voies en site propre).
        out["tcsp"] = {
            "station": tcsp["nom"], "distance_m": d, "sous_800m": proche,
            # RETOURS-14 S8.4 — même français que le « i » de la couche : l'usage d'abord.
            "libelle": (
                f"Station de transport en commun en site propre « {tcsp['nom']} » "
                + ("au contact de la parcelle" if d <= 5 else f"à ~{d} m (à vol d'oiseau)")
                + (" — à moins de 800 m d'une station, le PLU ne peut pas exiger plus d'une place "
                   "de stationnement par logement (0,5 pour le logement social), si la desserte "
                   "est de qualité. Moins de parking à construire = plus de surface vendable et "
                   "un bilan plus léger. Source : code de l'urbanisme, art. L151-34 à 36 "
                   "(loi n° 2025-1129 du 26/11/2025). Le plafond s'impose au PLU ; reste à "
                   "instruire la qualité de la desserte." if proche else ".")),
            "source": ("stations dérivées : arrêts GTFS sur voie bus en site propre (OSM, ODbL) — "
                       "distance à vol d'oiseau depuis la station (CE 2022)"),
        }
    return out


#: RETOURS-7 Z5 — « À proximité » : les équipements du QUOTIDIEN nommés, chacun avec sa distance.
#: Maille DOMAINE BPE (INSEE) — la seule prouvée (cf. zone._DOMAINES_EQUIP) : on ne distingue pas
#: « pharmacie » de « médecin » (tous deux « Santé »), ni « supermarché » du reste (« Commerces ») —
#: on NOMME ce que le moteur expose, jamais une sous-catégorie inventée. Ordre = pertinence quotidienne.
_PROX_EQUIP = [("École", "amenite_bpe", "C"), ("Commerces", "amenite_bpe", "B"),
               ("Santé", "amenite_bpe", "D"), ("Bus", "transport_arret", None)]


def _proximites_equipements_block(db: Session, idu: str) -> dict | None:
    """RETOURS-7 Z5 — ligne compacte « À proximité » : école · commerces · santé · arrêt de bus,
    chacun avec sa distance en mètres. RÉUTILISE le moteur BPE déjà branché (`_plus_proche` KNN sur
    `spatial_layers`, INSEE BPE 2025 + arrêts BD TOPO/GTFS) — AUCUN nouveau calcul, aucune isochrone.
    Catégorie non exposée par le moteur (0 résultat) = OMISE, jamais inventée. Absence totale → None."""
    from ..ingestion.bpe import SDOM_LABEL
    try:
        items = []
        for label, kind, sub in _PROX_EQUIP:
            r = _plus_proche(db, idu, kind, sub)
            if r:
                # DOCS-COHERENCE-1 (B7) — pour un équipement BPE, la SOUS-catégorie de l'établissement
                # trouvé (SDOM, ex. « Formation continue ») et non le libellé générique du domaine
                # (« École »), qui pouvait qualifier un organisme de formation d'« École » à tort.
                cat = label
                if kind == "amenite_bpe":
                    cat = SDOM_LABEL.get((r.get("attrs") or {}).get("sdom") or "", label)
                # EXPORTS-FIX-4 (E15) — une personne physique n'est jamais nommée (fiche + Dossier).
                from ..faits_parcelle import est_personne_physique as _epp
                items.append({"cat": cat, "nom": (None if _epp(r["nom"]) else r["nom"]),
                              "distance_m": r["distance_m"]})
    except Exception:
        db.rollback()
        return _bloc_indisponible("proximites_equipements")   # panne ≠ absence (M125)
    if not items:
        return None
    return {"items": items, "source": "INSEE BPE (millésime 2025) · arrêts BD TOPO/GTFS — distance à vol d'oiseau"}


def _mode_b_block(db: Session, idu: str, run_label: str) -> dict:
    """M33 — bloc mode B de la fiche (défaut travaux). Jamais un 500 sur la fiche."""
    try:
        from ..faisabilite.bilan import compute_mode_b
        return compute_mode_b(db, idu, run=run_label)
    except Exception:  # noqa: BLE001 — le mode B ne casse jamais la fiche
        # M125 — PANNE distincte de l'absence : `disponible=False` (contrat existant) + `indisponible`
        # pour que l'écran/PDF disent « erreur technique », jamais « rien à signaler ».
        return {"disponible": False, **_bloc_indisponible("mode_b")}


@app.get("/parcels/{idu}/mode-b")
def parcel_mode_b(idu: str, travaux_m2: float | None = Query(None, ge=500, le=4000),
                  regime_locatif: str | None = Query(None, pattern="^(base|intermediaire)$"),
                  loyer_marche_m2: float | None = Query(None, ge=1, le=100),
                  rendement_cible_pct: float | None = Query(None, ge=1, le=20),
                  db: Session = Depends(get_db)) -> dict:
    """M33/M44 — recalcul du bilan MODE B avec les paramètres CLIENT (travaux €/m² SHAB ; et, pour la
    sortie LOCATIVE M44 : régime de plafond, loyer de marché, rendement cible). État de session/UI
    uniquement : RIEN n'est persisté en base (exigence P3.2)."""
    _check_idu(idu)
    from ..faisabilite.bilan import compute_mode_b
    return compute_mode_b(db, idu, travaux_m2=travaux_m2, regime_locatif=regime_locatif,
                          loyer_marche_m2=loyer_marche_m2, rendement_cible_pct=rendement_cible_pct)


def _renouvellement_block(db: Session, idu: str) -> dict | None:
    """M-RENOUV lot B — segment Renouvellement (None si table absente ou parcelle hors
    segment). DOCTRINE : « potentiel de renouvellement urbain », jamais « opportunité »."""
    if not db.execute(text("SELECT to_regclass('parcel_renouvellement') IS NOT NULL")).scalar():
        return None
    r = db.execute(text(
        "SELECT renouv_score, comp_potentiel, comp_assiette, comp_marche, "
        "       code_bati_origine, sdp_residuelle_m2, sdp_nette_m2, contrainte_pct, "
        "       surface_m2, zone_plu, commune, "
        "       rang_segment, rang_commune, "
        # M47 (P2) : millésime/source de la couche servie — run servi + date de matérialisation.
        "       run_label, to_char(computed_at, 'YYYY-MM-DD') AS maj, "
        "       (SELECT count(*) FROM parcel_renouvellement WHERE run_label = :run)  AS total_segment, "
        "       (SELECT count(*) FROM parcel_renouvellement r2 "
        "        WHERE r2.commune = parcel_renouvellement.commune "
        "          AND r2.run_label = :run)                                          AS total_commune "
        # M47 : scopé sur le run servi (config/served_run.txt via Q_A_RUN_LABEL) — jamais un label en dur.
        "FROM parcel_renouvellement WHERE idu = :idu AND run_label = :run"),
        {"idu": idu, "run": runs.current()}).mappings().first()
    if not r:
        return None
    from ..renouvellement import LIBELLE_SEGMENT, LIBELLES_COMPOSANTES
    return {
        "libelle": LIBELLE_SEGMENT,
        # M47 (P2) : étiquette « source · millésime » (doctrine : toute couche servie porte la date
        # de sa source amont). Source = Analyse LABUSE (segment calculé) ; millésime = run servi + maj.
        "source": "Analyse LABUSE", "run_label": r["run_label"], "maj": r["maj"],
        # M9 — score CONTINU (1 décimale) exposé en float (JSON propre, plus de plateau à 100).
        "renouv_score": float(r["renouv_score"]) if r["renouv_score"] is not None else None,
        "rang_segment": r["rang_segment"], "total_segment": r["total_segment"],
        "rang_commune": r["rang_commune"], "total_commune": r["total_commune"],
        "code_bati_origine": r["code_bati_origine"],
        "zone_plu": r["zone_plu"],
        "sdp_residuelle_m2": r["sdp_residuelle_m2"], "surface_m2": r["surface_m2"],
        # RETOURS-11F M9 — capacité NETTE des contraintes (données servies du run, jamais inventées).
        # sdp_nette < sdp_brute quand PPR rouge / pente > 30 % / ravine touchent la parcelle ;
        # contrainte_pct = part déduite. OUTILS-FIX-1 C1 : la surélévation n'est plus servie ici
        # (batch débranché) — le signal vivant reste au moteur faisabilite/potentiel (onglet Faisabilité).
        "sdp_nette_m2": r["sdp_nette_m2"], "contrainte_pct": r["contrainte_pct"],
        "composantes": [
            {"cle": k, "points": r[k], "max": m, "libelle": LIBELLES_COMPOSANTES[k]}
            for k, m in (("comp_potentiel", 47), ("comp_assiette", 29),
                         ("comp_marche", 24))
        ],
    }


def _viabilisation_block(db: Session, idu: str) -> dict | None:
    """M-VIA lot 2 — indicateur de viabilisation de la parcelle (None si non calculé).
    Aucun tracé réseau : uniquement le faisceau de preuves stocké dans parcel_viabilisation."""
    from ..faisabilite import viabilisation as V
    from ..faisabilite.viabilisation_build import ilot_s3renr_note, solaire_note
    row = db.execute(text(
        "SELECT zone_fam, c100, c200, c100_recent, c100_acheve, voie10, voie75, "
        "       bati10, bati30, bati75, assainissement_zonage "
        "FROM parcel_viabilisation WHERE idu = :idu"), {"idu": idu}).mappings().first()
    if not row:
        return None
    # M75 — PVGIS branché ici (volet PV, à côté du S3REnR) en INFORMATION seule.
    ind = V.build_indicateur(dict(row), elec_pv=ilot_s3renr_note(db), solaire=solaire_note(db, idu))
    # DOCS-1 (décision Vic) — UN SEUL libellé de viabilisation, celui de la FICHE, partout (écran,
    # Dossier, Comparatif, documents). La viabilisation est un FAISCEAU d'indices (un score n'affirme
    # rien) : le libellé SERVI dit « probable », jamais « confirmée par les faits » (langage interne).
    # Le point de calcul V.band garde ses bandes ; seul l'AFFICHAGE est adouci, à la source unique.
    if isinstance(ind, dict) and ind.get("libelle"):
        ind["libelle"] = (str(ind["libelle"]).replace(" confirmée par les faits", " probable")
                          .replace(" confirmée", " probable"))
    # OUTIL-PERMIS-FIX-2 (Défaut A) — `via_permits_geo` est VIVANTE (trigger), `parcel_viabilisation` est
    # un instantané : s'il est plus vieux que la couche (nouveaux permis depuis le dernier run M-VIA), on
    # le SIGNALE au lieu de servir en silence des compteurs de voisinage périmés (constat RELECTURE-1 :
    # outil 13 vs fiche 11 sur BZ 1065). Fraîcheur GLOBALE (pas par parcelle) → mémorisée (TTL 60 s).
    if isinstance(ind, dict):
        from ..faisabilite.viabilisation_build import viabilisation_fraicheur
        fr = _mem_cached(("viab-fraicheur",), 60.0, lambda: viabilisation_fraicheur(db))
        if fr.get("perimee"):
            ind["perimee"] = True
            ind["perimee_note"] = fr.get("note")
    return ind


def _aper_block(db: Session, idu: str) -> dict | None:
    """M75 — obligation APER portant sur la parcelle → tiroir Urbanisme. INFORMATION.
    Délègue au point de calcul unique (viabilisation_build.aper_note) partagé avec les exports."""
    from ..faisabilite.viabilisation_build import aper_note
    return aper_note(db, idu)


def _anc_block(db: Session, idu: str) -> dict:
    """M88 — état ANC servi (Sourcé / Sourcé secteur / Absent) + couverture réglementaire, via le point
    de calcul UNIQUE `anc_service.statut_anc` (partagé fiche/PDF/export). Le secteur sert le taux INSEE
    brut (RP2022), jamais proba_anc. Toujours un dict (Absent = état)."""
    from ..anc_service import couverture_anc, statut_anc
    out = statut_anc(db, idu)
    # VITESSE-FICHE-2 — la couverture réglementaire (`count(DISTINCT commune) FROM parcels` +
    # `count(DISTINCT left(idu,5)) FROM parcel_anc`) est une CONSTANTE du jeu de données (ni la
    # parcelle ni le run), mais était recalculée à chaque fiche (~50-130 ms, 2 agrégats distincts).
    # Mémorisée en process (TTL 60 s) : valeur IDENTIQUE, calculée une fois au lieu de par fiche.
    out["couverture"] = _mem_cached(("anc-couverture",), 60.0, lambda: couverture_anc(db))
    return out


def _voie_desserte_block(db: Session, idu: str) -> dict | None:
    """DONNEES-1216 — {nom, distance_m, source} de la voie nommée la plus proche, ou None."""
    from ..ingestion.voirie_noms import nom_voie_desserte
    try:
        v = nom_voie_desserte(db, idu)
    except Exception:  # noqa: BLE001 — jamais de 500 sur la fiche ; absence honnête
        db.rollback()
        return None
    if v:
        v["source"] = "IGN BD TOPO (nom de voie BAN) — Licence Ouverte 2.0"
    return v


def _gestionnaires_block(commune: str) -> dict | None:
    """M-VIA lot 1 — bloc gestionnaires (contact administratif, aucune donnée sensible)."""
    from ..faisabilite import viabilisation as V
    try:
        return V.resolve_gestionnaires(commune)
    except Exception:  # noqa: BLE001 — jamais de 500 sur la fiche
        return _bloc_indisponible("gestionnaires")   # M125 — panne ≠ absence


def _icd_block(s2) -> dict | None:
    """M9 lot 1 — bloc Indice de confiance données (ICD) pour la fiche.

    Méta d'AFFICHAGE lue telle quelle depuis parcel_p_score_v2 (colonnes icd/icd_detail,
    backfill scoring/icd.py). CLOISONNÉE du score P : n'entre ni dans le tier ni dans le
    rang. None si le run n'a pas d'ICD (repli silencieux)."""
    if not s2 or s2.get("icd") is None:
        return None
    from ..scoring import icd as _icd
    val = int(s2["icd"])
    detail = s2["icd_detail"] or {}
    return {
        "score": val,
        "bande": _icd.bande(val),                 # haute | partielle | faible
        "libelle": _icd.libelle_bande(val),
        "detail": detail,                         # {groupe: bool}
        "manquants": _icd.manquants(detail),      # libellés client des groupes absents
        "cloisonnement": "Complétude des données de la parcelle — n'entre PAS dans le "
                         "score d'opportunité (score P gelé, calculé indépendamment).",
    }


_PLU_FRAICHEUR_CACHE: dict = {}


def _plu_modifie(db, idu: str) -> dict | None:
    """PLU-VEILLE-FIX-1 — le bandeau CLIENT « PLU modifié le jj/mm/aaaa — règles en cours de mise à
    jour », servi sur la fiche ET dans les documents TANT que la commune est en cours de mise à jour
    (une couche d'urbanisme en retard sur le Géoportail, ou règles pas encore recalibrées/validées).
    None quand la commune est à jour. Jamais un 500 : une veille absente = pas de bandeau."""
    insee = (idu or "")[:5]
    if not insee:
        return None
    try:
        from .. import controle_plu
        e = controle_plu.lire_etat(db, insee)
    except Exception:  # noqa: BLE001 — la fiche ne tombe jamais pour un défaut de veille
        return None
    if not e or e.get("etat") != "desync":
        return None
    # Bandeau PROPORTIONNEL (décision Vic) : le message et le fait que les parcelles passent
    # « À vérifier » dépendent de la couche en décalage (fort / prescriptions / informations).
    return {"date": e.get("date_modif_fr"), "niveau": e.get("niveau"),
            "ancien": e.get("ancien"), "nouveau": e.get("nouveau"),
            "couches": e.get("couches_en_retard") or [],
            "avec_a_verifier": bool(e.get("avec_a_verifier")),
            "message": e.get("message") or "PLU mis à jour — intégration en cours."}


def _plu_fraicheur(idu: str, db: Session | None = None) -> dict | None:
    """M32 Phase B §2 — étiquette de FRAÎCHEUR du zonage PLU (spec millésime, GPU-vs-mairie).
    L'HORIZON du zonage = date d'approbation MAIRIE (point de vérité config/plu_millesimes.yaml,
    ancré par l'annuaire + la campagne de ré-extraction). Le STATUT expose l'écart GPU↔mairie :
    `a_jour` (GPU = mairie) · `annule_partiel` (annulation de portée hors zonage servi) ·
    `opposabilite_en_attente` (mairie opposable mais AUCUN document GPU — révision en cours) · `rnu`.
    L'API sert l'objet structuré ; le front formate. INSEE = 5 premiers car. de l'IDU."""
    insee = (idu or "")[:5]
    if "cfg" not in _PLU_FRAICHEUR_CACHE:
        try:
            _PLU_FRAICHEUR_CACHE["cfg"] = (config.load_yaml_config("plu_millesimes") or {}).get("communes", {})
        except Exception:  # noqa: BLE001 — config absente = pas d'étiquette, jamais un 500
            _PLU_FRAICHEUR_CACHE["cfg"] = {}
    c = _PLU_FRAICHEUR_CACHE["cfg"].get(insee)
    if not c:
        return None
    statut = c.get("statut")
    horizon = c.get("date_mairie")
    note = c.get("note")
    # CHASSE-DONNEES-FIX-1 (suite 2d, D-59) — si la commune est DÉPUBLIÉE du GPU (plu_depublies.yaml,
    # acté CHASSE-FIX-1 C27), la note M40 « PLU présent au GPU (vérifié) » est PÉRIMÉE et contredit
    # reglement_plu.depublie_note servi sur la MÊME fiche. On la neutralise : une seule vérité
    # (« retiré du GPU, LABUSE sert le dernier état connu »), plus deux notes opposées côte à côte.
    if _plu_depublie(c.get("commune")):
        note = ("PLU retiré du Géoportail de l'urbanisme : LABUSE sert les règles du dernier état "
                "connu (voir §Urbanisme). La mention « présent au GPU » n'est plus d'actualité.")
    # M40 — les TROIS choses distinctes, jamais mélangées : (1) quel document LABUSE SERT,
    # (2) qu'il est bien celui qui FAIT FOI à ce jour, (3) ce qui est EN COURS et non servi.
    # `en_cours` dit UNIQUEMENT ce qui est pendant/non servi (jamais ne répète le document servi) ;
    # le `note` config détaillé reste servi à part (traçabilité), il ne se substitue pas aux 3 temps.
    # FICHE-20-FIX-1 A2 — la date affichée est l'APPROBATION du PLU (Sudocuh, lecture unique partagée
    # avec le Dossier), jamais la date de couverture du règlement ni la mise en ligne au Géoportail.
    from .. import plu_dates
    _appro = plu_dates.approbation_plu(db, insee) if db is not None else None
    doc = "PLU"
    if c.get("idurba") and statut in ("a_jour", "annule_partiel"):
        doc = f"Dépôt GPU {c['idurba']}"
    if _appro:
        doc = f"PLU approuvé le {plu_dates.fr(_appro)}"
    if statut == "a_jour":
        # EXPORTS-REBRANCHEMENT-1 lot 0 — « à jour du GPU » (fraîcheur de NOTRE synchronisation)
        # ne se dit plus au client (doctrine PAGE-SOURCES-1, 18/09) : on dit le FAIT juridique.
        # EXPORTS-FIX-3 LOT 3f — « opposable » n'est affirmé QU'À LA DATE DES DONNÉES LABUSE, jamais
        # « à ce jour » (qui laisserait croire que le GPU a été confronté aujourd'hui : une révision
        # publiée depuis la synchro ne serait pas vue — faute « e » de l'audit). Le caveat « évolution
        # postérieure à confirmer en mairie » est TOUJOURS porté (plus seulement si une note config existe).
        document_servi = doc
        fait_foi = ("Document opposable à la date des données LABUSE (voir la couverture) — "
                    "une évolution publiée depuis n'est pas confrontée ici.")
        en_cours = "Des modifications postérieures au document peuvent exister — à confirmer en mairie."
        action = None  # l'avertissement neutre porte déjà « à confirmer en mairie »
    elif statut == "annule_partiel":
        document_servi = doc
        fait_foi = "Document opposable servi — l'annulation partielle ne touche pas le zonage servi."
        en_cours = "Annulation contentieuse limitée, hors zonage servi (détail en note)."
        action = "Pour le secteur visé par l'annulation, vérifier le règlement en mairie."
    elif statut == "opposabilite_en_attente":
        # ORACLE-FIX-1 (E4) — ORACLE-1 a constaté que le GPU ne sert PLUS de document pour certaines de
        # ces communes (Saint-Leu 97413, Saint-André 97409 : dépublication côté GPU), alors que ce libellé
        # affirmait « présent au GPU ». On ne nie pas l'opposabilité (document opposable en mairie, cf.
        # catalogue plu_millesimes), mais on n'affirme plus sa présence au GPU : elle est À VÉRIFIER.
        document_servi = f"{doc} (opposable en mairie ; publication au GPU à vérifier)"
        fait_foi = "Document opposable en mairie — il fait foi à ce jour."
        en_cours = ("Une révision est en cours, non approuvée — non opposable, non servie. "
                    "Publication au Géoportail de l'urbanisme non garantie (dépublication possible).")
        action = "Vérifier en mairie le document opposable et le calendrier de révision avant engagement."
    elif statut == "rnu":
        document_servi = "Aucun PLU — RNU (règlement national d'urbanisme)."
        fait_foi = "Le RNU s'applique : la commune n'a pas de zonage communal (pas de PLU)."  # EXPORTS-FIX-5 LOT 5
        en_cours = None
        action = "Constructibilité au cas par cas (RNU) — vérifier en mairie."
    else:
        document_servi, fait_foi, en_cours, action = doc, None, None, None
    # M41 — le radar procédures PLU précise « en cours » pour les cibles SOURCE (« révision générale
    # prescrite le X, constaté le Y »), remplaçant le texte générique. None si commune non-cible.
    try:
        from ..veille_plu import fiche_en_cours as _radar_en_cours
        _rec = _radar_en_cours(insee)
        if _rec:
            en_cours = _rec
    except Exception:  # noqa: BLE001 - le radar ne bloque jamais la fiche
        pass
    libelle = (f"{document_servi} — {fait_foi}" if fait_foi else document_servi)
    return {"idurba": c.get("idurba"), "horizon": horizon, "statut": statut,
            "approbation_sudocuh": _appro.isoformat() if _appro else None,
            "libelle": libelle, "note": note, "cadence": "révisions (périodique)",
            # M40 : exposition en 3 temps (front). fait_foi_ok = booléen honnête.
            "document_servi": document_servi, "fait_foi": fait_foi, "en_cours": en_cours,
            "action": action, "fait_foi_ok": statut in ("a_jour", "annule_partiel", "opposabilite_en_attente")}


def _radar_proc(idu: str, tier: str | None) -> dict | None:
    """M41 — bloc RADAR procédures PLU de la parcelle (point de calcul unique labuse.veille_plu) :
    synthèse commune + sursis (si armé) + veille AU (si déclassée AU/zone-fermée). None si rien."""
    try:
        from ..veille_plu import radar_parcelle
        return radar_parcelle(idu, tier)
    except Exception:  # noqa: BLE001 - le radar ne bloque jamais la fiche
        return _bloc_indisponible("radar_procedure")   # M125 — panne ≠ absence


def _pm_dirigeant(db: Session, siren: str | None) -> dict | None:
    """Dirigeant AÎNÉ (personne physique) de la société au RNE (INPI, table `pm_dirigeants`) :
    nom + âge EXACT, pour la ligne « Dirigeant » de la fiche §1 Identité. On prend l'individu daté
    le plus âgé (date de naissance la plus ancienne) — le même qui porte le signal succession.
    None si aucun individu daté connu : la fiche n'affiche alors RIEN (jamais un tiret). SAVEPOINT :
    table absente en base de test n'avorte pas la fiche."""
    if not siren:
        return None
    try:
        with db.begin_nested():
            # CHASSE-INVARIANTS-FIX-1 Lot 6 (E-05) — garde-fou de bornes [18;110] à la SOURCE. Les
            # dates de naissance INPI aberrantes (1909/1911, ou futures) produisaient des âges 0/4/
            # 13/114/117 servis bruts. On préfère l'aîné PLAUSIBLE (18-110) ; à défaut, on garde le
            # nom mais l'âge devient inconnu (NULL → « âge inconnu » à l'affichage, jamais un chiffre
            # impossible). ORDER BY « âge plausible d'abord, puis le plus âgé ».
            # FICHE-20-FIX-1 A4 — `date_naissance` est servie par la sous-requête : l'ORDER BY extérieur
            # la référençait sans qu'elle y soit (UndefinedColumn à chaque fiche → ligne jamais affichée).
            r = db.execute(text(
                "SELECT nom, prenoms, age, role_entreprise FROM ("
                "  SELECT nom, prenoms, date_naissance, role_entreprise, "
                "         date_part('year', age(to_date(date_naissance, 'YYYY-MM')))::int AS age "
                "  FROM pm_dirigeants "
                "  WHERE siren = :s AND type_personne = 'INDIVIDU' AND date_naissance IS NOT NULL) d "
                "ORDER BY (age BETWEEN 18 AND 110) DESC, date_naissance ASC LIMIT 1"),
                {"s": siren}).mappings().first()
    except Exception:  # noqa: BLE001 — jamais un 500, mais l'échec est VU (plus avalé en silence)
        logging.getLogger("labuse.fiche").warning("fiche · dirigeant indisponible pour le SIREN %s", siren, exc_info=True)
        return None
    if not r:
        return None
    nom = " ".join(x for x in [(r["prenoms"] or "").strip(), (r["nom"] or "").strip()] if x).strip()
    if not nom:
        return None
    # Décision Vic (02/12) — l'âge reste servi et affiché (borné [18;110], sinon « âge inconnu »), avec la
    # FONCTION lue au registre RNE (FICHE-20-FIX-2 : libellé de la source, « fonction non précisée au RNE »).
    age = r["age"]
    age = int(age) if age is not None and 18 <= age <= 110 else None   # hors bornes → « âge inconnu »
    from ..roles_rne import fonction_rne
    return {"nom": nom, "age": age, "fonction": fonction_rne(r["role_entreprise"])}


def _pm_etat_societe(db: Session, siren: str | None) -> dict | None:
    """M43 — état PUBLIC de la SOCIÉTÉ propriétaire (PM ONLY, niveau société) : cessée / radiée /
    procédure collective, chacun Sourcé + daté. C'est un FAIT public d'entreprise — on le DIT, on
    n'en déduit RIEN à l'écran (pas de vigilance, pas de badge, pas de filtre). None si société
    saine / absente. RGPD : jamais la personne (dirigeants NON lus). SAVEPOINT : table absente en
    base de test n'avorte pas la fiche."""
    if not siren:
        return None
    try:
        with db.begin_nested():
            etats = []
            # CHASSE-DONNEES-FIX-1 (Lot 5, D-46) — l'état « cessée » de l'UNITÉ LÉGALE (état
            # administratif C, recherche-entreprises) est désormais servi : SIRENE n'ingère que les
            # établissements actifs, on ne pouvait pas le lire là. Fait public, daté de la dernière
            # mise à jour INSEE.
            _etat_ul, _etat_maj = _etat_unite_legale(db, siren)
            if _etat_ul == "C":
                # CORRECTION-5 — même libellé que Successions / Courrier / Blocs / Scan (point unique
                # `societe_etat.libelle`) : « société radiée le 02/10/2024 » (date de cessation INSEE).
                from ..societe_etat import etat_societe as _es, libelle as _es_lib
                _e = _es(db, siren)
                etats.append({"type": "cessée", "date": _e.get("date_fermeture") or (_etat_maj or "")[:10] or None,
                              "libelle": ((_es_lib(_e) or "société radiée")
                                          + (f" (état administratif C, mise à jour INSEE {_etat_maj[:10]})"
                                             if _etat_maj else " (état administratif C)")),
                              "source": "recherche-entreprises (INSEE)", "etiquette": "Sourcé"})
            # CHASSE-DONNEES-FIX-1 (Lot 5, D-47/D-51) — radiation / procédure collective lues de la
            # table BODACC VIVANTE (`bodacc_procedures`, resynchronisée) et PLUS de `bodacc_annonces_owner`
            # (gelée au 2026-07-09) : l'état société retardait de 22 mois (SCI FREYNEAU 820034122).
            _bp = db.execute(text(
                "SELECT lower(string_agg(DISTINCT coalesce(famille_jugement,''), ' ')) AS familles, "
                "       max(date_annonce)::text AS d FROM bodacc_procedures WHERE siren = :s"),
                {"s": siren}).mappings().first()
            if _bp and _bp["d"]:
                if "radiation" in (_bp["familles"] or ""):
                    etats.append({"type": "radiée", "date": _bp["d"],
                                  "libelle": f"radiée le {_bp['d']}", "source": "BODACC", "etiquette": "Sourcé"})
                else:
                    etats.append({"type": "procédure collective", "date": _bp["d"],
                                  "libelle": f"procédure collective (dernière annonce {_bp['d']})",
                                  "source": "BODACC", "etiquette": "Sourcé"})
    except Exception:  # noqa: BLE001 — jamais bloquant pour la fiche
        return None
    if not etats:
        return None
    return {"etats": etats,
            "libelle": "Société propriétaire : " + " ; ".join(e["libelle"] for e in etats) + ".",
            "note": "Fait public d'entreprise (état de la société) — information de contexte, aucune déduction."}


def _etat_unite_legale(db: Session, siren: str | None) -> tuple[str | None, str | None]:
    """CHASSE-DONNEES-FIX-1 (Lot 5, D-46) — l'état administratif de l'UNITÉ LÉGALE (A actif / C cessé).
    CORRECTION-5 — délégué au POINT UNIQUE `societe_etat.etat_societe` (même cache owner_enrichment,
    même dernière ligne) : rend (A|C|None, date de mise à jour INSEE) comme avant (affichage inchangé)."""
    from ..societe_etat import etat_societe
    e = etat_societe(db, siren)
    code = {"cessee": "C", "active": "A"}.get(e["etat"])
    return (code, e["date_maj_insee"]) if code else (None, None)


def _sql_pmp(db: Session, alias: str) -> str:
    """CORRECTION-1 — fragment « `alias` est PROPRIÉTAIRE » (famille P/X/U/N/B/V) pour les jointures
    de la liste, de la carte et de la shortlist : point unique `proprietaire_servi`."""
    from ..proprietaire_servi import sql_pm_proprietaire
    return sql_pm_proprietaire(db, alias)


def _pm_block(db: Session, idu: str) -> dict | None:
    """CHASSE-DONNEES-FIX-1 (C-19) — LE bloc propriétaire PERSONNE MORALE (DGFiP + SIRENE/BODACC),
    point unique partagé par la fiche premium (_q_v2_fiche) ET le payload legacy (_build_fiche →
    export md/html, Copilote). L'export affichait « Propriétaire inconnu » (prospection CRM) alors
    que la PM était connue — désormais il lit CE bloc. None si aucune PM. RGPD : PM uniquement.

    CORRECTION-1 — le propriétaire vient du point UNIQUE `proprietaire_servi.proprietaire_parcelle` :
    `denomination`/`siren` désignent TOUJOURS le PROPRIÉTAIRE (famille P/X/U/N/B/V). Un titulaire qui
    n'est pas propriétaire (gérant, syndic, emphytéote, preneur…) n'est plus servi comme tel :
    `est_proprietaire=False`, `denomination=None`, et le titulaire est rendu à part
    (`titulaire_non_proprietaire`) avec son droit. Base non basculée (droit inconnu) : comportement
    d'avant, `est_proprietaire=None` (rien n'est affirmé)."""
    from ..proprietaire_servi import (MENTION_PROPRIETAIRE_NON_IDENTIFIE, STATUT_AUCUNE, STATUT_INCONNU,
                                      STATUT_NON_PROPRIETAIRE, proprietaire_parcelle, role_titulaire)
    _ps = proprietaire_parcelle(db, idu)
    if _ps["statut"] == STATUT_AUCUNE:
        return None
    from ..proprietaire_servi import note_millesimes_classement
    _note = note_millesimes_classement(db)   # runbook : propriétaire servi vs classement (photo précédente)
    _autres = [{"siren": t.get("siren"), "denomination": t.get("denomination"),
                "droit_code": t.get("droit_code"), "droit_label": t.get("droit_label")}
               for t in _ps["autres_titulaires"]]
    if _ps["statut"] == STATUT_NON_PROPRIETAIRE:
        _t = _ps["titulaire_principal"] or {}
        return {"denomination": None, "siren": None, "groupe": None, "groupe_label": None,
                "est_proprietaire": False, "proprietaire_public": False,
                "titulaire_non_proprietaire": {
                    "denomination": _t.get("denomination"), "siren": _t.get("siren"),
                    "droit_code": _t.get("droit_code"), "droit_label": _t.get("droit_label")},
                # Le titulaire RESTE affiché, avec son VRAI rôle (« Emphytéote : X »), jamais comme propriétaire.
                "role_titulaire": role_titulaire(_t),
                "mention": MENTION_PROPRIETAIRE_NON_IDENTIFIE,
                "libelle": f"{role_titulaire(_t)} — {MENTION_PROPRIETAIRE_NON_IDENTIFIE}",
                "autres_titulaires": _autres, "note_classement": _note}
    _src = _ps["proprietaire_pm"] if _ps["statut"] != STATUT_INCONNU else _ps["titulaire_principal"]
    pm = {k: _src.get(k) for k in ("denomination", "siren", "groupe", "groupe_label")}
    pm["est_proprietaire"] = None if _ps["statut"] == STATUT_INCONNU else True
    pm["droit_code"], pm["droit_label"] = _src.get("droit_code"), _src.get("droit_label")
    pm["autres_titulaires"] = _autres
    pm["note_classement"] = _note
    if pm and pm.get("siren"):
        pm["etat_societe"] = _pm_etat_societe(db, pm["siren"])   # M43 — fait public société (PM only)
        pm["identite"] = _pm_identite(db, pm["siren"])           # RETOURS-11F3 F11 — activité/siège/date/état
        pm["dirigeant"] = _pm_dirigeant(db, pm["siren"])         # dirigeant aîné RNE (nom + âge exact)
    if pm:
        # CHASSE-FIX-2 (C35) — propriétaire PUBLIC (badge fiche), MÊME règle DGFiP (groupes 1-4/9)
        # que la liste et le filtre d'exclusion : un seul endroit décide « public ».
        from ..proprietaire_type import PUBLIC_DGFIP_GROUPES
        pm["proprietaire_public"] = pm.get("groupe") in PUBLIC_DGFIP_GROUPES
        # RETOURS-11F3 F11 — « Personnes morales non remarquables » est le NOM du fichier DGFiP, pas une
        # phrase client. On sert une étiquette humaine ; le nom de fichier ne s'affiche jamais.
        gl = (pm.get("groupe_label") or "")
        if "non remarquable" in gl.lower():
            pm["groupe_label"] = "Personne morale — fichier DGFiP"
    return pm


def _pm_identite(db: Session, siren: str | None) -> dict | None:
    """RETOURS-11F3 F11 — carte d'identité PUBLIQUE de la société propriétaire (PM only), lue de
    SIRENE (open data) : activité (APE + libellé), établissement (adresse), date de création, état
    actif. Fait public d'entreprise, jamais une personne (RGPD). None si SIREN inconnu de SIRENE.
    SAVEPOINT : table absente en base de test n'avorte pas la fiche.

    CHASSE-FIX-3 (C3-08) — la clé `siege` porte l'ADRESSE de l'établissement 974 le plus ancien
    actif (SIRENE géolocalisé ne couvre que La Réunion et n'a pas le drapeau établissement-siège) ;
    départagée par SIRET pour être DÉTERMINISTE. Le front l'affiche « Établissement », pas « Siège »."""
    if not siren:
        return None
    try:
        with db.begin_nested():
            row = db.execute(text(
                "SELECT naf, adresse, commune, date_creation, actif, tranche_effectif "
                "FROM sirene_etablissements WHERE siren = :s "
                # CHASSE-FIX-3 (C3-08) — `siret` (clé primaire) en DERNIER départage : sans lui, une PM
                # à plusieurs établissements ex æquo (EDF, 17 établissements, mêmes actif+date_creation)
                # rendait un établissement DIFFÉRENT d'un appel à l'autre (fiche non déterministe).
                "ORDER BY actif DESC NULLS LAST, date_creation ASC NULLS LAST, siret ASC LIMIT 1"),
                {"s": siren}).mappings().first()
    except Exception:  # noqa: BLE001 — bloc additif, jamais bloquant pour la fiche
        return None
    if not row:
        return None
    from ..naf_labels import label as _naf_label
    # CHASSE-DONNEES-FIX-1 (Lot 5, D-46) — « actif » = état de l'UNITÉ LÉGALE (owner_enrichment),
    # pas la présence d'un établissement SIRENE (qui n'ingère que les actifs → ne peut jamais dire
    # « cessée »). État C connu → actif=False. État inconnu → on retombe sur sirene_etablissements.
    _etat_ul, _etat_maj = _etat_unite_legale(db, siren)
    if _etat_ul == "C":
        actif = False
    elif _etat_ul == "A":
        actif = True
    else:
        actif = bool(row["actif"]) if row["actif"] is not None else None
    return {
        "ape": row["naf"],
        "activite": _naf_label(row["naf"]) if row["naf"] else None,
        "siege": row["adresse"], "siege_commune": row["commune"],
        "date_creation": row["date_creation"].isoformat() if row["date_creation"] else None,
        "actif": actif,
        "etat_administratif": _etat_ul,   # 'A' | 'C' | None (unité légale, recherche-entreprises)
        "etat_maj": _etat_maj,
        "annuaire_url": f"https://annuaire-entreprises.data.gouv.fr/entreprise/{siren}",
        "source": "SIRENE (INSEE, open data) · état société : recherche-entreprises",
    }


# KELFONCIER-FIX-1 (Lot H) — libellés INSEE des tranches d'effectif salarié (jamais l'effectif exact).
_TRANCHE_EFFECTIF = {
    "00": "0 salarié", "01": "1 à 2 salariés", "02": "3 à 5 salariés", "03": "6 à 9 salariés",
    "11": "10 à 19 salariés", "12": "20 à 49 salariés", "21": "50 à 99 salariés",
    "22": "100 à 199 salariés", "31": "200 à 249 salariés", "32": "250 à 499 salariés",
    "41": "500 à 999 salariés", "42": "1 000 à 1 999 salariés", "51": "2 000 à 4 999 salariés",
    "52": "5 000 à 9 999 salariés", "53": "10 000 salariés et plus",
}
_ETAB_FICHE_CAP = 25   # plafond d'affichage (une adresse partagée peut porter des centaines d'établissements)


def _etablissements_block(db: Session, idu: str) -> dict | None:
    """KELFONCIER-FIX-1 (Lot H) — « Établissements sur la parcelle » (fiche §3 Bâti). Lit la table
    matérialisée `etablissement_parcelle` (rattachement BAN, précision « adresse » seulement) jointe à
    SIRENE : nom · NAF fin · tranche d'effectif · état, plus le régime collectif BODACC (même lecture
    que Scan patrimoine / fiche §1). Nom MASQUÉ si `diffusible=false` (RGPD). None si aucun établissement."""
    if db.execute(text("SELECT to_regclass('etablissement_parcelle') IS NULL")).scalar():
        return None
    total = db.execute(text("SELECT count(*) FROM etablissement_parcelle WHERE idu = :i"),
                       {"i": idu}).scalar() or 0
    if not total:
        return None
    rows = db.execute(text(
        """SELECT s.siret, s.siren, s.denomination, s.enseigne, s.naf, s.tranche_effectif,
                  s.actif, s.diffusible, ep.precision
             FROM etablissement_parcelle ep
             JOIN sirene_etablissements s ON s.siret = ep.siret
            WHERE ep.idu = :i
            ORDER BY s.tranche_effectif DESC NULLS LAST, s.denomination NULLS LAST
            LIMIT :lim"""), {"i": idu, "lim": _ETAB_FICHE_CAP}).mappings().all()
    from ..naf_labels import label as _naf_label
    # régime collectif BODACC (radiation / procédure collective) par SIREN — une seule requête groupée.
    sirens = sorted({r["siren"] for r in rows if r["siren"]})
    regime: dict[str, dict] = {}
    if sirens:
        for b in db.execute(text(
            "SELECT siren, famille, max(date_annonce)::text AS d FROM bodacc_annonces_owner "
            "WHERE siren = ANY(:s) AND famille IN ('radiation','pcl') GROUP BY siren, famille"),
                {"s": sirens}).mappings().all():
            lib = (f"radiée le {b['d']}" if b["famille"] == "radiation"
                   else f"procédure collective (annonce {b['d']})")
            regime[b["siren"]] = {"type": "radiée" if b["famille"] == "radiation" else "procédure collective",
                                  "libelle": lib, "source": "BODACC"}
    liste = []
    for r in rows:
        diffusible = bool(r["diffusible"])
        nom = (r["denomination"] or r["enseigne"]) if diffusible else None
        liste.append({
            "siret": r["siret"],
            "nom": nom or "Nom non diffusible (RGPD)",
            "nom_masque": not diffusible,
            "naf": r["naf"], "naf_label": _naf_label(r["naf"]) if r["naf"] else None,
            "tranche_effectif": _TRANCHE_EFFECTIF.get(r["tranche_effectif"] or "", None),
            "actif": bool(r["actif"]),
            "precision": r["precision"],   # qualite_xy INSEE (11/12), dit au client
            "regime_collectif": regime.get(r["siren"]),
        })
    return {"n": int(total), "affiches": len(liste), "liste": liste,
            "note": ("Rattachement par l'adresse BAN (précision « adresse » seulement — « voie » et "
                     "« commune » ne sont pas rattachés). Nom masqué si l'unité est non diffusible."),
            "source": "INSEE SIRENE (établissements actifs) · BAN (rattachement) · BODACC (régime collectif)"}


def _historique_site(db: Session, idu: str) -> dict | None:
    """M42 — « Sur cette parcelle » (historique permis + caducité). None si rien. Jamais bloquant.
    SAVEPOINT (idiome fraicheur.py) : une table/colonne absente (base de test) n'avorte pas la TX fiche."""
    try:
        from .site_voisinage import historique_permis
        with db.begin_nested():
            return historique_permis(db, idu)
    except Exception:  # noqa: BLE001
        return _bloc_indisponible("historique_site")   # M125 — panne ≠ absence


def _voisinage_proche(db: Session, idu: str) -> dict | None:
    """M42 — « Autour, à moins de 100 m » (ventes DVF + permis, 36 mois). None si rien. Jamais bloquant.
    SAVEPOINT : une table/colonne absente (base de test) n'avorte pas la TX fiche."""
    try:
        from .. import marche_service          # M73-B Volet C — point d'appel UNIQUE (profil 100 m M38)
        with db.begin_nested():
            return marche_service.marche_dvf(db, idu, profil=marche_service.DVF_VOISINAGE_100M)
    except Exception:  # noqa: BLE001
        return _bloc_indisponible("voisinage_proche")   # M125 — panne ≠ absence


# KELFONCIER-FIX-1 (Lot A) — libellé LISIBLE du statut d'ouverture d'une zone AU (parcel_au_statut).
# « ouverte » n'est jamais marqué (les zones documentées-ouvertes ne sont pas dans la table) : la table
# ne porte QUE les cas à risque. On rend donc le statut réel de chaque classe, en clair.
_AU_STATUT_LIBELLE = {
    "conditionnelle_operation": "constructible sous condition d'une opération d'aménagement d'ensemble",
    "au_sous_plancher": "ouverture sous condition (phasage / plancher) — à confirmer",
    "declasse_au_fermee": "fermée — une modification du PLU est requise pour ouvrir la zone",
    "declasse_au_statut_inconnu": "statut d'ouverture non déterminé (phasage 2AU → 1AU à confirmer)",
    "générique": "statut d'ouverture non déterminé (zone non calibrée)",
}
#: classes qui EMPÊCHENT de construire tant que la zone n'est pas ouverte. CHASSE-FIX-1 (C06) :
#: source unique dans faisabilite.au_differe (doctrine « différée, pas exclue » — la capacité
#: reste calculée, les lecteurs la présentent « après ouverture »).
from ..faisabilite.au_differe import AU_CLASSES_DIFFEREES as _AU_CLASSES_BLOQUANTES  # noqa: E402


def _au_ouverture_block(db: Session, idu: str) -> dict | None:
    """KELFONCIER-FIX-1 (Lot A) — statut d'OUVERTURE de la zone AU de la parcelle (moteur
    `parcel_au_statut`, déjà peuplé mais jamais exposé en clair). Renvoie {classe, statut, zone_lib,
    motif (citation du règlement), bloquant}. None si la parcelle n'est pas en zone AU marquée."""
    r = db.execute(text(
        "SELECT classe, zone_lib, motif FROM parcel_au_statut WHERE idu = :i"),
        {"i": idu}).mappings().first()
    if not r:
        return None
    from ..faisabilite.au_ouverture import OUVERTURE_FERMEE, zone_regime
    from ..faisabilite.constructibilite import DECLASSE_AU_FERMEE
    regime = zone_regime(idu[:5], r["zone_lib"]) or {}
    classe, motif, statut = r["classe"], r["motif"], None
    if regime.get("ouverture") == OUVERTURE_FERMEE and regime.get("motif"):
        # La table matérialisée peut encore porter la calibration précédente.
        classe, motif, statut = DECLASSE_AU_FERMEE, regime["motif"], regime.get("statut")
    return {
        "classe": classe,
        "statut": statut or _AU_STATUT_LIBELLE.get(classe, "statut d'ouverture à confirmer"),
        "zone_lib": r["zone_lib"],
        "motif": motif,   # citation du règlement (au_ouverture.py), servie telle quelle
        # 02/12 — condition EXACTE d'une zone ouverte sous condition (calibrage), None si non calibrée
        "condition": regime.get("condition") if classe not in _AU_CLASSES_BLOQUANTES else None,
        "bloquant": classe in _AU_CLASSES_BLOQUANTES,
        "source": "LABUSE — moteur d'ouverture AU (règlement PLU calibré)",
    }



# CHASSE-FIX-1 (C27) — PLU dépublié du GPU (contentieux/retrait) : AUCUN mécanisme n'existait,
# la fiche servait zone et règles comme un PLU vivant. Liste entretenue (config/plu_depublies.yaml,
# même doctrine que rnu_communes.yaml) ; la note voyage sur le bloc règlement (fiche + PDF miroir).
def _plu_depublie(commune: str | None) -> bool:
    global _PLU_DEPUBLIES
    if _PLU_DEPUBLIES is None:
        try:
            import yaml as _yaml
            from .. import config as _cfg
            _doc = _yaml.safe_load(open(_cfg._repo_root() / "config" / "plu_depublies.yaml")) or {}
            _PLU_DEPUBLIES = frozenset(_doc.get("depublies") or [])
        except Exception:  # noqa: BLE001 — fichier absent : aucun dépublié
            _PLU_DEPUBLIES = frozenset()
    return (commune or "") in _PLU_DEPUBLIES


_PLU_DEPUBLIES: frozenset | None = None


def _mixite_fiche_block(db: Session, commune: str | None, zone: str | None) -> dict | None:
    """OUTIL-ASSEMBLAGE-FIX-6 (LOT 1/3) — SOURCE UNIQUE de la clause de mixité AFFICHÉE sur la fiche, la
    MÊME que le moteur de bilan (`_zone_mixite_regle`). Priorité au leaf `resolve_zone().mixite` (plu_zonage,
    qui porte seuil_m2/statut/produits, cas des 9 zones de Saint-Denis déjà calibrées et de Saint-Paul) ;
    repli sur la résolution par destinations (plu_destinations), pour les clauses qui N'Y vivent PAS — la
    zone Saint-Denis Uavap, que la fiche affichait « aucune clause validée » alors que le bilan la connaît."""
    from ..faisabilite.bilan import _zone_mixite_regle
    from ..faisabilite.zonage import resolve_zone
    rules = resolve_zone(zone, commune) if zone else None
    mx = getattr(rules, "mixite", None)
    if isinstance(mx, dict) and mx.get("statut") == "valide" and mx.get("quota_pct") is not None:
        return mx
    reg = _zone_mixite_regle(commune, zone, rules)
    if reg and reg.get("quota_pct") is not None and (reg.get("seuil_logements") or reg.get("seuil_m2")):
        _prod = reg.get("produits")
        return {"statut": "valide", "quota_pct": reg.get("quota_pct"),
                "seuil_logements": reg.get("seuil_logements"), "seuil_m2": reg.get("seuil_m2"),
                "produits": (_prod if isinstance(_prod, list) else None),
                "article": reg.get("article"), "page_pdf": reg.get("page_pdf"),
                "citation": reg.get("citation")}
    # OUTIL-ASSEMBLAGE-FIX-8 (LOT 2) — commune à RÉGIME SECTEUR SMS (Saint-Paul : seuil haut 1 800 m²,
    # quota 30 % portés par les HYPOTHÈSES de la commune, pas par un leaf par zone). `_zone_mixite_regle`
    # y porte l'article/la page/la citation mais PAS de quota structuré → la fiche affichait « Aucune
    # clause » alors que le bilan cite 30 % (audit bloquant 2). On construit ici la MÊME clause que le
    # bilan : quota = pct_lls, seuil = seuil haut, produits LLTS/LLS/PLS, source = article/page/citation
    # de la zone. Gardé aux zones réellement en livret de mixité (reg non None : U1–U6/AU1–AU6).
    if reg:
        from ..faisabilite.engine import Hypotheses
        hyp = Hypotheses.charger(commune)
        s_haut = float(getattr(hyp, "mixite_sdp_seuil_haut_m2", 0.0) or 0.0)
        if s_haut > 0 and hyp.pct_lls:
            return {"statut": "valide", "quota_pct": float(hyp.pct_lls),
                    "seuil_logements": None, "seuil_m2": s_haut,
                    "produits": ["LLTS", "LLS", "PLS"],
                    "article": reg.get("article") or getattr(hyp, "mixite_article", None),
                    "page_pdf": reg.get("page_pdf"), "citation": reg.get("citation")}
    return mx   # inchangé (None / propose) pour les zones sans clause validée


def _reglement_plu_block(db: Session, idu: str, commune: str) -> dict | None:
    """M9 lot 2 — lien règlement PLU par zone. Croise plu_gpu_zone au centroïde/emprise
    de la parcelle → (zone, idurba) → référence article/page (config/plu_<commune>.yaml).
    Repli propre si la commune n'est pas outillée (cf. plu_reglement.reglement_block)."""
    from ..plu_reglement import reglement_block
    # GB-022 — PONDÉRATION PAR AIRE : `ST_Intersects` seul listait les zones EFFLEURÉES au bord (part
    # ~0 %) comme des références égales, en ordre alphabétique (une zone à 0 % pouvait passer en tête).
    # On calcule la PART de recouvrement (aire d'intersection / aire parcelle), on TRIE décroissant
    # (zone principale d'abord) et on écarte les zones sous le SEUIL (2 %) — en gardant TOUJOURS au moins
    # la dominante (une parcelle 100 % UD garde UD ; une 60/40 U/N garde les deux ; le contact de bord tombe).
    # PLU-FIX-1 (D2/D3) — les parts viennent de LA règle unique (`zone_servie.parts_zones`) : surfaces
    # sommées par code, zones de LA commune seulement, part ≥ 5 % ET (≥ 10 m² OU ≥ 50 %). La 1re zone est la zone
    # SERVIE (`zone_dominante`, la même que la carte/le Gabarit/le Copilote) — plus jamais un second
    # calcul ici (148 parcelles où la fiche et la carte se contredisaient ; zone d'une commune voisine
    # servie à une commune au RNU). Commune sans zone qualifiée → aucune zone (zones = []).
    from ..faisabilite.zone_servie import parts_zones, zone_dominante as _zdom
    _parts = parts_zones(db, [idu]).get(idu, [])
    zones = [{"zone": z["zone"], "libelle": z["libelle"], "idurba": z["idurba"],
              "part": round(z["pct"] / 100.0, 4)} for z in _parts]
    _pid0 = db.execute(text("SELECT id FROM parcels WHERE idu = :idu"), {"idu": idu}).scalar()
    _servie = _zdom(db, _pid0).zone if _pid0 else None
    if _servie and zones and zones[0]["zone"] != _servie:
        # la zone servie (matérialisée) passe en tête : une seule vérité entre fiche et carte
        zones.sort(key=lambda z: z["zone"] != _servie)
    try:
        block = reglement_block(zones, commune)
        # DESTINATIONS-1 (X4.2) — ligne « Destinations » par zone : principales autorisées,
        # interdites, seuil commerce, dépliable sous-destination par sous-destination (chacune
        # sourcée article/page/millésime). Lecture UNIQUE via plu.destinations ; commune non
        # calibrée = phrase explicite, jamais un silence.
        if block and block.get("zones"):
            from ..plu.destinations import zone_resume
            for ref in block["zones"]:
                ref["destinations"] = zone_resume(commune, ref.get("zone"))
            # FICHE-FIX-2 P4 / OUTIL-ASSEMBLAGE-FIX-6 (LOT 1/3) — clause de mixité de la zone DOMINANTE,
            # lue à la MÊME source que le moteur de bilan (`_mixite_fiche_block`). Avant, la fiche lisait le
            # seul leaf `resolve_zone().mixite` (plu_zonage) et ratait les clauses qui ne vivent QUE dans
            # plu_destinations (Saint-Denis Uavap) : elle affichait « aucune clause validée » alors que le
            # moteur renvoyait l'article Uavap.2, p. 27, 30 logts → 15 % (audit bloquant 2).
            block["mixite"] = (_mixite_fiche_block(db, commune, block["zones"][0].get("zone"))
                               if block["zones"] else None)
            # FRONT-CHIFFRES-2 (F01a) — la FAMILLE de la zone dominante et le verdict de
            # constructibilité NEUVE viennent désormais de la CASCADE (moteur zone_servie, famille
            # via labuse_zone_famille sur le subtype GPU), PLUS de la regex front sur le libellé. La
            # valeur servie est EXACTEMENT celle du Pré-dossier / de la garde SDP résiduelle — une
            # seule vérité. `constructible_neuf` : None si famille inconnue, sinon famille ∉ (A, N).
            from ..faisabilite.zone_servie import zone_dominante
            _pid = db.execute(text("SELECT id FROM parcels WHERE idu = :idu"), {"idu": idu}).scalar()
            _zs = zone_dominante(db, _pid) if _pid else None
            _fam = _zs.zone_fam if _zs else None
            block["zone_famille"] = _fam
            block["constructible_neuf"] = (_fam not in ("A", "N")) if _fam else None
            # FRONT-CHIFFRES-2 (F21) — le drapeau « à cheval » (aucune zone ≥ SEUIL_A_CHEVAL_PCT)
            # vient de la cascade, plus du seuil 0,9 recalculé au front sur les parts.
            block["a_cheval"] = _zs.a_cheval if _zs else None
        # CHASSE-FIX-1 (C27) — le dépublié est DIT, jamais servi comme un PLU vivant.
        if isinstance(block, dict) and _plu_depublie(commune):
            block["depublie"] = True
            block["depublie_note"] = ("PLU retiré du Géoportail de l'urbanisme (dépublication/"
                                      "contentieux) : règles citées du dernier état connu — "
                                      "à confirmer en mairie avant tout dépôt.")
        return block
    except Exception:  # noqa: BLE001 — jamais de 500 sur la fiche
        return _bloc_indisponible("reglement_plu")   # M125 — panne ≠ absence (même classe que les 7)


def _potentiel_a_batir(db: Session, idu: str) -> dict | None:
    """CLASSEMENT-USAGE-1 — le bloc « potentiel à bâtir » servi À LA FICHE, lu par la SEULE fonction
    `faisabilite.potentiel_batir` (la même pour listes/carte/Copilote/PDF). Jamais un re-calcul ici."""
    from ..faisabilite.potentiel_batir import potentiel_batir, POTENTIEL_ABSENT
    try:
        v = potentiel_batir(db, idu)
    except Exception:  # noqa: BLE001 — jamais de 500 sur la fiche (caches absents)
        db.rollback()
        return None
    return None if v == POTENTIEL_ABSENT else v


def _potentiel_transformation_block(db: Session, idu: str, commune: str | None = None) -> dict | None:
    """M9 lot 4 — indicateur « Potentiel de transformation » (fond de l'ancien outil Mutabilité).

    Alimenté par le ratio SDP consommée/autorisée déjà calculé (bloc D : parcel_residuel.
    pct_potentiel) et enrichi du signal SURÉLÉVATION (parcel_residuel_bati), qui n'est PAS
    couvert par le seul ratio SDP — cf. SYNTHESE-M9 (avant/après). None si aucune donnée
    résiduelle (repli propre : parcelle non bâtie / hors périmètre calcul)."""
    # EXPORTS-1 lot 3 (3.1/3.2) : la lecture de `parcel_residuel_bati` (table ORPHELINE, surélévation
    # au FAÎTAGE — le « ~6,6 m » de l'audit A3) est SUPPRIMÉE. La surélévation vient du moteur commun
    # (faisabilite/potentiel.surelevation — hauteur à l'ÉGOUT, repli faîtage dit) ; la SDP servie
    # passe par la garde de lecture ZONE-1 (dominante A/N → 0, cause dite).
    try:
        # CHASSE-FIX-2 (D03) — on LIT la cause au lieu de l'ignorer (« AND r.cause IS NULL » retiré).
        # Avant, une parcelle à cause (terrain_exigu, redhibitoire…) rendait r.* NULL → le bloc disait
        # « Marge SDP non calculée » (sdp ∅) pendant qu'Analyse LABUSE servait sdp 0 : MÊME fiche,
        # deux discours (71 225 parcelles bâties). On lit r.cause et on NOMME la raison (D04).
        row = db.execute(text(
            """SELECT p.id AS pid, r.pct_potentiel, r.sdp_residuelle_m2, r.sous_densite,
                      r.capacite_estimee, r.cause, zp.zone_fam, zp.zone_lib,
                      r.surface_terrain_m2 AS surface_run, r.computed_at AS run_computed_at,
                      r.assiette_source, r.hauteur_source, r.taux_emprise_pct,
                      p.contenance_m2 AS contenance_live, p.updated_at AS parcel_updated_at
                 FROM parcels p
                 LEFT JOIN parcel_residuel r ON r.parcel_id = p.id
                 LEFT JOIN parcel_zone_plu zp ON zp.idu = p.idu
                WHERE p.idu = :idu"""), {"idu": idu}).mappings().first()
        from ..faisabilite.potentiel import surelevation as _surelevation
        sur = _surelevation(db, row["pid"]) if row else None
        # SDP-UNIQUE-1 (A-001) — cause d'écartement du SCORING (hors_classement : forêt publique
        # inacquérable…) lue À PART et GARDÉE : un score_labuse absent (fixture/base sans scoring)
        # ne doit jamais faire planter la fiche (table absente → None, pas d'abort de transaction).
        sl_cause = None
        if row is not None and _score_labuse_ready(db):
            try:
                sl_cause = db.execute(text(
                    "SELECT cause FROM score_labuse WHERE run_label = :r AND parcel_id = :p"),
                    {"r": _score_labuse_run(), "p": row["pid"]}).scalar()
            except Exception:  # noqa: BLE001 — lecture annexe, jamais bloquante
                db.rollback()
                sl_cause = None
    except Exception:  # noqa: BLE001 — jamais de 500 sur la fiche (tables résiduel absentes)
        return _bloc_indisponible("potentiel_transformation")   # M125 — panne ≠ absence
    cause = row["cause"] if row else None
    # CHASSE-FIX-2 (D03/D04) — le bloc reste PRÉSENT quand la parcelle porte une cause (pour la
    # nommer), même sans surélévation : sans cela « exigu » n'apparaissait nulle part sur la fiche.
    if not row or (cause is None and row["pct_potentiel"] is None
                   and (sur or {}).get("possible") is None):
        return None
    # FAISABILITE-clip (Vic 24/09/2026) — garde « dominante A/N → 0 » RETIRÉE : parcel_residuel lu
    # TEL QUEL (l'assiette clippée du run servi porte déjà la portion U/AU des parcelles à cheval).
    sdp_servie = float(row["sdp_residuelle_m2"]) if row["sdp_residuelle_m2"] is not None else None
    pct = row["pct_potentiel"]
    # CHASSE-CALCULS-FIX-1 Lot 5 (E-B3) — MOTEUR DE SECOURS (`residuel_legacy`, parcelle que le
    # gabarit ne sert pas) : (1) AUCUN intermédiaire impossible n'est servi — un taux/pourcentage
    # > 100 % (ex. 607 %, 640 % vus à l'audit) est SUPPRIMÉ (None), jamais affiché comme un fait ;
    # (2) chaque chiffre de ce moteur porte la mention « estimation simplifiée ».
    # RESIDUEL-2 — le moteur de secours (inset uniforme) porte « estimation simplifiée », qu'il soit
    # QUALIFIÉ (`residuel_legacy_qualifie` : règles provablement appliquées) ou non : la géométrie
    # reste plus simple que le gabarit par côté. La qualification est portée par `assiette_source`
    # pour la couche de scoring, pas par ce libellé client.
    estimation_simplifiee = str(row["assiette_source"] or "").startswith("residuel_legacy")
    # SDP-UNIQUE-1 (E-007) — la SDP résiduelle « bâti conservé » DÉDUIT le bâti existant (emprise ×
    # niveaux). Quand la hauteur du bâti n'est ni mesurée au LiDAR ni déclarée en BD TOPO, le moteur
    # suppose R+1 (`hauteur_source='sans'`). On le DIT au client dès qu'il y a du bâti à déduire
    # (`taux_emprise_pct > 0`) : sinon la SDP restante est « hauteur du bâti supposée », pas mesurée.
    # (hauteur_source NULL = parcelle non constructible/hors-PLU, aucun bâti déduit → pas de mention.)
    hauteur_bati_supposee = (row["hauteur_source"] == "sans"
                             and (row["taux_emprise_pct"] or 0) > 0)
    if estimation_simplifiee and pct is not None and pct > 100:
        pct = None   # un « % consommé » > 100 du moteur simplifié n'est pas un fait servable
    if pct is None:
        # CHASSE-DOCS-FIX-1 (E-06) — le « % consommé > 100 » du moteur de secours a été supprimé
        # (None), MAIS une SDP résiduelle nulle = parcelle SATURÉE (densité consommée) : on TRANCHE
        # « saturée », jamais « Marge SDP non calculée » (qui contredit le bandeau de saturation du §10).
        if sdp_servie is not None and sdp_servie <= 0:
            niveau, libelle = "nul", "Densité autorisée atteinte ou dépassée"
        else:
            niveau, libelle = "indetermine", "Marge SDP non calculée"
    elif pct < 40:
        niveau, libelle = "fort", "Fort potentiel — parcelle en forte sous-densité"
    elif pct < 70:
        niveau, libelle = "modere", "Potentiel modéré — surface de plancher constructible restante, bâti conservé"
    elif pct < 100:
        niveau, libelle = "faible", "Potentiel faible — parcelle proche de sa densité autorisée"
    else:
        niveau, libelle = "nul", "Densité autorisée atteinte ou dépassée"
    # CHASSE-FIX-1 (C06) — zone AU à ouverture bloquée : la capacité reste calculée (doctrine
    # « différée, pas exclue », décision Vic) mais n'est JAMAIS présentée comme disponible.
    # Règle ET libellé uniques : faisabilite.au_differe (les mêmes pour Faisabilité/Gabarit/PDF/
    # Copilote) — la SDP servie ne change pas, seul le discours change.
    from ..faisabilite.au_differe import libelle_differe, statut_differe
    _diff = statut_differe(db, idu=idu)
    capacite_differee = _diff is not None
    if capacite_differee:
        niveau, libelle = "differe", libelle_differe(sdp_servie)
    # CHASSE-FIX-2 (D03/D04) — la parcelle PORTE une cause de non-retenue : on la NOMME (fin du
    # muet « Marge SDP non calculée ») et la SDP résiduelle servie est 0, cohérente avec Analyse
    # LABUSE (plus de contradiction intra-fiche). La raison FINE du terrain exigu (ppr_rouge/ER/
    # EBC/portion/reculs — RECETTE-1 A1) n'est pas écrite au run : on la recalcule LIVE ici (une
    # seule parcelle) pour « servir la raison déjà calculée » sans toucher au run.
    exigu_raison = None
    # PPR-PARTIEL-FIX-1 (étape B) — la partie HORS zone rouge d'une parcelle partiellement rouge
    # servie à 0 (None sauf gisement). SOURCE UNIQUE lue ensuite par la fiche, le Dossier (via
    # verdict_potentiel, qui imprime `libelle`) et le Copilote. Ne touche NI le score NI la SDP servie.
    hors_ppr_rouge = None
    if cause:
        from ..faisabilite.engine import cause_certaine, cause_libelle
        if cause == "terrain_exigu":
            try:
                from ..faisabilite.db import parcel_faisabilite, surface_hors_ppr_rouge
                _fres = parcel_faisabilite(db, row["pid"])
                exigu_raison = _fres[1].exigu_raison if _fres else None
                hors_ppr_rouge = surface_hors_ppr_rouge(db, row["pid"], faisa=_fres)
            except Exception:  # noqa: BLE001 — jamais de 500 sur la fiche ; repli « reculs »
                exigu_raison = None
                hors_ppr_rouge = None
        libelle = cause_libelle(cause, exigu_raison) or libelle
        # PPR-PARTIEL-FIX-1 — quand il reste >= 200 m² hors rouge, le libellé « terrain trop étroit une
        # fois retirée la zone rouge » (engine.py:313) est FAUX (il reste des milliers de m²). On sert
        # alors la vérité (droits 0 par prudence ; X m² hors rouge, à étudier) — MÊME phrase, MÊME chiffre
        # que le badge, via la source unique phrase_hors_ppr_rouge. En dessous de 200 m², l'ancien libellé
        # reste (le terrain est réellement exigu, il est vrai).
        if hors_ppr_rouge:
            from ..faisabilite.db import phrase_hors_ppr_rouge
            libelle = phrase_hors_ppr_rouge(hors_ppr_rouge)
        # CHASSE-FIX-2 (D03, arbitrage Vic) — deux familles :
        #  · CERTAINE (zone inconstructible, terrain exigu, habitat interdit, redhibitoire, capacité
        #    nulle) : verdict ferme → « exclu », on NOMME le 0 du run (jamais forcé : il est écrit) ;
        #  · IGNORANCE (zone non résolue, hors PLU, règle non validée, hauteur indispo…) : on ne SAIT
        #    pas → « indetermine », SDP ∅ (on écarte le 0 du dataset), cohérent C26/bande NC.
        if cause_certaine(cause):
            niveau = "exclu"
        else:
            niveau, sdp_servie = "indetermine", None
    # SDP-UNIQUE-1 (A-001 résidu) — le SCORING peut écarter une parcelle pour une cause que le
    # résiduel ne modélise pas (hors_classement : forêt publique / DPF / route — domaine inacquérable).
    # Le verdict LABUSE sert alors « aucune SDP exploitable » (app.py ~7001, cause → sdp None) ; l'EN-TÊTE
    # doit dire LA MÊME chose, sinon « SDP restante 196 m² » côtoie « écartée » sur la même fiche (le
    # contresens A-001/E-001 que Vic proscrit). On DÉFÈRE à l'écartement du scoring : une seule notion,
    # une seule valeur. (Le résiduel physique reste écrit au run ; c'est l'AFFICHAGE qu'on réconcilie.)
    if sl_cause and cause is None and sdp_servie is not None and sdp_servie > 0:
        from ..faisabilite.engine import cause_libelle as _cause_libelle_sl
        cause = sl_cause
        niveau = "exclu"
        sdp_servie = None
        libelle = _cause_libelle_sl(cause) or libelle
    # CLASSEMENT-USAGE-1 — RÉCONCILIATION finale avec le « potentiel à bâtir » (règle UNIQUE
    # `faisabilite.potentiel_batir`) : une zone FERMÉE à l'urbanisation ne sert JAMAIS de SDP sur la
    # fiche, même quand ni la cause résiduelle ni `au_differe` ne l'avaient attrapée. Cas 97422000AX1253
    # (2AUe, declasse_zone_fermee au cache de constructibilité, mais résiduel SANS cause et AU
    # `conditionnelle_operation`) : le run servi lui stockait 25 426 m² — bornés à 0 ici, à la lecture.
    try:
        from ..faisabilite.potentiel_batir import potentiel_batir as _pab_fn
        _pab = _pab_fn(db, idu)
    except Exception:  # noqa: BLE001 — réconciliation best-effort, jamais une 500
        _pab = None
    # On ne borne QUE les cas NON déjà traités : pas le « différé » AU (`au_differe` présente sa
    # capacité « ≈ N m² après ouverture », décision C06) ni le « exclu » (cause résiduelle, déjà ∅/0).
    # Reste le vrai angle mort du NU4-D : constructibilité FERMÉE (declasse_zone_fermee/non_constructible)
    # sur une parcelle SANS cause résiduelle — ex. 97422000AX1253 (2AUe). ∅ comme la tuile/le jumeau.
    if (_pab and _pab.get("rien_a_batir") and (sdp_servie or 0) > 0
            and niveau not in ("exclu", "differe")):
        sdp_servie = None
        niveau = "nul"
        libelle = _pab.get("libelle") or libelle
    # CHASSE-DOCS-FIX-1 (E-06) — sous un verdict de SATURATION (densité consommée), on ne sert PAS de
    # marge de surélévation positive : elle contredirait « déjà consommée » pour le lecteur (§10 tranche
    # une seule histoire). La hauteur du bâti reste dans « Le bien » ; c'est la MARGE qui est masquée ici.
    if niveau == "nul":
        sur = {}
    sur = sur or {}
    # RECETTE-9 T9 — le scénario de surélévation branché sur le LiDAR : la surélévation se décide à
    # l'ÉGOUT (bord de toit) vs la règle d'égout (cause de fond de E1). Le bâti BD TOPO est un faîtage
    # incertain ; quand le LiDAR HD a MESURÉ l'égout de cette parcelle, on l'utilise → la marge devient
    # une MESURE (« 3,4 m disponibles » cesse d'être une soustraction sur une estimation), nature « sourcé ».
    h_bati = sur.get("hauteur_bati_m")
    h_regle = sur.get("hauteur_regle_m")
    h_marge = sur.get("marge_m")
    h_possible = sur.get("possible")
    h_nature = "estimé"
    h_lidar_source = None
    h_contrainte = None                                      # RECETTE-10 T1 — la hauteur qui mord
    h_contraintes = None                                     # les deux calculs (égout ET faîtage)
    h_base = sur.get("base")
    from ..faisabilite.hauteur_lidar import hauteur_lidar_servie, discordance_hauteur
    _lid = hauteur_lidar_servie(db, idu)
    _disc = discordance_hauteur(_lid)   # DONNEES-FIX-1 lot A — même règle que la fiche §Bâti
    if _lid and (_lid.get("egout_m") is not None or _lid.get("faitage_m") is not None):
        # RECETTE-10 T1 — le LiDAR HD a MESURÉ égout ET faîtage : on retient les DEUX contraintes de
        # zone (règle d'égout vs égout mesuré, règle de faîtage vs faîtage mesuré) et on garde la plus
        # serrée. L'ancien code (T9) comparait l'égout MESURÉ à la règle de FAÎTAGE → marge gonflée du
        # double (7,0 au lieu de 3,1). Une règle d'égout ne se compare qu'à un égout, jamais au faîtage.
        from ..faisabilite.potentiel import surelevation_mesuree
        _sm = surelevation_mesuree(sur.get("he_regle_m"), sur.get("hf_regle_m"),
                                   _lid.get("egout_m"), _lid.get("faitage_m"))
        if _sm:
            h_nature = "sourcé"
            h_lidar_source = _lid["source"]
            h_marge = _sm["marge_m"]
            h_possible = _sm["possible"]
            h_contrainte = _sm["contrainte"]                 # « égout » | « faîtage »
            h_contraintes = _sm["contraintes"]
            h_regle = _sm["regle_m"]                          # la règle qui mord
            h_bati = _sm["mesure_m"]                          # la mesure qui mord
            h_base = f"{_sm['contrainte']} mesuré (LiDAR HD)"
    # RECETTE-11 A4 — un permis AUTORISÉ sur la parcelle APRÈS le survol peut avoir changé le bâti :
    # la mesure le dit (on compare à la date de survol, jamais à « permis récent »).
    # OUTIL-PERMIS-FIX-14 — la date d'autorisation est lue à la SOURCE `sitadel_permits.date` par la
    # fonction unique `permis_classe.permis_autorise_apres`, PLUS la table dérivée `p_model_permits`
    # (périmée : date de dépôt brute en date_autorisation + couples manquants → caveat daté FAUX, ex.
    # 97415000DP0016 annonçait « 28/08/2023 » pour un permis réel du 26/02/2020, antérieur au survol).
    from .. import permis_classe as _pc
    h_permis_posterieur = None
    if _lid and _lid.get("date_fin_survol"):
        _pp = _pc.permis_autorise_apres(db, idu, _lid["date_fin_survol"])
        if _pp:
            h_permis_posterieur = _pp.strftime("%d/%m/%Y")
    # PLU-EXCEPTIONS-1 Lot B — quand une exception au règlement POURRAIT changer le calcul (bande
    # depuis une limite, sous-secteur à valeur différente, majoration de hauteur…), on la SIGNALE
    # sous la capacité (« à vérifier »), avec renvoi vers §Urbanisme. Elle N'entre PAS dans le calcul
    # (Lot C) : c'est un drapeau de lecture, jamais une valeur appliquée.
    # DONNEES-FIX-1 point 4 — les exceptions `modifie_calcul=true` entrent désormais au moteur (même
    # système, zonage.appliquer_exceptions_calcul) : appliquées quand modélisables, sinon la parcelle
    # PORTE « règle non modélisée » (regles_non_modelisees) au lieu d'être approximée. exceptions_calcul
    # reste la liste affichée « à vérifier » ; regles_non_modelisees dit lesquelles ne sont pas déduites.
    exceptions_calcul: list[dict] = []
    regles_non_modelisees: list[dict] = []
    try:
        zlib = row["zone_lib"] if "zone_lib" in row.keys() else None
        if zlib and commune:
            from ..faisabilite.zonage import resolve_zone as _rz, appliquer_exceptions_calcul as _aec
            _zr = _rz(zlib, commune)
            for cle, lst in (getattr(_zr, "exceptions", None) or {}).items():
                for e in lst:
                    if e.get("modifie_calcul"):
                        exceptions_calcul.append({"regle": cle, "porte": e.get("porte"),
                                                  "article": e.get("article"), "page_pdf": e.get("page_pdf")})
            _, regles_non_modelisees = _aec(_zr, commune, zlib, None)
    except Exception:  # noqa: BLE001 — jamais de 500 sur la fiche
        exceptions_calcul = []
        regles_non_modelisees = []
    # CHASSE-CALCULS-FIX-1 Lot 3 (E-B1) — JAMAIS de mélange vif/gelé : la SDP est servie avec LA
    # surface qu'a utilisée le run (`surface_run`), pas la contenance vive. Si la contenance cadastrale
    # a changé depuis le calcul, on le DIT (ligne datée), sans retoucher la SDP (recalcul au prochain run).
    _surf_run = row.get("surface_run") if row else None
    _surf_live = row.get("contenance_live") if row else None
    _run_at = row.get("run_computed_at") if row else None
    _maj_at = row.get("parcel_updated_at") if row else None
    surface_calcul_note = None
    if _surf_run is not None and _surf_live is not None and int(_surf_run) != int(_surf_live):
        _d = _run_at.strftime("%d/%m/%Y") if _run_at else "?"
        surface_calcul_note = (f"Calcul du {_d} sur {int(_surf_run):g} m² ; surface cadastrale "
                               f"mise à jour depuis : {int(_surf_live):g} m² (recalcul au prochain run).")
    elif _surf_run is None and _run_at is not None and _maj_at is not None and _maj_at > _run_at:
        # run antérieur au lot (surface non écrite) : on signale la péremption via les horodatages.
        surface_calcul_note = (f"Calcul du {_run_at.strftime('%d/%m/%Y')} ; parcelle mise à jour "
                               f"le {_maj_at.strftime('%d/%m/%Y')} — chiffres susceptibles d'avoir "
                               "changé, recalcul au prochain run.")
    # FICHE-ORFEVRERIE-1 (Lot A, pt 7) — « COMMENT ON ARRIVE À N m² » : la chaîne lisible du résiduel
    # (surface → plafond d'emprise au sol → niveaux → SDP maximale − bâti conservé = SDP restante) +
    # l'ÉTAPE QUI LIMITE. Le run ne stocke que la SDP finale ; on recalcule la chaîne EN LECTURE SEULE
    # (compute_residuel) pour exposer les intermédiaires, et on ne l'attache QUE si elle retombe sur la
    # SDP servie (tolérance 1 m²) — jamais une chaîne qui contredirait le chiffre de tête.
    calcul = None
    if sdp_servie is not None and not estimation_simplifiee and cause is None and not capacite_differee:
        try:
            from ..faisabilite.residuel import compute_residuel as _compute_residuel
            # FIX-FINAL-1 (NU-E-003) — le run servi est calculé assiette CLIPPÉE ; ce recalcul
            # d'intermédiaires l'est AUSSI, sinon il divergeait du chiffre de tête et était écarté par
            # la garde 1 m². RESIDUEL-1 — plus de flag : `compute_residuel` est clippé par construction.
            _br = _compute_residuel(db, row["pid"])
            if (_br.get("disponible") and _br.get("sdp_residuelle_m2") is not None
                    and abs(float(_br["sdp_residuelle_m2"]) - float(sdp_servie)) <= 1.0):
                _empr = _br.get("emprise_constructible_m2")
                _sdp_exist = _br.get("sdp_existante_m2") or 0
                _sdp_max = _br.get("sdp_max_m2") or 0
                # L'étape limitante : le bâti déjà présent (il consomme ≥ 15 % de la SDP maximale) ou,
                # à défaut, le plafond d'emprise au sol (50 % du terrain) qui borne l'assise.
                _limitante = ("le bâti conservé (surface de plancher déjà existante)"
                              if _sdp_max and _sdp_exist >= 0.15 * _sdp_max
                              else "le plafond d'emprise au sol (règlement de zone)")
                calcul = {
                    "surface_m2": _br.get("surface_terrain_m2"),
                    "emprise_constructible_m2": _empr,
                    "niveaux_max": _br.get("niveaux_max"),
                    "sdp_max_m2": _sdp_max or None,
                    "emprise_batie_m2": _br.get("emprise_batie_m2"),
                    "niveaux_existants": _br.get("niveaux_existants"),
                    "sdp_existante_m2": _br.get("sdp_existante_m2"),
                    "sdp_residuelle_m2": _br.get("sdp_residuelle_m2"),
                    "etape_limitante": _limitante,
                }
        except Exception:  # noqa: BLE001 — la chaîne explicative ne casse jamais la fiche
            db.rollback()
            calcul = None
    # DOCS-1 (décision Vic) — PPR-PARTIEL, DERNIER MOT. Si la parcelle n'est fermée (cause résiduelle)
    # qu'à cause d'une zone rouge PPR PARTIELLE alors que le reste hors rouge est exploitable, le §10 ne
    # doit PAS dire « rédhibitoire couvrant toute la parcelle » : il dit la MÊME chose que l'Étude et que
    # le §risques (zone rouge retirée, le reste garde son potentiel). SOURCE UNIQUE verdict_ppr_partiel.
    ppr_partiel = False
    if cause and row is not None and row["zone_fam"] in ("U", "AU"):
        try:
            from ..faisabilite.db import verdict_ppr_partiel
            _ppr = verdict_ppr_partiel(db, row["pid"])
        except Exception:  # noqa: BLE001 — correction best-effort (savepoints internes), jamais une 500
            _ppr = None
        if _ppr:
            ppr_partiel = True
            cause = None
            niveau = "ppr_partiel"
            sdp_servie = None
            libelle = (f"Constructible sur la partie hors zone rouge du PPR "
                       f"({_ppr['pct_hors_rouge']} %) — zone rouge ({_ppr['pct_rouge']} %) retirée ; "
                       f"capacité à l'Étude de faisabilité")
            # On NE pose PAS `hors_ppr_rouge` ici : sa note §risques (« droits servis à 0 par prudence »)
            # contredirait « constructible », et le §risques porte déjà sa propre lecture PPR-partielle.
    return {
        "calcul": calcul,
        "niveau": niveau, "libelle": libelle,
        # DOCS-1 (décision Vic) — PPR-PARTIEL : les lecteurs de capacité (Dossier §SDP/vendable, Flash,
        # bloc_potentiel) RENVOIENT à l'Étude au lieu d'écrire « non calculable (capacité nulle) ».
        "ppr_partiel": ppr_partiel,
        # CHASSE-CALCULS-FIX-1 Lot 3 (E-B1) — surface DU RUN servie à côté de la SDP + note de péremption.
        "surface_calcul_m2": (int(_surf_run) if _surf_run is not None else None),
        "surface_actuelle_m2": (int(_surf_live) if _surf_live is not None else None),
        "surface_calcul_note": surface_calcul_note,
        # CHASSE-CALCULS-FIX-1 Lot 5 (E-B3) — chiffres issus du moteur de secours : mention explicite.
        "estimation_simplifiee": estimation_simplifiee,
        "estimation_simplifiee_note": ("Estimation simplifiée — le gabarit réglementaire (reculs par "
                                       "côté) n'est pas disponible pour cette parcelle ; capacité "
                                       "approchée, à affiner par une étude." if estimation_simplifiee else None),
        # SDP-UNIQUE-1 (E-007) — le client lit si la hauteur du bâti déduit a été MESURÉE
        # ('lidar'/'bdtopo') ou SUPPOSÉE R+1 ('sans'). `hauteur_bati_supposee` n'est vrai que
        # lorsqu'un bâti est effectivement retranché (taux d'emprise > 0).
        "hauteur_bati_source": row["hauteur_source"],
        "hauteur_bati_supposee": hauteur_bati_supposee,
        "hauteur_bati_supposee_note": ("Hauteur du bâti existant supposée R+1 (ni LiDAR ni BD TOPO) — "
                                       "la SDP restante « bâti conservé » est donc à confirmer."
                                       if hauteur_bati_supposee else None),
        # CHASSE-FIX-1 (C06) — capacité DIFFÉRÉE (zone AU non ouverte) : drapeau + détail de la
        # règle unique au_differe ; la SDP reste servie (≈ m² APRÈS ouverture), jamais « disponible ».
        "capacite_differee": capacite_differee,
        "capacite_differee_detail": _diff,
        "exceptions_calcul": exceptions_calcul,               # PLU-EXCEPTIONS-1 — drapeaux « à vérifier »
        "regles_non_modelisees": regles_non_modelisees,       # DONNEES-FIX-1 pt4 — exceptions non déduites que la parcelle PORTE
        "pct_consomme": pct,                                  # SDP consommée / autorisée (%)
        "pct_residuel": (max(0, 100 - pct) if pct is not None else None),
        "sdp_residuelle_m2": sdp_servie,
        # CHASSE-FIX-2 (D03/D04) — la cause structurée du run et sa raison fine (terrain exigu) sont
        # SERVIES (plus jamais None en présence d'une cause) ; `libelle` ci-dessus la nomme déjà.
        "cause": cause,
        "exigu_raison": exigu_raison,
        # PPR-PARTIEL-FIX-1 (étape B) — {hors_rouge_m2, pct} ou None. Surface de foncier BRUT hors zone
        # rouge PPR (reculs non appliqués, PAS une SDP) d'une parcelle partiellement rouge servie 0 pour
        # le motif ppr_rouge. Alimente le badge « à étudier » (fiche/Dossier/Copilote). JAMAIS en listing/
        # carte (non stockée) — c'est l'étape A qui décidera de la servir en masse, avec garde accès/tenant.
        "hors_ppr_rouge": hors_ppr_rouge,
        "sous_densite": row["sous_densite"],
        # PLU-CALIBRAGE-5 — la capacité est « Estimé » (jamais « Sourcé ») dès qu'une exception du
        # règlement n'est pas modélisée (regles_non_modelisees), même sur un run servi calibré. On
        # ne recalcule pas la SDP servie ; on rend seulement le badge honnête tout de suite.
        "capacite_estimee": bool(row["capacite_estimee"]) or bool(regles_non_modelisees),
        # EXPORTS-1 (3.2) : surélévation au MOTEUR COMMUN — hauteur à l'ÉGOUT, base dite
        # (repli faîtage seulement si l'égout n'est pas calibré, avec avertissement).
        "surelevation_possible": h_possible,
        "hauteur_bati_m": h_bati, "hauteur_regle_m": h_regle,
        "hauteur_base": h_base,
        "hauteur_marge_m": h_marge,
        # RECETTE-9 T9 — nature de la hauteur du bâti servie au scénario (« sourcé » LiDAR / « estimé » BD TOPO).
        "hauteur_nature": h_nature,
        # RECETTE-10 T1 — la contrainte qui mord (« égout »/« faîtage ») + les deux calculs, pour que
        # le rendu dise LAQUELLE des deux hauteurs limite la surélévation (jamais une règle sans son
        # unité en regard).
        "hauteur_contrainte": h_contrainte,
        "hauteur_contraintes": h_contraintes,
        "hauteur_faitage_lidar_m": (_lid["faitage_m"] if _lid else None),
        "hauteur_egout_lidar_m": (_lid["egout_m"] if _lid else None),
        "hauteur_source_lidar": h_lidar_source,
        # DONNEES-FIX-1 lot A — MÊME règle que la fiche §Bâti (`discordance_hauteur`, égout ↔ BD TOPO
        # + faîtage aberrant), plus jamais le faîtage↔BD TOPO qui s'allumait sur 16 % des bâtis. La
        # marge n'hérite du doute que si elle repose sur une MESURE LiDAR (nature « sourcé ») : un repli
        # BD TOPO ne peut pas être « discordant » avec lui-même.
        "hauteur_bdtopo_m": (_lid.get("hauteur_bdtopo_m") if _lid else None),
        "ecart_egout_bdtopo_m": _disc["ecart_egout_bdtopo_m"],
        "hauteur_discordante": bool(_disc["discordante"] and h_nature == "sourcé"),
        "hauteur_discordance_motif": (_disc["motif"] if h_nature == "sourcé" else None),
        # RECETTE-11 A3 — la date de survol LiDAR HD, servie AVEC la mesure (jamais une mesure sans date).
        "hauteur_survol": (_lid.get("survol") if _lid else None),
        # RECETTE-11 A4 — date d'un permis autorisé APRÈS le survol (mesure possiblement dépassée).
        "hauteur_permis_posterieur": h_permis_posterieur,
        "avertissement_surelevation": sur.get("avertissement"),
        # FICHE-ORFEVRERIE-1 (Lot C, pt 19) — plus de jargon interne « bloc D du modèle P » : on dit en
        # clair d'où vient le chiffre (ratio de densité + surélévation au moteur commun).
        "source": "Ratio de densité (surface de plancher consommée / autorisée) + surélévation au moteur "
                  "commun (règles PLU calibrées × bâti "
                  + ("LiDAR HD, hauteur à l'égout MESURÉE)" if h_nature == "sourcé"
                     else "BD TOPO, hauteur à l'égout)"),
        "note": "Remplace l'ancien mode carte « Mutabilité » : même donnée résiduelle, "
                "à la parcelle, complétée du signal surélévation.",
    }


# VITESSE-PROD-1 — CACHE DE FICHE par parcelle, versionné. La fiche est run-scopée et DÉTERMINISTE
# (vérifié : deux calculs successifs → md5 identiques) mais coûtait 238 requêtes SQL à CHAQUE clic
# (p95 13,7 s sous charge, CHASSE-3). Ce qui ne change qu'au run/à l'ingestion est servi depuis la
# mémoire : clé = (idu, run, run du score, VERSION DE FRAÎCHEUR). La version suit le mécanisme
# existant (registre data_sources : toute ingestion bump last_sync_at/updated_at ; + sel `tuyau_rev`
# des rebuilds de dérivées), relue au plus toutes les 60 s (single-flight, même motif que
# tiles._mvt_version) → une bascule change `run` (clé), une ingestion change la version ≤ 60 s après.
# LRU 128 fiches/worker (~75 Ko pièce ≈ ≤ 10 Mo). Sous pytest : cache INACTIF (les suites modifient
# la base entre deux appels de la même fiche — même précédent que protection._actif_sous_pytest).
_FICHE_CACHE: "_OrderedDict[tuple, dict]" = _OrderedDict()
_FICHE_CACHE_MAX = 128
_FICHE_LOCK = threading.Lock()
_FICHE_VER = {"v": "", "at": -1.0}
_FICHE_VER_TTL_S = 60.0
_FICHE_VER_LOCK = threading.Lock()
# EXPORTS-FIX-3 LOT 3 — RÉVISION DE CODE du CONTENU de fiche : la clé du cache de fiche (`fiche_cache`
# L1/L2) ne portait QUE la fraîcheur des données (data_sources + tuyau_rev), jamais le code. Un
# correctif de LIBELLÉ porté par la DONNÉE de fiche (ex. le libellé PPR « hors zone rouge » produit par
# `servitudes._ppr_ligne` et STOCKÉ dans `aleas.liste[].libelle`) restait donc servi depuis le cache,
# périmé. Ce jeton est AJOUTÉ à la version : tout changement de jeton invalide le cache (recalcul à la
# demande).
#
# RÉVISION (relecture) — le jeton se DÉDUIT de la révision git déployée (la prod est un checkout git sur
# le VPS, cf. deploy.sh) : tout nouveau commit change la clé → le cache se recalcule SANS geste manuel.
# LIMITE CONNUE (dite en clair) : un déploiement SANS `.git` (wheel/pip) retombe sur la constante de
# repli ci-dessous, qui elle est à bumper à la main. Calculé UNE fois à l'import (git borné à 2 s).
_FICHE_CODE_REV_FALLBACK = "2026-11-14-exports-fix-3"


def _derive_fiche_code_rev() -> str:
    try:
        import subprocess
        sha = subprocess.run(
            ["git", "-C", str(Path(__file__).resolve().parent), "rev-parse", "--short", "HEAD"],
            capture_output=True, text=True, timeout=2)
        if sha.returncode == 0 and sha.stdout.strip():
            return "git:" + sha.stdout.strip()
    except Exception:  # noqa: BLE001 — pas de git (wheel) : repli marqueur puis constante
        pass
    # MISE-EN-LIGNE-1 — prod = rsync sans .git : le marqueur de déploiement fait foi
    # (config/deploiement.json, écrit par deploy_app.sh). La constante ne reste que pour
    # un arbre sans git NI marqueur (wheel nue).
    from ..build_rev import deploiement_sha
    sha_deploy = deploiement_sha()
    if sha_deploy:
        return "deploy:" + sha_deploy
    return _FICHE_CODE_REV_FALLBACK


_FICHE_CODE_REV = _derive_fiche_code_rev()

# ───────────────────────── VITESSE-2 (Lot 7) — CACHE DE FICHE PARTAGÉ (base) ─────────────────────────
# Le `_FICHE_CACHE` ci-dessus est PAR WORKER : avec 5 workers, une fiche ouverte sur l'un reste froide
# sur les 4 autres (mesuré : /compare relance 0,3 s OU 2,2 s selon le worker touché). On ajoute un cache
# PARTAGÉ en base `fiche_cache`, lu par TOUS les workers (L2 ; `_FICHE_CACHE` reste le L1 par worker).
#   · Clé = `idu` (PK) + `cle_fraicheur` = empreinte du run servi + version du code (fraicheur_caches)
#     + version des sources (`_fiche_version`) + jeton de la parcelle (updated_at+contenance). Une fiche
#     d'un ANCIEN run, d'un ANCIEN code, d'une source rafraîchie ou d'une parcelle éditée n'est JAMAIS
#     servie (la clé ne colle plus → recalcul).
#   · Invalidé À LA BASCULE de run (clear explicite, bascule_flux) et AU DÉPLOIEMENT (code_sha dans la
#     clé → implicite ; purge des plus anciennes au bornage).
#   · Taille BORNÉE (`_FICHE_CACHE_DB_CAP`), purge des plus anciennes (par `computed_at`) à l'écriture.
#   · FICHE PUBLIQUE SEULEMENT : `_q_v2_fiche`/`analyse_labuse` ne dépendent que de (idu, run) — AUCUNE
#     donnée propre à un compte. Ce qui dépend de l'utilisateur (`_trace` admin, extras /compare) est
#     ajouté APRÈS `_fiche_servie`, hors cache.
_FICHE_CACHE_DB_DDL = """
CREATE TABLE IF NOT EXISTS fiche_cache (
  idu text PRIMARY KEY,
  cle_fraicheur text NOT NULL,
  payload jsonb NOT NULL,
  computed_at timestamptz NOT NULL DEFAULT now()
)
"""
_FICHE_CACHE_DB_CAP = 20000


def _fiche_cache_json(payload: dict) -> str:
    """VITESSE-2 (Lot 7) — sérialise la fiche POUR LE CACHE en reproduisant EXACTEMENT la forme
    filaire que FastAPI sert (notamment Decimal → CHAÎNE, comme la réponse de l'endpoint — pas
    `float`). Ainsi, servir depuis le cache est byte-à-byte identique au calcul direct : la valeur
    relue (str/int/float/None) est re-sérialisée à l'identique par FastAPI. `jsonable_encoder` =
    le même pré-encodage que FastAPI ; `custom_encoder` fige le choix Decimal→str (parité prouvée)."""
    import json as _json
    from decimal import Decimal as _Dec
    from fastapi.encoders import jsonable_encoder
    return _json.dumps(jsonable_encoder(payload, custom_encoder={_Dec: str}), ensure_ascii=False)


def _fiche_db_cle(db: Session, version: str, jeton_parcelle) -> str:
    """Clé de fraîcheur du cache de fiche partagé : empreinte du run servi (run+cascade+résiduel+
    sources+code_sha) + version data_sources (`_fiche_version`) + jeton parcelle. md5 (largeur bornée)."""
    import hashlib
    from ..fraicheur_caches import empreinte_attendue
    base = f"{empreinte_attendue(db)}|v={version}|j={jeton_parcelle if jeton_parcelle is not None else ''}"
    return hashlib.md5(base.encode(), usedforsecurity=False).hexdigest()


def _heal_ddl(eng, ddl: str) -> None:
    """FICHE-20-FIX-1 E16 — exécute un DDL idempotent au DÉMARRAGE (heal schéma), jamais sur une fiche."""
    with eng.begin() as c:
        c.execute(text(ddl))


def _heal_plu_veille(eng) -> None:
    """FICHE-20-FIX-1 E16 — la table d'état de la veille PLU, créée au démarrage (plus à chaque fiche)."""
    from sqlalchemy.orm import Session as _S
    from .. import controle_plu
    with _S(eng) as s:
        controle_plu.ensure_table(s)
        s.commit()


def _fiche_cache_db_get(db: Session, idu: str, dbcle: str) -> dict | None:
    """Lit la fiche partagée SI sa clé de fraîcheur colle. Garde par `to_regclass` (jamais de rollback
    de la session de l'appelant si la table manque). Retourne le dict jsonb ou None."""
    try:
        if db.execute(text("SELECT to_regclass('fiche_cache')")).scalar():
            return db.execute(text(
                "SELECT payload FROM fiche_cache WHERE idu = :i AND cle_fraicheur = :k"),
                {"i": idu, "k": dbcle}).scalar()
    except Exception:  # noqa: BLE001 — table pas encore créée / lecture KO : on recalcule
        db.rollback()
    return None


def _fiche_cache_db_put(idu: str, dbcle: str, payload: dict) -> None:
    """Écrit la fiche dans le cache partagé via une session DÉDIÉE (jamais la transaction de lecture
    de l'appelant). Crée la table au besoin, borne la taille (purge des plus anciennes). Best-effort."""
    from ..db import session_factory
    s = session_factory()()
    try:
        # FICHE-20-FIX-1 E16 — plus de CREATE TABLE à l'écriture du cache (donc à l'ouverture d'une fiche) :
        # la table est créée au démarrage (heal schéma « fiche_cache ») ; absente → pas de cache, c'est tout.
        if not s.execute(text("SELECT to_regclass('fiche_cache')")).scalar():
            return
        s.execute(text(
            "INSERT INTO fiche_cache (idu, cle_fraicheur, payload, computed_at) "
            "VALUES (:i, :k, CAST(:p AS jsonb), now()) "
            "ON CONFLICT (idu) DO UPDATE SET cle_fraicheur = EXCLUDED.cle_fraicheur, "
            "payload = EXCLUDED.payload, computed_at = now()"),
            {"i": idu, "k": dbcle, "p": _fiche_cache_json(payload)})
        n = s.execute(text("SELECT count(*) FROM fiche_cache")).scalar() or 0
        if n > _FICHE_CACHE_DB_CAP:   # bornage : ne garder que les N plus récentes
            s.execute(text("DELETE FROM fiche_cache WHERE idu IN "
                           "(SELECT idu FROM fiche_cache ORDER BY computed_at DESC OFFSET :c)"),
                      {"c": _FICHE_CACHE_DB_CAP})
        s.commit()
    except Exception:  # noqa: BLE001 — l'écriture du cache ne doit jamais casser une lecture
        s.rollback()
    finally:
        s.close()


def vider_fiche_cache_partage() -> int:
    """Vide le cache de fiche PARTAGÉ (appelé à la bascule de run : les fiches de l'ancien run ne
    doivent plus occuper la table ; elles seraient de toute façon invalidées par la clé). Best-effort,
    rend le nombre de lignes supprimées (ou -1 si la table n'existe pas / erreur)."""
    from ..db import session_factory
    s = session_factory()()
    try:
        if not s.execute(text("SELECT to_regclass('fiche_cache')")).scalar():
            return -1
        n = s.execute(text("DELETE FROM fiche_cache")).rowcount or 0
        s.commit()
        return n
    except Exception:  # noqa: BLE001
        s.rollback()
        return -1
    finally:
        s.close()


def _fiche_version(db: Session) -> str:
    """Empreinte de fraîcheur des données de la fiche (cf. bloc ci-dessus). '' = indisponible
    (on ne cache pas plutôt que de cacher faux)."""
    now = time.monotonic()
    if now - _FICHE_VER["at"] <= _FICHE_VER_TTL_S:
        return _FICHE_VER["v"]
    if not _FICHE_VER_LOCK.acquire(blocking=_FICHE_VER["at"] < 0):
        return _FICHE_VER["v"]
    try:
        if time.monotonic() - _FICHE_VER["at"] > _FICHE_VER_TTL_S:
            try:
                ds = db.execute(text(
                    "SELECT coalesce(to_char(max(COALESCE(last_sync_at, updated_at)), "
                    "'YYYYMMDDHH24MISSMS'), '0') FROM data_sources")).scalar()
                try:
                    rev = db.execute(text(
                        "SELECT value FROM mvt_meta WHERE key = 'tuyau_rev'")).scalar() or ""
                except Exception:  # noqa: BLE001 — mvt_meta pas encore créée (base neuve)
                    db.rollback()
                    rev = ""
                _FICHE_VER["v"] = f"{ds}.{rev}.{_FICHE_CODE_REV}"
            except Exception:  # noqa: BLE001 — data_sources absente : pas de version, pas de cache
                db.rollback()
                _FICHE_VER["v"] = ""
            _FICHE_VER["at"] = time.monotonic()
    finally:
        _FICHE_VER_LOCK.release()
    return _FICHE_VER["v"]


def _fiche_cadastre_disparue(db: Session, idu: str, row) -> dict:
    """SOURCES-MAJ-1 — une parcelle marquée `cadastre_disparue_le` (sortie de la trame cadastrale
    à un millésime récent) n'est plus servie (carte/recherche/filtres/listes), mais un client peut
    encore l'ouvrir depuis un projet / le CRM / un suivi. On rend alors une fiche de COURTOISIE
    (HTTP 200) qui dit « Parcelle disparue du cadastre (version du …) — remplacée par […] » au lieu
    d'une 404. Les remplaçantes = recouvrement ≥ 50 % (table `parcel_cadastre_remplacement`).

    CHASSE-DONNEES-FIX-1 (Lot 2) — SQL déplacé dans `cadastre_disparue.info_disparue` (point unique
    partagé par tous les documents). Ce helper n'est plus qu'une mise en forme du payload fiche."""
    info = _cadastre_disparue.info_disparue(db, idu) or {
        "commune": row.get("commune"), "disparue_le": None,
        "message": "Parcelle disparue du cadastre.", "remplacee_par": []}
    return {
        "idu": idu, "commune": info.get("commune"),
        "cadastre_disparue": {
            "disparue_le": info.get("disparue_le"),
            "message": info.get("message"),
            "remplacee_par": info.get("remplacee_par") or [],
        },
    }


# OUTIL-PERMIS-FIX-16 (LOT 1) — NE JAMAIS FIGER UNE PANNE DANS LE CACHE DE FICHE. Cause de l'erreur
# technique vue sur 8 fiches signalées sur 10 (contre-audit ASTRA-8, point 4) : un bloc de fiche qui
# LÈVE renvoie `_bloc_indisponible` (« panne ≠ absence », M125). Pendant une fenêtre transitoire (pc_caducs
# vide/en reconstruction, sitadel rechargé), `_historique_site` a renvoyé cette panne — et le cache de
# fiche (`fiche_cache` L2 + `_FICHE_CACHE` L1) l'a MÉMORISÉE sous une clé de fraîcheur qui ne dépend PAS du
# contenu de pc_caducs. La donnée réparée depuis, la fiche recalcule proprement — mais le cache sert encore
# l'erreur figée, indéfiniment. Correctif : on ne PUBLIE jamais au cache une fiche portant un bloc
# « indisponible » ; la prochaine requête la recalcule (et réussit dès que la panne transitoire est passée).
def _fiche_contient_panne(payload: dict) -> bool:
    """La fiche porte-t-elle un bloc EN PANNE (`{"indisponible": True, …}`, cf. `_bloc_indisponible`) ?
    Balaye les valeurs de premier niveau et un niveau d'imbrication (les blocs `mode_b` nichés). Une
    telle fiche ne doit pas être mise en cache : la panne est transitoire, pas une donnée à mémoriser."""
    def _panne(v) -> bool:
        return isinstance(v, dict) and v.get("indisponible") is True
    for v in payload.values():
        if _panne(v):
            return True
        if isinstance(v, dict):
            if any(_panne(sv) for sv in v.values()):
                return True
    return False


def _fiche_servie(db: Session, idu: str, run: str) -> dict:
    """VITESSE-2 (Lot 3) — fiche premium SERVIE (q_v2 + `analyse_labuse`) passant par `_FICHE_CACHE`.
    POINT D'ACCÈS UNIQUE partagé par `/parcels/{idu}` ET `/compare` : le comparateur réutilise ainsi
    le cache de fiche au lieu de recalculer 3 fiches à CHAQUE appel (DEPLOY-1028 : /compare ~7 s même
    en relance, « rien n'est réutilisé »). Même clé/empreinte que la fiche → une fiche ouverte réchauffe
    le comparatif et réciproquement. Contenu IDENTIQUE à l'ancien chemin (la copie `dict(...)` protège
    l'entrée cachée des ajouts par requête, ex. `_trace`)."""
    version = "" if os.environ.get("PYTEST_CURRENT_TEST") else _fiche_version(db)
    # CHASSE-CALCULS-FIX-1 Lot 3 (E-B1) — jeton PAR PARCELLE (updated_at + contenance) : toute édition
    # de la ligne `parcels` change la clé → recalcul (le cache ne sert jamais une donnée parcellaire périmée).
    jeton_parcelle = None
    if db is not None:
        try:
            jeton_parcelle = db.execute(text(
                "SELECT to_char(updated_at, 'YYYYMMDDHH24MISSUS') || ':' || "
                "coalesce(contenance_m2::text, '-') FROM parcels WHERE idu = :i"), {"i": idu}).scalar()
        except Exception:  # noqa: BLE001 — pas de jeton → on ne cache pas plutôt que de cacher faux
            jeton_parcelle = None
    cle = (idu, run, _score_labuse_run(), version, jeton_parcelle)
    dbcle = None
    if version:
        # L1 — cache PAR WORKER (le plus rapide quand ce worker a déjà servi cette fiche).
        with _FICHE_LOCK:
            hit = _FICHE_CACHE.get(cle)
            if hit is not None:
                _FICHE_CACHE.move_to_end(cle)
                return dict(hit)
        # L2 — cache PARTAGÉ en base (VITESSE-2 Lot 7) : une fiche calculée par N'IMPORTE quel worker
        # sert tous les autres. Lu seulement sur miss L1 (le chemin chaud L1 reste sans coût ajouté).
        dbcle = _fiche_db_cle(db, version, jeton_parcelle)
        shared = _fiche_cache_db_get(db, idu, dbcle)
        if shared is not None:
            with _FICHE_LOCK:
                _FICHE_CACHE[cle] = shared   # réchauffe le L1 de CE worker
                while len(_FICHE_CACHE) > _FICHE_CACHE_MAX:
                    _FICHE_CACHE.popitem(last=False)
            return dict(shared)
    payload = _q_v2_fiche(db, idu, run_label=run)
    # ANALYSE-1 — le verdict du NOUVEAU moteur (Score LABUSE + Signal de mutation, run candidat) attaché
    # à la fiche : bande, Signal, contributions FR EN ENTIER, cause d'incomplétude. Servi TEL QUEL.
    sl = db.execute(text(
        """SELECT bande, signal_niveau, contributions, cause, non_calculable, sdp_residuelle_m2
           FROM score_labuse WHERE run_label = :r AND idu = :idu"""),
        {"r": _score_labuse_run(), "idu": idu}).mappings().first() if (db is not None and _score_labuse_ready(db)) else None
    # CHASSE-DONNEES-FIX-1 (Lot 4, C-13 + arbitrage Vic AC0157) — SDP « — » (None) + la cause dès
    # qu'une cause écarte la parcelle ; cause remontée de parcel_residuel si score_labuse est muet.
    if sl:
        _sl = dict(sl)
        if _sl.get("cause") is None and db is not None:
            try:
                _rc = db.execute(text(
                    "SELECT r.cause FROM parcel_residuel r JOIN parcels p ON p.id = r.parcel_id "
                    "WHERE p.idu = :i AND r.cause IS NOT NULL"), {"i": idu}).scalar()
                if _rc:
                    _sl["cause"] = _rc
            except Exception:  # noqa: BLE001 — enrichissement additif, jamais bloquant
                pass
        if _sl.get("cause") is not None:
            _sl["sdp_residuelle_m2"] = None
            try:
                from ..faisabilite.engine import cause_libelle as _cl
                # MOTIF-INCONSTRUCTIBLE-1 — la raison fine du terrain exigu est DÉJÀ calculée pour
                # cette fiche (bloc potentiel_transformation) : sans elle, le libellé retombait sur
                # « reculs » (CH0041, rouge PPR 100 %, lue « trop étroit une fois appliqués les reculs »).
                _er = (payload.get("potentiel_transformation") or {}).get("exigu_raison")
                _sl["cause_libelle"] = _cl(_sl["cause"], _er)
                # Contrainte DOMINANTE servie (potentiel_batir : rouge PPR, EBC, ER) : l'Analyse dit le
                # MÊME verdict, pas « trop étroit » (rien ne reste hors du rouge sur CH0041).
                from ..faisabilite.potentiel_batir import PREFIXES_MOTIFS_NOMMES as _pfx
                _pm = str((payload.get("potentiel_a_batir") or {}).get("motif") or "")
                if _sl["cause"] == "terrain_exigu" and _pm.startswith(_pfx):
                    _sl["cause_libelle"] = f"Non retenue — {_pm[0].lower() + _pm[1:]}."
            except Exception:  # noqa: BLE001
                _sl["cause_libelle"] = None
        _aligner_analyse_sur_potentiel(_sl, payload.get("potentiel_a_batir"))
        payload["analyse_labuse"] = _sl
    else:
        payload["analyse_labuse"] = None
    # OUTIL-PERMIS-FIX-16 (LOT 1) — une fiche portant une PANNE (bloc « indisponible ») n'est JAMAIS
    # mise en cache : sinon l'erreur technique transitoire reste servie après réparation de la donnée.
    if version and not _fiche_contient_panne(payload):
        with _FICHE_LOCK:
            _FICHE_CACHE[cle] = payload
            while len(_FICHE_CACHE) > _FICHE_CACHE_MAX:
                _FICHE_CACHE.popitem(last=False)
        if dbcle is not None:   # VITESSE-2 (Lot 7) — publie dans le cache PARTAGÉ (session dédiée)
            _fiche_cache_db_put(idu, dbcle, payload)
        payload = dict(payload)   # l'appelant (trace) ne doit jamais muter l'entrée cachée
    return payload


_RX_SDP_CONTRIB = re.compile(r"^\d+ m² de surface de plancher constructible restante")


def _aligner_analyse_sur_potentiel(sl: dict, pot: dict | None) -> None:
    """CORRECTION-3 LOT 1 — la contribution « N m² de surface de plancher constructible restante » de
    l'Analyse LABUSE est écrite par le moteur de score sur le résiduel BRUT (score_labuse.py, NON
    modifié : la valeur du score ne change pas). À L'AFFICHAGE, elle suit le plancher SERVI par la fiche
    (`potentiel_batir`) : « Rien à bâtir » ne côtoie plus « 21660 m² … restante » (97414000EN1148)."""
    if not pot or not isinstance(sl.get("contributions"), list):
        return
    rien = bool(pot.get("rien_a_batir"))
    sdp = pot.get("sdp_restante_m2")
    out = []
    for c in sl["contributions"]:
        lib = (c or {}).get("libelle") or ""
        if _RX_SDP_CONTRIB.match(lib) or lib == "aucune SDP résiduelle exploitable":
            if rien:
                motif = pot.get("motif") or pot.get("libelle") or "rien à bâtir"
                c = {**c, "sens": "baisse", "libelle": f"rien à bâtir — {motif[0].lower() + motif[1:]}",
                     "aligne_sur": "potentiel_a_batir"}
            elif sdp is not None and sdp > 0:
                c = {**c, "sens": "hausse",
                     "libelle": f"{sdp} m² de surface de plancher constructible restante (bâti conservé)",
                     "aligne_sur": "potentiel_a_batir"}
        out.append(c)
    sl["contributions"] = out
    if rien:
        sl["sdp_residuelle_m2"] = 0 if sl.get("sdp_residuelle_m2") is not None else None
    elif sdp is not None and sl.get("sdp_residuelle_m2") is not None:
        sl["sdp_residuelle_m2"] = sdp


@app.get("/parcelle-etat/{idu}")
def parcelle_etat(idu: str, db: Session = Depends(get_db)) -> dict:
    """CORRECTION-4 — contrôle LÉGER d'existence pour la saisie (puces Assemblage / Comparer) : la garde
    globale répond 404 `parcelle_inconnue` / 422 `reference_mal_formee` ; sinon {"etat": existe|disparue}."""
    from ..parcelle_existe import exiger_parcelle
    return {"idu": idu, "etat": exiger_parcelle(db, idu)}


@app.get("/parcels/{idu}")
def parcel_fiche(idu: str, source: str | None = None, db: Session = Depends(get_db),
                 request: Request = None, trace: int = 0) -> dict:
    """Fiche « Tout ce que LA BUSE a trouvé » (§8).

    FIX-FICHE F3 : l'endpoint sert DÉSORMAIS TOUJOURS la fiche PREMIUM (`_q_v2_fiche`) — la seule
    structure que l'UI sait afficher. Sans `source` valide (`q_v*`), on retombe sur le run SERVI
    `Q_A_RUN_LABEL`, PLUS sur le builder legacy `_build_fiche` (dont la structure divergente —
    verdict/cascade/resume/ai/bati… — n'était jamais rendue par l'UI et pouvait fuir à un appelant API
    direct). Le front envoie de toute façon `source=q_v*` (api.ts `getFiche`). Le builder legacy
    survit UNIQUEMENT pour /explain et /export (usages internes), plus jamais servi comme fiche."""
    idu = _check_idu(idu)   # garde O5 (octet nul / IDU malformé) → 404 propre AVANT tout accès DB
    # SOURCES-MAJ-1 — parcelle sortie du cadastre : fiche de courtoisie (jamais une erreur) même si
    # le run servi ne la porte plus. Lookup PK indexé, filtré sur le marqueur (≈0 ligne hors disparues).
    if db is not None:
        _disp = db.execute(text("SELECT commune, cadastre_disparue_le FROM parcels "
                                "WHERE idu = :idu AND cadastre_disparue_le IS NOT NULL"),
                           {"idu": idu}).mappings().first()
        if _disp:
            return _fiche_cadastre_disparue(db, idu, _disp)
    if source and source.startswith("q_v"):
        run = source
        # FIX-NU3-2 (H-m02) — un run `q_v*` explicitement demandé mais INEXISTANT était servi en
        # SILENCE comme le run courant (un partenaire croyant épingler le run X recevait le courant,
        # octet pour octet). On le refuse désormais par un 404 « run inconnu ». Le run servi et le
        # précédent sont toujours acceptés (valides même en dev/test où la table de runs peut manquer).
        if db is not None and run != runs.current():
            try:
                _autorises = {runs.current(), runs.precedent()}
            except Exception:
                _autorises = {runs.current()}
            if run not in _autorises:
                _connu = db.execute(
                    text("SELECT 1 FROM p_score_v2_runs WHERE run_id = :r LIMIT 1"),
                    {"r": run}).first()
                if not _connu:
                    raise HTTPException(404, f"Run inconnu : {run}")
    else:
        run = runs.current()
    # VITESSE-2 (Lot 3) — fiche servie via le point d'accès UNIQUE `_fiche_servie` (cache _FICHE_CACHE),
    # partagé avec /compare. La copie `dict(...)` interne protège l'entrée cachée (ajout `_trace`).
    payload = _fiche_servie(db, idu, run)
    if trace:
        # CIRCUIT-1 lot 1.4 — MODE TRAÇAGE (admin seulement, 403 sinon) : le tampon de chaque
        # chiffre déclaré pour les sections de la fiche parcelle (registre.robinets fiche_parcelle_*).
        from .auth import exiger_admin
        from .. import registre
        exiger_admin(request)
        cids = sorted({cid for rid, r in registre.ROBINETS.items()
                       if rid.startswith("fiche_parcelle") for cid in r.chiffres})
        payload["_trace"] = registre.tampons_pour(db, cids)
    return payload


@app.get("/scoring/backtest")
def scoring_backtest(db: Session = Depends(get_db)) -> dict:
    """RECETTE-10 T11 — ce que le score APPORTE, mesuré sur le run servi : taux de mutation à 12 mois
    par palier (rapport de risque réel) vs un filtre simple, + une phrase chiffrée/datée pour le client.
    Coûteux (jointure spatiale DVF) → mémorisé 6 h ; lecture seule, aucun rescoring."""
    from ..scoring.backtest import mutation_lift, phrase_client
    def _compute():
        bt = mutation_lift(db)
        return {**bt, "phrase_client": phrase_client(bt)}
    try:
        return _mem_cached(("scoring-backtest",), 21600.0, _compute)
    except Exception:  # noqa: BLE001 — base sans DVF/score → pas de backtest, jamais un 500
        db.rollback()
        return {"paliers": [], "filtres": {}, "phrase_client": None}


@app.get("/parcels/{idu}/exposition")
def parcel_exposition(idu: str, db: Session = Depends(get_db)) -> dict:
    """RECETTE-8 W22 — l'exposition de la parcelle (orientation du versant + pente moyenne), calculée
    LOCALEMENT sur le MNT RGE ALTI, SANS ligne de vue (à la place de la vue mer abandonnée). Appel
    lazy (fetch WMS + gdaldem ~0,5 s) : la tuile de la fiche affiche « … » puis la valeur. Échec de
    relief → orientation None, dit honnêtement (jamais un faux « plat »)."""
    idu = _check_idu(idu)
    pid = db.execute(text("SELECT id FROM parcels WHERE idu = :i"), {"i": idu}).scalar()
    if pid is None:
        raise HTTPException(404, _detail_parcelle_inconnue())
    try:
        from ..faisabilite.exposition import exposition_parcelle
        res = exposition_parcelle(db, pid)
    except Exception as exc:  # noqa: BLE001 — jamais un 500 sur la fiche
        _FICHE_LOG.warning("exposition %s : %s", idu, exc)
        return {"idu": idu, "orientation": None, "erreur": "relief indisponible"}
    return {"idu": idu, **(res or {"orientation": None})}


@app.get("/parcels/{idu}/hauteur-lidar")
def parcel_hauteur_lidar(idu: str, db: Session = Depends(get_db)) -> dict:
    """RECETTE-8 W23 — les hauteurs MESURÉES au LiDAR HD (faîtage + égout distingués) du bâtiment
    principal, à la place/complément de la hauteur BD TOPO (estimée, une seule valeur). Répare la
    cause de fond de E1. Lazy (fetch WMS MNS+MNT + calcul ~1 s). Écart au faîtage BD TOPO donné."""
    idu = _check_idu(idu)
    pid = db.execute(text("SELECT id FROM parcels WHERE idu = :i"), {"i": idu}).scalar()
    if pid is None:
        raise HTTPException(404, _detail_parcelle_inconnue())
    try:
        from ..faisabilite.hauteur_lidar import hauteur_parcelle_lidar
        res = hauteur_parcelle_lidar(db, pid)
    except Exception as exc:  # noqa: BLE001
        _FICHE_LOG.warning("hauteur-lidar %s : %s", idu, exc)
        return {"idu": idu, "faitage_m": None, "erreur": "LiDAR indisponible"}
    if res is None:
        return {"idu": idu, "faitage_m": None, "erreur": "aucun bâti sur la parcelle"}
    return {"idu": idu, **res}


class ProfilLigneIn(BaseModel):
    # RETOURS-13 P6 — ligne dessinée sur la carte, sommets [[lon, lat], …] en WGS84.
    ligne: list[list[float]]


@app.get("/parcels/{idu}/profil-altimetrique")
def parcel_profil_altimetrique(idu: str, db: Session = Depends(get_db)) -> dict:
    """RETOURS-13 P6 — PROFIL ALTIMÉTRIQUE le long du plus grand axe de la parcelle, lu LIVE dans le
    RGE ALTI (raster 5 m en base, complété au service IGN là où la tuile manque). Rien en base.
    Vocabulaire cartes.gouv (distance, dénivelés +/-, pente moyenne, plus forte pente)."""
    idu = _check_idu(idu)
    pid = db.execute(text("SELECT id FROM parcels WHERE idu = :i"), {"i": idu}).scalar()
    if pid is None:
        raise HTTPException(404, _detail_parcelle_inconnue())
    try:
        from ..faisabilite.profil_altimetrique import profil_parcelle
        res = profil_parcelle(db, idu)
    except Exception as exc:  # noqa: BLE001 — jamais un 500 sur la fiche
        _FICHE_LOG.warning("profil-altimetrique %s : %s", idu, exc)
        return {"idu": idu, "disponible": False, "points": [], "motif": "relief indisponible"}
    if res is None:
        raise HTTPException(404, _detail_parcelle_inconnue())
    return {"idu": idu, **res}


@app.post("/parcels/profil-altimetrique")
def parcel_profil_ligne(inp: ProfilLigneIn, db: Session = Depends(get_db)) -> dict:
    """RETOURS-13 P6 — même coupe, le long d'une LIGNE dessinée (« Tracer un autre profil »)."""
    if len(inp.ligne) < 2:
        raise HTTPException(400, "au moins deux points")
    try:
        from ..faisabilite.profil_altimetrique import profil_ligne
        return profil_ligne(db, inp.ligne)
    except Exception as exc:  # noqa: BLE001
        _FICHE_LOG.warning("profil-altimetrique (ligne) : %s", exc)
        return {"disponible": False, "points": [], "motif": "relief indisponible"}


@app.get("/parcels/{idu}/zone")
def parcel_zone(idu: str, mode: str = "pied", minutes: int = Query(15, ge=1, le=60),
                db: Session = Depends(get_db)) -> dict:
    """ÉTUDE DE ZONE · Z3 — le tiroir « Autour de cette parcelle » (maquette, écran 1).

    Zone atteignable depuis le centroïde de la parcelle (isochrone IGN, mode/minutes ; défaut « à pied
    15 min »). Qui vit dans la zone (Filosofi, population_zone — l'UNIQUE agrégateur) + équipements les
    plus proches AVEC leur temps. Le REVENU reste la valeur au centroïde DÉJÀ servie par la fiche
    (`marche_secteur.filosofi_200m`) — source unique, JAMAIS deux revenus divergents. Ventes/transports/
    réseaux ne sont pas dupliqués (renvoi). Échec isochrone → dégradé honnête et nommé, jamais un cercle."""
    from ..zone import isochrone, population_zone, equipements_proches, bandes_isochrones
    idu = _check_idu(idu)
    if mode not in ("pied", "voiture"):
        mode = "pied"
    pt = db.execute(text(
        "SELECT ST_X(ST_Centroid(centroid)) AS lon, ST_Y(ST_Centroid(centroid)) AS lat "
        "FROM parcels WHERE idu = :idu"), {"idu": idu}).mappings().first()
    if not pt or pt["lon"] is None:
        raise HTTPException(status_code=404, detail="parcelle introuvable ou sans géométrie")
    lon, lat = float(pt["lon"]), float(pt["lat"])
    res = isochrone(db, lon, lat, minutes, mode)
    base = {"mode": mode, "minutes": minutes, "hors_trafic": True,
            "renvoi": "Les ventes (DVF), les transports et les réseaux restent dans leurs tiroirs "
                      "Marché et Réseaux — rien n'est dupliqué.",
            "note": "INSEE Filosofi 2021 (carreaux 200 m) · BPE 2025 · isochrones IGN — temps hors trafic."}
    if res["geom_geojson"] is None:
        # dégradé honnête et nommé — aucune couche comptée sur un cercle inventé
        return {**base, "disponible": False, "statut": res["statut"],
                "detail": res.get("detail", "zone atteignable indisponible")}
    zone = res["geom_geojson"]
    bandes = bandes_isochrones(db, lon, lat, minutes, mode)
    pop = population_zone(db, zone)
    if not pop.get("inhabitee"):
        # REVENU = source unique (centroïde, comme la fiche) — jamais un 2ᵉ revenu Filosofi divergent
        revenu = db.execute(text(
            """SELECT round((f.ind_snv / NULLIF(f.ind, 0))::numeric) AS r
               FROM filosofi_carreaux_200m f JOIN parcels p ON p.idu = :idu
               WHERE ST_Contains(f.geom, ST_Transform(p.centroid, 2975)) LIMIT 1"""),
            {"idu": idu}).scalar()
        pop["revenu_median_eur"] = int(revenu) if revenu is not None else None
        pop["revenu_source"] = "carreau Filosofi au centroïde (source unique de la fiche)"
    return {**base, "disponible": True, "statut": res["statut"], "geom": zone,
            "population": pop,
            "equipements": equipements_proches(db, lon, lat, zone, bandes=bandes)}


# ═══════════ ÉTUDE DE ZONE · Z4 — l'outil « Étude de zone » (maquette, écran 2) ═══════════

@app.get("/outils/etude-zone/destinations")
def etude_zone_destinations() -> dict:
    """DESTINATIONS-1 (X4.1) — référentiel R151-27/28 pour le sélecteur d'activité."""
    from ..plu.destinations import referentiel
    return referentiel()


@app.get("/outils/etude-zone/naf")
def etude_zone_naf(q: str = Query("", max_length=80)) -> dict:
    """Recherche d'activité sur la NOMENCLATURE NAF COMPLÈTE (rév. 2) — par libellé, mot usuel
    (« notaire » → activités juridiques) ou code. RECETTE-2 C4."""
    from ..naf_labels import chercher
    return {"resultats": chercher(q)}


@app.get("/outils/etude-zone/naf/familles")
def etude_zone_naf_familles() -> dict:
    """La nomenclature groupée par FAMILLE (21 sections) — pour le déroulé parcourable de l'activité."""
    from ..naf_labels import familles
    return {"familles": familles()}


class EtudeZoneIn(BaseModel):
    idu: str | None = None          # entrée 1 : une parcelle (centre sur son centroïde)
    lon: float | None = None        # entrée 2 : un point (adresse BAN résolue côté client)
    lat: float | None = None
    geom: dict | None = None        # entrée 3 : un polygone dessiné (court-circuite l'isochrone)
    naf: str | None = None          # activité étudiée (concurrents SIRENE)
    sous_destination: str | None = None   # DESTINATIONS-1 (X4.1) — slug R151-28 (verdict par zone PLU)
    minutes: int = 10               # 5 / 10 / 15
    mode: str = "voiture"           # voiture / pied
    rayon_km: float | None = None   # RETOURS-15 B9 — ampleur PAR DÉFAUT : rayon (0,5 / 1 / 2 / 5 km)
    titre: str | None = None        # libellé d'entrée (adresse) pour le titre du PDF


# VITESSE-3 (NU-C-003) — Étude de zone : > 5 s à CHAQUE usage (aucun cache de résultat, recalcul
# intégral : ST_Union/ST_Intersects sur spatial_layers, SIRENE, Filosofi, DVF). La réponse est
# DÉTERMINISTE pour (entrée, rayon, paramètres) à état de données figé → mémo clé de fraîcheur.
# Borné (LRU 256) car la clé `geom` est à cardinalité ouverte (polygones dessinés librement).
_ETUDE_ZONE_MEMO = _MemoLRU(maxsize=256)


def _cle_etude_zone(db: Session, inp: "EtudeZoneIn") -> str:
    import hashlib
    from ..fraicheur_caches import empreinte_attendue
    entree = json.dumps({"idu": inp.idu, "lon": inp.lon, "lat": inp.lat, "geom": inp.geom,
                         "naf": inp.naf, "sous_destination": inp.sous_destination,
                         "minutes": inp.minutes, "mode": inp.mode, "rayon_km": inp.rayon_km,
                         "titre": inp.titre}, sort_keys=True, ensure_ascii=False)
    h = hashlib.md5(entree.encode("utf-8"), usedforsecurity=False).hexdigest()
    return f"{empreinte_attendue(db)}|{h}"


@app.post("/outils/etude-zone")
def etude_zone(inp: EtudeZoneIn, db: Session = Depends(get_db)) -> dict:
    """L'outil de chalandise : une zone (isochrone OU polygone), qui y vit, qui y travaille, quels
    concurrents (SIRENE par NAF, pins ambre), quels générateurs de flux, quel marché immobilier.
    Faits sourcés et datés — AUCUNE prévision de chiffre d'affaires, aucun score d'attractivité.

    Trois entrées : `idu` (centroïde de la parcelle), `lon/lat` (point/adresse), ou `geom` (polygone).
    Échec isochrone → dégradé honnête et nommé, jamais un cercle."""
    try:
        cle = _cle_etude_zone(db, inp)
    except Exception:  # noqa: BLE001 — clé indisponible → calcul direct, jamais un cache menteur
        return _calcul_etude_zone(db, inp)
    return _ETUDE_ZONE_MEMO.get_or_compute(cle, lambda: _calcul_etude_zone(db, inp))


def _origine_parcelle_zone(db: Session, idu: str) -> tuple[str, float, float]:
    idu = _check_idu(idu)
    # NU5-FIX-1 (B-F1) — Étude de zone (outil) centrée sur une parcelle : REFUS si elle est
    # disparue du cadastre (même garde que le document et les autres outils).
    from .. import cadastre_disparue as _cd
    _disp = _cd.info_disparue(db, idu)
    if _disp:
        raise HTTPException(status_code=422, detail={
            "erreur": "parcelle_disparue", "message": _cd.phrase_disparue(_disp)})
    pt = db.execute(text(
        "SELECT ST_X(ST_Centroid(centroid)) AS lon, ST_Y(ST_Centroid(centroid)) AS lat "
        "FROM parcels WHERE idu = :idu"), {"idu": idu}).mappings().first()
    if not pt or pt["lon"] is None:
        raise HTTPException(404, "parcelle introuvable ou sans géométrie")
    return idu, float(pt["lon"]), float(pt["lat"])


def _rayon_zone(inp: EtudeZoneIn) -> float | None:
    from .moteurs import rayons_etude_zone as _rayons_ez  # FIX-1 E-77 : source unique config
    _rayons_ok = set(_rayons_ez())
    # NU5-FIX-1 (A-O6) — un rayon INVALIDE (−1, 0, 999…) est REFUSÉ, pas remplacé en silence par
    # l'isochrone. On ne refuse que lorsqu'un rayon est réellement demandé (pas de polygone dessiné,
    # où le rayon est sans objet) : `rayon_km = None` (défaut) reste l'isochrone, légitime.
    if inp.rayon_km is not None and inp.geom is None and inp.rayon_km not in _rayons_ok:
        raise HTTPException(422, detail={
            "erreur": "rayon_invalide",
            "message": (f"Rayon {inp.rayon_km:g} km invalide — valeurs acceptées : "
                        + ", ".join(f"{r:g}" for r in sorted(_rayons_ok))
                        + " km (ou aucun rayon pour une isochrone de temps de trajet).")})
    return inp.rayon_km if inp.geom is None else None


def _calcul_etude_zone(db: Session, inp: EtudeZoneIn) -> dict:
    from ..zone import etude_de_zone
    from ..naf_labels import label as naf_label
    minutes = inp.minutes if inp.minutes in (5, 10, 15) else 10
    mode = inp.mode if inp.mode in ("voiture", "pied") else "voiture"
    naf = (inp.naf or "").replace(".", "").upper() or None
    geom = inp.geom
    lon, lat = inp.lon, inp.lat
    adresse = inp.titre    # LOT D — libellé d'entrée (adresse) pour l'en-tête qui ne ment pas
    if inp.idu:
        idu, lon, lat = _origine_parcelle_zone(db, inp.idu)
        # l'adresse RÉSOLUE de la parcelle (BAN) — pour « depuis {adresse} » dans l'en-tête
        from .export_commun import adresse_ban_texte
        adresse = adresse_ban_texte(db, idu) or adresse or f"parcelle {idu}"
    if geom is not None and (lon is None or lat is None):
        # point d'origine pour ordonner les « plus proches » = centroïde du polygone dessiné
        c = db.execute(text(
            "SELECT ST_X(ST_Centroid(ST_SetSRID(ST_GeomFromGeoJSON(:g),4326))) AS lon, "
            "       ST_Y(ST_Centroid(ST_SetSRID(ST_GeomFromGeoJSON(:g),4326))) AS lat"),
            {"g": json.dumps(geom)}).mappings().first()
        lon, lat = float(c["lon"]), float(c["lat"])
    if lon is None or lat is None:
        raise HTTPException(400, "fournir une parcelle (idu), un point (lon/lat) ou un polygone (geom)")

    # RETOURS-15 B9 — AMPLEUR PAR RAYON (défaut de l'outil) : on fabrique un cercle exact (buffer en
    # mètres via geography) autour du point et on le passe comme zone (court-circuite l'isochrone, comme
    # un polygone dessiné) → même moteur, aucun cercle « approximatif » masqué. Sans rayon → isochrone.
    rayon_km = _rayon_zone(inp)
    is_rayon = rayon_km is not None and geom is None
    if is_rayon:
        gj = db.execute(text(
            "SELECT ST_AsGeoJSON(ST_Buffer(ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography, :r)::geometry) AS g"),
            {"lon": lon, "lat": lat, "r": rayon_km * 1000}).scalar()
        geom = json.loads(gj)

    out = etude_de_zone(db, lon, lat, minutes, mode, geom_geojson=geom, naf=naf,
                        sous_destination=(inp.sous_destination or None))
    out["origine"] = {"lon": lon, "lat": lat}
    out["adresse"] = adresse            # LOT D — periment réellement mesuré (point) : « depuis {adresse} »
    out["entree"] = "rayon" if is_rayon else ("polygone" if geom is not None else "point")
    out["rayon_km"] = rayon_km if is_rayon else None
    # CHASSE-DONNEES-FIX-1 (Lot 7, E-69) — le PÉRIMÈTRE RÉELLEMENT calculé est exposé, pour que le
    # document imprime ce qui a été mesuré (isochrone) et non le rayon DEMANDÉ : un rayon hors
    # {0,5 ; 1 ; 2 ; 5} km retombe silencieusement sur l'isochrone 10 min voiture.
    if not is_rayon and geom is None:
        out["isochrone_minutes"] = minutes
        out["isochrone_mode"] = mode
    # rayon demandé mais NON retenu (hors whitelist) : on le dit, pour que rien n'affirme « Rayon 10 km ».
    if inp.rayon_km is not None and not is_rayon:
        out["rayon_demande_non_retenu_km"] = inp.rayon_km
    out["naf_label"] = naf_label(naf) if naf else None
    # OUTILS-P0-2 (P3, revue Astra) — l'en-tête « Prix médian du bâti » DÉCRIT LE CERCLE dessiné
    # (`marche.prix_m2_median_bati`, calculé dans le périmètre, avec son effectif et sa période), il
    # n'est PLUS écrasé par la médiane du SECTEUR de la fiche (un autre périmètre). Le prix du secteur,
    # s'il existe, est servi À PART (`prix_secteur_fiche` : médiane + rayon réel + effectif) pour que
    # les deux repères coexistent sans se confondre — le cercle change de prix quand le rayon change.
    if inp.idu and isinstance(out.get("marche"), dict):
        try:
            from ..marche_service import DVF_BANQUIER_ADAPTATIF, marche_dvf
            _pa = marche_dvf(db, idu, profil=DVF_BANQUIER_ADAPTATIF) or {}
            if _pa.get("median") is not None:
                # OUTILS-P0-2 (recette) — la ligne du secteur DIT CE QU'ELLE MESURE : le type de bien
                # (maison/appartement/mixte) et la fenêtre réelle (années, segment « récente »/« élargie »
                # du prix de secteur — jamais un « 24 mois » inventé que ce prix ne mesure pas).
                out["marche"]["prix_secteur_fiche"] = {
                    "median": _pa["median"], "n": _pa.get("n"),
                    "radius_m": _pa.get("radius_m"),
                    "commune_fallback": bool(_pa.get("commune_fallback")),
                    "type_prix": _pa.get("type_prix"),
                    "periode": _pa.get("periode")}
        except Exception:  # noqa: BLE001 — jamais un 500 ; le prix de secteur est un plus
            db.rollback()
    if out.get("zone_disponible"):
        out["marche"] = out.get("marche")   # déjà posé par etude_de_zone
        # « N habitants par concurrent » (maquette) — un ratio de faits, jamais une projection de CA
        pop = out.get("population") or {}
        conc = out.get("concurrents") or {}
        hab, n = pop.get("habitants"), conc.get("n")
        out["habitants_par_concurrent"] = round(hab / n) if (hab and n) else None
        # LOT C3 — une source NON servie ne figure PAS dans la liste. MOBPRO est ABANDONNÉ (LOT 2) :
        # les emplois viennent des tranches d'effectif SIRENE. SIRENE couvre alors concurrents ET emplois.
        # COCORICO-2 (lot B) — l'année Filosofi n'est plus écrite en dur : lue dans data_sources
        # (source_millesime, ex. « millésime 2021 ») pour éviter un libellé daté qui mentirait un jour.
        _filo_m = db.execute(text("SELECT source_millesime FROM data_sources WHERE name = :n"),
                             {"n": "Filosofi INSEE (carreaux 200 m)"}).scalar()
        _filo_an = re.search(r"\b(\d{4})\b", _filo_m or "")
        srcs = [f"INSEE Filosofi {_filo_an.group(1)}" if _filo_an else "INSEE Filosofi", "BPE 2025", "DVF", "Radar LABUSE"]
        if out["entree"] == "point":
            srcs.append("isochrones IGN")
        if conc.get("couverture") == "servie" or out.get("emplois_couverture") == "servie":
            srcs.insert(1, "SIRENE (établissements actifs)")
        # SOURCES-1 lot 5 — part des immeubles raccordables FttH dans la zone (Arcep).
        # None si la source n'est pas ingérée (la ligne est omise, jamais un zéro).
        try:
            zg = out.get("geom") or geom
            if zg is not None:
                r = db.execute(text(
                    "SELECT count(*) AS n, count(*) FILTER (WHERE ftth) AS n_ftth "
                    "FROM arcep_immeubles WHERE ST_Intersects(geom, "
                    "ST_SetSRID(ST_GeomFromGeoJSON(:g), 4326))"),
                    {"g": json.dumps(zg)}).mappings().first()
                if r and r["n"]:
                    out["fibre"] = {"immeubles": int(r["n"]), "ftth": int(r["n_ftth"]),
                                    "pct_ftth": round(100.0 * r["n_ftth"] / r["n"], 1),
                                    "source": "Arcep — Ma connexion internet (2026_T1)"}
                    srcs.append("Arcep (fibre)")
        except Exception:  # noqa: BLE001 — table absente = source non ingérée
            db.rollback()
        precision = " — temps hors trafic" if out["entree"] == "point" else ""
        out["note"] = (" · ".join(srcs) + precision + ". Des faits sourcés, "
                       "aucune prévision de chiffre d'affaires.")
    return out


@app.post("/outils/etude-zone/entreprises")
def etude_zone_entreprises(inp: EtudeZoneIn, db: Session = Depends(get_db)) -> dict:
    """F3 (OUTILS-4) — TOUTES les entreprises actives de la zone, groupées par famille d'activité. Même
    emprise que l'étude (polygone dessiné ou isochrone IGN cachée) ; appelé à la demande (le bouton
    « Toutes les entreprises de la zone »). Comptes exacts par famille, établissements détaillés plafonnés."""
    from ..zone import entreprises_zone, isochrone
    minutes = inp.minutes if inp.minutes in (5, 10, 15) else 10
    mode = inp.mode if inp.mode in ("voiture", "pied") else "voiture"
    geom = inp.geom
    lon, lat = inp.lon, inp.lat
    if inp.idu:
        _, lon, lat = _origine_parcelle_zone(db, inp.idu)
    # RETOURS-15 B9 — même emprise que l'étude : rayon (cercle) prioritaire, sinon polygone, sinon isochrone.
    rayon_km = _rayon_zone(inp)
    if geom is None and rayon_km is not None and lon is not None and lat is not None:
        gj = db.execute(text(
            "SELECT ST_AsGeoJSON(ST_Buffer(ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography, :r)::geometry) AS g"),
            {"lon": lon, "lat": lat, "r": rayon_km * 1000}).scalar()
        geom = json.loads(gj)
    # emprise = polygone dessiné, sinon isochrone (cachée : pas de recalcul si l'étude vient de tourner)
    if geom is None:
        if lon is None or lat is None:
            raise HTTPException(400, "fournir une parcelle (idu), un point (lon/lat) ou un polygone (geom)")
        res = isochrone(db, lon, lat, minutes, mode)
        geom = res.get("geom_geojson")
        if geom is None:
            raise HTTPException(503, "zone atteignable indisponible (service isochrone IGN).")
    return entreprises_zone(db, geom)


# EXPORTS-2 lot 8 — l'export PDF de l'étude de zone (chaîne pdf_zone, FPDF, citait MOBPRO) est
# retiré : l'étude de zone vit désormais dans la section 7 du Dossier (builder exports).


# EXPORTS-FIX-4 (Lot 6) — route `/parcels/{idu}/export.pdf` SUPPRIMÉE : aucun bouton client ne
# l'appelait (redirection héritée vers le Dossier). Le Dossier se télécharge par /dossier/{idu}.pdf.


def _calculette_for_pdf(db: Session, idu: str, cout: float, marge: float, prix_demande: float | None) -> dict | None:
    """Recalcule la charge foncière (moteur) pour l'export PDF — None si non calculable.

    OUTIL-ASSEMBLAGE-FIX-3 (LOT 1) — le PDF premium recalculait SANS contexte (`contexte_eco` absent) :
    la clause de mixité n'était jamais évaluée → pour une parcelle en plein régime, la décote 30 % LLS
    était PERDUE (chiffre du PDF > chiffre servi de la fiche), et la réserve « borne haute » n'apparaissait
    pas. On part désormais du CONTEXTE SERVI (`contexte_bilan_servi` : secteur, prix de sortie neuf,
    hypothèses calibrées, éco mixité/pluvial, règle de zone) — MÊME source que la fiche/Bilan/Comparer.
    Seuls coût / marge restent des saisies promoteur."""
    from ..faisabilite.bilan import compute_calculette, contexte_bilan_servi
    row = db.execute(text("SELECT id, round(surface_m2) AS s FROM parcels WHERE idu = :i"), {"i": idu}).mappings().first()
    if not row:
        return None
    cx = contexte_bilan_servi(db, row["id"])
    if not cx:
        return None
    from ..faisabilite.db import parcel_faisabilite
    fz = parcel_faisabilite(db, row["id"])
    shab = (fz[1].fourchette or {}).get("shab_vendable_m2") if fz else None
    if not shab:
        return None
    ps = cx["ps"]
    if ps.get("non_calculable"):
        return None
    prix = {"q1": ps["prix"], "median": ps["prix"], "q3": ps["prix"], "fiabilite": "fiable",
            "fiable": True, "type_prix": "prix de sortie neuf (servi)", "n": 0, "n_exclus": 0}
    res = compute_calculette(float(shab), float(row["s"] or 0), prix, cout, marge, prix_demande,
                             base_params=cx["base_params"], contexte_eco=cx["eco"],
                             prix_neuf=ps, hyp=cx["hyp"])   # contexte SERVI → décote + mixité comme la fiche
    return res if res.get("calculable") else None



#: COUCHES-REGISTRE-2 lot 2 — tuyau kind → clé front (pour retrouver le cid DONNEES / la fabrication).
_KIND2FRONT_INFO = {
    "plu_gpu_zone": "zonage", "limites_parcelles": "limites", "limites_communes": "communes",
    "safer": "rpg", "amenite": "equipements", "amenite_bpe": "equipements_bpe",
    "parc_national": "parc", "transport_ligne": "transport", "transport_arret": "transport",
    "pole_echange": "axes", "axe_structurant": "axes", "ligne_ht": "lignes_ht", "ligne_mt": "lignes_ht",
    "tcsp": "tcsp", "zonage_parcelle": "zonage_parcelle",
}


@app.get("/map/couches-info")
def map_couches_info(db: Session = Depends(get_db)) -> dict:
    """CIRCUIT-2 / COUCHES-REGISTRE-2 lot 2 — le « i » de CHAQUE couche du tuyau (55 kind depuis
    DONNEES-1 lot 2.1 : piscine_cosia partie en Prospection solaire) affiche
    SOURCE · MILLÉSIME · DATE DU DERNIER CONTRÔLE, tirés du réservoir RÉELLEMENT lu : le
    `data_source_id` porté par les lignes servies (spatial_layers), ou — pour un repère dérivé
    (mvt_parcels/mvt_communes) — le réservoir déclaré. Sans date de contrôle → le front dit « jamais
    contrôlé ». Clé = le `kind` du tuyau (jamais un identifiant technique de plus)."""
    from .couches_tuyau import registre as _tuyau_registre
    from ..registre.couverture import COUCHE_PAR_CLE_FRONT
    from ..registre.donnees import DONNEES
    from ..registre.valeur import _RESERVOIR_NAME_ILIKE
    fabrications = {"build-mvt": "tuiles reconstruites à la bascule",
                    "geom_simple": "table matérialisée", "vue": "vue dérivée",
                    "requete": "lue en direct de la base", "wmts_distant": "tuiles IGN en direct"}
    # date du dernier contrôle par source — MÊME définition que la garantie G5 (verrou_g5) :
    # le plus récent entre le dernier passage de la sonde de veille et la dernière synchro. NULL
    # (source non surveillée, ex. seed statique) → le front affichera « jamais contrôlé ».
    checks = {int(r["id"]): r["dernier_controle"] for r in db.execute(text(
        "SELECT d.id, GREATEST(v.dernier_passage_at, d.last_sync_at) AS dernier_controle "
        "FROM data_sources d LEFT JOIN source_veille v ON v.source_id = d.id")).mappings().all()
        if r["dernier_controle"] is not None}

    def source_reelle(c):
        """(source_id, nom, millésime) via le data_source_id RÉEL des lignes servies."""
        best = None
        for sk, subs in (c.resolution or ()):
            q = ("SELECT ds.id, ds.name, ds.source_millesime, count(*) n FROM spatial_layers sl "
                 "JOIN data_sources ds ON ds.id = sl.data_source_id WHERE sl.kind = :k")
            p = {"k": sk}
            if subs:
                q += " AND sl.subtype = ANY(:s)"; p["s"] = list(subs)
            q += " GROUP BY ds.id, ds.name, ds.source_millesime ORDER BY n DESC LIMIT 1"
            row = db.execute(text(q), p).first()
            if row and (best is None or row[3] > best[3]):
                best = row
        return (best[0], best[1], best[2]) if best else None

    def source_declaree(cid):
        """(source_id, nom, millésime) du réservoir déclaré — pour les repères dérivés."""
        for rid in (getattr(DONNEES.get(cid), "reservoirs", ()) or ()):
            motif = _RESERVOIR_NAME_ILIKE.get(rid)
            if motif:
                row = db.execute(text(
                    "SELECT id, name, source_millesime FROM data_sources WHERE name ILIKE :m LIMIT 1"),
                    {"m": motif}).first()
                if row:
                    return (row[0], row[1], row[2])
        return None

    out: dict = {}
    for kind, c in _tuyau_registre().items():
        fk = _KIND2FRONT_INFO.get(kind, kind)
        cid = COUCHE_PAR_CLE_FRONT.get(fk)
        info = source_reelle(c) if c.resolution else source_declaree(cid)
        sid, nom, mill = info if info else (None, None, None)
        date_ctrl = checks.get(sid) if sid else None
        d = DONNEES.get(cid) if cid else None
        out[kind] = {
            "source": nom or "référentiel embarqué (seed)",
            "millesime": mill,
            "date_controle": date_ctrl.isoformat() if date_ctrl else None,
            # SOURCES-CORRECTION-2 lot 3 — fabrication pour CHAQUE couche : la carte DONNEES (via cid)
            # quand elle existe, sinon le défaut vrai du tuyau vectoriel (toute couche du registre est
            # reconstruite à la bascule). Sans ce défaut, les kinds absents du pont COUCHE_PAR_CLE_FRONT
            # (hérité, partiel) affichaient une fabrication vide dans le « i ».
            "fabrication": (fabrications.get((getattr(d, "fabrication", "") or ""),
                                             getattr(d, "fabrication", None)) if d else None)
                           or "reconstruite à la bascule (tuyau vectoriel)",
        }
    # VERIF-FIX-1 (Q2) — les deux couches RASTER déclarées côté front (WMTS IGN en direct, hors tuyau
    # vectoriel) portaient leur source uniquement dans la prose du « i ». On la DÉCLARE ici, au même
    # robinet que toute autre couche : le front rend `meta.source` (le millésime reste admin, comme
    # partout). Tuiles servies en direct par la Géoplateforme → aucune date de contrôle (jamais synchro).
    out["courbes_niveau"] = {
        "source": "IGN Géoplateforme — courbes de niveau (WMTS ELEVATION.CONTOUR.LINE, dérivée RGE ALTI)",
        "millesime": "RGE ALTI 2025", "date_controle": None, "fabrication": "tuiles IGN en direct",
    }
    out["enr_habitation"] = {
        "source": "IGN Géoplateforme — contraintes EnR près des habitations (WMTS ENR.PERIMETRE.HABITATION, loi APER)",
        "millesime": "APER (périmètres habitations)", "date_controle": None, "fabrication": "tuiles IGN en direct",
    }
    return out


@app.get("/sources/couches")
def sources_couches() -> dict:
    """COUCHES-REGISTRE-2 lot 3 — le SENS INVERSE : pour chaque source (nom), la liste des couches
    carte qu'elle alimente (kind + nom), pour que le détail d'un réservoir dans le Circuit les liste,
    chacune cliquable vers la carte. Dérivé du registre (NOM_VERS_SLUG → RESERVOIR_TABLES.couches →
    kinds du tuyau) — jamais saisi deux fois."""
    from .couches_tuyau import registre as _tuyau_registre, _charger_hors_registre
    from ..registre import tables as _T
    from ..registre.declarations import couches_carte
    from ..circuit_etats import NOM_VERS_SLUG
    reg = _tuyau_registre()
    noms = {c["kind"]: c.get("nom") or c["kind"] for c in couches_carte()}
    noms.update({c["kind"]: c.get("nom") or c["kind"] for c in _charger_hors_registre()})  # limites/batiment
    # kind STOCKÉ (côté RESERVOIR_TABLES) → kind(s) du tuyau (résolution inversée ; repère dérivé = lui-même)
    stocked_to_tuyau: dict[str, list[str]] = {}
    for kind, c in reg.items():
        for sk, _ in (c.resolution or ()):
            stocked_to_tuyau.setdefault(sk, []).append(kind)
        if not c.resolution:
            stocked_to_tuyau.setdefault(kind, []).append(kind)
    out: dict[str, list] = {}
    for name, slug in NOM_VERS_SLUG.items():
        rt = _T.RESERVOIR_TABLES.get(slug)
        if rt is None:
            continue
        vus: set[str] = set()
        couches: list[dict] = []
        for stocked in (getattr(rt, "couches", None) or ()):
            for tk in stocked_to_tuyau.get(stocked, []):
                if tk in reg and tk not in vus:
                    vus.add(tk)
                    couches.append({"kind": tk, "nom": noms.get(tk, tk)})
        if couches:
            out[name] = couches
    return out


@app.get("/sources/rattachements")
def sources_rattachements() -> dict:
    """CIRCUIT-SOURCES-1 lot 3 · DASHBOARD-4b lot 1 — pour chaque source (clé = data_sources.name), TOUT
    ce qu'elle nourrit, en SIX blocs DISTINCTS lus du registre (le 7e, « Couches carte », vient de
    /sources/couches) — plus jamais un fourre-tout « Ailleurs » :
      - fiche_parcelle : sections de la fiche parcelle (V5d)   [{ligne, cible, rid}]
      - fiche_commune  : cartes de la fiche commune (V5e)      [{ligne, cible, rid}]
      - outils         : outils du menu (V5f)                  [{ligne, cible, rid}]
      - documents      : Dossier · Financier · Apporteur · Pré-dossier … (exports/miroir) [{ligne, cible, rid}]
      - copilote       : fonctions du Copilote                 [{ligne, cible, rid}]
      - radar          : veilles / Radar                       [{ligne, cible, rid}]
    Chemin : NOM_VERS_SLUG → donnees.py (réservoirs) → robinets.py (catégorie+parent+id) + déclarations
    fiche parcelle (sections). `rid` = l'id du robinet-élément, pour ouvrir son détail (sens inverse,
    lot 2). Chaque bloc est TOUJOURS présent (vide → « aucun »). Les surfaces internes/admin
    (page_client, projets, crm, notification, admin) ne sont pas des surfaces client : hors des 7 blocs."""
    from ..registre.donnees import DONNEES
    from ..registre.robinets import ROBINETS
    from ..registre import declarations as DEC
    from ..circuit_etats import NOM_VERS_SLUG
    slug2don: dict[str, list[str]] = {}
    for cid, d in DONNEES.items():
        for s in d.reservoirs:
            slug2don.setdefault(s, []).append(cid)
    don2rob: dict[str, list[tuple]] = {}
    for rid, r in ROBINETS.items():
        for cid in r.chiffres:
            don2rob.setdefault(cid, []).append((r.categorie, r.parent, r.nom, rid))
    # donnée → section(s) de la fiche parcelle, DÉCLARÉES (V5d) : complète les robinets fiche_parcelle.
    quoi2sec: dict[str, set] = {}
    for s in DEC.charger()[0]:
        if s.categorie == "fiche":
            for ligne in s.donnees:
                if ligne.section:
                    quoi2sec.setdefault(ligne.quoi, set()).add(ligne.section)
    # catégorie de robinet → bloc des 7 (couche/fond = bloc Couches, servi ailleurs).
    def _bloc(cat: str, parent: str | None) -> str | None:
        if cat == "fiche":
            return "fiche_commune" if parent == "fiche_commune" else "fiche_parcelle"
        return {"outil": "outils", "pdf": "documents", "copilote": "copilote", "veille": "radar"}.get(cat)
    BLOCS = ("fiche_parcelle", "fiche_commune", "outils", "documents", "copilote", "radar")
    out: dict[str, dict] = {}
    for name, slug in NOM_VERS_SLUG.items():
        donnees = sorted(set(slug2don.get(slug, []))) if slug else []
        blocs: dict[str, list] = {b: [] for b in BLOCS}
        vus: dict[str, set] = {b: set() for b in BLOCS}
        for cid in donnees:
            d = DONNEES.get(cid)
            if d is None:
                continue
            for cat, par, nom, rid in don2rob.get(cid, []):
                b = _bloc(cat, par)
                if b is None:
                    continue  # couche/fond (bloc dédié) ou surface interne (hors 7 blocs client)
                key = (d.libelle, nom)
                if key not in vus[b]:
                    vus[b].add(key)
                    blocs[b].append({"ligne": d.libelle, "cible": nom, "rid": rid})
            for sec in quoi2sec.get(cid, ()):  # section DÉCLARÉE (V5d) sans robinet fiche_parcelle explicite
                key = (d.libelle, sec)
                if key not in vus["fiche_parcelle"]:
                    vus["fiche_parcelle"].add(key)
                    blocs["fiche_parcelle"].append({"ligne": d.libelle, "cible": sec, "rid": None})
        out[name] = blocs
    return out


@app.get("/sources/par-element")
def sources_par_element() -> dict:
    """DASHBOARD-4b lot 2 — LE SENS INVERSE : pour chaque ÉLÉMENT (une couche · une section de fiche ·
    une carte commune · un outil · un document · une fonction Copilote · une veille Radar), la liste de
    ses SOURCES (réservoirs vitrine), cliquables vers leur détail. Chemin inverse de
    /sources/rattachements + /sources/couches. Sert la recherche « sens inverse » de la page Données
    (décision 18/09 : ce sens vit ICI, rien côté client). Retour {elements: [{id, nom, categorie,
    sources[]}]} trié. `id` = rid du robinet, ou « couche:<kind> » pour une couche."""
    from ..registre.donnees import DONNEES
    from ..registre.robinets import ROBINETS
    from ..circuit_etats import NOM_VERS_SLUG
    slug2nom = {slug: nom for nom, slug in NOM_VERS_SLUG.items() if slug}
    CAT_BLOC = {"outil": "outils", "pdf": "documents", "copilote": "copilote", "veille": "radar"}
    elements: list[dict] = []
    for rid, r in ROBINETS.items():
        if r.categorie == "fiche":
            bloc = "fiche_commune" if r.parent == "fiche_commune" else "fiche_parcelle"
        else:
            bloc = CAT_BLOC.get(r.categorie)
        if bloc is None:
            continue  # couche/fond (traité via l'inverse couches) ou surface interne (hors 7 blocs)
        sources: list[str] = []
        vus: set = set()
        for cid in r.chiffres:
            d = DONNEES.get(cid)
            if d is None:
                continue
            for slug in d.reservoirs:
                nom = slug2nom.get(slug)
                if nom and nom not in vus:
                    vus.add(nom)
                    sources.append(nom)
        elements.append({"id": rid, "nom": r.nom, "categorie": bloc, "sources": sorted(sources)})
    # couches : inverse de sources_couches (source → couches) → couche → sources.
    couche_sources: dict[str, dict] = {}
    for name, couches in sources_couches().items():
        for c in couches:
            e = couche_sources.setdefault(c["kind"], {"id": f"couche:{c['kind']}", "nom": c["nom"],
                                                       "categorie": "couche", "_src": set()})
            e["_src"].add(name)
    for e in couche_sources.values():
        elements.append({"id": e["id"], "nom": e["nom"], "categorie": "couche",
                         "sources": sorted(e["_src"])})
    elements.sort(key=lambda e: (e["categorie"], e["nom"].lower()))
    return {"elements": elements}


@app.get("/sources/calibrages")
def sources_calibrages() -> dict:
    """PLU-CALIBRAGE-1 lot 2 — pour le réservoir GPU (clé = data_sources.name), la liste de ses
    LECTEURS calibrage : un par commune dotée d'un PLU (via destinations.calibrages_gpu),
    avec l'état repris de destinations.etat_commune (« à jour » / « à revérifier » quand une
    nouvelle version du PLU est servie / « non calibré »). Même forme que /sources/couches :
    {nom_source: [calibrages]} — le détail Circuit du réservoir GPU les liste. 23 lecteurs de
    plus sur une source existante, aucun job nouveau."""
    from ..circuit_etats import NOM_VERS_SLUG
    from ..plu.destinations import calibrages_gpu
    cal = calibrages_gpu()
    out: dict[str, list] = {}
    for name, slug in NOM_VERS_SLUG.items():
        if slug == "gpu_plu_api_carto":
            out[name] = cal
    return out


@app.get("/map/bati")
def map_bati(commune: str | None = None, db: Session = Depends(get_db)) -> dict:
    """Taux de bâti par parcelle (BD TOPO), pour le mode carte « mutabilité » (LOT 2).

    Calcul à la demande (spatial geom_2975) — la couche par défaut (verdict) reste rapide.
    `disponible=false` si la couche bâtiments n'est pas ingérée → l'UI le dit, ne ment pas."""
    from .. import bati as bati_mod
    commune = commune or config.get_settings().pilot_commune_name
    if not bati_mod.layer_available(db):
        return {"commune": commune, "disponible": False, "ratios": {}}
    rows = db.execute(
        text("SELECT id, idu FROM parcels WHERE commune = :c"), {"c": commune}
    ).all()
    id2idu = {r[0]: r[1] for r in rows}
    stats = bati_mod.stats_batch(db, list(id2idu.keys()))
    ratios = {id2idu[pid]: round(s.get("bati_ratio", 0.0), 3) for pid, s in stats.items()}
    return {"commune": commune, "disponible": True, "ratios": ratios}


@app.get("/map/batiments.geojson")
def map_batiments_geojson(bbox: str = Query(..., description="minLon,minLat,maxLon,maxLat (WGS84)"),
                          db: Session = Depends(get_db)) -> dict:
    """RECETTE-6 (A3) — le BÂTI de la BBOX pour l'extrusion 3D : empreinte au sol (BD TOPO) + hauteur
    (`attrs.hauteur`, la MÊME que sert l'Apporteur « … m au sol · … m de haut »), OU — à défaut — le
    faîtage LiDAR MESURÉ de la parcelle (VERIF-FIX-1). Aucune hauteur du tout → EXCLU (jamais d'extrusion
    inventée, décision Vic). Borné à la BBOX + plafond 8000, JAMAIS l'île entière."""
    try:
        xmin, ymin, xmax, ymax = (float(x) for x in bbox.split(","))
    except Exception:
        raise HTTPException(422, "bbox invalide (attendu : minLon,minLat,maxLon,maxLat)")
    # RECETTE-9 T9 — l'extrusion préfère le FAÎTAGE LiDAR MESURÉ (sourcé) quand la parcelle du bâtiment
    # a été ingérée (table `batiment_hauteur_lidar`), sinon la hauteur BD TOPO déclarée (estimé). Le flag
    # `lidar` par bâtiment permet au front de distinguer mesuré/estimé. Join borné (table bornée).
    _lid_ok = bool(db.execute(text("SELECT to_regclass('batiment_hauteur_lidar')")).scalar())
    _h_expr = ("round(COALESCE(hl.faitage_m::numeric, (attrs->>'hauteur')::numeric), 1)"
               if _lid_ok else "round((attrs->>'hauteur')::numeric, 1)")
    _lid_col = "(hl.faitage_m IS NOT NULL)" if _lid_ok else "false"
    # VERIF-FIX-1 (Q4) — le filtre de disponibilité de hauteur s'applique APRÈS le JOIN LiDAR :
    # un bâtiment BD TOPO sans `attrs.hauteur` propre mais dont la parcelle porte un faîtage LiDAR
    # mesuré était auparavant EXCLU (filtre `attrs.hauteur IS NOT NULL` posé avant le JOIN). Désormais
    # on retient le bâtiment dès qu'une hauteur existe — LiDAR mesuré OU BD TOPO déclarée. Aucune
    # extrusion inventée : si les deux manquent, le bâtiment reste exclu.
    _h_avail = ("(hl.faitage_m IS NOT NULL OR (sl.attrs->>'hauteur') IS NOT NULL)"
                if _lid_ok else "(sl.attrs->>'hauteur') IS NOT NULL")
    # CHASSE-INVARIANTS-FIX-2 (1) — l'extrusion 3D lit la MÊME borne : un faîtage aberrant devient NULL,
    # l'extrusion retombe sur la hauteur BD TOPO (COALESCE) et le flag `lidar` passe à false (jamais 53 km).
    _lid_join = ("""LEFT JOIN LATERAL (
            SELECT labuse_hauteur_lidar_m(bhl.faitage_m) AS faitage_m FROM parcels p JOIN batiment_hauteur_lidar bhl ON bhl.idu = p.idu
            WHERE ST_Intersects(p.geom_2975, sl.geom_2975) LIMIT 1) hl ON true""" if _lid_ok else "")
    fc = db.execute(text(f"""
      SELECT jsonb_build_object('type','FeatureCollection','features',
        COALESCE(jsonb_agg(jsonb_build_object(
          'type','Feature',
          'geometry', ST_AsGeoJSON(b.geom, 6)::jsonb,
          'properties', jsonb_build_object('h', b.h, 'lidar', b.lidar)
        )), '[]'::jsonb))
      FROM (
        SELECT sl.geom, {_h_expr} AS h, {_lid_col} AS lidar FROM spatial_layers sl
        {_lid_join}
        WHERE sl.kind = 'batiment'
          AND {_h_avail}
          AND sl.geom && ST_MakeEnvelope(:xmin, :ymin, :xmax, :ymax, 4326)
        LIMIT 8000
      ) b
    """), {"xmin": xmin, "ymin": ymin, "xmax": xmax, "ymax": ymax}).scalar()
    return fc


@app.get("/assemblages")
def assemblages(commune: str | None = None, limit: int = Query(100, ge=1, le=500),
                db: Session = Depends(get_db)) -> dict:
    """Liste dédiée des assemblages fonciers (Lot C5) : paires contiguës qui, réunies,
    franchissent le seuil de taille — même propriétaire morale priorisé."""
    from .. import assemblage
    commune = commune or config.get_settings().pilot_commune_name
    groups = assemblage.find_assemblages(db, commune, limit=limit)
    return {"commune": commune, "count": len(groups),
            "prioritaires": sum(1 for g in groups if g["meme_proprietaire"]), "assemblages": groups}


@app.get("/assemblage/study")
def assemblage_study(idus: str, db: Session = Depends(get_db)) -> dict:
    """Étude de faisabilité sur un ENSEMBLE de parcelles regroupées (LOT 2) : surface cumulée,
    capacité cumulée (SDP / logements) et bilan cumulé, par AGRÉGATION des faisabilités
    par parcelle. Vérifie la contiguïté (mitoyenneté) — jamais d'assemblage fabriqué.
    `idus` = liste séparée par des virgules (cap à 8)."""
    from ..assemblage import aggregate_assiette, verdicts_contiguite
    idu_list = [s.strip() for s in idus.split(",") if s.strip()][:8]
    for i in idu_list:
        _check_idu(i)
    if len(idu_list) < 2:
        raise HTTPException(400, "Sélectionnez au moins 2 parcelles mitoyennes.")
    parcels = db.execute(
        select(models.Parcel).where(models.Parcel.idu.in_(idu_list))
    ).scalars().all()
    if len(parcels) < 2:
        raise HTTPException(404, "Parcelles introuvables.")
    ids = [p.id for p in parcels]
    # OUTIL-ASSEMBLAGE-FIX-1 (LOT 1) — contiguïté en TROIS verdicts (MÊME moteur que l'écran,
    # `verdicts_contiguite`) : `contigu` STRICT = vrais bords partagés partout ; `relie` = assiette
    # d'un bloc (inclut contact ponctuel/petit vide) ; `lien_faible` = reliée mais pas d'un seul tenant.
    # Plus de buffer-union qui confondait un contact ponctuel avec une vraie mitoyenneté.
    vc = verdicts_contiguite(db, ids)
    contigu = vc["contigu"]
    agg = aggregate_assiette(db, parcels)   # capacité + bilan cumulés (source unique)
    return {
        "idus": [p.idu for p in parcels],
        "n_parcelles": len(parcels),
        "contigu": contigu, "relie": vc["relie"], "tenant_unique": vc["tenant_unique"],
        "lien_faible": vc["lien_faible"],
        "surface_cumulee_m2": agg["surface_cumulee_m2"],
        # NU-G-007 — part de l'assiette EN ZONE CONSTRUCTIBLE + % hors zone (alignés sur le
        # `bilan_surfacique` de l'Étude) : la SDP est bornée à cette part, le % hors zone est DIT.
        "surface_constructible_m2": agg.get("surface_constructible_m2"),
        "pct_hors_zone": agg.get("pct_hors_zone"),
        # LOGEMENTS-SOURCE-UNIQUE — plus de fourchette de logements (ancien calcul de capacité) :
        # le nombre de logements n'a qu'une source, l'Étude de faisabilité (moteur d'implantation).
        "capacite": {"sdp_m2": agg["sdp_m2"]},
        "ca": agg["ca"],
        "charge_fonciere": agg["charge_fonciere"],
        "n_chiffrables": agg["n_chiffrables"],
        "note": ("Faisabilité cumulée par agrégation des parcelles. "
                 + ("Ensemble mitoyen (contigu). " if contigu else "⚠ Parcelles non contiguës — ce n'est pas un assemblage mitoyen. ")
                 + "Surfaces et capacités indicatives ; accords propriétaires, géométrie d'opération "
                 "et règlement (reculs, mutualisation) restent à valider."),
    }


@app.get("/shortlist")
def shortlist(commune: str | None = None, limit: int = Query(5, ge=1, le=20),
              db: Session = Depends(get_db)) -> dict:
    """Shortlist promoteur — « les N sujets à traiter aujourd'hui ».

    Priorisation PROMOTEUR (pas le score brut) : exploitabilité + fiabilité + densification +
    poids économique + actionnabilité propriétaire − risque, puis bonus d'assemblage sur le
    haut du panier (enrichi via la fiche existante). Aucune donnée inventée : tout provient
    d'évaluations déjà calculées ; ce qui manque reste explicitement nul côté UI."""
    from .. import shortlist as sl
    from ..verdict_servi import TIERS_SERVABLES
    commune = commune or config.get_settings().pilot_commune_name
    # M34 (dette #14) : candidats = parcelles SERVIES dans un tier actif du run servi —
    # plus jamais le statut cascade legacy. `status` = tier servi (traduction unique) ;
    # les scores legacy restent des entrées de priorisation informatives, le motif de
    # déclassement non-franc reste un malus de risque (vigilance), pas un verdict.
    rows = db.execute(
        text(
            """
            SELECT p.idu, p.commune, p.surface_m2,
                   s.tier AS status, s.rang,
                   e.opportunity_score, e.completeness_score,
                   d.detail AS downgrade_reason,
                   r.sous_densite, r.sdp_residuelle_m2,
                   own.groupe AS own_groupe, own.forme_juridique AS own_forme, own.denomination AS own_denom
            FROM parcels p
            JOIN parcel_p_score_v2 s ON s.parcelle_id = p.idu AND s.run_id = :run
                 AND s.tier = ANY(:servables)
            LEFT JOIN LATERAL (
                SELECT opportunity_score, completeness_score
                FROM parcel_evaluations e WHERE e.parcel_id = p.id
                ORDER BY evaluated_at DESC LIMIT 1
            ) e ON true
            LEFT JOIN LATERAL (
                -- CONNEXIONS-2 Lot 1 (KO-2) : motif de déclassement lu dans la cascade SERVIE
                -- run-scopée (dryrun_cascade_results du run épinglé), plus la table LIVE cascade_results.
                SELECT detail FROM dryrun_cascade_results
                WHERE parcel_id = p.id AND run_label = :run AND layer_name = 'declassement' LIMIT 1
            ) d ON true
            LEFT JOIN parcel_residuel r ON r.parcel_id = p.id AND r.cause IS NULL
            LEFT JOIN parcelle_personne_morale own ON own.idu = p.idu AND """ + _sql_pmp(db, "own") + """
            WHERE p.commune = :c
            """
        ), {"c": commune, "run": runs.current(), "servables": list(TIERS_SERVABLES)}
    ).mappings().all()
    candidates = [
        {**{k: r[k] for k in ("idu", "commune", "surface_m2", "status", "rang",
                              "opportunity_score", "completeness_score", "downgrade_reason",
                              "sous_densite", "sdp_residuelle_m2")},
         "owner_famille": _owner_famille(r["own_groupe"], r["own_forme"], r["own_denom"])}
        for r in rows
    ]
    # 1) classement « cheap » → 2) enrichissement du panier → 3) bonus assemblage → 4) re-tri.
    pool = sl.rank_candidates(candidates, pool=min(max(limit * 2, limit), 12))
    enriched = []
    for row in pool:
        try:
            fiche = _build_fiche(db, row["idu"], with_assistant=False)
        except Exception:  # noqa: BLE001 - un sujet illisible ne casse jamais la shortlist
            fiche = None
        asm = ((fiche or {}).get("voisinage") or {}).get("assemblage") or {}
        fiab = (((fiche or {}).get("faisabilite") or {}).get("bilan") or {}).get("fiabilite")
        ab = sl.assemblage_bonus(bool(asm.get("possible")), asm.get("surface_cumulee_m2"))
        mb = sl.marche_bonus(fiab)
        row["_priority"] = (row.get("_priority") or 0) + ab + mb
        if isinstance(row.get("_components"), dict):
            row["_components"].update({"assemblage": ab, "marche": mb})   # transparence calibration
        enriched.append((row, fiche))
    enriched.sort(key=lambda t: (-(t[0].get("_priority") or 0),
                                 -(t[0].get("opportunity_score") or 0), t[0].get("idu") or ""))
    sujets = [sl.assemble_sujet(i + 1, row, fiche) for i, (row, fiche) in enumerate(enriched[:limit])]
    return {
        "commune": commune,
        "count": len(sujets),
        "candidates_total": len(candidates),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "sujets": sujets,
    }


# ───────────────────────────── Radar Mutation : SUPPRIMÉ (M35 Lot E) ─────────────────────
# Le moteur V1 (src/labuse/mutation.py, pondérations placeholder, hors tiers, zéro UI) et ses
# 3 endpoints d'exploration [NON SERVI — ALGO-1 §7-G] sont retirés — décision Vic M35 (ALGO-1
# recommandait conserver-documenter ; le maintien d'un deuxième « score » non servi nuisait à
# la confiance). Récupération : git revert (module + endpoints + tests dans l'historique).


# ═══ M-RENOUV lot B — segment Renouvellement : couche carte + liste (LECTURE SEULE) ═══
# DOCTRINE : parcelles OCCUPÉES, « potentiel de renouvellement urbain », jamais
# « opportunité » ; vitrine parallèle, jamais mélangée aux Chaudes/Brûlantes (le flux
# principal /parcels n'est PAS touché). Toggle OFF par défaut côté carte.

@app.get("/map/renouvellement.geojson")
def renouvellement_geojson(commune: str | None = None,
                           limit: int = Query(1500, ge=1, le=3000),
                           db: Session = Depends(get_db)) -> dict:
    """Calque carte du segment Renouvellement : géométries des MEILLEURS rangs (île ou
    commune), score/rang en propriétés. `total` et `servis` sont renvoyés — la légende
    dit si le calque est tronqué (jamais un « tout » silencieux)."""
    if not db.execute(text("SELECT to_regclass('parcel_renouvellement') IS NOT NULL")).scalar():
        return {"type": "FeatureCollection", "features": [], "total": 0, "servis": 0}
    # M47 : TOUJOURS scopé sur le run servi (config/served_run.txt via Q_A_RUN_LABEL) ; commune en sus.
    where = "WHERE r.run_label = :run" + (" AND p.commune = :c" if commune else "")
    rows = db.execute(text(f"""
        SELECT r.idu, r.renouv_score, r.rang_segment, r.rang_commune, ST_AsGeoJSON(p.geom) AS g
        FROM parcel_renouvellement r JOIN parcels p ON p.idu = r.idu
        {where} ORDER BY r.rang_segment LIMIT :n"""),
        {"c": commune, "n": limit, "run": runs.current()}).all()
    meta = db.execute(text(f"""
        SELECT count(*) AS n, to_char(max(r.computed_at), 'YYYY-MM-DD') AS maj
        FROM parcel_renouvellement r JOIN parcels p ON p.idu = r.idu {where}"""),
        {"c": commune, "run": runs.current()}).mappings().first()
    total = int(meta["n"] or 0)
    feats = [{"type": "Feature", "geometry": json.loads(g),
              "properties": {"idu": idu, "renouv_score": float(sc) if sc is not None else None,
                             "rang_segment": rg, "rang_commune": rc}}
             for idu, sc, rg, rc, g in rows if g]
    # M47 (P2) : millésime/source de la couche servie (run servi + date de matérialisation).
    return {"type": "FeatureCollection", "features": feats, "total": total, "servis": len(feats),
            "source": "Analyse LABUSE", "run_label": runs.current(), "maj": meta["maj"]}


def _renouv_liste_cap() -> int:
    """Plafond de la liste EN CONFIG (config/renouvellement.yaml `liste_max`, défaut 400) — jamais
    un LIMIT en dur ; l'écran DIT « les N premières sur M »."""
    try:
        from ..config import load_yaml_config
        return int(load_yaml_config("renouvellement").get("liste_max", 400))
    except Exception:  # noqa: BLE001
        return 400


@app.get("/renouvellement/liste")
def renouvellement_liste(commune: str | None = None,
                         sort: str = Query("score", pattern="^(score|sdp|surface|rang_commune)$"),
                         limit: int = Query(0, ge=0, le=2000), offset: int = Query(0, ge=0),
                         db: Session = Depends(get_db)) -> dict:
    """Liste du segment (triable, score par défaut). Sert l'outil dédié — JAMAIS le flux principal
    (doctrine : pas de mélange avec les tiers servis). Chaque ligne porte AUSSI son tier v2 servi
    (run servi) → la puce d'action (verdictMeta) dit le vrai verdict, jamais « Classement historique »."""
    if not db.execute(text("SELECT to_regclass('parcel_renouvellement') IS NOT NULL")).scalar():
        raise HTTPException(503, "segment non calculé (table absente).")
    from ..renouvellement import LIBELLE_SEGMENT, LIBELLES_COMPOSANTES
    cap = _renouv_liste_cap()
    eff = cap if not limit else min(limit, cap)   # plafond EN CONFIG, jamais muet (cf. `cap` servi)
    # RECETTE-1 R7 : le tri par défaut « score » lisait `renouv_score DESC, r.idu` — SANS index →
    # Parallel Seq Scan + top-N sort des 67 260 lignes du run À CHAQUE page (coût croissant avec
    # l'OFFSET). Or `rang_segment` EST bâti comme rank() OVER (ORDER BY score DESC, idu) (cf.
    # renouvellement.py) : trier par `r.rang_segment` (indexé `ix_renouv_rang`) donne l'ordre
    # STRICTEMENT IDENTIQUE (idu unique ⇒ bijection) via Index Scan (mesuré 18 ms → 3,4 ms au fond
    # de liste, sortie vérifiée identique). Aucun changement de schéma, aucune ligne réordonnée.
    orders = {"score": "r.rang_segment",
              "sdp": "r.sdp_residuelle_m2 DESC NULLS LAST, r.idu",
              "surface": "r.surface_m2 DESC NULLS LAST, r.idu",
              "rang_commune": "r.commune, r.rang_commune"}
    # M47 : TOUJOURS scopé sur le run servi (config/served_run.txt via Q_A_RUN_LABEL) ; commune en sus.
    where = "WHERE r.run_label = :run" + (" AND p.commune = :c" if commune else "")
    # tier v2 + étage 0 du RUN SERVI (puce d'action M135/M137, même patron que le comparateur) ; jamais
    # de statut matrice legacy servi → verdictMeta ne retombe jamais sur « Classement historique ».
    rows = db.execute(text(f"""
        SELECT r.idu, p.commune AS commune_nom, r.commune AS commune_insee, r.renouv_score,
               r.comp_potentiel, r.comp_assiette, r.comp_marche,
               r.code_bati_origine, r.sdp_residuelle_m2, r.sdp_nette_m2, r.contrainte_pct,
               r.surface_m2, r.zone_plu,
               r.rang_segment, r.rang_commune,
               s2.tier AS tier_v2,
               (d.status IN ('exclue', 'faux_positif_probable')) AS etage0
        FROM parcel_renouvellement r
        JOIN parcels p ON p.idu = r.idu
        LEFT JOIN parcel_p_score_v2 s2 ON s2.parcelle_id = r.idu AND s2.run_id = :run
        LEFT JOIN dryrun_parcel_evaluations d ON d.parcel_id = p.id AND d.run_label = :drun
        {where} ORDER BY {orders[sort]} LIMIT :n OFFSET :o"""),
        {"c": commune, "n": eff, "o": offset, "run": runs.current(),
         # CHASSE-FIX-2 (D06, même famille que D05) — l'étage 0 se lit sur le run de CASCADE
         # (q_v13_sources1), pas sur le run servi BRUT (q_v16) absent de dryrun_parcel_evaluations.
         # Sans cette résolution d.status était toujours NULL → la puce « écartée » jamais allumée.
         "drun": _cascade_run(db, runs.current())}).mappings().all()
    meta = db.execute(text(f"""
        SELECT count(*) AS n, to_char(max(r.computed_at), 'YYYY-MM-DD') AS maj
        FROM parcel_renouvellement r JOIN parcels p ON p.idu = r.idu {where}"""),
        {"c": commune, "run": runs.current()}).mappings().first()
    total = int(meta["n"] or 0)
    # OUTILS-S1 (Lot C) — « pas un instantané figé ». `parcel_renouvellement` est un précalcul
    # ÉPINGLÉ à un run (`run_label`, relancé à la main par `labuse renouv`). L'écran ne montrait que
    # `maj` (date de matérialisation) : rien ne disait QUEL run, ni que la table pouvait dater d'AVANT
    # le run servi. Si la bascule fait avancer le run servi sans relancer le précalcul, le WHERE
    # `run_label = :run` ne renvoie plus RIEN → l'outil se vide EN SILENCE. On expose donc le run
    # réellement disponible et un drapeau `perime` pour le DIRE (jamais un zéro muet).
    precalc = db.execute(text(
        "SELECT run_label, to_char(max(computed_at), 'YYYY-MM-DD') AS maj "
        "FROM parcel_renouvellement GROUP BY run_label ORDER BY max(computed_at) DESC LIMIT 1")
    ).mappings().first()
    run_precalc = precalc["run_label"] if precalc else None
    perime = bool(run_precalc and run_precalc != runs.current())
    maj = meta["maj"] or (precalc["maj"] if precalc else None)
    # M47 (P2) : millésime/source de la couche servie (run servi + date de matérialisation).
    return {"total": total, "n": len(rows), "cap": cap, "tronquee": total > len(rows),
            "items": [dict(r) for r in rows],
            "source": "Analyse LABUSE", "run_label": runs.current(), "maj": maj,
            "run_precalc": run_precalc, "run_servi": runs.current(), "perime": perime,
            "libelle": LIBELLE_SEGMENT, "composantes_libelles": LIBELLES_COMPOSANTES,
            "avertissement": ("Parcelles occupées : potentiel physique et réglementaire de "
                              "densification — ni une mise en vente prévisible, ni une "
                              "opportunité qualifiée.")}


# RETOURS-16 V1 — le proxy ortho vit dans son module (api/ortho_proxy.py) : TOUTES les sources
# ortho y passent (Express, mosaïque monde, millésimes) — fondu de côte + rognage du no-data,
# aplat de mer unique côté canvas, cache disque. Routeur inclus en bas de fichier.


@app.get("/map/permits.geojson")
def permits_geojson(commune: str | None = None, db: Session = Depends(get_db)) -> dict:
    """Marqueurs SITADEL (Lot C4) : autorisations d'urbanisme géolocalisées (point = parcelle
    rattachée). Pour la couche « permis » de la carte."""
    rows = db.execute(
        text(
            """SELECT s.permit_id, s.type, s.date, ST_AsGeoJSON(s.geom) AS g
               FROM sitadel_permits s
               WHERE s.geom IS NOT NULL AND (CAST(:c AS text) IS NULL OR s.commune = :c)"""
        ), {"c": commune}
    ).mappings().all()
    feats = [{"type": "Feature", "geometry": json.loads(r["g"]),
              "properties": {"num": r["permit_id"], "type": r["type"],
                             "date": r["date"].date().isoformat() if r["date"] else None}}
             for r in rows if r["g"]]
    return {"type": "FeatureCollection", "features": feats}


def _check_idu(idu: str) -> str:
    """Valide la forme d'un IDU avant tout accès DB : un octet nul ou un caractère de
    contrôle dans le chemin provoquait un 500 (erreur driver) au lieu d'un 404 propre
    (audit O5). Alphanumérique ≤ 20 caractères, sinon 404 — jamais d'erreur serveur.

    FIX-NU3-2 (H-m01) — NORMALISE la casse et les espaces AVANT de valider : les IDU en base
    sont en MAJUSCULES, donc un lien collé/saisi en minuscules (`97411000ie0241`) ou avec un
    espace de bord passait la regex puis ne matchait plus → « inconnue » à tort. On `strip()`
    puis `upper()` ; la regex reste la ceinture contre les caractères hostiles. L'appelant DOIT
    utiliser la valeur RETOURNÉE (normalisée) pour sa requête."""
    import re as _re

    idu = (idu or "").strip().upper()
    if not _re.fullmatch(r"[0-9A-Z]{1,20}", idu):
        raise HTTPException(404, _detail_parcelle_inconnue())
    return idu


def _build_fiche(db: Session, idu: str, *, with_assistant: bool = True) -> dict:
    idu = _check_idu(idu)   # FIX-NU3-2 (H-m01) — utiliser l'IDU NORMALISÉ (casse/espaces) pour la requête
    p = db.execute(select(models.Parcel).where(models.Parcel.idu == idu)).scalar_one_or_none()
    if not p:
        raise HTTPException(404, _detail_parcelle_inconnue())
    ev = _latest_eval(db, p.id)
    lon, lat = db.execute(
        select(func.ST_X(p.__class__.centroid), func.ST_Y(p.__class__.centroid)).where(models.Parcel.id == p.id)
    ).one()

    # M73 §1 (bascule de rail) — md/html lisaient le rail LEGACY `cascade_results`,
    # divergent de la fiche écran (dryrun servi) : d'où « intersection marginale < 10 % » et les
    # niveaux d'aléa côte à côte. Doctrine « le dryrun servi fait foi » : on lit désormais la MÊME
    # cascade servie que _q_v2_fiche, dédupliquée (M46) et arbitrée/libellée (risques_arbitrage).
    # Le rail cascade_results n'alimente plus AUCUN document (déclaré mort, cf. RAPPORT_M73).
    cascade_rows = db.execute(
        text(
            """SELECT cr.layer_name, cr.result, cr.severity, cr.weight_applied, cr.detail,
                      ds.name AS source
               FROM dryrun_cascade_results cr LEFT JOIN data_sources ds ON ds.id = cr.data_source_id
               WHERE cr.run_label = :run AND cr.parcel_id = :pid
               ORDER BY abs(COALESCE(cr.weight_applied, 0)) DESC, cr.layer_name, cr.id"""  # cr.id : tiebreaker déterministe (cf. _q_v2_fiche)
        # CHASSE-DONNEES-FIX-1 (Lot 3) — la MÊME cascade servie que _q_v2_fiche : le run CASCADE
        # résolu (q_v18_sources), pas runs.current()=q_v18 scoring (0 ligne) → l'export md/html
        # servait « Cascade vide / Ont répondu : — » sur une fiche à cascade peuplée (C-03).
        ), {"pid": p.id, "run": _cascade_run(db, runs.current())}
    ).mappings().all()
    from .risques_arbitrage import arbitrer_risques
    _seen: set = set()
    cascade = []
    for r in cascade_rows:
        k = (r["layer_name"], r["result"], r["detail"])
        if k in _seen:
            continue
        _seen.add(k)
        cascade.append(dict(r))
    cascade = arbitrer_risques(cascade)
    reasons = [r for r in cascade if r["result"] in ("HARD_EXCLUDE", "SOFT_FLAG")]

    sources_responded = sorted({r["source"] for r in cascade if r["source"] and r["result"] != "UNKNOWN"})
    sources_silent = sorted({r["source"] for r in cascade if r["source"] and r["result"] == "UNKNOWN"})

    source_results = db.execute(
        text(
            """SELECT ds.name AS source, psr.status, psr.summary, psr.confidence_level
               FROM parcel_source_results psr JOIN data_sources ds ON ds.id = psr.data_source_id
               WHERE psr.parcel_id = :pid ORDER BY psr.fetched_at DESC"""
        ), {"pid": p.id}
    ).mappings().all()

    # Carte de pré-faisabilité (ÉTAPE B) — isolée, ne casse jamais la fiche si indispo.
    try:
        from ..faisabilite.db import fiche_payload
        faisabilite = fiche_payload(db, p.id)
    except Exception:  # noqa: BLE001 - module optionnel, dégrade en silence
        faisabilite = None

    # FIX-CRM-CLOISON C1 — la fiche legacy (servie par /explain et /export) NE LIT PLUS le pipeline.
    # `_build_fiche` n'a ni `request` ni compte : il ne peut PAS scoper `pipeline_entries`, et lisait
    # donc la prospection (PII de contact) de N'IMPORTE QUEL compte suivant la parcelle → FUITE
    # inter-comptes. La fiche premium `_q_v2_fiche` ne porte pas ce bloc ; l'app affiche l'état
    # « suivie » via `/pipeline/parcel/{idu}` (scopé, avec `request`). Bloc NEUTRE, AUCUN accès
    # pipeline (supprime aussi le 500 `MultipleResultsFound` quand ≥2 comptes suivent la même
    # parcelle — l'unicité est (compte, parcel)). `build_resume` se comporte comme pour une parcelle
    # non suivie (prospection vide = pas de contact manuel, pas d'action saisie).
    prosp_block = {
        "in_pipeline": False,
        "entry_id": None,
        "pipeline_status": None,
        "data": {},
        "statut_label": prospection.statut_label(None),
        "has_manual_contact": False,
        "disclaimer": prospection.disclaimer(),
    }

    # En-tête : verdict + LES DEUX scores (jamais l'opportunité seule).
    # M34 (dette #14, option a) : le statut est la TRADUCTION du tier servi (verdict_servi,
    # point de calcul unique) — le rail cascade legacy ne pilote plus AUCUN verdict. Ses
    # signaux non-francs (accès/pente/surface/bâti partiel) restent des VIGILANCES (resume),
    # ses scores restent informatifs. Constat : qa/m34/M34_P0_CONSTAT.md.
    from ..verdict_servi import verdict_servi
    from .resume import is_micro_opportunite
    vs = verdict_servi(db, idu)
    verdict_block = {
        "status": vs["statut"], "label": vs["label"],
        "tier": vs["tier"], "rang": vs["rang"], "servable": vs["servable"],
        # Badge « bâtie + division possible » (étage 3 du filtre bâti, M28) — nuance, pas
        # un déclassement.
        "badge_division": vs["badge_division"],
        "badge_division_libelle": vs["badge_division_libelle"],
        "motif": vs["motif"], "exception_registre": vs["exception_registre"],
        "source_run": vs["run"],
        "opportunity_score": ev.opportunity_score if ev else None,
        "completeness_score": ev.completeness_score if ev else None,
        "reasons": reasons,
        # Signal non-franc de la cascade legacy — VIGILANCE informative (jamais un verdict).
        "downgrade_reason": next((r["detail"] for r in cascade if r["layer_name"] == "declassement"), None),
        "evaluated_at": ev.evaluated_at if ev else None,
        "rules_version": ev.rules_version if ev else None,
        # Badge d'AFFICHAGE « micro-opportunité » (≤ 500 m²) — nuance promoteur (tiers hauts).
        "micro_opportunite": is_micro_opportunite(vs["statut"], p.surface_m2),
    }
    # Occupation bâtie (correctif R1) — ratio/nb/plus grand bâtiment + label prudent.
    from .. import bati as bati_mod
    bati_block = bati_mod.fiche_block(db, p.id, p.surface_m2)

    # M39 (dette #13) — signal PISCINE matérialisée (couche 90,7 %) pour la vigilance informative :
    # surface piscine + surface parcelle (part de parcelle) + contenance (ratio piscine dans parcelle,
    # centroïde dans). N'affecte ni tier ni verdict. SAVEPOINT (idiome fraicheur.py) : une table
    # absente (base de test) n'avorte pas la TX de fiche.
    _pisc = None
    try:
        with db.begin_nested():
            _row = db.execute(text("""
                SELECT d.surface_m2 AS pool_m2, p.surface_m2 AS parc_m2,
                       ST_Area(ST_Intersection(ST_MakeValid(p.geom_2975), ST_MakeValid(d.geom_2975)))
                         / NULLIF(ST_Area(ST_MakeValid(d.geom_2975)), 0) AS ratio_dans,
                       ST_Contains(ST_MakeValid(p.geom_2975), ST_Centroid(d.geom_2975)) AS centro
                FROM parcels p
                JOIN parcel_equipements pe ON pe.idu = p.idu AND pe.piscine
                JOIN LATERAL (SELECT geom_2975, surface_m2 FROM ortho_detections
                              WHERE idu = p.idu AND type = 'piscine'
                              ORDER BY surface_m2 DESC LIMIT 1) d ON true
                WHERE p.idu = :i"""), {"i": idu}).mappings().first()
        if _row:
            _pisc = {"surface_m2": _row["pool_m2"], "parcel_surface_m2": _row["parc_m2"],
                     "ratio_dans": _row["ratio_dans"], "centroide_dans": _row["centro"]}
    except Exception:  # noqa: BLE001 - bloc additif, jamais bloquant pour la fiche
        _pisc = None

    # Résumé « business » (Phase 2) — dérivé des signaux ci-dessus, repris dans les exports.
    from .resume import build_resume
    resume = build_resume(verdict_block, cascade, faisabilite, prosp_block, bati=bati_block,
                          piscine=_pisc)

    # Assemblage foncier (Phase 5) — voisines adjacentes + drapeau prudent (requête indexée).
    from .voisinage import compute_voisinage
    voisinage = compute_voisinage(
        db, p.id, _surface.surface_terrain(p.surface_m2, p.contenance_m2).valeur,
        verdict_block["status"])

    # Autorisations d'urbanisme à proximité (Lot C4) — historique SITADEL < 300 m.
    try:
        from ..ingestion.permits import nearby_permits
        permits = nearby_permits(db, p.id)
    except Exception:  # noqa: BLE001 - n'empêche jamais la fiche
        permits = None

    # M38 — activité de DÉPÔT récente (Sitadel3 date_depot). Informatif seul : redate l'activité
    # sur le dépôt (~9 mois avant l'autorisation), ne touche NI tier NI verdict. None hors couverture.
    try:
        from ..ingestion.permits import depots_recents
        depots = depots_recents(db, p.id)
    except Exception:  # noqa: BLE001 - bloc additif, jamais bloquant pour la fiche
        depots = None

    # Assemblage foncier v1 (Lot C5) — paire contiguë qui débloque le seuil de taille.
    try:
        from .. import assemblage as _asm
        voisinage["assemblage_unlock"] = _asm.parcel_assemblage(db, p.id)
    except Exception:  # noqa: BLE001
        pass

    # LOT 4.1 — Orientations PLH (TCO) pour la commune. LOGEMENTS-SOURCE-UNIQUE : l'« alignement »
    # (qui citait « ~N logements estimés » de l'ancien calcul de capacité) n'est plus produit — le
    # nombre de logements n'a qu'une source (l'Étude de faisabilité) ; les orientations de la
    # commune (cible, besoin, typologies) restent servies telles quelles.
    plh_block = None
    try:
        from .. import plh as plh_mod
        plh_block = plh_mod.orientations(p.commune)
    except Exception:  # noqa: BLE001 - orientation optionnelle, jamais bloquante
        plh_block = None

    # M-U volet B — le signal de marché servi vient désormais des ACTES (DVF liquidité + Sitadel
    # offre), plus AUCUNE lecture Obsimmo. obsimmo.fiche_block/market_signal ne sont plus servis.
    market_signal_block = None
    try:
        from ..faisabilite.marche_commune import market_signal as _mkt_signal
        market_signal_block = _mkt_signal(db, p.commune)
    except Exception:  # noqa: BLE001 - indicateur marché optionnel, jamais bloquant
        market_signal_block = None

    # LOT 4-B — Marché locatif (carte des loyers DHUP) : loyer €/m² appartement & maison, source ouverte.
    loyers_block = None
    try:
        from .. import loyers as loyers_mod
        loyers_block = loyers_mod.fiche_block(insee=(p.idu or "")[:5], commune=p.commune)
    except Exception:  # noqa: BLE001 - indicateur marché optionnel, jamais bloquant
        loyers_block = None

    # LOT 4-B (structure) — Statut d'occupation (INSEE RP 2022) : part propriétaires / locataires.
    occupation_block = None
    try:
        from .. import occupation as occ_mod
        occupation_block = occ_mod.fiche_block(insee=(p.idu or "")[:5], commune=p.commune)
    except Exception:  # noqa: BLE001 - indicateur structure optionnel, jamais bloquant
        occupation_block = None

    # Phase A-1 — badge « fenêtre de sortie de défiscalisation » (signal additif, maisons/monopropriété).
    # Timing par parcelle, JAMAIS une date de vente ni une personne physique. Table dérivée defisc_fenetres.
    # to_regclass : la table peut ne pas encore être construite (CLI defisc-fenetres) — on vérifie son
    # existence AVANT de la référencer, pour ne jamais aborter la transaction de la fiche.
    defisc_block = None
    try:
        if db.execute(text("SELECT to_regclass('defisc_fenetres')")).scalar() is not None:
            _df = db.execute(text(
                "SELECT achat_neuf_annee, fenetre_debut, fenetre_fin, fenetre_active, statut, "
                "source_libelle, libelle_badge, libelle_court, detail, decote_pct, decote_n, decote_libelle "
                "FROM defisc_fenetres WHERE idu = :i"),
                {"i": p.idu}).mappings().first()
            defisc_block = dict(_df) if _df else None
    except Exception:  # noqa: BLE001 - table additive optionnelle, jamais bloquant
        defisc_block = None

    # Phase A cycle 2 — badge « PC caduc » (signal parcellaire, greffé au bloc permis M10). Faits datés
    # uniquement, JAMAIS le demandeur ni un jugement du propriétaire. Table dérivée pc_caducs (to_regclass).
    pc_caduc_block = None
    try:
        if db.execute(text("SELECT to_regclass('pc_caducs')")).scalar() is not None:
            _pc = db.execute(text(
                "SELECT pc_annee, caduc_depuis, n_pc_octroyes, statut_autorisation, statut_caducite, "
                "libelle_court, detail FROM pc_caducs WHERE idu = :i"), {"i": p.idu}).mappings().first()
            pc_caduc_block = dict(_pc) if _pc else None
    except Exception:  # noqa: BLE001 - table additive optionnelle, jamais bloquant
        pc_caduc_block = None

    # Nuit N1 — SCORE É (marge estimée €). Estimé ; jamais un prix ni une promesse. Table dérivée score_e.
    score_e_block = None
    try:
        if db.execute(text("SELECT to_regclass('score_e')")).scalar() is not None:
            _se = db.execute(text(
                "SELECT estimable, marge_estimee, charge_supportable, prix_probable, niveau_prix, "
                "hypotheses_version, libelle_court, detail FROM score_e WHERE idu = :i"), {"i": p.idu}).mappings().first()
            score_e_block = dict(_se) if _se else None
            # CHASSE-INVARIANTS-FIX-1 Lot 7 (E-15) — au-delà de 2 ha, on sert « opération d'aménagement »
            # TOUT DE SUITE (sans attendre le rebuild score_e) : jamais une marge en dizaines de M€.
            from ..amenagement import DETAIL_AMENAGEMENT, LIBELLE_AMENAGEMENT, est_amenagement
            _surf_terrain = db.execute(text(
                "SELECT COALESCE(contenance_m2, surface_m2) FROM parcels WHERE idu = :i"),
                {"i": p.idu}).scalar()
            if est_amenagement(_surf_terrain):
                score_e_block = {"estimable": False, "marge_estimee": None, "charge_supportable": None,
                                 "prix_probable": None, "niveau_prix": None, "hypotheses_version": None,
                                 "libelle_court": LIBELLE_AMENAGEMENT, "detail": DETAIL_AMENAGEMENT,
                                 "amenagement": True}
            elif score_e_block and score_e_block.get("estimable"):
                # Exigence Vic (flag levé) : le niveau du prix DOIT être visible côté client (tooltip/détail).
                from ..ingestion.score_e import niveau_label
                score_e_block["niveau_label"] = niveau_label(score_e_block.get("niveau_prix"))
                # M128-5-§2.2 : RENOMMAGE read-time. Les termes « marge foncière estimée » et « charge
                # foncière supportable » sont RÉSERVÉS à la méthode documents (bilan à rebours). Ce
                # bloc vient de la méthode score_e (barème sectoriel), DISTINCTE — on nomme la méthode,
                # pas un verdict. M128-5-§2.3 : « validée sur cette commune » (verdict live, non fondé)
                # est masqué au rendu SANS attendre le rebuild de score_e (détail figé au build).
                # Filet read-time consigné au registre de dette M128.
                # FIX-PRIX-ET-OPPORTUNITES (lot 1) — les rows score_e FIGÉES au build portent encore
                # l'ancien « ± 12 % » (fausse précision). On le remplace AU RENDU par l'écart médian
                # réellement mesuré (backtest DVF, ~27 %) sans attendre le rebuild de la table.
                _rt = {"Marge estimée": "Repère sectoriel (barème)",
                       "marge foncière": "repère sectoriel",
                       "charge foncière supportable": "charge au barème sectoriel",
                       "± 12 %, validée sur cette commune": "écart médian mesuré ~27 % sur les ventes passées",
                       "± 12 %": "écart médian mesuré ~27 % sur les ventes passées"}
                for _k in ("libelle_court", "detail"):
                    if score_e_block.get(_k):
                        for _a, _b in _rt.items():
                            score_e_block[_k] = score_e_block[_k].replace(_a, _b)
    except Exception:  # noqa: BLE001 - table additive optionnelle, jamais bloquant
        score_e_block = None

    # M71 B1 (audits M66/M66-B) — DPE en INFO FICHE uniquement : le signal scoring
    # dpe_passoire a été retiré (13 DPE utiles pour 431 663 parcelles — l'amont réunionnais
    # authentique ≈ 17, le DPE réglementaire est neuf en DROM). « DPE connu : G, 2023 » si un
    # DPE est rattaché à la parcelle, rien sinon. SAVEPOINT : jamais bloquant pour la fiche.
    dpe_connu_block = None
    try:
        with db.begin_nested():
            _dpe = db.execute(text(
                "SELECT etiquette_dpe, date_etablissement, type_batiment FROM dpe_records "
                "WHERE parcelle_idu = :i AND etiquette_dpe IS NOT NULL "
                "ORDER BY date_etablissement DESC NULLS LAST LIMIT 1"), {"i": idu}).mappings().first()
        if _dpe:
            dpe_connu_block = {
                "etiquette": _dpe["etiquette_dpe"],
                "annee": _dpe["date_etablissement"].year if _dpe["date_etablissement"] else None,
                "type_batiment": _dpe["type_batiment"],
            }
    except Exception:  # noqa: BLE001 - bloc additif, jamais bloquant pour la fiche
        dpe_connu_block = None

    fiche = {
        "parcel": {
            "idu": p.idu, "commune": p.commune, "section": p.section, "numero": p.numero,
            "surface_m2": p.surface_m2, "centroid": {"lon": lon, "lat": lat},
            # CHASSE-DONNEES-FIX-1 (Lot 1) — la surface de terrain servie (contenance|dessin) + son
            # drapeau d'incertitude portés sur le payload legacy : export md/html, Copilote (fiche_ask)
            # et page de partage lisent désormais surface_terrain_m2, plus jamais p.surface_m2 (dessin).
            **_surface.champs_terrain(p.surface_m2, p.contenance_m2),
            "surface_incertaine": _surface.surface_incertaine(p.surface_m2, p.contenance_m2),
            "adresse": _ban_adresse(db, p.idu),   # M6 2a (§1.8) — meilleure adresse BAN
            "origine": p.origine,  # 'audit' → bandeau « audit à la demande » sur la fiche
        },
        "resume": resume,
        "bati": bati_block,
        "voisinage": voisinage,
        "faisabilite": faisabilite,
        # M40 — source qui fait foi (GPU-vs-mairie) : présent aussi sur le payload par défaut et les
        # exports (md/html), pas seulement la fiche premium. Jamais un zonage servi sans mention.
        "plu_fraicheur": _plu_fraicheur(idu, db),
        "plu_modifie": _plu_modifie(db, idu),   # PLU-VEILLE-FIX-1 : bandeau « PLU modifié — règles en cours »
        "radar_procedure": _radar_proc(idu, verdict_block["tier"]),   # M41 — radar procédures PLU
        "historique_site": _historique_site(db, idu),      # M42 — « Sur cette parcelle » (permis + caduc)
        "voisinage_proche": _voisinage_proche(db, idu),    # M42 — « Autour, à moins de 100 m »
        "plh": plh_block,   # LOT 4.1 — orientations habitat (PLH TCO)
        "market_signal": market_signal_block,   # M-U — signal marché DVF (actes) + Sitadel (autorisations)
        "loyers": loyers_block,     # LOT 4-B — marché locatif (carte des loyers DHUP)
        "occupation": occupation_block,   # LOT 4-B — statut d'occupation (INSEE RP 2022)
        "defisc_fenetres": defisc_block,  # Phase A-1 — fenêtre de sortie de défisc (badge, mono, Estimé)
        "pc_caduc": pc_caduc_block,       # Phase A cycle 2 — PC caduc probable (badge, greffé bloc permis)
        "score_e": score_e_block,         # Nuit N1 — marge estimée € (Estimé, jamais un prix)
        "dpe_connu": dpe_connu_block,     # M71 B1 — DPE en info fiche SEULE (plus jamais un signal)
        "permits": permits,
        "depots": depots,   # M38 — activité de dépôt (permis aboutis, datés au dépôt) ; informatif
        "prospection": prosp_block,
        # CHASSE-DONNEES-FIX-1 (C-19) — propriétaire PERSONNE MORALE (DGFiP/SIRENE) sur le payload
        # legacy aussi : l'export md/html disait « Propriétaire inconnu » (CRM) alors que la PM est
        # connue (SCI ALOE…). Point unique _pm_block, comme la fiche premium.
        "proprietaire_moral": _pm_block(db, idu),
        # Le bloc « promoteur » (altimétrie/façade/PLU détaillé/réseaux) est servi À PART, en
        # LAZY-LOAD, par GET /parcels/{idu}/enrichment : il fait des appels externes lents
        # (RGE ALTI, prescriptions GPU) qui ne doivent jamais bloquer l'ouverture de la fiche.
        "verdict": verdict_block,
        # M33 — mode B (réhabilitation) : présent aussi sur le payload legacy (exports
        # md/html) — cohérence P2.3 : avec ses étiquettes ou pas du tout.
        "mode_b": _mode_b_block(db, idu, runs.current()),
        # M73-D — ANC servi (statut_anc, point unique) sur le payload legacy aussi (premium
        # fpdf) : le critère était absent de _build_fiche. Jamais recalculé, jamais lu depuis zone_anc.
        "anc": _anc_block(db, idu),
        "cascade": cascade,
        "sources_responded": sources_responded,
        "sources_silent": sources_silent,
        "source_results": [dict(r) for r in source_results],
        "ai": ev.ai_payload if ev else None,
        "disclaimer": "Pré-analyse. Constructibilité, propriété, rentabilité, faisabilité jamais garanties.",
    }
    # Synthèse assistant DÉTERMINISTE (règles), dérivée des SEULS faits ci-dessus — alimente l'état
    # premium de l'assistant SANS clé API (jamais d'invention), et sert d'aperçu quand la clé est posée.
    # Calculée seulement pour la fiche affichée ; inutile pour les builds internes (shortlist, compare).
    if with_assistant:
        from .assistant import assistant_facts, rules_summary
        fiche["assistant_rules"] = rules_summary(assistant_facts(fiche))
        # Garde-fou FIABILITÉ (LOT 6) : signale si la commune n'est pas encore au standard Saint-Paul.
        # Information seulement — n'altère aucune donnée, aucun verdict, aucune cascade.
        from .. import communes
        fiche["commune_reliability"] = communes.reliability(p.commune)
    return fiche


@app.get("/parcels/{idu}/enrichment")
def parcel_enrichment(idu: str, db: Session = Depends(get_db)) -> dict:
    """Bloc « promoteur » (altimétrie, façade, PLU détaillé, propriété, réseaux) — LAZY-LOAD.

    Sépare les appels externes LENTS (RGE ALTI ~1,5 s, prescriptions GPU ~2-6 s) de
    l'ouverture de la fiche : calculés UNE FOIS puis mis en cache (parcel_enrichment), et
    chargés en arrière-plan par le front → la fiche s'ouvre immédiatement. Jamais de 500
    (chaque section est isolée par `_safe`)."""
    from .enrichment import enrichment_cached, remonter_le_temps

    _check_idu(idu)
    p = db.execute(select(models.Parcel).where(models.Parcel.idu == idu)).scalar_one_or_none()
    if not p:
        raise HTTPException(404, _detail_parcelle_inconnue())
    lon, lat = db.execute(
        select(func.ST_X(p.__class__.centroid), func.ST_Y(p.__class__.centroid)).where(models.Parcel.id == p.id)
    ).one()
    payload = enrichment_cached(db, p, lon, lat)
    ca = db.execute(text("SELECT computed_at FROM parcel_enrichment WHERE parcel_id = :p"), {"p": p.id}).scalar()
    # M-C (F3) : le cache parcel_enrichment n'a PAS de TTL (le recalcul déclenche des appels
    # externes lents RGE ALTI/GPU → péremption automatique trop coûteuse ; le refresh reste
    # explicite, cf. `enrichment_cached(refresh=True)` / CLI enrich). On EXPOSE donc la fraîcheur :
    # `computed_at` (date du calcul) + `cache_age_jours` (âge dérivé) → le client sait de quand
    # date l'enrichissement servi au lieu de le croire « live ».
    age_jours = (datetime.now(timezone.utc) - ca).days if ca else None
    # 3.B — lien « Remonter le temps » calculé HORS cache (déterministe, jamais périmé).
    return {**payload, "remonter_le_temps": remonter_le_temps(lon, lat),
            "computed_at": ca.isoformat() if ca else None, "cache_age_jours": age_jours}


@app.get("/assistant/status")
def assistant_status() -> dict:
    """3.A — l'assistant IA est-il configuré (clé API présente) ? Pilote l'état du bouton côté UI."""
    from .assistant import is_configured
    return {"configured": is_configured()}


@app.get("/communes/status")
def communes_status() -> dict:
    """LOT 6 — état & FIABILITÉ des 24 communes (garde-fou produit). Lecture seule, depuis la config
    `communes_gold_standard.yaml` : seules les communes au standard Saint-Paul sont « fiables »."""
    from .. import communes
    items = communes.status_list()
    return {"gold_reference": communes.meta().get("gold_reference", "Saint-Paul"),
            "fiables": [x["commune"] for x in items if x["reliable"]],
            "communes": items}


@app.get("/parcels/{idu}/explain")
def parcel_explain(idu: str, db: Session = Depends(get_db)) -> dict:
    """3.A — Assistant : explication en langage naturel de la fiche (API Anthropic).

    Le prompt ne contient QUE les faits structurés de la fiche (anti-hallucination). Sans clé
    API (`ANTHROPIC_API_KEY`), renvoie un message clair — jamais d'erreur 500."""
    from .assistant import explain_parcel
    fiche = _build_fiche(db, idu)
    return explain_parcel(fiche)


# CAPACITE-1 (D3) — l'export fiche TEXTE (`GET /parcels/{idu}/export?format=md|html`) a été RETIRÉ :
# l'interface ne le propose nulle part (grep front : 0 appelant) et il faisait doublon avec le Dossier
# PDF. Les fonctions `api/export.fiche_markdown`/`fiche_html` restent (santé démo `_warm_demo_core`,
# demo.py, test_micro_opportunite). Si un besoin d'export texte réapparaît, le recâbler ICI.


@app.get("/parcels/{idu}/spf-letter")
def spf_letter(idu: str, db: Session = Depends(get_db)):
    """Courrier de demande au Service de la Publicité Foncière (Lot C3), pré-rempli avec la
    référence cadastrale publique — voie légale d'identification, aucune donnée nominative."""
    from fastapi.responses import PlainTextResponse

    from ..proprietaire_type import spf_letter as build_letter

    _check_idu(idu)
    p = db.execute(select(models.Parcel).where(models.Parcel.idu == idu)).scalar_one_or_none()
    if not p:
        raise HTTPException(404, _detail_parcelle_inconnue())
    letter = build_letter({"idu": p.idu, "commune": p.commune, "section": p.section,
                           "numero": p.numero, "surface_m2": p.surface_m2})
    return PlainTextResponse(letter, media_type="text/plain; charset=utf-8")


def _hyp_client(h):
    """EXPORTS-FIX-4 (§4) — une hypothèse de bilan telle que le client la lit (texte seulement)."""
    if not isinstance(h, str):
        return h
    import re as _re
    h = _re.sub(r"\s*:\s*majoration VRD paramétrable \(majoration_vrd_pluvial = [^)]*\) → coût inchangé tant\s+que non calibrée\.",
                " : surcoût de VRD non chiffré (aucune majoration appliquée).", h)
    h = h.replace("(backtest DVF)", "sur les ventes passées").replace(", backtest DVF)", " sur les ventes passées)")
    return h


def _compare_row(qv2: dict, faisab: dict | None) -> dict:
    """Résumé COMPARABLE d'une parcelle — SOURCE = la fiche SERVIE `_q_v2_fiche` (verdict, rang,
    fraction, raison M135/M137 — miroir exact de la fiche à l'écran) + la faisabilité du MÊME point
    de calcul (`fiche_payload` : zone/SDP/résiduel/bilan). Avant, le comparateur passait par la
    fiche legacy `_build_fiche` → `tier_v2`/`rang_v2` absents → puce « Classement historique » et
    rang muet ; ni fraction ni raison. Corrigé : on lit la source servie, comme la carte/la liste."""
    from ..exports.robinet_fiche import _famille_zone   # RECETTE-PROD-1 (12) — zone → famille (U/AU/A/N)
    from ..faits_parcelle import etat_bati as _etat_bati_unique, nom_proprietaire_societe as _nom_pm_unique
    from ..faits_parcelle import regle_fiche as _regle_fiche, texte_regle as _texte_regle
    from ..faisabilite.engine import cause_libelle       # RECETTE-PROD-1 (12) — libellé humain de la cause
    s2 = qv2.get("score_v2") or {}
    fa = faisab or {}
    fr = fa.get("fourchette") or {}
    res = fa.get("residuel") or {}
    # SDP-UNIQUE-1 (E-003 / A-001) — la ligne « SDP résiduelle · bâti conservé » de Comparer lit la
    # MÊME valeur que la fiche SERVIE (qv2.potentiel_transformation : run servi + réconciliation de
    # l'écartement hors_classement), jamais un recalcul live divergent. Une seule source par notion.
    _pt_serv = qv2.get("potentiel_transformation") or {}
    # EXPORTS-FIX-3 LOT 2 — le VERDICT de la fiche (point unique `potentiel_batir`), avec le motif
    # dans l'ordre imposé (zone non constructible → zone rouge → reste).
    _pab = qv2.get("potentiel_a_batir") or {}
    _bilan = fa.get("bilan") or {}
    cf = _bilan.get("charge_fonciere") or {}
    lignes = qv2.get("lines") or []
    contraintes = [l for l in lignes if l.get("result") in ("HARD_EXCLUDE", "SOFT_FLAG")]
    # EXPORTS-FIX-3 LOT 2 (#4) — la colonne « Contraintes » du Comparatif doit faire remonter les
    # contraintes MAJEURES (zone rouge du PPR, espace boisé classé) même quand elles ne sont pas dans
    # les 4 premières lignes de la cascade (c'était la faute b/d : BI0351 listait bassin versant/bruit/
    # propriété publique/sol naturel, sans la zone rouge ni l'EBC). On les met en tête, cap porté à 5.
    def _major_contrainte(detail: str) -> bool:
        d = (detail or "").lower()
        return (("ppr" in d and "rouge" in d) or "espace boisé classé" in d
                or "boisé classé" in d or "ebc" in d)
    _maj = [c for c in contraintes if _major_contrainte(c.get("detail"))]
    _aut = [c for c in contraintes if not _major_contrainte(c.get("detail"))]
    contraintes_ordonnees = _maj + _aut
    # contrainte MAJEURE explicite : HARD_EXCLUDE d'abord, sinon le 1er SOFT_FLAG, sinon rien.
    from ..faits_parcelle import texte_ligne_cascade
    majeure = next((texte_ligne_cascade(c, qv2) for c in contraintes if c["result"] == "HARD_EXCLUDE"),
                   next((texte_ligne_cascade(c, qv2) for c in contraintes if c["result"] == "SOFT_FLAG"), None))
    # M135 — la RAISON dominante = même point de calcul que la carte/la liste (raison_dominante,
    # chip court de la 1re contribution positive). `pourquoi` porte signe/feature/bin requis.
    raison = _raison_dom(s2.get("pourquoi"))
    # RETOURS-11F M13 (O9) — colonnes manquantes de « Comparer », toutes lues de la fiche SERVIE
    # (qv2) ou de la faisabilité du MÊME point de calcul (faisab) — jamais un second moteur.
    # propriétaire : moral (PM connue) sinon particulier (doctrine fiche F11).
    pm = qv2.get("proprietaire_moral") or {}
    # DOCS-COHERENCE-1 (A1) — type lu par le classifieur UNIQUE du registre (succession/indivision ne
    # sont PAS « morale ») ; sinon particulier (doctrine fiche F11).
    if pm.get("denomination") or pm.get("siren"):
        from ..proprietaire_type import PUBLIC_DGFIP_GROUPES, tete_denomination
        # NU-3-J#7 — le caractère PUBLIC (État/collectivité/commune/EPF/ét. public) ne disparaît plus
        # sur le comparateur : MÊME règle unique que le badge « Propriétaire public » de la liste/carte
        # et du filtre (PUBLIC_DGFIP_GROUPES). Il prime sur « morale ».
        if pm.get("groupe") in PUBLIC_DGFIP_GROUPES:
            proprietaire = "public"
        else:
            proprietaire = {"Succession": "succession", "Indivision": "indivision"}.get(
                tete_denomination(pm.get("denomination")), "morale")
    else:
        # CHIRURGICAL-FIX-1 (LOT H pt4) — sans personne morale, le propriétaire est « non déterminé »
        # (comme le Dossier et la fiche « Propriétaire non identifié »), PAS « particulier » : LABUSE
        # n'a pas le nom, on n'affirme pas qu'il s'agit d'un particulier. Même valeur partout.
        proprietaire = "non_determine"
    # bâti existant % = emprise bâtie (BD TOPO/CoSIA) ÷ surface terrain — jamais un « 0 » inventé.
    # NU-3-J#8 — MÊME dénominateur que la fiche : la surface de TERRAIN servie (contenance|dessin).
    # CHIRURGICAL-FIX-1 (LOT H pt4) — et MÊME NUMÉRATEUR que la fiche : l'emprise bâtie SERVIE
    # (le_bien.emprise_batie_m2, BD TOPO), PAS res["emprise_batie_m2"] (résiduel) qui divergeait
    # (IS0448 : résiduel 259 → 27 % alors que la fiche sert 128 → 13 %). Repli résiduel si le_bien absent.
    surf = qv2.get("surface_terrain_m2") or qv2.get("surface_m2") or 0
    _emprise = (qv2.get("le_bien") or {}).get("emprise_batie_m2")   # emprise SERVIE par la fiche (= 128 pour IS0448)
    if _emprise is None and res.get("disponible"):
        _emprise = res.get("emprise_batie_m2")
    bati_pct = (round(100 * _emprise / surf) if _emprise is not None and surf else None)
    # FIX-ORFEVRE-1 (décision Vic 18/10/2026) — logements_min/logements_possibles NE SONT PLUS SERVIS :
    # aucun nombre de logements de l'ancien calcul de capacité (fourchette estimate_capacity,
    # SDP ÷ logement moyen) dans Comparer — la ligne (écran ET PDF) renvoie à l'Étude de faisabilité
    # (moteur d'implantation), seul à compter des logements. Les deux champs n'avaient aucun autre
    # lecteur (doctrine : rien de servi sans lecteur).
    # accès & réseaux : UN verdict (le faisceau de viabilisation servi, F0/F8) ; assainissement à part.
    via = qv2.get("viabilisation") or {}
    anc = qv2.get("anc") or {}
    # DOCS-COHERENCE-1 (A8, arbitrage Vic) — prix bâti = l'ID DE LA FICHE (prix_ancien.median =
    # prix_sortie_bati_eur_m2, médiane du secteur autour de la parcelle, n + rayon effectif), LU tel
    # quel. Plus aucun recalcul propre au Comparatif (l'ancien « max par n_ventes » du secteur cadastral
    # divergeait du Dossier §8). Une seule source de prix dans tous les documents.
    # DOCS-COHERENCE-1 (A8) — chaque prix porte le NOMBRE de ventes qui le fonde (n + rayon), comme le
    # Dossier § Marché ; le Comparatif les affiche avec le prix (jamais un prix nu).
    _pa = qv2.get("prix_ancien") or {}
    prix_bati = _pa.get("median")
    prix_bati_n, prix_bati_rayon_m = _pa.get("n"), _pa.get("radius_m")
    # A8 — prix du terrain = médiane DVF du terrain nu du secteur cadastral, MÊME source que le
    # Dossier §8 (dvf_parcelle.secteur) ; jamais un prix « par zone » propre au Comparatif.
    _secteur = ((qv2.get("dvf_parcelle") or {}).get("secteur")) or []
    # OUTIL-COMMUNES-FIX-10 LOT 4 — on sélectionne le terrain par TYPE + nombre de ventes, JAMAIS en
    # exigeant `mediane_prix_m2` : sous le seuil ce prix est déjà None (gaté par prix_sections), et le
    # filtrer EXCLUAIT la section → effectif vide dans Comparer alors que la fiche/le Carnet disent
    # « 1 vente » (ASTRA-7). Le prix reste masqué (seuil ci-dessous) mais l'EFFECTIF est servi.
    _terr = [s for s in _secteur if (s.get("type_bien") or "").lower() in ("terrain", "terrain à bâtir")
             and (s.get("n_ventes") or 0) > 0]
    _terr_sel = max(_terr, key=lambda s: s.get("n_ventes") or 0) if _terr else None
    prix_terrain = (_terr_sel or {}).get("mediane_prix_m2")
    prix_terrain_n = (_terr_sel or {}).get("n_ventes")
    # OUTILS-P1-1 (pt 3) — prix du terrain FILTRÉ AU CALCUL sous le seuil d'échantillon (SEUIL_N = 8
    # ventes, même règle que le Dossier §8) : une médiane fondée sur moins de 8 ventes n'est pas assez
    # fiable → on ne la SERT PAS (None). Le NOMBRE de ventes reste servi (l'écran/PDF dit « échantillon
    # insuffisant » au lieu d'un prix trompeur).
    # FIX-6 LOT 1 — `prix_terrain_n` (= `n_ventes` du cache de section) compte désormais les ventes DANS
    # les bornes de prix (celles qui fondent la médiane), plus le total des actes : le seuil ci-dessous
    # est donc franchi par les vraies ventes utilisées (97415000CD : 1 vente dans les bornes → None).
    from ..dvf_mediane import SEUIL_N as _SEUIL_N
    if prix_terrain is not None and prix_terrain_n is not None and int(prix_terrain_n) < _SEUIL_N:
        prix_terrain = None
    return {
        "idu": qv2["idu"], "commune": qv2.get("commune"),
        # CHASSE-DONNEES-FIX-1 (Lot 1) — le Comparatif sert la surface de TERRAIN (contenance|dessin)
        # + le drapeau d'incertitude, comme la fiche/le Dossier (était le dessin brut : +5,9 % CW0658).
        "surface_m2": qv2.get("surface_terrain_m2") if qv2.get("surface_terrain_m2") is not None
        else qv2.get("surface_m2"),
        "surface_incertaine": bool(qv2.get("surface_incertaine")),
        # verdict SERVI (M135/M137) : la puce d'action dérive de tier_v2 + étage 0 (verdictMeta) ;
        # rang + fraction (« 1/5 sous 1 an ») + raison dominante, comme partout ailleurs.
        "tier_v2": s2.get("tier"), "rang_v2": s2.get("rang"), "etage0": bool(qv2.get("etage0")),
        "status": s2.get("tier"),          # miroir (front dérive la puce du tier v2)
        "label": s2.get("label"),
        "fraction": s2.get("fraction"),    # M135 P2 — « 1/5 » ou None
        "raison": raison,                  # M135 P3 — chip court, ou None
        # faisabilité (fiche_payload — même bilan que la fiche)
        # EXPORTS-FIX-3 LOT 2 — VERDICT UNIQUE : la constructibilité ET le motif servis au Comparatif
        # sont CEUX DE LA FICHE (`potentiel_a_batir`, règle unique `potentiel_batir`), jamais un
        # recalcul divergent. Quand la fiche dit « non constructible », le Comparatif le dit aussi et
        # n'affiche ni plancher, ni hauteur, ni bilan, ni charge foncière (rendu `comparatif.py`).
        "zone": fa.get("zone"),
        "constructible": (_pab.get("constructible") if _pab.get("constructible") is not None
                          else fa.get("constructible")),
        "verdict_motif": _pab.get("motif"),
        "mention_portion": (_pab.get("portion_ouverte") or {}).get("mention"),
        # RECETTE-PROD-1 (12) — « Constructible : oui/non » (verdict faisabilité) MENTAIT : une Um
        # bâtie sur-occupée est « oui » (zone constructible, emprise ≥ seuil) mais a 0 potentiel
        # résiduel ; une voisine trop étroite est « non » (terrain_exigu). On sert donc SÉPARÉMENT
        # la constructibilité de ZONE (famille ∉ {A, N}) et la CAUSE du résiduel — le potentiel
        # résiduel, lui, a déjà sa propre ligne (`sdp_residuelle_m2`). Front : « Zone constructible »
        # + « SDP résiduelle — <cause> ». Même logique que la tuile SDP de la fiche.
        "zone_constructible": (lambda _zf: None if _zf is None else _zf not in ("A", "N"))(_famille_zone(fa.get("zone"))),
        "cause": _pt_serv.get("cause") if _pt_serv else res.get("cause"),
        "cause_libelle": (_pt_serv.get("libelle") if _pt_serv.get("cause")
                          else (cause_libelle(res.get("cause")) if res.get("cause") else None)),
        "sdp_max_m2": fr.get("surface_plancher_m2"),
        "taux_emprise_pct": res.get("taux_emprise_pct") if res.get("disponible") else None,
        # SDP-UNIQUE-1 — valeur SERVIE par la fiche (réconciliée), pas le résiduel live brut.
        "sdp_residuelle_m2": (_pab.get("sdp_restante_m2") if _pab.get("portion_ouverte")
                              else _pt_serv.get("sdp_residuelle_m2") if _pt_serv
                              else (res.get("sdp_residuelle_m2") if res.get("disponible") else None)),
        "sous_densite": res.get("sous_densite") if res.get("disponible") else None,
        "charge_fonciere_m2": cf.get("par_m2_terrain"),
        # OUTIL-ASSEMBLAGE-FIX-3 (LOT 1) — l'obligation de mixité (règle/article/page/régime/borne haute),
        # LUE À LA MÊME SOURCE que l'écran (`fa["bilan"]["mixite"]`, issu de `compute_bilan_servi`), pour
        # que le Comparatif/PDF/Excel portent la mention — plus un chiffre de charge sans sa réserve.
        "mixite": _bilan.get("mixite"),
        # PLU-FIX-1 — capacité non calculée (hauteur à vérifier) : l'obligation de ZONE seule, citée telle.
        "mixite_regle": fa.get("mixite_regle"),
        # EXPORTS-FIX-3 LOT 2 (#7) — un bilan n'est affiché QUE s'il peut dire ses hypothèses et la
        # surface à laquelle il se rapporte : on sert les hypothèses du bilan (fa.bilan.hypotheses) +
        # la base (par m² de terrain). Sans elles, le rendu n'affiche pas la charge foncière.
        # EXPORTS-FIX-4 (§4) — hypothèses nettoyées À L'AFFICHAGE (le bilan servi reste inchangé, garde-fou
        # des bilans) : plus de nom de paramètre interne ni de « PLACEHOLDER », plus de « backtest ».
        "bilan_hypotheses": [_hyp_client(h) for h in (_bilan.get("hypotheses") or [])],
        "charge_fonciere_base": "par m² de terrain",
        "n_contraintes": len(contraintes),
        # CAPACITE-1 (D2) — plus de cap à 5 : toute alerte de la fiche doit pouvoir figurer (le cap
        # masquait des contraintes réelles). La complétude vs `alertes_fiche` est posée dans compare().
        # EXPORTS-FIX-5 LOT 3 — la ligne pente dit LA pente de la fiche (moyenne + maximum nommé).
        "contraintes": [texte_ligne_cascade(c, qv2) for c in contraintes_ordonnees],
        # EXPORTS-FIX-3 LOT 3 (#5) — l'état du bâti EXACTEMENT comme la fiche (etat_bien servi) : une
        # seule valeur partout ; non mesuré (trace aérienne seule) → « bâti détecté, à vérifier ».
        # EXPORTS-FIX-4 (F1) — l'état du bâti vient de la lecture UNIQUE `faits_parcelle.etat_bati`
        # (le_bien BD TOPO + CoSIA) : « non_mesure » ne veut dire « bâti détecté » QUE si CoSIA a vu
        # quelque chose. Valeurs gardées compatibles avec l'écran Comparer (nu / non_mesure / bati).
        # EXPORTS-FIX-4 (F11/F12) — hauteur et emprise : la RÈGLE servie par la fiche (même lecture que
        # le Dossier « Ce que le règlement fixe ici »), plus une relecture séparée du PLU.
        "regle_hauteur": _texte_regle(_regle_fiche(qv2, "hauteur")),
        "regle_emprise": _texte_regle(_regle_fiche(qv2, "emprise")),
        "bati_etat": {"nu": "nu", "a_verifier": "non_mesure", "bati": "bati"}.get(
            _etat_bati_unique(qv2), qv2.get("etat_bien")),
        # OUTILS-FIX-5 L4 — `contrainte_majeure` REBRANCHÉE : elle était calculée (HARD_EXCLUDE
        # d'abord, sinon 1er SOFT_FLAG) mais absente du payload depuis e6b7b5bb → le front retombait
        # en permanence sur « N signalée(s) ». On sert la valeur, tirée des MÊMES lignes de cascade
        # servie (`qv2.lines`) que la fiche — même id, même détail que la contrainte dominante à l'écran.
        "contrainte_majeure": majeure,
        # RETOURS-11F M13 (O9) — colonnes ajoutées :
        "proprietaire": proprietaire,                                   # moral / particulier
        # EXPORTS-FIX-4 (F10) — le NOM de la société, même lecture que le Dossier et l'Assemblage.
        "proprietaire_nom": _nom_pm_unique(qv2) if proprietaire in ("morale", "public") else None,
        "bati_existant_pct": bati_pct,                                  # emprise bâtie ÷ terrain
        "gabarit_niveaux_max": res.get("niveaux_max") if res.get("disponible") else None,  # hauteur max (R+N)
        # RETOURS-28 (pt 11) — combles aménageables (faîtage ≫ égout) → affichage « R+N + combles ».
        "gabarit_combles": bool(res.get("combles")) if res.get("disponible") else None,
        "acces_reseaux": via.get("libelle"),                            # UN verdict viabilisation
        "assainissement": anc.get("libelle") or anc.get("statut_court") or anc.get("statut"),
        "prix_secteur_bati_m2": prix_bati,                              # médiane DVF bâti secteur
        "prix_bati_n": prix_bati_n, "prix_bati_rayon_m": prix_bati_rayon_m,  # A8 — ventes qui fondent le prix
        "prix_terrain_n": prix_terrain_n,                               # A8 — ventes du terrain nu
        # DOCS-COHERENCE-1 (A8) — prix du terrain = l'ID DE LA FICHE (mode_b.terrain_nu.prix_m2,
        # secteur cadastral), lu tel quel (était un prix « par zone » divergent du Dossier §8). Même
        # valeur à l'écran et au PDF (un seul calcul de prix dans les documents).
        "terrain_zone_eur_m2": prix_terrain,
    }


class SavedFilterIn(BaseModel):
    name: str
    params: dict


@app.get("/filters")
def list_filters(request: Request, db: Session = Depends(get_db)) -> list[dict]:
    """Filtres de recherche sauvegardés (Lot D3). CLOISON : chaque compte ne voit que les siens."""
    from .tenant import current_compte
    rows = db.execute(text("SELECT id, name, params, created_at FROM saved_filters"
                           " WHERE compte_id IS NOT DISTINCT FROM :cid ORDER BY created_at DESC"),
                      {"cid": current_compte(request)}).mappings().all()
    return [{"id": r["id"], "name": r["name"], "params": r["params"],
             "created_at": r["created_at"].isoformat() if r["created_at"] else None} for r in rows]


@app.post("/filters")
def save_filter(body: SavedFilterIn, request: Request, db: Session = Depends(get_db)) -> dict:
    from .tenant import current_compte
    name = (body.name or "").strip()[:80]
    if not name:
        raise HTTPException(422, "Nom de filtre requis.")
    fid = db.execute(text("INSERT INTO saved_filters (name, params, compte_id) VALUES (:n, CAST(:p AS jsonb), :cid) RETURNING id"),
                     {"n": name, "p": json.dumps(body.params or {}), "cid": current_compte(request)}).scalar()
    return {"id": fid, "name": name, "params": body.params}


@app.delete("/filters/{filter_id}")
def delete_filter(filter_id: int, request: Request, db: Session = Depends(get_db)) -> dict:
    # SEC-IDOR : on ne supprime QUE ses propres filtres → 404 sinon
    from .tenant import current_compte
    n = db.execute(text("DELETE FROM saved_filters WHERE id = :i AND compte_id IS NOT DISTINCT FROM :cid"),
                   {"i": filter_id, "cid": current_compte(request)}).rowcount
    if not n:
        raise HTTPException(404, "Filtre inconnu")
    return {"ok": True}


# ── M9 lot 3 — Signalement d'erreur (file de QA HUMAINE, aucune action automatique) ──
# Types d'erreur proposés au formulaire (le back accepte aussi « autre »).
SIGNALEMENT_TYPES = {"zonage", "bati", "adresse", "proprietaire", "risque",
                     "faux_positif", "score", "viabilisation", "autre"}


class SignalementIn(BaseModel):
    idu: str
    type_erreur: str
    champ: str | None = None
    commentaire: str | None = None
    utilisateur: str | None = None


@app.post("/signalements")
def creer_signalement(body: SignalementIn, request: Request, db: Session = Depends(get_db)) -> dict:
    """Enregistre un signalement d'erreur horodaté. AUCUNE modification des données :
    c'est un ticket dans une file de QA humaine (utile notamment aux faux positifs —
    piscines 90,7 %, futurs verrous). Le champ `statut` démarre à « nouveau ».
    CLOISON : le signalement appartient au compte qui l'a émis (revue QA transverse = CLI)."""
    from .tenant import current_compte
    idu = (body.idu or "").strip()
    if not idu:
        raise HTTPException(422, "IDU de la parcelle requis.")
    type_err = (body.type_erreur or "").strip().lower()
    if type_err not in SIGNALEMENT_TYPES:
        type_err = "autre"
    sid = db.execute(text(
        """INSERT INTO signalements (type, parcelle_id, type_erreur, champ, commentaire, utilisateur, compte_id)
           VALUES ('fiche', :idu, :t, :c, :com, :u, :cid) RETURNING id"""),
        {"idu": idu[:14], "t": type_err,
         "c": (body.champ or None), "com": (body.commentaire or None),
         "u": (body.utilisateur or None), "cid": current_compte(request)}).scalar()
    return {"ok": True, "id": sid, "statut": "nouveau"}


@app.get("/signalements")
def liste_signalements(request: Request, statut: str | None = None,
                       limit: int = Query(500, ge=1, le=5000),
                       db: Session = Depends(get_db)) -> list[dict]:
    """File des signalements (revue QA). Filtrable par statut. CLOISON : ses propres signalements."""
    from .tenant import current_compte
    where = " AND statut = :s" if statut else ""
    rows = db.execute(text(
        f"""SELECT id, parcelle_id, type_erreur, champ, commentaire, utilisateur,
                   statut, created_at
              FROM signalements WHERE compte_id IS NOT DISTINCT FROM :cid{where}
              ORDER BY created_at DESC LIMIT :lim"""),
        {"s": statut, "lim": limit, "cid": current_compte(request)}).mappings().all()
    return [{**dict(r), "created_at": r["created_at"].isoformat() if r["created_at"] else None}
            for r in rows]


@app.get("/signalements/export.csv")
def export_signalements_csv(request: Request, statut: str | None = None,
                            db: Session = Depends(get_db)) -> Response:
    """Export CSV des signalements pour revue (utf-8-sig BOM + séparateur « ; »). CLOISON par compte."""
    import csv as _csv
    import io as _io

    from .tenant import current_compte
    where = " AND statut = :s" if statut else ""
    rows = db.execute(text(
        f"""SELECT id, parcelle_id, type_erreur, champ, commentaire, utilisateur,
                   statut, created_at
              FROM signalements WHERE compte_id IS NOT DISTINCT FROM :cid{where}
              ORDER BY created_at DESC"""),
        {"s": statut, "cid": current_compte(request)}).mappings().all()
    buf = _io.StringIO()
    w = _csv.writer(buf, delimiter=";")
    w.writerow(["id", "idu", "type_erreur", "champ", "commentaire",
                "utilisateur", "statut", "date"])
    for r in rows:
        w.writerow([r["id"], r["parcelle_id"], r["type_erreur"], r["champ"] or "",
                    (r["commentaire"] or "").replace("\n", " "), r["utilisateur"] or "",
                    r["statut"], r["created_at"].isoformat() if r["created_at"] else ""])
    return Response(buf.getvalue().encode("utf-8-sig"),
                    media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="labuse_signalements.csv"',
                             "X-Rows": str(len(rows))})


class BilanParamIn(BaseModel):
    secteur: str
    param: str
    value: float | None = None   # None → réinitialise au défaut


@app.get("/bilan/calculette-defaults")
def get_calculette_defaults() -> dict:
    """M-Q P1-16 — défauts d'hypothèses de la calculette (coût de construction, marge & frais),
    DÉRIVÉS de la source unique (`hypotheses_faisabilite` du YAML → CALCULETTE_COUT_DEFAUT_M2 /
    CALCULETTE_MARGE_FRAIS_DEFAUT_PCT). Point unique servi au front : la calculette n'embarque plus
    sa propre constante (2500 gravé en React) qui divergeait du serveur (2550). Ainsi calculette,
    Dossier banquier et Note de financement portent le MÊME coût par défaut sur la même parcelle."""
    from ..faisabilite.bilan import (
        CALCULETTE_COUT_DEFAUT_M2,
        CALCULETTE_MARGE_FRAIS_DEFAUT_PCT,
        CALCULETTE_VRD_DEFAUT_M2,
    )
    return {"cout_construction_m2": CALCULETTE_COUT_DEFAUT_M2,
            "marge_frais_pct": CALCULETTE_MARGE_FRAIS_DEFAUT_PCT,
            "vrd_m2": CALCULETTE_VRD_DEFAUT_M2}


@app.get("/bilan/params")
def get_bilan_params(secteur: str = Query("*"), db: Session = Depends(get_db)) -> dict:
    """Paramètres du bilan (1.C) résolus pour un secteur (registre + overrides + non calibrés)."""
    from ..faisabilite import bilan_params as bp
    resolved = bp.resolve(db, secteur)
    return {"secteur": secteur,
            "params": [{**p, **resolved.get(p["key"], {})} for p in bp.registry()],
            "non_calibres_critiques": bp.uncalibrated_critical(resolved)}


@app.post("/bilan/params")
def set_bilan_param(body: BilanParamIn, request: Request, db: Session = Depends(get_db)) -> dict:
    """Calibre (ou réinitialise) un paramètre du bilan pour un secteur (1.C — Vic calibre).
    GATE ADMIN (M-K P1-10) : ces paramètres sont SERVIS À TOUS ; seul un admin les réécrit
    (sans le gate, n'importe quel client payant réécrivait le bilan de tout le monde)."""
    from . import auth
    auth.exiger_admin(request)
    from ..faisabilite import bilan_params as bp
    try:
        bp.save(db, body.secteur.strip() or "*", body.param, body.value)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    return {"ok": True, "secteur": body.secteur, "param": body.param, "value": body.value}


@app.get("/compare")
def compare(idus: str = Query(..., description="2 à 3 IDU séparés par des virgules"),
            db: Session = Depends(get_db)) -> dict:
    """Comparateur de parcelles (Lot D2) : 2-3 parcelles côte à côte (verdict, capacité,
    résiduel, bilan, contraintes). NU5-FIX-1 (A-O5) : les IDU ignorés (introuvables), en trop
    (au-delà de 3) et les doublons sont RENVOYÉS explicitement (`ignores`/`tronques`/`doublons`)
    pour que l'écran dise pourquoi la table est plus courte, au lieu de les perdre en silence."""
    # NU5-FIX-1 (A-O5) — on garde la trace de la demande brute pour la restituer : doublons retirés,
    # surnuméraires au-delà de 3, puis introuvables (après résolution PK ci-dessous).
    _bruts = [x.strip() for x in idus.split(",") if x.strip()]
    _vus: set[str] = set()
    _dedup: list[str] = []
    _doublons: list[str] = []
    for _i in _bruts:
        if _i in _vus:
            _doublons.append(_i)
        else:
            _vus.add(_i); _dedup.append(_i)
    tronques = _dedup[3:]          # au-delà de la limite de 3 colonnes (annoncés, pas perdus)
    ids = _dedup[:3]
    from ..faisabilite.db import fiche_payload
    from ..faisabilite.marche_commune import build_marche_commune
    from ..faisabilite.zonage import resolve_zone
    from ..bilan.reperes import garde_fou_bilan
    out: list[dict] = []
    capacites_sans_fiche: dict[str, str] = {}
    marche_cache: dict[str, dict] = {}
    sl_ready = _score_labuse_ready(db)   # COMPARER-2 §4 — table candidate q_v15 présente ?
    _run = runs.current()
    # pid par idu (une requête légère par parcelle, sur la session de l'appelant)
    pid_of: dict[str, int] = {}
    for idu in ids:
        pid = db.execute(text("SELECT id FROM parcels WHERE idu = :i"), {"i": idu}).scalar()
        if pid is not None:                   # IDU introuvable → ignoré silencieusement (contrat D2)
            pid_of[idu] = pid
    # VITESSE-3 (REMISE-1 · Lot C) — les 2-3 fiches du comparatif sont construites EN PARALLÈLE, chacune
    # dans sa PROPRE session. Avant, le comparatif de parcelles JAMAIS ouvertes payait 3× le calcul EN
    # SÉRIE (prod ~6,6 s à froid, DEPLOY-1028b) ; désormais ~1× le plus lent. AUCUNE valeur changée : les
    # payloads `_fiche_servie`/`fiche_payload` ne dépendent que de (idu, run), le tri final suit l'ordre
    # des `ids`, `_compare_row` est pur → JSON STRICTEMENT identique au calcul série (parité vérifiée).
    # `_fiche_servie` est déjà protégé (`_FICHE_LOCK`) et conçu pour la concurrence multi-worker.
    def _bati(idu: str):
        with session_scope() as _s2:
            return _fiche_servie(_s2, idu, _run), fiche_payload(_s2, pid_of[idu])
    prefetch: dict[str, tuple] = {}
    if len(pid_of) > 1:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=len(pid_of)) as _ex:
            _futs = {idu: _ex.submit(_bati, idu) for idu in pid_of}
            for idu, _f in _futs.items():
                try:
                    prefetch[idu] = _f.result()
                except Exception:  # noqa: BLE001 — une fiche en échec est traitée comme en série ci-dessous
                    prefetch[idu] = None
    for idu in ids:
        pid = pid_of.get(idu)
        if pid is None:                       # IDU introuvable → ignoré silencieusement (contrat D2)
            continue
        try:
            # SOURCE SERVIE : la fiche premium (verdict/rang/fraction/raison M135/M137) + la
            # faisabilité du même point de calcul — plus la fiche legacy `_build_fiche`.
            # VITESSE-2 (Lot 3) — via `_fiche_servie` (cache _FICHE_CACHE partagé avec /parcels) :
            # le comparatif ne recalcule plus la fiche à chaque appel (identique à `_q_v2_fiche(db, idu)`,
            # vérifié). VITESSE-3 : on réutilise le résultat PRÉ-CALCULÉ en parallèle si présent (valeurs
            # identiques), sinon on retombe sur le calcul en série. `_compare_row` ignore les clés en plus.
            _pre = prefetch.get(idu)
            if _pre is not None:
                row = _compare_row(_pre[0], _pre[1])
            else:
                row = _compare_row(_fiche_servie(db, idu, _run), fiche_payload(db, pid))
        except HTTPException as exc:
            if exc.status_code in (404, 503):
                # Le cadastre a retrouvé la parcelle. Le Bilan peut rester lisible
                # même quand la fiche du classement servi est indisponible.
                try:
                    with db.begin_nested():
                        lecture = garde_fou_bilan(db, idu)["lecture_capacite"]
                except Exception:
                    lecture = "Capacité non calculée. Vérifier les données de zonage et de faisabilité."
                capacites_sans_fiche[idu] = lecture
            continue
        # DOCS-FIX-1 (P5) + CHASSE-DONNEES-FIX-1 (Lot 3, C-06) — la « Zone PLU » du Comparatif =
        # TOUJOURS celle de la fiche (zone DOMINANTE par surface + parts sur bizone), JAMAIS la
        # sous-zone de CALCUL de la faisabilité (fiche_payload.zone). Sur BZ0005 (bizone A 70 % /
        # N 28 %), fa.zone bascule sur le liseré « Usdu » (2,4 %) → le PDF affichait « Zone Usdu,
        # constructible : oui » À CÔTÉ de la contrainte « Zone A inconstructible ». On sert la
        # dominante et on en dérive la constructibilité, comme l'écran.
        from ..faisabilite.zone_servie import zone_dominante as _zone_dom
        _zs = _zone_dom(db, pid)
        if _zs.zone:
            row["zone"] = _zs.zone
            row["zone_constructible"] = (None if _zs.zone_fam is None else _zs.zone_fam not in ("A", "N"))
            # parts sur une bizone (« A 70 % · N 28 % »), comme la fiche ; None hors bizone.
            row["zone_parts"] = (_zs.parts if _zs.a_cheval and _zs.parts else None)
        # CHASSE-DOCS-FIX-1 (E-08) — propage le caveat d'ouverture AU (« ouverture sous conditions »),
        # comme le Dossier §4 : une AU conditionnée ne doit pas être servie « constructible » nue, sans
        # sa réserve. Le front l'affiche en note sous la ligne de constructibilité.
        row["au_ouverture"] = _au_ouverture_block(db, idu)
        # M82 — prix terrain nu PAR ZONE (point de calcul M79 unique, comme la fiche et l'outil Marché).
        commune, zone = row.get("commune"), (row.get("zone") or "")
        fam = "AU" if zone.upper().startswith("AU") else (zone[:1].upper() if zone else "")
        # DOCS-COHERENCE-1 (A8) — le prix du terrain du Comparatif N'EST PLUS recalculé « par zone »
        # ici : il vient de l'id de la fiche (terrain_zone_eur_m2 = mode_b.terrain_nu.prix_m2), posé
        # dans la ligne. Un seul calcul de prix, trois lecteurs (Dossier §8, Comparatif, Étude de zone).
        # COMPARER-2 §1 — CES (emprise au sol MAX) : la VRAIE règle PLU, seulement si une valeur
        # numérique est VALIDÉE dans plu_destinations (resolve_zone la superpose). Sinon None → le
        # front affiche « non réglementée ». Le taux d'occupation du gabarit (residuel.taux_emprise_pct)
        # reste servi à part, badge Estimé — plus jamais un dérivé sous le titre « max PLU ».
        try:
            zr = resolve_zone(zone, commune) if (zone and commune) else None
        except Exception:  # noqa: BLE001
            zr = None
        ces = getattr(zr, "emprise_sol_pct", None) if zr else None
        row["emprise_ces_pct"] = float(ces) if isinstance(ces, (int, float)) else None
        # OUTILS-P1-1 (pt 3) — « PLU sans plafond d'emprise » (règle d'emprise IDENTIFIÉE mais sans
        # valeur : plu_destinations PROUVE le silence du règlement, sentinelle « pas de règle dans le
        # PLU ») vs « Règle non renseignée » (aucune règle d'emprise identifiée pour la zone). Le signal
        # vient de la source d'emprise posée par resolve_zone (plafond chiffré / absence prouvée / rien).
        _emprise_src = (zr.sources or {}).get("emprise") if zr else None
        from ..plu.destinations import regles_zone
        regles = regles_zone(commune, zone) if commune and zone else {}
        hauteurs = []
        for cle in ("faitage", "egout"):
            feuille = (regles.get("hauteur") or {}).get(cle) or {}
            if feuille.get("statut") == "valide" and feuille.get("citation") and not feuille.get("absent"):
                texte = f"{feuille['citation']} ({feuille.get('article')}, p. {feuille.get('page_pdf')})"
                if texte not in hauteurs:
                    hauteurs.append(texte)
        row["hauteur_reglement"] = " · ".join(hauteurs) or None
        feuille_ces = (regles.get("emprise_sol") or {}).get("ces") or {}
        condition = feuille_ces.get("condition_unite_fonciere") if feuille_ces.get("statut") == "valide" else None
        if condition:
            row["emprise_ces_pct"] = None
            row["emprise_ces_detail"] = f"{condition} Art. {feuille_ces['article']}, p. {feuille_ces['page_pdf']}."
            row["emprise_ces_etat"] = "conditionnel"
            row["emprise_ces_source"] = _emprise_src
        elif row["emprise_ces_pct"] is not None:
            row["emprise_ces_etat"] = "plafond"
            row["emprise_ces_source"] = _emprise_src
        elif _emprise_src and "pas de règle dans le PLU" in _emprise_src:
            row["emprise_ces_etat"] = "sans_plafond"
            row["emprise_ces_source"] = _emprise_src
        else:
            row["emprise_ces_etat"] = "non_renseigne"
            row["emprise_ces_source"] = None
        # EXPORTS-FIX-4 (F11/F12) — la valeur IMPRIMÉE (écran + PDF) est celle de la fiche/Dossier.
        if row.get("regle_hauteur"):
            row["hauteur_reglement"] = row["regle_hauteur"]
        if row.get("regle_emprise"):
            row["emprise_ces_detail"] = row["regle_emprise"]
        # COMPARER-2 §4 / SOURCES-FIX-2 lot B — Classement LABUSE (bande + Signal de mutation) du RUN
        # SERVI (SCORE_LABUSE_RUN = runs.current()), la MÊME source que l'écran Analyse et la fiche
        # (score_labuse). NULL tant que le run servi n'est pas peuplé dans score_labuse — la bascule
        # (page Données) rend tout cohérent d'un coup. Le score ne s'affiche QUE sur la fiche, l'Analyse
        # et cet outil de comparaison — jamais la carte (doctrine M120).
        if sl_ready:
            sl = db.execute(text(
                """SELECT bande, signal_niveau, non_calculable FROM score_labuse
                   WHERE run_label = :r AND idu = :idu"""),
                {"r": _score_labuse_run(), "idu": idu}).mappings().first()
            if sl:
                row["bande"] = ("NC" if sl["non_calculable"] else sl["bande"])
                row["signal_niveau"] = sl["signal_niveau"]
        # RETOURS-29 (Comparatif v2) — adresse BAN (aperçu parcelle) en en-tête de colonne. Lookup indexé
        # par IDU (2-3 colonnes), jamais un scan ; None si BAN non ingérée.
        try:
            if _ban_ready(db):
                _ba = db.execute(text(
                    "SELECT trim(concat_ws(' ', a.numero, a.rep, a.voie)) AS v, a.code_postal AS cp, "
                    "a.commune AS c FROM adresse_parcelles ap JOIN adresses a ON a.id_ban = ap.id_ban "
                    f"WHERE ap.idu = :idu ORDER BY {_BAN_ORDER} LIMIT 1"), {"idu": idu}).mappings().first()
                row["adresse"] = _fmt_ban(_ba["v"], _ba["cp"], _ba["c"]) if _ba else None
            else:
                row["adresse"] = None
        except Exception:  # noqa: BLE001 — adresse indisponible ne doit jamais casser la comparaison
            row["adresse"] = None
        # CAPACITE-1 (LOT C) — « surface à retenir » (RÈGLE UNIQUE, même fonction que le Dossier et
        # l'Étude) : le Comparatif ne présente jamais le plancher reconstruction (estimation rapide)
        # comme capacité sans cette ligne. Estimation rapide LIVE vs scénario d'implantation PERSISTÉ.
        try:
            with db.begin_nested():
                garde = garde_fou_bilan(db, idu)
            row["surface_a_retenir"] = garde["surface_reference"]
            row["lecture_capacite"] = garde["lecture_capacite"]
            row["capacite_a_verifier"] = garde["capacite_a_verifier"]
            # EXPORTS-FIX-5 LOT 4 — plus d'écrasement de l'état du bâti par la garde : `bati_etat` vient déjà
            # de la lecture unique `etat_bati` (le_bien), et la garde lit désormais la même source.
        except Exception:  # noqa: BLE001 — n'empêche jamais la comparaison
            pass
        # CAPACITE-1 (D2) — MÊME liste d'alertes que la fiche : toute alerte de `alertes_fiche` absente
        # de la colonne « Contraintes » (le run de cascade pouvait en manquer, ex. zone humide AD0887)
        # est ajoutée. Un seul statut par fait (dédup par clé normalisée).
        try:
            from .servitudes import alertes_fiche as _alertes_fiche
            _norm = lambda s: "".join((s or "").lower().split())[:48]
            _vus = {_norm(c) for c in (row.get("contraintes") or [])}
            for _a in _alertes_fiche(db, idu):
                if _norm(_a["effet"]) not in _vus:
                    row.setdefault("contraintes", []).append(_a["effet"])
                    _vus.add(_norm(_a["effet"]))
        except Exception:  # noqa: BLE001
            pass
        # Les points de scoring sur la SDP et le marché ne sont pas des contraintes foncières.
        from .risques_arbitrage import ajuster_clause_affichage
        contraintes = (
            ajuster_clause_affichage(c, row.get("constructible") is False)
            for c in row["contraintes"]
            if not c.startswith(("SDP résiduelle ", "Marché du logement neuf (VEFA)"))
        )
        # EXPORTS-FIX-4 (§4) — une mention par contrainte (DPU, aléa, PPR… jamais deux fois), écran + PDF.
        from ..faits_parcelle import dedup_contraintes as _dedup_c
        row["contraintes"] = _dedup_c(list(dict.fromkeys(c for c in contraintes if c)))
        row["n_contraintes"] = len(row["contraintes"])
        # EXPORTS-FIX-4 (F3) — le COMPTE affiché = catégories de Pièges et risques (pastille de la fiche).
        from ..faits_parcelle import n_categories_contraintes as _ncat
        row["n_categories_contraintes"] = _ncat(db, idu)
        if row.get("zone_parts"):
            row["zonage_detail"] = " · ".join(
                f"{part['zone']} {part['pct']:g} %".replace(".", ",")
                for part in row["zone_parts"]
            )
        if (row.get("au_ouverture") or {}).get("bloquant"):
            # Aucun bilan de promotion immédiatement réalisable sur une zone en attente.
            for champ in ("sdp_max_m2", "sdp_residuelle_m2", "surface_a_retenir",
                          "charge_fonciere_m2", "mixite", "charge_couvre_marche"):
                row[champ] = None
            if row.get("constructible") is True:
                row["constructible"] = None
        out.append(row)
    # NU5-FIX-1 (A-O5) — IDU demandés mais non rendus : introuvables (ignores), surnuméraires
    # (tronques, au-delà de 3), doublons retirés. L'écran les affiche (« X non trouvée(s), Y au-delà
    # de la limite de 3 ») au lieu d'une table silencieusement plus courte.
    # OUTIL-ASSEMBLAGE-FIX-1 (LOT 4, pt 7) — un IDU RÉSOLU (pid trouvé) mais qui échoue au build de sa
    # fiche (HTTPException/exception) était retiré de `parcels` ET exclu de `ignores` (condition
    # `pid_of.get(i) is None`) → omission SILENCIEUSE (ex. DH0098, dont fiche et Bilan donnent pourtant
    # 1 491 m²). On distingue désormais `introuvable` (pid absent) de `echec_calcul` (pid présent, fiche
    # non calculable) : TOUT identifiant demandé non rendu est nommé.
    _rendus = {r.get("idu") for r in out}
    non_rendus = [i for i in ids if i not in _rendus]
    ignores = [i for i in non_rendus if pid_of.get(i) is None]          # introuvables (contrat historique)
    echecs = [i for i in non_rendus if pid_of.get(i) is not None]       # trouvés mais fiche non calculable
    return {"count": len(out), "parcels": out, "demandes": _bruts,
            "ignores": ignores, "echecs": echecs, "capacites_sans_fiche": capacites_sans_fiche, "tronques": tronques, "doublons": _doublons,
            "limite": 3}


@app.post("/parcels/{idu}/evaluate")
def evaluate_one(idu: str, request: Request, ai: bool = Query(False), db: Session = Depends(get_db)) -> dict:
    """Re-score + PERSISTE une parcelle (rail ops/admin legacy). GATE ADMIN (M-K P2-35) :
    écrivain lourd (DELETE+INSERT cascade, appel IA optionnel), aucun appelant front — réservé
    à l'admin plutôt que retiré (encore utilisé en ops/QA)."""
    from ..ai import get_provider
    from ..cascade import evaluate_parcels
    from . import auth

    auth.exiger_admin(request)
    _check_idu(idu)
    p = db.execute(select(models.Parcel).where(models.Parcel.idu == idu)).scalar_one_or_none()
    if not p:
        raise HTTPException(404, _detail_parcelle_inconnue())
    provider = get_provider() if ai else None
    out = evaluate_parcels([p.id], db, persist=True, ai_provider=provider)[0]
    return {
        "idu": out.idu, "status": out.status,
        "opportunity_score": out.opportunity.score,
        "completeness_score": out.completeness.score,
        "promoted": out.promoted,
    }


# ───────────────────────────── Audit pull (Lot A) ─────────────────────────────

class AuditRefIn(BaseModel):
    section: str
    numero: str
    code_insee: str | None = None


class AuditAddressIn(BaseModel):
    q: str


class AuditPolygonIn(BaseModel):
    geometry: dict


@app.post("/audit/reference")
def audit_reference(body: AuditRefIn, request: Request, db: Session = Depends(get_db)) -> dict:
    """Auditer un terrain par référence cadastrale (section + numéro). Fetch cadastre à la
    volée → ingestion (origine='audit') → cascade → renvoie l'idu pour ouvrir la fiche.

    NU4-FIX-1 (A/M2) — GATE ADMIN : écrivain lourd sur le référentiel PARTAGÉ `parcels`
    (origine='audit') + cascade de scoring globale, exactement comme la route sœur
    `/parcels/{idu}/evaluate`. Oubli du garde comblé (monté hors /admin → pas de fail-safe
    middleware ; le contrôle doit être EN LIGNE)."""
    from .. import audit
    from . import auth
    auth.exiger_admin(request)
    return audit.audit_by_reference(db, body.section, body.numero, body.code_insee)


@app.post("/audit/adresse")
def audit_adresse(body: AuditAddressIn, request: Request, db: Session = Depends(get_db)) -> dict:
    """Auditer un terrain par adresse (géocodage BAN → parcelle cadastrale).
    NU4-FIX-1 (A/M2) — GATE ADMIN (écrivain global `parcels` + cascade)."""
    from .. import audit
    from . import auth
    auth.exiger_admin(request)
    return audit.audit_by_address(db, body.q)


@app.post("/audit/polygone")
def audit_polygone(body: AuditPolygonIn, request: Request, db: Session = Depends(get_db)) -> dict:
    """Auditer un terrain par polygone dessiné sur la carte.
    NU4-FIX-1 (A/M2) — GATE ADMIN (écrivain global `parcels` + cascade ; géométrie arbitraire)."""
    from .. import audit
    from . import auth
    auth.exiger_admin(request)
    return audit.audit_by_polygon(db, body.geometry)


# ───────────────────────────── Découverte (offre B) ─────────────────────────────

# M30 théâtre : /discover SUPPRIMÉ — endpoint orphelin (remplacé par /parcels + /stats
# depuis M5.1, plus aucun appelant front ni QA).
# M49 (Lot A) : GET /signals RETIRÉ — vestige de l'offre C (parcel_signals), 0 caller prouvé
# (front `signals` = vestige retiré filters.ts ; 0 hit frontend/qa/scripts ; seul test_api l'exerçait).

# ───────────────────────── Alertes intelligentes (3.C) ─────────────────────────
# Scope défini par l'utilisateur (zones de veille + parcelles suivies) → « nouveautés ».

class WatchZoneIn(BaseModel):
    name: str
    geometry: dict           # polygone GeoJSON (EPSG:4326)
    commune: str | None = None


class WatchZoneRenameIn(BaseModel):
    # GB-025 — l'update accepte le nom ET/OU la géométrie (mise à jour PARTIELLE : les champs non
    # fournis ne sont pas touchés). Rétro-compatible : un ancien PATCH {name} marche toujours.
    name: str | None = None
    geometry: dict | None = None


class AlerteAckIn(BaseModel):
    id: int | None = None    # None → accuse réception de toutes les nouveautés de la commune
    commune: str | None = None


@app.get("/watch-zones")
def watch_zones_list(request: Request, commune: str | None = None, db: Session = Depends(get_db)) -> list[dict]:
    """Zones de veille du compte connecté (cloison M-K : jamais celles d'un autre compte)."""
    from .. import alertes
    from .tenant import current_compte
    commune = commune or config.get_settings().pilot_commune_name
    return alertes.list_watch_zones(db, commune, current_compte(request))


@app.post("/watch-zones")
def watch_zones_create(body: WatchZoneIn, request: Request, db: Session = Depends(get_db)) -> dict:
    """Crée une zone de veille (polygone dessiné). Détecte aussitôt les nouveautés du scope."""
    from .. import alertes
    from .tenant import current_compte
    if (body.geometry or {}).get("type") != "Polygon":
        raise HTTPException(422, "geometry doit être un Polygon GeoJSON")
    cid = current_compte(request)
    commune = body.commune or config.get_settings().pilot_commune_name
    zone = alertes.create_watch_zone(db, body.name, commune, body.geometry, cid)
    counts = alertes.compute_alertes(db, commune, cid)
    return {"zone": zone, "detected": counts}


@app.patch("/watch-zones/{zone_id}")
def watch_zones_rename(zone_id: int, body: WatchZoneRenameIn, request: Request, db: Session = Depends(get_db)) -> dict:
    """M54-EXPO-3 / GB-025 — met à jour une zone de veille du compte : nom ET/OU géométrie, en mise à
    jour PARTIELLE (les champs non fournis ne sont pas perdus). SEC-IDOR : 404 si pas au compte."""
    from .. import alertes
    from .tenant import current_compte
    if body.name is None and body.geometry is None:
        raise HTTPException(422, "fournir au moins un champ à mettre à jour (name et/ou geometry)")
    if body.geometry is not None and (body.geometry or {}).get("type") != "Polygon":
        raise HTTPException(422, "geometry doit être un Polygon GeoJSON")
    if not alertes.update_watch_zone(db, zone_id, current_compte(request),
                                     name=body.name, polygon_geojson=body.geometry):
        raise HTTPException(404, "Zone de veille inconnue")
    return {"ok": True}


@app.delete("/watch-zones/{zone_id}")
def watch_zones_delete(zone_id: int, request: Request, db: Session = Depends(get_db)) -> dict:
    """Supprime une zone de veille du compte (et ses alertes, par cascade). SEC-IDOR : 404 si
    la zone n'est pas au compte connecté."""
    from .. import alertes
    from .tenant import current_compte
    if not alertes.delete_watch_zone(db, zone_id, current_compte(request)):
        raise HTTPException(404, "Zone de veille inconnue")
    return {"ok": True}


@app.get("/alertes")
def alertes_list(request: Request, commune: str | None = None, only_new: bool = False,
                 limit: int = Query(100, ge=0, le=1000), db: Session = Depends(get_db)) -> list[dict]:
    """Liste des « nouveautés » DU COMPTE : ventes DVF en zone de veille + permis près d'une parcelle suivie."""
    from .. import alertes
    from .tenant import current_compte
    commune = commune or config.get_settings().pilot_commune_name
    return alertes.list_alertes(db, commune, current_compte(request), only_new=only_new, limit=limit)


@app.post("/alertes/refresh")
def alertes_refresh(request: Request, commune: str | None = None, db: Session = Depends(get_db)) -> dict:
    """Re-détecte les nouveautés du scope du compte au rafraîchissement des données (idempotent)."""
    from .. import alertes
    from .tenant import current_compte
    commune = commune or config.get_settings().pilot_commune_name
    return alertes.compute_alertes(db, commune, current_compte(request))


@app.post("/alertes/ack")
def alertes_ack(body: AlerteAckIn, request: Request, db: Session = Depends(get_db)) -> dict:
    """Marque une nouveauté du compte (ou toutes celles de la commune) comme lue. SEC-IDOR."""
    from .. import alertes
    from .tenant import current_compte
    commune = body.commune or config.get_settings().pilot_commune_name
    n = alertes.acknowledge(db, current_compte(request), alerte_id=body.id, commune=commune)
    return {"ok": True, "acknowledged": n}


# ───────────────────────────── Feedback (§10) ─────────────────────────────

class FeedbackIn(BaseModel):
    idu: str
    verdict: FeedbackVerdict
    user_id: str | None = None
    comment: str | None = None


@app.post("/feedback")
def post_feedback(body: FeedbackIn, request: Request, db: Session = Depends(get_db)) -> dict:
    _check_idu(body.idu)
    p = db.execute(select(models.Parcel).where(models.Parcel.idu == body.idu)).scalar_one_or_none()
    if not p:
        raise HTTPException(404, _detail_parcelle_inconnue())
    # NU4-FIX-1 (A/m1) — attribution NON forgeable : quand une session existe, l'auteur est le
    # compte authentifié (request.state), jamais le `user_id` que le corps prétend. Sans session
    # (local/anonyme), on retombe sur le corps. Un client ne peut plus signer au nom d'un autre.
    compte_id = getattr(getattr(request, "state", None), "compte_id", None)
    user_id = f"compte:{compte_id}" if compte_id is not None else body.user_id
    fb = models.ParcelFeedback(parcel_id=p.id, verdict=body.verdict, user_id=user_id, comment=body.comment)
    db.add(fb)
    db.flush()
    return {"ok": True, "id": fb.id}


# ───────────────────────────── Pipeline de prospection (Kanban, T1) ─────────────────────────────

def _pipeline_cfg() -> dict:
    return config.pipeline()


def _prio_keys() -> list[str]:
    return [p["key"] for p in _pipeline_cfg().get("priorities", [])]


def _zone_plu(db: Session, idu: str) -> str | None:
    """RETOURS-16 (point 10) — zone PLU courte d'une parcelle (ex. « Ua »), même source que la
    fiche/outils (`parcel_zone_plu`). Repli mono-carte ; la liste passe un `zone_map` pré-chargé."""
    r = db.execute(text("SELECT zone_libelle, zone_fam FROM parcel_zone_plu WHERE idu = :i"),
                   {"i": idu}).mappings().first()
    return (r["zone_libelle"] or r["zone_fam"]) if r else None


def _entry_dict(db: Session, e: models.PipelineEntry, *,
                adr_map: dict | None = None, pm_map: dict | None = None,
                projet_map: dict | None = None, courrier_map: dict | None = None,
                zone_map: dict | None = None) -> dict:
    # M137 Lot 2 — les blocs `verdict` et `premium` (score/rang : rang_v2, opportunity_score,
    # verdict.rang, tier_v2, completeness_score…) sont RETIRÉS du payload CRM (M133 B.6 : zéro
    # verdict/score/rang hors application ; plus rien ne les rend depuis M136 P1).
    # M137 Lot 4 (C4) — les endpoints LISTE passent des maps PRÉ-CHARGÉS (adresse/proprio/projet) :
    # 3 requêtes batch au lieu de 3 PAR carte (N+1 → O(1)). Les endpoints mono-entrée (add/patch/
    # parcel/restore) n'en passent pas → repli par-carte (1 seule carte, sans coût).
    p = e.parcel
    adresse = adr_map.get(p.idu) if adr_map is not None else _ban_adresse(db, p.idu)
    proprietaire = (pm_map.get(p.idu) or {"type": "particulier"}) if pm_map is not None else _proprietaire_public(db, p.idu)
    projet = (projet_map.get(e.projet_id) if e.projet_id else None) if projet_map is not None else _projet_ref(db, e.projet_id)
    # CONNEXIONS-2 Lot 4 (KO-6) — statut du courrier RATTACHÉ à cette piste, relu sur la carte Kanban.
    if courrier_map is not None:
        courrier_statut = courrier_map.get(e.id)
    else:
        from .. import courrier as _courrier
        courrier_statut = _courrier.statut_par_pipeline_entry(db, e.compte_id, [e.id]).get(e.id)
    return {
        "id": e.id,
        "idu": p.idu,
        "status": e.status,
        "courrier": courrier_statut,   # {statut, libelle, demande_id, ts} | None
        "priority": e.priority,
        "notes": e.notes or "",
        "reminder_date": e.reminder_date.isoformat() if e.reminder_date else None,
        # FRONT-CHIFFRES-2 (F18) — l'échéance de relance (due aujourd'hui / échue / à venir) décidée au
        # BACK sur le jour RÉUNION (tz.today_reunion), plus au fuseau du navigateur : même verdict pour
        # tous les clients. None si pas de rappel ou rappel à venir.
        "relance_echeance": (None if not e.reminder_date else
                             "due_aujourdhui" if e.reminder_date == _today_reunion() else
                             "echue" if e.reminder_date < _today_reunion() else None),
        "created_at": e.created_at.isoformat() if e.created_at else None,
        "archived_at": e.archived_at.isoformat() if e.archived_at else None,   # M137
        "prospection": e.prospection or {},
        # SCORING-3 (L5) — étiquette de retour terrain (par compte, horodatée, réversible)
        "contact_etiquette": e.contact_etiquette,
        "contact_etiquette_label": CONTACT_ETIQUETTES.get(e.contact_etiquette or ""),
        "contact_etiquette_at": (e.contact_etiquette_at.isoformat()
                                 if e.contact_etiquette_at else None),
        "proprietaire_label": prospection.statut_label((e.prospection or {}).get("statut_proprietaire")),
        "has_manual_contact": prospection.has_manual_contact(e.prospection),
        "parcel": {"commune": p.commune, "section": p.section, "surface_m2": p.surface_m2,
                   # CHASSE-APP-FIX-2 (point 3) — la carte CRM affiche la CONTENANCE cadastrale en
                   # valeur principale (comme la fiche), plus le dessin ST_Area. champs_terrain()
                   # ajoute surface_terrain_m2 / surface_source / surface_dessin_m2 / contenance_m2.
                   **_surface.champs_terrain(p.surface_m2, p.contenance_m2),
                   # RETOURS-16 (point 10) — zone PLU pour le « secteur » (commune · zone) de la carte.
                   "zone_plu": zone_map.get(p.idu) if zone_map is not None else _zone_plu(db, p.idu),
                   # M6 2a (§1.8) : l'adresse BAN sur les cartes CRM (pipeline = volume faible)
                   "adresse": adresse},
        # d'où vient la piste (copilote-projet) — None si ajoutée hors projet
        "projet": projet,
        # contact proprio (PRIVACY : personne morale publique seulement, jamais un particulier)
        "proprietaire_public": proprietaire,
    }


def _prefetch_maps(db: Session, entries: list) -> tuple[dict, dict, dict, dict]:
    """M137 Lot 4 (C4) — pré-charge adresse BAN / proprio public / projet (+ RETOURS-16 : zone PLU)
    pour un LOT d'entrées en requêtes batch (au lieu de N PAR carte). Repli sain : maps vides si
    tables non prêtes."""
    idus = list({e.parcel.idu for e in entries})
    pids = list({e.projet_id for e in entries if e.projet_id})
    adr: dict = {}
    pm: dict = {}
    projet: dict = {}
    zone: dict = {}
    if idus:
        # RETOURS-16 (point 10) — zone PLU courte (« Ua ») par IDU, batch (même source que la fiche).
        for r in db.execute(text(
                "SELECT idu, zone_libelle, zone_fam FROM parcel_zone_plu WHERE idu = ANY(:idus)"),
                {"idus": idus}).mappings():
            lab = r["zone_libelle"] or r["zone_fam"]
            if lab:
                zone[r["idu"]] = lab
    if idus and _ban_ready(db):
        for r in db.execute(text(
                "SELECT DISTINCT ON (ap.idu) ap.idu AS idu, "
                "trim(concat_ws(' ', a.numero, a.rep, a.voie)) AS voie, a.code_postal AS cp, a.commune AS com "
                "FROM adresse_parcelles ap JOIN adresses a ON a.id_ban = ap.id_ban "
                f"WHERE ap.idu = ANY(:idus) ORDER BY ap.idu, {_BAN_ORDER}"), {"idus": idus}).mappings():
            adr[r["idu"]] = _fmt_ban(r["voie"], r["cp"], r["com"])
    if idus:
        # CORRECTION-1 — seul un PROPRIÉTAIRE (famille P/X/U/N/B/V) est nommé ; un gérant/syndic/
        # emphytéote n'est pas le contact propriétaire (règle unique `proprietaire_servi`).
        from ..proprietaire_servi import sql_pm_proprietaire
        for r in db.execute(text(
                "SELECT idu, denomination, siren, groupe_label FROM parcelle_personne_morale pm "
                f"WHERE idu = ANY(:idus) AND {sql_pm_proprietaire(db, 'pm')}"), {"idus": idus}).mappings():
            if r["denomination"]:
                pm[r["idu"]] = {"type": "personne_morale", "denomination": r["denomination"],
                                "siren": r["siren"], "groupe": r["groupe_label"]}
    if pids:
        for r in db.execute(text("SELECT id, nom FROM projets WHERE id = ANY(:pids)"),
                            {"pids": pids}).mappings():
            projet[r["id"]] = {"id": r["id"], "nom": r["nom"]}
    return adr, pm, projet, zone


def _projet_ref(db: Session, projet_id: int | None) -> dict | None:
    if projet_id is None:
        return None
    pr = db.get(models.Projet, projet_id)
    return {"id": pr.id, "nom": pr.nom} if pr else None


def _proprietaire_public(db: Session, idu: str) -> dict:
    """Contact propriétaire pour le CRM — PRIVACY (ligne rouge) : `parcelle_personne_morale` ne
    contient QUE des personnes morales (DGFiP public). Présent → dénomination + SIREN affichables ;
    absent → propriétaire PARTICULIER, AUCUNE identité exposée (jamais nommé)."""
    # CORRECTION-1 — propriétaire lu par le point UNIQUE (`proprietaire_servi`) : un gérant/syndic/
    # emphytéote n'est jamais présenté comme le propriétaire à contacter.
    from ..proprietaire_servi import STATUT_NON_PROPRIETAIRE, proprietaire_parcelle
    ps = proprietaire_parcelle(db, idu)
    pm = ps["proprietaire_pm"] or (ps["titulaire_principal"] if ps["statut"] == "inconnu_droit" else None)
    if pm and pm.get("denomination"):
        return {"type": "personne_morale", "denomination": pm["denomination"],
                "siren": pm["siren"], "groupe": pm["groupe_label"]}
    if ps["statut"] == STATUT_NON_PROPRIETAIRE:
        return {"type": "particulier", "titulaire_non_proprietaire": True}   # aucun propriétaire PM
    return {"type": "particulier"}    # aucune identité — non communiqué


def _premium_head(db: Session, parcel_id: int, run_label: str | None = None) -> dict | None:
    run_label = _cascade_run(db, run_label)   # C1 : résout la cascade (empruntée si étage 0 réutilisé)
    r = db.execute(text(
        "SELECT d.status AS status, d.completeness_score, "  # M129-B : matrice morte
        "       (d.status IN ('exclue', 'faux_positif_probable')) AS etage0, "
        "       s2.tier AS tier_v2, s2.rang AS rang_v2 "
        "FROM dryrun_parcel_evaluations d "
        "LEFT JOIN parcels p ON p.id = d.parcel_id "
        "LEFT JOIN parcel_p_score_v2 s2 ON s2.parcelle_id = p.idu AND s2.run_id = :v2run "
        "WHERE d.run_label = :run AND d.parcel_id = :pid"),
        {"run": run_label, "pid": parcel_id, "v2run": _score_v2_run_id(db)}).mappings().first()
    return ({"statut": r["status"],  # M129-B : matrice morte → statut cascade
             "completeness_score": r["completeness_score"], "etage0": bool(r["etage0"]),
             "tier_v2": r["tier_v2"], "rang_v2": r["rang_v2"]} if r else None)


class PipelineAddIn(BaseModel):
    idu: str
    status: str | None = None
    priority: str | None = None
    notes: str | None = None
    prospection: dict | None = None      # saisie MANUELLE (statut propriétaire, contact…)
    projet_id: int | None = None         # référence du projet d'où vient la piste (copilote-projet)


#: SCORING-3 (L5) — RETOUR TERRAIN : les 8 états d'un clic après contact. Stockés PAR COMPTE
#: (cloison = celle de l'entrée pipeline), horodatés, RÉVERSIBLES ("" = effacer). Chaque pose
#: est journalisée (contact_etiquette_log → compteur Pilotage « étiquettes/semaine »). AUCUN
#: agrégat inter-comptes n'est produit dans ce mandat (doctrine L5.2, testée par IDOR).
CONTACT_ETIQUETTES = {
    "contacte": "Contacté",
    "pas_de_reponse": "Pas de réponse",
    "refus_ferme": "Refus ferme",
    "pas_maintenant": "Pas maintenant",
    "ouvert_discussion": "Ouvert à discuter",
    "en_negociation": "En négociation",
    "vendu_a_nous": "Vendu à nous",
    "vendu_a_autre": "Vendu à un autre",
}


class PipelinePatchIn(BaseModel):
    status: str | None = None
    priority: str | None = None
    notes: str | None = None
    reminder_date: str | None = None     # "YYYY-MM-DD" = définir ; "" = effacer ; absent = inchangé
    prospection: dict | None = None      # patch partiel validé (merge dans l'existant)
    contact_etiquette: str | None = None  # L5 : clé CONTACT_ETIQUETTES ; "" = effacer ; absent = inchangé


@app.get("/pipeline/meta")
def pipeline_meta(request: Request, db: Session = Depends(get_db)) -> dict:
    """Colonnes (PAR TENANT en base, M12 LOT H) + priorités (config) pour piloter le Kanban.
    Les colonnes sont semées au kanban LABUSE par défaut au premier accès d'un compte."""
    from .. import prospection as _prosp
    from . import crm_columns
    from .tenant import current_compte
    cfg = _pipeline_cfg()
    cid = current_compte(request)
    cols = crm_columns.columns_for(db, cid)
    dfl = dict(cfg.get("defaults", {}))
    dfl["status"] = crm_columns.default_status(db, cid)
    # M137 — statuts propriétaire (prospection) pour l'écran d'édition de carte (source unique).
    _statut_order = ["inconnu", "a_identifier", "identifie_manuellement", "public_probable",
                     "institutionnel_probable", "indivision_probable", "copropriete_probable"]
    return {"columns": [{"key": c["key"], "label": c["label"], "tone": c["tone"], "id": c["id"]}
                        for c in cols],
            "priorities": cfg.get("priorities", []), "defaults": dfl,
            "proprietaire_statuts": [{"key": s, "label": _prosp.statut_label(s)} for s in _statut_order],
            # SCORING-3 (L5) — les 8 étiquettes de retour terrain (sélecteur d'un clic)
            "contact_etiquettes": [{"key": k, "label": v} for k, v in CONTACT_ETIQUETTES.items()]}


@app.get("/pipeline")
def pipeline_list(request: Request, db: Session = Depends(get_db)) -> list[dict]:
    from .tenant import current_compte
    cid = current_compte(request)
    q = select(models.PipelineEntry).options(joinedload(models.PipelineEntry.parcel))\
        .order_by(models.PipelineEntry.created_at.desc())   # M137 Lot 4 — parcel eager (plus de lazy N+1)
    q = q.where(models.PipelineEntry.compte_id.is_(None) if cid is None
                else models.PipelineEntry.compte_id == cid)   # SEC-IDOR
    q = q.where(models.PipelineEntry.archived_at.is_(None))   # M137 — actives seules (archivées cachées)
    entries = db.execute(q).scalars().all()
    adr, pm, projet, zone = _prefetch_maps(db, entries)   # M137 Lot 4 — batch (N+1 → O(1))
    from .. import courrier as _courrier   # CONNEXIONS-2 Lot 4 — statut courrier par piste (batch)
    cmap = _courrier.statut_par_pipeline_entry(db, cid, [e.id for e in entries])
    return [_entry_dict(db, e, adr_map=adr, pm_map=pm, projet_map=projet, courrier_map=cmap, zone_map=zone) for e in entries]


@app.get("/pipeline/parcel/{idu}")
def pipeline_for_parcel(idu: str, request: Request, db: Session = Depends(get_db)) -> dict:
    from .tenant import current_compte
    _check_idu(idu)
    cid = current_compte(request)
    p = db.execute(select(models.Parcel).where(models.Parcel.idu == idu)).scalar_one_or_none()
    if not p:
        raise HTTPException(404, _detail_parcelle_inconnue())
    q = select(models.PipelineEntry).where(models.PipelineEntry.parcel_id == p.id)
    q = q.where(models.PipelineEntry.compte_id.is_(None) if cid is None
                else models.PipelineEntry.compte_id == cid)   # SEC-IDOR
    q = q.where(models.PipelineEntry.archived_at.is_(None))   # M137 — une archivée ≠ « suivie » (ré-ajout = restaure)
    e = db.execute(q).scalar_one_or_none()
    return {"in_pipeline": bool(e), "entry": _entry_dict(db, e) if e else None}


def _restore_pipeline_entry(db: Session, entry: models.PipelineEntry, requested: str | None = None) -> None:
    from . import crm_columns
    keys = crm_columns.col_keys(db, entry.compte_id)
    if requested is not None and requested not in keys:
        raise HTTPException(422, f"Statut invalide : {requested}")
    entry.status = requested or (entry.status if entry.status in keys else keys[0])
    entry.archived_at = None


@app.post("/pipeline")
def pipeline_add(body: PipelineAddIn, request: Request, db: Session = Depends(get_db)) -> dict:
    from .tenant import current_compte
    _check_idu(body.idu)
    cid = current_compte(request)
    p = db.execute(select(models.Parcel).where(models.Parcel.idu == body.idu)).scalar_one_or_none()
    if not p:
        raise HTTPException(404, _detail_parcelle_inconnue())
    _ex = select(models.PipelineEntry).where(models.PipelineEntry.parcel_id == p.id)
    _ex = _ex.where(models.PipelineEntry.compte_id.is_(None) if cid is None
                    else models.PipelineEntry.compte_id == cid)   # SEC-IDOR
    existing = db.execute(_ex).scalar_one_or_none()
    if existing:
        if existing.archived_at is not None:               # M137 — archivée → RESTAURE (garde notes/prospection)
            _restore_pipeline_entry(db, existing, body.status)
            db.flush()
            return {"ok": True, "already": False, "restored": True, "entry": _entry_dict(db, existing)}
        return {"ok": True, "already": True, "entry": _entry_dict(db, existing)}   # déjà suivie (active)

    from . import crm_columns
    dfl = _pipeline_cfg().get("defaults", {})
    status = body.status or crm_columns.default_status(db, cid)
    priority = body.priority or dfl.get("priority", "moyenne")
    if status not in crm_columns.col_keys(db, cid):     # colonnes PAR TENANT (M12 LOT H)
        raise HTTPException(422, f"Statut invalide : {status}")
    if priority not in _prio_keys():
        raise HTTPException(422, f"Priorité invalide : {priority}")
    try:
        prosp = prospection.merge_prospection(prospection.default_prospection(), body.prospection)
    except ValueError as exc:
        raise HTTPException(422, f"Prospection invalide : {exc}") from None
    projet_id = None
    if body.projet_id is not None:
        # SEC-IDOR : on ne rattache qu'à un projet DU compte (sinon 404)
        _pr = db.get(models.Projet, body.projet_id)
        if not _pr or (_pr.compte_id or None) != (cid or None):
            raise HTTPException(404, "Projet inconnu")
        projet_id = body.projet_id
    e = models.PipelineEntry(parcel_id=p.id, status=status, priority=priority, compte_id=cid,
                             notes=(body.notes or ""), prospection=prosp, projet_id=projet_id)
    db.add(e)
    db.flush()
    return {"ok": True, "already": False, "entry": _entry_dict(db, e)}


@app.patch("/pipeline/{entry_id}")
def pipeline_patch(entry_id: int, body: PipelinePatchIn, request: Request, db: Session = Depends(get_db)) -> dict:
    from . import crm_columns
    from .tenant import current_compte
    cid = current_compte(request)
    e = db.get(models.PipelineEntry, entry_id)
    if not e or (e.compte_id or None) != (cid or None):   # SEC-IDOR
        raise HTTPException(404, "Entrée de pipeline inconnue")
    if body.status is not None:
        if body.status not in crm_columns.col_keys(db, cid):   # colonnes PAR TENANT (M12 LOT H)
            raise HTTPException(422, f"Statut invalide : {body.status}")
        e.status = body.status
    if body.priority is not None:
        if body.priority not in _prio_keys():
            raise HTTPException(422, f"Priorité invalide : {body.priority}")
        e.priority = body.priority
    if body.notes is not None:
        e.notes = body.notes
    if body.reminder_date is not None:
        rd = body.reminder_date.strip()
        if rd == "":
            e.reminder_date = None
        else:
            try:
                e.reminder_date = date.fromisoformat(rd)
            except ValueError:
                raise HTTPException(422, "Date de rappel invalide (attendu YYYY-MM-DD).") from None
    if body.prospection is not None:
        try:
            e.prospection = prospection.merge_prospection(e.prospection, body.prospection)
        except ValueError as exc:
            raise HTTPException(422, f"Prospection invalide : {exc}") from None
    if body.contact_etiquette is not None:
        # SCORING-3 (L5) — étiquette de retour terrain : validée, horodatée, réversible ("" =
        # effacer). Chaque pose/effacement est JOURNALISÉ (compteur Pilotage) avec le compte —
        # le journal n'est JAMAIS agrégé entre comptes.
        et = body.contact_etiquette.strip()
        if et and et not in CONTACT_ETIQUETTES:
            # URGENCE-1 (NU-F-028) — le message d'erreur liste les LIBELLÉS client (`.values()`), jamais
            # les clés internes snake_case (`contacte`, `pas_de_reponse`…) qui fuyaient le vocabulaire interne.
            raise HTTPException(422, f"Étiquette invalide : {et} "
                                     f"(attendu : {', '.join(CONTACT_ETIQUETTES.values())})")
        from datetime import datetime as _dt, timezone as _tz
        e.contact_etiquette = et or None
        e.contact_etiquette_at = _dt.now(tz=_tz.utc) if et else None
        db.execute(text(
            "INSERT INTO contact_etiquette_log (compte_id, parcel_id, entry_id, etiquette) "
            "VALUES (:c, :p, :e, :et)"),
            {"c": e.compte_id, "p": e.parcel_id, "e": e.id, "et": et or None})
    db.flush()
    return {"ok": True, "entry": _entry_dict(db, e)}


@app.delete("/pipeline/{entry_id}")
def pipeline_delete(entry_id: int, request: Request, db: Session = Depends(get_db)) -> dict:
    """M137 — ARCHIVAGE (plus de suppression DURE) : pose `archived_at`, la carte + sa prospection
    saisie sont conservées et RESTAURABLES (POST /pipeline/{id}/restore). « Aucune carte perdue »."""
    from datetime import datetime, timezone

    from .tenant import current_compte
    e = db.get(models.PipelineEntry, entry_id)
    if not e or (e.compte_id or None) != (current_compte(request) or None):   # SEC-IDOR
        raise HTTPException(404, "Entrée de pipeline inconnue")
    if e.archived_at is None:
        e.archived_at = datetime.now(timezone.utc)
        db.flush()
    return {"ok": True, "archived": True}


@app.post("/pipeline/{entry_id}/restore")
def pipeline_restore(entry_id: int, request: Request, db: Session = Depends(get_db)) -> dict:
    """M137 — restaure une carte archivée (archived_at → NULL). Idempotent."""
    from .tenant import current_compte
    e = db.get(models.PipelineEntry, entry_id)
    if not e or (e.compte_id or None) != (current_compte(request) or None):   # SEC-IDOR
        raise HTTPException(404, "Entrée de pipeline inconnue")
    if e.archived_at is not None:
        _restore_pipeline_entry(db, e)
    db.flush()
    return {"ok": True, "entry": _entry_dict(db, e)}


@app.get("/pipeline/archived")
def pipeline_archived(request: Request, db: Session = Depends(get_db)) -> list[dict]:
    """M137 — les cartes ARCHIVÉES du compte (pour les consulter / restaurer). Pas de purge auto."""
    from .tenant import current_compte
    cid = current_compte(request)
    q = select(models.PipelineEntry).options(joinedload(models.PipelineEntry.parcel))\
        .order_by(models.PipelineEntry.archived_at.desc())   # M137 Lot 4 — parcel eager
    q = q.where(models.PipelineEntry.compte_id.is_(None) if cid is None
                else models.PipelineEntry.compte_id == cid)   # SEC-IDOR
    q = q.where(models.PipelineEntry.archived_at.is_not(None))
    entries = db.execute(q).scalars().all()
    adr, pm, projet, zone = _prefetch_maps(db, entries)   # M137 Lot 4 — batch
    # archivées : pas de statut courrier sur la carte (map vide → pas de requête N+1)
    return [_entry_dict(db, e, adr_map=adr, pm_map=pm, projet_map=projet, courrier_map={}, zone_map=zone) for e in entries]


# ───────────────────────────── Front statique (carte + dashboard + fiche §8) ─────────────────────────────

# ── Modules outils (Vague 1+) ──
from .courrier import router as _courrier_router  # noqa: E402
from .dossier import router as _dossier_router  # noqa: E402
from .events import router as _events_router  # noqa: E402
from .ia import router as _ia_router  # noqa: E402
from .modules import router as _modules_router  # noqa: E402
from .moteurs import router as _moteurs_router  # noqa: E402
from .partners import router as _partners_router  # noqa: E402
from .pre_dossier import router as _pre_dossier_router  # noqa: E402
from .documents import router as _documents_router  # noqa: E402  (EXPORTS-2 lot 8 — les 5 documents)
from .documents_bibliotheque import router as _documents_biblio_router  # noqa: E402  (DOCS-1 Lot B — bibliothèque)
from .bilan import router as _bilan_router  # noqa: E402  (BILAN-1 — bilan promoteur : ratios · calcul · sorties)
from .scoreur import router as _scoreur_router  # noqa: E402  (O2 — scoreur d'adresse inversé)
from .anti_fiche import router as _anti_fiche_router  # noqa: E402  (O3 — anti-fiche « pourquoi pas »)
from .traducteur import router as _traducteur_router  # noqa: E402  (O4 — traducteur de règlement PLU)
from .servitudes import router as _servitudes_router  # noqa: E402  (O5 — servitudes invisibles)
from .comparateur import router as _comparateur_router  # noqa: E402  (O6 — comparateur de communes)
from .carnet import router as _carnet_router  # noqa: E402  (O7 — carnet de secteur)
from .onboarding import router as _onboarding_router  # noqa: E402  (PREMIER EURO — onboarding + légal + webhook)
from .rarete import router as _rarete_router  # noqa: E402  (O9 — pipeline de rareté)
from .ops import router as _ops_router  # noqa: E402  (P4 — /healthz/crons)
from .projets import router as _projets_router  # noqa: E402
from .protection import router as _protection_router  # noqa: E402
from .ortho import router as _ortho_router  # noqa: E402
from .ortho_proxy import router as _ortho_proxy_router  # noqa: E402  (RETOURS-16 V1 — fonds ortho proxifiés)
from .recherche import router as _recherche_router  # noqa: E402  (RETOURS-16 V5 — suggest unifié)
from .tiles import router as _tiles_router  # noqa: E402
from .couches_tuyau import router as _couches_tuyau_router  # noqa: E402  (COUCHES-TUYAU-1 — MVT 52 couches)
from .score_v2 import router as _score_v2_router  # noqa: E402  (M5, additif)
from .fiche_ask import router as _fiche_ask_router  # noqa: E402  (M11 surface A — barre de fiche)
from .crm_columns import router as _crm_columns_router  # noqa: E402  (M12 LOT H — CRM personnalisable)
from .copilote_v2 import router as _copilote_v2_router  # noqa: E402  (M78 — Copilote v2 : routeur + outils)
from .accueil import router as _accueil_router  # noqa: E402  (M55-D stage 9 — chiffres de l'accueil)
from .dashboard import router as _dashboard_router  # noqa: E402  (DASHBOARD-V1 — Tour de contrôle)
from ..pige.api import router as _radar_router  # noqa: E402  (RADAR P1 — page admin Radar)
from .john import router as _john_router  # noqa: E402  (JOHN-TAYLOR-1 — agent d'exploitation, admin)

app.include_router(_dashboard_router)
app.include_router(_radar_router)
app.include_router(_john_router)
app.include_router(_crm_columns_router)
app.include_router(_copilote_v2_router)
app.include_router(_accueil_router)
app.include_router(_fiche_ask_router)
app.include_router(_score_v2_router)
app.include_router(_modules_router)
from .mon_secteur import router as _mon_secteur_router   # SECTEUR-1 (S1) — outil « Mon secteur »
app.include_router(_mon_secteur_router)
from .veille_promoteurs import router as _veille_promoteurs_router   # SECTEUR-1 (S3)
app.include_router(_veille_promoteurs_router)
from .promo import router as _promo_router   # PROMO-1 — collecte + rattachement des programmes
app.include_router(_promo_router)
from .vefa import router as _vefa_router   # SECTEUR-2b (U1) — panneau de détail VEFA d'une commune
app.include_router(_vefa_router)
from .gabarit import router as _gabarit_router   # GABARIT-1 — outil « Gabarit réglementaire »
app.include_router(_gabarit_router)
from .page_acquereur import router as _page_acquereur_router   # PAGE-ACQUEREUR-1 — « Page acquéreur »
app.include_router(_page_acquereur_router)
from .erp import router as _erp_router   # COCORICO-3 lot 1 — outil « ERP · état des risques » (Géorisques)
app.include_router(_erp_router)
app.include_router(_courrier_router)
app.include_router(_dossier_router)
app.include_router(_pre_dossier_router)
app.include_router(_documents_router)   # EXPORTS-2 lot 8 — Financier/Apporteur/Résumé + redirections
app.include_router(_documents_biblio_router)   # DOCS-1 Lot B — bibliothèque « Mes documents »
from .compte_rgpd import router as _compte_rgpd_router   # NU5-FIX-1 (C-F5/F6) — export + suppression libre-service
app.include_router(_compte_rgpd_router)
app.include_router(_bilan_router)   # BILAN-1 — bilan promoteur (ratios · calcul · sorties)
app.include_router(_scoreur_router)
app.include_router(_anti_fiche_router)
app.include_router(_traducteur_router)
app.include_router(_servitudes_router)
app.include_router(_comparateur_router)
app.include_router(_carnet_router)
app.include_router(_onboarding_router)
app.include_router(_rarete_router)
app.include_router(_ops_router)
app.include_router(_protection_router)
app.include_router(_tiles_router)
app.include_router(_couches_tuyau_router)  # COUCHES-TUYAU-1 — chemin dédié /map/tiles/{kind}/…
from .relief import router as _relief_router
app.include_router(_relief_router)
app.include_router(_ortho_proxy_router)
app.include_router(_recherche_router)
app.include_router(_ia_router)
app.include_router(_events_router)
app.include_router(_moteurs_router)
app.include_router(_partners_router)
app.include_router(_projets_router)
app.include_router(_ortho_router)


# (les ensure_tables des routeurs sont appelés dans _lifespan — un @app.on_event("startup")
#  serait IGNORÉ par FastAPI quand un lifespan est fourni ; l'ancien bloc était mort.)


#: Socle V1 (front React+MapLibre, build Vite → frontend/dist), servi à la même origine.
FRONTEND_DIST = Path(__file__).resolve().parents[3] / "frontend" / "dist"


@app.middleware("http")
async def _no_cache_html(request: Request, call_next):
    """Le HTML du Socle ne doit JAMAIS être mis en cache : un index.html périmé pointe vers un
    vieux bundle → écrans cassés après déploiement (bug constaté). Les assets hashés restent cacheables."""
    resp = await call_next(request)
    if request.url.path.rstrip("/") in ("", "/socle") or request.url.path.endswith(".html"):
        resp.headers["Cache-Control"] = "no-store"
    return resp

# B2 (BLOC B) : le mount statique du proto Vue « /app » est retiré — code archivé sous le
# tag `archive/proto-vue`, le 301 /app → / de la prod reste dans Caddy.


@app.get("/", include_in_schema=False)
def _root() -> RedirectResponse:
    if FRONTEND_DIST.exists():
        return RedirectResponse("/socle/")
    return RedirectResponse("/docs")


if FRONTEND_DIST.exists():
    app.mount("/socle", StaticFiles(directory=str(FRONTEND_DIST), html=True), name="socle")  # Socle V1
