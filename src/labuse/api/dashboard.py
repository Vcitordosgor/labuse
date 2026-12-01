"""TOUR DE CONTRÔLE (dashboard admin) — capteurs + endpoints /admin/* (mandat DASHBOARD-V1).

D1 — CAPTEURS. L'app s'instrumente, léger et RGPD-sobre : des COMPTEURS, jamais du contenu.
  · usage_events : ouverture d'outil + heartbeat de session (temps d'usage estimé par pas de
    5 min côté client). Fire-and-forget : l'endpoint ne lève JAMAIS (un capteur qui casse une
    requête client serait pire que pas de capteur).
  · retours : bouton « Signaler » de l'app cliente (bug/idée/question + message) → table
    `retours`, statut nouveau/traité/répondu. Notif cloche admin best-effort.
  · ia_budget : la conso IA est attribuée PAR COMPTE dans ia_log (colonne compte_id, posée par
    la garde d'auth via ai.core.poser_compte — réimplémentation propre du WIP fix/ia-modele-budget,
    branche NON mergée : divergée des fichiers remaniés).
  · quota Copilote PAR LICENCE : comptes.copilote_quota_jour (NULL = défaut config 80/jour) —
    lu par la porte NL de /ia (cf. ia.quota_nl_du_compte).
  · actifs/jour : rien à écrire ici — utilisateurs.dernier_login_at (existant) + usage_events.

Tout endpoint /admin/* passe par auth.exiger_admin (403 client, 401 sans session) — le
cloisonnement EXISTANT, réutilisé, jamais un nouveau mécanisme.
"""
from __future__ import annotations

import functools
import logging
import os
import threading
import time
from datetime import datetime, timezone

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field
from sqlalchemy import text

log = logging.getLogger("labuse.dashboard")

router = APIRouter(tags=["dashboard"])

#: types de retours clients (bouton « Signaler ») — libellés courts, jamais de texte libre ici.
RETOUR_TYPES = ("bug", "idee", "question")
RETOUR_STATUTS = ("nouveau", "traite", "repondu")
#: outils/vues comptés — borne de longueur, pas de liste fermée (le front envoie sa clé d'outil ;
#: une clé inconnue reste un compteur honnête, jamais une erreur).
USAGE_KINDS = ("outil", "heartbeat")


def _col_absent(c, table: str, col: str) -> bool:
    """BOOT-VERROU-1 — lecture pure d'`information_schema` (aucun verrou de table) : vrai si la
    colonne manque. Sert à ne PAS rejouer un `ALTER … ADD COLUMN` no-op (ACCESS EXCLUSIVE) au boot."""
    return not c.execute(text("SELECT 1 FROM information_schema.columns "
                              "WHERE table_name = :t AND column_name = :c"),
                         {"t": table, "c": col}).scalar()


def ensure_tables(engine) -> None:
    """Idempotent, appelé au boot (heal résilient FIX-GB-011)."""
    with engine.begin() as c:
        c.execute(text(
            "CREATE TABLE IF NOT EXISTS usage_events ("
            " id bigserial PRIMARY KEY, ts timestamptz DEFAULT now(),"
            " compte_id integer, kind varchar(16) NOT NULL, outil varchar(48))"))
        c.execute(text("CREATE INDEX IF NOT EXISTS ix_usage_events_ts ON usage_events(ts)"))
        c.execute(text("CREATE INDEX IF NOT EXISTS ix_usage_events_compte_ts ON usage_events(compte_id, ts)"))
        c.execute(text(
            "CREATE TABLE IF NOT EXISTS retours ("
            " id serial PRIMARY KEY, ts timestamptz DEFAULT now(), compte_id integer,"
            " type varchar(12) NOT NULL, message text NOT NULL,"
            " statut varchar(12) NOT NULL DEFAULT 'nouveau', updated_at timestamptz DEFAULT now())"))
        # RETOURS-11F M11 — un retour VENU DE LA FICHE (« donnée ») porte l'IDU et la SECTION d'origine,
        # pour un lien cliquable vers la fiche dans Produit (le bandeau global reste sans contexte).
        c.execute(text("ALTER TABLE retours ADD COLUMN IF NOT EXISTS idu varchar(14)"))
        c.execute(text("ALTER TABLE retours ADD COLUMN IF NOT EXISTS section varchar(64)"))
        # COMPTE-2 (Lot 7) — CONTEXTE du « Signaler » global : page/URL/outil/navigateur/écran (l'horodatage
        # = ts). Débogue sans aller-retour : Vic voit où le client était quand il a signalé.
        for col, typ in (("url", "text"), ("page", "varchar(64)"), ("outil", "varchar(48)"),
                         ("navigateur", "varchar(200)"), ("ecran", "varchar(24)")):
            c.execute(text(f"ALTER TABLE retours ADD COLUMN IF NOT EXISTS {col} {typ}"))
        # ia_budget (D1) — attribution du coût IA au compte : colonne sur le ledger EXISTANT ia_log
        # (créé par ai.core._log_cost) ; ALTER d'abord au cas où la table précède cette colonne.
        c.execute(text(
            "CREATE TABLE IF NOT EXISTS ia_log ("
            " id serial PRIMARY KEY, ts timestamptz DEFAULT now(), kind varchar(24), model varchar(64),"
            " stub boolean, tokens_in integer, tokens_out integer, cout_eur numeric(8,5))"))
        # BOOT-VERROU-1 — garde-catalogue (recette LIENS-1 lot 0, commit 9de46f6b). `comptes` est lue
        # à CHAQUE requête authentifiée (garde d'auth) et `ia_log` à chaque appel IA : un `ADD COLUMN
        # IF NOT EXISTS` no-op prend un ACCESS EXCLUSIVE qui se met en file derrière un lecteur et gèle
        # le boot. On teste le catalogue (lecture pure) et on n'émet le DDL que si l'objet manque.
        if _col_absent(c, "ia_log", "compte_id"):
            c.execute(text("ALTER TABLE ia_log ADD COLUMN compte_id integer"))
        if c.execute(text("SELECT to_regclass('ix_ia_log_compte_ts') IS NULL")).scalar():
            c.execute(text("CREATE INDEX ix_ia_log_compte_ts ON ia_log(compte_id, ts)"))
        # quota Copilote PAR LICENCE (NULL = défaut config copilote_questions_jour_defaut)
        if _col_absent(c, "comptes", "copilote_quota_jour"):
            c.execute(text("ALTER TABLE comptes ADD COLUMN copilote_quota_jour integer"))
        # RETOURS-8 (R3) — plafond Copilote/IA en EUROS/jour PAR LICENCE (NULL = défaut config 2,00 €).
        if _col_absent(c, "comptes", "copilote_budget_eur"):
            c.execute(text("ALTER TABLE comptes ADD COLUMN copilote_budget_eur numeric(6,2)"))
        # D4 — séquence d'onboarding : statut + date d'envoi STOCKÉS par (compte, mail)
        c.execute(text(
            "CREATE TABLE IF NOT EXISTS licence_mails ("
            " compte_id integer NOT NULL, mail_key varchar(24) NOT NULL,"
            " statut varchar(12) NOT NULL DEFAULT 'envoye', sent_at timestamptz DEFAULT now(),"
            " PRIMARY KEY (compte_id, mail_key))"))
    # FLUX-1 (F2.3) — le journal des bascules de run (qui, quand, de quel run vers lequel).
    from ..bascule_flux import ensure_tables as _bascule_ens
    _bascule_ens(engine)
    # COMPTE-2 (Lot 2) — la file d'attente des mails (mail_queue).
    from ..mailfile import ensure_tables as _mailfile_ens
    _mailfile_ens(engine)


# ───────────────────────── capteurs côté CLIENT ─────────────────────────
class UsageIn(BaseModel):
    kind: str = Field(pattern="^(outil|heartbeat)$")
    outil: str | None = Field(default=None, max_length=48)


@router.post("/usage/event")
def usage_event(body: UsageIn, request: Request) -> dict:
    """Capteur d'usage — fire-and-forget : TOUJOURS {ok}, une panne de capteur ne casse jamais
    l'app cliente. RGPD-sobre : (compte, outil, ts), aucun contenu."""
    try:
        from ..db import engine
        cid = getattr(request.state, "compte_id", None)
        with engine().begin() as c:
            c.execute(text("INSERT INTO usage_events (compte_id, kind, outil) VALUES (:c, :k, :o)"),
                      {"c": cid, "k": body.kind, "o": (body.outil or None)})
    except Exception as exc:  # noqa: BLE001 — capteur best-effort, jamais bloquant
        log.debug("usage_event avalé : %s", exc)
    return {"ok": True}


class RetourIn(BaseModel):
    # RETOURS-11F M11 — quatre types (Bug / Idée / Question / Donnée). « donnee » vient de la fiche et
    # porte alors l'IDU + la section ; les trois autres viennent du bandeau global.
    type: str = Field(pattern="^(bug|idee|question|donnee)$")
    message: str = Field(min_length=3, max_length=2000)
    idu: str | None = None
    section: str | None = None
    # COMPTE-2 (Lot 7) — CONTEXTE capturé par le « Signaler » global (page/URL/outil/navigateur/écran).
    url: str | None = None
    page: str | None = None
    outil: str | None = None
    navigateur: str | None = None
    ecran: str | None = None


@router.get("/retours", include_in_schema=False)
def retours_get():
    """PARCOURS-FIX-1 (Lot 2.7) — `/retours` est l'endpoint POST du bouton « Signaler » (app cliente).
    Un humain qui tape l'URL dans son navigateur (GET) recevait un 405 « Method Not Allowed » nu
    (finding G6). On le RENVOIE PROPREMENT dans l'app (le « Signaler » y vit) plutôt qu'une erreur."""
    from fastapi.responses import RedirectResponse
    return RedirectResponse("/socle/", status_code=303)


@router.post("/retours")
def creer_retour(body: RetourIn, request: Request) -> dict:
    """Bouton « Signaler » global (app cliente) : bug/idée/question/donnée + message + CONTEXTE
    (page/URL/outil/IDU/navigateur/écran, horodatage = ts). Arrive dans Produit, compte au Pilotage,
    notifie Vic (cloche + mail à contactlabuse@gmail.com). Le retour n'est JAMAIS perdu si la notif rate."""
    from ..db import engine
    cid = getattr(request.state, "compte_id", None)
    idu = (body.idu or "").strip()[:14] or None
    section = (body.section or "").strip()[:64] or None
    ctx = {"url": (body.url or "").strip()[:2000] or None, "page": (body.page or "").strip()[:64] or None,
           "outil": (body.outil or "").strip()[:48] or None,
           "navigateur": (body.navigateur or "").strip()[:200] or None,
           "ecran": (body.ecran or "").strip()[:24] or None}
    with engine().begin() as c:
        rid = c.execute(text(
            "INSERT INTO retours (compte_id, type, message, idu, section, url, page, outil, navigateur, ecran)"
            " VALUES (:c, :t, :m, :idu, :sec, :url, :page, :outil, :nav, :ecran) RETURNING id"),
            {"c": cid, "t": body.type, "m": body.message.strip(), "idu": idu, "sec": section,
             "url": ctx["url"], "page": ctx["page"], "outil": ctx["outil"], "nav": ctx["navigateur"],
             "ecran": ctx["ecran"]}).scalar_one()
    # cloche admin best-effort (patron courrier_demande) — l'échec de la notif ne perd jamais le retour
    ctx_ligne = " · ".join(x for x in (ctx["outil"], ctx["page"], (f"parcelle {idu}" if idu else None)) if x)
    try:
        from ..db import session_scope
        from .events import creer_notification
        with session_scope() as s:
            creer_notification(s, kind="systeme", compte_id=None, source="Retour",
                               titre=f"Nouveau retour client ({body.type})",
                               detail=(body.message[:240] + (f" — {ctx_ligne}" if ctx_ligne else "")),
                               lien=(f"#idu={idu}" if idu else "/admin"),
                               dedup=f"retour:{rid}", permanent=True)
    except Exception:  # noqa: BLE001
        pass
    # COMPTE-2 (Lot 7) — mail à Vic (contactlabuse@gmail.com) : notification interne (transport SMTP,
    # jamais un template client). Best-effort : sans SMTP configuré, journalisé (rien de prétendu).
    try:
        from ..mail import send_email_async
        corps = (f"Nouveau retour client ({body.type}).\n\n{body.message.strip()}\n\n"
                 f"Contexte : {ctx_ligne or '—'}\nURL : {ctx['url'] or '—'}\n"
                 f"Navigateur : {ctx['navigateur'] or '—'} · Écran : {ctx['ecran'] or '—'}\n\n"
                 f"→ Produit : {get_settings().public_base_url or ''}/socle/#admin")
        send_email_async("contactlabuse@gmail.com", f"[LABUSE] retour client ({body.type})", corps,
                         contexte="Retour")
    except Exception:  # noqa: BLE001 — la trace mail est secondaire ; le retour est déjà enregistré
        pass
    return {"ok": True, "id": rid}


# ───────── CONNEXIONS-2 Lot 3 (KO-4) — SIGNALEMENTS (file unique, traitée au dashboard) ─────────
# Le « Signaler » de la fiche (type='fiche') ET celui du Radar (type='annonce') écrivent dans la
# MÊME table `signalements`. L'admin les VOIT et les TRAITE ici (plus de revue CLI-only).

@router.get("/admin/signalements")
def admin_signalements(request: Request, statut: str | None = None) -> dict:
    """Liste TOUS les signalements (tous comptes), fiche + annonce, du plus récent au plus ancien.
    `statut` filtre (défaut : tous). Chaque ligne : type, IDU/bien, motif, auteur, date, statut."""
    from .auth import exiger_admin
    exiger_admin(request)
    from ..db import engine
    where = " WHERE s.statut = :s" if statut else ""
    with engine().connect() as c:
        rows = [dict(r) for r in c.execute(text(
            "SELECT s.id, s.type, s.parcelle_id, s.bien_id, s.type_erreur, s.champ, s.commentaire,"
            "       s.utilisateur, s.statut, s.created_at, s.traite_at, s.compte_id,"
            "       k.nom AS compte_nom, k.plan AS compte_plan"
            "  FROM signalements s LEFT JOIN comptes k ON k.id = s.compte_id"
            f"{where} ORDER BY s.created_at DESC LIMIT 500"), {"s": statut}).mappings()]
        n_ouverts = int(c.execute(text(
            "SELECT count(*) FROM signalements WHERE statut = 'nouveau'")).scalar() or 0)
    for r in rows:
        r["created_at"] = r["created_at"].isoformat() if r["created_at"] else None
        r["traite_at"] = r["traite_at"].isoformat() if r["traite_at"] else None
        # RETOURS-11F M11 — lien cliquable vers la fiche (signalement d'erreur venu de la fiche) ;
        # `champ` porte la section. Une annonce Radar (type='annonce') n'a pas de fiche parcelle.
        r["fiche_lien"] = (f"#idu={r['parcelle_id']}" if r.get("type") == "fiche" and r.get("parcelle_id") else None)
    return {"signalements": rows, "n_ouverts": n_ouverts}


class SignalementStatutIn(BaseModel):
    statut: str = Field(pattern="^(nouveau|traite)$")


@router.post("/admin/signalements/traiter-internes")
def admin_signalements_traiter_internes(request: Request) -> dict:
    """RETOURS-8 (R13) — traite en UNE fois tous les signalements ouverts qui viennent d'un compte
    INTERNE / de TEST (comptes.plan = 'interne', ou compte_id NULL = pilote/admin/interne — rendu
    « interne » côté Produit). Rien n'est SUPPRIMÉ : tout est marqué `traite` (horodaté), de sorte que
    le compteur Pilotage retombe au nombre réel de signalements CLIENTS. Réversible (rouvrir à l'unité)."""
    from .auth import exiger_admin
    exiger_admin(request)
    from ..db import engine
    with engine().begin() as c:
        n = c.execute(text(
            "UPDATE signalements SET statut = 'traite', traite_at = now()"
            " WHERE statut = 'nouveau' AND id IN ("
            "   SELECT s.id FROM signalements s LEFT JOIN comptes k ON k.id = s.compte_id"
            "   WHERE s.compte_id IS NULL OR k.plan = 'interne')")).rowcount
    return {"ok": True, "traites": int(n or 0)}


@router.post("/admin/signalements/{sid}/statut")
def admin_signalement_statut(sid: int, body: SignalementStatutIn, request: Request) -> dict:
    """Traite (ou rouvre) un signalement : statut nouveau ↔ traite. `traite_at` horodaté au passage."""
    from fastapi import HTTPException
    from .auth import exiger_admin
    exiger_admin(request)
    from ..db import engine
    with engine().begin() as c:
        n = c.execute(text(
            "UPDATE signalements SET statut = (:st)::varchar,"
            "       traite_at = CASE WHEN (:st)::varchar = 'traite' THEN now() ELSE NULL END"
            " WHERE id = :i"), {"st": body.statut, "i": sid}).rowcount
    if not n:
        raise HTTPException(404, "Signalement introuvable.")
    return {"ok": True, "id": sid, "statut": body.statut}


# ───────────────────────── D2 — STRIPE (lecture seule) ─────────────────────────
@router.get("/admin/stripe")
def admin_stripe(request: Request, force: bool = False) -> dict:
    """Vue Stripe du dashboard (MRR, abonnements, statuts, CA/mois, rapprochement) — clé
    RESTREINTE lecture, cache 5 min, mode « non configuré » propre. Admin seulement (403 client)."""
    from .auth import exiger_admin
    exiger_admin(request)
    # VITESSE-3 (NU-F-005) — défaut NON bloquant (dernier cache daté + rafraîchissement de fond) ;
    # `force=true` = geste admin explicite « rafraîchir maintenant » (bloque le temps du fetch).
    from ..stripe_lecture import apercu, apercu_affichage
    return apercu(force=True) if force else apercu_affichage()


# ───────────────────────── D3 — PILOTAGE ─────────────────────────
def _age_backup() -> dict:
    """Âge + taille du dernier dump (GB-054 · RETOURS-8 R10). La tuile lit le MÊME endroit ET les
    MÊMES motifs que les DEUX voies de sauvegarde : le cron `backup-postgres` (`labuse-*.sql.gz`,
    jobs_impl) ET la CLI `backup-db` (`*.dump`, format custom). L'ancien glob `*.dump` SEUL ne voyait
    jamais les dumps du cron → « aucun » à tort alors qu'un backup existait.
    ambre ≥ 2 j · rouge ≥ 7 j · « absent » si le répertoire existe mais est vide · « non configuré »
    si le répertoire n'existe pas (LABUSE_BACKUP_DIR non renseigné en local).

    DASHBOARD-FIX-1 (point 2) — en PROD le dump vit dans LABUSE_BACKUP_DIR (/var/backups/labuse),
    créé et alimenté par le cron `backup-postgres` (quotidien 13:30) et `deploy/scripts/backup_postgres.sh`
    (rotation 7 + hebdo 4 sem.). Sur le POSTE LOCAL ce chemin VPS n'existe pas : au lieu de crier
    « non configuré » à tort, la tuile pointe le MIROIR LOCAL `~/labuse-backups` qu'alimente
    `pull_backups.sh` (portée = local) — « local : voir ~/labuse-backups »."""
    import glob
    import os
    import time as _t
    from .. import config
    rep = config.get_settings().backup_dir

    def _mesurer(dossier: str, portee: str) -> dict | None:
        dumps = (glob.glob(os.path.join(dossier, "labuse-*.sql.gz"))
                 + glob.glob(os.path.join(dossier, "*.dump")))
        if not dumps:
            return None
        recent = max(dumps, key=os.path.getmtime)
        mtime = os.path.getmtime(recent)
        age_j = (_t.time() - mtime) / 86400
        # en prod : fraîcheur (ambre/rouge). En local : jamais une alerte (poste de travail),
        # l'état « local » est neutre — la tuile affiche l'âge pour information, pas pour alerter.
        etat = ("local" if portee == "local"
                else "rouge" if age_j >= 7 else "ambre" if age_j >= 2 else "ok")
        return {"etat": etat, "portee": portee, "chemin": dossier, "age_jours": round(age_j, 1),
                "mtime": datetime.fromtimestamp(mtime, tz=timezone.utc).isoformat(),
                "fichier": os.path.basename(recent), "taille_mo": round(os.path.getsize(recent) / 1e6, 1)}

    try:
        # 1) le répertoire de PROD (LABUSE_BACKUP_DIR / /var/backups/labuse) : la vérité VPS.
        if rep and os.path.isdir(rep):
            m = _mesurer(rep, "prod")
            return m or {"etat": "absent", "portee": "prod", "chemin": rep, "age_jours": None}
        # 2) hors VPS, le répertoire de prod n'existe pas : on regarde le MIROIR LOCAL
        #    (~/labuse-backups, alimenté par pull_backups.sh). La tuile dit « local : voir
        #    ~/labuse-backups » — jamais « non configuré » à tort sur le poste de Vic.
        local = os.path.expanduser("~/labuse-backups")
        if os.path.isdir(local):
            return _mesurer(local, "local") or {"etat": "local", "portee": "local",
                                                 "chemin": local, "age_jours": None}
        # 3) ni prod ni miroir local : rien à montrer (poste neuf jamais synchronisé).
        return {"etat": "non_configure", "chemin": rep, "age_jours": None}
    except Exception:  # noqa: BLE001 — la tuile dit « absent », jamais un 500
        return {"etat": "absent", "chemin": rep, "age_jours": None}


def _horloge() -> dict:
    """DASHBOARD-2 (Lot 1) — LED rail « Horloge » : jobs posés / attendus. `attendus` = tous les jobs
    du registre `labuse.jobs.JOBS` ; `posés` = ceux qui ont DÉJÀ tourné ici (fichier d'état présent
    avec une fin). Un écart (posés < attendus) est « ce qui cloche » sur ce serveur — le wrapper des
    crons pas encore déployé. Lecture seule (fichiers d'état), jamais de sonde coûteuse."""
    try:
        from .. import jobs as _jobs
        attendus = len(_jobs.JOBS)
        poses = sum(1 for nom in _jobs.JOBS if (_jobs.lire_etat(nom) or {}).get("fin"))
        return {"poses": poses, "attendus": attendus}
    except Exception:  # noqa: BLE001 — la LED dit « — », jamais un 500
        return {"poses": None, "attendus": None}


def _verrous() -> dict:
    """DASHBOARD-2 (Lot 1) — LED rail « Verrous » : n / 24. Les verrous de cohérence du Circuit
    (`circuit_verrous.VERROUS`) ; `ok` = le total moins les cassés au DERNIER passage journalisé
    (`synthese_pour_page`, coût page — jamais rejoué ici). Jamais joué → ok = None (« — »).

    DASHBOARD-FIX-1 (point 4) — la LED DATE ce qu'elle montre (`dernier_ts`) et signale « à rejouer »
    (`a_rejouer`) quand une BASCULE a eu lieu DEPUIS le dernier passage des verrous : l'état affiché
    reflète alors un run antérieur (la bascule ne rejoue pas les verrous), Vic doit relancer
    « labuse circuit verrous ». Fini le « 21/24 rouge sans date » d'un contrôle pré-correctif."""
    try:
        from .. import bascule_flux as _bf, circuit_verrous as _cv
        from ..db import session_scope as _ss
        sur = len(_cv.VERROUS)
        with _ss() as _s:
            synth = _cv.synthese_pour_page(_s)
            try:
                derniere_bascule = _bf.derniere_bascule(_s)
            except Exception:  # noqa: BLE001 — pas de journal de bascule : pas de « à rejouer »
                derniere_bascule = None
        dernier_ts = synth.get("dernier_ts")
        # « à rejouer » : une bascule plus récente que le dernier passage des verrous (ou des verrous
        # jamais joués alors qu'une bascule existe) → l'état des verrous précède le run servi.
        a_rejouer = False
        b_ts = (derniere_bascule or {}).get("ts")
        if b_ts:
            a_rejouer = (dernier_ts is None) or (_apres(b_ts, dernier_ts))
        if synth.get("jamais_joues"):
            return {"ok": None, "sur": sur, "dernier_ts": None, "a_rejouer": a_rejouer}
        return {"ok": sur - len(synth.get("casses") or []), "sur": sur,
                "dernier_ts": dernier_ts, "a_rejouer": a_rejouer}
    except Exception:  # noqa: BLE001 — la LED dit « — », jamais un 500
        return {"ok": None, "sur": None, "dernier_ts": None, "a_rejouer": False}


def _apres(a_iso: str, b_iso: str) -> bool:
    """`a` est-il postérieur à `b` ? (deux timestamps ISO). Repli lexicographique si le parse échoue."""
    try:
        from datetime import datetime as _dt
        return _dt.fromisoformat(a_iso) > _dt.fromisoformat(b_iso)
    except Exception:  # noqa: BLE001 — formats hétérogènes : comparaison lexicographique (ISO trié = daté)
        return a_iso > b_iso


# POST-DEPLOY-1 — Pilotage À CHAUD < 1 s. Le tableau de bord ne recalcule AUCUN chiffre métier (tout
# est LU), mais il agrège ~13 requêtes/sondes → 5–7 s à froid. On mémorise le dict COMPLET quelques
# minutes et on le rafraîchit EN FOND (même doctrine que l'aperçu Stripe, VITESSE-3 F-005) : la réponse
# servie à chaud est le MÊME dict qu'un calcul frais (mêmes champs, même code, même valeurs du
# snapshot) — seulement issu de la mémoire. Pré-chauffé au boot (réchauffage worker) → le premier
# admin tape déjà chaud. SOUS PYTEST le cache est COURT-CIRCUITÉ (calcul frais à chaque appel) : les
# tests voient toujours l'état réel de leur base (aucune fuite inter-tests).
_PILOTAGE_TTL_S = 90.0
_PILOTAGE_CACHE: dict = {"ts": 0.0, "data": None}
_PILOTAGE_LOCK = threading.Lock()
_PILOTAGE_REFRESHING = threading.Event()
_log_pilotage = logging.getLogger("labuse.pilotage")


def _pilotage_rafraichir() -> dict:
    """Calcule le dict Pilotage et le pose en cache, sérialisé par verrou (une seule recompute à la
    fois ; les appels concurrents réutilisent le résultat frais plutôt que de recalculer)."""
    with _PILOTAGE_LOCK:
        data = _PILOTAGE_CACHE.get("data")
        if data is not None and (time.monotonic() - _PILOTAGE_CACHE["ts"]) < _PILOTAGE_TTL_S:
            return data   # un autre thread vient de rafraîchir pendant l'attente du verrou
        data = _pilotage_calculer()
        _PILOTAGE_CACHE["data"] = data
        _PILOTAGE_CACHE["ts"] = time.monotonic()
        return data


def _pilotage_rafraichir_en_fond() -> None:
    """Rafraîchit le cache dans un thread démon (jamais bloquant) ; au plus UN rafraîchissement en vol."""
    if _PILOTAGE_REFRESHING.is_set():
        return
    _PILOTAGE_REFRESHING.set()

    def _run() -> None:
        try:
            _pilotage_rafraichir()
        except Exception as e:  # noqa: BLE001 — best-effort, ne casse jamais
            _log_pilotage.warning("rafraîchissement Pilotage en fond impossible : %s", e)
        finally:
            _PILOTAGE_REFRESHING.clear()

    threading.Thread(target=_run, name="pilotage-refresh", daemon=True).start()


def _pilotage_servi() -> dict:
    """Sert le Pilotage à chaud : cache frais → immédiat ; périmé mais présent → dernier connu +
    rafraîchissement EN FOND ; absent (froid, avant réchauffage) → un seul calcul synchrone."""
    if os.environ.get("PYTEST_CURRENT_TEST"):
        return _pilotage_calculer()                 # tests : jamais de cache (état réel de la base)
    data = _PILOTAGE_CACHE.get("data")
    if data is not None and (time.monotonic() - _PILOTAGE_CACHE["ts"]) < _PILOTAGE_TTL_S:
        return data                                 # chaud → immédiat (< 1 s)
    if data is not None:
        _pilotage_rafraichir_en_fond()              # périmé → fond, on sert le dernier connu tout de suite
        return data
    return _pilotage_rafraichir()                   # froid → un calcul synchrone (puis chaud pour tous)


@router.get("/admin/pilotage")
def admin_pilotage(request: Request) -> dict:
    """L'état de LABUSE en cinq secondes (héros + tuiles + LED du rail). AUCUN chiffre métier
    recalculé : tout est LU (Stripe lecture, ledgers, event_log, /readyz du process).
    POST-DEPLOY-1 — servi depuis un cache daté rafraîchi en fond (chaud < 1 s, réponse identique)."""
    from .auth import exiger_admin
    exiger_admin(request)
    return _pilotage_servi()


