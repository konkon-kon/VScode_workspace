"""error.txt helper for FileMaker 17 Runtime Send Event / Insert from URL checks."""

from __future__ import annotations

from pathlib import Path


def clear_error_file(exchange_dir: Path) -> Path:
    """Remove any stale error.txt before starting a FileMaker bridge command."""
    error_path = exchange_dir / "error.txt"
    if error_path.exists():
        error_path.unlink()
    return error_path


def write_error_file(exchange_dir: Path, message: str) -> Path:
    """Write a UTF-8 actionable error message so FileMaker 17 can detect failure."""
    exchange_dir.mkdir(parents=True, exist_ok=True)
    error_path = exchange_dir / "error.txt"
    error_path.write_text(message.strip() + "\n", encoding="utf-8")
    return error_path
