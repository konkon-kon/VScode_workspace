"""Colocated tests for web dual-mode switching."""

from web import UiMode, resolve_ui_mode


def test_full_mode_shows_admin_tabs_and_document_ocr() -> None:
    config = resolve_ui_mode("full")

    assert config.mode == UiMode.FULL
    assert "store_alias_manager" in config.visible_tabs
    assert "accounting_format_editor" in config.visible_tabs
    assert "document_ocr" in config.visible_tabs
    assert config.default_combined_tax is False


def test_simple_mode_hides_admin_tabs_and_defaults_to_combined_tax() -> None:
    config = resolve_ui_mode("simple")

    assert config.mode == UiMode.SIMPLE
    assert "store_alias_manager" not in config.visible_tabs
    assert "accounting_format_editor" not in config.visible_tabs
    assert "inbox_ocr" in config.visible_tabs
    assert "side_by_side_review" in config.visible_tabs
    assert config.default_combined_tax is True
