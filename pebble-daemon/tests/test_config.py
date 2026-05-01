from pathlib import Path

import pytest

from pebble_daemon import config as cfg


def _use_tmp_home(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(cfg, "CONFIG_DIR", tmp_path)
    monkeypatch.setattr(cfg, "CONFIG_PATH", tmp_path / "pebble-daemon.toml")


def test_save_and_load_roundtrip(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _use_tmp_home(monkeypatch, tmp_path)

    original = cfg.DaemonConfig(
        server_url="http://127.0.0.1:8765",
        token="jwt-token",
        email="kai@example.com",
    )
    path = cfg.save(original)
    assert path.exists()
    assert oct(path.stat().st_mode & 0o777) == "0o600"

    loaded = cfg.load()
    assert loaded == original


def test_load_raises_when_missing(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _use_tmp_home(monkeypatch, tmp_path)

    with pytest.raises(cfg.ConfigError):
        cfg.load()
