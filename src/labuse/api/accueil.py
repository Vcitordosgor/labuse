"""M55-D stage 9 — /accueil/chiffres : les chiffres PROUVÉS de la page d'accueil.

AUCUN chiffre en dur (doctrine) : tout est MESURÉ en base ou lu d'un artefact versionné
(golden), agrégé ici et mis en cache 1 h (les requêtes lourdes — dataset d'entraînement,
ensembles fonciers, bascules — ne coûtent qu'une fois par heure). Un chiffre introuvable
vaut null : le front le masque, il ne l'invente pas.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from .. import runs
from .. import sources_catalog as _srccat

router = APIRouter(tags=["accueil"])

# M80 / DONNEES-2 (B4) — le run précédent n'est PLUS codé en dur ni figé à l'import : il est lu VIVANT
# de config/run_precedent.txt via `runs.precedent()` (même mécanisme que `runs.current()` pour le servi).
# Un nom de run hardcodé rendait la purge dangereuse ; une constante figée mentait après une bascule.
# Le diff des tiers entre les deux runs SERVIS successifs reste TOUJOURS calculé, jamais figé.

#: fenêtre d'ENTRAÎNEMENT du modèle SERVI, alignée sur le FREEZE du run (reports/q-v14/FREEZE-q_v14.json,
#: protocole_12m.train = 2017-2023 ; 2024 = calibration, 2025 = test tenu hors apprentissage). Sert UNIQUEMENT
#: le compteur affiché `ventes_train` du bloc chiffres de l'accueil — aucun calcul score/Signal/run ne le lit.
TRAIN_ANNEES = (2017, 2023)

_cache: dict = {"at": 0.0, "data": None}
_CACHE_TTL_S = 3600


def get_db():
    from .app import get_db as _g
    yield from _g()


def _golden_counts() -> tuple[int | None, int | None]:
    """(parcelles, vérifications) du golden versionné — null si le fichier n'est pas déployé."""
    for base in (Path(__file__).resolve().parents[3], Path.cwd()):
        f = base / "reports" / "m6-audit" / "golden" / "golden-parcelles.json"
        if f.exists():
            try:
                d = json.loads(f.read_text())
                parcelles = d if isinstance(d, list) else d.get("parcelles", d)
                n = len(parcelles)
                items = parcelles if isinstance(parcelles, list) else list(parcelles.values())
                verifs = sum(len(p.get("champs", p)) if isinstance(p, dict) else 0 for p in items)
                return n, verifs or None
            except Exception:  # noqa: BLE001 — un golden illisible ne casse pas l'accueil
                return None, None
    return None, None