def _pilotage_calculer() -> dict:
    """Calcul COMPLET du tableau de bord Pilotage (agrège les ~13 lectures). Indépendant de la requête
    (les chiffres sont globaux, pas par compte) → mémorisable (cf. `_pilotage_servi`)."""
    from ..db import engine
    # VITESSE-3 (NU-F-005) — Stripe hors du thread de requête (voir apercu_affichage).
    from ..stripe_lecture import apercu_affichage
    stripe = apercu_affichage()

    # CIRCUIT-2 lot 1.6 — compteurs calculés par le moteur nommé `plateforme_compteurs`
    # (ids registre n_comptes_actifs, ia_cout_eur) : ce robinet ne calcule plus, il appelle.
    from ..registre.moteurs.plateforme import comptes_actifs, conso_ia_mois
    with engine().begin() as c:
        # COMPTE-2 (Lot 3) — compteur UNIQUE de licences actives (payantes), la MÊME source que la page
        # Comptes et le rail (fin du 12 vs 9 : comptes_actifs comptait aussi essais/interne/test).
        from ..comptes import licences_actives as _licences_actives
        licences_actives = _licences_actives(c)
        _ = comptes_actifs  # (métier « comptes au statut actif » — conservé pour le registre)
        # actifs 24 h = un login OU un capteur d'usage dans les dernières 24 h (par compte)
        actifs_24h = c.execute(text(
            "SELECT COUNT(*) FROM ("
            " SELECT DISTINCT compte_id FROM usage_events"
            "  WHERE ts > now() - interval '24 hours' AND compte_id IS NOT NULL"
            " UNION"
            " SELECT DISTINCT compte_id FROM utilisateurs"
            "  WHERE dernier_login_at > now() - interval '24 hours' AND compte_id IS NOT NULL) t"
        )).scalar() or 0
        ia = conso_ia_mois(c)
        # fil admin : les événements SYSTÈME (compte NULL = feed pilote/admin, patron existant)
        fil = [dict(r) for r in c.execute(text(
            "SELECT id, ts, kind, source, titre, detail, lien FROM event_log"
            " WHERE compte_id IS NULL AND kind = 'systeme'"
            " ORDER BY ts DESC LIMIT 30")).mappings()]
        gels = [dict(r) for r in c.execute(text(
            "SELECT sujet, motif, ts FROM acces_gels WHERE actif ORDER BY ts DESC LIMIT 20")).mappings()]
        # CONNEXIONS-2 Lot 4 — KPI « courriers à déposer » : agrégat des demandes par bucket, vocabulaire
        # unique (courrier.STATUT_BUCKET). « à déposer » = ce que LABUSE doit encore déposer (statut demande).
        from .. import courrier as _courrier
        courrier_kpi = {"a_deposer": 0, "en_cours": 0, "clos": 0}
        if c.execute(text("SELECT to_regclass('courrier_demandes')")).scalar():
            rows_k = c.execute(text(
                "SELECT statut, count(*) AS n FROM courrier_demandes WHERE corps IS NOT NULL GROUP BY statut"
            )).mappings().all()
            for rk in rows_k:
                courrier_kpi[_courrier.STATUT_BUCKET.get(
                    _courrier.normaliser_statut(rk["statut"]), "en_cours")] += int(rk["n"])
            # DASHBOARD-4 (P1) — « déposables » = demandes qui PEUVENT réellement partir (MÊME logique
            # que le dépôt en bloc : corps sans gabarit, aucune opposition). C'est le chiffre de la tuile
            # (≠ a_deposer qui compte toutes les demandes) + l'ancienneté ouvrée du plus vieux (seuil 5 j).
            courrier_kpi.update(_courrier.deposables(c))
        # SCORING-3 (L5.3) — étiquettes de retour terrain POSÉES (journal, jamais agrégé par
        # compte ni par parcelle ici : des COMPTES GLOBAUX seulement). Quand le cumul dépassera
        # 200, TERRAIN-1 aura de la matière.
        etiquettes = {"semaine": 0, "total": 0}
        if c.execute(text("SELECT to_regclass('contact_etiquette_log')")).scalar():
            r_et = c.execute(text(
                "SELECT count(*) FILTER (WHERE ts > now() - interval '7 days' "
                "                        AND etiquette IS NOT NULL) AS semaine, "
                "       count(*) FILTER (WHERE etiquette IS NOT NULL) AS total "
                "FROM contact_etiquette_log")).mappings().one()
            etiquettes = {"semaine": int(r_et["semaine"]), "total": int(r_et["total"])}
        # LED rail : le run SERVI (le manifeste, la même vérité que la bascule) + date de la
        # carte. REPARATIONS-1 lot 1 — la LED lisait mvt_meta.run_label (le run des TUILES)
        # en l'étiquetant « Run servi » : avec des tuiles candidates (q_v14) elle mentait.
        from .. import runs as _runs
        run_label, carte_le = _runs.current(), None
        if c.execute(text("SELECT to_regclass('mvt_meta')")).scalar():
            row = c.execute(text(
                "SELECT value, updated_at FROM mvt_meta WHERE key = 'run_label'")).mappings().first()
            if row:
                carte_le = row["updated_at"]
                run_label = run_label or row["value"]
        # ADMIN-1 (AD5) — deux rangées de tuiles : « À faire » (ambre, un geste attendu) et « Santé »
        # (vert, traction). Tous les chiffres sont LUS d'une table existante (jamais recalculés/inventés).
        # RETOURS-8 (R1) — les deux gestes « sources » dérivent de la LISTE UNIQUE `etats_sources`
        # (même arbitre que le Catalogue et la page client) : impossible qu'ils se contredisent.
        from .. import etats_sources as _es
        _cpt_sources = _es.compteurs(_es.lister_etats(c))
        af_nouvelle_version = _cpt_sources["nouvelle_version"]
        af_manuelles_retard = _cpt_sources["a_rafraichir"]
        af_essais_24h = int(c.execute(text(
            "SELECT COUNT(*) FROM comptes WHERE statut = 'actif' AND essai_expire_at IS NOT NULL"
            " AND essai_expire_at > now() AND essai_expire_at < now() + interval '24 hours'")).scalar() or 0)
        # DASHBOARD-2 (Lot 5) — CLIENTS SEULEMENT : on JOIN comptes et on écarte le plan 'interne'
        # (et implicitement les compte_id NULL = pilote). Le même nombre est servi au Pilotage, à la
        # jauge Produit et à la file « Retours » de la page Produit (tests masqués partout).
        af_signalements = 0
        if c.execute(text("SELECT to_regclass('signalements')")).scalar():
            af_signalements = int(c.execute(text(
                "SELECT COUNT(*) FROM signalements s JOIN comptes k ON k.id = s.compte_id"
                " WHERE s.statut = 'nouveau' AND k.plan <> 'interne'")).scalar() or 0)
        # A4 — ventilation PAR TYPE des retours clients « Signaler » (bug/idée/question/donnée) encore
        # ouverts (statut nouveau), clients seulement. Lu de la table `retours`.
        retours_par_type: dict[str, int] = {}
        if c.execute(text("SELECT to_regclass('retours')")).scalar():
            retours_par_type = {r[0]: int(r[1]) for r in c.execute(text(
                "SELECT r.type, COUNT(*) FROM retours r JOIN comptes k ON k.id = r.compte_id"
                " WHERE r.statut = 'nouveau' AND k.plan <> 'interne' GROUP BY r.type"))}
        veilles_7j = 0
        if c.execute(text("SELECT to_regclass('alertes')")).scalar():
            veilles_7j = int(c.execute(text(
                "SELECT COUNT(*) FROM alertes WHERE detected_at > now() - interval '7 days'")).scalar() or 0)

    from .app import app as _app
    heal = getattr(_app.state, "schema_heal", None) or {}
    # ok None = heal jamais passé (boot sans lifespan, ex. tests) → la tuile dit « inconnu »,
    # jamais un faux rouge ni un faux vert.
    sante = {"ok": heal.get("ok"), "total": heal.get("total"),
             "en_echec": [f.get("module") for f in heal.get("failures", [])]}
    # CONNEXIONS-2 Lot 7.2 (N3) — sonde RUNTIME des endpoints métier (avec DB) : capte le cas
    # « /accueil/chiffres vivant mais écran vide » que le heal boot ne voit pas.
    from ..db import session_scope as _ss
    from . import sante as _sante
    try:
        with _ss() as _s:
            _sonde = _sante.sonde_metier(_s)
        sante["endpoints_ok"] = _sonde["ok"]
        sante["endpoints"] = _sonde["endpoints"]
    except Exception:  # noqa: BLE001 — la sonde ne casse jamais la page Pilotage
        sante["endpoints_ok"] = None
        sante["endpoints"] = []

    # FLUX-1 (F3.5) — tuile Radar : la donnée qui s'accumule (compteurs + écart demandé/acté).
    radar_tuile = None
    try:
        from ..pige import releves
        with _ss() as _s:
            radar_tuile = {"compteurs": releves.compteurs(_s), "ecart": releves.ecart_par_type(_s)}
    except Exception:  # noqa: BLE001 — la tuile Radar ne casse jamais la page Pilotage
        radar_tuile = None

    # ADMIN-1 (AD5) / CRON-1 lot 1 — garde de cohérence : on LIT le dernier état de la sonde du circuit
    # `coherence-robinets` (coherence-run retiré du registre au lot 1 ; la sonde des robinets porte la
    # cohérence). Jamais de re-sonde ici (coûteuse). Compteur absent → None (affichage sobre).
    coherence = {"ok": None, "n_surfaces": None, "verifie_le": None}
    try:
        from .. import jobs as _jobs
        etat = _jobs.lire_etat("coherence-robinets") or {}
        cpt = etat.get("compteurs") or {}
        coherence = {"ok": cpt.get("ok"), "n_surfaces": cpt.get("n_surfaces"),
                     "verifie_le": etat.get("fin") or etat.get("debut")}
    except Exception:  # noqa: BLE001 — la tuile Santé ne casse jamais la page
        pass

    # DASHBOARD-4 (P3) — « Sondes muettes en prod » : le NOMBRE de sources vitrine sans contrôle récent
    # (G8, lecture seule de source_veille), et l'état des horloges. La cause vraie d'une sonde muette est
    # qu'AUCUNE horloge n'est posée (crons pas déployés) : le Pilotage en fait UNE ligne (pas N), qui
    # renvoie à « Déployer ». Chiffre LU par le même G8 que le Circuit — jamais recompté à part.
    sondes_muettes = {"n": None}
    try:
        from .. import circuit_garanties as _cg
        with _ss() as _s:
            sondes_muettes = {"n": len(_cg.sources_sans_controle(_s, 7))}
    except Exception:  # noqa: BLE001 — la ligne dit « — », jamais un 500
        sondes_muettes = {"n": None}

    # DASHBOARD-4 (P3) — « Déployer » : avance de `main` sur la prod (git + dernier deploy connu). Rouge
    # tant que l'avance > 0. Lecture pure (deploiement.py n'écrit jamais ; deploy.sh pose le marqueur).
    from .. import deploiement as _dep
    deploi = _dep.etat()

    # DASHBOARD-2 (Lot 2) — échecs d'envoi du jour (mail_queue) pour la jauge Système. La fonction est
    # fournie par COMPTE-2 (mailfile.echecs_du_jour) : une seule source. Zéro échec = 0 (rien de plus).
    mail_echecs_jour = 0
    try:
        from .. import mailfile
        mail_echecs_jour = int(mailfile.echecs_du_jour(engine()))
    except Exception:  # noqa: BLE001 — la jauge Système ne casse jamais la page Pilotage
        mail_echecs_jour = 0

    for r in fil:
        r["ts"] = r["ts"].isoformat() if r["ts"] else None
    for g in gels:
        g["ts"] = g["ts"].isoformat() if g["ts"] else None
    return {
        "stripe": stripe,
        "radar": radar_tuile,   # FLUX-1 F3.5 — tuile « la donnée qui s'accumule »
        "licences_actives": licences_actives,
        "mail_echecs_jour": mail_echecs_jour,   # DASHBOARD-2 Lot 2 — jauge Système
        "actifs_24h": actifs_24h,
        "ia_mois": {"cout_eur": float(ia["cout"]), "appels": int(ia["appels"])},
        "backup": _age_backup(),
        # DASHBOARD-2 (Lot 1) — deux LED de rail supplémentaires : Horloge (jobs posés / attendus)
        # et Verrous (n / 16). Lues, jamais recalculées à chaud.
        "horloge": _horloge(),
        "verrous": _verrous(),
        "sante": sante,
        # CONNEXIONS-2 Lot 4 — {a_deposer, en_cours, clos} ; DASHBOARD-4 P1 — + {deposables, bloquees,
        # incomplets, plus_ancien_ouvre_j} pour la tuile « Courriers déposables » et son seuil rouge.
        "courrier": courrier_kpi,
        # DASHBOARD-4 (P3) — l'avance de la prod et les sondes muettes, LUES pour la liste « À faire ».
        "deploiement": deploi,
        "sondes_muettes": sondes_muettes,
        # SCORING-3 (L5.3) — étiquettes de retour terrain posées (7 j + cumul, seuil TERRAIN-1 : 200)
        "etiquettes_terrain": etiquettes,
        "run": {"label": run_label, "carte_le": carte_le.isoformat() if carte_le else None},
        # ADMIN-1 (AD5) — rangée « À faire » (ambre) : chaque tuile = un geste attendu, cliquable.
        # RETOURS-11 A4 — `a_faire` reste 4 compteurs ENTIERS (contrat testé) ; la ventilation par type
        # des retours « Signaler » vit à côté (clé sœur `retours_par_type`, dict), pas dans `a_faire`.
        "a_faire": {"sources_nouvelle_version": af_nouvelle_version, "essais_24h": af_essais_24h,
                    "signalements_ouverts": af_signalements, "manuelles_retard": af_manuelles_retard},
        # CIRCUIT-P7 (lot 4) — la tuile « tâches à effectuer » = le MÊME compteur que l'onglet « À
        # faire » du Circuit (lecture via circuit_taches_a_effectuer ; invariant garanti, jamais recompté).
        "taches_a_effectuer": circuit_taches_a_effectuer(),
        "retours_par_type": retours_par_type,
        # ADMIN-1 (AD5) — rangée « Santé · traction » (vert). mrr_eur = Stripe (lecture), paires = Radar
        # (relevés), veilles_7j = alertes détectées, coherence = dernier passage de la garde.
        "traction": {"mrr_eur": stripe.get("mrr_eur"), "veilles_7j": veilles_7j,
                     "coherence": coherence},
        "fil": fil,
        "gels": gels,
    }


@router.get("/admin/sante-endpoints")
def admin_sante_endpoints(request: Request) -> dict:
    """CONNEXIONS-2 Lot 7.2 (N3) — sonde des endpoints MÉTIER (avec DB), à la demande. La tuile
    « Santé » du dashboard poll ceci : dernier passage + endpoints en échec (forme et non-vacuité)."""
    from .auth import exiger_admin
    exiger_admin(request)
    from ..db import session_scope
    from . import sante
    with session_scope() as s:
        return sante.sonde_metier(s)


class DegelerIn(BaseModel):
    sujet: str = Field(min_length=1, max_length=128)


@router.post("/admin/degeler")
def admin_degeler(body: DegelerIn, request: Request) -> dict:
    """Dégel d'un sujet (gel anti-burst) depuis le fil Pilotage — même geste que la CLI
    `labuse ungel`, journalisé."""
    from .auth import exiger_admin
    exiger_admin(request)
    from ..db import engine, session_scope
    with engine().begin() as c:
        n = c.execute(text("UPDATE acces_gels SET actif = false WHERE sujet = :s AND actif"),
                      {"s": body.sujet}).rowcount
    if n:
        try:
            from .events import creer_notification
            with session_scope() as s:
                creer_notification(s, kind="systeme", compte_id=None, source="Sécurité",
                                   titre=f"Gel anti-burst levé sur {body.sujet[:64]}",
                                   detail="Dégel manuel depuis la Tour de contrôle.",
                                   dedup=f"degel:{body.sujet[:64]}")
        except Exception:  # noqa: BLE001
            pass
    return {"ok": True, "degele": bool(n)}


# ───────────────────────── D4 — LICENCES ─────────────────────────
def _rappels_onboarding(created_at, mails: dict) -> list[str]:
    """L'app RAPPELLE, Vic déclenche (mandat MAILS) : Mail 2 à J+3, Mail 3 à J+10 — en ambre
    sur la fiche tant que non envoyés. Jamais d'envoi automatique."""
    if created_at is None:
        return []
    age_j = (datetime.now(tz=timezone.utc) - created_at).total_seconds() / 86400
    rappels = []
    if age_j >= 3 and "onboarding2" not in mails:
        rappels.append("Mail 2 à envoyer (J+3 atteint)")
    if age_j >= 10 and "onboarding3" not in mails:
        rappels.append("Mail 3 à envoyer (J+10 atteint)")
    return rappels


@router.get("/admin/licences")
def admin_licences(request: Request) -> dict:
    """Une fiche par client : statut app + Stripe, onboarding (mails stockés + rappels),
    KPI (usage 7 j via heartbeats, dernière connexion, Copilote jour/quota)."""
    from .auth import exiger_admin
    exiger_admin(request)
    from .. import config
    from ..brevo import etat_configuration
    from ..db import engine
    # VITESSE-3 (NU-F-005) — Stripe hors du thread de requête (voir apercu_affichage).
    from ..stripe_lecture import apercu_affichage
    stripe = apercu_affichage()
    abos_par_cust = {a["customer_id"]: a for a in (stripe.get("abonnements") or [])}
    defaut_quota = int(config.get_settings().copilote_questions_jour_defaut)
    with engine().begin() as c:
        comptes = [dict(r) for r in c.execute(text(
            "SELECT k.id, k.nom, k.plan, k.statut, k.sieges, k.created_at, k.updated_at,"
            "       k.stripe_customer_id, k.copilote_quota_jour, k.copilote_budget_eur, k.essai_expire_at,"
            "       (SELECT u.email FROM utilisateurs u WHERE u.compte_id = k.id"
            "         ORDER BY u.id LIMIT 1) AS email,"
            "       (SELECT MAX(u.dernier_login_at) FROM utilisateurs u WHERE u.compte_id = k.id)"
            "         AS derniere_connexion"
            " FROM comptes k WHERE k.statut != 'resilie' ORDER BY k.created_at DESC")).mappings()]
        mails_rows = c.execute(text(
            "SELECT compte_id, mail_key, statut, sent_at FROM licence_mails")).mappings().all()
        usage_rows = c.execute(text(
            "SELECT compte_id, COUNT(*) AS hb FROM usage_events"
            " WHERE kind = 'heartbeat' AND ts > now() - interval '7 days'"
            "   AND compte_id IS NOT NULL GROUP BY compte_id")).mappings().all()
        nl_rows = c.execute(text(
            "SELECT sujet, n FROM usage_compteurs WHERE jour = CURRENT_DATE AND kind = 'nl'"
        )).mappings().all()
        # COMPTE-2 (Lot 3) — dépense IA du JOUR (Réunion) par compte, en EUROS (le plafond est en €,
        # pas en appels) : une seule requête groupée (pas de N+1). Sert à corriger le « 0 / 80 ».
        ia_rows = c.execute(text(
            "SELECT compte_id, COALESCE(SUM(cout_eur), 0) AS eur FROM ia_log"
            " WHERE compte_id IS NOT NULL AND (ts AT TIME ZONE 'Indian/Reunion')::date"
            "       = (now() AT TIME ZONE 'Indian/Reunion')::date GROUP BY compte_id")).mappings().all()
    ia_jour = {r["compte_id"]: float(r["eur"]) for r in ia_rows}
    _budget_defaut = float(config.get_settings().copilote_budget_eur_defaut)
    mails_par_compte: dict[int, dict] = {}
    for m in mails_rows:
        mails_par_compte.setdefault(m["compte_id"], {})[m["mail_key"]] = {
            "statut": m["statut"], "sent_at": m["sent_at"].isoformat() if m["sent_at"] else None}
    hb = {u["compte_id"]: int(u["hb"]) for u in usage_rows}
    nl = {s["sujet"]: int(s["n"]) for s in nl_rows}
    # A5 — signal de partage de compte (sessions actives + IP distinctes), par compte
    from ..comptes import sessions_actives_par_compte
    from ..db import session_scope
    with session_scope() as _s:
        partage = {p["compte_id"]: p for p in sessions_actives_par_compte(_s)}
    from ..comptes import compte_est_test, licences_actives as _licences_actives
    from .. import mailfile
    # VEILLE-FIX-2 (Lot D) — la LIGNE ROUGE : nb de mails en ÉCHEC définitif par compte (rejeux épuisés).
    mail_echecs = mailfile.echecs_par_compte(engine())
    out = []
    for k in comptes:
        mails = mails_par_compte.get(k["id"], {})
        pg = partage.get(k["id"])
        out.append({
            "id": k["id"], "nom": k["nom"], "email": k["email"], "plan": k["plan"],
            # COMPTE-2 (Lot 3) — comptes de test/interne : le front les masque derrière « N masqués ».
            "est_test": compte_est_test(k["nom"], k["email"]) or k["plan"] == "interne",
            "statut": k["statut"], "created_at": k["created_at"].isoformat() if k["created_at"] else None,
            "essai_expire_at": k["essai_expire_at"].isoformat() if k["essai_expire_at"] else None,
            "stripe": abos_par_cust.get(k["stripe_customer_id"]),
            "mails": mails,
            "mail_echecs": mail_echecs.get(k["id"], 0),   # VEILLE-FIX-2 (Lot D) — ligne rouge si > 0
            "rappels": _rappels_onboarding(k["created_at"], mails),
            # A5 — sessions simultanées : purement informatif (jamais de blocage/déconnexion)
            "partage": {"sessions": int(pg["sessions"]), "ips": int(pg["ips"] or 0),
                        "probable": bool(pg["partage_probable"])} if pg else None,
            "kpi": {
                # heartbeat = 1 balise / 5 min onglet visible → temps d'usage ESTIMÉ (dit au front)
                "usage_7j_min": hb.get(k["id"], 0) * 5,
                "derniere_connexion": k["derniere_connexion"].isoformat() if k["derniere_connexion"] else None,
                "copilote_jour": nl.get(f"c:{k['id']}", 0),
                "copilote_quota": k["copilote_quota_jour"] or defaut_quota,
                # COMPTE-2 (Lot 3) — le plafond IA est en EUROS : on sert la dépense € du jour et le
                # budget € (le front affiche « 0,42 € / 2,00 € », plus le trompeur « 0 / 80 »).
                "ia_depense_eur": round(ia_jour.get(k["id"], 0.0), 4),
                "ia_budget_eur": round(float(k["copilote_budget_eur"]) if k["copilote_budget_eur"] is not None
                                       else _budget_defaut, 2),
            },
        })
    from ..brevo import LIBELLES as _MAIL_LIBELLES
    with engine().begin() as c:
        actives = _licences_actives(c)            # compteur UNIQUE (même source que le rail/Pilotage)
    n_masques = sum(1 for l in out if l["est_test"])
    # COMPTE-3 (Lot 2) — garde sur l'URL de base des liens de mails (source unique config.base_url_probleme) :
    # le front pose un bandeau rouge si les liens ne sont pas cliquables par un client distant.
    _base = config.get_settings().public_base_url
    _avert = config.base_url_probleme()
    return {"licences": out, "stripe_configure": bool(stripe.get("configure")),
            "mail_liens": {"base_url": _base, "ok": _avert is None, "avert": _avert},
            "rapprochement": stripe.get("rapprochement"), "brevo": etat_configuration(),
            # ADMIN-1 (AD4) — libellés servis des mails (fini « Mail 1/2/3 »), source unique = brevo.LIBELLES.
            "mail_libelles": dict(_MAIL_LIBELLES),
            # COMPTE-2 (Lot 3) — compteurs SERVIS (le front n'en recompte plus) : licences actives =
            # source unique ; masques = comptes de test/interne cachés des chiffres.
            "compteurs": {"licences_actives": actives, "masques": n_masques,
                          "visibles": sum(1 for l in out if not l["est_test"])},
            "partage_seuil": int(config.get_settings().sessions_signal_seuil)}


@router.get("/admin/partage")
def admin_partage(request: Request) -> dict:
    """A5 — partage de compte OBSERVÉ : par compte, sessions actives + IP distinctes simultanées,
    et le drapeau `partage_probable` (≥ seuil). Purement informatif : Vic décide, l'app informe —
    AUCUNE déconnexion, AUCUN blocage. RGPD : n'expose que des comptes et des NOMBRES (les
    empreintes sont hachées en base, jamais servies)."""
    from .auth import exiger_admin
    exiger_admin(request)
    from .. import config
    from ..comptes import sessions_actives_par_compte
    from ..db import engine, session_scope
    with session_scope() as s:
        lignes = sessions_actives_par_compte(s)
    noms = {}
    if lignes:
        with engine().begin() as c:
            noms = {r["id"]: r["nom"] for r in c.execute(text(
                "SELECT id, nom FROM comptes WHERE id = ANY(:ids)"),
                {"ids": [x["compte_id"] for x in lignes]}).mappings()}
    for x in lignes:
        x["nom"] = noms.get(x["compte_id"])
    signales = [x for x in lignes if x["partage_probable"]]
    return {"seuil": int(config.get_settings().sessions_signal_seuil),
            "comptes": sorted(lignes, key=lambda x: (-int(x["ips"] or 0), -int(x["sessions"]))),
            "n_signales": len(signales)}


class NouveauClientIn(BaseModel):
    email: str = Field(min_length=5, max_length=200)
    nom: str | None = Field(default=None, max_length=120)


@router.post("/admin/licences/creer")
def admin_licence_creer(body: NouveauClientIn, request: Request) -> dict:
    """Parcours « nouveau client » étape 1 — le MÉCANISME OFFICIEL existant (creer_invitation :
    compte + utilisateur `invite`, token 7 j). Renvoie le lien d'invitation (envoi à la main,
    décision Vic historique conservée)."""
    from fastapi import HTTPException
    from .auth import exiger_admin
    exiger_admin(request)
    from ..comptes import creer_invitation
    from ..db import session_scope
    try:
        with session_scope() as s:
            inv = creer_invitation(s, body.email.strip(), nom=(body.nom or "").strip() or None)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return {"ok": True, **inv}


@router.post("/admin/licences/{compte_id}/lien-invitation")
def admin_licence_lien_invitation(compte_id: int, request: Request) -> dict:
    """PARCOURS-FIX-1 (Lot 2.5) — (RÉ)ÉMET le lien d'invitation d'un compte et le RENVOIE EN CLAIR,
    pour que Vic le COPIE et l'envoie à la main si le mail n'arrive pas (finding G4). Le token clair
    n'est JAMAIS stocké (seul le hash) → on en forge un neuf de 7 jours ; un éventuel ancien lien non
    utilisé expire sans effet. Ne vaut que pour un titulaire encore `invite` (jamais activé) : un
    compte déjà actif n'a pas de lien — il se connecte sur /login. `avert` = garde URL localhost."""
    from fastapi import HTTPException
    from .. import config
    from ..comptes import creer_invitation
    from ..db import engine, session_scope
    from .auth import exiger_admin
    exiger_admin(request)
    with engine().begin() as c:
        row = c.execute(text(
            "SELECT email, statut FROM utilisateurs WHERE compte_id = :c AND role = 'titulaire'"
            " ORDER BY id LIMIT 1"), {"c": compte_id}).mappings().first()
    if not row:
        raise HTTPException(404, "Compte introuvable (aucun titulaire).")
    if row["statut"] != "invite":
        raise HTTPException(409, "Ce client a déjà activé son accès — aucun lien d'invitation à donner "
                                 "(il se connecte sur /login).")
    try:
        with session_scope() as s:
            inv = creer_invitation(s, row["email"])
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return {"ok": True, "lien": inv["lien"], "email": inv["email"],
            "expire_at": inv["expire_at"], "avert": config.base_url_probleme()}


class EssaiIn(BaseModel):
    email: str = Field(min_length=5, max_length=200)
    nom: str | None = Field(default=None, max_length=120)
    heures: int | None = Field(default=None, ge=1, le=24 * 30)


@router.post("/admin/licences/creer-essai")
def admin_licence_creer_essai(body: EssaiIn, request: Request) -> dict:
    """D9 — compte d'ESSAI : même mécanisme officiel que le nouveau client (invitation), mais
    le compte est ACTIF tout de suite avec une date d'échéance (défaut 48 h, paramétrable).
    À l'échéance : bascule automatique sur la suspension (accès coupé, données conservées,
    écran « abonnement à régulariser »). Le lien d'invitation s'envoie à la main."""
    from fastapi import HTTPException
    from .. import config
    from ..comptes import creer_invitation
    from ..db import engine, session_scope
    from .auth import exiger_admin
    exiger_admin(request)
    heures = body.heures or int(config.get_settings().essai_duree_heures)
    try:
        with session_scope() as s:
            inv = creer_invitation(s, body.email.strip(), nom=(body.nom or "").strip() or None)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    with engine().begin() as c:
        expire = c.execute(text(
            "UPDATE comptes SET statut = 'actif', essai_expire_at = now() + (:h || ' hours')::interval,"
            " updated_at = now() WHERE id = :c RETURNING essai_expire_at"),
            {"h": heures, "c": inv["compte_id"]}).scalar_one()
    return {"ok": True, **inv, "essai": True, "heures": heures, "essai_expire_at": expire.isoformat()}


@router.post("/admin/licences/{compte_id}/convertir")
def admin_licence_convertir(compte_id: int, request: Request) -> dict:
    """D9 — « Convertir en abonnement » : l'échéance d'essai tombe, le compte repasse `invite`
    (jamais payé) → le mécanisme OFFICIEL de reprise de paiement prend le relais au login
    (Checkout). Données conservées."""
    from fastapi import HTTPException
    from .auth import exiger_admin
    exiger_admin(request)
    from ..db import engine
    with engine().begin() as c:
        n = c.execute(text(
            "UPDATE comptes SET essai_expire_at = NULL,"
            " statut = CASE WHEN stripe_subscription_id IS NULL THEN 'invite' ELSE statut END,"
            " updated_at = now() WHERE id = :c"), {"c": compte_id}).rowcount
    if not n:
        raise HTTPException(404, "Compte introuvable.")
    return {"ok": True, "detail": "Essai levé — le compte paiera via le parcours officiel (login → Checkout)."}


class ProlongerIn(BaseModel):
    # COMPTE-3 (Lot 1) — mêmes bornes que la création d'essai (`EssaiIn.heures`) : 1 h à 30 j.
    heures: int = Field(ge=1, le=24 * 30)


@router.post("/admin/licences/{compte_id}/prolonger")
def admin_licence_prolonger(compte_id: int, body: ProlongerIn, request: Request) -> dict:
    """COMPTE-3 (Lot 1) — PROLONGER un essai au-delà de 48 h. La modale expose une date de fin ;
    le front la convertit en `heures` (1–720, bornes de la création). L'échéance est repoussée à
    `now() + heures` et le compte repasse ACTIF (un essai expiré/suspendu redevient Actif). Trois
    preuves : `essai_expire_at` mis à jour, statut recalculé, une ligne de journal « prolongé
    jusqu'au … par Vic ». Un `heures` hors bornes est refusé en 422 par la validation du corps."""
    from fastapi import HTTPException
    from .auth import exiger_admin
    exiger_admin(request)
    from ..db import engine
    qui = getattr(request.state, "admin_email", "") or "Vic"
    with engine().begin() as c:
        # GARDE : on ne PROLONGE qu'un compte qui a DÉJÀ un essai (essai_expire_at non NULL) et non
        # résilié — jamais transformer un client payant / un invité en essai par erreur.
        row = c.execute(text(
            "UPDATE comptes SET essai_expire_at = now() + (:h || ' hours')::interval,"
            " statut = 'actif', updated_at = now()"
            " WHERE id = :c AND statut <> 'resilie' AND essai_expire_at IS NOT NULL"
            " RETURNING essai_expire_at"),
            {"h": body.heures, "c": compte_id}).mappings().first()
        if not row:
            raise HTTPException(404, "Aucun essai à prolonger (compte introuvable, résilié, ou sans essai).")
        expire = row["essai_expire_at"]
        # journal (evenements_compte) : QUI a prolongé et jusqu'à QUAND (heure Réunion).
        quand = (_fmt_reunion(expire) or "").removeprefix("le ")
        c.execute(text(
            "INSERT INTO evenements_compte (type, compte_id, detail) VALUES (:t, :c, :d)"),
            {"t": "essai_prolonge", "c": compte_id, "d": f"prolongé jusqu'au {quand} par {qui}"})
    return {"ok": True, "essai_expire_at": expire.isoformat(), "heures": body.heures,
            "detail": f"Essai prolongé jusqu'au {(_fmt_reunion(expire) or '').removeprefix('le ')}."}


def _mail_cycle_de_vie(compte_id: int, key: str, demandeur: str) -> dict | None:
    """PARCOURS-FIX-1 (Lot 2.6) — ENVOIE un mail du cycle de vie au titulaire, PAR LA FILE, au geste
    admin correspondant (suspension/rétablissement). Best-effort : un envoi qui échoue (ou le dry-run
    local) ne fait JAMAIS échouer le geste — la suspension/le rétablissement sont déjà actés en base ;
    la file garde la trace de l'état réel du mail (RV-013). Marque `licence_mails` si reçu."""
    from .. import brevo, mailfile
    from ..db import engine, session_scope
    try:
        if brevo.template(key) is None:
            return None
        with engine().begin() as c:
            row = c.execute(text(
                "SELECT k.nom, k.essai_expire_at,"
                " (SELECT u.email FROM utilisateurs u WHERE u.compte_id = k.id ORDER BY u.id LIMIT 1) AS email,"
                " (SELECT u.dernier_login_at FROM utilisateurs u WHERE u.compte_id = k.id ORDER BY u.id LIMIT 1)"
                "   AS dernier_login_at"
                " FROM comptes k WHERE k.id = :c"), {"c": compte_id}).mappings().first()
        if not row or not row["email"]:
            return None
        with session_scope() as db:
            params = _params_licence(db, key, row)
        r = mailfile.envoyer_mail(engine(), key=key, to=row["email"], params=params,
                                  compte_id=compte_id, demandeur=demandeur)
        if r.get("etat") == "recu":
            with engine().begin() as c:
                c.execute(text(
                    "INSERT INTO licence_mails (compte_id, mail_key, statut) VALUES (:c, :k, 'envoye')"
                    " ON CONFLICT (compte_id, mail_key) DO UPDATE SET statut = 'envoye', sent_at = now()"),
                    {"c": compte_id, "k": key})
        return {"etat": r.get("etat"), "mail_id": r.get("id")}
    except Exception:  # noqa: BLE001 — le mail est best-effort ; jamais casser le geste
        log.warning("mail cycle de vie « %s » non enfilé pour le compte %s", key, compte_id, exc_info=True)
        return None


