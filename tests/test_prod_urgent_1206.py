"""PROD-URGENT-1206 — trois correctifs prouvés.

1. Sitadel : le job `ingest-sitadel` lançait son sous-process avec `cwd=os.getcwd()` ; lancé à la main
   par `sudo -u labuse` depuis /home/ubuntu (750, illisible pour labuse), le chdir de l'enfant levait
   « PermissionError: [Errno 13] Permission denied: '/home/ubuntu' » (prod, 15/11/2026). L'enfant
   hérite désormais du répertoire courant sans chdir.
2. Sitadel : `persist_millesime('sitadel')` (fin du job + fraîcheur de nuit) écrasait par NULL le
   millésime « AAAA-MM » posé par l'ingester → millésime vide en prod.
3. Servitudes : une couche VIDE en base ne doit jamais valoir « hors périmètre » : « Donnée indisponible ».
"""
from __future__ import annotations

import contextlib
import subprocess

from labuse import couverture
from labuse import jobs_impl
from labuse.api import servitudes as sv
from labuse.ingestion import fraicheur

PREEMPTIONS = {
    "zad": "Zone d'aménagement différé (ZAD)",
    "ens_preemption": "Zone de préemption ENS (Département)",
    "cdl_intervention": "Périmètre d'intervention du Conservatoire du littoral",
    "safer_preemption": "Préemption SAFER",
}


# ───────────────────────── 1. Sitadel — sous-process sans chdir ─────────────────────────

def test_sous_process_n_impose_pas_de_cwd(monkeypatch):
    vus = []

    class _P:
        pid, returncode = 0, 0

        def __init__(self, cmd, **kw):
            vus.append(kw)

        def communicate(self, timeout=None):
            return "", ""

    monkeypatch.setattr(jobs_impl.subprocess, "Popen", _P)
    jobs_impl._run_sous_process_borne(["true"], 5)
    jobs_impl._run_sous_process_nice(["true"], 5, None)
    assert len(vus) == 2
    # pas de cwd → aucun chdir dans l'enfant (le geste qui levait PermissionError sur /home/ubuntu)
    assert all(kw.get("cwd") is None for kw in vus)


def test_sous_process_reel_tourne(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    r = jobs_impl._run_sous_process_borne(["pwd"], 10)
    assert r.returncode == 0 and isinstance(r, subprocess.CompletedProcess)


# ───────────────────────── 2. Sitadel — millésime non écrasé ─────────────────────────

class _Sess:
    def __init__(self):
        self.updates = []

    def begin_nested(self):
        return contextlib.nullcontext()

    def execute(self, stmt, params=None):
        sql = str(stmt)
        if sql.lstrip().upper().startswith("UPDATE DATA_SOURCES"):
            self.updates.append((sql, params))

        class _R:
            @staticmethod
            def scalar():
                return None
        return _R()

    def commit(self):
        pass


def test_persist_millesime_sitadel_garde_le_millesime_de_l_ingester():
    s = _Sess()
    fraicheur.persist_millesime(s, only="sitadel")
    (sql, p), = s.updates
    assert p["garde"] is True and p["m"] is None
    assert "WHEN :garde THEN source_millesime" in sql      # le NULL n'écrase plus « AAAA-MM »


def test_persist_millesime_autres_sources_inchangees():
    s = _Sess()
    fraicheur.persist_millesime(s, only="bodacc")
    assert all(p["garde"] is False for _, p in s.updates)


# ───────────────────────── 3. Servitudes — couche vide = donnée indisponible ─────────────────────────

def test_les_quatre_preemptions_sont_controlees():
    assert sv._SANS_CONTROLE_ABSENCE == ()
    for kind, lib in PREEMPTIONS.items():
        assert sv._CONTROLES[kind] == lib
        assert couverture.CONTROLE_FAMILLE[lib] == kind


def test_couche_vide_jamais_hors_perimetre():
    # même si la couverture est (à tort) déclarée, une couche à 0 ligne → « Donnée indisponible »,
    # jamais « aucune intersection » (= hors périmètre) ni silence.
    couv = set(PREEMPTIONS.values())
    etats = {e["famille"]: e["etat"] for e in
             sv.etats_familles([], couvertes=couv, kinds_vides=set(PREEMPTIONS))}
    for lib in PREEMPTIONS.values():
        assert etats[lib] == sv.ETAT_DONNEE_INDISPONIBLE


def test_couche_peuplee_reste_controlee_par_la_couverture():
    etats = {e["famille"]: e["etat"] for e in
             sv.etats_familles([], couvertes={PREEMPTIONS["zad"]}, kinds_vides=set())}
    assert etats[PREEMPTIONS["zad"]] == sv.ETAT_CLAIR          # couverture prouvée → absence affirmée
    assert etats[PREEMPTIONS["ens_preemption"]] == sv.ETAT_INCONNU   # non prouvée → couverture inconnue
    items = [{"controle": "safer_preemption"}]
    etats = {e["famille"]: e["etat"] for e in sv.etats_familles(items, kinds_vides=set())}
    assert etats[PREEMPTIONS["safer_preemption"]] == sv.ETAT_CONTRAINTE


def test_kinds_vides_lit_spatial_layers():
    class _Db:
        def begin_nested(self):
            return contextlib.nullcontext()

        def execute(self, stmt, params):
            # seuls zad et sup ont des lignes
            return [(k,) for k in params["k"] if k in ("zad", "sup")]

    vides = sv.kinds_vides(_Db())
    assert "zad" not in vides and "sup" not in vides
    assert {"ens_preemption", "cdl_intervention", "safer_preemption"} <= vides


def test_route_sert_donnee_indisponible(monkeypatch):
    # bout en bout de servitudes_invisibles sur une base simulée où les 4 couches sont vides
    monkeypatch.setattr(sv, "contraintes_parcelle", lambda db, idu, **kw: [])
    monkeypatch.setattr(sv, "_parts_parcelle", lambda db, idu, items: None)
    monkeypatch.setattr(sv, "pieges_risques", lambda db, idu: {})
    monkeypatch.setattr(sv, "couverture_familles", lambda db, c: set(PREEMPTIONS.values()))
    monkeypatch.setattr(sv, "kinds_vides", lambda db: set(PREEMPTIONS))

    class _R:
        def __init__(self, v):
            self.v = v

        def scalar(self):
            return self.v

        def first(self):
            return (1,)

    class _Db:
        def execute(self, stmt, params=None):
            sql = str(stmt)
            if "to_regclass" in sql:
                return _R("spatial_layers")
            if "SELECT commune" in sql:
                return _R("Saint-Paul")
            return _R(None)

    out = sv.servitudes_invisibles("97415000AB0001", db=_Db())
    assert set(PREEMPTIONS.values()) <= set(out["donnee_indisponible"])
    assert not set(PREEMPTIONS.values()) & set(out["verifie"])
