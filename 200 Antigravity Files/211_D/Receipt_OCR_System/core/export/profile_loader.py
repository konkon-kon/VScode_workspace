"""Load and validate accounting export profiles from export_profiles/*.json."""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import ValidationError

from core.export.models import ExportProfile


def load_export_profile(profile_path: Path) -> ExportProfile:
    """Read and validate one JSON export profile with actionable error messages."""
    if not profile_path.exists():
        raise FileNotFoundError(
            f"Failed to load export profile: file not found at {profile_path}"
        )

    try:
        raw_text = profile_path.read_text(encoding="utf-8")
        raw_data = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"Failed to parse export profile JSON in {profile_path}: {exc.msg} "
            f"(line {exc.lineno}, column {exc.colno})."
        ) from exc

    try:
        return ExportProfile.model_validate(raw_data)
    except ValidationError as exc:
        raise ValueError(
            f"Invalid export profile schema in {profile_path}: {exc}"
        ) from exc


def list_export_profiles(profiles_dir: Path) -> list[ExportProfile]:
    """Load all valid JSON export profiles inside export_profiles/ sorted by filename."""
    if not profiles_dir.exists():
        raise FileNotFoundError(
            f"Failed to list export profiles: directory does not exist at {profiles_dir}"
        )

    profiles: list[ExportProfile] = []
    for json_path in sorted(profiles_dir.glob("*.json")):
        profiles.append(load_export_profile(json_path))
    return profiles
