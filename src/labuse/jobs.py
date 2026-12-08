"""CRON-1 — EXPLOITATION PLANIFIÉE : le registre des jobs + le runner commun.

Un seul mécanisme : chaque tâche périodique est un JOB déclaré ici (nom, description, planification en
heure serveur UTC + heure Réunion affichée, timeout, callable). Le cron ne fait QUE lancer `labuse jobs
run <nom>` — zéro logique dans le crontab. Le wrapper `scripts/jobs/run-job.sh` pose le verrou flock et
redirige le log ; ce module tient le reste : timeout par job, fichier d'état JSON (début, fin, statut,
durée, compteurs métier, erreur), alerte mail admin en cas d'échec, ping témoin externe (dead man's switch).

RÈGLE DRY-RUN GLOBALE : si SMTP n'est pas configuré, tout job qui enverrait un mail calcule tout, logue
tout, marque « dry-run » dans son état, et n'envoie RIEN. Aucun autre changement de comportement.
"""
from __future__ import annotations

import json
import logging
import os
import signal
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from .config import get_settings
from .tz import now_reunion

log = logging.getLogger("labuse.jobs")


@dataclass
class JobContext:
    """Ce qu'un job reçoit : une session DB (ouverte/fermée par le runner), l'état dry-run global, un
    logger, et un dict de compteurs à remplir (remontés dans l'état + le mail admin).

    ORF-02 (FIX-ORFEVRE-1) — `precedent` = l'état JSON du DERNIER passage, lu par le runner AVANT
    d'écraser le fichier avec « en_cours » (compteurs vides). Avant, healthcheck relisait son propre
    fichier d'état PENDANT son exécution → `echecs_consecutifs` valait toujours 0 → l'alerte « 2 échecs
    consécutifs » était du code mort (le ping témoin restait vert, /health pouvait être HS des heures)."""
    db: object
    dry_run: bool
    compteurs: dict = field(default_factory=dict)
    precedent: dict | None = None
    # ORF-10 (FIX-ORFEVRE-1) — le TIMEOUT du job voyage avec le contexte : les sous-process
    # (`_ingest_via_cli`) se bornent DESSOUS (marge), pour mourir AVANT le SIGALRM du runner —
    # jamais d'ingestion ORPHELINE qui continue d'écrire après le « timeout » du job.
    timeout_s: int = 900

    def compte(self, **kw) -> None:
        self.compteurs.update(kw)


@dataclass
class Job:
    nom: str
    titre: str                      # description en clair (page admin, mail)
    cadence: str                    # quotidien | hebdo | mensuel | 15 min
    cron_utc: str                   # expression cron EN HEURE SERVEUR (UTC)
    heure_reunion: str              # affichage humain (heure Réunion = UTC+4)
    fn: Callable[[JobContext], None]
    # CRON-1 lot 1 — un job sans RAISON n'existe pas. Chaque job porte : pourquoi il existe (raison, en
    # français), ce qu'il touche (`eau` = surveille/ingère/contrôle la donnée des sources ; `exploitation` =
    # fait tourner le serveur), et le node-id du TEST qui le couvre (vérifié par le méta-test du registre).
    raison: str = ""
    touche: str = "exploitation"    # 'eau' | 'exploitation'
    test: str = ""
    # COCKPIT-1 (Lot B) — l'habillage HUMAIN du poste pour la page « L'usine » : son libellé (jamais
    # un identifiant technique à l'écran), sa FAMILLE (colonne : 1 Veille des sources · 2 Livraisons
    # quotidiennes · 3 Le moteur · 4 Contrôle, clients, sécurité) et son rôle en une phrase. Posés
    # APRÈS la construction du registre (table _FAMILLE_LIBELLE_ROLE, un méta-test vérifie la couverture
    # des 31). `lancable` = Vic peut le « Lancer maintenant » sans risque (sonde/contrôle/livraison) ;
    # les agents IA ont leur propre bouton « Démarrer » (coût + plafond), jamais lancable.
    famille: int = 4
    libelle: str = ""
    role: str = ""
    lancable: bool = False
    timeout_s: int = 900
    envoie_mail: bool = False       # concerné par la règle dry-run
    besoin_db: bool = True
    # planifie=False : job RETIRÉ du crontab généré ET du monitoring healthz, mais toujours
    # exécutable (bouton admin / `labuse jobs run`). FIX-NU3-3 (L-JOB-07) : AUCUN job du registre
    # n'est aujourd'hui `planifie=False` — `agents-sources`, longtemps cité ici en exemple, a été
    # REMIS au crontab (dimanche, 1 semaine sur 2, plafond de dépense), cf. son déclaration. Le
    # drapeau reste disponible pour un futur job manuel-seul.
    planifie: bool = True
    # CRON-PROD-1 — GEL VOLONTAIRE (motif court, ex. « Phase 8 Stéphanie »). Un job gelé RESTE au
    # registre (connu, exécutable à la main, monitoré), mais : (1) le crontab généré l'émet COMMENTÉ
    # (jamais lancé par cron — dégel = décommenter), (2) /healthz/crons le classe « gele » SANS
    # dégrader (gel assumé ≠ panne), (3) la vigie « jobs en retard » l'ignore. Avant : le gel vivait
    # en commentaire posé À LA MAIN (poser_crontab_solidite.sh), invisible du registre et du healthz
    # (→ ingest-dvf comptait comme « jamais vu » et faisait sonner la sonde). None = job actif.
    gel: str | None = None


# ─────────────────────────────── le runner commun ───────────────────────────────

class _Timeout(Exception):
    pass


def _state_dir() -> Path:
    p = Path(get_settings().jobs_state_dir)
    p.mkdir(parents=True, exist_ok=True)
    return p


def state_path(nom: str) -> Path:
    return _state_dir() / f"{nom}.json"


def lire_etat(nom: str) -> dict | None:
    p = state_path(nom)
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return None


