"""OUTIL-PERMIS-FIX-16 (contre-audit 02-PERMIS-ASTRA-8) — FILET ROUGE (LOT 0).

Chaque test prouve un point par CE QUE L'UTILISATEUR REÇOIT (fonction de calcul servie,
opération rendue, historique de fiche). Tous ÉCHOUENT sur le code/les données d'avant les
correctifs LOT 1→5 ; ils passent une fois les correctifs posés (et la ré-ingestion/rebuild faits).

Base lue : `labuse` (LABUSE_DATABASE_URL). Lecture seule.
"""
from __future__ import annotations

import datetime as dt

import pytest
from sqlalchemy import text

from labuse.db import session_scope


@pytest.fixture
def db():
    with session_scope() as s:
        yield s


# ── LOT 2 — décret n° 2025-461, article 3 : une autorisation déjà caduque le 27/05/2025 garde
#    son échéance de droit commun (3 ans). 97406000AV1068, autorisée le 04/01/2021, a une échéance
#    de droit commun au 04/01/2024 (< 27/05/2025) → PAS de prorogation → échéance 04/01/2024,
#    jamais 04/01/2025. ──────────────────────────────────────────────────────────────────────────
def test_echeance_autorisation_deja_caduque_garde_droit_commun():
    from labuse.ingestion.pc_caducs import _echeance
    echeance, base = _echeance(dt.date(2021, 1, 4))
    assert echeance == dt.date(2024, 1, 4), f"attendu 04/01/2024 (droit commun), obtenu {echeance}"
    assert "R.424-17" in base


# ── LOT 3 — un permis sur plusieurs parcelles garde toutes ses lignes. Le NUM 9744121620163 porte
#    DEUX dossiers (un PC sur BO0239, un DP sur CO0082) ; l'historique de 97412000BO0239 doit porter
#    ce PC (avant : écrasé par la ligne CO0082, BO0239 sort du signal). ────────────────────────────
def test_bo0239_porte_son_pc(db):
    from labuse.api.site_voisinage import historique_permis
    h = historique_permis(db, "97412000BO0239")
    assert h is not None, "97412000BO0239 n'a aucun historique (PC perdu à l'import)"
    nums = {p["permit_id"] for p in h["permis"]}
    assert "9744121620163" in nums, f"PC 9744121620163 absent de BO0239 ; vus : {nums}"


# ── LOT 4 — Scan patrimoine : le pétitionnaire est celui que Sitadel nomme, PAS le propriétaire
#    cadastral. Pour le PC 97441626A0008, Sitadel nomme GUYAB IMMO (SIREN 910668011) ; IDEA GROUPE
#    n'est que le propriétaire cadastral et ne doit jamais être présenté comme demandeur. ──────────
def test_petitionnaire_sitadel_distinct_du_proprietaire(db):
    import labuse.api.veille_promoteurs as vp
    ops = vp._operations(db, [0, 5, 6], "Saint-Pierre", "2026-01-01")
    op = next((o for o in ops if "97416000IM0092" in o.get("idus", [])), None)
    assert op is not None, "opération sur IM0092 (PC 97441626A0008) introuvable"
    # le pétitionnaire Sitadel est servi, nommé, avec son SIREN
    assert op.get("petitionnaire_nom") == "GUYAB IMMO", op.get("petitionnaire_nom")
    assert op.get("petitionnaire_siren") == "910668011", op.get("petitionnaire_siren")
    # le propriétaire cadastral est servi À PART et n'est JAMAIS appelé « demandeur »/« pétitionnaire »
    assert op.get("proprietaire_cadastral_nom") == "IDEA GROUPE"


def test_note_veille_ne_confond_pas_proprietaire_et_demandeur(db):
    import labuse.api.veille_promoteurs as vp
    out = vp.veille_promoteurs(commune="Saint-Pierre", db=db)
    note = out["note"].lower()
    # la note ne doit plus présenter le propriétaire foncier comme le demandeur
    assert "le demandeur = propriétaire" not in note
    assert "propriétaire" in note and ("pétitionnaire" in note)


# ── LOT 5 — « opérations déposées depuis » : un dépôt connu à l'année seule ne doit pas basculer à 0
#    le 2 janvier. Saint-Pierre doit rendre le MÊME compte au 01/01/2026 et au 02/01/2026. ─────────
def test_depot_depuis_pas_de_falaise_du_2_janvier(db):
    import labuse.api.veille_promoteurs as vp
    n1 = len(vp._operations(db, [0, 5, 6], "Saint-Pierre", "2026-01-01"))
    n2 = len(vp._operations(db, [0, 5, 6], "Saint-Pierre", "2026-01-02"))
    assert n1 == n2, f"falaise artificielle : {n1} au 01/01 vs {n2} au 02/01"
    assert n1 >= 1


# ── LOT 1 — l'historique de fiche ne fige plus une panne technique dans le cache. Le garde-fou
#    `_fiche_contient_panne` existe et refuse de mettre en cache une fiche portant un bloc
#    « indisponible — erreur technique ». 97415000DP0016 rend un historique réel (pas None). ───────
def test_garde_fou_panne_non_cachee():
    import labuse.api.app as app
    assert app._fiche_contient_panne(
        {"historique_site": {"indisponible": True, "raison": "erreur technique"}}) is True
    assert app._fiche_contient_panne(
        {"historique_site": {"permis": [], "indisponible": None}, "voisinage_proche": None}) is False


def test_dp0016_historique_reel(db):
    from labuse.api.site_voisinage import historique_permis
    h = historique_permis(db, "97415000DP0016")
    assert h is not None and h["n_permis"] >= 1
    assert h.get("caducite") is not None   # DP0016 est caduc (PC octroyé non réalisé)
