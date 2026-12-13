"""Reçus du matin. Le rendu ne fait ni appel réseau ni lecture du disque."""

import json
import re
from collections import Counter
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import text

from . import circuit_garanties, controle_millesime, matin_producteurs, sentinelle, sources_catalog
from .etats_sources import est_surveillee

REUNION = ZoneInfo("Indian/Reunion")
JOURS = "lundi mardi mercredi jeudi vendredi samedi dimanche".split()
MOIS = "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split()


def preparer(db):
    db.execute(
        text("""CREATE TABLE IF NOT EXISTS matin_recus (
        jour date NOT NULL, source_id integer NOT NULL, preuve jsonb NOT NULL, finalise boolean NOT NULL DEFAULT false,
        PRIMARY KEY (jour, source_id))""")
    )
    db.execute(
        text("""CREATE TABLE IF NOT EXISTS matin_ingestions (
        source_id integer PRIMARY KEY, version text NOT NULL, fin timestamptz NOT NULL)""")
    )


def acquitter(db, source_id, version):
    """Appelé uniquement après succès de l'ingestion, jamais à son lancement."""
    if version:
        preparer(db)
        db.execute(
            text("""INSERT INTO matin_ingestions VALUES (:id,:v,clock_timestamp())
            ON CONFLICT (source_id) DO UPDATE SET version=excluded.version,fin=excluded.fin"""),
            {"id": source_id, "v": version},
        )


def preuves_agents(db):
    """Le dernier rapport peut être un échec même si source_veille garde un ancien succès."""
    ids = [r["id"] for r in circuit_garanties.sources_sans_amont(db)]
    if not ids or not db.execute(text("SELECT to_regclass('source_agent_rapports')")).scalar():
        return {}
    rows = db.execute(
        text("""
        SELECT DISTINCT ON (source_id) source_id, ts, verdict,
            nullif(trim(preuve->>'url'),'') IS NOT NULL AND
            nullif(trim(preuve->>'extrait'),'') IS NOT NULL AS documente
        FROM source_agent_rapports WHERE source_id=ANY(:ids)
        ORDER BY source_id, ts DESC, id DESC"""),
        {"ids": ids},
    ).mappings()
    preuves = dict.fromkeys(ids)
    for r in rows:
        if r["documente"] and r["verdict"] in ("nouvelle", "a_jour"):
            preuves[r["source_id"]] = r["ts"]
    return preuves


def raison(r, maintenant, agents):
    m, t = r["methode"], r["passage"]
    if m == "rappel":
        return "rappel manuel uniquement"
    if not m:
        return "aucune sonde configurée"
    if not r["actif"]:
        return "sonde désactivée"
    if m == "agent" and r["id"] not in agents:
        return "hors du périmètre actuel de l’agent"
    if m != "agent" and not est_surveillee(m, True):
        return "aucune méthode de contrôle reconnue"
    if not t or t > maintenant:
        return "aucun passage attesté"
    if m == "agent":
        if agents[r["id"]] != t:
            return "dernier rapport de l’agent sans preuve concordante"
        if maintenant - t >= timedelta(days=15):
            return "dernier contrôle de l’agent trop ancien"
    elif t < maintenant.replace(hour=0, minute=0, second=0, microsecond=0):
        return "aucun passage cette nuit"
    if r["statut"] not in ("ok", "nouvelle_version"):
        msg = (r["message"] or "").lower()
        if msg in (
            sentinelle.COMMUNE,
            sentinelle.TEMOIN,
            sentinelle.TROP_COURT,
            sentinelle.CATALOGUE,
            "réponse vide ou version absente",
        ):
            return msg
        if "timeout" in msg or "timed out" in msg or "délai" in msg:
            return "délai de réponse dépassé"
        return "producteur injoignable" if r["statut"] == "injoignable" else "réponse illisible"
    if m == "entete" and "request=getcapabilities" in (r.get("url_version") or "").lower():
        return sentinelle.CATALOGUE
    if m == "temoin" and (r["vu"] in ("0", "1") or "/gpu/document" in (r.get("url_version") or "")):
        return sentinelle.TEMOIN
    if (r["vu"] or "").strip().lower() in ("", "0", "false", "none", "[]", "{}", "null", "taille:0"):
        return "réponse vide ou version absente"
    return ""


