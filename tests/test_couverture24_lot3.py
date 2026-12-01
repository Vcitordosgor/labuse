"""COUVERTURE-24 lot 3 — chargeurs (sans réseau, session simulée) et garde par sous-type.

  · info-surf GPU : les codes 03 (préemption ENS) et 05 (ZAD) ne sont plus jetés ;
  · un passage d'UNE commune ne réinsère plus le PEB (cause du doublon Roland-Garros du 11/11/2026) ;
  · un passage complet ne purge plus le PEB de Pierrefonds (FMEP, autre chargeur) ;
  · la garde de chargement raisonne par (couche, sous-type) : recharger les aléas d'une commune ne peut
    pas lui faire perdre l'inondation parce que le mouvement de terrain est revenu.
"""
from __future__ import annotations

import pytest


class _Res:
    def __init__(self, row=None):
        self._row = row

    def first(self):
        return self._row

    def scalar(self):
        return self._row[0] if self._row else None


class _Session:
    def __init__(self):
        self.sql: list[str] = []
        self.inserts: list[tuple] = []

    def execute(self, stmt, params=None):
        s = str(stmt)
        self.sql.append(s)
        if "to_regclass('mvt_communes')" in s:
            return _Res((False,))
        if "ST_Extent" in s:
            return _Res((55.2, -21.1, 55.3, -21.0))
        return _Res()

    def flush(self):
        pass


class _Client:
    def __init__(self, feats):
        self.feats = feats

    def get(self, url, params=None):
        class R:
            status_code = 200

            def __init__(s, f):
                s._f = f

            def raise_for_status(s):
                pass

            def json(s):
                return {"features": s._f}
        return R(self.feats)

    def close(self):
        pass


_SQ = {"type": "Polygon", "coordinates": [[[55.2, -21.1], [55.3, -21.1], [55.3, -21.0], [55.2, -21.1]]]}


def _feat(typeinf, partition, libelle="x", txt=None):
    return {"geometry": _SQ, "properties": {"typeinf": typeinf, "partition": partition, "libelle": libelle,
                                            "txt": txt, "idurba": "97411_PLU"}}


@pytest.fixture()
def gpu(monkeypatch):
    from labuse.ingestion import gpu_infos
    captures = []
    monkeypatch.setattr(gpu_infos, "_insert_layer",
                        lambda session, kind, subtype, name, geom, sid, commune, run_id, attrs=None:
                        captures.append((kind, subtype, commune, attrs)))
    return gpu_infos, captures


def test_zad_et_ens_gardes_une_commune(gpu):
    gpu_infos, cap = gpu
    s = _Session()
    feats = [_feat("04", "DU_97411", "DPU"), _feat("05", "DU_97411", "Zone d'aménagement différé"),
             _feat("03", "DU_97411", "Droit de préemption du Département"),
             _feat("05", "DU_97415", "ZAD voisine"), _feat("27", "DU_97418", "PEB", "C")]
    r = gpu_infos.ingest_gpu_infos(s, client=_Client(feats), only_insee="97411", log=lambda *_: None)
    kinds = sorted(k for k, *_ in cap)
    assert kinds == ["dpu", "ens_preemption", "zad"], kinds          # la ZAD voisine (autre partition) écartée
    assert not any(k == "peb" for k, *_ in cap), "PEB réinséré par un passage d'une commune"
    assert r["zad_ens"] == {"zad": 1, "ens_preemption": 1}
    assert any("kind IN ('dpu', 'zad', 'ens_preemption')" in q and "commune" in q and "deliberation" in q for q in s.sql)


def test_passage_complet_ne_purge_pas_pierrefonds(gpu):
    gpu_infos, cap = gpu
    s = _Session()
    gpu_infos.ingest_gpu_infos(s, client=_Client([]), log=lambda *_: None)
    purges = [q for q in s.sql if q.strip().startswith("DELETE FROM spatial_layers")]
    assert any("'FMEP'" in q and "kind = 'peb'" in q for q in purges), purges
    assert not any("kind IN ('dpu', 'peb')" in q for q in purges), purges


@pytest.mark.db
def test_garde_par_sous_type():
    """Base de TEST : une couche présente avec 2 sous-types dans une commune ; rechargée avec un seul
    → commit refusé (le sous-type perdu est nommé)."""
    from sqlalchemy import text
    from labuse.couverture import CouvertureEnBaisse
    from labuse.db import make_engine
    eng = make_engine()
    k = "test_couv24_soustype"
    pt = "ST_SetSRID(ST_MakePoint(55.45, -20.9), 4326)"
    with eng.connect() as c:
        if not c.execute(text("SELECT to_regclass('spatial_layers') IS NOT NULL")).scalar():
            pytest.skip("spatial_layers absente")
        c.info["couverture_baisse_autorisee"] = True
        c.execute(text("DELETE FROM spatial_layers WHERE kind = :k"), {"k": k})
        c.execute(text(f"INSERT INTO spatial_layers (kind, subtype, geom, commune) VALUES "
                       f"(:k, 'inondation', {pt}, 'Saint-Denis'), (:k, 'mouvement_terrain', {pt}, 'Saint-Denis')"),
                  {"k": k})
        c.commit()
        c.info.pop("couverture_baisse_autorisee")
    try:
        with eng.connect() as c:
            c.info["couverture_garde_forcee"] = True
            c.execute(text("DELETE FROM spatial_layers WHERE kind = :k AND commune = 'Saint-Denis'"), {"k": k})
            c.execute(text(f"INSERT INTO spatial_layers (kind, subtype, geom, commune) VALUES "
                           f"(:k, 'mouvement_terrain', {pt}, 'Saint-Denis')"), {"k": k})
            with pytest.raises(CouvertureEnBaisse, match="inondation perd Saint-Denis"):
                c.commit()
            c.rollback()
            c.info.pop("couverture_garde_forcee")
    finally:
        with eng.connect() as c:
            c.info["couverture_baisse_autorisee"] = True
            c.execute(text("DELETE FROM spatial_layers WHERE kind = :k"), {"k": k})
            c.commit()
            c.info.pop("couverture_baisse_autorisee")


def test_dpu_le_port_etiquette_et_rendu():
    """COUVERTURE-24 — décision Vic (01/12/2026) : le DPU du Port est servi « d'après les annexes du PLU
    approuvé le 02/10/2018 » ; le Dossier et le Copilote disent cette base."""
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location(
        "ecr", Path(__file__).resolve().parents[1] / "scripts/couverture24_ecritures.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    assert m.PORT["etiquette"] == "d'après les annexes du PLU approuvé le 02/10/2018"
    from labuse.exports.miroir import _r_dpu
    html = _r_dpu({"etat": "servi", "statut": "renforce", "base": m.PORT["etiquette"]})
    assert "approuvé le 02/10/2018" in html