class SuspendreIn(BaseModel):
    motif: str = Field(default="manuel", max_length=120)


@router.post("/admin/licences/{compte_id}/suspendre")
def admin_licence_suspendre(compte_id: int, body: SuspendreIn, request: Request) -> dict:
    """Suspension MANUELLE (mandat : jamais automatique sur un échec de carte) — flag en base,
    sessions coupées, données INTACTES, réversible. Le client voit « abonnement à régulariser »
    + lien de paiement à son prochain login (cf. branche /login). PARCOURS-FIX-1 (Lot 2.6) : le geste
    DÉCLENCHE le mail `suspension` (template 10) — avant, le statut changeait mais aucun mail ne partait."""
    from .auth import exiger_admin
    exiger_admin(request)
    from ..comptes import suspendre_compte
    from ..db import session_scope
    with session_scope() as s:
        suspendre_compte(s, compte_id, motif=f"dashboard:{body.motif}")
    qui = f"vic:{getattr(request.state, 'admin_email', '') or 'admin'}"
    mail = _mail_cycle_de_vie(compte_id, "suspension", qui)
    return {"ok": True, "statut": "suspendu", "mail": mail}


@router.post("/admin/licences/{compte_id}/retablir")
def admin_licence_retablir(compte_id: int, request: Request) -> dict:
    """PARCOURS-FIX-1 (Lot 2.6) : le rétablissement DÉCLENCHE le mail `retablissement` (template 11)."""
    from .auth import exiger_admin
    exiger_admin(request)
    from ..comptes import reactiver_compte
    from ..db import session_scope
    with session_scope() as s:
        reactiver_compte(s, compte_id, motif="dashboard:retabli")
    qui = f"vic:{getattr(request.state, 'admin_email', '') or 'admin'}"
    mail = _mail_cycle_de_vie(compte_id, "retablissement", qui)
    return {"ok": True, "statut": "actif", "mail": mail}


@router.post("/admin/licences/{compte_id}/deconnecter")
def admin_licence_deconnecter(compte_id: int, request: Request) -> dict:
    """COMPTE-2 (Lot 4) — déconnexion à distance : ferme toutes les sessions du compte (poste partagé,
    départ d'un client) SANS le suspendre. Trois preuves : sessions supprimées (n), audit
    `compte_deconnecte_distance`, chip « déconnecté » côté écran."""
    from .auth import exiger_admin
    exiger_admin(request)
    from ..comptes import deconnecter_compte
    from ..db import session_scope
    with session_scope() as s:
        n = deconnecter_compte(s, compte_id, motif=f"dashboard:{getattr(request.state, 'admin_email', 'admin')}")
    return {"ok": True, "sessions_fermees": n}


class MailIn(BaseModel):
    key: str = Field(min_length=2, max_length=24)
    # COMPTE-2 (Lot 3) — surcharges de params fournies par le geste (motif de résiliation, réponse à
    # un signalement, ancienne/nouvelle adresse…). Fusionnées PAR-DESSUS les params dérivés du compte.
    params: dict | None = None


def _fmt_reunion(dt) -> str | None:
    """Horodatage en heure Réunion (Indian/Reunion), format client français."""
    if dt is None:
        return None
    from datetime import timezone as _tz
    from zoneinfo import ZoneInfo
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=_tz.utc)
    d = dt.astimezone(ZoneInfo("Indian/Reunion"))
    return d.strftime("le %d/%m/%Y à %Hh%M (heure Réunion)")


def _prenom(nom: str | None, email: str) -> str:
    base = (nom or "").strip()
    if base and "@" not in base:
        return base.split()[0]
    return "client"


def _params_licence(db, key: str, row, override: dict | None = None) -> dict:
    """COMPTE-2 (Lot 3) — assemble les params RÉELS du compte pour le template `key`. Les variables
    propres au geste (dates, réponse) arrivent en `override`. MDP_PROVISOIRE n'est PAS fabriqué :
    l'onboarding LABUSE se fait par lien d'invitation (jamais un mot de passe envoyé) — la garde
    fail-closed de la file refusera alors l'envoi, visiblement, plutôt que d'envoyer un {{...}} brut."""
    from ..config import get_settings
    base = (get_settings().public_base_url or "https://app.labuse.immo").rstrip("/")
    email = row["email"]
    p: dict = {"PRENOM": _prenom(row.get("nom"), email), "EMAIL": email}
    if key in ("essai", "onboarding1"):
        # COMPTE-2 (décision Vic) : LIEN d'invitation (jamais un mot de passe). Pour un compte encore
        # « invite », on (re)génère un token frais → lien ; sinon (déjà actif) repli sur /login.
        lien = f"{base}/login"
        if db is not None:
            try:
                from .. import comptes as _comptes
                lien = _comptes.creer_invitation(db, email, nom=row.get("nom"))["lien"]
            except Exception:  # noqa: BLE001 — compte déjà actif / sans invite : repli login
                lien = f"{base}/login"
        p["LIEN_INVITATION"] = lien
        if key == "essai":
            p["FIN_ESSAI"] = _fmt_reunion(row.get("essai_expire_at")) or "à l'échéance de votre essai"
    elif key == "souscription":
        # FIX-NU3-2 (I-CPT-04) — `/souscrire` n'est PAS une route servie (lien mort). La vraie entrée de
        # souscription est le tunnel d'INVITATION (mot de passe → CGV → Checkout). On génère donc un lien
        # d'invitation frais ; repli sur /login si le compte est déjà actif (pas d'invite à (re)créer).
        lien = f"{base}/login"
        if db is not None:
            try:
                from .. import comptes as _comptes
                lien = _comptes.creer_invitation(db, email, nom=row.get("nom"))["lien"]
            except Exception:  # noqa: BLE001 — compte déjà actif / sans invite : repli login
                lien = f"{base}/login"
        p["LIEN_SOUSCRIPTION"] = lien
    elif key in ("relance_carte", "suspension"):
        p["LIEN_PAIEMENT"] = f"{base}/facturation"
    elif key == "onboarding2":
        p["JAMAIS_CONNECTE"] = row.get("dernier_login_at") is None
    elif key == "mdp_oublie":
        from .. import comptes as _comptes
        r = _comptes.demander_reset(db, email) if db is not None else None
        p["LIEN_RESET"] = (r or {}).get("lien") or f"{base}/reset"
        p["VALIDITE"] = "1 heure"
    elif key == "mdp_modifie":
        from datetime import datetime, timezone
        p["DATE_HEURE"] = _fmt_reunion(datetime.now(timezone.utc))
    elif key == "resiliation":
        # PARCOURS-FIX-1 (Lot 2.6) — date de fin d'accès = échéance d'essai si présente (sinon laissée
        # à l'override du caller). Jamais préfixée « le » ici (cf. normalisation ci-dessous).
        p["DATE_FIN_ACCES"] = _fmt_reunion(row.get("essai_expire_at")) or ""
    merged = {**p, **(override or {})}
    # PARCOURS-FIX-1 (Lot 2.6) — ANTI « le le » : les sujets Brevo disent déjà « …prend fin le
    # {{DATE_FIN_ACCES}} », or `_fmt_reunion` PRÉFIXE « le » → doublon « le le 12 octobre » (finding G5).
    # FIX-NU3-2 (I-CPT-03) — même garde étendue à FIN_ESSAI (le template « fin d'essai le {{FIN_ESSAI}} »
    # produisait aussi « le le »). Défense unique, idempotente, appliquée à TOUTE date préfixable.
    for _cle in ("DATE_FIN_ACCES", "FIN_ESSAI"):
        d = merged.get(_cle)
        if isinstance(d, str) and d.lower().startswith("le "):
            merged[_cle] = d[3:]
    return merged


@router.post("/admin/licences/{compte_id}/mail")
def admin_licence_mail(compte_id: int, body: MailIn, request: Request) -> dict:
    """COMPTE-2 (Lot 2/3) — envoi MANUEL d'un template au titulaire, PAR LA FILE (`mail_queue`) :
    trois preuves — une entrée dans la file (état réel), une ligne de journal qui nomme QUI (l'admin),
    l'écran qui change. JAMAIS « envoyé » par optimisme (RV-013). Non configuré / param manquant →
    l'état de la file le dit. `licence_mails` (ledger d'onboarding) n'est marqué QUE si le mail est reçu."""
    from fastapi import HTTPException
    from .auth import exiger_admin
    exiger_admin(request)
    from .. import brevo, mailfile
    from ..db import engine, session_scope
    if brevo.template(body.key) is None:
        raise HTTPException(422, f"Template inconnu « {body.key} ».")
    with engine().begin() as c:
        row = c.execute(text(
            "SELECT k.nom, k.essai_expire_at,"
            " (SELECT u.email FROM utilisateurs u WHERE u.compte_id = k.id ORDER BY u.id LIMIT 1) AS email,"
            " (SELECT u.dernier_login_at FROM utilisateurs u WHERE u.compte_id = k.id ORDER BY u.id LIMIT 1)"
            "   AS dernier_login_at"
            " FROM comptes k WHERE k.id = :c"), {"c": compte_id}).mappings().first()
    if not row or not row["email"]:
        raise HTTPException(404, "Compte introuvable ou sans utilisateur.")
    qui = f"vic:{getattr(request.state, 'admin_email', '') or 'admin'}"
    with session_scope() as db:
        params = _params_licence(db, body.key, row, body.params)
    r = mailfile.envoyer_mail(engine(), key=body.key, to=row["email"], params=params,
                              compte_id=compte_id, demandeur=qui)
    if r.get("etat") == "recu":
        with engine().begin() as c:
            c.execute(text(
                "INSERT INTO licence_mails (compte_id, mail_key, statut) VALUES (:c, :k, 'envoye')"
                " ON CONFLICT (compte_id, mail_key)"
                " DO UPDATE SET statut = 'envoye', sent_at = now()"),
                {"c": compte_id, "k": body.key})
    envoye = r.get("etat") == "recu"
    return {"ok": True, "envoye": envoye, "etat": r.get("etat"), "mail_id": r.get("id"),
            "message_id": r.get("message_id"), "raison": r.get("erreur")}


@router.get("/admin/licences/{compte_id}/mail/{key}/apercu")
def admin_licence_mail_apercu(compte_id: int, key: str, request: Request) -> dict:
    """APERÇU = rendu RÉEL du template avec les params du compte (jamais un texte codé en dur).
    Le même aperçu sert avant l'envoi (« aperçu ») et après (« voir le rendu » depuis la file)."""
    from fastapi import HTTPException
    from .auth import exiger_admin
    exiger_admin(request)
    from .. import brevo
    from ..db import engine, session_scope
    if brevo.template(key) is None:
        raise HTTPException(422, f"Template inconnu « {key} ».")
    with engine().begin() as c:
        row = c.execute(text(
            "SELECT k.nom, k.essai_expire_at,"
            " (SELECT u.email FROM utilisateurs u WHERE u.compte_id = k.id ORDER BY u.id LIMIT 1) AS email,"
            " (SELECT u.dernier_login_at FROM utilisateurs u WHERE u.compte_id = k.id ORDER BY u.id LIMIT 1)"
            "   AS dernier_login_at"
            " FROM comptes k WHERE k.id = :c"), {"c": compte_id}).mappings().first()
    if not row:
        raise HTTPException(404, "Compte introuvable.")
    # aperçu : on NE génère PAS de vrai token reset (db=None) — un lien indicatif suffit à la relecture.
    params = _params_licence(None, key, row)
    return brevo.apercu_template(key, params=params)


# ───────── COMPTE-2 · Lot 2 — la FILE mail_queue, là où l'envoi se voit ─────────
@router.get("/admin/mails")
def admin_mails(request: Request, filtre: str = "tous", compte_id: int | None = None,
                limite: int = 200) -> dict:
    """La file complète (page Courrier → Mails). filtre : en_attente | partis | echecs | tous.
    `compte_id` : la file d'un seul compte (fiche → onglet Activité)."""
    from .auth import exiger_admin
    exiger_admin(request)
    from .. import mailfile
    from ..db import engine
    return {"lignes": mailfile.lister(engine(), filtre=filtre, compte_id=compte_id, limite=limite),
            "compteurs": mailfile.compteurs(engine())}


@router.post("/admin/mails/{mail_id}/rejouer")
def admin_mail_rejouer(mail_id: int, request: Request) -> dict:
    from .auth import exiger_admin
    exiger_admin(request)
    from .. import mailfile
    from ..db import engine
    qui = f"vic:{getattr(request.state, 'admin_email', '') or 'admin'}"
    r = mailfile.rejouer(engine(), mail_id, demandeur=qui)
    return {"ok": True, "etat": r.get("etat"), "ligne": r}


@router.post("/admin/mails/{mail_id}/annuler")
def admin_mail_annuler(mail_id: int, request: Request) -> dict:
    from .auth import exiger_admin
    exiger_admin(request)
    from .. import mailfile
    from ..db import engine
    qui = f"vic:{getattr(request.state, 'admin_email', '') or 'admin'}"
    r = mailfile.annuler(engine(), mail_id, demandeur=qui)
    return {"ok": True, "etat": r.get("etat"), "ligne": r}


# ───────────────────────── D5 — IA (section mauve) ─────────────────────────
@router.get("/admin/ia")
def admin_ia(request: Request) -> dict:
    """Conso IA lue du ledger ia_log (D1) : mois courant, coût moyen/question, 30 jours de
    barres, ventilation par licence, projection fin de mois AU RYTHME DES 7 DERNIERS JOURS.
    Le solde Anthropic n'est PAS exposé par l'API : conso trackée localement (note honnête)."""
    from .auth import exiger_admin
    exiger_admin(request)
    from .. import config
    from ..db import engine
    # CIRCUIT-2 lot 1.6 — le ledger ia_log est lu par le moteur nommé `plateforme_compteurs`
    # (id registre ia_cout_eur) : ce robinet ne calcule plus, il appelle.
    from ..registre.moteurs.plateforme import conso_ia_30j, conso_ia_mois
    with engine().begin() as c:
        mois = conso_ia_mois(c)
        _c30 = conso_ia_30j(c)
        par_licence, cout_7j = _c30["par_licence"], _c30["cout_7j"]
        quotas = [dict(r) for r in c.execute(text(
            "SELECT id, nom, plan, copilote_quota_jour, copilote_budget_eur FROM comptes"
            " WHERE statut NOT IN ('resilie') ORDER BY created_at DESC")).mappings()]
    import calendar
    from ..tz import today_reunion   # FIX-ORFEVRE-1 pt 3 (ORF-17) — projection du mois au jour Réunion
    today = today_reunion()
    jours_restants = calendar.monthrange(today.year, today.month)[1] - today.day
    projection = float(mois["cout"]) + (cout_7j / 7.0) * jours_restants
    appels = int(mois["appels"])
    # CORRECTIFS-1 B2 — mois / projection / coût moyen PAR BLOC (interne vs clients), jamais mélangés.
    _blocs_mois = mois.get("blocs") or {"interne": {"cout": 0.0, "appels": 0},
                                        "clients": {"cout": 0.0, "appels": 0}}
    _c7b = _c30.get("cout_7j_bloc") or {"interne": 0.0, "clients": 0.0}

    def _bloc_metrics(b: str) -> dict:
        cm = _blocs_mois[b]
        proj = float(cm["cout"]) + (float(_c7b.get(b, 0.0)) / 7.0) * jours_restants
        moy = (float(cm["cout"]) / cm["appels"]) if cm["appels"] else None
        return {"cout_eur": round(float(cm["cout"]), 4), "appels": int(cm["appels"]),
                "projection_fin_mois_eur": round(proj, 2),
                "cout_moyen_eur": (round(moy, 5) if moy is not None else None)}

    blocs = {"interne": _bloc_metrics("interne"), "clients": _bloc_metrics("clients")}
    # DASHBOARD-2 (Lot 6) — UNE SEULE formule pour « ≈ N questions » : budget € ÷ coût moyen d'UNE
    # question (le MÊME `cout_unitaire` que le repère « coût moyen / question »). Fini l'incohérence
    # « 2 € ≈ 335 questions » (qui venait d'un coût moyen PAR COMPTE) vs « 0,008 € » affiché (= 250).
    cout_unitaire = (float(mois["cout"]) / appels) if appels else float(
        config.get_settings().copilote_cout_moyen_defaut)
    _budget_defaut = float(config.get_settings().copilote_budget_eur_defaut)
    for q in quotas:
        b = float(q["copilote_budget_eur"]) if q["copilote_budget_eur"] is not None else _budget_defaut
        q["budget_eur"] = round(b, 2)
        q["depense_eur"] = round(depense_eur_aujourdhui(int(q["id"])), 4)
        q["equiv_questions"] = int(round(b / cout_unitaire)) if cout_unitaire > 0 else None
        q["appels_aujourdhui"] = consomme_copilote_aujourdhui(int(q["id"]))
    for r in par_licence:
        r["cout"] = float(r["cout"])
    # RETOURS-7 Z7 — TABLEAU « surface → modèle » : quel modèle sert chaque usage IA, LU depuis la
    # config (registre ai_models.SURFACES + override env résolu), jamais un nom en dur. C'est la même
    # source que celle réellement appelée (model_for), donc ce tableau EST la vérité servie.
    from .. import ai_models
    surfaces = ai_models.surfaces_table()
    return {
        "mois": {"cout_eur": float(mois["cout"]), "appels": appels,
                 "cout_moyen_question": (float(mois["cout"]) / appels) if appels else None},
        "cout_unitaire_question_eur": round(cout_unitaire, 5),
        "projection_fin_mois_eur": round(projection, 2),
        # CORRECTIFS-1 B2 — deux blocs DISJOINTS (interne = fonctionnement LABUSE ; clients).
        "blocs": blocs,
        "par_licence": par_licence,
        # RETOURS-8 (R3) — le plafond par défaut est en EUROS/jour (défaut config), éditable par licence.
        "budget_defaut_eur": round(float(config.get_settings().copilote_budget_eur_defaut), 2),
        "quotas": quotas,
        "modeles_par_surface": surfaces,
    }


class QuotaIn(BaseModel):
    # RETOURS-8 (R3) — le plafond s'édite désormais en EUROS/jour (0,50 · 1 · 2 · 5 ou libre). null =
    # retour au défaut config. `quota` (appels) reste ACCEPTÉ pour rétro-compatibilité d'un vieux front.
    budget_eur: float | None = Field(default=None, ge=0.0, le=1_000.0)
    quota: int | None = Field(default=None, ge=1, le=10_000)


@router.post("/admin/licences/{compte_id}/quota")
def admin_licence_quota(compte_id: int, body: QuotaIn, request: Request) -> dict:
    """RETOURS-8 (R3) — édite le plafond Copilote/IA de LA licence, en EUROS/jour (`budget_eur`),
    null = retour au défaut config. /ia, /api/copilote-v2/ask ET les missions lourdes le lisent tous
    à la requête suivante (garde unique `etat_plafond_ia`) — l'édition agit sur les trois surfaces."""
    from fastapi import HTTPException
    from .auth import exiger_admin
    exiger_admin(request)
    from ..db import engine
    with engine().begin() as c:
        n = c.execute(text(
            "UPDATE comptes SET copilote_budget_eur = :b, updated_at = now() WHERE id = :c"),
            {"b": body.budget_eur, "c": compte_id}).rowcount
    if not n:
        raise HTTPException(404, "Compte introuvable.")
    return {"ok": True, "budget_eur": body.budget_eur}


# ───────────────────────── D6 — SOURCES ─────────────────────────
#: cadence normalisée → délai (jours, marge comprise) au-delà duquel « À mettre à jour ».
#: None = pas d'échéance calculable (pluriannuelle : le millésime amont bouge rarement).
CADENCES: dict[str, int | None] = {
    "hebdomadaire": 10, "mensuelle": 40, "trimestrielle": 100,
    "semestrielle": 200, "annuelle": 400, "pluriannuelle": None, "continue": 10,
}


def _cadence_normalisee(v: str | None) -> str | None:
    if not v:
        return None
    v = v.strip().lower()
    for k in CADENCES:
        if v.startswith(k[:6]):     # 'mensuel'/'mensuelle', 'semestriel(le)'… → clé canonique
            return k
    return None


@functools.lru_cache(maxsize=1)
def _commandes_ingestion() -> list[dict]:
    # PERF (SOURCES-3b) : sources_ingestion.yaml est un config STATIQUE ; il était reparsé à CHAQUE
    # appel, or _relance_pour() est appelé PAR SOURCE dans _assembler_reservoirs (≈93×) → ~2 s de
    # parsing YAML redondant, ce qui faisait franchir la seconde à /admin/circuit (P2 lot 5). Caché.
    import yaml
    from pathlib import Path
    p = Path(__file__).resolve().parents[3] / "config" / "sources_ingestion.yaml"
    try:
        return (yaml.safe_load(p.read_text()) or {}).get("commandes", [])
    except Exception:  # noqa: BLE001 — pas de mapping → pas de bouton, jamais un 500
        return []


def _relance_pour(nom: str) -> dict | None:
    import fnmatch
    for cmd in _commandes_ingestion():
        if fnmatch.fnmatch(nom.lower(), cmd["motif"].lower().replace("%", "*")):
            return cmd
    return None


@router.get("/admin/sources")
def admin_sources(request: Request) -> dict:
    """Les 59 : millésime amont, ingéré le, cadence ATTENDUE (configurable ici), badge
    « À mettre à jour » = cadence dépassée (calcul auto sur last_sync_at), bouton Relancer
    quand une commande existe (config/sources_ingestion.yaml). + dernières exécutions
    d'ingestion (ingestion_runs — les crons ne journalisent pas event_log, la table est
    leur vraie trace ; le verdict des crons vit sur /healthz/crons, l'écran l'affiche)."""
    from .auth import exiger_admin
    exiger_admin(request)
    from ..db import engine
    from ..sources_catalog import est_affichee
    from .. import sentinelle
    from .. import etats_sources
    from .. import flux as _flux_mod
    now = datetime.now(tz=timezone.utc)
    with engine().begin() as c:
        rows = [dict(r) for r in c.execute(text(
            "SELECT d.id, d.name, d.category, d.provider, d.status, d.technical_notes, d.last_sync_at,"
            "       d.source_millesime, d.source_horizon_at, d.source_cadence,"
            "       COALESCE(d.affichage_desactive, false) AS affichage_desactive,"
            # SENTINELLE-1 (W4) — état de veille amont (LEFT JOIN : une source non surveillée = état normal).
            "       v.actif AS veille_actif, v.methode AS veille_methode, v.dernier_statut AS veille_statut,"
            "       v.dernier_vu AS veille_vu, v.dernier_passage_at AS veille_passage, v.dernier_message AS veille_message,"
            "       v.echecs_consecutifs AS veille_echecs,"
            "       v.injection_lancee_at AS veille_inj_at, v.injection_vu AS veille_inj_vu,"
            "       COALESCE(v.mail_alerte, false) AS veille_mail_alerte,"   # SUITE-1 S4.1
            # SENTINELLE-3 (Y4) — rappel de rafraîchissement des sources manuelles.
            "       v.cadence_attendue_jours AS veille_cadence_attendue, v.convention_echeance AS veille_convention"
            " FROM data_sources d LEFT JOIN source_veille v ON v.source_id = d.id ORDER BY d.name")).mappings()]
        runs = [dict(r) for r in c.execute(text(
            "SELECT r.started_at, r.finished_at, r.status, r.parcels_count, d.name"
            " FROM ingestion_runs r LEFT JOIN data_sources d ON d.id = r.data_source_id"
            " ORDER BY r.started_at DESC NULLS LAST LIMIT 10")).mappings()]
    sources = []
    for r in rows:
        # CIRCUIT-1 lot 0.2 — `affichage_desactive` est passé au prédicat : une source désactivée
        # au dashboard sortait de la vitrine SQL mais restait listée ici (prédicat appelé sans le flag).
        if not est_affichee(r["name"], r.get("technical_notes"), r["status"],
                            r.get("affichage_desactive")):
            continue
        cad = _cadence_normalisee(r["source_cadence"])
        delai = CADENCES.get(cad) if cad else None
        a_jour = None
        if delai is not None and r["last_sync_at"] is not None:
            a_jour = (now - r["last_sync_at"]).days <= delai
        relance = _relance_pour(r["name"])
        # RETOURS-8 (R1) — l'état unique (un des quatre : nouvelle_version / a_rafraichir / a_jour /
        # non_surveillee), calculé par le MÊME arbitre que Pilotage et la page client. Le constat de
        # l'agent gagne sur l'heuristique de cadence (DPE/DVF : « à jour » même si le producteur traîne).
        _et = etats_sources.etat_source(r, now=now)
        sources.append({
            "id": r["id"], "name": r["name"], "category": r["category"],
            "millesime": r["source_millesime"],
            "horizon": r["source_horizon_at"].isoformat() if r["source_horizon_at"] else None,
            "ingere_le": r["last_sync_at"].isoformat() if r["last_sync_at"] else None,
            "cadence": cad,
            # RETOURS-8 (R1) — état unique + phrase honnête + projection client (2 états).
            "etat": _et["etat"], "etat_client": _et["etat_client"],
            "etat_phrase": _et["phrase_admin"], "publie_le": _et["publie_le"],
            # a_jour : true OK · false à mettre à jour · null = pas d'échéance calculable
            "a_jour": a_jour,
            "relance": relance["label"] if relance else None,
            # CONNEXIONS-2 Lot 6.3 — état du flag pour le toggle admin (désactivée ⇒ hors vitrine).
            "affichage_desactive": bool(r.get("affichage_desactive")),
            # SENTINELLE-1 (W4) — bloc veille amont. `surveillee` = une ligne source_veille existe.
            # `nouvelle_version` = la sonde a constaté un millésime amont postérieur au servi (statut ambre).
            # SENTINELLE-2 (X4) — `fournisseur` pour la colonne/regroupement du tableau de veille ;
            # `raison` (X3.3) = pourquoi une source N'EST PAS surveillée (infobulle, jamais un blanc).
            "fournisseur": r.get("provider"),
            # SUITE-1 (S2 bis) — colonne « Alimente » : moteurs + surfaces nourris, LUS de la matrice
            # réelle (flux.py) ; jamais écrit à la main. `cable=False` → « non câblée ».
            "alimente": _flux_mod.alimente_pour_source(r["name"]),
            "veille": {
                # SENTINELLE-3 (Y5.4) — `nature` distingue les 4 états : version détectable (api/page),
                # changement détectable (entete/temoin), rappel manuel (Y4), non surveillable (rien).
                # `surveillee` = une VRAIE sonde amont existe (un rappel manuel n'en est PAS une).
                "nature": sentinelle.nature(r.get("veille_methode")),
                "surveillee": r.get("veille_methode") in ("api", "page", "entete", "temoin"),
                "actif": bool(r.get("veille_actif")) if r.get("veille_actif") is not None else None,
                "methode": r.get("veille_methode"),
                "statut": r.get("veille_statut"),
                "millesime_amont": r.get("veille_vu"),
                "nouvelle_version": r.get("veille_statut") == "nouvelle_version",
                "passage_at": r["veille_passage"].isoformat() if r.get("veille_passage") else None,
                "message": r.get("veille_message"),
                "echecs": int(r.get("veille_echecs") or 0),
                # sonde en échec CONFIRMÉ (≥3 passages ratés) : distinct d'un aléa transitoire (X5.2).
                "echec_confirme": (r.get("veille_statut") in ("injoignable", "illisible")
                                   and int(r.get("veille_echecs") or 0) >= sentinelle.SEUIL_ECHECS_NOTIF),
                # raison précise (X3.3) tant que ce N'EST PAS une vraie sonde (non surveillée OU rappel manuel).
                "raison": None if r.get("veille_methode") in ("api", "page", "entete", "temoin")
                          else sentinelle.raison_non_surveillee(r["name"]),
                # SENTINELLE-2 (X6) — `injectable` = une commande d'ingestion existe (sinon injection
                # manuelle, pas de bouton). Trace de la dernière injection déclenchée à la main par Vic.
                "injectable": relance is not None,
                "injection_lancee_at": r["veille_inj_at"].isoformat() if r.get("veille_inj_at") else None,
                "injection_vu": r.get("veille_inj_vu"),
                "mail_alerte": bool(r.get("veille_mail_alerte")),   # SUITE-1 S4.1

                # SENTINELLE-3 (Y4) — rappel manuel : cadence attendue + retard calculé (last_sync_at),
                # échéance de convention si connue. `rappel_retard` = donnée manuelle non rafraîchie à temps.
                "cadence_attendue_jours": r.get("veille_cadence_attendue"),
                "convention_echeance": r["veille_convention"].isoformat() if r.get("veille_convention") else None,
                "jours_depuis_maj": (now - r["last_sync_at"]).days if r.get("last_sync_at") else None,
                "rappel_retard": bool(
                    r.get("veille_methode") == "rappel" and r.get("veille_cadence_attendue") is not None
                    and r.get("last_sync_at") is not None
                    and (now - r["last_sync_at"]).days > r["veille_cadence_attendue"]),
            },
        })
    # DESTINATIONS-1 (X5.2) — la ligne PLU du Catalogue porte l'état de la calibration
    # destinations (calibrées / à relire / non calibrées / RNU) : une nouvelle version de
    # PLU passe la commune « à relire », visible ici sans changer d'écran.
    try:
        from ..plu.destinations import etats_ile
        _etats_dest = etats_ile()
        _chip = {"calibrees": sum(1 for e in _etats_dest if e["etat"] == "calibree"),
                 "a_relire": sum(1 for e in _etats_dest if e["etat"] == "a_relire"),
                 "rnu": sum(1 for e in _etats_dest if e["etat"] == "rnu"),
                 "non_calibrees": sum(1 for e in _etats_dest if e["etat"] == "non_calibree")}
        for s in sources:
            if "plu" in s["name"].lower():
                s["destinations"] = _chip
    except Exception:  # noqa: BLE001 — la vitrine Catalogue ne casse jamais sur ce chip
        pass
    # « à mettre à jour » d'abord (mandat), puis nom
    sources.sort(key=lambda s: (s["a_jour"] is not False, s["name"].lower()))
    for r in runs:
        r["started_at"] = r["started_at"].isoformat() if r["started_at"] else None
        r["finished_at"] = r["finished_at"].isoformat() if r["finished_at"] else None
    return {"sources": sources,
            "synthese": {"a_mettre_a_jour": sum(1 for s in sources if s["a_jour"] is False),
                         "ok": sum(1 for s in sources if s["a_jour"] is True),
                         "sans_echeance": sum(1 for s in sources if s["a_jour"] is None),
                         # RETOURS-8 (R1) — compteurs d'état UNIQUE, dérivés de la même liste que
                         # Pilotage et la page client (test d'égalité : test_etats_sources).
                         "etat_nouvelle_version": sum(1 for s in sources if s["etat"] == "nouvelle_version"),
                         "etat_a_rafraichir": sum(1 for s in sources if s["etat"] == "a_rafraichir"),
                         # RETOURS-9 (Q2) — 5e état : surveillée jamais sondée (l'agent n'est pas passé).
                         "etat_jamais_verifiee": sum(1 for s in sources if s["etat"] == "jamais_verifiee"),
                         "etat_a_jour": sum(1 for s in sources if s["etat"] == "a_jour"),
                         "etat_non_surveillee": sum(1 for s in sources if s["etat"] == "non_surveillee"),
                         "pas_a_jour_client": sum(1 for s in sources if s["etat_client"] == "pas_a_jour"),
                         # SENTINELLE-1 (W4.2) — nombre de sources avec une nouvelle version disponible.
                         "nouvelle_version": sum(1 for s in sources if s["veille"]["nouvelle_version"]),
                         "surveillees": sum(1 for s in sources if s["veille"]["surveillee"]),
                         # SENTINELLE-2 (X4) — pour le tableau à 30+ lignes : sondes en échec confirmé,
                         # et sources non surveillées (état explicite, pas un blanc).
                         "sonde_echec": sum(1 for s in sources if s["veille"]["echec_confirme"]),
                         "non_surveillees": sum(1 for s in sources if not s["veille"]["surveillee"]),
                         # SENTINELLE-3 — ventilation par nature (Y5.4) + rappels manuels en retard (Y4).
                         "version": sum(1 for s in sources if s["veille"]["nature"] == "version"),
                         "changement": sum(1 for s in sources if s["veille"]["nature"] == "changement"),
                         "rappels": sum(1 for s in sources if s["veille"]["nature"] == "rappel"),
                         "rappels_en_retard": sum(1 for s in sources if s["veille"]["rappel_retard"])},
            "cadences": list(CADENCES.keys()),
            "runs": runs}


