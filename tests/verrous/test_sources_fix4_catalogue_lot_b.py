"""SOURCES-FIX-4 lot B — verrous du catalogue (code seul, sans base)."""
from __future__ import annotations

import re

import pytest

from labuse.ingestion import seed_sources as ss

pytestmark = [pytest.mark.verrous]

INTERDITS = re.compile(r"latest|non dat|non enregistr|Saint-Paul$|; Saint-Paul", re.I)
NOMS = {r["name"] for r in ss.SOURCES}


#: sources posées par un autre seed que SOURCES (contours communaux : seed geo.api.gouv)
HORS_SOURCES = {"Communes La Réunion — contours (IGN ADMIN EXPRESS via geo.api.gouv, seed)"}


def test_corrections_portent_sur_des_sources_du_catalogue():
    assert set(ss.CORRECTIONS_MILLESIME) <= NOMS | HORS_SOURCES, set(ss.CORRECTIONS_MILLESIME) - NOMS


def test_corrections_ont_une_preuve_et_un_libelle_honnete():
    for nom, (mill, horizon, preuve) in ss.CORRECTIONS_MILLESIME.items():
        assert preuve.startswith("fiche "), nom
        if mill is not None:
            assert not INTERDITS.search(mill), (nom, mill)
        if horizon:
            assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", horizon), (nom, horizon)


def test_aucun_mode_cron_sans_job_au_registre():
    """Un mode cron_* n'est honnête que si un job du registre recharge la source (défauts 96/113/136/140)."""
    from labuse import jobs
    crons = {n for n, (mode, _j, _s) in ss.MODE_ET_CADENCE.items() if mode.startswith("cron")}
    # source → job qui la recharge (déclaré ici : toute nouvelle source en cron doit être ajoutée)
    attendus = {
        "SITADEL (autorisations d'urbanisme)": "ingest-sitadel",
        "DPE ADEME (logements existants)": "ingest-dpe",
        "RNB — Référentiel National des Bâtiments": "ingest-rnb",
        "ABF / Monuments historiques": "ingest-abf",
        "CatNat (arrêtés GASPAR / Géorisques)": "ingest-catnat",
        "RNIC — registre national des copropriétés (Anah)": "ingest-rnic",
        "SIRENE établissements géolocalisés": "ingest-sirene",
    }
    inconnues = {n for n in crons if n not in attendus}
    assert not inconnues, f"mode cron sans job déclaré : {sorted(inconnues)}"
    src = open(jobs.__file__, encoding="utf-8").read()
    for job in set(attendus.values()):
        assert f'"{job}"' in src, job


def test_modes_declares_pour_les_sources_sans_mode():
    for nom in ("Communes La Réunion — contours (IGN ADMIN EXPRESS via geo.api.gouv, seed)",
                "Population légale (INSEE via geo.api.gouv)"):
        assert nom in ss.MODE_ET_CADENCE


def test_source_sans_donnee_stockee_declaree_absente():
    assert ss.MODE_ET_CADENCE["Carte hypsométrique du littoral (DEAL Lizmap)"][0] == "absente"


def test_correction_ne_recouvre_pas_une_source_rechargee_apres_l_audit():
    """Une source rechargée après l'audit garde l'étiquette de son ingesteur (seed ne la ramène pas)."""
    import inspect
    from labuse.ingestion import seed_sources as ss
    src = inspect.getsource(ss.appliquer_corrections_catalogue)
    assert "last_sync_at" in src and "CORRECTIONS_AUDITEES_LE" in src


def test_etiquettes_tiennent_dans_la_colonne():
    """`data_sources.source_millesime` est un varchar(64) : une étiquette plus longue fait échouer seed()."""
    from labuse.ingestion import seed_sources as ss
    trop = {n: len(m) for n, (m, _h, _p) in ss.CORRECTIONS_MILLESIME.items() if m and len(m) > 64}
    trop |= {r["name"]: len(r["source_millesime"]) for r in ss.SOURCES
             if r.get("source_millesime") and len(r["source_millesime"]) > 64}
    assert not trop, trop


def test_ort_date_son_chargement():
    """Défaut 133 (fiche 128) : l'ingesteur ACV/PVD/ORT pose last_sync_at de sa source."""
    import inspect

    from labuse.ingestion import ort
    src = inspect.getsource(ort.ingest_ort)
    assert "SET last_sync_at = now()" in src and "SOURCE_NAME" in src


def test_fonds_de_carte_servis_sont_au_catalogue():
    """Défaut 154 (F-10) : chaque fond IGN relayé par le code (proxy ortho + Plan IGN du front) a sa
    couche déclarée sur la ligne catalogue des fonds en direct ; changer une couche sans la déclarer casse."""
    import re
    from pathlib import Path

    from labuse.api import ortho_proxy
    from labuse.ingestion import seed_sources as ss
    servies = {layer for cle, (layer, _fmt) in ortho_proxy._COUCHES.items() if cle != "monde"}
    front = Path(__file__).resolve().parents[2] / "frontend/src/components/map/basemaps.ts"
    servies |= set(re.findall(r"WMTS\('([A-Z0-9_.\-]+)'", front.read_text()))
    assert servies <= set(ss.FONDS_IGN_COUCHES), servies - set(ss.FONDS_IGN_COUCHES)
    ligne = next(r for r in ss.SOURCES if r["name"] == ss.FONDS_IGN_EN_DIRECT)
    assert all(c in ligne["technical_notes"] for c in ss.FONDS_IGN_COUCHES)
    assert ss.FONDS_IGN_EN_DIRECT in ss.MODE_ET_CADENCE and not ss.verifier_catalogue([ligne])


def test_couche_densifier_declare_ses_reservoirs():
    """Défaut 155 (F-11) : la couche « Densifier l'existant » nomme les réservoirs amont du moteur
    renouvellement (elle disait « aucune source ») ; le texte web du Copilote reste sans réservoir
    PAR CONSTRUCTION — il cite l'URL de chaque page (recherche_web) et porte le marquage « web »."""
    import inspect

    from labuse.copilote_v2 import outils
    from labuse.registre.donnees import DONNEES
    for cle in ("densifier_couche", "n_densifiables"):
        assert {"cadastre_api_carto", "bd_topo", "gpu_plu_api_carto"} <= set(DONNEES[cle].reservoirs)
    assert "cit" in inspect.getsource(outils.recherche_web) and "url" in inspect.getsource(outils.recherche_web)


def test_lignes_propres_f01_f03_datees_par_leur_ecrivain():
    """G5 : les lignes 158-160 (ex-fantômes F-01/F-02/F-03) sont datées par leur écrivain — une
    ligne vitrine sans date ni mention « jamais » casse la garantie."""
    import inspect

    from labuse import preemption_safer
    from labuse.ingestion import cdl_perimetres, gpu_infos
    for f in (cdl_perimetres.ingest_cdl_perimetres, gpu_infos.ingest_gpu_infos, preemption_safer.materialiser):
        assert "SET last_sync_at = now()" in inspect.getsource(f), f.__name__
