"""COUVERTURE-24 lot 2 — le contrôle automatique de couverture.

  · ``labuse couverture`` recalcule la grille et ÉCHOUE si une source attendue sur toute l'île a une
    commune vide ou anormalement faible (base réelle, lecture seule : Saint-Denis sans aléa MVT) ;
  · le job de nuit ``couverture-nuit`` ouvre un incident par famille en échec et résout les autres ;
  · l'injection sûre refuse une livraison qui couvre moins de communes qu'avant ;
  · la garde ``spatial_layers`` refuse un commit qui ferait perdre une commune à une couche ;
  · le réglage « 20 communes minimum », jamais lu, est supprimé ;
  · ``scripts/relancer_local.sh`` lance le contrôle.
"""
from __future__ import annotations

import os
from pathlib import Path

import pytest


def test_reglage_vingt_communes_supprime():
    from labuse.config import Settings
    assert "injection_nuit_couverture_974_min" not in Settings.model_fields


def test_injection_refuse_moins_de_communes():
    from labuse.ingestion.injection_sure import controler
    base = {"a_geometrie": False, "comptes_avant": 100, "comptes_apres": 98}
    ok = controler({**base, "communes_avant": 24, "communes_apres": 24}, delta_max_pct=35.0,
                   couverture_974_min=0)
    assert ok.ok, ok.echecs
    ko = controler({**base, "communes_avant": 24, "communes_apres": 23, "communes_perdues": ["Cilaos"]},
                   delta_max_pct=35.0, couverture_974_min=0)
    assert not ko.ok and any("Cilaos" in e for e in ko.echecs), ko.echecs


def test_relancer_local_lance_le_controle():
    t = Path("scripts/relancer_local.sh").read_text(encoding="utf-8")
    assert "labuse\" couverture" in t or "labuse couverture" in t or " couverture --json" in t


def test_couverture_nuit_signale_les_echecs(monkeypatch):
    from labuse import couverture, jobs_impl, ops_alertes
    signales, resolus = [], []
    monkeypatch.setattr(couverture, "controler", lambda db: {
        "ok": False, "grille": [{}, {}],
        "echecs": [{"famille": "alea_mvt", "libelle": "Aléa mouvement de terrain",
                    "vides": ["Saint-Denis"], "faibles": []}],
        "lacunes_amont": [{}]})
    monkeypatch.setattr(ops_alertes, "signaler", lambda db, cle, *a, **k: signales.append(cle))
    monkeypatch.setattr(ops_alertes, "resoudre", lambda db, cle: resolus.append(cle))

    class _Res:
        def scalars(self):
            return self

        def all(self):
            return ["couverture:alea_mvt", "couverture:ppr"]

    class _Db:
        def execute(self, *a, **k):
            return _Res()

    class _Ctx:
        db = _Db()
        compteurs: dict = {}

        def compte(self, **k):
            self.compteurs.update(k)

    ctx = _Ctx()
    with pytest.raises(RuntimeError, match="alea_mvt"):
        jobs_impl.couverture_nuit(ctx)
    assert signales == ["couverture:alea_mvt"]
    assert resolus == ["couverture:ppr"]          # la famille revenue complète est résolue
    assert ctx.compteurs["echecs"] == 1 and ctx.compteurs["lacunes_amont"] == 1


@pytest.mark.local
@pytest.mark.reel
def test_controle_echoue_sur_la_base_reelle():
    """Base réelle (lecture seule) : le contrôle échoue sur les trous restants et les nomme."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from labuse import couverture
    url = os.environ.get("LABUSE_APP_DATABASE_URL")
    if not url:
        pytest.skip("base applicative réelle inconnue")
    e = create_engine(url, connect_args={"options": "-c default_transaction_read_only=on"})
    couverture.vider_cache()
    with Session(e) as s:
        r = couverture.controler(s)
    # chaque échec nomme ses communes (vides ou faibles) ; le contrôle échoue tant qu'il en reste
    assert r["ok"] == (not r["echecs"])
    assert all(l["vides"] or l.get("faibles") for l in r["echecs"]), r["echecs"]
    mvt = next((l for l in r["echecs"] if l["famille"] == "alea_mvt"), None)
    if mvt:                              # avant le chargement de Saint-Denis (01/12/2026)
        assert "Saint-Denis" in mvt["vides"]
    rav = next((l for l in r["echecs"] if l["famille"] == "ravine_bdtopo"), None)
    if rav:                              # avant le chargement des ravines de Saint-Philippe (à autoriser)
        assert rav["vides"] == ["Saint-Philippe"], rav
    dpu = next(l for l in r["lacunes_amont"] if l["famille"] == "dpu")
    assert "Saint-Pierre" in dpu["vides"]


@pytest.mark.db
def test_garde_spatiale_refuse_une_commune_perdue():
    """Sur la base de TEST : une couche présente dans 2 communes, rechargée sur 1 seule → commit refusé,
    rien n'est publié ; avec l'autorisation explicite, le commit passe."""
    from sqlalchemy import text
    from labuse.couverture import CouvertureEnBaisse
    from labuse.db import make_engine
    eng = make_engine()
    k = "test_couv24_garde"
    pt = "ST_SetSRID(ST_MakePoint(55.45, -20.9), 4326)"
    with eng.connect() as c:
        if not c.execute(text("SELECT to_regclass('spatial_layers') IS NOT NULL")).scalar():
            pytest.skip("spatial_layers absente de la base de test")
        c.execute(text("DELETE FROM spatial_layers WHERE kind = :k"), {"k": k})
        c.execute(text(f"INSERT INTO spatial_layers (kind, geom, commune) VALUES (:k, {pt}, 'Saint-Denis'), "
                       f"(:k, {pt}, 'Saint-Paul')"), {"k": k})
        c.commit()
    try:
        with eng.connect() as c:
            c.info["couverture_garde_forcee"] = True
            c.execute(text("DELETE FROM spatial_layers WHERE kind = :k"), {"k": k})
            c.execute(text(f"INSERT INTO spatial_layers (kind, geom, commune) VALUES (:k, {pt}, 'Saint-Denis')"),
                      {"k": k})
            with pytest.raises(CouvertureEnBaisse, match="Saint-Paul"):
                c.commit()
            c.rollback()
        with eng.connect() as c:
            n = c.execute(text("SELECT count(DISTINCT commune) FROM spatial_layers WHERE kind = :k"),
                          {"k": k}).scalar()
            assert n == 2, "le chargement refusé n'a rien publié"
    finally:
        with eng.connect() as c:
            c.info["couverture_baisse_autorisee"] = True
            c.execute(text("DELETE FROM spatial_layers WHERE kind = :k"), {"k": k})
            c.commit()
