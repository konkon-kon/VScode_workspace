"""Colocated tests for core.settings APP_DATA_DIR and backward-compatible DATA_DIR handling."""

from __future__ import annotations

from pathlib import Path

from core.settings import load_settings


def test_app_data_dir_overrides_data_dir_and_moves_fm_exchange(tmp_path: Path, monkeypatch) -> None:
    app_dir = tmp_path / "live_211_d"
    legacy_dir = tmp_path / "legacy_data"
    env_file = tmp_path / "missing.env"

    monkeypatch.setenv("APP_DATA_DIR", str(app_dir))
    monkeypatch.setenv("DATA_DIR", str(legacy_dir))
    monkeypatch.delenv("FM_EXCHANGE_DIR", raising=False)

    settings = load_settings(env_file=env_file)

    assert settings.data_dir == app_dir.resolve()
    assert settings.fm_exchange_dir == (app_dir / "fm_exchange").resolve()


def test_legacy_data_dir_still_works_when_app_data_dir_unset(tmp_path: Path, monkeypatch) -> None:
    legacy_dir = tmp_path / "legacy_data"
    env_file = tmp_path / "missing.env"

    monkeypatch.delenv("APP_DATA_DIR", raising=False)
    monkeypatch.setenv("DATA_DIR", str(legacy_dir))
    monkeypatch.delenv("FM_EXCHANGE_DIR", raising=False)

    settings = load_settings(env_file=env_file)

    assert settings.data_dir == legacy_dir.resolve()
    assert settings.fm_exchange_dir == (legacy_dir / "fm_exchange").resolve()


def test_cli_data_dir_overrides_app_data_dir(tmp_path: Path, monkeypatch) -> None:
    cli_dir = tmp_path / "cli_override"
    env_dir = tmp_path / "env_dir"
    env_file = tmp_path / "missing.env"

    monkeypatch.setenv("APP_DATA_DIR", str(env_dir))
    monkeypatch.delenv("FM_EXCHANGE_DIR", raising=False)

    settings = load_settings(env_file=env_file, cli_data_dir=cli_dir)

    assert settings.data_dir == cli_dir.resolve()
    assert settings.data_dir_source == "cli --data-dir"
    assert settings.fm_exchange_dir == (cli_dir / "fm_exchange").resolve()