@router.post("/admin/sources/{source_id}/veille/verifier")
def admin_source_veille_verifier(source_id: int, request: Request) -> dict:
    """SENTINELLE-1 (W4.3) — « Vérifier maintenant » : lance la sonde sur CETTE source, en direct
    (forcer=True, hors cadence), et renvoie le verdict. N'écrit que dans source_veille, jamais dans
    data_sources. 404 si la source n'est pas surveillée (pas de ligne source_veille)."""
    from fastapi import HTTPException
    from .auth import exiger_admin
    exiger_admin(request)
    from ..db import session_scope
    from .. import sentinelle
    with session_scope() as s:
        # SENTINELLE-3 — une vraie SONDE seulement (un 'rappel' manuel n'est pas sondable : 404 honnête).
        existe = s.execute(text("SELECT 1 FROM source_veille WHERE source_id = :i"
                                " AND methode IN ('api', 'page', 'entete', 'temoin')"),
                           {"i": source_id}).scalar()
        if not existe:
            raise HTTPException(404, "Cette source n'est pas surveillée (aucune sonde amont).")
        recap = sentinelle.passer(s, source_ids=[source_id], forcer=True, notifier=True, delai_s=0)
        s.commit()
    detail = recap["details"][0] if recap["details"] else {}
    return {"ok": True, "statut": detail.get("statut"), "millesime_amont": detail.get("vu"),
            "servi": detail.get("servi"), "message": detail.get("message"), "notifs": recap["notifs"]}


class VeilleActiveIn(BaseModel):
    actif: bool


@router.post("/admin/sources/{source_id}/veille/active")
def admin_source_veille_active(source_id: int, body: VeilleActiveIn, request: Request) -> dict:
    """SENTINELLE-1 (W4.3) — active / désactive la SURVEILLANCE d'une source (flag source_veille.actif).
    Désactivée ⇒ le job quotidien la saute (état normal, pas une erreur). 404 si non surveillée."""
    from fastapi import HTTPException
    from .auth import exiger_admin
    exiger_admin(request)
    from ..db import engine
    with engine().begin() as c:
        n = c.execute(text("UPDATE source_veille SET actif = :a, updated_at = now() WHERE source_id = :i"),
                      {"a": body.actif, "i": source_id}).rowcount
    if not n:
        raise HTTPException(404, "Cette source n'est pas surveillée (aucune ligne de veille).")
    return {"ok": True, "actif": body.actif}


class VeilleMailIn(BaseModel):
    mail_alerte: bool


@router.post("/admin/sources/{source_id}/veille/mail")
def admin_source_veille_mail(source_id: int, body: VeilleMailIn, request: Request) -> dict:
    """SUITE-1 (S4.1) — abonne/désabonne une source à l'alerte MAIL (défaut off). L'alerte in-app
    reste toujours déposée ; ce drapeau décide seulement si le digest part AUSSI par mail. 404 si la
    source n'est pas surveillée (aucune ligne de veille)."""
    from fastapi import HTTPException
    from .auth import exiger_admin
    exiger_admin(request)
    from ..db import engine
    with engine().begin() as c:
        n = c.execute(text("UPDATE source_veille SET mail_alerte = :m, updated_at = now()"
                           " WHERE source_id = :i"), {"m": body.mail_alerte, "i": source_id}).rowcount
    if not n:
        raise HTTPException(404, "Cette source n'est pas surveillée (aucune ligne de veille).")
    return {"ok": True, "mail_alerte": body.mail_alerte}


class CadenceIn(BaseModel):
    cadence: str | None = None


@router.post("/admin/sources/{source_id}/cadence")
def admin_source_cadence(source_id: int, body: CadenceIn, request: Request) -> dict:
    """La cadence attendue de chaque source se règle SUR CETTE PAGE (mandat D6)."""
    from fastapi import HTTPException
    from .auth import exiger_admin
    exiger_admin(request)
    cad = _cadence_normalisee(body.cadence) if body.cadence else None
    if body.cadence and cad is None:
        raise HTTPException(422, f"Cadence inconnue « {body.cadence} » (attendues : {', '.join(CADENCES)}).")
    from ..db import engine
    with engine().begin() as c:
        n = c.execute(text("UPDATE data_sources SET source_cadence = :v WHERE id = :i"),
                      {"v": cad, "i": source_id}).rowcount
    if not n:
        raise HTTPException(404, "Source introuvable.")
    return {"ok": True, "cadence": cad}


class AffichageIn(BaseModel):
    actif: bool


@router.post("/admin/sources/{source_id}/affichage")
def admin_source_affichage(source_id: int, body: AffichageIn, request: Request) -> dict:
    """CONNEXIONS-2 Lot 6.3 (M2) — DÉSACTIVER / réactiver une source depuis le dashboard (admin seul).
    Écrit le flag `affichage_desactive` EN BASE (remplace `SOURCES_MASQUEES` en dur). Désactivée ⇒
    retirée de la vitrine (WHERE_AFFICHEES) ET les consommateurs (couches/outils) servent « source
    désactivée » via `sources_catalog.source_active`. Relu à la requête suivante (aucun cache)."""
    from fastapi import HTTPException
    from .auth import exiger_admin
    exiger_admin(request)
    from ..db import engine
    with engine().begin() as c:
        # ceinture : la colonne existe (heal boot) ; ADD IF NOT EXISTS pour une base jamais healée.
        c.execute(text("ALTER TABLE data_sources ADD COLUMN IF NOT EXISTS affichage_desactive "
                       "boolean NOT NULL DEFAULT false"))
        n = c.execute(text("UPDATE data_sources SET affichage_desactive = :d WHERE id = :i"),
                      {"d": not body.actif, "i": source_id}).rowcount
    if not n:
        raise HTTPException(404, "Source introuvable.")
    return {"ok": True, "actif": body.actif, "affichage_desactive": not body.actif}


def lancer_ingestion_source(nom: str) -> dict | None:
    """TABLEAU-1 (point 1) — variante SANS FastAPI de `_lancer_ingestion`, pour les JOBS (injection-nuit) :
    lance détaché la commande d'ingestion EXISTANTE d'une source (la MÊME que le cron) et enchaîne le
    filtre. Retourne le dict de lancement, ou **None si aucune commande n'est connue** (jamais une
    exception pour « pas de mapping » : l'appelant liste alors « à câbler »). Lève RuntimeError si le
    lancement lui-même échoue. NE fait AUCUNE ingestion en propre : délègue au job existant."""
    import os
    import shlex
    import subprocess
    import sys
    from pathlib import Path
    cmd = _relance_pour(nom)
    if not cmd:
        return None
    argv = list(cmd["argv"])
    if argv and argv[0] == "python":
        argv[0] = sys.executable          # le python du process (venv), jamais un python du PATH
    racine = Path(__file__).resolve().parents[3]
    log_path = f"/tmp/labuse-relance-{cmd['label']}.log"
    # CIRCUIT-3 lot 1.3 — LA VANNE ENCHAÎNE : ingestion → filtre → verdict. Après l'ingestion (et
    # seulement si elle réussit, `&&`), on joue le filtre de la MÊME source (label = clé du filtre)
    # qui écrit filtre_versions ; la page lit ensuite le verdict. Le sous-process utilise le src du
    # repo courant (worktree) pour jouer EXACTEMENT le code servi.
    ingest = " ".join(shlex.quote(a) for a in argv)
    # NB : l'entrée CLI est `app()` (le script console), PAS `python -m labuse.cli` — ce dernier
    # heurte une garde `if __name__ == "__main__"` en milieu de cli.py et ignore les commandes
    # tardives (dont `filtre`). On appelle donc `app()` directement.
    filtre = (f"{shlex.quote(sys.executable)} -c 'from labuse.cli import app; app()' "
              f"filtre jouer {shlex.quote(cmd['label'])} --par vanne")
    # SILENCE-1 (point 1) — LA VANNE ACQUITTE AUSSI LA VEILLE. Une fois l'ingestion ET le filtre réussis
    # (`&&`), on remet la source à « ok » et on avance la version servie (`source-acquitter <nom>`) : sans
    # ça, `source_veille.dernier_statut` restait « nouvelle_version » et la carte « à injecter » ne
    # disparaissait JAMAIS (témoins ré-affichés chaque passage ; source par agent plus jamais sondée).
    acquit = (f"{shlex.quote(sys.executable)} -c 'from labuse.cli import app; app()' "
              f"source-acquitter {shlex.quote(nom)}")
    wrapper = ["sh", "-c", f"{ingest} && {filtre} && {acquit}"]
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(
        [str(racine / "src"), os.environ.get("PYTHONPATH", "")]).rstrip(os.pathsep)}
    try:
        with open(log_path, "ab") as fh:
            subprocess.Popen(wrapper, cwd=str(racine), stdout=fh, stderr=fh,
                             start_new_session=True, env=env)
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(f"Lancement impossible ({type(exc).__name__}).") from exc
    return {"label": cmd["label"], "log": log_path, "filtre_enchaine": True, "acquit_enchaine": True}


def _lancer_ingestion(nom: str) -> dict:
    """Point de sortie HTTP du lancement d'ingestion (bouton « Relancer » / « Injecter cette version »,
    X6). Délègue à `lancer_ingestion_source` et traduit en HTTPException : 404 si aucune commande connue,
    500 si le lancement échoue. La doctrine est intacte : rien ne s'ingère sans le geste humain."""
    from fastapi import HTTPException
    try:
        r = lancer_ingestion_source(nom)
    except RuntimeError as exc:
        raise HTTPException(500, str(exc)) from exc
    if r is None:
        raise HTTPException(404, "Aucune commande d'ingestion connue pour cette source.")
    return r


@router.post("/admin/sources/{source_id}/relancer")
def admin_source_relancer(source_id: int, request: Request) -> dict:
    """Relance l'ingestion d'une source dont la commande est CONNUE (même geste que le cron,
    détaché) — journalisée. Sans mapping : 404, le front n'affiche pas le bouton."""
    from fastapi import HTTPException
    from .auth import exiger_admin
    exiger_admin(request)
    from ..db import engine, session_scope
    with engine().begin() as c:
        row = c.execute(text("SELECT name, source_millesime FROM data_sources WHERE id = :i"),
                        {"i": source_id}).mappings().first()
    if not row:
        raise HTTPException(404, "Source introuvable.")
    nom, servi = row["name"], row.get("source_millesime")
    r = _lancer_ingestion(nom)
    # SUITE-1 (S2.2) — UNE SEULE TRACE : tout lancement manuel (Recharger comme Injecter) écrit
    # `injection_lancee_at` + la version constatée. Recharger recharge la MÊME version → on trace le
    # millésime servi. Best-effort : les sources sans ligne de veille (manuelles) n'ont pas ce slot.
    with engine().begin() as c:
        c.execute(text("UPDATE source_veille SET injection_lancee_at = now(), injection_vu = :v,"
                       " updated_at = now() WHERE source_id = :i"), {"v": servi, "i": source_id})
    try:
        from .events import creer_notification
        with session_scope() as s:
            creer_notification(s, kind="systeme", compte_id=None, source="Sources",
                               titre=f"Ingestion rechargée à la main : {r['label']}",
                               detail=f"{nom} — recharge de la version servie {servi or '?'} "
                                      f"(même commande que le cron, détachée ; log {r['log']}).",
                               dedup=f"relance:{r['label']}:{datetime.now(tz=timezone.utc):%Y%m%d%H%M}")
    except Exception:  # noqa: BLE001
        pass
    return {"ok": True, "label": r["label"], "log": r["log"], "millesime": servi}


@router.post("/admin/sources/{source_id}/veille/injecter")
def admin_source_veille_injecter(source_id: int, request: Request) -> dict:
    """SENTINELLE-2 (X6) — « Injecter cette version » : le pont SUPERVISÉ entre « une nouvelle version
    est disponible » et l'ingestion. Sur CLIC HUMAIN de Vic (exiger_admin), lance le job d'ingestion
    EXISTANT de la source (`_lancer_ingestion`, même commande que le cron), et TRACE le geste dans
    source_veille (injection_lancee_at + le millésime amont injecté) pour un suivi VISIBLE au tableau.

    DOCTRINE INTACTE : la sentinelle n'ingère RIEN d'elle-même — aucune ingestion ne part sans ce clic.
    404 si la source n'est pas surveillée ou si aucune commande d'ingestion n'est connue (injection
    manuelle). Le suivi de l'exécution reste sur ingestion_runs / /healthz/crons (panneau CRON)."""
    from fastapi import HTTPException
    from .auth import exiger_admin
    exiger_admin(request)
    from ..db import engine, session_scope
    with engine().begin() as c:
        r = c.execute(text(
            "SELECT d.name, v.dernier_vu, v.dernier_statut FROM source_veille v"
            " JOIN data_sources d ON d.id = v.source_id WHERE v.source_id = :i"),
            {"i": source_id}).mappings().first()
    if not r:
        raise HTTPException(404, "Cette source n'est pas surveillée (aucune ligne de veille).")
    nom, millesime = r["name"], r.get("dernier_vu")
    lance = _lancer_ingestion(nom)   # 404 si pas de commande connue → le front n'affiche pas le bouton
    qui = getattr(getattr(request, "state", None), "compte_email", None) or "admin"
    with engine().begin() as c:      # trace du geste (suivi visible, X6)
        c.execute(text("UPDATE source_veille SET injection_lancee_at = now(), injection_vu = :v,"
                       " updated_at = now() WHERE source_id = :i"), {"v": millesime, "i": source_id})
        # CIRCUIT-1 lot 3.6 — le « qui » d'Injecter entre au journal unifié (manquait, Q7.4).
        from .. import circuit_journal
        circuit_journal.journaliser(c, "injecter", nom, str(qui), "lance",
                                    {"millesime": millesime, "job": lance["label"], "log": lance["log"]})
    try:
        from .events import creer_notification
        with session_scope() as s:
            creer_notification(s, kind="systeme", compte_id=None, source="Veille sources",
                               titre=f"Injection lancée à la main : {nom}"
                                     + (f" → {millesime}" if millesime else ""),
                               detail=f"Job d'ingestion « {lance['label']} » lancé (même commande que le cron, "
                                      f"détachée). Suivi : panneau CRON / ingestion_runs. Log {lance['log']}.",
                               lien="/sources",
                               dedup=f"injection:{source_id}:{millesime or ''}:"
                                     f"{datetime.now(tz=timezone.utc):%Y%m%d%H%M}")
    except Exception:  # noqa: BLE001
        pass
    return {"ok": True, "label": lance["label"], "log": lance["log"], "millesime": millesime}


# ═══════════════════════════ FLUX-1 — la page « Flux » du dashboard ═══════════════════════════

@router.get("/admin/flux")
def admin_flux(request: Request) -> dict:
    """FLUX-1 (F1/F2/F3/F4) — la page Flux, construite depuis les métadonnées vivantes : la fourmilière
    (sources → moteurs → surfaces + run courant), le bandeau de mise à jour, le bloc Radar (accumulation),
    et la garde de cohérence exécutée en direct. Lecture seule ; AUCUN chiffre recalculé au front."""
    from .auth import exiger_admin
    exiger_admin(request)
    from .. import bascule_flux, coherence_flux, flux
    from ..db import session_scope
    from ..pige import releves

    # RETOURS-8 (R4.2) — le Circuit restait bloqué sur « Chargement… » : UNE brique qui lève (radar,
    # runs, dernière bascule) faisait tomber TOUT l'endpoint, et la page ne rendait jamais. Chaque
    # brique est désormais ISOLÉE avec un repli TYPÉ valide (jamais un 500, jamais une forme cassée)
    # + une note d'erreur visible côté admin. `coherence` était déjà gardée ; on généralise à tout.
    #
    # RETOURS-9 (Q1) — le Circuit affichait ENCORE « Chargement… » chez Vic : le repli marchait, mais
    # sur la base réelle l'endpoint mettait ~55 s (mesuré). Cause exacte : `runs_termines` calcule,
    # pour chacun des runs non-servis, l'écart au run courant (`comparer()` ~5 s + un COUNT self-join
    # sur parcel_p_score_v2, 3 M lignes) → ~50 s à lui seul. Le front attend la charge COMPLÈTE avant
    # de rendre (`if (!d) Chargement…`). On sort donc les runs de la charge initiale : `/admin/flux`
    # ne garde que les briques rapides (~6 s, coherence domine) et rend le Circuit tout de suite ;
    # les runs terminés + écarts arrivent en RENDU PROGRESSIF via `/admin/flux/runs` (2e requête).
    def _garde(label, fn, repli):
        try:
            return fn()
        except Exception as e:  # noqa: BLE001 — une brique qui casse ne bloque plus le Circuit
            erreurs.append(f"{label}: {type(e).__name__}: {e}"[:160])
            return repli

    _FLUX_VIDE = {"run": None, "sources": [], "moteurs": [], "surfaces": [],
                  "comptes": {"total": 0, "surveillees": 0, "nouvelle_version": 0,
                              "plus_recentes_que_run": 0, "n_surfaces": 0},
                  "plus_recentes": [], "genere_le": None}
    _RADAR_VIDE = {"compteurs": {}, "ecart": [], "courbe": {"points": [], "depuis_le": None}}
    erreurs: list[str] = []
    with session_scope() as s:
        fourmiliere = _garde("flux", lambda: flux.construire_flux(s), _FLUX_VIDE)
        radar = _garde("radar", lambda: releves.bloc_radar(s), _RADAR_VIDE)
        coherence = _garde("coherence", lambda: coherence_flux.verifier(s),
                           {"ok": None, "checks": []})
        # Q1 — les runs terminés (coûteux) NE sont plus dans la charge initiale : rendu progressif
        # via /admin/flux/runs. On garde seulement `derniere` (0,01 s) pour le bandeau « Basculer ».
        derniere = _garde("derniere", lambda: bascule_flux.derniere_bascule(s), None)
    return {"flux": fourmiliere, "radar": radar, "coherence": coherence,
            "bascule": {"derniere": derniere},
            # R4.2 — si une brique a lâché, la page rend quand même (repli) et DIT quoi a échoué.
            "erreurs": erreurs or None}


@router.get("/admin/flux/runs")
def admin_flux_runs(request: Request) -> dict:
    """La liste des runs terminés + écart au run courant (F2.3), rafraîchie seule (poll pendant un run)."""
    from .auth import exiger_admin
    exiger_admin(request)
    from .. import bascule_flux
    from ..db import session_scope
    with session_scope() as s:
        return {"runs": bascule_flux.runs_termines(s), "derniere": bascule_flux.derniere_bascule(s)}


def _estimation_run(db) -> str:
    """Durée estimée d'un run = durée du dernier run scoré si connue, sinon repli honnête (~3 h,
    la cascade domine). Purement indicatif (affiché à côté du bouton « Lancer un run »)."""
    d = db.execute(text(
        "SELECT duration_s FROM p_score_v2_runs WHERE duration_s IS NOT NULL "
        "ORDER BY computed_at DESC LIMIT 1")).scalar()
    if not d:
        return "~3 h estimées (cascade + scoring)"
    # le score-v2 seul (duration_s) sous-estime : la cascade des 24 communes domine. On borne au-dessus.
    minutes = max(30, int(d / 60) + 120)
    return f"~{minutes // 60} h {minutes % 60:02d} estimées" if minutes >= 60 else f"~{minutes} min estimées"


class LancerRunIn(BaseModel):
    # SCORING-3 (L1) — recette du scoring : m36 (servie) ou q_v12 (candidat gelé).
    recette: str = Field(default="m36", pattern="^(m36|q_v12)$")


@router.post("/admin/flux/run/lancer")
def admin_flux_lancer_run(request: Request, body: LancerRunIn | None = None) -> dict:
    """FLUX-1 (F2.2) — LANCE un run comme un JOB détaché (même mécanique que « Injecter », X6) : la
    commande CLI `flux-run` chaîne le pipeline EXISTANT (cascade + score-v2, aucune réécriture). Le run
    n'est PAS servi (la bascule reste manuelle). Retourne le label lancé + une durée estimée + le log.
    SCORING-3 (L1) — `recette` optionnelle : q_v12 lance le MÊME pipeline avec l'artefact candidat gelé."""
    import subprocess
    import sys
    from pathlib import Path
    from fastapi import HTTPException
    from .auth import exiger_admin
    exiger_admin(request)
    from .. import run_progress
    from ..db import engine, session_scope
    # DONNEES-2 (B3) — UN SEUL run à la fois : réconcilie l'état (les runs tués passent « abandonné »)
    # puis REFUSE de lancer si un run est réellement EN COURS (process vivant). Sinon deux runs se
    # marcheraient dessus (mêmes tables dryrun_*).
    with engine().begin() as c:
        complets = {r[0] for r in c.execute(text("SELECT run_id FROM p_score_v2_runs")).all()}
    run_progress.reconcile(complets)
    encours = run_progress.en_cours()
    if encours:
        raise HTTPException(409, f"Un run est déjà en cours ({encours.get('label')}) — arrêtez-le "
                                 f"ou attendez sa fin avant d'en lancer un autre.")
    recette = body.recette if body else "m36"
    prefixe = "q_v12" if recette == "q_v12" else "q_flux"
    label = f"{prefixe}_{datetime.now(tz=timezone.utc):%Y%m%d_%H%M}"
    if label in complets:
        raise HTTPException(409, f"Un run « {label} » existe déjà — réessayer dans une minute.")
    # SCORING-3 — `-m labuse.cli` (module exécutable), PAS `-m labuse` : le paquet n'a pas de
    # __main__.py, l'ancien argv échouait silencieusement dans le log (constaté au run q_v12).
    argv = [sys.executable, "-m", "labuse.cli", "flux-run", "--label", label, "--recette", recette]
    racine = Path(__file__).resolve().parents[3]
    log_path = f"/tmp/labuse-flux-run-{label}.log"
    try:
        with open(log_path, "ab") as fh:
            proc = subprocess.Popen(argv, cwd=str(racine), stdout=fh, stderr=fh, start_new_session=True)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(500, f"Lancement impossible ({type(exc).__name__}).") from exc
    # DONNEES-2 (B3) — ouvre l'état AVEC le pid du process détaché (celui que « Arrêter » signalera) ;
    # le process flux-run le ré-ouvrira avec sa progression réelle dès qu'il démarre.
    run_progress.start(label, pid=proc.pid, kind="run", recette=recette, log=log_path)
    with session_scope() as s:
        estimation = _estimation_run(s)
        # CIRCUIT-1 lot 3.6 — le « qui » de Calculer entre au journal unifié (manquait, Q7.4).
        from .. import circuit_journal
        _qui = getattr(getattr(request, "state", None), "compte_email", None) or "admin"
        circuit_journal.journaliser(s, "calculer", label, str(_qui), "lance",
                                    {"recette": recette, "pid": proc.pid, "log": log_path})
        try:
            from .events import creer_notification
            creer_notification(s, kind="systeme", compte_id=None, source="Flux",
                               titre=f"Run lancé à la main : {label}",
                               detail=f"Pipeline existant (cascade + score-v2) chaîné, détaché. "
                                      f"{estimation}. Non servi — bascule manuelle. Log {log_path}.",
                               lien="/admin", dedup=f"flux-run:{label}")
        except Exception:  # noqa: BLE001
            pass
    return {"ok": True, "label": label, "estimation": estimation, "log": log_path}


class ArreterRunIn(BaseModel):
    label: str = Field(min_length=1, max_length=80)


@router.post("/admin/flux/run/arreter")
def admin_flux_arreter_run(request: Request, body: ArreterRunIn) -> dict:
    """DONNEES-2 (B3) — ARRÊT PROPRE d'un run en cours : SIGTERM au groupe de process (le run est
    détaché, chef de son groupe), puis l'état passe « abandonné ». Geste humain, tracé."""
    from fastapi import HTTPException
    from .auth import exiger_admin
    exiger_admin(request)
    from .. import run_progress
    res = run_progress.stop(body.label)
    if not res.get("ok"):
        raise HTTPException(404, res.get("motif", "run inconnu"))
    return res


@router.get("/admin/flux/run/etat")
def admin_flux_run_etat(request: Request) -> dict:
    """DONNEES-2 (B3) — l'ÉTAT du run en cours (phase, commune, %, pid), pour la barre de l'étape 2.
    Léger : lu des fichiers d'état, réconcilié (un run mort n'apparaît plus « en cours »)."""
    from .auth import exiger_admin
    exiger_admin(request)
    from .. import run_progress
    from ..db import engine
    with engine().begin() as c:
        complets = {r[0] for r in c.execute(text("SELECT run_id FROM p_score_v2_runs")).all()}
    run_progress.reconcile(complets)
    return {"en_cours": run_progress.en_cours()}


class BasculeIn(BaseModel):
    run: str = Field(min_length=1, max_length=64)
    # BASCULE-DIVISION-UI — garder la division d'or sur un run ANTÉRIEUR tant que la découpe du
    # nouveau run est incomplète (famille masquée, hors chemin critique). None → la division suit
    # le nouveau run (comportement par défaut). Le front le propose quand `division_incomplete`.
    division_run: str | None = Field(default=None, max_length=64)


@router.post("/admin/flux/bascule")
def admin_flux_bascule(request: Request, body: BasculeIn) -> dict:
    """FLUX-1 (F2.3/F2.4) — BASCULE le run courant vers `run` (ou retour arrière si c'est le précédent).
    Refuse un run incomplet ; sinon promeut le pointeur, fait suivre le précédent, PURGE les caches A6,
    JOURNALISE (qui/quand/de/vers) et exécute la garde de cohérence immédiatement. Geste humain."""
    import subprocess
    import sys
    from pathlib import Path
    from fastapi import HTTPException
    from .auth import exiger_admin
    exiger_admin(request)
    from .. import bascule_flux
    from ..db import session_scope
    qui = getattr(getattr(request, "state", None), "compte_email", None) or "admin"
    with session_scope() as s:
        res = bascule_flux.basculer(s, body.run, par=str(qui), division_run=body.division_run)
        if not res.get("ok"):
            raise HTTPException(409, res.get("motif", "bascule refusée"))
        try:
            from .events import creer_notification
            creer_notification(s, kind="systeme", compte_id=None, source="Flux",
                               titre=f"Bascule de run : {res['ancien']} → {res['nouveau']}",
                               detail=f"Caches purgés : {', '.join(res['caches_purges']) or 'aucun'}. "
                                      f"Cohérence : {'OK' if res['coherence'].get('ok') else 'à vérifier'}. "
                                      f"{res['note']}",
                               lien="/admin", dedup=f"bascule:{res['nouveau']}:{datetime.now(tz=timezone.utc):%Y%m%d%H%M}")
        except Exception:  # noqa: BLE001
            pass
    # DONNEES-2 (B1) — les tables SERVIES run-scopées (parcel_flags · parcel_renouvellement · score_e)
    # et les tuiles carte ne « montent DANS le geste » que maintenant : la bascule reconstruit pour le
    # NOUVEAU run (`build-mvt`, le geste unique M48). On ne la fait PAS en ligne dans la requête : un
    # DROP TABLE prend un verrou exclusif qui DEADLOCK avec les lectures de la garde (constaté). Tant
    # qu'elle tourne, la garde reste à 5/6 (tables encore sur l'ancien run) ; elle repasse 6/6 à la fin.
    #
    # ALGO-FIX-1 (point 4) — la bascule DÉCIDE d'abord : elle mesure un rebuild sur une commune (table
    # temp) et extrapole l'île. Si l'île tient en < 15 min → elle ENCHAÎNE le rebuild (lancé détaché).
    # Sinon → elle NE lance PAS et l'onglet « À faire » porte une ligne BLOQUANTE « Reconstruire les
    # tuiles (durée estimée) » (composer_a_faire détecte mvt périmé), et la carte signale via
    # /map/tiles/meta.perime qu'elle n'est pas à jour. Dans TOUS les cas, aucune tuile ne sert l'ancien
    # run EN SILENCE : soit elle est reconstruite, soit la carte et l'onglet le disent.
    from .tiles import planifier_reconstruction_tuiles
    reconstruction = None
    try:
        with session_scope() as sm:
            plan = planifier_reconstruction_tuiles(sm, run_label=res["nouveau"])
        if plan["strategie"] == "enchainer":
            # COHERENCE-FIX-1 (lot A) — le geste détaché est `labuse rebuild` (le POINT D'ENTRÉE
            # UNIQUE de régénération) : il enchaîne build-mvt + tiles-warm (mécanisme M48 inchangé)
            # ET les autres caches à clé de fraîcheur (fiche commune, spatial_layers_sub) — la
            # bascule ne peut plus laisser un cache derrière. Il lit le run servi VIVANT (le
            # manifeste vient d'être écrit) : pas de --label à porter.
            racine = Path(__file__).resolve().parents[3]
            rlog = f"/tmp/labuse-rebuild-{res['nouveau']}.log"
            argv = [sys.executable, "-m", "labuse.cli", "rebuild"]
            with open(rlog, "ab") as fh:
                subprocess.Popen(argv, cwd=str(racine), stdout=fh, stderr=fh, start_new_session=True)
            reconstruction = {"lancee": True, "enchainee": True, "run": res["nouveau"], "log": rlog,
                              "estimation_min": plan["mesure"].get("estimation_ile_min"), "raison": plan["raison"]}
        else:  # bloquer — trop long pour enchaîner : ligne « À faire » bloquante + carte périmée
            # (les caches légers — fiche commune — se régénèrent d'eux-mêmes à la lecture : clé
            # de fraîcheur vérifiée par l'endpoint contexte ; seules les TUILES attendent le geste.)
            reconstruction = {"lancee": False, "enchainee": False, "bloquant": True, "run": res["nouveau"],
                              "estimation_min": plan.get("duree_estimee_min"), "raison": plan["raison"],
                              "a_faire": f"Reconstruire les tuiles (~{plan.get('duree_estimee_min')} min)"}
    except Exception as exc:  # noqa: BLE001 — la mesure/lancement ne casse jamais une bascule réussie
        reconstruction = {"lancee": False, "motif": f"{type(exc).__name__}"}
    res["reconstruction"] = reconstruction
    return res