def motif_ligne(d, now, agents):
    """Même critère pour la fraîcheur et les écrans, sans dépendre des tables d’archive."""
    return raison(
        dict(
            id=d["id"],
            methode=d["veille_methode"],
            passage=d["dernier_passage_at"],
            actif=d["veille_actif"],
            statut=d["veille_statut"],
            message=d["dernier_message"],
            vu=d["dernier_vu"],
        ),
        now.astimezone(REUNION),
        agents,
    )


def capture_radar(db, t):
    if not db.execute(text("SELECT to_regclass('pige_passes')")).scalar():
        return None
    return db.execute(
        text("SELECT max(captured_at) FROM pige_passes WHERE source='auto' AND captured_at<=:t"), {"t": t}
    ).scalar()


def relever(db, ids=None, maintenant=None, *, sonder=False):
    maintenant = maintenant or datetime.now(REUNION)
    ids = sources_catalog.ids_comptees(db) if ids is None else ids
    agents = preuves_agents(db)
    lignes = db.execute(
        text("""
        SELECT d.id,d.name,d.source_horizon_at,v.url_version,d.source_millesime AS app,v.actif,v.methode,
            v.dernier_statut AS statut,v.dernier_message AS message,
            v.dernier_passage_at AS passage,v.dernier_vu AS vu,
            i.version AS chargee,i.fin AS ingestion,
            p.preuve->>'attente' AS attente_precedente,
            CASE WHEN p.jour=:jour THEN p.preuve->>'publication' END AS publication
        FROM data_sources d LEFT JOIN source_veille v ON v.source_id=d.id
        LEFT JOIN matin_ingestions i ON i.source_id=d.id
        LEFT JOIN LATERAL (SELECT jour,preuve FROM matin_recus
            WHERE source_id=d.id AND jour<=:jour ORDER BY jour DESC LIMIT 1) p ON true
        WHERE d.id=ANY(:ids) ORDER BY d.name"""),
        {"ids": ids, "jour": maintenant.date()},
    ).mappings()
    lignes = list(lignes)
    empreintes = Counter(ligne["vu"] for ligne in lignes if ligne["methode"] in ("temoin", "entete") and ligne["vu"])
    recus = []
    hier = maintenant.replace(hour=7, minute=30, second=0, microsecond=0) - timedelta(days=1)
    for ligne in lignes:
        r = dict(ligne)
        motif = raison(r, maintenant, agents)
        t = r["passage"]
        if not motif and r["methode"] in ("temoin", "entete") and empreintes[r["vu"]] > 1:
            motif = sentinelle.COMMUNE
        radar = r["name"] == "Radar (pige d'annonces)"
        if radar:
            t = capture_radar(db, maintenant)
            motif = "" if t and maintenant - t < timedelta(hours=48) else "aucune capture depuis moins de 48 h"
            r.update(methode="capture", vu=t.isoformat() if t else None)
        attente = r["attente_precedente"]
        chargee = r["chargee"]
        if attente and chargee == attente and r["ingestion"] <= maintenant:
            attente = None
        publication = base = None
        k = matin_producteurs.cle(r["name"])
        if not motif and not radar:
            if k:
                publication, base, retard = matin_producteurs.comparer(
                    db, k, r["url_version"], r["publication"], sonder
                )
                if retard is None:
                    motif = "comparaison avec les données de La Réunion impossible"
                else:
                    attente = publication if retard else None
            else:
                verdict = controle_millesime.verdict(db, dict(r, dernier_vu=r["vu"]))
                if verdict and verdict["etat"] == "a_verifier":
                    motif = "version dans l’application inconnue"
                elif verdict:
                    attente = r["vu"] if verdict["etat"] == "en_retard" else None
                elif (
                    re.fullmatch(r"20\d{2}(?:-\d{2}(?:-\d{2})?)?", r["vu"])
                    and re.fullmatch(r"20\d{2}(?:-\d{2}(?:-\d{2})?)?", r["app"] or "")
                    and len(r["vu"]) == len(r["app"])
                ):
                    attente = r["vu"] if r["vu"] > r["app"] else None
                elif r["methode"] == "api" and re.match(r"^20\d\d-\d\d-\d\dT", r["vu"]):
                    # La modification du catalogue ne date pas la donnée locale.
                    pass
                elif r["statut"] == "nouvelle_version" and not (
                    chargee == r["vu"] and t <= r["ingestion"] <= maintenant
                ):
                    attente = r["vu"]
        ingeree = bool(
            chargee
            and hier < r["ingestion"] <= maintenant
            and chargee != attente
            and not (k and attente and chargee == r["vu"])
        )
        etat = "non vérifiée" if motif else ("moins de 15 jours" if r["methode"] == "agent" else "cette nuit")
        recus.append(
            dict(
                jour=maintenant.date().isoformat(),
                id=r["id"],
                nom=r["name"],
                actif=r["actif"],
                radar=radar,
                publication=publication,
                version_base=base,
                etat=etat,
                verifiee=not motif,
                motif=motif,
                methode=r["methode"],
                passage=t.astimezone(REUNION).isoformat() if t else None,
                vu=r["vu"] if r["methode"] != "rappel" else None,
                app=r["app"],
                attente=attente,
                ingeree=ingeree,
                version_ingeree=chargee if ingeree else None,
            )
        )
    if len(recus) != len(ids):
        raise ValueError("Périmètre incomplet ou dupliqué")
    return recus