@router.get("/accueil/chiffres")
def accueil_chiffres(db: Session = Depends(get_db)) -> dict:
    now = time.time()
    if _cache["data"] is not None and now - _cache["at"] < _CACHE_TTL_S:
        return _cache["data"]

    def one(sql: str, params: dict | None = None) -> int | None:
        try:
            v = db.execute(text(sql), params or {}).scalar()
            return int(v) if v is not None else None
        except Exception:  # noqa: BLE001 — un chiffre indisponible = null, jamais une invention
            return None

    from ..cadastre_disparue import filtre_vivant_sql
    filtre_actuel = filtre_vivant_sql(db, "p")
    caducs_total = one("SELECT count(*) FROM pc_caducs")
    caducs_actuels = one("SELECT count(*) FROM pc_caducs c JOIN parcels p USING (idu) WHERE true" + filtre_actuel)
    golden_parcelles, golden_verifs = _golden_counts()
    # CIRCUIT-2 lot 1.6 — deux compteurs calculés par le moteur nommé `plateforme_compteurs`
    # (ids registre n_parcelles_ile, n_bascules_7j) : ce robinet ne calcule plus, il appelle.
    from ..registre.moteurs.plateforme import bascules_tiers_hauts, compte_parcelles_ile
    data = {
        # ── bloc 1 · « Je couvre tout » ──
        # RETOURS-10 (T2) — le nombre de parcelles du run servi est DÉJÀ matérialisé dans le registre
        # `p_score_v2_runs.n_parcelles` (avec sa date `computed_at`) : lecture par clé primaire, instantanée.
        # L'ancien `count(*) FROM parcel_p_score_v2 WHERE run_id` faisait un Parallel Seq Scan de 3 M lignes
        # (~2 s mesuré sur la base réelle). Repli sur le count vif si le registre ne connaît pas le run.
        "parcelles": compte_parcelles_ile(db, runs.current()),
        "communes": one("SELECT count(DISTINCT commune) FROM parcels"),
        # COUVERTURE-24 (décision Vic 01/12/2026) — UN SEUL nombre partout : `sources_catalog.compter_sources`
        # (sources qui servent réellement le client : données propres ou flux affiché, ET lues par un écran,
        # un export ou le Copilote). Jamais écrit en dur.
        "sources": _srccat.compter_sources(db),
        # ── bloc 2 · « Je ne devine pas » ──
        "ventes_train": one(
            "SELECT count(*) FROM p_model_ext_dataset WHERE label_l2 = 1 AND annee BETWEEN :a AND :b",
            {"a": TRAIN_ANNEES[0], "b": TRAIN_ANNEES[1]}),
        "communes_calibrees": one(
            "SELECT count(*) FROM (SELECT p.commune FROM parcels p JOIN parcel_zone_plu z USING (idu) "
            "GROUP BY p.commune HAVING count(*) >= 100) t"),
        "golden_parcelles": golden_parcelles,
        "golden_verifs": golden_verifs,
        # ── bloc 3 · « Je vois ce que personne ne voit » ──
        "defisc_actives": one("SELECT count(*) FROM defisc_fenetres WHERE fenetre_active"),
        "permis_caducs": caducs_total,
        "permis_caducs_actuels": caducs_actuels,
        "permis_caducs_archives": caducs_total - caducs_actuels if None not in (caducs_total, caducs_actuels) else None,
        "ensembles_fonciers": one(
            "SELECT count(*) FROM (SELECT siren FROM parcelle_personne_morale "
            "WHERE groupe = 0 AND siren IS NOT NULL GROUP BY siren "
            "HAVING count(DISTINCT idu) >= 3) t"),
        "bascules_tiers_hauts": bascules_tiers_hauts(
            db, runs.current(), runs.precedent()),   # DONNEES-2 (B4) — pointeur vivant
        "run_label": runs.current(),
    }
    _cache.update(at=now, data=data)
    return data


_cs_cache: dict = {"at": 0.0, "data": None}


@router.get("/accueil/cette-semaine")
def accueil_cette_semaine(db: Session = Depends(get_db)) -> dict:
    """B4 (M83) — trois signaux d'activité, MESURÉS en base. Doctrine « un zéro n'est pas une
    absence » : si une source est en retard d'ingestion, on le DIT (fraîcheur + dernière donnée)
    plutôt qu'un zéro trompeur. DVF n'a PAS de date de publication en base (seul date_mutation) : la
    fraîcheur se lit sur le dernier trimestre RÉEL (≥ 50 ventes), jamais sur un enregistrement isolé.
    Cache court (5 min) — requête légère."""
    now = time.time()
    if _cs_cache["data"] is not None and now - _cs_cache["at"] < 300:
        return _cs_cache["data"]

    def scal(sql: str, params: dict | None = None):
        try:
            return db.execute(text(sql), params or {}).scalar()
        except Exception:  # noqa: BLE001
            return None

    # OUTIL-PERMIS-FIX-9 (point 2) — ces signaux « cette semaine » se fondaient sur DR_DEPOT
    # (`date_depot`), une colonne CORROMPUE : une date de dépôt fausse (p. ex. 2020 pour un permis
    # autorisé en 2026) sortait le permis des fenêtres 7 j / 30 j → SOUS-COMPTAGE, et `derniere`
    # (max date_depot) affichait une date de dépôt brute à l'écran. On se fonde désormais sur la DATE
    # D'AUTORISATION (`date`, fiable, 100 % présente) : les compteurs comptent les permis AUTORISÉS sur
    # 7 j / 30 j, `derniere` = dernière autorisation intégrée (même sens que le libellé de l'outil
    # Permis « dernière autorisation intégrée le … »). Aucune date de dépôt contradictoire ne peut donc
    # fausser un compte ni s'afficher ici.
    permis_7j = scal("SELECT count(*) FROM sitadel_permits WHERE date > now()::date - 7")
    permis_30j = scal("SELECT count(*) FROM sitadel_permits WHERE date > now()::date - 30") or 0
    permis_max = scal("SELECT max(date) FROM sitadel_permits")

    ventes_7j = scal("SELECT count(*) FROM dvf_mutations WHERE date_mutation > now()::date - 7")
    ventes_30j = scal("SELECT count(*) FROM dvf_mutations WHERE date_mutation > now()::date - 30") or 0
    ventes_trim = scal(
        "SELECT to_char(max(q), 'YYYY\"T\"Q') FROM (SELECT date_trunc('quarter', date_mutation) AS q "
        "FROM dvf_mutations GROUP BY 1 HAVING count(*) >= 50) t")

    try:
        from .. import veille_plu
        communes_plu = sum(1 for e in veille_plu._registre().values() if veille_plu.procedure_active(e))
    except Exception:  # noqa: BLE001
        communes_plu = None

    data = {
        # frais = la source a bougé récemment (≥ un seuil d'activité sur 30 j) — sinon la ligne DIT la
        # dernière donnée au lieu d'un « 0 cette semaine » trompeur.
        "permis": {"n_7j": int(permis_7j or 0), "frais": permis_30j >= 10,
                   "derniere": str(permis_max)[:10] if permis_max else None},
        "ventes": {"n_7j": int(ventes_7j or 0), "frais": ventes_30j >= 20,
                   "dernier_trimestre": ventes_trim, "sans_date_publication": True},
        "communes_procedure_plu": communes_plu,
    }
    _cs_cache.update(at=now, data=data)
    return data