# ───────────────────────── D7 — PRODUIT ─────────────────────────
@router.get("/admin/produit")
def admin_produit(request: Request, jours: int = 30) -> dict:
    """Usage par outil sur la PÉRIODE choisie (ADMIN-1 AD7 : 7 / 30 / 90 j, défaut 30) + retours clients.
    Le bloc « jamais ouverts » est calculé côté front (catalogue registry.ts − outils vus). Les « retours
    clients » de la page Produit refondue s'appuient désormais sur la file signalements unifiée
    (/admin/signalements) — la table `retours` reste servie ici pour compat mais n'alimente plus l'UI."""
    from .auth import exiger_admin
    exiger_admin(request)
    from ..db import engine
    jours = jours if jours in (7, 30, 90) else 30
    # CIRCUIT-2 lot 1.6 — l'usage par outil est calculé par le moteur nommé `plateforme_compteurs`
    # (id registre usage_outil_n) : ce robinet ne calcule plus, il appelle.
    from ..registre.moteurs.plateforme import usage_par_outil
    with engine().begin() as c:
        usage = usage_par_outil(c, jours)
        retours = [dict(r) for r in c.execute(text(
            "SELECT r.id, r.ts, r.type, r.message, r.statut, r.idu, r.section,"
            " r.url, r.page, r.outil, r.navigateur, r.ecran, k.nom AS compte, r.compte_id,"
            " k.plan AS compte_plan"
            " FROM retours r LEFT JOIN comptes k ON k.id = r.compte_id"
            " ORDER BY r.ts DESC LIMIT 200")).mappings()]
    for r in retours:
        r["ts"] = r["ts"].isoformat() if r["ts"] else None
        # RETOURS-11F M11 — lien cliquable vers la fiche d'origine (retour « donnée » posé depuis la fiche).
        r["fiche_lien"] = (f"#idu={r['idu']}" if r.get("idu") else None)
    return {"usage": usage, "retours": retours, "jours": jours}


class RetourStatutIn(BaseModel):
    statut: str = Field(pattern="^(nouveau|traite|repondu)$")


@router.post("/admin/retours/{retour_id}/statut")
def admin_retour_statut(retour_id: int, body: RetourStatutIn, request: Request) -> dict:
    from fastapi import HTTPException
    from .auth import exiger_admin
    exiger_admin(request)
    from ..db import engine
    with engine().begin() as c:
        n = c.execute(text(
            "UPDATE retours SET statut = :s, updated_at = now() WHERE id = :i"),
            {"s": body.statut, "i": retour_id}).rowcount
    if not n:
        raise HTTPException(404, "Retour introuvable.")
    return {"ok": True, "statut": body.statut}


class RetourRepondreIn(BaseModel):
    reponse: str = Field(min_length=1, max_length=4000)


@router.post("/admin/retours/{retour_id}/repondre")
def admin_retour_repondre(retour_id: int, body: RetourRepondreIn, request: Request) -> dict:
    """COMPTE-2 (Lot 7) — RÉPONSE à un signalement par le TEMPLATE 19 (retour_traite), envoyé PAR LA
    FILE au client (PRENOM/SON_MESSAGE/REPONSE). Le retour passe « répondu » SEULEMENT si le mail est
    reçu par Brevo (jamais « répondu » par optimisme). Un retour anonyme (sans compte) ne peut être
    répondu par mail → 422 explicite."""
    from fastapi import HTTPException
    from .auth import exiger_admin
    exiger_admin(request)
    from .. import mailfile
    from ..db import engine
    with engine().begin() as c:
        r = c.execute(text("SELECT compte_id, message FROM retours WHERE id = :i"),
                      {"i": retour_id}).mappings().first()
    if not r:
        raise HTTPException(404, "Retour introuvable.")
    if not r["compte_id"]:
        raise HTTPException(422, "Retour anonyme (sans compte) — aucune adresse pour répondre.")
    with engine().begin() as c:
        row = c.execute(text(
            "SELECT k.nom, (SELECT u.email FROM utilisateurs u WHERE u.compte_id = k.id"
            " ORDER BY u.id LIMIT 1) AS email FROM comptes k WHERE k.id = :c"),
            {"c": r["compte_id"]}).mappings().first()
    if not row or not row["email"]:
        raise HTTPException(404, "Compte du retour introuvable ou sans utilisateur.")
    nom = row["nom"] or ""
    prenom = nom.split()[0] if nom and "@" not in nom else "client"
    qui = f"vic:{getattr(request.state, 'admin_email', '') or 'admin'}"
    res = mailfile.envoyer_mail(engine(), key="retour_traite", to=row["email"], compte_id=r["compte_id"],
                               demandeur=qui,
                               params={"PRENOM": prenom, "SON_MESSAGE": (r["message"] or "")[:1000],
                                       "REPONSE": body.reponse.strip()})
    envoye = res.get("etat") == "recu"
    if envoye:
        with engine().begin() as c:
            c.execute(text("UPDATE retours SET statut = 'repondu', updated_at = now() WHERE id = :i"),
                      {"i": retour_id})
    return {"ok": True, "envoye": envoye, "etat": res.get("etat"), "mail_id": res.get("id"),
            "statut": "repondu" if envoye else None, "raison": res.get("erreur")}


# ───────────────────────── quota Copilote PAR LICENCE ─────────────────────────
#: CONNEXIONS-2 Lot 2 (KO-3) — kind UNIQUE du compteur de quota Copilote, partagé par /ia (recherche
#: NL) ET /api/copilote-v2/ask. Un seul compteur, un seul plafond (`quota_du_compte`), une seule
#: fonction : l'admin édite `copilote_quota_jour` au dashboard et les DEUX surfaces la respectent.
#: (Avant : /ia comptait 'nl' plafonné per-compte, /ask comptait 'copilote_v2_ask' plafonné GLOBAL
#: `copilote_v2_missions_jour` — l'override dashboard était ignoré par le Copilote réellement servi.)
QUOTA_COPILOTE_KIND = "copilote"


def _fmt_eur(x: float) -> str:
    """2.0 → « 2,00 € » (virgule décimale française)."""
    return f"{float(x):.2f} €".replace(".", ",")


def budget_eur_du_compte(compte_id: int | None) -> float:
    """RETOURS-8 (R3) — le PLAFOND en euros/jour de CE compte : l'override licence
    (comptes.copilote_budget_eur), sinon le défaut config (2,00 €)."""
    from .. import config
    defaut = float(config.get_settings().copilote_budget_eur_defaut)
    if compte_id is None:
        return defaut
    try:
        from ..db import engine
        with engine().begin() as c:
            v = c.execute(text("SELECT copilote_budget_eur FROM comptes WHERE id = :c"),
                          {"c": compte_id}).scalar()
        return float(v) if v is not None else defaut
    except Exception:  # noqa: BLE001 — best-effort : jamais bloquer une question sur une panne
        return defaut


def cout_moyen_appel(compte_id: int | None) -> float:
    """RETOURS-8 (R3) — coût moyen RÉEL d'un appel IA sur 30 jours : d'abord pour CE compte, sinon le
    coût moyen global, sinon le plancher config (0,008 €). Sert à convertir le plafond € en « ≈ N
    questions » et à afficher le coût unitaire. Jamais 0 (division protégée)."""
    from .. import config
    plancher = float(config.get_settings().copilote_cout_moyen_defaut)
    try:
        from ..db import engine
        with engine().connect() as c:
            if compte_id is not None:
                r = c.execute(text(
                    "SELECT COALESCE(SUM(cout_eur), 0) AS s, COUNT(*) AS n FROM ia_log"
                    " WHERE compte_id = :c AND ts > now() - interval '30 days'"),
                    {"c": compte_id}).mappings().one()
                if r["n"] and float(r["s"]) > 0:
                    return float(r["s"]) / int(r["n"])
            g = c.execute(text(
                "SELECT COALESCE(SUM(cout_eur), 0) AS s, COUNT(*) AS n FROM ia_log"
                " WHERE ts > now() - interval '30 days'")).mappings().one()
            if g["n"] and float(g["s"]) > 0:
                return float(g["s"]) / int(g["n"])
    except Exception:  # noqa: BLE001
        pass
    return plancher


def quota_du_compte(compte_id: int | None) -> dict | None:
    """RETOURS-8 (R3) — LA fonction unique du plafond Copilote/IA, désormais en EUROS. Rend un budget
    € ET son équivalent en appels (au coût moyen réel du compte). None si pas de compte connecté
    (pilote/anonyme → l'appelant garde son plafond historique en appels, nl_quota_jour)."""
    if compte_id is None:
        return None
    budget = budget_eur_du_compte(compte_id)
    cmoy = cout_moyen_appel(compte_id)
    equiv = int(budget / cmoy) if cmoy > 0 else None
    return {"budget_eur": budget, "cout_moyen_eur": cmoy, "equiv_appels": equiv}


#: alias rétro-compatible (l'ancien nom pointe sur la fonction unifiée — plus de divergence).
quota_nl_du_compte = quota_du_compte


def depense_eur_aujourdhui(compte_id: int) -> float:
    """RETOURS-8 (R3) — la DÉPENSE IA en euros AUJOURD'HUI (jour Réunion) pour ce compte, lue du
    ledger ia_log (missions lourdes Sonnet comprises, à leur coût réel). Base du plafond en €."""
    from ..db import engine
    try:
        with engine().connect() as c:
            v = c.execute(text(
                "SELECT COALESCE(SUM(cout_eur), 0) FROM ia_log"
                " WHERE compte_id = :c AND (ts AT TIME ZONE 'Indian/Reunion')::date"
                "       = (now() AT TIME ZONE 'Indian/Reunion')::date"), {"c": compte_id}).scalar()
        return float(v or 0)
    except Exception:  # noqa: BLE001 — best-effort, jamais un 500
        return 0.0


def consomme_copilote_aujourdhui(compte_id: int) -> int:
    """Nombre d'appels IA du compte AUJOURD'HUI (jour Réunion) — pour la mention « en petit » sous le
    compteur en euros. Lu du compteur unique (kind `QUOTA_COPILOTE_KIND`, scope `c:<id>`)."""
    from ..tz import today_reunion
    from .protection import compteur
    from ..db import engine
    try:
        with engine().connect() as c:
            return compteur(c, f"c:{compte_id}", QUOTA_COPILOTE_KIND, today_reunion().isoformat())
    except Exception:  # noqa: BLE001 — best-effort, jamais un 500 sur le dashboard
        return 0


def depassement_budget_eur(compte_id: int | None) -> dict | None:
    """COMPTE-2 (Lot 5) — la garde EN EUROS, SANS effet de bord (ne touche aucun compteur). Rend un
    `detail` prêt pour un 429 si la dépense IA du jour (jour Réunion) atteint le budget du compte,
    sinon None. `compte_id is None` (pilote/anonyme) → None : ces surfaces ont leur propre garde en
    appels. C'est LE point unique du plafond 2 €/jour/compte, appelable par TOUTE surface IA (fiche
    incluse) — le blocage est réel, pas seulement journalisé."""
    if compte_id is None:
        return None
    budget = budget_eur_du_compte(compte_id)
    depense = depense_eur_aujourdhui(compte_id)
    if depense >= budget:
        return {"detail": f"Plafond IA du jour atteint ({_fmt_eur(budget)}/jour). "
                          f"Il se renouvelle à minuit (heure Réunion).",
                "budget_eur": round(budget, 2), "depense_eur": round(depense, 4),
                "gel_jusqua": "minuit", "budget_atteint": True}
    return None


def etat_plafond_ia(compte_id: int | None, sujet: str, jour_iso: str, *, nl_defaut: int) -> dict | None:
    """RETOURS-8 (R3) — LA garde unique du plafond IA, partagée par /ia, /ask et les missions lourdes.
    Incrémente TOUJOURS le compteur d'appels (mention « appels » de la tuile), puis :
      · compte connecté → plafond en EUROS (`depassement_budget_eur`) : dépense ≥ budget → dépassement ;
      · sans compte (pilote/anonyme) → plafond historique en APPELS (nl_defaut).
    Rend None si tout va bien, sinon un `detail` prêt à servir en 429 (mêmes clés qu'avant + budget)."""
    from .protection import compteur_incr_et_lire
    n = compteur_incr_et_lire(jour_iso, sujet, QUOTA_COPILOTE_KIND)
    if compte_id is None:
        if n > nl_defaut:
            return {"detail": f"Quota d'analyses IA atteint ({nl_defaut}/jour). Reprend à minuit.",
                    "quota": nl_defaut, "gel_jusqua": "minuit"}
        return None
    return depassement_budget_eur(compte_id)


# ═════════════════ DESTINATIONS-1 (X5.3) — calibration destinations par commune ═════════════════

@router.get("/admin/destinations")
def admin_destinations(request: Request) -> dict:
    """Tableau commune × état de la calibration destinations (calibrée le … / à relire /
    non calibrée / RNU), lien vers le règlement lu. Lecture seule, module unique
    plu.destinations ; l'état « à relire » est directionnel (nouvelle version SERVIE
    postérieure au document LU — X5.2)."""
    from .auth import exiger_admin
    exiger_admin(request)
    from ..plu.destinations import REF_SOURCE, etats_ile
    etats = etats_ile()
    compte = {"calibree": 0, "a_relire": 0, "rnu": 0, "non_calibree": 0}
    for e in etats:
        compte[e["etat"]] = compte.get(e["etat"], 0) + 1
    return {"communes": etats, "compte": compte, "referentiel": REF_SOURCE}


# ═══════════════════ CIRCUIT-1 lot 5.1 — LA PAGE CIRCUIT (un appel, tout le circuit) ═══════════════════

def _assembler_reservoirs(c, only_id: int | None = None) -> list[dict]:
    """CIRCUIT-1 (5.1) / CIRCUIT-P (1.3) — construit la liste des réservoirs (catalogue + veille +
    mode/cadence + vanne + filtre). Extrait pour être partagé par l'endpoint circuit ET les pages
    de détail (un appel focalisé sur une source, `only_id`, reste rapide)."""
    from datetime import datetime as _dt, timezone as _tz
    from .. import circuit_etats as _cetats
    from .. import circuit_maj as _maj
    from .. import filtres as _filtres
    from ..sources_catalog import WHERE_AFFICHEES, masquees_param
    _now = _dt.now(tz=_tz.utc)
    # SOURCES-CORRECTION-2 lot 1 — le Circuit ADMIN montre la vitrine ∪ les référentiels INTERNES
    # (hors vitrine client mais lus par la pompe : leur rôle est déclaré ici, pas masqué). Les
    # compteurs client (WHERE_AFFICHEES : /sources, accueil, flux, V2a) restent inchangés.
    vitrine_ou_interne = f"(({WHERE_AFFICHEES}) OR lower(d.status) = 'interne')"
    where = vitrine_ou_interne + (" AND d.id = :only_id" if only_id is not None else "")
    params = {"masquees": masquees_param()}
    if only_id is not None:
        params["only_id"] = only_id
    rows = c.execute(text(
        "SELECT d.id, d.name, d.provider, d.category, d.source_millesime, d.source_horizon_at,"
        "       d.last_sync_at, d.status,"
        "       d.mode_remplissage, d.cadence_attendue_jours, d.cadence_statut,"
        "       v.methode, v.dernier_statut, v.dernier_passage_at, v.dernier_vu, v.actif,"
        "       v.echecs_consecutifs, v.dernier_message, v.cadence_heures,"
        "       v.cadence_attendue_jours AS rappel_jours"
        f" FROM data_sources d LEFT JOIN source_veille v ON v.source_id = d.id"
        f" WHERE {where} ORDER BY COALESCE(d.category,'zzz'), d.name"), params).mappings().all()
    # SOURCES-FIX-2 lot D — MAGASIN DE MILLÉSIME UNIQUE à l'admin. La vérité est
    # data_sources.source_millesime (écrite par la sentinelle et le circuit), composée par le
    # PRODUCTEUR UNIQUE `millesime_source.composer` (le même que la fiche et les pieds de section).
    # RESERVOIR_TABLES[slug].millesime (registre) n'est plus un 2ᵉ magasin : il ne sert que de VUE DE
    # COMPATIBILITÉ (repli quand la vérité est vide). Circuit ET compteur lisent ce champ « millesime »
    # unique → un seul texte par source aux deux écrans.
    from ..millesime_source import composer as _composer_mill
    from ..registre import tables as _rt_mod
    _etats = _filtres.etats_servis(c)
    _reg = _filtres.FILTRES()
    # VERIF-FIX-1 (Q2) — ÉCHÉANCE DE REVUE des couches carte. On ne l'applique qu'aux sources qui
    # alimentent RÉELLEMENT la carte (data_source_id porté par spatial_layers), et on la calcule sur
    # l'âge RÉEL de la donnée (millésime), pas sur la date de synchro. Au-delà de la fenêtre de revue,
    # la source sort « à vérifier » (cf. etat_reservoir). Côté client : rien ne change.
    from .. import echeances_couches as _ech
    _couche_sids = {r[0] for r in c.execute(text(
        "SELECT DISTINCT data_source_id FROM spatial_layers WHERE data_source_id IS NOT NULL")).all()}
    # motif le plus LONG d'abord : « Géorisques — mouvements » l'emporte sur « Géorisques ».
    _motifs = sorted([(cle, (f.source_motif or "").lower().replace("%", ""))
                      for cle, f in _reg.items() if f.source_motif],
                     key=lambda t: len(t[1]), reverse=True)

    def _filtre_du(nom: str) -> dict:
        nom_l = (nom or "").lower()
        for cle, mot in _motifs:
            if mot and mot in nom_l:
                e = _etats.get(cle)
                f = _reg[cle]
                if not e:
                    return {"source": cle, "verdict": "jamais_joue",
                            "portee_run": f.portee_run, "live": f.live}
                return {"source": cle, **e, "portee_run": f.portee_run, "live": f.live}
        return {"source": None, "verdict": "non_filtre"}

    reservoirs = []
    for r in rows:
        vanne = _relance_pour(r["name"])
        mode = r["mode_remplissage"] or "one_shot"
        # « À VÉRIFIER » (lot 8.4) : le dernier CONTRÔLE (sonde/agent/dépôt) plus vieux que la cadence.
        _derniers = [d for d in (r["dernier_passage_at"], r["last_sync_at"]) if d is not None]
        _dernier_controle = max(_derniers) if _derniers else None
        _cad = r["cadence_attendue_jours"]
        # SILENCE-1 (point 7) — une source n'est « échue » (à redéposer/revérifier) que si elle a DÉJÀ
        # été alimentée au moins une fois ET que sa cadence est dépassée. Une manuelle JAMAIS alimentée
        # (aucun dépôt, aucun contrôle) n'est pas « échue » : elle est « en attente de fichier » (état
        # gris, sans carte ni mail). Avant, `_dernier_controle is None` la rendait « à vérifier » → carte
        # « Déposer » pour un fichier qui n'a jamais existé (VRD/SPANC). On exige donc un contrôle antérieur.
        a_verifier = (bool(_cad) and mode not in ("en_direct", "absente", "sans_millesime")
                      and _dernier_controle is not None
                      and (_now - _dernier_controle).days > int(_cad))
        # millésime AFFICHABLE unique : vérité (source_millesime, composée) → sinon repli registre (compat).
        _mill_verite = _composer_mill(r["source_millesime"], source_horizon_at=r["source_horizon_at"],
                                      dernier_vu=r["dernier_vu"], last_sync_at=r["last_sync_at"])
        _rt = _rt_mod.RESERVOIR_TABLES.get(_cetats.slug_reservoir(r["name"]) or "")
        _millesime = _mill_verite or ((_rt.millesime or None) if _rt else None)
        # VERIF-FIX-1 (Q2) — échéance de revue : seulement pour les sources de la carte, sur l'âge réel.
        _ech_info = (_ech.echeance_pour(r["name"], r["source_millesime"], r["source_horizon_at"])
                     if r["id"] in _couche_sids else {"echeance": None, "a_verifier": False})
        reservoirs.append({
            "a_verifier": a_verifier,
            "echeance": _ech_info["echeance"].isoformat() if _ech_info["echeance"] else None,
            "echeance_depassee": _ech_info["a_verifier"],
            "dernier_controle": _dernier_controle.isoformat() if _dernier_controle else None,
            "id": r["id"], "nom": r["name"], "producteur": r["provider"],
            # COCKPIT-1b (point 6) — le RÉFÉRENTIEL interne (lu par la pompe, montré dans le Circuit)
            # n'est PAS en vitrine : la page Sources l'écarte de son segment « Vitrine » (compté 99).
            "interne": (r["status"] or "").lower() == "interne",
            "famille": r["category"] or "aucune", "millesime": _millesime,
            "ingere_le": r["last_sync_at"].isoformat() if r["last_sync_at"] else None,
            "mode": mode, "cadence_jours": r["cadence_attendue_jours"],
            "cadence_statut": r["cadence_statut"],
            "vanne": ({"type": "injecter", "label": vanne["label"]} if vanne else
                      {"type": "depot"} if mode == "depot_manuel" else
                      {"type": "aucune", "motif": "interrogée en direct"} if mode == "en_direct" else
                      # CIRCUIT-P6 (tâche 2) — sans millésime : « à jour par construction » + la raison écrite.
                      {"type": "aucune", "motif": "à jour par construction — "
                       + _cetats.raison_sans_millesime(r["name"])} if mode == "sans_millesime" else
                      {"type": "aucune", "motif": "aucun job d'ingestion identifié"}),
            "veille": ({"methode": r["methode"], "statut": r["dernier_statut"],
                        "passage": r["dernier_passage_at"].isoformat() if r["dernier_passage_at"] else None,
                        "vu": r["dernier_vu"], "actif": r["actif"],
                        "echecs_consecutifs": r["echecs_consecutifs"],
                        "cadence_heures": r["cadence_heures"],
                        "dernier_message": r["dernier_message"],
                        "rappel_jours": r["rappel_jours"]} if r["methode"] else None),
            "filtre": _filtre_du(r["name"]),
            # CIRCUIT-P6 (tâche 2) — la RAISON ÉCRITE du « à jour par construction » d'une source sans
            # millésime, portée à part de la vanne (une source ré-ingérable garde son bouton Injecter).
            "sans_millesime": (_cetats.raison_sans_millesime(r["name"])
                               if mode == "sans_millesime" else None),
            # INJECTION-SOLIDE-1 — l'EFFET par défaut = « lue directement » ; relevé à « entre dans le
            # classement » plus bas pour les sources du score/cascade (liste fermée sources_du_score).
            "effet": _maj.effet(False),
        })
    # ── CIRCUIT-6 lot 2 (G2) — le REMPLISSAGE mesuré sur les 12 témoins du jour : chaque
    # réservoir porte sa mesure, et une source branchée mais VIDE (signature DPE) porte le
    # drapeau `invisible` → etat_reservoir la sort ROUGE « INVISIBLE — branchée mais vide ».
    try:
        from ..registre import remplissage as _rempl
        _mesures = _rempl.mesurer_vitrine(c, rapide=True)
        # CIRCUIT-6 lot 3 (G3) — chaque réservoir dit ce qu'il nourrit au score/cascade.
        from ..circuit_garanties import sources_du_score as _sds
        _score = _sds()
        from ..circuit_etats import NOM_VERS_SLUG as _nvs
        for rv in reservoirs:
            _slug = _nvs.get(rv["nom"], "")
            m = _mesures.get(_slug)
            if m:
                rv["remplissage"] = {k: m[k] for k in ("type", "remplis", "n_temoins", "quasi_vide")}
                if m["quasi_vide"]:
                    rv["invisible"] = True
            if _slug in _score:
                rv["score"] = _score[_slug]
                # INJECTION-SOLIDE-1 — source du classement : son effet le dit (déclenche un calcul).
                rv["effet"] = _maj.effet(True)
        # CIRCUIT-6 lot 6 (G6) — le sens source → app : les fichiers lecteurs, calculés.
        from ..circuit_garanties import lecteurs_par_slug as _lps
        _lect = _lps()
        for rv in reservoirs:
            fs = _lect.get(_nvs.get(rv["nom"], ""))
            if fs:
                rv["lecteurs"] = fs
    except Exception:  # noqa: BLE001 — la page ne casse jamais sur la mesure
        pass
    return reservoirs


def _sources_changees_depuis(reservoirs: list[dict], run_date: str | None) -> list[dict]:
    """INJECTION-SOLIDE-1 — les sources dont la version a AVANCÉ depuis le calcul du run servi
    (`ingere_le` postérieur à `run_date`). Chacune `{nom, dans_le_score}` : dans_le_score = la source
    nourrit le classement (score/cascade — `rv["score"]` posé par _assembler_reservoirs). Sans date de
    run (base de test) : liste vide — jamais de faux positif. Comparaison par datetime (pas de tri
    lexical fragile sur des fuseaux différents)."""
    from datetime import datetime as _dt
    if not run_date:
        return []
    def _parse(s):
        try:
            return _dt.fromisoformat(str(s).replace("Z", "+00:00"))
        except (ValueError, TypeError):
            return None
    ref = _parse(run_date)
    if ref is None:
        return []
    out: list[dict] = []
    for rv in reservoirs:
        ing = _parse(rv.get("ingere_le"))
        if ing is not None and ing > ref:
            out.append({"nom": rv.get("nom"), "dans_le_score": bool(rv.get("score"))})
    return out


#: CIRCUIT-P4 (lot 3) — statut technique → libellé français du segment « Hors vitrine ».
_STATUT_HORS_VITRINE = {
    "alias": "alias", "retiree": "retirée", "hub": "hub", "interne": "interne",
    "partenariat_requis": "à obtenir",
}


def _sources_hors_vitrine(c) -> list[dict]:
    """CIRCUIT-P4 (lot 3) — les sources du catalogue qui ne sont PAS en vitrine (alias, retirées,
    internes, hubs, à obtenir/demander), chacune avec son statut, SA RAISON en français et la date
    de la décision — rien n'y est masqué (mandat)."""
    from ..sources_catalog import WHERE_AFFICHEES, masquees_param
    noms = {r[0]: r[1] for r in c.execute(text("SELECT id, name FROM data_sources")).all()}
    rows = c.execute(text(
        "SELECT id, name, category, status, alias_de, retiree_raison, technical_notes, updated_at"
        f" FROM data_sources WHERE NOT ({WHERE_AFFICHEES}) AND lower(status) <> 'interne'"
        " ORDER BY status, name"), {"masquees": masquees_param()}).mappings().all()

    def raison(r: dict) -> str:
        st = (r["status"] or "").lower()
        if st == "alias":
            cible = noms.get(r["alias_de"])
            return (f"même donnée que « {cible} », qui fait foi" if cible
                    else "doublon d'une source en vitrine")
        if st == "retiree":
            return (r["retiree_raison"] or (r["technical_notes"] or "retirée")[:140]).strip()
        if st == "hub":
            return "canal d'accès (hub) — pas une donnée propre"
        if st == "partenariat_requis":
            return (r["technical_notes"] or "donnée sous convention / demande à instruire")[:140].strip()
        return (r["technical_notes"] or st)[:140].strip()

    out = []
    for r in rows:
        out.append({
            "id": r["id"], "nom": r["name"], "famille": r["category"] or "aucune",
            "statut": (r["status"] or "").lower(),
            "statut_label": _STATUT_HORS_VITRINE.get((r["status"] or "").lower(), r["status"]),
            "raison": raison(dict(r)),
            "depuis": r["updated_at"].isoformat() if r["updated_at"] else None,
        })
    return out


#: CIRCUIT-P7 (lot 1) — les méthodes de veille qui sont de VRAIES sondes (amont interrogeable la nuit).
_METHODES_SONDE = ("api", "page", "entete", "temoin")


def circuit_taches_a_effectuer() -> int | None:
    """CIRCUIT-P7 (lot 4) — LE MÊME compteur que l'onglet « À faire » du Circuit, pour la tuile
    « tâches à effectuer » du Pilotage (lecture, jamais un recompte propre). Il assemble les MÊMES
    ingrédients que /admin/circuit avec les MÊMES fonctions (etat_reservoir, hors_moteur_de, verrous)
    et délègue le compte à `circuit_resume.total_a_faire` → l'invariant tient par construction."""
    from .. import bascule_flux, circuit_etats as _etats, circuit_resume as _resume
    from .. import circuit_verrous as _vm, runs
    from ..db import engine, session_scope
    from ..registre import CHIFFRES, ROBINETS
    try:
        with engine().begin() as c:
            reservoirs = _assembler_reservoirs(c)
            for r in reservoirs:
                r["etat"] = list(_etats.etat_reservoir(r))
            n_ecarts = c.execute(text(
                "SELECT count(*) FROM circuit_ecarts WHERE statut = 'ouvert'")).scalar() or 0
            try:
                verrous = _vm.synthese_pour_page(c)
            except Exception:  # noqa: BLE001 — pas de verrous joués : 0 cassé
                verrous = {}
        chiffres = {cid: {"calcul": ch.calcul} for cid, ch in CHIFFRES.items()}
        fuites_rob = [{"id": rid} for rid, rb in ROBINETS.items()
                      if _etats.hors_moteur_de({"chiffres": list(rb.chiffres)}, chiffres)]
        with session_scope() as s:
            runs_list = bascule_flux.runs_termines(s, limit_ecart=0)
            residuel = bascule_flux.residuel_entrees_changees(s)
        candidat = next((rr["label"] for rr in runs_list if rr.get("statut") == "termine"
                         and rr.get("label") != runs.current()), None)
        # DASHBOARD-FIX-1 (point 5) — l'onglet « À faire » compte AUSSI la ligne bloquante
        # « Reconstruire les tuiles » (tuiles périmées vs run servi) et la ligne « Calculer »
        # enrichie du registre (circuit_dependance). Pour que ce compteur (tuile Pilotage) soit le
        # MÊME nombre, on passe les mêmes ingrédients : sinon une bascule laissant les tuiles en
        # arrière faisait diverger Pilotage (5) et onglet (9).
        tuiles_af = None
        try:
            from .tiles import tuiles_etat as _tuiles_etat
            with session_scope() as _st:
                _te = _tuiles_etat(_st)
            if _te.get("perime"):
                tuiles_af = {"perime": True}
        except Exception:  # noqa: BLE001 — pas de tuiles (base de test) : pas de ligne
            tuiles_af = None
        calculer_af = None
        try:
            from .. import circuit_dependance as _dep
            with session_scope() as _sd:
                _rd = _sd.execute(text(
                    "SELECT computed_at_max FROM residuel_runs WHERE is_served LIMIT 1")).scalar()
            _rd = _rd.isoformat() if _rd else None
            calculer_af = _dep.calculer_ligne(reservoirs, run_servi_date=_rd,
                                              plu_changees=_dep.plu_regles_changees(_rd), residuel=residuel)
        except Exception:  # noqa: BLE001 — chaîne résiduel absente : on retombe sur le signal résiduel
            calculer_af = None
        return _resume.total_a_faire(
            reservoirs, fuites_robinets=fuites_rob, ecarts=[None] * int(n_ecarts),
            verrous=verrous, candidat=candidat, residuel=residuel,
            calculer=calculer_af, tuiles=tuiles_af)
    except Exception:  # noqa: BLE001 — la tuile Pilotage ne casse jamais la page (inconnu → None)
        return None


def carte_sonde(reservoirs: list[dict], nouvelles: int) -> dict:
    """CIRCUIT-P7 (lot 1) — LA CARTE « Sonde de nuit » de l'onglet Sources : cadence, dernier passage,
    interrogées / en panne / nouvelles versions vues. Lue des réservoirs DÉJÀ assemblés (veille + état) ;
    le front ne recompte rien. `nouvelles` vient de `compter_etats` (même chiffre que la pastille)."""
    sondables = [r for r in reservoirs
                 if (r.get("veille") or {}).get("methode") in _METHODES_SONDE
                 and (r["veille"].get("actif") is not False)]
    passages = [r["veille"]["passage"] for r in sondables if r["veille"].get("passage")]
    dernier = max(passages) if passages else None
    en_panne = sum(1 for r in sondables
                   if r["veille"].get("statut") in ("injoignable", "illisible")
                   and int(r["veille"].get("echecs_consecutifs") or 0) >= 3)
    return {"cadence": "03:00 UTC (07:00 Réunion) chaque nuit", "interrogeables": len(sondables),
            "dernier_passage": dernier, "interrogees": len(sondables),
            "en_panne": en_panne, "nouvelles": nouvelles}


