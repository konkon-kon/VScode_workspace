"""Mode switch configuration unifying Version 1 (?mode=full) and Version 2 (?mode=simple)."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class UiMode(StrEnum):
    """Supported browser UI modes served by the same web application."""

    FULL = "full"
    SIMPLE = "simple"


@dataclass(frozen=True)
class UiModeConfig:
    """Visible tabs and tax entry default for the selected browser mode."""

    mode: UiMode
    visible_tabs: tuple[str, ...]
    default_combined_tax: bool


_FULL_TABS = (
    "inbox_ocr",
    "side_by_side_review",
    "store_alias_manager",
    "archive_export",
    "accounting_format_editor",
    "document_ocr",  # Tab 5: Non-Receipt Document OCR
)

_SIMPLE_TABS = (
    "inbox_ocr",
    "side_by_side_review",
    "document_ocr",
)


def resolve_ui_mode(raw_mode: str | None) -> UiModeConfig:
    """Resolve ?mode=full vs ?mode=simple safely (unknown values fall back to full)."""
    cleaned = (raw_mode or "full").strip().lower()
    if cleaned == UiMode.SIMPLE.value:
        return UiModeConfig(
            mode=UiMode.SIMPLE,
            visible_tabs=_SIMPLE_TABS,
            default_combined_tax=True,
        )

    return UiModeConfig(
        mode=UiMode.FULL,
        visible_tabs=_FULL_TABS,
        default_combined_tax=False,
    )