_fr_cache: dict = {"at": 0.0, "data": None}


def _milliers(n: int) -> str:
    """12345 → « 12 345 » (espace groupant), sobre et sans dépendance de locale."""
    return f"{int(n):,}".replace(",", " ")


@router.get("/accueil/fraicheur")
def accueil_fraicheur(db: Session = Depends(get_db)) -> dict:
    """RETOURS-8 (R2) — le client ne doit JAMAIS croire que LABUSE est en retard. L'ancien bandeau
    « N sources en retard » DISPARAÎT : à la place, deux chiffres réels et lus — nombre de sources
    affichées, nombre de parcelles couvertes → « voir les données ». La notion de retard (nouvelle
    version, à rafraîchir, rappel manuel) reste au dashboard admin (R1), jamais ici. Ton toujours
    neutre (`ok`) : aucun rouge côté client. Cache court (5 min)."""
    now = time.time()
    if _fr_cache["data"] is not None and now - _fr_cache["at"] < 300:
        return _fr_cache["data"]

    n_sources = 0
    n_parcelles = 0
    pas_a_jour = 0
    try:
        n_sources = _srccat.compter_sources(db)   # COUVERTURE-24 — le nombre unique
    except Exception:  # noqa: BLE001 — la ligne d'accueil ne casse jamais la page
        pass
    try:
        # CHASSE-DONNEES-FIX-1 (Lot 2) — le parc VIVANT (disparues du cadastre exclues), comme
        # /accueil/chiffres (run servi) et la carte : la ligne fraîcheur affichait 434 582 (1 353
        # disparues incluses) à côté de 433 229 servies — deux « parcelles » sur le même écran.
        from .. import cadastre_disparue as _cd
        _vivant = _cd.filtre_vivant_sql(db, "parcels")
        n_parcelles = int(db.execute(text(
            f"SELECT count(*) FROM parcels WHERE true{_vivant}")).scalar() or 0)  # noqa: S608
    except Exception:  # noqa: BLE001
        pass
    try:
        # projection client (R2) : « pas à jour » = les seules nouvelles versions détectées par l'agent.
        from .. import etats_sources as _es
        pas_a_jour = _es.compteurs(_es.lister_etats(db, ids=_srccat.ids_comptees(db)))["pas_a_jour"]
    except Exception:  # noqa: BLE001
        pass

    phrase = f"{n_sources} sources · {_milliers(n_parcelles)} parcelles"
    data = {"ton": "ok", "phrase": phrase, "n_sources": n_sources, "n_parcelles": n_parcelles,
            "pas_a_jour": pas_a_jour, "cta": "voir les données"}
    _fr_cache.update(at=now, data=data)
    return data