def carte_agents(c, plafond_eur: float) -> dict:
    """CIRCUIT-P7 (lot 1) — LA CARTE « Agents » : dernier passage (le lot d'agents le plus récent du
    journal), coût du LEDGER (`ia_log`, agent_source, hors web_search), nouvelles versions trouvées,
    plafond, cadence 15 j. Le coût est celui du ledger sur la fenêtre du passage — jamais estimé."""
    dernier, n, nouvelles, cout = None, 0, 0, None
    try:
        row = c.execute(text(
            "SELECT max(ts) AS fin, min(ts) AS debut, count(*) AS n,"
            " sum((resultat IN ('nouvelle_version', 'nouvelle'))::int) AS nouvelles"
            " FROM circuit_journal WHERE geste = 'agent'"
            " GROUP BY COALESCE(lot, 'row:' || id::text) ORDER BY max(ts) DESC LIMIT 1")).mappings().first()
        if row:
            dernier = row["fin"].isoformat() if row["fin"] else None
            n = int(row["n"] or 0)
            nouvelles = int(row["nouvelles"] or 0)
            try:
                cv = c.execute(text(
                    "SELECT COALESCE(sum(cout_eur), 0) FROM ia_log WHERE kind = 'agent_source'"
                    " AND ts BETWEEN :a AND :b"), {"a": row["debut"], "b": row["fin"]}).scalar()
                cout = round(float(cv), 2) if cv is not None else None
            except Exception:  # noqa: BLE001 — pas de ledger (base sans ia_log) : coût inconnu
                cout = None
    except Exception:  # noqa: BLE001 — pas de journal : carte vide (jamais un crash)
        pass
    # CORRECTIFS-1 B5 — plus de plafond « 5 € par passage » : chaque agent est borné par son plafond
    # de tokens (B4). `actif` ne dépend plus d'un plafond configuré ; l'envoi est gouverné par le
    # crédit API (vérifié à l'envoi). `plafond_eur` = None → le front n'affiche plus de ligne plafond.
    from ..ai import core as _ai
    try:
        actif = _ai.has_key()
    except Exception:  # noqa: BLE001
        actif = True
    return {"dernier_passage": dernier, "sources": n, "cout_eur": cout, "nouvelles": nouvelles,
            "cadence": "tous les 15 jours (dimanche)",   # CIRCUIT-P7 — cron une semaine sur deux
            "prochain_dimanche": prochain_dimanche_quinzaine(),
            "plafond_eur": None, "actif": actif,
            "cle_env": None,
            "credit_eur": None, "credit_url": "https://console.anthropic.com/settings/billing"}


def prochain_dimanche_quinzaine() -> str:
    """Le prochain dimanche d'un cycle de 15 jours (semaine ISO paire) — ce que la carte Agents annonce."""
    from datetime import datetime as _dt, timedelta as _td, timezone as _tz
    from ..jobs import semaine_agents
    base = _dt.now(tz=_tz.utc).date()
    for k in range(1, 22):
        d = base + _td(days=k)
        if d.weekday() == 6 and semaine_agents(d):   # dimanche (6) d'une semaine « on »
            return d.isoformat()
    return (base + _td(days=14)).isoformat()


@router.get("/admin/coherence")
def admin_coherence(request: Request) -> dict:
    """COHERENCE-FIX-1 (lot G) — l'onglet « Cohérence » de la page Données : les derniers passages
    du banc (nombre de notions comparées, écarts par gravité, erreurs lecteur), le dernier fichier
    ECARTS.csv, et le nombre de témoins golden posés."""
    from .auth import exiger_admin
    exiger_admin(request)
    from pathlib import Path
    from ..coherence_journal import derniers_passages, ECARTS_CSV
    from ..db import session_scope as _ss
    with _ss() as s:
        passages = derniers_passages(s)
    golden_dir = Path(__file__).resolve().parents[3] / "tests" / "golden" / "coherence"
    n_golden = len(list(golden_dir.glob("*.json"))) if golden_dir.exists() else 0
    # SOLIDITE-1 (Lot 2) — le banc des 25 gardes CHASSE-DONNÉES (joué chaque nuit par coherence-banc)
    # est consultable ICI même (page Données), à côté de la cohérence multi-lecteurs.
    try:
        from ..chasse_journal import derniers_passages as _chasse_passages
        with _ss() as s:
            chasse = _chasse_passages(s)
    except Exception:  # noqa: BLE001 — la page ne casse jamais sur l'historique chasse
        chasse = []
    return {"passages": passages,
            "fichier_ecarts": str(ECARTS_CSV),
            "golden_temoins": n_golden,
            "chasse": chasse,
            "commande": "labuse coherence [--ile] · accepter une dérive : labuse coherence --accepter"}


@router.get("/admin/chasse")
def admin_chasse(request: Request) -> dict:
    """SOLIDITE-1 (Lot 2) — l'historique du banc des 25 gardes CHASSE-DONNÉES (joué chaque nuit par
    `coherence-banc`, en-process contre la prod) : par passage, OK/ECART/SKIP et le détail des écarts
    (garde + parcelle témoin). Tout écart a déjà ouvert un incident (page Pilotage / mail)."""
    from .auth import exiger_admin
    exiger_admin(request)
    from ..chasse_journal import derniers_passages
    from ..db import session_scope as _ss
    with _ss() as s:
        passages = derniers_passages(s, n=30)
    return {"passages": passages,
            "commande": "labuse jobs run coherence-banc (joue cohérence + les 25 gardes chasse)"}


@router.get("/admin/verite-sources")
def admin_verite_sources(request: Request) -> dict:
    """SOLIDITE-1 (Lot 5) — l'historique du contrôle mensuel « vérité face aux sources » : par passage,
    vrai/faux/non-vérifiable et le détail des écarts servi↔source officielle (parcelle + les deux valeurs)."""
    from .auth import exiger_admin
    exiger_admin(request)
    from ..verite_sources import derniers_passages
    from ..db import session_scope as _ss
    with _ss() as s:
        passages = derniers_passages(s, n=24)
    return {"passages": passages,
            "commande": "labuse ops verite-sources (20 parcelles au hasard vs sources officielles)"}


@router.get("/admin/circuit")
def admin_circuit(request: Request) -> dict:
    """CIRCUIT-1 (lot 5.1) — LA structure de la page Circuit, calculée EN DIRECT et en UN appel :
    réservoirs (catalogue + veille + mode/cadence lot 1.7 + vanne 5.3), pompe (manifeste lot 3 +
    runs + garde résiduel), robinets/chiffres/arêtes (le REGISTRE, code = vérité), fuites ouvertes
    (circuit_ecarts), eau ancienne, dernier contrôle (circuit_controles), compteurs du bandeau.
    Remplace la fourmilière (/admin/flux) + l'onglet Mise à jour pour le front Circuit.tsx."""
    from .auth import exiger_admin
    exiger_admin(request)
    from .. import bascule_flux, manifeste, registre, runs
    from ..db import engine, session_scope
    from ..registre import CHIFFRES, ROBINETS

    with engine().begin() as c:
        # ── réservoirs : catalogue affiché + veille + mode/cadence + vanne + filtre (helper) ──
        reservoirs = _assembler_reservoirs(c)
        # COCKPIT-1b (point 6) — le compteur VITRINE canonique (99), le MÊME que /sources et l'accueil.
        # Les réservoirs du Circuit incluent en plus le référentiel INTERNE (lu par la pompe) : on ne
        # confond plus « vitrine » (99) avec « réservoirs admin » (100).
        from .. import sources_catalog as _srccat
        _vitrine_n = _srccat.compter_vitrine(c)
        # COUVERTURE-24 — le nombre CLIENT (règle unique `compter_sources`) servi à côté de la vitrine admin.
        try:
            _comptees_n = _srccat.compter_sources(c)
        except Exception:  # noqa: BLE001
            _comptees_n = None
        # ── CIRCUIT-P4 (lot 3) — le segment « Hors vitrine » de l'onglet Sources (raison en clair) ──
        try:
            hors_vitrine = _sources_hors_vitrine(c)
        except Exception:  # noqa: BLE001 — la page ne casse jamais sur le hors-vitrine
            hors_vitrine = []
        # ── fuites ouvertes + eau ancienne + dernier contrôle (lot 4) ──
        try:
            fuites = [dict(x) for x in c.execute(text(
                "SELECT chiffre_id, cle, robinet_a, valeur_a, robinet_b, valeur_b, cause, depuis,"
                "       robinet_a_id, robinet_b_id, COALESCE(type, 'nombre') AS type"
                " FROM circuit_ecarts WHERE statut = 'ouvert' ORDER BY depuis DESC")).mappings()]
            soldes = c.execute(text(
                "SELECT count(*) FROM circuit_ecarts WHERE statut = 'solde'")).scalar() or 0
            eau = [dict(x) for x in c.execute(text(
                "SELECT chiffre_id, robinet, tampon, attendu, mecanisme, statut FROM circuit_eau_ancienne"
                " WHERE ts = (SELECT max(ts) FROM circuit_eau_ancienne) OR"
                "       id IN (SELECT max(id) FROM circuit_eau_ancienne GROUP BY chiffre_id, robinet)"
                " ORDER BY id DESC LIMIT 40")).mappings()]
            controle = c.execute(text(
                "SELECT ts, fuites_ouvertes, eau_ancienne, robinets_couverts, robinets_non_couverts,"
                " duree_s FROM circuit_controles ORDER BY id DESC LIMIT 1")).mappings().first()
        except Exception:  # noqa: BLE001 — tables de sonde pas encore créées (avant 1er passage)
            fuites, soldes, eau, controle = [], 0, [], None
        # ── journal récent (3.6) ──
        try:
            journal = [dict(x) for x in c.execute(text(
                "SELECT ts, geste, cible, par, resultat FROM circuit_journal"
                " ORDER BY id DESC LIMIT 12")).mappings()]
        except Exception:  # noqa: BLE001
            journal = []

    # ── pompe : manifeste (lot 3) + runs + garde résiduel ──
    with session_scope() as s:
        m = manifeste.lire() or manifeste.construire_depuis_pointeurs(s)
        runs_list = bascule_flux.runs_termines(s, limit_ecart=0)
        residuel = bascule_flux.residuel_entrees_changees(s)

    # ── robinets / chiffres / arêtes : LE REGISTRE (le code est la vérité) ──
    aretes = registre.aretes()
    # lot 5.1 — chaque donnée porte son TYPE et son tampon de fabrication (table, fabrication,
    # domaine, réservoirs, en_attente) : la fiche du bas groupe par type, une couche montre
    # d'où viennent ses tuiles.
    chiffres = {cid: {"libelle": ch.libelle, "unite": ch.unite, "niveau": ch.niveau,
                      "moteur": ch.moteur, "portee": ch.portee, "calcul": ch.calcul,
                      "definition": ch.definition, "type": ch.type, "table": ch.table,
                      "fabrication": ch.fabrication,
                      "domaine": list(ch.domaine) if ch.domaine else None,
                      "reservoirs": list(ch.reservoirs), "en_attente": ch.en_attente}
                for cid, ch in CHIFFRES.items()}
    # CIRCUIT-6 lot 6 (G6) — les DEUX SENS calculés : chaque robinet porte ses SOURCES
    # (union des réservoirs de ses chiffres), chaque réservoir portera ses LECTEURS (plus bas).
    from ..registre import CHIFFRES as _CH_G6
    robinets = [{"id": rid, "categorie": r.categorie, "nom": r.nom, "parent": r.parent,
                 "route": r.route, "chiffres": list(r.chiffres), "hors_registre": r.hors_registre,
                 "sources": sorted({s for cid in r.chiffres
                                    for s in getattr(_CH_G6.get(cid), "reservoirs", ())})}
                for rid, r in ROBINETS.items()]

    # ── CIRCUIT-P (lot 1) — familles/catégories d'affichage, état unique (couleur+libellé),
    #    ce que chaque réservoir alimente (via son slug registre) : le front ne recalcule rien. ──
    from .. import circuit_etats as _etats, circuit_taches as _taches
    _r2c: dict[str, list[str]] = {}
    _c2r: dict[str, list[str]] = {}
    for _res_slug, _cid in aretes["reservoir_vers_chiffre"]:
        _r2c.setdefault(_res_slug, []).append(_cid)
    for _cid, _rid in aretes["chiffre_vers_robinet"]:
        _c2r.setdefault(_cid, []).append(_rid)
    # CIRCUIT-P2 (lot 3.3) — les réservoirs qu'un agent visite en ce moment passent mauve.
    _en_route = _taches.reservoirs_en_route()
    for r in reservoirs:
        slug = _etats.slug_reservoir(r["nom"])
        r["slug"] = slug
        _cids = _r2c.get(slug or "", [])
        r["chiffres_ids"] = sorted(set(_cids))
        r["taps"] = sorted({rid for cid in _cids for rid in _c2r.get(cid, [])})
        r["agent_en_cours"] = r["id"] in _en_route
        r["etat"] = list(_etats.etat_reservoir(r))
        # CIRCUIT-P3 (lot 3.1) — le « à regarder » est décidé UNE fois, ici (ko_reservoir) ; le front
        # ne reclasse plus de son côté (il lit `ko`). Plus de chemin parallèle qui puisse diverger.
        r["ko"] = _etats.ko_reservoir(*r["etat"])
    # CIRCUIT-P3 (lot 2.1) — fuite/eau se rattachent au robinet par le CHIFFRE (les colonnes
    # robinet_* des tables sont des libellés, pas des ids). Une SEULE dérivation, partagée par l'état
    # des robinets ET par le Résumé → les deux comptent exactement les mêmes robinets.
    _chiffres_par_rob = {rb["id"]: rb["chiffres"] for rb in robinets}
    _fuite_rob, _eau_rob = _etats.robinets_touches(fuites, eau, _chiffres_par_rob)
    # CIRCUIT-4 (lot 5.2/5.3) — chaque donnée porte sa RÈGLE (classe, verdict, référence) lue des
    # fiches ; les robinets en « écart à la règle » entrent dans l'état (rouge) ET au Résumé ; les
    # « choix à confirmer » n'alimentent QUE la ligne grise « À décider » (décision d'autonomie :
    # ne pas griser la moitié du diagramme pour des choix non bloquants — écrite au CR).
    from .. import regles as _regles
    for _cid in chiffres:
        chiffres[_cid]["regle"] = _regles.pour_api(_cid)
    _verdicts_rob = _regles.robinets_par_verdict(_chiffres_par_rob)
    _ctx = {"fuite_robinets": _fuite_rob, "eau_ancienne_robinets": _eau_rob,
            "ecart_regle_robinets": _verdicts_rob["ecart"], "chiffres": chiffres}
    for rb in robinets:
        rb["hors_moteur"] = _etats.hors_moteur_de(rb, chiffres)
        rb["etat"] = list(_etats.etat_robinet(rb, _ctx))
        rb["ko"] = _etats.ko_robinet(*rb["etat"])      # décidé une fois (source unique, lot 3.1)
    _fam: dict[str, list] = {}
    for r in reservoirs:
        _fam.setdefault(_etats.famille_affichage(r["famille"]), []).append(r["id"])
    familles = [{"nom": nom, "ids": _fam[nom]} for nom in _etats.FAMILLES_ORDRE if nom in _fam]
    familles += [{"nom": nom, "ids": ids} for nom, ids in _fam.items()
                 if nom not in _etats.FAMILLES_ORDRE]
    _cat: dict[str, list] = {}
    for rb in robinets:
        _cat.setdefault(rb["categorie"], []).append(rb["id"])
    categories = [{"slug": s, "nom": lib, "ids": _cat[s]} for s, lib in _etats.CATEGORIES_ORDRE
                  if s in _cat]
    categories += [{"slug": s, "nom": _etats.categorie_affichage(s), "ids": ids}
                   for s, ids in _cat.items() if s not in _etats.CATEGORIE_LIBELLE]

    # CIRCUIT-P2 (lot 2.2) — les nombres de base (réservoirs 68 + partition, robinets) viennent de
    # la fonction UNIQUE circuit_etats.compteurs() ; on y ajoute les compteurs dérivés des données.
    compteurs = {
        **_etats.compteurs(reservoirs, robinets),
        "surveilles": sum(1 for r in reservoirs if r["veille"]
                          and r["veille"]["methode"] in ("api", "page", "entete", "temoin")
                          and r["veille"]["actif"] is not False),
        "vannes": sum(1 for r in reservoirs if r["vanne"]["type"] == "injecter"),
        "chiffres": len(chiffres),
        "fuites_ouvertes": len(fuites), "fuites_soldees": int(soldes),
        # lot 5.3 — les pastilles comptent AUSSI par type (classe/géométrie comme les nombres)
        "fuites_classe": sum(1 for f in fuites if f.get("type") == "classe"),
        "fuites_geometrie": sum(1 for f in fuites if f.get("type") == "geometrie"),
        "eau_ancienne_ouverte": sum(1 for x in eau if x["statut"] == "ouvert"),
        # DASHBOARD-FIX-1 (point 6) — UN SEUL moteur d'état : « jamais vérifiées » se compte sur le
        # libellé déjà posé par etat_reservoir (= la pastille Sources = /admin/sources), jamais sur un
        # prédicat propre (`not veille`) qui en inventait un troisième chiffre.
        "jamais_verifies": sum(1 for r in reservoirs
                               if (r.get("etat") or ["", ""])[1] == "jamais vérifiée"),
        "a_verifier": sum(1 for r in reservoirs if r.get("a_verifier")),
        # CIRCUIT-3 lot 5.2 — pastilles du filtre : sources en quarantaine / avec avertissements.
        "filtres_quarantaine": sum(1 for r in reservoirs
                                   if (r.get("filtre") or {}).get("verdict") == "quarantaine"),
        "filtres_avertissements": sum(1 for r in reservoirs
                                      if (r.get("filtre") or {}).get("verdict") == "avertissements"),
    }
    # ── CIRCUIT-P (lot 1.1) — le RÉSUMÉ, composé côté serveur (le front ne recalcule rien) ──
    from .. import circuit_resume as _resume
    _candidat = next((rr["label"] for rr in runs_list if rr.get("statut") == "termine"
                      and rr.get("label") != runs.current()), None)
    # CIRCUIT-5 (lot 6.2) — la synthèse des verrous à coût page (dernier passage journalisé
    # + orphelines/muets immédiats) : le Résumé la REND, jamais il ne rejoue les verrous.
    from .. import circuit_verrous as _verrous_mod
    try:
        with engine().begin() as _c2:
            _verrous = _verrous_mod.synthese_pour_page(_c2)
    except Exception:  # noqa: BLE001 — page jamais bloquée par la synthèse
        _verrous = None
    # CRON-1 lot 2 (G8) — les sources que personne ne contrôle, pour la ligne rouge NOMMÉE du Résumé.
    try:
        from .. import circuit_garanties as _garanties
        with engine().begin() as _c3:
            _sans_controle = _garanties.sources_sans_controle(_c3)
    except Exception:  # noqa: BLE001 — la ligne G8 ne bloque jamais la page
        _sans_controle = []
    resume = _resume.composer(reservoirs, robinets, compteurs=compteurs, residuel=residuel,
                              run_servi=runs.current(), candidat=_candidat,
                              fuite_robinets=_fuite_rob, eau_robinets=_eau_rob,
                              regles_ecart=sorted(_verdicts_rob["ecart"]),
                              regles_choix=sorted(_verdicts_rob["choix"]),
                              verrous=_verrous, sources_sans_controle=_sans_controle)
    # ── CIRCUIT-P4 (lot 2) — l'onglet « À FAIRE » : la liste ordonnée des cinq gestes possibles.
    #    Le compte par état (lot 1) alimente la ligne « Rien d'autre » ; le contexte (dernière sonde)
    #    et la dépendance injection→recalcul (lot 4, `_calculer_af`) enrichissent la ligne Calculer. ──
    # COCKPIT-1b (point 6) — les COMPTES d'état (badge, segment, pastilles) portent sur la VITRINE
    # SEULE (99) : le référentiel interne reste dans `reservoirs` (le Circuit le montre) mais ne compte
    # pas comme une source vitrine. `vitrine` (= compter_vitrine, cross-check) reste servi explicitement.
    _etats_compte = _etats.compter_etats([r for r in reservoirs if not r.get("interne")])
    _etats_compte["vitrine"] = _vitrine_n
    _etats_compte["comptees"] = _comptees_n
    _passages = [r["veille"]["passage"] for r in reservoirs
                 if r.get("veille") and r["veille"].get("passage")]
    _derniere_sonde = max(_passages) if _passages else None
    _contexte_af = (f"dernière sonde {_derniere_sonde[:16].replace('T', ' ')}"
                    if _derniere_sonde else "aucune sonde passée encore")
    # ── CIRCUIT-P4 (lot 4) — la règle injection → recalcul, dérivée du registre (moteurs.csv) :
    #    une source qui nourrit le résiduel/scoring injectée depuis le run servi, ou un commit qui
    #    change les règles PLU, fait apparaître la ligne « Calculer » (avec ce que ça touche). ──
    from .. import circuit_dependance as _dep
    try:
        with session_scope() as _sd:
            _run_date = _sd.execute(text(
                "SELECT computed_at_max FROM residuel_runs WHERE is_served LIMIT 1")).scalar()
        _run_date = _run_date.isoformat() if _run_date else None
    except Exception:  # noqa: BLE001 — chaîne résiduel absente (base de test) : pas de date de run
        _run_date = None
    _plu_chg = _dep.plu_regles_changees(_run_date)
    _calculer_af = _dep.calculer_ligne(reservoirs, run_servi_date=_run_date,
                                       plu_changees=_plu_chg, residuel=residuel)
    # ── CIRCUIT-P7 (lot 4) — l'INVARIANT : chaque pastille non verte a sa ligne. Les FUITES (robinets
    #    lisant hors moteur) et les ÉCARTS (circuit_ecarts ouverts, = `fuites`) deviennent des lignes
    #    « Décider » (c'était le bug). Trois dates sous le titre : sonde · contrôle du circuit · agents.
    _fuites_rob = [{"id": rb["id"], "nom": rb["nom"]} for rb in robinets if rb.get("hors_moteur")]
    _iso = lambda v: (v.isoformat() if hasattr(v, "isoformat") else v)  # noqa: E731
    _controle_ts = _iso(controle["ts"]) if controle else None
    _agents_ts = next((_iso(j["ts"]) for j in journal if j.get("geste") == "agent"), None)
    _dates_af = {"sonde": _derniere_sonde, "controle": _controle_ts, "agents": _agents_ts}
    # ── ALGO-FIX-1 (point 4) — état des TUILES : périmées si bâties sur un autre run que le servi (ou
    #    avant le dernier re-score/résiduel). Alimente la ligne « À faire » BLOQUANTE « Reconstruire les
    #    tuiles » (composer), miroir de /map/tiles/meta.perime que lit la carte. ──
    # COHERENCE-FIX-1 (lot A) — le prédicat est UNIQUE (`tiles.tuiles_etat`), partagé avec
    # /map/tiles/meta et /sante/fraicheur : plus deux définitions de « périmé ».
    _tuiles_af = None
    try:
        from .tiles import tuiles_etat as _tuiles_etat
        with session_scope() as _st:
            _te = _tuiles_etat(_st)
        if _te.get("perime"):
            _tuiles_af = {k: _te.get(k) for k in ("perime", "run_carte", "run_servi", "motif", "carte_le")}
    except Exception:  # noqa: BLE001 — pas de tuiles (base de test) : pas de ligne
        _tuiles_af = None
    a_faire = _resume.composer_a_faire(
        reservoirs, residuel=residuel, candidat=_candidat, run_servi=runs.current(),
        verrous=_verrous, fuites_robinets=_fuites_rob, ecarts=fuites,
        etats_compte=_etats_compte, contexte=_contexte_af, dates=_dates_af,
        calculer=_calculer_af, tuiles=_tuiles_af)
    # ── CIRCUIT-6 — les sept garanties, jouées côté serveur (le front les REND, lot 8) +
    # le catalogue calculé (G1 : 116 en base / 95 en vitrine, jamais gravé) + les doublons.
    from dataclasses import asdict as _asdict
    from .. import circuit_garanties as _garanties_mod
    try:
        with engine().begin() as _c3:
            _garanties = [_asdict(g) for g in _garanties_mod.jouer_garanties(_c3)]
            _catalogue = _garanties_mod.catalogue_compteurs(_c3)
            _doublons = _garanties_mod.detecter_doublons(_c3)
    except Exception:  # noqa: BLE001 — page jamais bloquée par les garanties
        _garanties, _catalogue, _doublons = None, None, None
    # ── DASHBOARD-4 (D1) — les compteurs de la page = ceux des verrous, chacun LU de SA fonction
    #    (jamais un compte propre au front) : N sources vitrine (V2a lit catalogue.vitrine), 55 couches
    #    (V7a lit couches_tuyau.registre), 266 données (registre.donnees), 22 verrous, 8 garanties. ──
    try:
        from ..api import couches_tuyau as _tuyau
        from ..registre.donnees import DONNEES as _DONNEES
        _n_couches = len(_tuyau.registre())
        _n_donnees = len(_DONNEES)
    except Exception:  # noqa: BLE001 — la page ne casse jamais sur ce décompte
        _n_couches = _n_donnees = None
    compteurs_coherence = {
        "sources_vitrine": (_catalogue or {}).get("vitrine") if _catalogue else None,
        "couches": _n_couches,
        "donnees": _n_donnees,
        "verrous": len(_verrous_mod.VERROUS),
        "garanties": len(_garanties) if _garanties is not None else None,
    }
    # CORRECTIFS-1 B5 — plus de plafond « 5 € par passage » (chaque agent borné par ses tokens, B4).
    # CIRCUIT-P7 (lot 1) — les deux cartes de l'onglet Sources : la Sonde de nuit (interrogées / en
    # panne / nouvelles vues, lues des réservoirs) et les Agents (dernier passage + coût du ledger).
    carte_sonde_data = carte_sonde(reservoirs, _etats_compte.get("nouvelle version", 0))
    try:
        with engine().begin() as _ca:
            agents_info = carte_agents(_ca, 0.0)
    except Exception:  # noqa: BLE001 — la carte Agents ne bloque jamais la page (repli minimal)
        agents_info = {
            "dernier_passage": None, "sources": 0, "cout_eur": None, "nouvelles": 0,
            "prochain_dimanche": None, "plafond_eur": None, "actif": True,
            "cle_env": None, "credit_eur": None,
            "credit_url": "https://console.anthropic.com/settings/billing"}
    # CIRCUIT-P7 — les portées du bouton « Envoyer les agents » (comptes lus, jamais recomptés au
    # front) : la PORTÉE PAR DÉFAUT « sans amont lisible » (= le cron du dimanche), le verrou G8, toute
    # la vitrine. Le coût estimé de chaque portée = son nombre × le coût moyen par source du dernier
    # passage (sinon un défaut prudent). La sonde de nuit (89 amonts lisibles) reste sans coût.
    try:
        from .. import circuit_garanties as _g7
        with engine().begin() as _cp:
            _n_sans_amont = len(_g7.sources_sans_amont(_cp))
    except Exception:  # noqa: BLE001 — indisponible : 0 (la carte ne casse jamais)
        _n_sans_amont = 0
    _n_g8 = len(_sans_controle)
    _n_vitrine = len(reservoirs)
    _par_src = ((agents_info.get("cout_eur") or 0) / agents_info["sources"]
                if agents_info.get("cout_eur") and agents_info.get("sources") else 0.04)
    agents_info.update({"sans_amont": _n_sans_amont, "g8": _n_g8, "vitrine": _n_vitrine,
                        "cout_estime_sans_amont": round(_n_sans_amont * _par_src, 2),
                        "cout_estime_g8": round(_n_g8 * _par_src, 2),
                        "cout_estime_tous": round(_n_vitrine * _par_src, 2)})
    # ── COCKPIT-1 (Lot A) — le Tableau de bord, composé CÔTÉ SERVEUR à partir de ce qui est déjà en
    #    main (à faire, verrous, fuites, tuiles, états sources, run/candidat), + deux lectures légères :
    #    les écarts TOLÉRÉS du dernier banc de cohérence et le registre des jobs (dernier passage de
    #    chacun). L'état PROD (version servie chez les clients) n'est PAS lu ici (appel réseau) : le
    #    front le complète via /admin/cockpit/etat-prod. ──
    from .. import cockpit_resume as _cockpit, config as _config, jobs as _jobs_mod
    try:
        from ..coherence_journal import derniers_passages as _coh_passages
        with session_scope() as _sc:
            _coh = _coh_passages(_sc)
        _ecarts_toleres = int((_coh[0] or {}).get("tolerable") or 0) if _coh else 0
    except Exception:  # noqa: BLE001 — pas de banc encore : 0 écart toléré
        _ecarts_toleres = 0
    try:
        _jobs_list = _jobs_mod.liste()
    except Exception:  # noqa: BLE001 — le registre ne bloque jamais la page
        _jobs_list = []
    # ── COCKPIT-1 (Lot D) — la PROPAGATION : pour chaque réservoir, par où sa donnée passe et si ses
    #    robinets sont à jour (bandeau du Circuit au clic/à la recherche). Règle unique, côté serveur. ──
    _eau_set = set(_eau_rob)
    _tuiles_perime = bool((_tuiles_af or {}).get("perime"))
    # COUVERTURE-24 lot 2 — couverture réelle par commune (registre labuse.couverture), à côté de la
    # fraîcheur. Calculée en arrière-plan au premier affichage (≈ 30 s à froid) puis mémorisée : la page
    # ne bloque jamais (None = « calcul… »).
    try:
        from .. import couverture as _couv
        _cov_src = _couv.resume_par_source_si_pret()
    except Exception:  # noqa: BLE001 — la page admin ne casse jamais sur le registre
        _cov_src = {}
    for _r in reservoirs:
        _r["propagation"] = _cockpit.propagation_reservoir(
            _r, eau_rob=_eau_set, tuiles_perime=_tuiles_perime, chiffres=chiffres)
        if _cov_src is None:
            _r["couverture"] = None                  # calcul en cours → « calcul… »
        elif _r["id"] in _cov_src:
            _r["couverture"] = _cov_src[_r["id"]]    # source sans famille au registre → clé absente « — »
    # ── COCKPIT-1b (point 4) — chaque cache PÉRIMÉ (/sante/fraicheur) devient une carte « Reconstruire »
    #    du Tableau de bord (le bloc « Fraîcheur des caches » quitte Sources). Jamais bloquant. ──
    try:
        from ..fraicheur_caches import etat as _fr_etat
        with session_scope() as _sf:
            _caches_perimes = [c for c in (_fr_etat(_sf).get("caches") or []) if c.get("perime")]
    except Exception:  # noqa: BLE001 — pas de caches lisibles : aucune carte (jamais un crash)
        _caches_perimes = []
    # ── COCKPIT-1b (point 5) — les vigies d'exploitation (sauvegarde, disque, copie externe, /readyz),
    #    qui ont quitté le rail du Pilotage, deviennent des cartes du Tableau de bord quand elles cassent. ──
    try:
        from .. import ops_alertes as _ops
        with session_scope() as _si:
            _incidents = _ops.incidents_ouverts(_si)
    except Exception:  # noqa: BLE001 — table d'incidents absente : aucune carte (jamais un crash)
        _incidents = []
    # ── DONNEES-ETAT-FIX-2 — copie hors-site (Lot B) + test de restauration (Lot A) : marqueurs FICHIER
    #    (indépendants du code déployé), enrichis de l'âge en jours pour la couleur de la carte. ──
    _copie_externe = None
    _restore_test = None
    try:
        from .. import ops_alertes as _ops2
        from datetime import datetime as _dt, timezone as _tz
        _bdir = _config.get_settings().backup_dir
        _seuil = getattr(_config.get_settings(), "copie_externe_seuil_j", 10)
        _ce = _ops2.lire_copie_externe(_bdir)
        if _ce:
            _age = (_dt.now(_tz.utc) - _ce["copie_at"]).days
            _copie_externe = {**_ce, "age_j": _age, "seuil_j": _seuil,
                              "derniere": _ce["copie_at"].astimezone().strftime("%d/%m/%Y"),
                              "copie_at": _ce["copie_at"].isoformat()}
        else:
            _copie_externe = None   # aucune copie connue → carte rouge (géré côté composer)
        _restore_test = _ops2.lire_restore_test(_bdir)
    except Exception:  # noqa: BLE001 — marqueurs absents/illisibles : pas de carte (jamais un crash)
        _copie_externe, _restore_test = None, None
    # ── RADAR-FIX-2 (Lot D) — la carte « Radar » : Données ON / Notifications OFF, dernière capture AUTO
    #    (pige_passes.source='auto'), dernier passage de radar-cycle. ORANGE si pas de capture depuis 48 h. ──
    _radar = None
    try:
        # OPS-NUIT-2 — « dernière capture » = LE compteur canonique de la nuit, PAR PORTAIL
        # (pige_annonces, vérité par portail), identique au résumé du matin et à l'admin Radar. `pages` =
        # l'activité de capture (pige_passes auto) du même soir, exposée à part (diagnostic), jamais
        # additionnée aux nouvelles. Fini les 3 nombres divergents (152 / 119 / pages) pour une même nuit.
        from ..pige.comptage_nuit import comptage_nuit as _comptage_nuit
        with session_scope() as _sr:
            _cn = _comptage_nuit(_sr)
        _cyc = next((j for j in _jobs_list if j.get("nom") == "radar-cycle"), None)
        _cyc_dernier = (_cyc or {}).get("dernier") or {}
        _notifs_on = (_config.get_settings().radar_notifs or "off").strip().lower() == "on"
        _radar = {
            "donnees_on": True,   # les 3 jobs de cycle sont dégelés (Lot C) + la capture alimente pige_passes
            "notifs_on": _notifs_on,
            "capture": None if not _cn.get("captured_at") else {
                "captured_at": _cn["captured_at"],
                "pages": int(_cn.get("pages") or 0),
                "nouvelles": int(_cn.get("nouvelles") or 0),
                "par_portail": _cn.get("par_portail") or [],
                "jour": _cn.get("jour")},
            "cycle": _cyc_dernier if _cyc_dernier.get("fin") else None,
        }
    except Exception:  # noqa: BLE001 — table pige absente/illisible : pas de carte (jamais un crash)
        _radar = None
    # TABLEAU-1 (point 5) — la VÉRITÉ du moment pour « Où en est la mise à jour ? » :
    #  · promotion automatique ou en attente du clic de Vic = le gate LABUSE_CALCUL_NUIT_PROMEUT ;
    #  · calcul en cours = le poste `calcul-nuit` est `en_cours`.
    import os as _os
    _promotion_auto = _os.environ.get(
        "LABUSE_CALCUL_NUIT_PROMEUT",
        "1" if getattr(_config.get_settings(), "calcul_nuit_promeut", True) else "0") != "0"
    _calcul_en_cours = any(
        (j.get("dernier") or {}).get("statut") == "en_cours"
        for j in _jobs_list if j.get("nom") == "calcul-nuit")
    # INJECTION-SOLIDE-1 — les sources qui ont CHANGÉ depuis le calcul du run servi (version avancée
    # après `_run_date`), chacune étiquetée « entre dans le classement » (rv["score"] posé) ou non ;
    # et le PROCHAIN passage de `calcul-nuit` — le bloc « Où en est la mise à jour ? » les met en mots.
    _sources_changees = _sources_changees_depuis(reservoirs, _run_date)
    _prochain_calcul = next((j.get("prochaine_reunion") or j.get("heure_reunion")
                             for j in _jobs_list if j.get("nom") == "calcul-nuit"), None)
    cockpit = _cockpit.composer_cockpit(
        a_faire=a_faire, etats_sources=_etats_compte, reservoirs=reservoirs,
        verrous=_verrous, fuites_rob=_fuites_rob, caches_perimes=_caches_perimes, incidents=_incidents,
        ecarts_toleres=_ecarts_toleres, jobs_list=_jobs_list, run_servi=runs.current(),
        candidat=_candidat, calculer_present=_resume._calculer_present(_calculer_af, residuel),
        dernier_calcul=_run_date, env=_config.get_settings().env, prod_run=None,
        promotion_auto=_promotion_auto, calcul_en_cours=_calcul_en_cours,
        dates=_dates_af, copie_externe=_copie_externe, restore_test=_restore_test, radar=_radar,
        sources_changees=_sources_changees, prochain_calcul=_prochain_calcul)
    return {
        "cockpit": cockpit,   # COCKPIT-1 Lot A — l'onglet « Tableau de bord » (3 sections)
        "run_servi": runs.current(), "candidat": _candidat, "manifeste": m,
        "verrous": _verrous,
        "garanties": _garanties, "catalogue": _catalogue, "doublons": _doublons,
        # DASHBOARD-4 D1 (compteurs = verrous) · D7 (agents : plafond + crédit)
        # CIRCUIT-P7 (lot 1) — `sonde` + `agents` enrichis alimentent les deux cartes de l'onglet Sources.
        "compteurs_coherence": compteurs_coherence, "agents": agents_info, "sonde": carte_sonde_data,
        "reservoirs": reservoirs, "robinets": robinets, "chiffres": chiffres,
        "familles": familles, "categories": categories, "resume": resume,
        "a_faire": a_faire,   # CIRCUIT-P4 lot 2 — l'onglet « À faire » (liste ordonnée des gestes)
        "etats_sources": _etats_compte,   # lot 1 — compte par état (pastilles de l'onglet Sources)
        "hors_vitrine": hors_vitrine,   # lot 3 — le segment « Hors vitrine » de l'onglet Sources
        "aretes": aretes, "fuites": fuites, "eau_ancienne": eau,
        "dernier_controle": dict(controle) if controle else None,
        "journal": journal, "runs": runs_list, "residuel": residuel,
        "compteurs": compteurs,
        "genere_le": datetime.now(tz=timezone.utc).isoformat(),
    }


