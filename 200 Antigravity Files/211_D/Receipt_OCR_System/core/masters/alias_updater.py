"""Validation guardrails and safe in-place writer for the Review-Phase Alias Learning Loop."""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

from core.masters.parsers import IGNORE_END_MARKER, IGNORE_START_MARKER

MIN_ALIAS_LENGTH = 2


class AliasValidationError(ValueError):
    """Raised when a user-highlighted alias fails review guardrails."""


def _normalize_whitespace(value: str) -> str:
    return " ".join(value.replace("\u3000", " ").strip().split())


def validate_new_alias(
    raw_alias: str,
    existing_aliases: Iterable[str],
    min_length: int = MIN_ALIAS_LENGTH,
) -> str:
    """Trim whitespace, block delimiters, enforce minimum length, and reject duplicates."""
    if "\r" in raw_alias or "\n" in raw_alias:
        raise AliasValidationError(
            "Cannot add alias: newline characters are not allowed inside an alias."
        )

    if "|" in raw_alias:
        raise AliasValidationError(
            f"Cannot add alias {raw_alias!r}: the '|' character is reserved as a delimiter."
        )

    cleaned = _normalize_whitespace(raw_alias)
    if not cleaned:
        raise AliasValidationError("Cannot add alias: highlighted text is empty.")

    if len(cleaned) < min_length:
        raise AliasValidationError(
            f"Cannot add alias {cleaned!r}: must be at least {min_length} characters long."
        )

    normalized_existing = {_normalize_whitespace(item).casefold() for item in existing_aliases}
    if cleaned.casefold() in normalized_existing:
        raise AliasValidationError(
            f"Cannot add alias {cleaned!r}: this alias already exists for the store."
        )

    return cleaned


def append_alias_to_store_file(
    store_alias_file_path: Path,
    store_id: str,
    cleaned_alias: str,
) -> None:
    """Append a validated alias to the matching active store line, preserving newline style."""
    if not store_alias_file_path.is_file():
        raise FileNotFoundError(f"Store alias master file not found: {store_alias_file_path}")

    raw_bytes = store_alias_file_path.read_bytes()
    raw_text = raw_bytes.decode("utf-8-sig")
    has_bom = raw_bytes.startswith(b"\xef\xbb\xbf")
    newline = "\r\n" if "\r\n" in raw_text else "\n"
    ends_with_newline = raw_text.endswith(("\r\n", "\n"))

    lines = raw_text.splitlines()
    ignoring = False
    found_index: int | None = None

    for index, line in enumerate(lines):
        if IGNORE_START_MARKER in line:
            ignoring = True
            continue
        if IGNORE_END_MARKER in line:
            ignoring = False
            continue
        if ignoring or ":" not in line:
            continue
        candidate_key = line.split(":", 1)[0].replace("\u3000", " ").strip()
        if candidate_key == store_id:
            found_index = index
            break

    if found_index is None:
        raise KeyError(
            f"Failed to append alias {cleaned_alias!r} to {store_alias_file_path}: "
            f"store_id {store_id!r} was not found in active lines."
        )

    current_line = lines[found_index].rstrip(" \t\u3000")
    if current_line.endswith("|"):
        current_line = current_line[:-1].rstrip(" \t\u3000")
    lines[found_index] = f"{current_line} | {cleaned_alias}"

    updated_text = newline.join(lines)
    if ends_with_newline:
        updated_text += newline

    encoding = "utf-8-sig" if has_bom else "utf-8"
    store_alias_file_path.write_bytes(updated_text.encode(encoding))