def archiver(db, recus, *, finalise=False):
    if recus:
        db.execute(
            text("""INSERT INTO matin_recus (jour,source_id,preuve,finalise) VALUES (:jour,:id,CAST(:preuve AS jsonb),:finalise)
            ON CONFLICT (jour,source_id) DO UPDATE SET preuve=excluded.preuve, finalise=excluded.finalise WHERE NOT matin_recus.finalise"""),
            [dict(jour=r["jour"], id=r["id"], preuve=json.dumps(r), finalise=finalise) for r in recus],
        )


def exploitation(db, maintenant):
    backup = db.execute(
        text("""SELECT fin,compteurs FROM job_runs WHERE nom='backup-postgres'
        AND statut='ok' AND NOT dry_run AND fin<=:t ORDER BY fin DESC LIMIT 1"""),
        {"t": maintenant},
    ).first()
    mesures = db.execute(
        text("""SELECT fin,compteurs FROM job_runs WHERE nom='healthcheck'
        AND NOT dry_run AND fin BETWEEN :depuis AND :t ORDER BY fin"""),
        {"t": maintenant, "depuis": maintenant - timedelta(days=1)},
    ).all()
    derniere = mesures[-1][1] if mesures else {}
    copie = None
    match = re.search(r"(\d{8}-\d{6})\.dump$", derniere.get("copie_dump") or "")
    if match:
        try:
            copie = datetime.strptime(match[1], "%Y%m%d-%H%M%S").replace(tzinfo=REUNION)
        except ValueError:
            pass
    coupures, avant, dernier, trou = 0, maintenant - timedelta(days=1), None, False
    # Un seul timeout ne prouve pas une coupure. Un épisode commence au second échec.
    suite = 0
    for fin, c in mesures:
        sain = None
        if isinstance(c.get("health_ok"), bool) and isinstance(c.get("readyz_ok"), bool):
            sain = c["health_ok"] and c["readyz_ok"]
        trou |= fin - avant > timedelta(minutes=25) or sain is None
        if fin - avant > timedelta(minutes=25):
            suite = 0
        suite = suite + 1 if sain is False else 0
        coupures += int(suite == 2)
        avant, dernier = fin, sain
    if suite == 1:
        dernier = None
    if maintenant - avant > timedelta(minutes=25):
        dernier, trou = None, True
    return dict(
        fin=backup[0] if backup else None,
        taille=backup[1].get("taille_mo") if backup else None,
        copie=copie,
        en_ligne=dernier,
        coupures=coupures,
        incomplet=trou,
    )