def _executer_controle(par: str) -> dict:
    """CIRCUIT-P2 (lot 3.2) — LE contrôle, exécuté (thread détaché ou appel direct de test) avec
    progression écrite au fil des phases, message + ligne de journal (geste « contrôle ») à la fin."""
    from .. import circuit_journal, circuit_taches
    from ..db import session_scope
    from ..sonde_circuit import controle
    try:
        with session_scope() as s:
            def _prog(fait, total, label):
                circuit_taches.avancer("verifier", fait=fait, message=f"{label} — {fait} / {total}")
            res = controle(s, declencheur="bouton", progres=_prog)
            ecarts = sum((res.get("ecarts_par_type") or {}).values())
            msg = (f"Contrôle terminé : {res['fuites_ouvertes']} fuite(s), "
                   f"{res['eau_ancienne_ouverte']} eau ancienne, {ecarts} écart(s) ouverts.")
            circuit_journal.journaliser(s, "controle", "Vérifier que tout coule", par, "ok",
                                        {k: v for k, v in res.items() if isinstance(v, (int, float))})
            s.commit()
        circuit_taches.terminer("verifier", message=msg, resultat=res)
        return res
    except Exception as exc:  # noqa: BLE001 — la tâche note son échec, jamais un crash muet
        from .. import circuit_taches as _ct
        _ct.echouer("verifier", message=f"Contrôle interrompu ({type(exc).__name__}).")
        raise


# ══════════════════════ COCKPIT-1 (Lot A) — les gestes du Tableau de bord ══════════════════════

def _qui(request: Request) -> str:
    return getattr(getattr(request, "state", None), "compte_email", None) or "admin"


def _lancer_cli_detache(*, argv, log_path, par, geste, cible, resume):
    """Lance une commande détachée (CLI labuse ou script de déploiement) depuis la racine du repo,
    log fichier, et pose UNE ligne de journal (qui / quoi / résultat « lancé »). Même mécanique que
    « Injecter » (X6). Jamais bloquant : la trace qui rate ne fait pas échouer le lancement."""
    import os
    import subprocess
    from pathlib import Path
    from fastapi import HTTPException
    racine = Path(__file__).resolve().parents[3]
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(
        [str(racine / "src"), os.environ.get("PYTHONPATH", "")]).rstrip(os.pathsep)}
    try:
        with open(log_path, "ab") as fh:
            subprocess.Popen(argv, cwd=str(racine), stdout=fh, stderr=fh,
                             start_new_session=True, env=env)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(500, f"Lancement impossible ({type(exc).__name__}).") from exc
    try:
        from .. import circuit_journal
        from ..db import session_scope
        with session_scope() as s:
            circuit_journal.journaliser(s, geste, cible, par, "lancé",
                                        {"log": log_path, "resume": resume})
            s.commit()
    except Exception:  # noqa: BLE001 — la trace ne bloque jamais le geste
        pass
    return {"ok": True, "log": log_path}


@router.get("/admin/cockpit/etat-prod")
def admin_cockpit_etat_prod(request: Request) -> dict:
    """COCKPIT-1 (Lot A, section 3) — l'état PROD (version servie chez les clients), lu en LECTURE
    SEULE. Sur le VPS (env≠local), c'est NOTRE propre run. Sur le Mac (env=local), on interroge
    /version de l'app en ligne (serveur→serveur, jamais une URL dans le front). Injoignable → la
    carte le dit, sans bloquer."""
    import os
    from .auth import exiger_admin
    exiger_admin(request)
    from .. import config, manifeste, runs
    env = config.get_settings().env
    if env != "local":
        m = manifeste.lire() or {}
        return {"env": env, "local": False, "joignable": True,
                "run": runs.current(), "promu_le": m.get("promoted_at")}
    url = os.environ.get("LABUSE_PROD_URL", "https://app.labuse.immo").rstrip("/") + "/version"
    try:
        import json
        import urllib.request
        with urllib.request.urlopen(url, timeout=6) as r:   # noqa: S310 — URL interne configurée
            data = json.loads(r.read().decode("utf-8"))
        return {"env": env, "local": True, "joignable": True,
                "run": data.get("run"), "promu_le": data.get("promu_le")}
    except Exception:  # noqa: BLE001 — prod injoignable : la carte l'affiche
        return {"env": env, "local": True, "joignable": False, "run": None, "promu_le": None}


class CockpitInjecterIn(BaseModel):
    sources: list[int] = Field(default_factory=list)


@router.post("/admin/cockpit/injecter")
def admin_cockpit_injecter(request: Request, body: CockpitInjecterIn) -> dict:
    """COCKPIT-1 (Lot A) — « Injecter les N » : relance l'ingestion EXISTANTE (même commande que le
    cron, détachée) de chaque source en nouvelle version, et journalise le geste groupé. DOCTRINE
    INTACTE : rien ne s'ingère sans ce clic humain."""
    from .auth import exiger_admin
    exiger_admin(request)
    from .. import circuit_journal
    from ..db import engine, session_scope
    lances: list[str] = []
    with engine().begin() as c:
        for sid in body.sources[:50]:
            r = c.execute(text(
                "SELECT d.name FROM source_veille v JOIN data_sources d ON d.id = v.source_id"
                " WHERE v.source_id = :i"), {"i": sid}).mappings().first()
            if not r:
                continue
            try:
                _lancer_ingestion(r["name"])
                lances.append(r["name"])
            except Exception:  # noqa: BLE001 — une source sans commande connue est sautée, pas une erreur globale
                continue
    try:
        with session_scope() as s:
            circuit_journal.journaliser(s, "cockpit:injecter", f"{len(lances)} sources", _qui(request),
                                        "lancé", {"sources": lances})
            s.commit()
    except Exception:  # noqa: BLE001
        pass
    return {"ok": True, "lances": lances, "n": len(lances)}


@router.post("/admin/cockpit/reconstruire")
def admin_cockpit_reconstruire(request: Request) -> dict:
    """COCKPIT-1 (Lot A) — « Reconstruire » : relance `labuse rebuild` (tuiles/intersections/caches)
    en tâche de fond ; la progression s'écrit au Journal (geste « cockpit:reconstruire »)."""
    import sys
    from .auth import exiger_admin
    exiger_admin(request)
    argv = [sys.executable, "-c", "from labuse.cli import app; app()", "rebuild"]
    return _lancer_cli_detache(argv=argv, log_path="/tmp/labuse-cockpit-rebuild.log",
                               par=_qui(request), geste="cockpit:reconstruire", cible="tuiles",
                               resume="labuse rebuild (tuiles, intersections, caches)")


@router.post("/admin/cockpit/accepter-ecarts")
def admin_cockpit_accepter_ecarts(request: Request) -> dict:
    """COCKPIT-1 (Lot A) — « Accepter les N » : rejoue `labuse coherence --accepter` (regénère les
    témoins golden ; le motif ira dans le commit de Vic). En tâche de fond, journalisé."""
    import sys
    from .auth import exiger_admin
    exiger_admin(request)
    argv = [sys.executable, "-c", "from labuse.cli import app; app()", "coherence", "--accepter"]
    return _lancer_cli_detache(argv=argv, log_path="/tmp/labuse-cockpit-accepter.log",
                               par=_qui(request), geste="cockpit:accepter-ecarts", cible="écarts tolérés",
                               resume="labuse coherence --accepter (regénère les golden)")


@router.post("/admin/cockpit/accepter-incident")
def admin_cockpit_accepter_incident(request: Request) -> dict:
    """DONNEES-ETAT-FIX-2 (Lot C) — « Accepter » une carte d'incident : acquitte (résout) l'incident
    ouvert par sa clé. Il ROUVRIRA au prochain contrôle s'il est toujours réel (le signalement est
    idempotent) ; « Accepter » sert à faire taire ce qu'on a vu et décidé de laisser. Journalisé."""
    from fastapi import HTTPException
    from .auth import exiger_admin
    from .. import ops_alertes
    exiger_admin(request)
    cle = (request.query_params.get("cle") or "").strip()
    if not cle:
        raise HTTPException(400, "clé d'incident manquante")
    with session_scope() as db:
        ops_alertes.resoudre(db, cle)
        db.commit()
    try:
        from .. import circuit_journal
        with session_scope() as s:
            circuit_journal.journaliser(s, "cockpit:accepter-incident", cle, _qui(request),
                                        "acquitté", {"resume": "rouvre si toujours réel"})
            s.commit()
    except Exception:  # noqa: BLE001 — le journal qui rate ne casse pas l'acquittement
        pass
    return {"ok": True, "cle": cle}


@router.post("/admin/cockpit/envoyer-prod")
def admin_cockpit_envoyer_prod(request: Request) -> dict:
    """COCKPIT-1 (Lot A, section 3) — « Envoyer en prod » : copie les données du Mac vers l'app en
    ligne via `deploy_donnees.sh` (8 gardes, bascule en dernier) PUIS `labuse parite`. JAMAIS
    deploy.sh. DISPONIBLE SEULEMENT en local (le Mac fait foi) ; sur le VPS, refusé (se fait depuis
    le Mac). Le run/seq viennent du manifeste servi. Détaché, journalisé, sortie dans le log."""
    import shlex
    import sys
    from fastapi import HTTPException
    from .auth import exiger_admin
    exiger_admin(request)
    from .. import config, manifeste
    if config.get_settings().env != "local":
        raise HTTPException(409, "L'envoi en prod se fait depuis le Mac (dashboard local).")
    m = manifeste.lire() or {}
    run = m.get("scoring_run")
    seq = m.get("residuel_run_seq")
    if not run:
        raise HTTPException(409, "Aucun run servi à envoyer (manifeste vide).")
    labuse = f"{shlex.quote(sys.executable)} -c 'from labuse.cli import app; app()'"
    deploy = ("sh deploy/scripts/deploy_donnees.sh --run-label " + shlex.quote(str(run))
              + (f" --residuel-seq {int(seq)}" if seq is not None else ""))
    wrapper = ["sh", "-c", f"{deploy} && {labuse} parite"]
    return _lancer_cli_detache(argv=wrapper, log_path="/tmp/labuse-cockpit-envoyer-prod.log",
                               par=_qui(request), geste="cockpit:envoyer-prod", cible=str(run),
                               resume=f"deploy_donnees.sh {run} + labuse parite")


@router.get("/admin/usine")
def admin_usine(request: Request) -> dict:
    """COCKPIT-1 (Lot B) — « L'usine » : le registre des jobs en 4 colonnes (familles), chaque poste
    avec son libellé/rôle, dernier & prochain passage, pastille et bouton possible. Les gelés sortent
    dans un bandeau. Les étapes du moteur (Calculer/Basculer/Envoyer) viennent de /admin/circuit."""
    from .auth import exiger_admin
    exiger_admin(request)
    from .. import cockpit_resume as _cockpit, jobs as _jobs_mod
    return _cockpit.composer_usine(_jobs_mod.liste())


@router.post("/admin/jobs/{nom}/lancer")
def admin_job_lancer(nom: str, request: Request) -> dict:
    """COCKPIT-1 (Lot B) — « Lancer maintenant » / « Réveiller… » : lance UN job par le wrapper commun
    scripts/jobs/run-job.sh (le MÊME verrou flock que le cron → jamais deux passages du même job en
    même temps, ni en parallèle du cron). Autorisé pour les jobs « lançables » sans risque et pour les
    gelés (réveil ponctuel à la main — le gel ne touche que le crontab). Les agents IA ont leur propre
    porte (/admin/circuit/agents, coût/plafond)."""
    import os
    import subprocess
    from pathlib import Path
    from fastapi import HTTPException
    from .auth import exiger_admin
    exiger_admin(request)
    from .. import circuit_journal, jobs as _jobs_mod
    from ..db import session_scope
    job = _jobs_mod.JOBS.get(nom)
    if job is None:
        raise HTTPException(404, "Job inconnu.")
    if nom == "agents-sources":
        raise HTTPException(409, "Les enquêteurs IA se lancent depuis leur bouton « Démarrer » (coût/plafond).")
    # COCKPIT-1b (point 5) — `backup-postgres` n'a pas de bouton « Lancer » libre dans l'Usine (lancable
    # False, geste à part) MAIS la carte « sauvegarde en retard » du Tableau de bord peut le RELANCER :
    # re-faire un dump est sûr et c'est exactement le remède à une sauvegarde manquée.
    _relance_alerte = {"backup-postgres"}
    if not (job.lancable or job.gel or nom in _relance_alerte):
        raise HTTPException(409, "Ce poste ne se lance pas à la main depuis l'usine.")
    racine = Path(__file__).resolve().parents[3]
    wrapper = str(racine / "scripts" / "jobs" / "run-job.sh")
    # local (Mac) : /run/lock n'existe pas → on retombe sur des dossiers écrivables (prod les pose déjà).
    env = {**os.environ,
           "PYTHONPATH": os.pathsep.join([str(racine / "src"), os.environ.get("PYTHONPATH", "")]).rstrip(os.pathsep),
           "LABUSE_LOCK_DIR": os.environ.get("LABUSE_LOCK_DIR") or "/tmp/labuse-locks",
           "LABUSE_JOBS_LOG_DIR": os.environ.get("LABUSE_JOBS_LOG_DIR") or "/tmp/labuse-logs"}
    try:
        with open(f"/tmp/labuse-job-{nom}.lancer.log", "ab") as fh:
            subprocess.Popen(["sh", wrapper, nom], cwd=str(racine), stdout=fh, stderr=fh,
                             start_new_session=True, env=env)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(500, f"Lancement impossible ({type(exc).__name__}).") from exc
    try:
        with session_scope() as s:
            circuit_journal.journaliser(s, "cockpit:lancer-job", nom, _qui(request), "lancé",
                                        {"reveil": bool(job.gel)})
            s.commit()
    except Exception:  # noqa: BLE001
        pass
    return {"ok": True, "nom": nom, "reveil": bool(job.gel)}


@router.post("/admin/circuit/verifier")
def admin_circuit_verifier(request: Request) -> dict:
    """CIRCUIT-P2 (lot 3.2) — le bouton « Vérifier que tout coule » : lance le contrôle en TÂCHE
    détachée (progression suivie, l'écran peut changer d'onglet), rend la main tout de suite. Le
    résultat, le message et la ligne de journal arrivent à la fin (lus via /admin/circuit/taches)."""
    import threading
    from .auth import exiger_admin
    exiger_admin(request)
    from .. import circuit_taches
    qui = getattr(getattr(request, "state", None), "compte_email", None) or "admin"
    if circuit_taches.en_cours("verifier"):
        return {"ok": True, "lance": False, "deja": True, "tache": circuit_taches.lire("verifier")}
    circuit_taches.demarrer("verifier", total=5, par=str(qui), message="Contrôle en cours…")
    threading.Thread(target=_executer_controle, args=(str(qui),), daemon=True).start()
    return {"ok": True, "lance": True}


def _executer_sonde(par: str, source_id: int | None) -> None:
    """CIRCUIT-P7 (lot 1) — « Sonder maintenant » : un passage de la SENTINELLE (le code de la sonde
    de nuit, à l'identique — rien n'y est ajouté), en tâche détachée. Journalise le geste « sonde »
    (résumé du passage), pose le message final. `source_id` sonde une seule source (recette / fiche)."""
    from .. import circuit_journal, circuit_taches, sentinelle
    from ..db import session_scope
    try:
        with session_scope() as s:
            recap = sentinelle.passer(s, source_ids=[source_id] if source_id else None,
                                      forcer=True, notifier=True, delai_s=0)
            msg = (f"Sonde terminée : {recap['sondees']} interrogée(s), "
                   f"{recap['injoignables'] + recap['illisibles']} en panne, "
                   f"{recap['nouvelles']} nouvelle(s) version(s) vue(s).")
            cible = "Sonder maintenant" if source_id is None else (
                (recap.get("details") or [{}])[0].get("source") or str(source_id))
            circuit_journal.journaliser(s, "sonde", cible, par, "ok",
                                        {k: v for k, v in recap.items() if isinstance(v, (int, float))})
            s.commit()
        circuit_taches.terminer("sonde", message=msg, resultat=recap)
    except Exception as exc:  # noqa: BLE001 — la tâche note son échec, jamais un crash muet
        from .. import circuit_taches as _ct
        _ct.echouer("sonde", message=f"Sonde interrompue ({type(exc).__name__}).")
        raise


@router.post("/admin/circuit/sonder")
def admin_circuit_sonder(request: Request, source_id: int | None = None) -> dict:
    """CIRCUIT-P7 (lot 1) — le bouton « Sonder maintenant » de la carte Sonde de nuit : lance un
    passage de la sentinelle (toutes les sources à amont, ou une seule via `source_id`) en TÂCHE
    détachée. Rend la main tout de suite ; le résultat + la ligne de journal arrivent à la fin."""
    import threading
    from .auth import exiger_admin
    exiger_admin(request)
    from .. import circuit_taches
    qui = getattr(getattr(request, "state", None), "compte_email", None) or "admin"
    if circuit_taches.en_cours("sonde"):
        return {"ok": True, "lance": False, "deja": True, "tache": circuit_taches.lire("sonde")}
    circuit_taches.demarrer("sonde", total=0, par=str(qui), message="Sonde en cours…")
    threading.Thread(target=_executer_sonde, args=(str(qui), source_id), daemon=True).start()
    return {"ok": True, "lance": True}


# ── DASHBOARD-4 (D2) — les verrous JOUÉS à la demande depuis le Résumé (tâche détachée) ──
def _executer_verrous(par: str) -> dict:
    """Joue les 22 verrous PUIS les 8 garanties (MÊME séquence que `labuse circuit verrous` et que
    deploy.sh), en écrivant la progression au fil (30 lignes), et persiste le résultat complet :
    chaque ligne = {id, phrase, verdict, preuve, details}. Un verrou cassé (hors avertissement G8)
    est une ligne « à corriger » du Résumé. Le résultat survit au changement d'onglet (fichier tâche)."""
    from .. import circuit_garanties, circuit_journal, circuit_taches, circuit_verrous
    from ..circuit_resume import VERROUS_AVERTISSEMENT as AVERTISSEMENT  # OUTILS-S2 C.4 — source unique
    from ..db import session_scope
    # AVERTISSEMENT = verrous non bloquants (G8 : fraîcheur de veille), comme deploy.sh -w G8
    try:
        with session_scope() as s:
            lignes: list[dict] = []
            total = len(circuit_verrous.VERROUS) + 8
            for v in circuit_verrous.VERROUS:
                r = v.jouer(s)
                lignes.append({"id": r.id, "phrase": r.phrase, "verdict": r.verdict,
                               "preuve": r.preuve, "details": list(r.details or [])[:20]})
                circuit_taches.avancer("verrous", fait=len(lignes), message=f"{r.id} — {len(lignes)} / {total}")
            for r in circuit_garanties.jouer_garanties(s):
                lignes.append({"id": r.id, "phrase": r.phrase, "verdict": r.verdict,
                               "preuve": r.preuve, "details": list(r.details or [])[:20],
                               "avertissement": r.id in AVERTISSEMENT})
                circuit_taches.avancer("verrous", fait=len(lignes), message=f"{r.id} — {len(lignes)} / {total}")
            casses = [x["id"] for x in lignes if x["verdict"] == "casse"]
            bloquants = [i for i in casses if i not in AVERTISSEMENT]
            resultat = {"lignes": lignes, "casses": casses, "bloquants": bloquants,
                        "joues": len(lignes), "verrous": len(circuit_verrous.VERROUS), "garanties": 8}
            circuit_journal.journaliser(s, "controle", "verrous", par, "echec" if bloquants else "ok",
                                        {"joues": len(lignes), "casses": casses})
            s.commit()
        msg = ("Tout va bien — 30 verrous joués, aucun bloquant."
               if not bloquants else f"À corriger : {', '.join(bloquants)} cassé(s).")
        circuit_taches.terminer("verrous", message=msg, resultat=resultat)
        return resultat
    except Exception as exc:  # noqa: BLE001 — la tâche note son échec, jamais un crash muet
        circuit_taches.echouer("verrous", message=f"Verrous interrompus ({type(exc).__name__}).")
        raise


@router.post("/admin/circuit/verrous")
def admin_circuit_verrous(request: Request) -> dict:
    """DASHBOARD-4 (D2) — le bouton « Rejouer les verrous » du Résumé : lance `labuse circuit verrous`
    en TÂCHE détachée (progression suivie, résultat persistant lu via /admin/circuit/taches). Rend la
    main tout de suite ; les 30 lignes (phrase + état + preuve) arrivent à la fin."""
    import threading
    from .auth import exiger_admin
    exiger_admin(request)
    from .. import circuit_taches, circuit_verrous
    qui = getattr(getattr(request, "state", None), "compte_email", None) or "admin"
    if circuit_taches.en_cours("verrous"):
        return {"ok": True, "lance": False, "deja": True, "tache": circuit_taches.lire("verrous")}
    circuit_taches.demarrer("verrous", total=len(circuit_verrous.VERROUS) + 8, par=str(qui),
                            message="Verrous en cours…")
    threading.Thread(target=_executer_verrous, args=(str(qui),), daemon=True).start()
    return {"ok": True, "lance": True}


def _cibles_agents(reservoirs: list[dict]) -> list[dict]:
    """Les réservoirs dont le contrôle MANQUE (jamais vérifié / à vérifier / injoignable) — pas les
    68, seulement ceux à envoyer voir. L'état est déjà posé (etat_reservoir)."""
    manque = {"jamais vérifié", "à vérifier", "producteur injoignable"}
    return [r for r in reservoirs if (r.get("etat") or ["", ""])[1] in manque]


def _cibles_agents_portee(c, reservoirs: list[dict], portee: str | None) -> list[dict]:
    """CIRCUIT-P7 (portée des agents) — la PORTÉE du bouton « Envoyer les agents » :
      · défaut / `sans_amont` → les sources SANS amont lisible (la portée du cron du dimanche,
                   `circuit_garanties.sources_sans_amont` : celles qu'un agent LLM doit lire) ;
      · `g8`     → les sources vitrine sans contrôle depuis > 7 j (le verrou G8, par NOM) ;
      · `tous`   → comme `labuse agent source --tous` : les réservoirs affichés à amont interrogeable
                   (ni flux en direct, ni sans millésime, ni absente)."""
    from .. import circuit_garanties as _g
    if portee in (None, "sans_amont"):
        try:
            ids = {x["id"] for x in _g.sources_sans_amont(c)}
            return [r for r in reservoirs if r["id"] in ids]
        except Exception:  # noqa: BLE001 — indisponible : rien plutôt qu'un envoi large non voulu
            return []
    if portee == "tous":
        return [r for r in reservoirs
                if r.get("mode") not in ("en_direct", "absente", "sans_millesime")]
    if portee == "g8":
        try:
            noms = {x["name"] for x in _g.sources_sans_controle(c, 7)}
            return [r for r in reservoirs if r["nom"] in noms]
        except Exception:  # noqa: BLE001 — G8 indisponible : rien à cibler plutôt qu'un envoi large
            return []
    return _cibles_agents(reservoirs)


def _executer_agents(par: str, ids: list[int], noms: dict, plafond: float = 0.0) -> None:
    """CIRCUIT-P7 (suite) — « Envoyer les agents » lance l'AGENT LLM RÉEL (comme `labuse agent source
    --tous`) : UN appel Claude par réservoir (`agent_source.lancer_agent`, web_search, coût au ledger
    `ia_log`, rapport + veille + journal). Séquentiel pour respecter le PLAFOND PAR PASSAGE : après
    chaque agent on lit le coût cumulé du passage (ledger) ; dès qu'il atteint le plafond, on s'arrête
    (l'écran montre le coût qui monte). La sonde sans coût, elle, vit sur « Sonder maintenant »."""
    from .. import agent_source, circuit_taches
    from ..db import session_scope
    total = len(ids)
    try:
        with session_scope() as s:
            debut = s.execute(text("SELECT now()")).scalar()   # fenêtre de coût du passage
        fait, cout, arrete = 0, 0.0, False
        for sid in ids:
            circuit_taches.avancer("agents", fait=fait, en_route=ids[fait:],
                                   message=f"{fait} / {total} agents · {cout:.2f} €".replace(".", ","))
            with session_scope() as s:
                agent_source.lancer_agent(s, sid, par=par)   # LLM : rapport + veille + journal + ledger
                s.commit()
            fait += 1
            with session_scope() as s:
                cv = s.execute(text(
                    "SELECT COALESCE(sum(cout_eur), 0) FROM ia_log WHERE kind = 'agent_source'"
                    " AND ts >= :d"), {"d": debut}).scalar()
                cout = float(cv or 0)
            circuit_taches.avancer("agents", fait=fait, en_route=ids[fait:],
                                   message=f"{fait} / {total} agents · {cout:.2f} €".replace(".", ","))
            if plafond and cout >= plafond:   # plafond PAR PASSAGE atteint → on arrête là
                arrete = True
                break
        fin = (f"{fait} agent(s) · {cout:.2f} €".replace(".", ",")
               + (f" — plafond {plafond:.2f} € atteint, arrêt.".replace(".", ",") if arrete
                  else " — écrit au journal."))
        circuit_taches.terminer("agents", message=fin,
                                resultat={"n": fait, "cout_eur": round(cout, 2),
                                          "plafond_atteint": arrete})
    except Exception as exc:  # noqa: BLE001
        circuit_taches.echouer("agents", message=f"Agents interrompus ({type(exc).__name__}).")
        raise