def _ecrire_etat(nom: str, etat: dict) -> None:
    tmp = state_path(nom).with_suffix(".json.tmp")
    tmp.write_text(json.dumps(etat, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(state_path(nom))   # écriture atomique (jamais un état à moitié écrit)


def _ping_temoin(nom: str, ok: bool) -> None:
    """K9 — dead man's switch : chaque job pingue une URL de suivi (healthchecks.io ou équivalent), par
    variable d'env `LABUSE_PING_<NOM>` (tirets → underscores). Absente → on saute SANS erreur. C'est la
    seule alerte qui survit à la mort du serveur : si le ping cesse, le service externe alerte."""
    url = os.environ.get(f"LABUSE_PING_{nom.upper().replace('-', '_')}")
    if not url:
        return
    cible = url if ok else (url.rstrip("/") + "/fail")
    try:
        import urllib.request
        urllib.request.urlopen(cible, timeout=10).read()
    except Exception as exc:  # noqa: BLE001 — le ping ne doit JAMAIS faire échouer le job
        log.warning("ping témoin %s injoignable (%s) — sans conséquence sur le job", nom, exc)


def _purger_connexions() -> None:
    """ORF-01 (FIX-ORFEVRE-1) — après un TIMEOUT (SIGALRM reçu en plein échange psycopg), la connexion
    interrompue est SALE : le serveur attend encore la fin de la requête et tout usage suivant répond
    « another command is already in progress » (incidents quotidiens mail-queue-consommer 13:35, fenêtre
    pg_dump). Si elle retourne au pool, c'est la trace (_journaliser_et_alerter) puis les passages
    suivants qui échouent en cascade. On jette donc TOUT le pool : les connexions saines coûtent une
    reconnexion (processus cron de toute façon court), la sale ne ressert jamais."""
    try:
        from . import db
        if db._engine is not None:
            db._engine.dispose()
            log.info("pool de connexions purgé après timeout (connexion potentiellement sale)")
    except Exception:  # noqa: BLE001 — la purge qui rate ne doit pas masquer l'erreur du job
        log.error("purge du pool après timeout impossible", exc_info=True)


def _journaliser_et_alerter(job: Job, etat: dict, ok: bool) -> None:
    """SOLIDITE-1 (Lot 1.1/1.2) — après chaque passage : pose la ligne d'HISTORIQUE durable (`job_runs`)
    ET ouvre/referme l'incident `job-echec:<nom>` par la PORTE D'ALERTE UNIQUE (ops_alertes — mail + cloche,
    dry-run respecté, un seul envoi puis rappel quotidien, mail « résolu » au retour au vert).

    Session courte dédiée, jamais bloquante : une trace ou une alerte qui rate ne transforme pas un job
    réussi en échec, et ne masque pas un échec déjà capturé par le runner."""
    try:
        from . import jobs_journal, ops_alertes
        from .db import session_scope
        with session_scope() as db:
            try:
                jobs_journal.enregistrer(db, etat)
            except Exception:  # noqa: BLE001 — l'historique qui rate ne casse rien
                log.error("historique job_runs impossible pour %s", job.nom)
            cle = f"job-echec:{job.nom}"
            if ok:
                ops_alertes.resoudre(db, cle)
            else:
                ops_alertes.signaler(
                    db, cle, f"Job en échec : {job.nom}",
                    f"« {job.titre} » a échoué.\n"
                    f"Statut : {etat.get('statut')}\n"
                    f"Début : {etat.get('debut')}  Fin : {etat.get('fin')}  "
                    f"Durée : {etat.get('duree_s')} s\n"
                    f"Erreur : {etat.get('erreur')}\n"
                    f"Compteurs : {json.dumps(etat.get('compteurs') or {}, ensure_ascii=False)}")
            db.commit()
    except Exception as exc:  # noqa: BLE001 — base injoignable au moment de tracer : on logue, on n'échoue pas
        log.error("journal/alerte impossible pour le job %s (%s)", job.nom, exc)


def exec_one(nom: str) -> int:
    """Exécute UN job (le verrou flock est tenu en amont par run-job.sh). Écrit l'état, alerte à l'échec,
    pingue le témoin. Retourne 0 (ok/dry-run) ou 1 (échec). NE POSE PAS le verrou (une seule couche)."""
    job = JOBS.get(nom)
    if job is None:
        raise SystemExit(f"job inconnu : {nom} (voir `labuse jobs list`)")

    # PROD-SUITE-1 — FIX À LA SOURCE, une seule fois, pour TOUS les jobs : la RACINE du dépôt
    # (où vit `scripts/`, livré mais hors du paquet installé `labuse`) est mise sur sys.path AVANT
    # d'exécuter le job. Sans ça, tout job qui importe `scripts.*` paresseusement tombait sur
    # « No module named 'scripts' » (verite-permanente). Désormais aucun job n'a à y penser.
    import sys as _sys
    _racine = str(Path(__file__).resolve().parents[2])
    if _racine not in _sys.path:
        _sys.path.insert(0, _racine)

    from .mail import mail_configured
    dry_run = job.envoie_mail and not mail_configured()
    debut = datetime.now(timezone.utc)
    # ORF-02 — l'état du passage PRÉCÉDENT est lu AVANT d'être écrasé par « en_cours » : c'est la seule
    # façon pour un job (healthcheck) de voir ses compteurs d'avant (`echecs_consecutifs`).
    precedent = lire_etat(nom)
    etat = {"nom": nom, "titre": job.titre, "debut": debut.isoformat(),
            "debut_reunion": now_reunion().strftime("%Y-%m-%d %H:%M:%S"),
            "statut": "en_cours", "dry_run": dry_run, "compteurs": {}, "erreur": None}
    _ecrire_etat(nom, etat)

    ctx = JobContext(db=None, dry_run=dry_run, precedent=precedent, timeout_s=job.timeout_s)
    ancien = signal.getsignal(signal.SIGALRM)
    # ORF-01 — mémorise que l'alarme A SONNÉ, même si le _Timeout est ensuite MASQUÉ par une autre
    # exception (ex. : rollback impossible sur la connexion interrompue) : le finally purge le pool.
    alarme_sonnee = False

    def _sonne(_s, _f):
        nonlocal alarme_sonnee
        alarme_sonnee = True
        raise _Timeout(f"dépassement du timeout ({job.timeout_s}s)")

    ok = False
    try:
        signal.signal(signal.SIGALRM, _sonne)
        signal.alarm(job.timeout_s)
        if job.besoin_db:
            from .db import session_scope
            with session_scope() as db:
                ctx.db = db
                job.fn(ctx)
                db.commit()
        else:
            job.fn(ctx)
        etat["statut"] = "dry-run" if dry_run else "ok"
        ok = True
    except _Timeout as exc:
        etat["statut"], etat["erreur"] = "timeout", str(exc)
    except Exception as exc:  # noqa: BLE001 — tout échec est capturé, jamais un traceback nu au cron
        etat["statut"], etat["erreur"] = "echec", f"{type(exc).__name__}: {str(exc)[:500]}"
        log.exception("job %s en échec", nom)
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, ancien)
        if alarme_sonnee:
            # ORF-01 — connexion possiblement interrompue en plein échange : on purge le pool AVANT la
            # trace/alerte (sinon « journal/alerte impossible pour le job » — la connexion sale ressert).
            _purger_connexions()

    fin = datetime.now(timezone.utc)
    etat["fin"] = fin.isoformat()
    etat["duree_s"] = round((fin - debut).total_seconds(), 1)
    etat["compteurs"] = ctx.compteurs
    _ecrire_etat(nom, etat)
    # CIRCUIT-1 lot 8.3 — trace UNIFIÉE des jobs qui touchent l'eau (crons compris) : une ligne
    # circuit_journal (quoi, quand, résultat, compteurs). Jamais bloquant.
    if nom in TOUCHE_EAU:
        try:
            from .circuit_journal import journaliser
            from .db import session_scope
            with session_scope() as _db:
                journaliser(_db, "job", nom, "cron", etat["statut"],
                            {"duree_s": etat["duree_s"], "compteurs": ctx.compteurs})
                _db.commit()
        except Exception:  # noqa: BLE001
            log.error("trace circuit_journal impossible pour le job %s", nom)
    # SOLIDITE-1 (Lot 1) — historique durable + alerte par la porte unique (échec → incident ; succès →
    # résolution). Remplace l'ancien `_alerte_admin` (mail seul, sans dédup ni « résolu »).
    _journaliser_et_alerter(job, etat, ok)
    _ping_temoin(nom, ok)
    return 0 if ok else 1


def bloque_depuis(statut: str | None, debut: str | None, timeout_s: int | None) -> datetime | None:
    """FIX-NU3-3 (I-ADM-03 / L-JOB-03) — un job dont le fichier d'état est resté « en_cours » PLUS
    longtemps que son timeout + une marge a été TUÉ en plein travail (OOM, SIGKILL, redémarrage du
    conteneur) : le `finally` du runner n'a jamais réécrit d'état terminal, le verrou reste pris et
    aucune passe suivante ne repart. On le dit BLOQUÉ (rouge), partout, de façon cohérente — plus
    jamais « travaille en ce moment » / vert à vie.

    Retourne l'instant de début (tz-aware) si le job est bloqué, sinon None. Un run légitimement long
    (encore sous son timeout + marge) n'est PAS bloqué : le SIGALRM du runner l'arrêterait avant."""
    if statut != "en_cours" or not debut:
        return None
    try:
        d = datetime.fromisoformat(str(debut))
    except (ValueError, TypeError):
        return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    # marge = 5 min au-delà du timeout, le temps que le finally écrive l'état + journalise. Au-delà,
    # un « en_cours » ne peut QUE venir d'un process mort sans trace terminale.
    grace = int(timeout_s or 900) + 300
    if (datetime.now(timezone.utc) - d).total_seconds() > grace:
        return d
    return None


def _champ_match(val: int, champ: str) -> bool:
    """Un champ cron (minute/heure/jour/mois/jour-semaine) matche-t-il une valeur ?

    RETOURS-8 (R4.1) — supporte la GRAMMAIRE cron réelle, séparément ou combinée :
      · `*`      — n'importe quelle valeur ;
      · `a,b,c`  — LISTE (le job `sante-endpoints` tourne à `7,37`) — l'ancien `int('7,37')` plantait ;
      · `a-b`    — PLAGE (bornes incluses) ;
      · `*/n`    — PAS sur `*` ; `a-b/n` — pas sur une plage ; `a/n` — pas depuis `a` jusqu'au max.
    Une virgule combine plusieurs de ces termes (`1-5,30,*/15`). Un terme illisible ne matche pas
    (jamais une exception qui remonte et casse l'Horloge)."""
    return any(_terme_match(val, t) for t in champ.split(","))


def _terme_match(val: int, terme: str) -> bool:
    """Un TERME cron (sans virgule) : `*`, entier, `a-b`, `*/n`, `a-b/n`, `a/n`. False si illisible."""
    terme = terme.strip()
    try:
        base, _, pas_s = terme.partition("/")
        pas = int(pas_s) if pas_s else 1
        if pas <= 0:
            return False
        if base == "*":
            return val % pas == 0
        if "-" in base:
            lo_s, _, hi_s = base.partition("-")
            lo, hi = int(lo_s), int(hi_s)
            return lo <= val <= hi and (val - lo) % pas == 0
        n = int(base)
        # `a/n` (sans borne haute) = à partir de a, tous les n ; `a` seul (pas=1) = égalité stricte.
        return val >= n and (val - n) % pas == 0 if pas_s else val == n
    except ValueError:
        return False


def semaine_agents(d) -> bool:
    """CIRCUIT-P7 — le cron des agents passe UNE SEMAINE SUR DEUX : « on » les semaines ISO paires.
    Un seul point de vérité, partagé par le cron (jobs_impl) et la carte Agents (prochain passage)."""
    return d.isocalendar()[1] % 2 == 0


def prochaine(cron_utc: str, *, horizon_jours: int = 40) -> datetime | None:
    """CRON-2 (K7) — prochaine exécution (UTC) d'une expression cron « m h dom mon dow ». Pas de
    dépendance : on avance minute par minute jusqu'au premier match (crons simples). None si aucun match
    sous l'horizon. dow cron : 0 = dimanche (Python weekday : lundi=0 → conversion)."""
    m, h, dom, mon, dow = cron_utc.split()
    from datetime import timedelta
    t = datetime.now(timezone.utc).replace(second=0, microsecond=0) + timedelta(minutes=1)
    fin = t + timedelta(days=horizon_jours)
    while t < fin:
        cron_dow = (t.weekday() + 1) % 7   # lundi=0 (py) → dimanche=0 (cron)
        if (_champ_match(t.minute, m) and _champ_match(t.hour, h) and _champ_match(t.day, dom)
                and _champ_match(t.month, mon) and _champ_match(cron_dow, dow)):
            return t
        t += timedelta(minutes=1)
    return None


def _dernier_prevu(cron_utc: str, now: datetime, depuis: datetime) -> datetime | None:
    """Le DERNIER instant (UTC) où `cron_utc` était prévu dans la fenêtre [depuis, now] (bornes incluses),
    ou None si aucun. Balayage minute par minute (fenêtre ≤ 1 jour) — même grammaire que `prochaine`."""
    from datetime import timedelta
    t = depuis.replace(second=0, microsecond=0)
    m, h, dom, mon, dow = cron_utc.split()
    dernier = None
    while t <= now:
        cron_dow = (t.weekday() + 1) % 7
        if (_champ_match(t.minute, m) and _champ_match(t.hour, h) and _champ_match(t.day, dom)
                and _champ_match(t.month, mon) and _champ_match(cron_dow, dow)):
            dernier = t
        t += timedelta(minutes=1)
    return dernier


def taches_a_rattraper(now: datetime, depuis: datetime,
                       etats: dict[str, datetime | None]) -> list[tuple[str, datetime]]:
    """FRAICHEUR-FIX-1 (point 8) — PUR : quels jobs étaient prévus dans [depuis, now] mais n'ont PAS
    tourné depuis leur instant prévu ? `etats` = {nom: dernier début (UTC, tz-aware) ou None}. On ignore
    les jobs non planifiés, gelés et sous-horaires (15 min / 5 min : ils se rattrapent seuls au prochain
    créneau). Rendu trié par instant prévu (on rattrape dans l'ordre chronologique)."""
    out: list[tuple[str, datetime]] = []
    for nom, j in JOBS.items():
        if not j.planifie or j.gel or "min" in j.cadence:
            continue
        prevu = _dernier_prevu(j.cron_utc, now, depuis)
        if prevu is None:
            continue
        debut = etats.get(nom)
        if debut is None or debut < prevu:   # jamais tourné, ou dernier run ANTÉRIEUR au créneau = sauté
            out.append((nom, prevu))
    out.sort(key=lambda x: x[1])
    return out


def rattraper(*, now: datetime | None = None, executer=None, log=print) -> dict:
    """FRAICHEUR-FIX-1 (point 8) — RATTRAPAGE post-déploiement : un déploiement qui réécrit le crontab
    pendant la nuit fait SAUTER les crons déjà passés du jour (FRAICHEUR-1 §6 : le 10/11, 00:00→05:08
    sautés, dont `ingest-dvf`, `ingest-sitadel`, `injection-nuit`). On relance ici CE QUI A ÉTÉ SAUTÉ
    aujourd'hui (jour RÉUNION), dans l'ordre, chaque job gardant ses propres garde-fous (calcul-nuit
    s'abandonne proprement hors de sa fenêtre 01-05 h). Idempotent : un job déjà passé n'est pas relancé.

    `executer(nom)->int` injectable (défaut = `exec_one`), `now` injectable (défaut = maintenant UTC)."""
    from .tz import REUNION_TZ
    now = now or datetime.now(timezone.utc)
    # début du JOUR RÉUNION, exprimé en UTC (la fenêtre « du jour » est celle du serveur = Réunion).
    minuit_reunion = now.astimezone(REUNION_TZ).replace(hour=0, minute=0, second=0, microsecond=0)
    depuis = minuit_reunion.astimezone(timezone.utc)
    etats: dict[str, datetime | None] = {}
    for nom in JOBS:
        e = lire_etat(nom) or {}
        d = e.get("debut")
        try:
            dt = datetime.fromisoformat(str(d)) if d else None
            if dt and dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
        except (ValueError, TypeError):
            dt = None
        etats[nom] = dt
    a_faire = taches_a_rattraper(now, depuis, etats)
    executer = executer or exec_one
    resultats = []
    log(f"rattrapage : {len(a_faire)} tâche(s) du jour sautée(s) à relancer "
        f"({', '.join(n for n, _ in a_faire) or 'aucune'})")
    for nom, prevu in a_faire:
        log(f"→ rattrapage {nom} (prévu {prevu.isoformat()})")
        try:
            code = executer(nom)
        except Exception as exc:  # noqa: BLE001 — un rattrapage qui rate n'arrête pas les autres
            code = 1
            log(f"  ✗ {nom} : {exc}")
        resultats.append({"nom": nom, "prevu": prevu.isoformat(), "code": code})
    return {"a_rattraper": [n for n, _ in a_faire], "resultats": resultats}


def liste() -> list[dict]:
    """Pour `labuse jobs list` + la page admin : chaque job avec sa planif, sa prochaine exécution et son
    dernier état."""
    from .cockpit_resume import _job_perime
    from .tz import REUNION_TZ
    out = []
    for j in JOBS.values():
        e = lire_etat(j.nom) or {}
        p = prochaine(j.cron_utc)
        dernier = {"statut": e.get("statut"), "fin": e.get("fin"), "debut": e.get("debut"),
                   "duree_s": e.get("duree_s"), "dry_run": e.get("dry_run"),
                   "compteurs": e.get("compteurs"), "erreur": e.get("erreur")}
        # FIX-NU3-3 (I-ADM-03/04, L-JOB-03) — la page Horloge peint les mêmes verdicts que L'usine :
        # `bloque` (en_cours tué en plein run) et `perime` (dernier succès trop vieux = en retard),
        # calculés CÔTÉ SERVEUR avec le même prédicat partagé (plus de pastille verte sur un retard,
        # plus de « prochaine » mensongère sur un gelé — géré au front à partir de `gel`).
        bloque = bloque_depuis(e.get("statut"), e.get("debut"), j.timeout_s) is not None
        job_like = {"gel": j.gel, "cron_utc": j.cron_utc, "dernier": dernier}
        perime = (not j.gel) and (not bloque) and _job_perime(job_like)
        out.append({
            "nom": j.nom, "titre": j.titre, "cadence": j.cadence,
            "cron_utc": j.cron_utc, "heure_reunion": j.heure_reunion,
            # CRON-1 lot 3 — la page Horloge lit LE REGISTRE : la raison (fr) et ce qu'il touche
            # (eau/exploitation) voyagent avec chaque job, à côté de son dernier passage.
            "raison": j.raison, "touche": j.touche, "test": j.test,
            # COCKPIT-1 (Lot B) — l'habillage humain de « L'usine ».
            "famille": j.famille, "libelle": j.libelle, "role": j.role, "lancable": j.lancable,
            "planifie": j.planifie,
            "timeout_s": j.timeout_s, "envoie_mail": j.envoie_mail, "gel": j.gel,
            "bloque": bloque, "perime": bool(perime),
            "prochaine_utc": p.isoformat() if p else None,
            "prochaine_reunion": p.astimezone(REUNION_TZ).strftime("%d/%m %H:%M") if p else None,
            "dernier": dernier,
        })
    return out


# ─────────────────────────────── le registre des jobs ───────────────────────────────
# L'implémentation de chaque job vit dans labuse.jobs_impl (importée à l'usage, pas au chargement, pour
# ne pas tirer tout l'ingest quand on ne fait que lister). Chaque callable reçoit un JobContext.

def _impl(nom: str) -> Callable[[JobContext], None]:
    def _run(ctx: JobContext) -> None:
        from . import jobs_impl
        getattr(jobs_impl, nom.replace("-", "_"))(ctx)
    return _run


def _j(nom, titre, cadence, cron_utc, heure_reunion, *, raison, touche, test,
       timeout_s=900, envoie_mail=False, besoin_db=True, planifie=True, gel=None):
    assert raison and test and touche in ("eau", "exploitation"), f"job {nom} : raison/touche/test obligatoires"
    return Job(nom, titre, cadence, cron_utc, heure_reunion, _impl(nom),
               raison=raison, touche=touche, test=test,
               timeout_s=timeout_s, envoie_mail=envoie_mail, besoin_db=besoin_db, planifie=planifie, gel=gel)


def _gel_notifs() -> str | None:
    """RADAR-FIX-2 (Lot C) — L'INTERRUPTEUR des notifications Radar (radar-cloche + digest). Gelés tant
    que LABUSE_RADAR_NOTIFS != « on » (données ON, notifications OFF). On rallume d'un seul geste au Mac
    mini. None = actif ; motif court sinon (le crontab l'émet COMMENTÉ, healthz le classe « gele »)."""
    return None if (get_settings().radar_notifs or "off").strip().lower() == "on" \
        else "notifications OFF (LABUSE_RADAR_NOTIFS=off)"


JOBS: dict[str, Job] = {j.nom: j for j in [
    # ══════════════════ L'EAU — surveillance & ingestion des sources vitrine ══════════════════
    _j("sonde-sources", "Sonde des sources amont — détecte une nouvelle version, n'ingère pas",
       "quotidien", "0 3 * * *", "07:00", touche="eau", timeout_s=1800,
       raison="L'œil sur les sources : chaque nuit, une requête HTTP sur toute source à amont interrogeable "
              "(millésime API/page, GetCapabilities daté, en-tête de fichier). Une version amont plus "
              "récente ⇒ cloche admin. N'ingère rien : la sentinelle prévient, Vic décide.",
       test="tests/test_cron1_registre.py::test_sonde_sources_couvre_le_max"),
    _j("fraicheur-nuit", "Contrôle de fraîcheur — rejoue le tableau des sources, remonte les retards",
       "quotidien", "50 3 * * *", "07:50", touche="eau", timeout_s=900,
       raison="FRAICHEUR-FIX-1 (point 7) — le contrôle PERMANENT : chaque nuit, APRÈS la sonde (dernier "
              "publié frais), rejoue le tableau des sources avec le contrôle de millésime (ingéré vs "
              "publié). Toute source qui passe « en retard » remonte chez John (onglet veille), à l'admin "
              "(cloche + mail, lien /sources) et à la page Données (instantané), avec le nom de la source "
              "et le millésime attendu ; une source rentrée dans l'ordre résout son incident. N'ingère rien.",
       test="tests/test_fraicheur_fix1_nuit.py::test_fraicheur_nuit_signale_les_retards"),
    _j("couverture-nuit", "Contrôle de couverture — chaque source sur les 24 communes, faux silences évités",
       "quotidien", "0 4 * * *", "08:00", touche="eau", timeout_s=1800,
       raison="COUVERTURE-24 lot 2 — chaque nuit, la grille de couverture (registre labuse.couverture, "
              "calculé depuis la base) est recalculée : une source attendue sur toute l'île dont une "
              "commune est vide ou anormalement faible ouvre un incident (admin + page Données) ; le job "
              "est rouge tant qu'elle l'est. Les lacunes amont (communes qui n'ont pas publié) sont "
              "comptées sans alerte. N'ingère rien.",
       test="tests/test_couverture24_lot2.py::test_couverture_nuit_signale_les_echecs"),
    _j("plu-veille-nuit", "Veille PLU/GPU — un document remplacé est détecté, Vic est alerté (aucun rechargement automatique)",
       "quotidien", "10 4 * * *", "08:10", touche="eau", timeout_s=1800,
       raison="PLU-VEILLE-FIX-1 — chaque nuit, APRÈS la sonde, on compare pour les 24 communes "
              "l'IDENTIFIANT (idurba) du document d'urbanisme servi par le Géoportail à celui "
              "RÉELLEMENT ingéré, couche par couche (zonage, prescriptions, informations, règles). "
              "Tout remplacement est vu le jour même, 1→1 compris (l'ancienne sonde lisait un COMPTE, "
              "aveugle à la révision). Une commune en décalage passe ses parcelles « À vérifier » dans "
              "l'Analyse, remonte chez John + à la page Données (ancien/nouveau document + gestes) avec "
              "rappel sous 7 j, et rappelle trimestriellement les procédures en cours. N'ingère rien.",
       test="tests/test_plu_veille_fix1.py::test_plu_veille_nuit_signale_desync"),
    _j("agents-sources", "Agents de source (veille amont par IA) — le dimanche, 1 semaine sur 2, plafonné",
       "tous les 15 j (dim)", "0 19 * * 0", "23:00 dim", touche="eau", timeout_s=3600,
       raison="Le détective : sur les sources SANS amont lisible (que la sonde ne peut pas lire), un "
              "agent IA lit la page amont et dit s'il y a du neuf (jamais une réponse sans URL "
              "réellement consultée). Un passage TOUS LES 15 JOURS (dimanche nuit, semaines ISO paires), "
              "sous PLAFOND de dépense (LABUSE_AGENT_PLAFOND_EUR, défaut 0 = ne dépense rien) qui arrête "
              "proprement et signale les sources non traitées.",
       # COCKPIT-1 (Lot C, correction B) — REMIS AU CRONTAB (dimanche, 1 semaine sur 2 via
       # semaine_agents) : sans lui, les sources illisibles par la sonde n'étaient vérifiées par
       # personne. Prod : poser LABUSE_AGENT_PLAFOND_EUR=5 (le job cède au plafond, zéro surprise).
       test="tests/test_cron1_registre.py::test_agents_sources_dimanche"),
    _j("filtres-sources", "Filtres des sources : rejoue les contrôles qualité sur les versions servies",
       "quotidien", "5 3 * * *", "07:05", touche="eau", timeout_s=1800,
       raison="Le filtre de nuit : rejoue les contrôles qualité sur les versions RÉELLEMENT servies (une "
              "table dérive : correctif, raster remplacé). 07:05, avant la sonde du circuit.",
       test="tests/test_cron1_registre.py::test_filtres_sources_repris"),
    _j("coherence-robinets", "Sonde du circuit : fuites entre robinets + eau ancienne (tampons)",
       "quotidien", "25 3 * * *", "07:25", touche="eau", timeout_s=3600,
       raison="La sonde « tout coule » : deux chemins d'un même chiffre doivent donner la même valeur ; "
              "sinon fuite (ligne rouge du Résumé). Détecte aussi l'eau ancienne (tampons). 07:25.",
       test="tests/test_cron1_registre.py::test_coherence_robinets_repris"),
    _j("ingest-bodacc", "BODACC quotidien (procédures collectives) + chaîne des dérivés légers",
       "quotidien", "40 2 * * *", "06:40", touche="eau", timeout_s=1800,
       raison="Les procédures collectives (BODACC) arrivent J+2 et nourrissent Radar/score. RECOUPEMENT "
              "tranché : QUOTIDIEN (les deux jeux l'avaient en quotidien), à 06:40 — AVANT les alertes de "
              "07:00 (l'heure du wrapper l'emporte : elle place l'ingestion avant les notifications).",
       test="tests/test_cron1_registre.py::test_recoupements_arbitres"),
    _j("ingest-sitadel", "Permis SITADEL → événements de veille foncière + golden candidat",
       "hebdo (lun)", "30 1 * * 1", "05:30 lundi", touche="eau", timeout_s=3600, envoie_mail=True,
       raison="Les permis SDES/Sitadel nourrissent la veille foncière. RECOUPEMENT tranché : HEBDOMADAIRE "
              "(PROD-URGENT-1206, avant : mensuel le 10) — le SDES publie une fois par mois à date variable "
              "(27/11/2026) ; un créneau fixe le 10 laissait jusqu'à 6 semaines de retard. Chaque lundi le "
              "job lit le millésime diffusé (Dido) et NE FAIT RIEN s'il est déjà ingéré (ni ingestion, ni "
              "mail candidat) ; le QUOTIDIEN legacy re-téléchargeait chaque jour le même jeu (gâchis).",
       test="tests/test_cron1_registre.py::test_recoupements_arbitres"),
    _j("ingest-inpi-rne", "INPI RNE — dirigeants des personnes morales foncières (outil Successions)",
       "mensuel (6)", "0 1 6 * *", "05:00 le 6", touche="eau", timeout_s=10800, envoie_mail=True,
       raison="FRAICHEUR-FIX-1 (point 3) — les dirigeants RNE (âges, fonctions) nourrissent l'outil "
              "Successions. Avant, UN SEUL batch manuel (05/07/2026) sans job NI sentinelle (FRAICHEUR-1 "
              "§3.3) : l'outil raisonnait sur des dirigeants vieux de ~4 mois. Désormais un poste MENSUEL "
              "(le 6, delta résumable par SIREN, identifiants INPI_API_* en env) rafraîchit la table "
              "pm_dirigeants ; la date servie à l'écran vient de la donnée (max ingested_at), et une "
              "sentinelle de fraîcheur (rappel de cadence) alerte si le rafraîchissement décroche.",
       test="tests/test_fraicheur_fix1_inpi.py::test_inpi_job_et_sentinelle"),
    _j("ingest-dpe", "DPE ADEME mensuel", "mensuel (12)", "0 0 12 * *", "04:00 le 12",
       touche="eau", timeout_s=3600,
       raison="Les DPE ADEME sortent en train MENSUEL (mesuré : dataUpdatedAt mensuel). RECOUPEMENT tranché : "
              "MENSUEL le 12 (wrapper) — l'HEBDO legacy (mardi) re-téléchargeait sans nouvelle donnée.",
       test="tests/test_cron1_registre.py::test_recoupements_arbitres"),
    _j("ingest-sirene", "SIRENE mensuel (refresh des concurrents géolocalisés)",
       "mensuel (7)", "0 0 7 * *", "04:00 le 7", touche="eau", timeout_s=3600,
       raison="SIRENE (établissements géolocalisés) rafraîchit les concurrents de l'étude de zone. "
              "Mensuel le 7 — cadence du producteur.",
       test="tests/test_cron1_registre.py::test_job_a_une_raison"),
    _j("sync-gpu", "Veilles foncières des clients → notifications (ne recharge pas le PLU)",
       "mensuel (15)", "0 0 15 * *", "04:00 le 15", touche="eau", timeout_s=1800, envoie_mail=True,
       raison="Évalue les veilles foncières actives des clients et crée leurs notifications. La révision "
              "d'un PLU est DÉTECTÉE par plu-veille-nuit (alerte à Vic) ; aucun job ne recharge les zones "
              "(décision Vic 07/12/2026). Mensuel le 15.",
       test="tests/test_cron1_registre.py::test_job_a_une_raison"),
    # flux-13-10 — DVF (hebdo) reste au registre : flux QUOTIDIEN-DE-NUIT côté prod (prod fait foi,
    # le Mac récupère ensuite — cf. docs/EXPLOITATION.md). `ingest-ban` a été RETIRÉ du registre le
    # 13/10 : la table `adresses` (BAN) est une source de FOND Mac→prod (copiée par sources-maj-1 /
    # Phase 3a), jamais ingérée en prod → plus de cron ni de monitoring healthz pour elle.
    _j("ingest-dvf", "DVF — recharge à la nouvelle livraison Etalab",
       "hebdo (mar)", "0 1 * * 2", "05:00 mardi", touche="eau", timeout_s=3600,
       raison="DVF (mutations) nourrit le marché (prix secteur, radar). Détection J+2 (Last-Modified) : "
              "contrôle HEBDOMADAIRE (mardi) qui ne recharge QUE si une nouvelle livraison est publiée.",
       test="tests/test_cron1_registre.py::test_job_a_une_raison"),   # dégel prod 20/10 : gel= retiré (job actif)
    # SOURCES-FIX-4 (décision Vic PAUSE-1 §3.6, 06/12/2026) — CatNat, ABF, RNB et RNIC deviennent des FLUX :
    # petites sources, la prod tourne seule, elle fait foi, le Mac les récupère. Hebdomadaires, le dimanche
    # matin (Réunion, 05:00-06:10), décalés de 20-30 min. Chacun ne fait que relancer la commande d'ingestion existante.
    _j("ingest-catnat", "CatNat — arrêtés GASPAR des 24 communes (Géorisques)",
       "hebdo (dim)", "0 1 * * 0", "05:00 dimanche", touche="eau", timeout_s=1800,
       raison="Les arrêtés CatNat paraissent au fil du JO : la fiche risques doit les montrer sous 7 jours. "
              "Réingestion paginée des 24 communes (idempotente).",
       test="tests/test_sources_fix4_jobs.py::test_jobs_flux_hebdo_au_registre"),
    _j("ingest-abf", "ABF — abords des monuments historiques (base Mérimée)",
       "hebdo (dim)", "20 1 * * 0", "05:20 dimanche", touche="eau", timeout_s=1800,
       raison="Une protection au titre des monuments historiques crée un périmètre ABF : la fiche doit le "
              "montrer sous 7 jours. Île entière, remplacée à chaque passage.",
       test="tests/test_sources_fix4_jobs.py::test_jobs_flux_hebdo_au_registre"),
    _j("ingest-rnb", "RNB — bâtiments (API RNB, 24 communes) puis rattachement BD TOPO",
       "hebdo (dim)", "40 1 * * 0", "05:40 dimanche", touche="eau", timeout_s=3600,
       raison="Le RNB publie en continu (export hebdomadaire) ; l'ID-RNB relie DPE, BAN et bâtiments. "
              "Ingestion paginée idempotente puis rattachement aux bâtiments BD TOPO servis.",
       test="tests/test_sources_fix4_jobs.py::test_jobs_flux_hebdo_au_registre"),
    _j("ingest-rnic", "RNIC — copropriétés (Anah), si une nouvelle extraction est publiée",
       "hebdo (dim)", "10 2 * * 0", "06:10 dimanche", touche="eau", timeout_s=3600,
       raison="Le registre des copropriétés est republié sans date fixe : contrôle hebdomadaire de la "
              "ressource data.gouv (Last-Modified) ; le CSV national (~450 Mo) n'est téléchargé et ingéré "
              "que s'il a changé.",
       test="tests/test_sources_fix4_jobs.py::test_rnic_ne_retelecharge_pas_un_fichier_inchange"),

    # ══════════════════ L'EXPLOITATION — faire tourner le serveur ══════════════════
    _j("backup-postgres", "Sauvegarde PostgreSQL (dump + rotation, 2 conservés)", "quotidien",
       "30 9 * * *", "13:30", touche="exploitation", timeout_s=1800, besoin_db=False,
       raison="La seule sauvegarde : sans elle, une panne disque perd toute la base. Quotidien, 2 dumps "
              "conservés (garde anti-rétrécissement OPS-NUIT-1 : un dump 30 % plus petit n'en remplace "
              "jamais un bon). RECOUPEMENT tranché : l'expression LEGACY (`30 9 * * *`) est reprise à "
              "l'identique — c'est le job réellement actif en prod ; garder l'horaire exact garantit un "
              "remplacement SANS TROU (le nouveau tourne au même instant que l'ancien ; deploy.sh pose "
              "avant de retirer le legacy).",
       test="tests/test_cron1_registre.py::test_backup_sans_trou"),
    # DISQUE-EXTERNE-1 (14/10) — la copie hors-VPS n'est PLUS un job VPS : c'est le Mac de Vic qui
    # tire le dernier dump par ssh et le range sur son disque externe (deploy/mac/backup_offsite_disque.sh,
    # agent launchd com.labuse.backup-offsite). Le VPS ne pousse plus rien (le stockage objet chiffré est
    # abandonné) ; il se contente de LIRE la date de la dernière copie externe (marqueur .copie-externe.json
    # déposé par le Mac) et d'ALERTER « branche le disque » si elle a plus de 10 j — cf. ops_alertes et le
    # récap du matin. Le job `backup-offsite` a donc été RETIRÉ du registre (et du crontab, en ciblé).
    _j("pg-maintenance", "VACUUM ANALYZE des tables chaudes", "hebdo (dim)",
       "0 0 * * 0", "04:00 dim", touche="exploitation", timeout_s=3600, besoin_db=False,
       raison="Sans VACUUM ANALYZE, le planner PostgreSQL dérive et les requêtes chaudes ralentissent. "
              "Hebdomadaire (dimanche), hors des heures d'usage.",
       test="tests/test_cron1_registre.py::test_job_a_une_raison"),
    _j("purge-runs", "Purge des vieux runs de scoring (garde servi + 2 précédents)", "hebdo (dim)",
       "30 0 * * 0", "04:30 dim", touche="exploitation", timeout_s=3600,
       raison="Sans purge, les runs de scoring s'empilent (q_v11→q_v20) et gonflent dryrun_cascade_results "
              "à 12–16 Go (cause n°1 du ménage MENAGE-1). Garde le servi + 2 précédents + les runs "
              "référencés (lignée/exceptions/démo) + les épinglés ; supprime le reste puis VACUUM ANALYZE "
              "(pas FULL : aucun verrou exclusif, sûr en prod). Hebdo (dim) après l'entretien de la base.",
       # MENAGE-1 (geste 10) — GELÉ au registre : la rétention vivait à la BASCULE (purge-runs-morts,
       # « jamais un cron »). Au registre (connu, monitoré, lançable à la main, crontab COMMENTÉ) ;
       # dégel quand Vic valide l'automatisation du DELETE.
       gel="MENAGE-1 — purge auto à valider avant dégel",
       test="tests/test_cron1_registre.py::test_purge_runs_gele_garde_servi_plus_deux"),
    _j("healthcheck", "Sonde /health locale + espace disque (2 échecs → alerte)", "15 min",
       "*/15 * * * *", "toutes les 15 min", touche="exploitation", timeout_s=120, besoin_db=False,
       raison="Dead-man local : si /health tombe ou le disque se remplit, l'admin est alerté (2 échecs). "
              "La seule alerte qui survit même quand le reste est mort.",
       test="tests/test_cron1_registre.py::test_job_a_une_raison"),
    _j("sante-endpoints", "Sonde endpoints métier (accueil/sources/fiche/radar/projets/ask) avec DB",
       "15 min", "7,37 * * * *", "toutes les 30 min", touche="exploitation", timeout_s=300,
       raison="/health sans DB ne voit pas un « écran vide » (run absent), une source vide, Radar/projets "
              "cassés. Cette sonde métier (avec DB) le voit et alerte.",
       test="tests/test_cron1_registre.py::test_job_a_une_raison"),
    _j("copilote-purge", "Copilote — purge des conversations au-delà de la rétention (défaut 7 j)",
       "quotidien", "30 23 * * *", "03:30", touche="exploitation", timeout_s=300,
       raison="Les conversations Copilote au-delà de la rétention (défaut 7 j) sont purgées : coût de "
              "stockage + minimisation des données.",
       test="tests/test_cron1_registre.py::test_job_a_une_raison"),
    # CORRECTIFS-1 E5 — maintenance quotidienne : détection d'abus + purge des sessions expirées.
    # Horaires REPRIS À L'IDENTIQUE des fichiers cron legacy (labuse-abuse 10:00 Réunion, labuse-sessions
    # 08:00 Réunion) → remplacement sans trou avant retrait des fichiers legacy (réconciliation 14/10).
    _j("abuse-scan", "Détection d'abus (usage anormal / partage de compte)", "quotidien",
       "0 6 * * *", "10:00", touche="exploitation", timeout_s=300,
       raison="Repère chaque jour les usages anormaux (extraction massive, partage de compte : IP "
              "distinctes simultanées) et les signale — jamais de blocage automatique, informatif.",
       test="tests/test_cron1_registre.py::test_job_a_une_raison"),
    _j("purge-sessions", "Purge des sessions d'authentification expirées", "quotidien",
       "0 4 * * *", "08:00", touche="exploitation", timeout_s=120,
       raison="Supprime les sessions_auth EXPIRÉES (expire_at < now) : minimisation des données et "
              "hygiène de la table de sessions. Aucune session active touchée.",
       test="tests/test_cron1_registre.py::test_job_a_une_raison"),
    # NU5-FIX-1 (C-F7) — avertissement de fin d'essai + bascule à l'échéance, INDÉPENDANTE DU LOGIN.
    _j("essai-fin-proche", "Essai — avertit à J-1 et bascule à l'échéance (sans attendre un login)",
       "quotidien", "0 5 * * *", "09:00", touche="exploitation", timeout_s=300, envoie_mail=True,
       raison="Avant NU5-FIX-1, l'essai expiré n'était détecté qu'AU LOGIN (le client qui ne revient "
              "pas ne recevait aucun mail et n'était jamais basculé). Ce job NOCTURNE (1) envoie un "
              "avertissement « votre essai se termine demain » aux essais à J-1, et (2) bascule en "
              "suspension les essais ÉCHUS, indépendamment de toute connexion. Idempotent (dédup par "
              "compte × échéance).",
       test="tests/test_cron1_registre.py::test_job_a_une_raison"),
    # NU5-FIX-1 (point 8 du mandat) — VÉRITÉ-PERMANENTE-1 (début) : les harnais des six lots de NU-5.
    _j("verite-permanente", "Vérité permanente — rejoue les harnais des 6 lots NU-5 (régression)",
       "quotidien", "0 2 * * *", "06:00", touche="exploitation", timeout_s=3600, envoie_mail=True,
       besoin_db=True,
       raison="VÉRITÉ-PERMANENTE-1 : chaque nuit, rejoue les harnais rejouables des audits NU5-A..F "
              "(outils, documents, mails, Radar, fiches communes, accessibilité) via un runner unique "
              "(scripts/verite_permanente). Un harnais sans prérequis (API/node/Brevo) est sauté avec "
              "motif ; un harnais lancé qui échoue rougit le job → incident. But : qu'une régression "
              "sur l'un des six axes devienne visible sans ré-audit manuel.",
       test="tests/test_cron1_registre.py::test_job_a_une_raison"),
    # VEILLE-2 (Lot 5) — plus d'ALERTE Radar séparée : le Radar alimente la CLOCHE (kind radar), et le
    # digest du matin (07:15) l'e-maile avec le reste. Ce job (07:05) POSE les événements Radar à la cloche
    # AVANT le digest ; il n'envoie AUCUN mail lui-même.
    _j("radar-cloche", "Radar — annonces du jour qui matchent une veille → cloche (avant le digest)",
       "quotidien", "5 3 * * *", "07:05", touche="exploitation", timeout_s=1200,
       raison="Chaque annonce du jour qui matche une veille Radar d'un client se pose à SA cloche (kind "
              "radar → l'annonce), pour que le digest du matin l'e-maile avec les parcelles suivies et les "
              "nouveautés. Idempotent (dédup compte+bien+jour). N'envoie aucun mail (le digest s'en charge).",
       test="tests/test_veille2_lot5.py::test_un_seul_mail_par_jour_trois_comptes", gel=_gel_notifs()),
    # ── RADAR-AUTO-1 (Lot C) — le cycle de vie, DÉSORMAIS PLANIFIÉ. La capture automatique (extension,
    # rythme humain) rend ces jobs utiles chaque nuit : sans eux, une annonce expirée reste « active »,
    # aucune vente DVF ne se rapproche, la cible Courrier ne se qualifie jamais (cf. RADAR-AUDIT-1 §6c).
    # Ils étaient codés+idempotents mais non branchés ; le mandat RADAR-AUTO-1 renverse ce choix.
    _j("radar-cycle", "Radar — cycle de vie quotidien (expirées / en-vente-longue / à-revérifier)",
       "quotidien", "0 0 * * *", "04:00", touche="exploitation", timeout_s=600,
       raison="Après la capture du soir : une annonce expirée côté portail passe `retiree`, > 90 j en "
              "ligne → `en_vente_longue`, > 60 j sans confirmation → `a_reverifier`. Sans ce job, le "
              "cycle fige et une annonce expirée reste « active » indéfiniment (RADAR-AUDIT-1 §6c). "
              "Idempotent, zéro réseau.",
       test="tests/test_radar_auto1.py::test_jobs_cycle_planifies"),
    _j("radar-cycle-dvf", "Radar — rapprochement DVF (bien rattaché Sourcé + vente → vendue)",
       "quotidien", "30 0 * * *", "04:30", touche="exploitation", timeout_s=900,
       raison="Un bien RATTACHÉ Sourcé dont la parcelle a une mutation DVF « Vente » dans [3;18] mois "
              "après publication passe `vendue` (+ délai, écart affiché/acté). Alimente l'entonnoir "
              "vendue → Courrier et le digest. Après l'ingestion DVF. Jamais sur une PISTE.",
       test="tests/test_radar_auto1.py::test_jobs_cycle_planifies"),
    _j("radar-cycle-mensuel", "Radar — qualification mensuelle retiree_sans_vente (cible Courrier)",
       "mensuel (1er)", "30 1 1 * *", "05:30 le 1er", touche="exploitation", timeout_s=600,
       raison="La CIBLE Courrier : un bien `retiree` rattaché, retiré depuis > 12 mois et SANS mutation "
              "DVF « Vente » depuis la publication → `retiree_sans_vente`. JAMAIS depuis un lien mort — "
              "seule l'absence de vente DVF prouvée qualifie. Sans ce job, l'entonnoir Courrier dort.",
       test="tests/test_radar_auto1.py::test_jobs_cycle_planifies"),

    # ── VEILLE-FIX-1 (lot 1) — les quatre fonctions du LEGACY du matin que le registre ne portait pas.
    # Sans elles, retirer les crons legacy éteignait la veille (suivis/secteurs/recherches) et le digest.
    # Créneau matinal du legacy (07:00 Réunion), APRÈS l'ingestion (ingest-bodacc 06:40) ; les trois
    # évaluateurs D'ABORD, le digest APRÈS (07:15) pour qu'il e-maile les événements du jour. Verrou V8a.
    _j("evaluer-suivis", "Veille — parcelles suivies (mutation/permis/BODACC/zonage SUR la parcelle)",
       "quotidien", "2 3 * * *", "07:02", touche="exploitation", timeout_s=600,
       raison="Les parcelles SUIVIES par un client doivent le prévenir quand un fait tombe SUR elles "
              "(vente, permis, procédure, zonage). Reprend le legacy du matin ; sans ce job, retirer les "
              "crons legacy éteint la veille de suivi. Zéro modèle, dédup par fait (rejeu = 0).",
       test="tests/test_veille_fix1.py::test_les_quatre_jobs_veille_existent"),
    # VEILLE-2 (Lot 4) — le job `evaluer-secteurs` est RETIRÉ : la page Veille n'a plus que PARCELLE et
    # RADAR (secteurs et recherches sauvegardées archivés, plus évalués). `detect-events` reste (bascules
    # du marché + bascule du score sur parcelle suivie), sans l'évaluation des recherches.
    _j("detect-events", "Veille — bascules du marché (diff du run servi et du précédent)",
       "quotidien", "4 3 * * *", "07:04", touche="exploitation", timeout_s=900,
       raison="Le marché voit les bascules de classement (diff du run servi et de son précédent), et une "
              "parcelle SUIVIE qui bascule prévient son suiveur. Idempotent par (kind, idu, run_from, "
              "run_to). Sans ce job, les bascules du run ne se propagent jamais.",
       test="tests/test_veille_fix1.py::test_les_quatre_jobs_veille_existent"),
    _j("digest", "Veille — DIGEST du matin (UN mail par compte : suivis + Radar + nouveautés)",
       "quotidien", "15 3 * * *", "07:15", touche="exploitation", timeout_s=900, envoie_mail=True,
       raison="TOUT ce qui change pour un compte la veille (parcelles suivies, Radar, nouveautés de l'app) "
              "part en UN digest quotidien, filtré par préférence, jamais vide, un par jour (dédup mail_queue). "
              "Passe par mail_queue. Sans événement la veille : pas de mail (dry-run si SMTP absent).",
       test="tests/test_veille_fix1.py::test_les_jobs_veille_existent", gel=_gel_notifs()),
    # VEILLE-FIX-2 (Lot D) — LE CONSOMMATEUR DE LA FILE. Toutes les 5 min, il fait partir ce qui est
    # `en_attente` (immédiats différés, dont le digest ; programmés J+3/J+10) et rejoue les `a_rejouer`
    # dont l'heure est venue (5 min → 1 h → 24 h). Sans lui, un mail programmé ne partait jamais et un
    # échec Brevo n'était jamais rejoué (VEILLE-AUDIT-2 §2.2). envoie_mail=True → dry-run si SMTP absent.
    # COCKPIT-1 (Lot C, correction A) — RESTE toutes les 5 min (mots de passe, confirmations, invitations
    # ne peuvent pas attendre un jour), mais CÈDE À LA SAUVEGARDE : s'il démarre pendant le pg_dump
    # (verrou de backup-postgres tenu), il SAUTE ce passage proprement (statut ok, ni échec ni alerte) et
    # repart 5 min plus tard, hors de la fenêtre du dump. Fin de la fausse alerte quotidienne de 13:35
    # (ECARTS.md #1) SANS ralentir les mails clients. Garde : jobs_impl._sauvegarde_en_cours.
    _j("mail-queue-consommer", "File des mails — envoie les dûs + rejoue les échecs transitoires",
       "5 min", "*/5 * * * *", "toutes les 5 min", touche="exploitation", timeout_s=300, envoie_mail=True,
       raison="La file mail_queue ne part pas toute seule : ce worker (toutes les 5 min) envoie les mails "
              "`en_attente` dûs (mot de passe, confirmation, invitation, digest différé, programmés "
              "J+3/J+10) et rejoue les `a_rejouer` (échec Brevo transitoire, backoff 5 min/1 h/24 h) ; "
              "au-delà de 3 rejeux → `echec` (ligne rouge Comptes). Idempotent, jamais d'envoi en double. "
              "CÈDE à la sauvegarde : s'il démarre pendant le pg_dump, il saute ce passage (sans échec) "
              "et repart 5 min plus tard.",
       test="tests/test_veille_fix2_lot_d.py::test_worker_envoie_et_rejoue"),
    # COMMUNE-FIX-1 — RÉINSCRIT (le pied de la fiche commune promet « rafraîchis chaque nuit » : il faut
    # que la tâche existe VRAIMENT). Précalcule le contexte des 24 communes chaque nuit → ouverture < 500 ms
    # et date de précalcul honnête. Wrapper run-job.sh + verrou flock comme les autres (crontab dérivé du registre).
    _j("fiche-commune-cache", "Fiche commune — précalcul nocturne du contexte (24 communes)",
       "quotidien", "0 23 * * *", "03:00", touche="exploitation", timeout_s=1800,
       raison="Le contexte commune coûte 20–27 s à assembler (comparateur, Radar, Filosofi spatial, "
              "PPR…). Précalculé chaque nuit dans commune_contexte_cache, la fiche ouvre en < 500 ms et "
              "affiche une VRAIE date de calcul. Chaque commune est isolée (une ratée n'arrête pas le lot). "
              "Sans ce job, le cache fige et le pied « rafraîchis chaque nuit » ment.",
       test="tests/test_commune_fix1.py::test_a4_job_cache_nocturne_enregistre"),
    # COHERENCE-FIX-1 (lot G) — le banc de cohérence tourne CHAQUE NUIT sur l'île : chaque notion,
    # tous ses lecteurs, comparés à la tolérance près. Résultat dans coherence_runs (onglet
    # « Cohérence » de la page Données) ; cloche admin au premier écart FAUX-CLIENT NOUVEAU.
    _j("coherence-banc", "Banc de cohérence nocturne — chaque notion, tous ses lecteurs (île)",
       "quotidien", "45 23 * * *", "03:45", touche="exploitation", timeout_s=7200,
       raison="COHERENCE-1 a prouvé que deux caches périmés en silence faisaient mentir 70 % des "
              "écrans concernés pendant des jours. Le banc rejoue chaque nuit les comparaisons "
              "multi-lecteurs (fiche/SQL/tuiles/outils) sur l'échantillon gelé + les 24 communes, PUIS "
              "les 25 gardes CHASSE-DONNÉES (chasse_donnees) en-process contre la prod (SOLIDITE-1 Lot 2), "
              "PUIS le banc des 1 000+ invariants GÉNÉRÉS (CHASSE-INVARIANTS-2, scripts.coherence.invariants2.banc2) "
              "— le sous-ensemble rapide `--nuit` chaque nuit (SQL île + moteur), l'intégrale `--tout` le dimanche ; "
              "un FAUX-CLIENT nouveau / une garde en écart ouvre un incident à J+1 — plus jamais des mois.",
       test="tests/verrous/test_v6b_coherence.py::test_v6b_coherence_banc"),
    _j("estimer-banc-precision", "Banc de précision « Estimer un bien » — rétro-test sans fuite, alerte régression",
       "quotidien", "30 0 * * *", "04:30", touche="exploitation", timeout_s=1800, envoie_mail=True,
       raison="ESTIMER-AUDIT-1 a mesuré l'outil « Estimer » face à de vraies ventes (maison ~29 % d'écart "
              "médian, 1 terrain sur 5 sans prix). ESTIMER-2 en fait un BANC PERMANENT : chaque nuit, "
              "200 maisons + 200 terrains + 200 appartements rejoués SANS FUITE, la fourchette et la "
              "fiabilité SERVIES sont recalibrées par commune/type (table estimer_precision_calibration), "
              "et le job ÉCHOUE (→ mail admin) si la précision se dégrade (écart médian +≥5 pts ou part "
              "sans prix +≥5 pts) vs le dernier banc vert.",
       test="tests/test_estimer2_banc.py::test_banc_precision_canary"),
    # COCKPIT-1 (Lot C, correction D) — `recap-matin` RETIRÉ du registre (Vic ne veut plus le mail récap
    # de 07:30). Mais « les ALERTES restent » : les vigies qu'il évaluait (disque, /readyz, sauvegarde,
    # copie externe, jobs en retard) via `ops_alertes.verifier_declencheurs` sont désormais ÉVALUÉES par
    # `healthcheck` (toutes les 15 min, besoin_db ouvre sa propre session) — chaque incident part par la
    # PORTE UNIQUE ops_alertes (mail Brevo + cloche, un rappel/jour, un « résolu »), SANS mail récap.
    # Le site en panne reste couvert par /health (healthcheck lève à 2 échecs → incident job-echec).
    # SOLIDITE-1 (Lot 5) — la vérité face aux sources, chaque mois : 20 parcelles au hasard (stratifiées)
    # comparées aux sources officielles EN LIGNE (cadastre IGN, Géorisques, DVF, bâtiments). Le 15 à 06:00.
    _j("verite-sources", "Vérité sources — 20 parcelles au hasard confrontées aux sources officielles en ligne",
       "mensuel (15)", "0 2 15 * *", "06:00 le 15", touche="exploitation", timeout_s=3600,
       raison="Une fois par mois, on confronte ce que LABUSE SERT aux sources officielles en ligne "
              "(cadastre IGN API Carto, GPU/Géorisques, DVF, bâtiments) sur 20 parcelles tirées au hasard "
              "et stratifiées (bizone, zone rouge, nouvelle, contenance ≠ dessin). Tout écart servi↔source "
              "ouvre un incident (parcelle + les deux valeurs). Séquentiel et espacé (quotas respectés), "
              "aucune écriture en base hors le rapport. L'œil extérieur qui ne dépend pas de nos propres caches.",
       test="tests/test_solidite1_lot5.py::test_verite_sources_au_registre"),
    # COCKPIT-1 (Lot C, correction E) — `restore-test` RETIRÉ du registre (donc du crontab VPS) : le
    # test mensuel de restauration tourne DÉJÀ hors-VPS sur le Mac (agent launchd deploy/mac/restore_test.sh,
    # DISQUE-EXTERNE-1 / AGENTS-LAUNCHD). Le poste VPS faisait doublon (et restait gelé). L'implémentation
    # `jobs_impl.restore_test` reste (exécutable à la main / testée) ; seul le JOB du registre part.
    _j("signal-instantane", "Instantané mensuel du Signal servi (fige la prédiction datée, mesurable forward)",
       "mensuel (1er)", "0 2 1 * *", "06:00 le 1er", touche="exploitation", timeout_s=1800,
       besoin_db=True,
       raison="FIX-PRIX-ET-OPPORTUNITES lot 4 — le volet E a montré que le Signal servi (P de vente 12 "
              "mois) sépare, mais que l'instantané réellement livré n'est pas jugeable tant que DVF "
              "n'a pas avancé. Chaque 1er du mois, on FIGE une copie datée du Signal servi (signal_p, "
              "niveau, bande par parcelle) dans sa seule table `signal_instantanes` — rien d'autre, aucun "
              "mail — pour la rejouer plus tard contre les ventes DVF postérieures (protocole forward).",
       test="tests/test_signal_instantane.py::test_job_signal_instantane_dans_le_registre"),

    # ── AUTONOMIE-1 — le classement se calcule la NUIT sur le SERVEUR (plus sur le Mac) ──
    # injection-nuit d'abord (01:00) : les sources de CLASSE A avancées s'injectent seules avec
    # contrôles + rollback ; les CLASSE B (structurant) sont listées pour le clic de Vic (mail).
    _j("injection-nuit", "Injection de nuit — sources de classe A (réf. faible risque), seules avec contrôles",
       "quotidien", "0 21 * * *", "01:00", touche="eau", timeout_s=3600, envoie_mail=True,
       raison="AUTONOMIE-1 (décision Vic) — les sources de RÉFÉRENCE À FAIBLE RISQUE (classe A : population, "
              "annuaire, zonages OFB/EnR, SUP, BPE, contours, périmètres protégés…) s'injectent SEULES la "
              "nuit, avec contrôles (comptes, géométries valides, couverture 974, écart sous seuil) et "
              "RETOUR ARRIÈRE automatique si un contrôle échoue. Les sources STRUCTURANTES (classe B : PLU, "
              "PPR, DVF, cadastre, LiDAR, BD TOPO, DGFiP) ne s'injectent JAMAIS seules — elles attendent le "
              "clic de Vic, demandé par mail. Cf. labuse.autonomie.classe_source.",
       test="tests/test_autonomie_registre.py::test_injection_nuit_au_registre"),
    # calcul-nuit ensuite (02:00) : s'il voit une entrée changée (injection/source), il recalcule le run,
    # contrôle AVANT de promouvoir, sinon n'alerte sans promouvoir. Fenêtre 01-05h, nice/ionice, plafond mém.
    _j("calcul-nuit", "Calcul de nuit — recalcule le classement sur le serveur (01h-05h), contrôle puis promeut",
       "quotidien", "0 22 * * *", "02:00", touche="exploitation", timeout_s=14400, envoie_mail=True,
       raison="AUTONOMIE-1 (décision Vic) — le classement ne se calcule PLUS sur le Mac mais sur le SERVEUR, "
              "la nuit (fenêtre 01h-05h Réunion, nice/ionice + plafond mémoire, abandon propre hors fenêtre). "
              "Se déclenche quand une entrée a changé (injection/source avancée) ou, sinon, au plus 1×/semaine. "
              "Produit le run, CONTRÔLE avant de promouvoir (manifeste, comptes, cohérence sur les témoins, "
              "0 copropriété ni parcelle entièrement rouge en palier actionnable, écart de paliers sous seuil) "
              "— sinon il NE PROMEUT PAS et alerte par mail. Premier run = q_v21. Deps de calcul au venv prod "
              "tracées (deploy/requirements-calcul.txt). Cf. labuse.autonomie.controler_run.",
       test="tests/test_autonomie_registre.py::test_calcul_nuit_au_registre",
       # MISE-EN-LIGNE-1 — le gel manuel du 13/11 (commentaire posé à la main dans /etc/cron.d/labuse)
       # serait PERDU à la régénération du crontab au déploiement : il est désormais DÉCLARÉ ici
       # (CRON-PROD-1). Dégel = retirer ce motif (décision Vic, après le premier classement q_v25
       # basculé et une nuit calme).
       gel="gelé 13/11/2026 (Vic) — dégel après la bascule du nouveau classement (risque OOM + "
           "abstention du banc de cohérence, cf. reports/DEPLOY-GROUPE-3.md §J)"),
    # restore-test — RÉTABLI (AUTONOMIE-1) : contrôle de restauration MENSUEL, résultat ENREGISTRÉ et
    # VISIBLE (marqueur .restore-test.json lu par la vigie + le Tableau de bord). Lisibilité côté serveur
    # toujours ; restauration réelle dans une BASE À PART quand LABUSE_RESTORE_TEST_REEL=1 + disque OK.
    _j("restore-test", "Restauration de contrôle mensuelle — base à part, résultat enregistré et visible",
       "mensuel (5)", "0 1 5 * *", "05:00 le 5", touche="exploitation", timeout_s=7200,
       raison="AUTONOMIE-1 (décision Vic) — une sauvegarde non testée n'est pas une sauvegarde. Chaque mois, "
              "on contrôle que le dernier dump est restaurable et on ENREGISTRE le résultat (.restore-test.json, "
              "visible au Tableau de bord → l'incident « jamais enregistré » se ferme de lui-même). La "
              "restauration RÉELLE se fait dans une BASE À PART du VPS (jamais la base servie) quand le disque "
              "le permet (garde 4×), sinon le contrôle de lisibilité pg_restore --list tient lieu de preuve.",
       test="tests/test_autonomie_registre.py::test_restore_test_au_registre"),

    # OPS-NUIT-1 (décision Vic) — LE RÉSUMÉ DU MATIN : un seul mail chaque matin (07:30, après la sonde
    # des verrous de 07:25 et la passe Radar de la nuit), MÊME « rien à signaler ».
    _j("resume-matin", "Résumé du matin — état d'exploitation (un mail/jour, même « rien à signaler »)",
       "quotidien", "30 3 * * *", "07:30", touche="exploitation", timeout_s=300, envoie_mail=True,
       raison="OPS-NUIT-1 (décision Vic) — UN SEUL mail chaque matin fait le point : verdict du calcul de "
              "nuit, sauvegardes (VPS + hors-VPS), Radar, verrous, cohérence, incidents ouverts (avec lien "
              "d'action) et ce qui est rentré dans l'ordre DEPUIS HIER. Part TOUS les jours, même « rien à "
              "signaler » (son absence est elle-même un signal). Remplace les mails « résolu » un-par-un "
              "(point 6a) ; sujet [URGENT] s'il y a un geste attendu, sinon [INFO].",
       test="tests/test_autonomie_registre.py::test_resume_matin_au_registre"),

    # JOHN-TAYLOR-1 — LA VEILLE DE NUIT de John (informe, n'injecte rien). Un passage IA (Haiku +
    # web_search), plafonné par le budget mensuel de John ; résultats dans l'onglet + le résumé.
    _j("john-veille", "Veille de nuit (John Taylor) — réglementaire · sources · concurrence",
       "quotidien", "0 23 * * *", "03:00", touche="exploitation", timeout_s=1800, envoie_mail=False,
       raison="JOHN-TAYLOR-1 — chaque nuit, John passe la veille sur trois axes (réglementaire "
              "Légifrance/BOFiP + PLU/SCOT/PPR 974 ; nouveaux millésimes et changements d'API des "
              "sources ; concurrence KelFoncier/Capaciti). Chaque élément porte sa source, sa date et "
              "un libellé (à intégrer / source B à valider / info / concurrence). La veille INFORME, "
              "elle n'injecte rien ; elle s'arrête proprement si le plafond mensuel de John est atteint.",
       test="tests/test_john_registre.py::test_john_veille_au_registre"),

    # ── NON REPRIS (retirés du registre par CRON-1 lot 1, avec la raison — cf. CRON-1-LOT1.md) ──
    # Radar : PAS de job. Le traitement des dépôts est déclenché au dépôt (manuel) ; une ÉCHÉANCE
    #   attendue vit en base → dépassée = tâche du Résumé (verrou G8, lot 2). Donc radar-cycle,
    #   radar-releves : retirés.
    # sources-fraicheur : le verdict de fraîcheur est calculé À LA LECTURE (etats_sources) + la sonde
    #   des sources (sonde-sources) porte la veille amont ; un job nocturne de plus faisait doublon.
    # coherence-run : le mandat ne reprend QUE filtres-sources + coherence-robinets ; la cohérence de run
    #   est couverte par ces deux + les verrous (labuse circuit verrous).
    # rapport-admin : redondant avec la Tour de contrôle (Pilotage), qui montre l'exploitation en direct.
    # regles-references / ingest-bdnb : IA à la demande / amont 974 absent — jamais en cron (inchangé).
]}

#: CRON-1 lot 1 — les jobs qui TOUCHENT L'EAU, DÉRIVÉS du registre (`touche == 'eau'`) : chacun laisse
#: une ligne au journal unifié `circuit_journal`. Plus de liste tenue à la main (une seule source).
TOUCHE_EAU = frozenset(nom for nom, j in JOBS.items() if j.touche == "eau")


# ─────────── COCKPIT-1 (Lot B) — l'habillage humain de « L'usine » ───────────
# Quatre familles (colonnes, dans ce sens) : 1 Veille des sources · 2 Livraisons quotidiennes ·
# 3 Le moteur · 4 Contrôle, clients, sécurité. Chaque poste : (famille, libellé humain, rôle en une
# phrase, lancable). `lancable=True` = « Lancer maintenant » sans risque (sonde, contrôles, livraisons,
# ménage) ; les agents IA ont leur bouton « Démarrer » dédié (coût/plafond), jamais lancable ici ;
# sauvegarde/restauration/déploiement restent des gestes à part (pas de bouton de lancement libre).
FAMILLES = {1: "Veille des sources", 2: "Livraisons quotidiennes",
            3: "Le moteur", 4: "Contrôle, clients, sécurité"}

_FAMILLE_LIBELLE_ROLE: dict[str, tuple[int, str, str, bool]] = {
    # ── 1 · Veille des sources ──
    "sonde-sources": (1, "Le veilleur de nuit",
                      "Regarde chaque nuit si les producteurs ont publié une nouvelle version. Gratuit.", True),
    "agents-sources": (1, "Les enquêteurs IA",
                       "Pour les sources que le veilleur ne sait pas lire : un agent lit la page amont. Coûte quelques centimes le passage.", False),
    "couverture-nuit": (1, "Le contrôle de couverture",
                        "Vérifie que chaque source attendue partout couvre bien les 24 communes.", True),
    "fraicheur-nuit": (1, "Le contrôle de fraîcheur",
                       "Rejoue chaque nuit le tableau des sources : compare le millésime servi au dernier "
                       "publié et remonte tout retard (John, cloche, page Données). Gratuit.", True),
    "plu-veille-nuit": (1, "La veille PLU",
                        "Compare chaque nuit, pour les 24 communes, le document d'urbanisme servi par le "
                        "Géoportail à celui ingéré, couche par couche. Un remplacement (même 1→1) passe les "
                        "parcelles « À vérifier » et remonte chez John + à la page Données. Gratuit.", True),
    # ── 2 · Livraisons quotidiennes ──
    "ingest-bodacc": (2, "Livreur BODACC", "Procédures collectives, chaque matin.", True),
    "ingest-dvf": (2, "Livreur DVF", "Ventes immobilières, à chaque nouvelle livraison.", True),
    "ingest-sitadel": (2, "Livreur Sitadel", "Permis de construire, chaque lundi s'il y a un nouveau mois.", True),
    "ingest-inpi-rne": (2, "Livreur INPI RNE",
                        "Dirigeants des sociétés foncières (outil Successions), une fois par mois.", True),
    "ingest-dpe": (2, "Livreur DPE", "Diagnostics énergie, une fois par mois.", True),
    "ingest-catnat": (2, "Livreur CatNat", "Arrêtés de catastrophe naturelle, chaque semaine.", True),
    "ingest-abf": (2, "Livreur ABF", "Abords des monuments historiques, chaque semaine.", True),
    "ingest-rnb": (2, "Livreur RNB", "Référentiel national des bâtiments, chaque semaine.", True),
    "ingest-rnic": (2, "Livreur RNIC", "Copropriétés, contrôle chaque semaine (téléchargé s'il a changé).", True),
    "ingest-sirene": (2, "Livreur SIRENE", "Entreprises géolocalisées, une fois par mois.", True),
    # SOURCES-FIX-4 (défaut 17, décision Vic 07/12/2026) : détection seule + alerte à Vic, AUCUN rechargement
    # automatique du stock des zones. La détection est `plu-veille-nuit` ; ce job n'évalue que les veilles clients.
    "sync-gpu": (2, "Veilleur GPU", "Évalue les veilles foncières des clients, une fois par mois. Ne recharge "
                 "jamais les zones PLU : un nouveau document est détecté par la veille PLU, qui alerte Vic.", True),
    "injection-nuit": (2, "L'injection de nuit",
                       "Injecte seule, chaque nuit, les sources de référence à faible risque (classe A), "
                       "avec contrôles et retour arrière ; les structurantes attendent ton clic.", True),
    # ── 3 · Le moteur ──
    "fiche-commune-cache": (3, "Le précalcul des fiches commune",
                            "Prépare chaque nuit le contexte des 24 communes pour que la fiche ouvre vite.", True),
    "calcul-nuit": (3, "Le calcul de nuit",
                    "Recalcule le classement sur le serveur chaque nuit quand une entrée a changé, "
                    "contrôle tout, puis promeut — ou alerte sans promouvoir.", True),
    "signal-instantane": (3, "L'instantané du Signal",
                          "Fige une copie datée du Signal servi, une fois par mois, pour la mesurer plus tard.", True),
    # ── 4 · Contrôle, clients, sécurité ──
    "filtres-sources": (4, "Le filtre des sources",
                        "Rejoue chaque nuit les contrôles qualité sur les versions réellement servies.", True),
    "coherence-robinets": (4, "La sonde du circuit",
                           "Vérifie que deux chemins d'un même chiffre donnent bien la même valeur (fuites).", True),
    "coherence-banc": (4, "Le contrôleur de nuit",
                       "Relit chaque chiffre sur tous les écrans — zéro faux chez le client.", True),
    "estimer-banc-precision": (4, "Le banc du prix",
                               "Rejoue chaque nuit l'outil « Estimer » sur de vraies ventes (maison, "
                               "terrain, appartement), recalibre la fourchette servie et alerte si la "
                               "précision baisse.", True),
    "verite-sources": (4, "Le vérificateur mensuel",
                       "Compare 20 parcelles au hasard aux sites officiels, une fois par mois.", True),
    "restore-test": (4, "Le test de restauration",
                     "Vérifie chaque mois que le dernier dump se restaure, dans une base à part, "
                     "et enregistre le résultat (visible au Tableau de bord).", True),
    "backup-postgres": (4, "La sauvegarde",
                        "Copie complète de la base chaque jour, 2 conservées (garde anti-rétrécissement).", False),
    "resume-matin": (4, "Le résumé du matin",
                     "Un mail chaque matin : calcul de nuit, sauvegardes, Radar, verrous, cohérence, "
                     "incidents ouverts et résolus — même « rien à signaler ».", True),
    "john-veille": (1, "La veille de John",
                    "Chaque nuit, John repère les nouveautés (réglementaire, sources, concurrence) et "
                    "les affiche dans l'onglet ; il informe, n'injecte rien. Démarré par son bouton (IA, plafond).", False),
    "pg-maintenance": (4, "L'entretien de la base",
                       "Réaligne le moteur PostgreSQL chaque dimanche pour garder les requêtes rapides.", True),
    "purge-runs": (4, "La purge des vieux runs",
                   "Garde le run servi et les 2 précédents, supprime les plus anciens pour que la base n'enfle pas. Gelé tant que Vic ne l'a pas validé.", True),
    "healthcheck": (4, "La sonde de vie",
                    "Vérifie toutes les 15 min que l'app répond, le disque, la sauvegarde et les jobs en retard.", False),
    "sante-endpoints": (4, "La sonde métier",
                        "Vérifie toutes les 30 min que les écrans clés répondent avec la base.", False),
    "copilote-purge": (4, "La purge du Copilote",
                       "Efface les conversations Copilote au-delà de la rétention.", True),
    "abuse-scan": (4, "Le détecteur d'abus",
                   "Repère chaque jour les usages anormaux (partage de compte). Informatif.", True),
    "purge-sessions": (4, "Le ménage des sessions",
                       "Supprime chaque jour les sessions de connexion expirées.", True),
    "essai-fin-proche": (4, "La fin d'essai",
                         "Avertit à J-1 la fin d'essai et bascule à l'échéance (sans attendre un login).", True),
    "verite-permanente": (4, "La vérité permanente",
                          "Rejoue chaque nuit les harnais des 6 lots NU-5 (régression des 6 axes).", True),
    "mail-queue-consommer": (4, "Le courrier aux clients",
                             "Envoie les mails en attente toutes les 5 min ; cède à la sauvegarde.", True),
    "evaluer-suivis": (4, "La veille des parcelles suivies",
                       "Prévient un client quand un fait tombe sur une parcelle qu'il suit.", True),
    "detect-events": (4, "La veille du marché",
                      "Repère les bascules de classement entre le run servi et le précédent.", True),
    "digest": (4, "Le digest du matin",
               "Un mail par client avec tout ce qui a changé pour lui la veille.", False),
    "radar-cloche": (4, "Le Radar → cloche",
                     "Pose à la cloche de chaque client les annonces du jour qui matchent sa veille.", True),
    "radar-cycle": (4, "Le cycle du Radar",
                    "Fait vivre les annonces : expirées, en vente longue, à revérifier.", True),
    "radar-cycle-dvf": (4, "Le rapprochement Radar ↔ ventes",
                        "Marque « vendue » une annonce dont la parcelle a une vente DVF.", True),
    "radar-cycle-mensuel": (4, "La cible Courrier du Radar",
                            "Qualifie chaque mois les biens retirés sans vente (cible Courrier).", True),
}

# un méta-contrôle : chaque job du registre a son habillage (et réciproquement) — sinon l'assertion
# saute au chargement du module (plus jamais un poste « nu » ou une entrée morte à l'écran).
assert set(_FAMILLE_LIBELLE_ROLE) == set(JOBS), (
    "COCKPIT-1 : écart registre ↔ habillage usine — "
    f"manquants : {sorted(set(JOBS) - set(_FAMILLE_LIBELLE_ROLE))} · "
    f"en trop : {sorted(set(_FAMILLE_LIBELLE_ROLE) - set(JOBS))}")
for _nom, (_fam, _lib, _role, _lanc) in _FAMILLE_LIBELLE_ROLE.items():
    _j_obj = JOBS[_nom]
    _j_obj.famille, _j_obj.libelle, _j_obj.role, _j_obj.lancable = _fam, _lib, _role, _lanc


def selftest() -> tuple[bool, list[str]]:
    """PROD-SUITE-1 — « charger chaque job À BLANC » : refuser un déploiement où un job ne se
    CHARGERAIT pas (dépendance non livrée), SANS exécuter aucun job. Attrape la classe de panne qui
    s'est répétée trois fois (fichier/paquet qu'un job importe ou lit mais que `deploy_app.sh`
    n'envoie pas — docs/, reports/, puis `scripts`). Contrôles :
      1. `labuse.jobs_impl` s'importe (dépendances cœur partagées par les jobs) ;
      2. chaque job du registre résout son callable (`jobs_impl.<nom_>`) ;
      3. TOUT import `scripts.*` fait paresseusement dans jobs_impl est réellement importable (la
         racine du dépôt sur sys.path → attrape « No module named 'scripts' », générique et durable) ;
      4. les FICHIERS que `verite-permanente` LIT (les 6 harnais NU-5) sont présents (livrés) ;
      5. MISE-EN-LIGNE-3 — chaque MODULE TIERS SERVI (labuse.deps_servies) s'importe : un paquet
         absent du venv (la panne openpyxl : 500 au clic d'un client) REFUSE le déploiement.
    Renvoie (ok, problèmes)."""
    import importlib
    import re
    import sys
    from pathlib import Path

    problemes: list[str] = []
    racine = Path(__file__).resolve().parents[2]
    if str(racine) not in sys.path:
        sys.path.insert(0, str(racine))
    # 1. module d'implémentation
    try:
        import labuse.jobs_impl as impl
    except Exception as e:  # noqa: BLE001
        return False, [f"labuse.jobs_impl ne s'importe pas : {e!r}"]
    # 2. chaque job résout son callable
    for nom in JOBS:
        fn = nom.replace("-", "_")
        if not callable(getattr(impl, fn, None)):
            problemes.append(f"{nom} : jobs_impl.{fn} absent ou non appelable")
    # 3. imports `scripts.*` paresseux (la classe « No module named 'scripts' »)
    src = Path(impl.__file__).read_text(encoding="utf-8")
    mods = set(re.findall(r"^\s*from\s+(scripts[\w.]*)\s+import", src, re.M))
    mods |= set(re.findall(r"^\s*import\s+(scripts[\w.]*)", src, re.M))
    for m in sorted(mods):
        try:
            importlib.import_module(m)
        except Exception as e:  # noqa: BLE001
            problemes.append(f"import paresseux « {m} » échoue : {e!r}")
    # 4. fichiers lus par verite-permanente (harnais NU-5 livrés avec le code)
    try:
        import scripts.verite_permanente as vp
        for h in vp._harnais():
            # DEPLOY-GROUPE-3 — un harnais peut être en état SAUTÉ/ROUGE (lots A/B/F sans prérequis
            # d'instance au selftest : `_auth_lot` renvoie alors {skip|rouge} SANS clé `cmd`, OPS-3).
            # Le runner le gère déjà ; le selftest ne vérifie la présence du FICHIER que des harnais
            # RÉELLEMENT commandables (C/D/E ici). `.get` tolère l'absence de `cmd` (plus de KeyError).
            script = next((a for a in h.get("cmd", [])
                           if isinstance(a, str) and a.endswith((".py", ".sql", ".mjs"))), None)
            if script and not Path(script).exists():
                problemes.append(f"verite-permanente lot {h['lot']} : fichier non livré {script}")
    except Exception as e:  # noqa: BLE001
        problemes.append(f"verite-permanente : runner non chargeable : {e!r}")
    # 5. modules tiers SERVIS (MISE-EN-LIGNE-3) — un paquet absent du venv doit bloquer ICI,
    #    pas rendre un 500 au premier clic d'un client (la panne openpyxl du Bilan Excel).
    from .deps_servies import manquants
    for m in manquants():
        problemes.append(f"module tiers servi absent du venv : {m} (à installer au déploiement)")
    return (not problemes), problemes