def rendre(recus, ops, t):
    sujet = f"LABUSE — {JOURS[t.weekday()]} {t.day} {MOIS[t.month - 1]} {t.year}, 7 h 30"
    radar = [r for r in recus if r.get("radar")]
    lignes_radar = []
    for r in radar:
        quand = datetime.fromisoformat(r["passage"]).strftime("%d/%m à %H h %M") if r["passage"] else None
        detail = "moins de 48 h" if r["verifiee"] else "48 h ou plus"
        lignes_radar.append(
            f"Radar — dernière capture le {quand} · {detail}" if quand else "Radar — aucune capture attestée"
        )
    recus = [r for r in recus if not r.get("radar")]
    non = [r for r in recus if not r["verifiee"]]
    ia = sum(r["etat"] == "moins de 15 jours" for r in recus)
    nuit = len(recus) - ia - len(non)
    attente = [r for r in recus if r["attente"]]
    faites = [r for r in recus if r["ingeree"]]
    fin, copie = ops["fin"], ops["copie"]
    frais = fin and timedelta() <= t - fin < timedelta(hours=30) and ops["taille"]
    distant = copie and timedelta() <= t - copie < timedelta(days=8)
    app = "En ligne" if ops["en_ligne"] else ("Hors ligne" if ops["en_ligne"] is False else "État inconnu")
    soucis = (
        int(not recus and not radar)
        + sum(not r["verifiee"] for r in radar)
        + len(non)
        + len(attente)
        + int(not frais)
        + int(not distant)
        + int(bool(not ops["en_ligne"] or ops["incomplet"] or ops["coupures"]))
    )
    entete = (
        "✅ Tout va bien. Rien à faire."
        if not soucis
        else "⚠️ 1 chose à regarder."
        if soucis == 1
        else f"⚠️ {soucis} choses à regarder."
    )
    taille = f"{ops['taille'] / 1000:.2f} Go".replace(".", ",") if ops["taille"] else "taille inconnue"
    sauvegarde = (
        f"Faite le {fin.astimezone(REUNION):%d/%m/%Y à %H h %M} · {taille}" if fin else "Aucune sauvegarde attestée"
    )
    date_copie = copie.strftime("%d/%m/%Y à %H h %M") if copie else "date inconnue"
    n = ops["coupures"]
    lignes = [
        sujet,
        entete,
        "",
        "SOURCES",
        f"{len(recus)} sources · {nuit} vérifiées cette nuit · {ia} vérifiées il y a moins de 15 jours · {len(non)} NON vérifiées",
        *(f"{r['nom']} — {r['motif']}" for r in non),
        f"{len(faites) + len(attente)} nouvelles versions · {len(faites)} ingérées · {len(attente)} en attente",
        *(f"{r['nom']} — contenu modifié chez le producteur · ingérée" for r in faites),
        *(f"{r['nom']} — contenu modifié chez le producteur · en attente" for r in attente),
        "",
        *lignes_radar,
        *([""] if lignes_radar else []),
        "SAUVEGARDE",
        f"{sauvegarde} · dernière copie hors serveur : {date_copie}",
        "",
        "APPLICATION",
        f"{app} · {n} coupure{'s' if n > 1 else ''} depuis hier"
        + (" (surveillance incomplète)" if ops["incomplet"] else ""),
    ]
    return sujet, "\n".join(lignes)


def envoyer(ctx, dest, transport, settings):
    db = ctx.db
    t = datetime.now(REUNION)
    preparer(db)
    recus = relever(db, maintenant=t)
    sujet, corps = rendre(recus, exploitation(db, t), t)
    ctx.compte(sujet=sujet, sources=len(recus), accepte=False)
    if ctx.dry_run:
        ctx.compte(envoi="dry-run")
        return
    if not dest:
        archiver(db, recus)
        db.commit()
        ctx.compte(envoi="pas-de-destinataire")
        raise RuntimeError("Destinataire du matin absent")
    db.execute(
        text("""CREATE TABLE IF NOT EXISTS matin_envois
        (jour date PRIMARY KEY, retour text NOT NULL)""")
    )
    reserve = db.execute(
        text("""INSERT INTO matin_envois VALUES (:j,'en cours')
        ON CONFLICT DO NOTHING RETURNING jour"""),
        {"j": t.date()},
    ).scalar()
    if not reserve:
        precedent = db.execute(text("SELECT retour FROM matin_envois WHERE jour=:j"), {"j": t.date()}).scalar()
        ctx.compte(envoi=precedent, doublon=True)
        if precedent != "ok":
            raise RuntimeError("Réservation existante sans acceptation confirmée")
        return
    archiver(db, recus, finalise=True)
    db.commit()  # préserver la preuve et éviter un second envoi en cas de réponse perdue
    retour = transport(dest, sujet, corps, settings=settings)
    ctx.compte(envoi=retour.detail, accepte=retour.sent)
    db.execute(text("UPDATE matin_envois SET retour=:r WHERE jour=:j"), {"j": t.date(), "r": retour.detail})
    db.commit()
    if not retour.sent:
        raise RuntimeError("Résumé refusé par le transport")
