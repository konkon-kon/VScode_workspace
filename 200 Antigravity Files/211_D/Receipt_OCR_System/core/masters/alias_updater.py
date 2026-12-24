"""Validation guardrails for the Review-Phase Alias Learning Loop."""

from __future__ import annotations

from collections.abc import Iterable

MIN_ALIAS_LENGTH = 2


class AliasValidationError(ValueError):
    """Raised when a user-highlighted alias fails review guardrails."""


def validate_new_alias(
    raw_alias: str,
    existing_aliases: Iterable[str],
    min_length: int = MIN_ALIAS_LENGTH,
) -> str:
    """Trim whitespace, enforce minimum length, and reject case-insensitive duplicates."""
    cleaned = " ".join(raw_alias.strip().split())
    if not cleaned:
        raise AliasValidationError("Cannot add alias: highlighted text is empty.")

    if len(cleaned) < min_length:
        raise AliasValidationError(
            f"Cannot add alias {cleaned!r}: must be at least {min_length} characters long."
        )

    normalized_existing = {" ".join(item.strip().split()).casefold() for item in existing_aliases}
    if cleaned.casefold() in normalized_existing:
        raise AliasValidationError(
            f"Cannot add alias {cleaned!r}: this alias already exists for the store."
        )

    return cleaned
