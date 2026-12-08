"""PDF-RETOUCHES-1 (n° 24) — « Voir en 3D » : sans fond régional 5 m, la fenêtre fine (LiDAR 0,5 m) était
posée sur 0 m → la parcelle devenait une tour de plusieurs centaines de mètres. Le relief n'est plus servi
dans ce cas (tuile refusée, route `/relief/{idu}` en 404 → la vue 3D reste à plat, message honnête)."""
from pathlib import Path
from types import SimpleNamespace

import pytest

from labuse.gabarit import relief_carte


def _cfg(tmp_path: Path, avec_regional: bool):
    regional = tmp_path / "reunion.tif"
    if avec_regional:
        regional.write_bytes(b"x")
    return SimpleNamespace(mnt5m_file=regional, mnt1m_cog_file=tmp_path / "fond_1m.tif")


def test_fenetre_fine_sans_fond_regional_refusee(tmp_path, monkeypatch):
    lidar = tmp_path / "lidarhd05_1_2_3_4.tif"
    lidar.write_bytes(b"x")
    monkeypatch.setattr(relief_carte, "get_settings", lambda: _cfg(tmp_path, avec_regional=False))
    monkeypatch.setattr(relief_carte.sol, "cache_dir", lambda: tmp_path)
    with pytest.raises(FileNotFoundError):
        relief_carte.sources("lidarhd05_1_2_3_4")


def test_fenetre_fine_posee_sur_le_fond_regional(tmp_path, monkeypatch):
    lidar = tmp_path / "lidarhd05_1_2_3_4.tif"
    lidar.write_bytes(b"x")
    cfg = _cfg(tmp_path, avec_regional=True)
    monkeypatch.setattr(relief_carte, "get_settings", lambda: cfg)
    monkeypatch.setattr(relief_carte.sol, "cache_dir", lambda: tmp_path)
    chemins = [p for p, _ in relief_carte.sources("lidarhd05_1_2_3_4")]
    assert chemins == [cfg.mnt5m_file, lidar]          # le régional d'abord, la fenêtre fine par-dessus


def test_route_relief_404_sans_fond_regional():
    import inspect
    from labuse.api import gabarit
    src = inspect.getsource(gabarit.gabarit_relief)
    assert "mnt5m_file.is_file()" in src and "404" in src
