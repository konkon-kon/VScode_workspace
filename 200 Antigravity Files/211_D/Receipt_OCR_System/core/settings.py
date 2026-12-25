"""Application settings loaded from CLI overrides, environment variables, or .env."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class AppSettings:
    """Resolved file paths and runtime configuration for all 3 app versions."""

    project_root: Path
    coa_file_path: Path
    store_alias_file_path: Path
    export_profiles_dir: Path
    default_export_profile: str
    lm_studio_base_url: str
    data_dir: Path
    fm_exchange_dir: Path
    web_host: str
    web_port: int
    data_dir_source: str = "default (dev)"


def _resolve_path(raw_path: str, base_dir: Path) -> Path:
    path = Path(raw_path).expanduser()
    if path.is_absolute():
        return path.resolve()
    return (base_dir / path).resolve()


def _resolve_data_dir(cli_data_dir: Path | None) -> tuple[Path, str]:
    if cli_data_dir is not None:
        return cli_data_dir.expanduser().resolve(), "cli --data-dir"

    app_data_raw = os.getenv("APP_DATA_DIR", "").strip()
    if app_data_raw:
        return _resolve_path(app_data_raw, PROJECT_ROOT), "APP_DATA_DIR"

    legacy_data_raw = os.getenv("DATA_DIR", "").strip()
    if legacy_data_raw:
        return _resolve_path(legacy_data_raw, PROJECT_ROOT), "DATA_DIR"

    return _resolve_path("./data", PROJECT_ROOT), "default (dev)"


def load_settings(
    env_file: Path | None = None,
    cli_data_dir: Path | None = None,
) -> AppSettings:
    """Load settings from CLI --data-dir, .env (if present), and environment variables."""
    resolved_env = env_file if env_file is not None else PROJECT_ROOT / ".env"
    if resolved_env.exists():
        load_dotenv(resolved_env, override=False)

    coa_raw = os.getenv("COA_FILE_PATH", "../COA_Codes_FULL.txt")
    store_raw = os.getenv("STORE_ALIAS_FILE_PATH", "../StoreName_Code_Alias.txt")
    data_dir, data_dir_source = _resolve_data_dir(cli_data_dir)
    exchange_raw = os.getenv("FM_EXCHANGE_DIR", "").strip()
    fm_exchange_dir = (
        _resolve_path(exchange_raw, PROJECT_ROOT)
        if exchange_raw
        else (data_dir / "fm_exchange").resolve()
    )
    port_raw = os.getenv("WEB_PORT", "8000")

    try:
        web_port = int(port_raw)
    except ValueError as exc:
        raise ValueError(
            f"Invalid WEB_PORT setting {port_raw!r} in {resolved_env}: expected an integer."
        ) from exc

    return AppSettings(
        project_root=PROJECT_ROOT,
        coa_file_path=_resolve_path(coa_raw, PROJECT_ROOT),
        store_alias_file_path=_resolve_path(store_raw, PROJECT_ROOT),
        export_profiles_dir=(PROJECT_ROOT / "export_profiles").resolve(),
        default_export_profile=os.getenv("DEFAULT_EXPORT_PROFILE", "wakuwaku_ranran.json"),
        lm_studio_base_url=os.getenv("LM_STUDIO_BASE_URL", "http://127.0.0.1:1234").rstrip("/"),
        data_dir=data_dir,
        fm_exchange_dir=fm_exchange_dir,
        web_host=os.getenv("WEB_HOST", "127.0.0.1"),
        web_port=web_port,
        data_dir_source=data_dir_source,
    )