@router.post("/admin/circuit/agents")
def admin_circuit_agents(request: Request, source_id: int | None = None,
                         portee: str | None = None) -> dict:
    """CIRCUIT-P2 (lot 3.3) / CIRCUIT-P7 — « Envoyer les agents » lance l'AGENT LLM RÉEL (comme
    `labuse agent source --tous`), coût au ledger, plafonné PAR PASSAGE. JAMAIS grisé sans mot :
    sans clé API ou plafond à 0 → message, rien de lancé. La PORTÉE : `source_id` (une source, depuis
    sa fiche), ou `portee` ∈ {jamais, g8, tous} ; défaut = `tous` (toute la vitrine interrogeable).
    La confirmation (coût estimé + plafond) est demandée AVANT par le front (carte Agents)."""
    import threading
    from .auth import exiger_admin
    exiger_admin(request)
    from .. import circuit_etats as _etats, circuit_taches
    from ..ai import core as _ai
    from ..db import engine
    qui = getattr(getattr(request, "state", None), "compte_email", None) or "admin"
    # CORRECTIFS-1 B5 — plus de plafond de dépense « 5 € par passage » : chaque agent est borné par
    # son plafond de TOKENS (B4). On ne bloque plus sur LABUSE_AGENT_PLAFOND_EUR=0 ; seul le crédit
    # API gouverne l'envoi.
    if not _ai.has_key():
        return {"ok": False, "credit": False,
                "message": "Crédit API épuisé — recharge, puis relance."}
    if circuit_taches.en_cours("agents"):
        return {"ok": True, "lance": False, "deja": True, "tache": circuit_taches.lire("agents")}
    with engine().begin() as c:
        reservoirs = _assembler_reservoirs(c, only_id=source_id)
        for r in reservoirs:
            r["etat"] = list(_etats.etat_reservoir(r))
        cibles = (reservoirs if source_id is not None
                  else _cibles_agents_portee(c, reservoirs, portee))
    if not cibles:
        return {"ok": True, "lance": False, "message": "Aucun réservoir à envoyer pour cette portée."}
    ids = [r["id"] for r in cibles]
    noms = {r["id"]: r["nom"] for r in cibles}
    circuit_taches.demarrer("agents", total=len(ids), par=str(qui),
                            message=f"0 / {len(ids)} agents · 0,00 €")
    # plafond=0.0 → aucun arrêt sur coût (B5) ; _executer_agents n'applique plus de cap.
    threading.Thread(target=_executer_agents, args=(str(qui), ids, noms, 0.0), daemon=True).start()
    return {"ok": True, "lance": True, "n": len(ids)}


@router.get("/admin/circuit/taches")
def admin_circuit_taches(request: Request) -> dict:
    """CIRCUIT-P2 (lot 3.2/3.3) — l'état des tâches longues (contrôle, agents) : la ligne de
    progression sous les onglets la lit, le front rafraîchit le Résumé à la fin."""
    from .auth import exiger_admin
    exiger_admin(request)
    from .. import circuit_taches
    return circuit_taches.etats()


@router.post("/admin/circuit/purger-runs")
def admin_circuit_purger(request: Request) -> dict:
    """CIRCUIT-1 (3.5/5.4) — le bouton « Purger les runs morts » : DRY-RUN d'abord (la page
    affiche la liste), l'exécution réelle reste `labuse purge-runs-morts --apply` (app arrêtée —
    un VACUUM FULL verrouille ; jamais depuis le process serveur). Le geste entre au journal."""
    from .auth import exiger_admin
    exiger_admin(request)
    from .. import circuit_journal, runs
    from ..db import session_scope
    with session_scope() as s:
        garder = set()
        try:
            from ..cli import _runs_a_garder
            garder = set(_runs_a_garder(s))
        except Exception:  # noqa: BLE001 — règle indisponible (base partielle) : repli minimal
            s.rollback()                  # la transaction avortée doit être PURGÉE avant de relire
            garder = {runs.current()}
        tous = {r[0] for r in s.execute(text("SELECT run_id FROM p_score_v2_runs")).all()}
        purgeables = sorted(tous - garder)
        qui = getattr(getattr(request, "state", None), "compte_email", None) or "admin"
        circuit_journal.journaliser(s, "purger", ",".join(purgeables) or "(rien)", str(qui),
                                    "dry-run", {"garder": sorted(garder)})
        s.commit()
    return {"purgeables": purgeables, "garder": sorted(garder),
            "note": "Dry-run. Exécution réelle : labuse purge-runs-morts --apply, app arrêtée "
                    "(VACUUM FULL = verrou exclusif — jamais depuis le serveur)."}


@router.get("/admin/circuit/note-version")
def admin_circuit_note_version(request: Request, candidat: str) -> dict:
    """CIRCUIT-1 (5.4) — LA NOTE DE VERSION du candidat (registre) : le bouton Basculer ne
    s'active qu'après SA lecture. Réservoirs+millésimes, chiffres recalculés (portée run),
    écart de classement — honnête sur un candidat partiel (motif, jamais un écart inventé)."""
    from .auth import exiger_admin
    exiger_admin(request)
    from .. import bascule_flux
    from ..db import session_scope
    with session_scope() as s:
        return bascule_flux.note_version(s, candidat)


@router.post("/admin/circuit/filtre/servir-quand-meme")
def admin_circuit_filtre_servir(request: Request, source: str, motif: str = "") -> dict:
    """CIRCUIT-3 lot 5.2 — « servir quand même » une source en quarantaine (geste de Vic, avec qui
    et pourquoi, journalisé). Lève la garde de la pompe et le blocage de service."""
    from fastapi import HTTPException
    from .auth import exiger_admin
    exiger_admin(request)
    from .. import filtres
    from ..db import session_scope
    qui = getattr(getattr(request, "state", None), "compte_email", None) or "admin"
    with session_scope() as s:
        r = filtres.servir_quand_meme(s, source, str(qui), motif or None)
        if not r.get("ok"):
            raise HTTPException(404, r.get("motif", "source inconnue"))
        s.commit()
    return r


@router.post("/admin/circuit/filtre/revenir")
def admin_circuit_filtre_revenir(request: Request, source: str) -> dict:
    """CIRCUIT-3 lot 4.3/5.2 — retour arrière d'une source LIVE : remet sa version précédente en
    table servie (`<table>__precedente` → `<table>`), geste journalisé."""
    from fastapi import HTTPException
    from .auth import exiger_admin
    exiger_admin(request)
    from ..db import session_scope
    from ..filtres import quarantaine
    qui = getattr(getattr(request, "state", None), "compte_email", None) or "admin"
    with session_scope() as s:
        r = quarantaine.revenir(s, source, par=str(qui))
        if not r.get("ok"):
            raise HTTPException(409, r.get("motif", "retour impossible"))
        s.commit()
    return r


@router.post("/admin/circuit/revenir")
def admin_circuit_revenir(request: Request) -> dict:
    """CIRCUIT-1 (5.4) — REVENIR : le précédent est calculé CÔTÉ SERVEUR (manifeste), jamais
    depuis l'état client (la recette 5.7 a attrapé le cas : un front pas encore rafraîchi
    renvoyait un précédent périmé). Restaure le manifeste précédent ENTIER (lot 3.2)."""
    from fastapi import HTTPException
    from .auth import exiger_admin
    exiger_admin(request)
    from .. import bascule_flux, runs
    from ..db import session_scope
    qui = getattr(getattr(request, "state", None), "compte_email", None) or "admin"
    with session_scope() as s:
        cible = runs.precedent()
        res = bascule_flux.basculer(s, cible, par=str(qui))
        if not res.get("ok"):
            raise HTTPException(409, res.get("motif", "retour arrière refusé"))
        s.commit()
    return res


@router.get("/admin/circuit/journal")
def admin_circuit_journal(request: Request, type: str = "", famille: str = "", echecs: bool = False,
                          depuis: str = "", page: int = 1, taille: int = 50) -> dict:
    """CIRCUIT-P2 (lot 4) — LE JOURNAL LISIBLE : les passages GROUPÉS (un job de filtres sur 39
    sources, une volée d'agents = même `lot`) tiennent sur UNE ligne dépliable ; un geste isolé
    reste une ligne. Chaque cible porte son NOM affiché (jamais l'identifiant technique), « par »
    dit un nom (jamais « cli »/« admin »). Filtrable par CATÉGORIE (vanne/calcul/…/cron), 50 lignes
    groupées par page. Le « qui » toujours présent (null → « système »)."""
    from .auth import exiger_admin
    exiger_admin(request)
    from .. import circuit_etats as _etats, circuit_journal as _cj
    from ..db import engine
    from ..registre import ROBINETS
    taille = max(1, min(int(taille), 200))
    page = max(1, int(page))
    # filtre par CATÉGORIE → l'ensemble des gestes stockés qui y tombent (lot 4.3).
    conds, params = ["1=1"], {"lim": taille, "off": (page - 1) * taille}
    if type and type != "tous":
        gestes_cat = _cj.gestes_de_categorie(type)
        conds.append("geste = ANY(:gestes)"); params["gestes"] = gestes_cat
    # COCKPIT-1 (Lot E) — filtre par FAMILLE (les 4 colonnes de L'usine), en plus des gestes : les
    # gestes non-job de la famille OU un job (cible) de cette famille au registre.
    if famille and famille != "tous":
        gestes_f, jobs_f = _cj.gestes_et_jobs_de_famille(famille)
        conds.append("(geste = ANY(:gestes_f) OR (geste IN ('job','cockpit:lancer-job')"
                     " AND cible = ANY(:jobs_f)))")
        params["gestes_f"] = gestes_f; params["jobs_f"] = jobs_f
    # COCKPIT-1b (point 2) — « Échecs seulement » : ne garder que les passages en échec/refus/timeout.
    if echecs:
        conds.append("resultat = ANY(:ech)")
        params["ech"] = ["echec", "refuse", "timeout"]
    if depuis:
        conds.append("ts >= :depuis"); params["depuis"] = depuis
    where = " AND ".join(conds)
    # la clé de groupe : le `lot` s'il existe, sinon la ligne elle-même (chaque geste isolé = 1 groupe).
    gk = "COALESCE(lot, 'row:' || id::text)"
    slug_nom = {v: k for k, v in _etats.NOM_VERS_SLUG.items()}

    def _nom(cible: str) -> str:
        if cible in slug_nom:
            return slug_nom[cible]
        rb = ROBINETS.get(cible)
        return rb.nom if rb else cible

    with engine().begin() as c:
        # CIRCUIT-P3 (lot 1.1) — la table (et sa colonne `lot`, ajoutée en P2) DOIT exister avant la
        # requête : sans ce `ensure`, une base d'avant-P2 n'a pas `lot`, la requête `COALESCE(lot,…)`
        # lève « column lot does not exist », et l'ancien `except` renvoyait « 0 passage » sur une
        # table pleine. On garantit le schéma ici (ALTER idempotent) — plus aucun échec masqué.
        _cj.ensure(c)
        total = c.execute(text(
            f"SELECT count(*) FROM (SELECT {gk} AS gk FROM circuit_journal WHERE {where}"
            f" GROUP BY gk) x"), params).scalar() or 0
        # la PAGE de groupes (ordonnés par le passage le plus récent)
        groupes_page = [dict(x) for x in c.execute(text(
            f"SELECT {gk} AS gk, max(ts) AS ts, min(ts) AS ts_min, count(*) AS n, min(geste) AS geste,"
            f" min(par) AS par FROM circuit_journal WHERE {where}"
            f" GROUP BY gk ORDER BY max(ts) DESC LIMIT :lim OFFSET :off"), params).mappings()]
        gks = [g["gk"] for g in groupes_page]
        membres = []
        if gks:
            params2 = {**params, "gks": gks}
            # COCKPIT-1b (point 2) — « Échecs seulement » filtre AUSSI les membres : un lot mixte ne
            # montre que ses passages en échec (sinon un `ok` du même lot ressortait dans la vue échecs).
            _memb_where = f"{gk} = ANY(:gks)" + (" AND resultat = ANY(:ech)" if echecs else "")
            membres = [dict(x) for x in c.execute(text(
                f"SELECT {gk} AS gk, ts, geste, cible, par, resultat, details"
                f" FROM circuit_journal WHERE {_memb_where} ORDER BY id DESC"),
                params2).mappings()]
        # 1.3 — le compteur de l'onglet compte les entrées du JOUR de La Réunion (pas l'UTC serveur).
        aujourdhui = c.execute(text(
            "SELECT count(*) FROM circuit_journal WHERE (ts AT TIME ZONE 'Indian/Reunion')::date"
            " = (now() AT TIME ZONE 'Indian/Reunion')::date")).scalar() or 0
        # CIRCUIT-P7 (lot 5) — le COÛT DU LEDGER (ia_log, agent_source, hors web_search) sur chaque
        # passage d'agents : sommé sur la fenêtre [premier, dernier] du lot. Jamais estimé.
        couts_agents: dict[str, float] = {}
        for g in groupes_page:
            if g["geste"] == "agent":
                try:
                    cv = c.execute(text(
                        "SELECT COALESCE(sum(cout_eur), 0) FROM ia_log WHERE kind = 'agent_source'"
                        " AND ts BETWEEN :a AND :b"), {"a": g["ts_min"], "b": g["ts"]}).scalar()
                    if cv:
                        couts_agents[g["gk"]] = round(float(cv), 2)
                except Exception:  # noqa: BLE001 — pas de ledger : coût inconnu (pas de crash)
                    pass

    par_gk: dict[str, list] = {}
    for m in membres:
        m["cible_nom"] = _nom(m["cible"])
        m["par_nom"] = _cj.par_nom(m.get("par"))
        m["ts"] = m["ts"].isoformat() if hasattr(m["ts"], "isoformat") else m["ts"]
        par_gk.setdefault(m["gk"], []).append(m)

    entrees = []
    for g in groupes_page:
        membs = par_gk.get(g["gk"], [])
        cat = _cj.categorie_de(g["geste"])
        # répartition : par verdict (filtre) si présent, sinon par résultat.
        verdicts: dict[str, int] = {}
        resultats: dict[str, int] = {}
        for m in membs:
            v = (m.get("details") or {}).get("verdict")
            if v:
                verdicts[v] = verdicts.get(v, 0) + 1
            resultats[m["resultat"]] = resultats.get(m["resultat"], 0) + 1
        entrees.append({
            "gk": g["gk"], "n": int(g["n"]),
            "categorie": cat, "categorie_label": _cj.CATEGORIE_LABEL.get(cat, cat),
            "famille": _cj.famille_de(g["geste"], membs[0]["cible"] if membs else None),
            "geste": g["geste"], "par_nom": _cj.par_nom(g.get("par")),
            "ts": g["ts"].isoformat() if hasattr(g["ts"], "isoformat") else g["ts"],
            "resultat": membs[0]["resultat"] if membs else "ok",
            "cible": membs[0]["cible"] if len(membs) == 1 else None,
            "cible_nom": membs[0]["cible_nom"] if len(membs) == 1 else None,
            "verdicts": verdicts, "resultats": resultats,
            "cout_eur": couts_agents.get(g["gk"]),   # CIRCUIT-P7 (lot 5) — coût du ledger (agents)
            "membres": membs if int(g["n"]) > 1 else [],
        })
    return {"entrees": entrees, "page": page, "taille": taille, "total": int(total),
            "aujourdhui": int(aujourdhui),
            "categories": [{"slug": s, "label": lab} for s, lab in _cj.CATEGORIES],
            # COCKPIT-1 (Lot E) — les 4 familles (filtre en plus des gestes).
            "familles": [{"slug": s, "label": lab} for s, lab in _cj.FAMILLES_JOURNAL]}


def _graphe():
    """(r2c, c2r, slug→nom) depuis le registre + le pont d'inventaire."""
    from .. import circuit_etats as _etats, registre
    aretes = registre.aretes()
    r2c: dict[str, list[str]] = {}
    c2r: dict[str, list[str]] = {}
    for res_slug, cid in aretes["reservoir_vers_chiffre"]:
        r2c.setdefault(res_slug, []).append(cid)
    for cid, rid in aretes["chiffre_vers_robinet"]:
        c2r.setdefault(cid, []).append(rid)
    slug_nom = {v: k for k, v in _etats.NOM_VERS_SLUG.items()}
    return r2c, c2r, slug_nom


@router.get("/admin/circuit/reservoir/{sid}")
def admin_circuit_reservoir(request: Request, sid: int) -> dict:
    """CIRCUIT-P (lot 1.3) — le bloc de la page de détail d'un RÉSERVOIR (un appel focalisé)."""
    from fastapi import HTTPException
    from .auth import exiger_admin
    exiger_admin(request)
    from .. import circuit_etats as _etats
    from ..db import engine
    from ..registre import CHIFFRES, ROBINETS
    r2c, c2r, _ = _graphe()
    with engine().begin() as c:
        resv = _assembler_reservoirs(c, only_id=sid)
        if not resv:
            raise HTTPException(404, "réservoir inconnu")
        r = resv[0]
        try:
            rap = c.execute(text(
                "SELECT ts, resultat, details FROM circuit_journal WHERE geste = 'agent'"
                " AND cible = :nom ORDER BY id DESC LIMIT 1"), {"nom": r["nom"]}).mappings().first()
        except Exception:  # noqa: BLE001
            rap = None
        # CIRCUIT-P7 (lot 2) — l'HISTORIQUE de la source : le journal filtré sur son nom (cible),
        # les 8 derniers passages (sonde / agent / vanne …), lus tels quels.
        try:
            hist = c.execute(text(
                "SELECT ts, geste, resultat, details, par FROM circuit_journal WHERE cible = :nom"
                " ORDER BY id DESC LIMIT 8"), {"nom": r["nom"]}).mappings().all()
        except Exception:  # noqa: BLE001 — pas de journal : historique vide (jamais un crash)
            hist = []
    slug = _etats.slug_reservoir(r["nom"])
    r["slug"] = slug
    cids = sorted(set(r2c.get(slug or "", [])))
    r["chiffres_ids"] = cids
    r["etat"] = list(_etats.etat_reservoir(r))
    taps = sorted({rid for cid in cids for rid in c2r.get(cid, [])})
    robinets = []
    for rid in taps:
        rb = ROBINETS.get(rid)
        if rb:
            robinets.append({"id": rid, "nom": rb.nom, "categorie": rb.categorie,
                             "categorie_nom": _etats.categorie_affichage(rb.categorie)})
    chiffres = [{"id": cid, "libelle": (CHIFFRES[cid].libelle if cid in CHIFFRES else cid),
                 "robinets": len(c2r.get(cid, []))} for cid in cids]
    # CIRCUIT-P7 (lot 2) — « si cette version entre » : les recalculs LUS DU REGISTRE (quels moteurs
    # cette source nourrit), jamais devinés. Résiduel puis scoring ; « pas de recalcul » est dit aussi.
    from .. import circuit_dependance as _dep
    _n = _dep.nourrit(slug)
    recalculs = [
        {"quoi": "Recalcul du résiduel" if _n["residuel"] else "Pas de recalcul du résiduel",
         "pourquoi": ("la variable de la cascade change" if _n["residuel"]
                      else "le résiduel ne lit pas cette source"), "actif": _n["residuel"]},
        {"quoi": "Recalcul du scoring" if _n["scoring"] else "Pas de recalcul du scoring",
         "pourquoi": ("le score lit cette source" if _n["scoring"]
                      else "le score ne lit pas cette source"), "actif": _n["scoring"]},
    ]
    historique = [{"ts": h["ts"].isoformat() if hasattr(h["ts"], "isoformat") else h["ts"],
                   "geste": h["geste"], "resultat": h["resultat"],
                   "message": (h["details"] or {}).get("message"),
                   "par": h.get("par")} for h in hist]
    return {"reservoir": r,
            "alimente": {"robinets": robinets, "n_chiffres": len(cids), "n_robinets": len(taps)},
            "chiffres": chiffres, "recalculs": recalculs, "historique": historique,
            "rapport_agent": ({"ts": rap["ts"].isoformat() if hasattr(rap["ts"], "isoformat")
                               else rap["ts"], "resultat": rap["resultat"],
                               "details": rap["details"]} if rap else None)}


@router.get("/admin/circuit/robinet/{rid}")
def admin_circuit_robinet(request: Request, rid: str) -> dict:
    """CIRCUIT-P (lot 1.3) — le bloc de la page de détail d'un ROBINET (fuites/eau ancienne en tête,
    ce qu'il affiche + badges moteur/hors-moteur, alimenté par, dernier contrôle)."""
    from fastapi import HTTPException
    from .auth import exiger_admin
    exiger_admin(request)
    from .. import circuit_etats as _etats
    from ..db import engine
    from ..registre import CHIFFRES, ROBINETS
    rb = ROBINETS.get(rid)
    if not rb:
        raise HTTPException(404, "robinet inconnu")
    r2c, c2r, slug_nom = _graphe()
    # CIRCUIT-P3 (lot 2.1) — fuite/eau se rattachent au robinet par le CHIFFRE (les colonnes
    # robinet_* / robinet des tables sont des libellés). La page de détail lit donc les mêmes sources
    # que le Circuit : sinon le détail dit « cohérent » quand la liste dit « fuite » (contradiction
    # constatée en recette P3).
    _cids = list(rb.chiffres)
    with engine().begin() as c:
        try:
            fuites = [dict(x) for x in c.execute(text(
                "SELECT chiffre_id, cle, robinet_a, valeur_a, robinet_b, valeur_b, cause, depuis,"
                " COALESCE(type,'nombre') AS type FROM circuit_ecarts"
                " WHERE statut='ouvert' AND chiffre_id = ANY(:cids)"
                " ORDER BY depuis DESC"), {"cids": _cids}).mappings()]
            eau = [dict(x) for x in c.execute(text(
                "SELECT chiffre_id, robinet, tampon, attendu, mecanisme, statut FROM circuit_eau_ancienne"
                " WHERE statut='ouvert' AND chiffre_id = ANY(:cids) ORDER BY id DESC LIMIT 20"),
                {"cids": _cids}).mappings()]
            controle = c.execute(text(
                "SELECT ts, robinets_couverts, robinets_non_couverts FROM circuit_controles"
                " ORDER BY id DESC LIMIT 1")).mappings().first()
        except Exception:  # noqa: BLE001
            fuites, eau, controle = [], [], None
    chiffres_map = {cid: {"libelle": ch.libelle, "unite": ch.unite, "niveau": ch.niveau,
                          "moteur": ch.moteur, "portee": ch.portee, "calcul": ch.calcul,
                          "type": ch.type, "table": ch.table, "fabrication": ch.fabrication,
                          "definition": ch.definition,
                          "domaine": list(ch.domaine) if ch.domaine else None}
                   for cid, ch in CHIFFRES.items()}
    robinet = {"id": rid, "categorie": rb.categorie,
               "categorie_nom": _etats.categorie_affichage(rb.categorie), "nom": rb.nom,
               "parent": rb.parent, "route": rb.route, "chiffres": list(rb.chiffres),
               "hors_registre": rb.hors_registre}
    robinet["hors_moteur"] = _etats.hors_moteur_de(robinet, chiffres_map)
    # CIRCUIT-4 (lot 5.2) — le détail dit le MÊME état que la liste : les écarts à la règle du
    # robinet (fiches verdict=ecart, join par chiffre) entrent dans le ctx, et chaque chiffre
    # porte sa règle (classe, verdict, référence + extrait) pour les badges.
    from .. import regles as _regles
    _v = _regles.robinets_par_verdict({rid: list(rb.chiffres)})
    ctx = {"fuite_robinets": {rid} if fuites else set(),
           "eau_ancienne_robinets": {rid} if eau else set(),
           "ecart_regle_robinets": _v["ecart"], "chiffres": chiffres_map}
    robinet["etat"] = list(_etats.etat_robinet(robinet, ctx))
    chiffres = []
    for cid in rb.chiffres:
        ch = chiffres_map.get(cid, {})
        chiffres.append({"id": cid, **ch,
                         "hors_moteur": _etats.est_hors_moteur(ch.get("calcul")),
                         "regle": _regles.pour_api(cid)})
    amont_slugs = sorted({s for cid in rb.chiffres for s in
                          [x for x, cs in r2c.items() if cid in cs]})
    amont = [{"slug": s, "nom": slug_nom.get(s, s)} for s in amont_slugs]
    return {"robinet": robinet, "chiffres": chiffres, "amont": amont,
            "fuites": [{**f, "depuis": f["depuis"].isoformat() if hasattr(f["depuis"], "isoformat")
                        else f["depuis"]} for f in fuites],
            "eau_ancienne": eau,
            "dernier_controle": ({"ts": controle["ts"].isoformat(),
                                  "robinets_couverts": controle["robinets_couverts"],
                                  "robinets_non_couverts": controle["robinets_non_couverts"]}
                                 if controle else None)}


@router.get("/admin/circuit/pompe")
def admin_circuit_pompe(request: Request) -> dict:
    """CIRCUIT-P (lot 1.3) — le bloc de la page de détail de la POMPE : run servi + candidat, ce
    qui attend (résiduel), moteurs et pointeurs, horloges qui touchent l'eau."""
    from .auth import exiger_admin
    exiger_admin(request)
    from .. import bascule_flux, manifeste, runs
    from ..db import session_scope
    from ..jobs import TOUCHE_EAU
    from ..registre import CHIFFRES
    with session_scope() as s:
        m = manifeste.lire() or manifeste.construire_depuis_pointeurs(s)
        runs_list = bascule_flux.runs_termines(s, limit_ecart=0)
        residuel = bascule_flux.residuel_entrees_changees(s)
    servi = runs.current()
    candidat = next((r["label"] for r in runs_list if r.get("statut") == "termine"
                     and r.get("label") != servi), None)
    moteurs = sorted({c.moteur for c in CHIFFRES.values() if c.moteur})
    # pointeurs de run : tant qu'ils ne sont pas un seul (le manifeste), on le dit (règle 3.2).
    pointeurs = {k: m.get(k) for k in ("scoring_run", "mvt_run", "division_run",
                                       "residuel_run_seq") if m and m.get(k)}
    distincts = {v for k, v in pointeurs.items() if k != "residuel_run_seq" and v}
    return {"run_servi": servi, "candidat": candidat, "manifeste": m, "residuel": residuel,
            "precedent": (m or {}).get("precedent"),
            # BASCULE-DIVISION-UI — signal « garder la division sur le run servi » (découpe du candidat
            # incomplète) ; réutilise la valeur déjà calculée par runs_termines (aucune requête en plus).
            "division_incomplete": next((r.get("division_incomplete") for r in runs_list
                                         if r.get("label") == candidat), None),
            "moteurs": [{"nom": x} for x in moteurs], "n_moteurs": len(moteurs),
            "n_chiffres": len(CHIFFRES), "pointeurs": pointeurs,
            "pointeurs_multiples": len(distincts) > 1,
            "jobs_eau": sorted(TOUCHE_EAU)}


#: CIRCUIT-P2 (lot 2.3) — « à jour et vérifiés », défini UNE fois, en français, ici.
_DEF_A_JOUR = ("Un réservoir est « à jour et vérifié » quand sa version chez le producteur est celle "
               "de son réservoir, que son dernier contrôle est plus récent que sa cadence, et que "
               "son filtre est passé sans bloquant. Un réservoir sous sentinelle mais jamais "
               "contrôlé n'est pas « à jour » — il est « à vérifier ».")


@router.get("/admin/circuit/compteur")
def admin_circuit_compteur(request: Request) -> dict:
    """CIRCUIT-P2 (lot 2.2) — la page de détail du repère « N / 68 » : les réservoirs servis rangés
    par état (à jour / à regarder / vides ou manuels), la définition de « à jour et vérifiés »
    (règle 2.3), et les lignes de `data_sources` NON servies (retirées, doublons, hubs dormants),
    listées une seule fois sous « N lignes en base non servies »."""
    from .auth import exiger_admin
    exiger_admin(request)
    from .. import circuit_etats as _etats
    from ..db import engine
    from ..sources_catalog import SOURCES_MASQUEES
    with engine().begin() as c:
        reservoirs = _assembler_reservoirs(c)
        for r in reservoirs:
            r["etat"] = list(_etats.etat_reservoir(r))
        rows = c.execute(text(
            "SELECT id, name, provider, status, COALESCE(technical_notes, '') AS tn,"
            " COALESCE(affichage_desactive, false) AS off, alias_de, retiree_raison"
            " FROM data_sources ORDER BY name")
        ).mappings().all()
    servis_ids = {r["id"] for r in reservoirs}
    noms_par_id = {row["id"]: row["name"] for row in rows}
    non_servies = []
    for row in rows:
        if row["id"] in servis_ids:
            continue
        # CIRCUIT-5 lot 2 — le STATUT de première classe fait foi (le préfixe de note reste
        # en ceinture) : alias (avec sa cible), retirée (avec sa raison), hub, chantier.
        statut, tn = (row["status"] or "").lower(), row["tn"]
        raison = (f"alias de « {noms_par_id.get(row['alias_de'], '?')} »" if statut == "alias" else
                  f"retirée — {row['retiree_raison'] or 'raison en note'}" if statut == "retiree" else
                  "hub (portail, jamais un réservoir)" if statut == "hub" else
                  "chantier nommé (a_faire)" if statut == "a_faire" else
                  "non disponible — partenariat requis" if statut == "partenariat_requis" else
                  "retirée" if tn.startswith("RETIRÉ") else
                  "doublon" if tn.startswith("DOUBLON") else
                  "dormante (jamais servie)" if tn.startswith("DORMANT") else
                  "désactivée au dashboard" if row["off"] else
                  "masquée" if row["name"] in SOURCES_MASQUEES else
                  "hors vitrine")
        non_servies.append({"id": row["id"], "nom": row["name"],
                            "producteur": row["provider"], "raison": raison})
    part = _etats.partition_reservoirs(reservoirs)
    # CIRCUIT-5 lot 6.2 — la CARTE table → réservoir (lot 1.1) se lit ICI, sur le détail du
    # repère « 68 » : pour chaque réservoir servi, ses tables et couches spatial_layers.
    # SOURCES-FIX-2 lot D — le millésime affiché est le MÊME magasin unique que la page Circuit
    # (r["millesime"] = source_millesime composé, repli registre en compat), plus RESERVOIR_TABLES
    # comme 2ᵉ vérité. `registre_note` garde la note descriptive du registre (tables/rôle), séparée.
    from ..registre import tables as _tables
    carte = []
    for r in sorted(reservoirs, key=lambda x: x["nom"]):
        slug = _etats.slug_reservoir(r["nom"])
        rt = _tables.RESERVOIR_TABLES.get(slug or "")
        carte.append({
            "id": r["id"], "nom": r["nom"], "slug": slug,
            "tables": list(rt.tables) if rt else [],
            "couches": list(rt.couches) if rt else [],
            "millesime": r["millesime"],
            "note": (rt.note if rt else "ABSENT de la carte (registre/tables.py)"),
        })

    def _bloc(pred):
        return [{"id": r["id"], "nom": r["nom"], "producteur": r["producteur"], "etat": r["etat"]}
                for r in reservoirs if pred(r)]
    return {
        "compteurs": part,
        "definition": _DEF_A_JOUR,
        "groupes": [
            {"cle": "a_jour", "titre": "À jour et vérifiés",
             "reservoirs": _bloc(lambda r: r["etat"][0] == "mint")},
            {"cle": "a_regarder", "titre": "À regarder",
             "reservoirs": _bloc(lambda r: r["etat"][0] not in ("mint", "gris"))},
            {"cle": "vides", "titre": "Vides ou manuels",
             "reservoirs": _bloc(lambda r: r["etat"][0] == "gris")},
        ],
        "non_servies": non_servies,
        "carte": carte,
    }
